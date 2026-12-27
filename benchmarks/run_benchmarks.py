"""Reproducible storage and query performance benchmarks for TradeAtlas."""

from __future__ import annotations

import platform
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb


def _timed(fn, repeats: int = 5) -> float:
    """Return median execution time in milliseconds across repeats."""
    times: list[float] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return times[len(times) // 2]


def run_benchmarks() -> dict[str, object]:
    db_path = Path("data/warehouse/tradeatlas.duckdb")
    con = duckdb.connect(str(db_path), read_only=True)

    # Load real Gold fct_port_activity (80,586 rows, 30 cols) for storage format benchmark
    df_ports = con.execute("SELECT * FROM main_gold.fct_port_activity").fetchdf()
    row_count = len(df_ports)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        csv_path = tmp_dir / "fct_port_activity.csv"
        json_path = tmp_dir / "fct_port_activity.ndjson"
        pq_path = tmp_dir / "fct_port_activity.parquet"

        df_ports.to_csv(csv_path, index=False)
        df_ports.to_json(json_path, orient="records", lines=True, date_format="iso")
        df_ports.to_parquet(pq_path, index=False, engine="pyarrow", compression="snappy")

        csv_mb = csv_path.stat().st_size / (1024 * 1024)
        json_mb = json_path.stat().st_size / (1024 * 1024)
        pq_mb = pq_path.stat().st_size / (1024 * 1024)

        qcon = duckdb.connect()
        t_csv_scan = _timed(
            lambda: qcon.execute(
                f"SELECT port_key, SUM(port_calls_total) FROM read_csv_auto('{csv_path.as_posix()}') GROUP BY 1"
            ).fetchall()
        )
        t_json_scan = _timed(
            lambda: qcon.execute(
                f"SELECT port_key, SUM(port_calls_total) FROM read_json_auto('{json_path.as_posix()}') GROUP BY 1"
            ).fetchall()
        )
        t_pq_scan = _timed(
            lambda: qcon.execute(
                f"SELECT port_key, SUM(port_calls_total) FROM read_parquet('{pq_path.as_posix()}') GROUP BY 1"
            ).fetchall()
        )
        t_pq_pushdown = _timed(
            lambda: qcon.execute(
                f"SELECT SUM(port_calls_total) FROM read_parquet('{pq_path.as_posix()}') "
                "WHERE port_key = 'port776' AND activity_date >= DATE '2025-01-01'"
            ).fetchall()
        )
        qcon.close()

    # Warehouse query benchmarks: partition pruning, detailed fact vs aggregate mart
    t_bronze_full = _timed(
        lambda: con.execute(
            "SELECT COUNT(*), SUM(primaryValue) FROM read_parquet('data/bronze/comtrade/**/*.parquet', union_by_name=true)"
        ).fetchall()
    )
    t_bronze_pruned = _timed(
        lambda: con.execute(
            "SELECT COUNT(*), SUM(primaryValue) FROM read_parquet('data/bronze/comtrade/reporter=699/aggr=2/flow=M/year=2025/**/*.parquet', union_by_name=true)"
        ).fetchall()
    )
    t_fact_hhi = _timed(
        lambda: con.execute(
            """
            WITH tot AS (
                SELECT ref_year, hs2_code, SUM(trade_value_usd) AS t
                FROM main_gold.fct_bilateral_trade
                WHERE trade_flow_key='M' AND partner_type IN ('COUNTRY','TAIWAN_PROXY')
                GROUP BY 1,2
            ),
            p AS (
                SELECT ref_year, hs2_code, partner_country_key, SUM(trade_value_usd) AS v
                FROM main_gold.fct_bilateral_trade
                WHERE trade_flow_key='M' AND partner_type IN ('COUNTRY','TAIWAN_PROXY')
                GROUP BY 1,2,3
            )
            SELECT p.ref_year, p.hs2_code, SUM(POWER(p.v/tot.t*100, 2)) AS hhi
            FROM p JOIN tot ON p.ref_year=tot.ref_year AND p.hs2_code=tot.hs2_code
            GROUP BY 1,2
            """
        ).fetchall()
    )
    t_mart_hhi = _timed(
        lambda: con.execute(
            "SELECT ref_year, hs2_code, hhi_as_reported FROM main_gold.mart_sourcing_risk WHERE trade_flow_key='M'"
        ).fetchall()
    )
    con.close()

    now_iso = datetime.now(UTC).isoformat()
    report_lines = [
        "# TradeAtlas — Performance Benchmark Report",
        "",
        f"- **Executed (UTC)**: `{now_iso}`",
        f"- **Environment**: `{platform.system()} {platform.release()}`, Python `{platform.python_version()}`, DuckDB `{duckdb.__version__}`",
        "- **Methodology**: Median of 5 runs (`time.perf_counter`) on live TradeAtlas Gold & Bronze datasets.",
        "",
        f"## 1. Storage Format Benchmark (`fct_port_activity`: {row_count:,} rows × 29 columns)",
        "| Format | File Size (MB) | Compression vs. JSON | Full Group-By Scan (ms) | Speedup vs. JSON |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| NDJSON (uncompressed) | {json_mb:.2f} | 1.0× | {t_json_scan:.1f} | 1.0× |",
        f"| CSV (uncompressed) | {csv_mb:.2f} | {json_mb / csv_mb:.1f}× | {t_csv_scan:.1f} | {t_json_scan / t_csv_scan:.1f}× |",
        f"| **Parquet (Snappy)** | **{pq_mb:.2f}** | **{json_mb / pq_mb:.1f}×** | **{t_pq_scan:.1f}** | **{t_json_scan / t_pq_scan:.1f}×** |",
        "",
        "## 2. Query Optimization Benchmarks",
        "| Benchmark | Baseline (ms) | Optimized (ms) | Speedup |",
        "| --- | ---: | ---: | ---: |",
        f"| Predicate Pushdown (`fct_port_activity` full scan vs single port + 2025+) | {t_pq_scan:.1f} | {t_pq_pushdown:.1f} | **{t_pq_scan / max(t_pq_pushdown, 0.01):.1f}×** |",
        f"| Partition Pruning (Bronze Comtrade full glob vs `aggr=2/flow=M/year=2025`) | {t_bronze_full:.1f} | {t_bronze_pruned:.1f} | **{t_bronze_full / max(t_bronze_pruned, 0.01):.1f}×** |",
        f"| Aggregate Mart vs. Detailed Fact (recomputing HHI on `fct_bilateral_trade` vs reading `mart_sourcing_risk`) | {t_fact_hhi:.1f} | {t_mart_hhi:.1f} | **{t_fact_hhi / max(t_mart_hhi, 0.01):.1f}×** |",
    ]
    out_path = Path("benchmarks/benchmark_report.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    return {
        "rows": row_count,
        "json_mb": round(json_mb, 2),
        "csv_mb": round(csv_mb, 2),
        "pq_mb": round(pq_mb, 2),
        "t_json_ms": round(t_json_scan, 1),
        "t_csv_ms": round(t_csv_scan, 1),
        "t_pq_ms": round(t_pq_scan, 1),
        "t_pushdown_ms": round(t_pq_pushdown, 1),
        "t_bronze_full_ms": round(t_bronze_full, 1),
        "t_bronze_pruned_ms": round(t_bronze_pruned, 1),
        "t_fact_hhi_ms": round(t_fact_hhi, 1),
        "t_mart_hhi_ms": round(t_mart_hhi, 1),
    }


if __name__ == "__main__":
    print(run_benchmarks())
