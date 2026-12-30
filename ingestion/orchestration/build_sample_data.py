"""Generate compact, schema-exact sample_data/bronze/ fixtures for GitHub Actions CI dbt builds."""

from __future__ import annotations

from pathlib import Path

import duckdb


def build_sample_data() -> None:
    con = duckdb.connect()
    out_root = Path("sample_data/bronze")

    exports = [
        # Comtrade HS2 (2025-03 & 2026-03, M & X) + Energy HS4 (2025-03 & 2026-03, M)
        (
            out_root / "comtrade" / "sample_comtrade.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/comtrade/**/*.parquet', union_by_name=true)
            WHERE CAST(period AS VARCHAR) IN ('202503', '202603')
            """,
        ),
        # Annual trade: the two years supplier ranking needs, for chips and coal plus every sector total
        (
            out_root / "comtrade_annual" / "sample_annual.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/comtrade_annual/**/*.parquet', union_by_name=true)
            WHERE refYear IN (2023, 2024) AND cmdCode IN ('TOTAL', '27', '30', '85', '2701', '8542')
            """,
        ),
        # World Bank (2025-03 & 2026-03, all 71 commodities, latest batch)
        (
            out_root / "commodity_prices" / "sample_worldbank.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/commodity_prices/**/*.parquet', union_by_name=true)
            WHERE price_month IN ('2025-03-01', '2026-03-01')
            """,
        ),
        # PortWatch ports (2 Indian ports, 45 days in 2021 + 2025 + 2026)
        (
            out_root / "portwatch" / "port_activity" / "sample_ports.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/portwatch/port_activity/**/*.parquet', union_by_name=true)
            WHERE portid IN ('port776', 'port777')
              AND ((year IN (2021, 2022) AND month = 3) OR (year IN (2025, 2026) AND month = 3))
            """,
        ),
        # PortWatch chokepoints (Hormuz + Suez, March in 2021, 2022, 2025, 2026)
        (
            out_root / "portwatch" / "chokepoint_activity" / "sample_chokepoints.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/portwatch/chokepoint_activity/**/*.parquet', union_by_name=true)
            WHERE portid IN ('chokepoint6', 'chokepoint1')
              AND year IN (2021, 2022, 2025, 2026) AND month = 3
            """,
        ),
        # Compact reference tables
        (
            out_root / "reference" / "comtrade_reporters" / "sample.parquet",
            "SELECT * FROM read_parquet('data/bronze/reference/comtrade_reporters/**/*.parquet', union_by_name=true)",
        ),
        (
            out_root / "reference" / "comtrade_partners" / "sample.parquet",
            "SELECT * FROM read_parquet('data/bronze/reference/comtrade_partners/**/*.parquet', union_by_name=true)",
        ),
        (
            out_root / "reference" / "comtrade_hs" / "sample.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/reference/comtrade_hs/**/*.parquet', union_by_name=true)
            WHERE CAST(id AS VARCHAR) IN ('27','30','85','2701','2709','2710','2711')
            """,
        ),
        (
            out_root / "reference" / "hs_correspondence" / "sample.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/reference/hs_correspondence/**/*.parquet', union_by_name=true)
            WHERE sheet_name IS NOT NULL AND LEFT(CAST(hs2022_code AS VARCHAR), 2) IN ('27','30','85')
            LIMIT 500
            """,
        ),
        (
            out_root / "reference" / "portwatch_ports_reference" / "sample.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/reference/portwatch_ports_reference/**/*.parquet', union_by_name=true)
            WHERE portid IN ('port776', 'port777')
            """,
        ),
        (
            out_root / "reference" / "portwatch_chokepoints_reference" / "sample.parquet",
            """
            SELECT * FROM read_parquet('data/bronze/reference/portwatch_chokepoints_reference/**/*.parquet', union_by_name=true)
            WHERE portid IN ('chokepoint6', 'chokepoint1')
            """,
        ),
    ]

    # Gate snapshot from the last reconciliation, so mart_data_reliability builds on sample data
    exports.append(
        (
            out_root / "ops" / "domain_gates" / "sample.parquet",
            "SELECT * FROM read_parquet('data/bronze/ops/domain_gates/*.parquet')",
        )
    )
    exports.append(
        (
            out_root / "ops" / "quarantined_records" / "sample.parquet",
            "SELECT * FROM read_parquet('data/bronze/ops/quarantined_records/*.parquet')",
        )
    )

    total_bytes = 0
    for path, query in exports:
        path.parent.mkdir(parents=True, exist_ok=True)
        con.execute(f"COPY ({query}) TO '{path.as_posix()}' (FORMAT PARQUET)")
        sz = path.stat().st_size
        total_bytes += sz
        print(f"Wrote {path} ({sz:,} bytes)")
    print(f"Total sample_data/bronze size: {total_bytes/1024:.1f} KB")
    con.close()


if __name__ == "__main__":
    build_sample_data()
