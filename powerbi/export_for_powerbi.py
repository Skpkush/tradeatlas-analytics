"""Export all approved Gold dimensions, facts, and marts to Parquet for Power BI Desktop."""

from __future__ import annotations

from pathlib import Path

import duckdb

POWERBI_GOLD_TABLES: list[str] = [
    # Dimensions
    "dim_date",
    "dim_country",
    "dim_industry",
    "dim_hs_classification",
    "dim_trade_flow",
    "dim_port",
    "dim_chokepoint",
    "dim_price_benchmark",
    # Facts
    "fct_bilateral_trade",
    "fct_energy_hs4_imports",
    "fct_commodity_price",
    "fct_port_activity",
    "fct_chokepoint_activity",
    # Marts
    "mart_india_trade",
    "mart_sourcing_risk",
    "mart_hormuz_energy_impact",
    "mart_commodity_intelligence",
    "mart_maritime_disruption",
    "mart_maritime_structural_events",
    "mart_data_reliability",
    "mart_alternative_suppliers",
]


def export_for_powerbi(
    db_path: Path = Path("data/warehouse/tradeatlas.duckdb"),
    out_dir: Path = Path("powerbi/data"),
) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    counts: dict[str, int] = {}
    for tbl in POWERBI_GOLD_TABLES:
        out_path = out_dir / f"{tbl}.parquet"
        con.execute(f"COPY (SELECT * FROM main_gold.{tbl}) TO '{out_path.as_posix()}' (FORMAT PARQUET)")
        cnt = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_path.as_posix()}')").fetchone()[0]
        counts[tbl] = int(cnt)
        print(f"Exported {out_path} ({cnt:,} rows, {out_path.stat().st_size:,} bytes)")
    con.close()
    return counts


if __name__ == "__main__":
    export_for_powerbi()
