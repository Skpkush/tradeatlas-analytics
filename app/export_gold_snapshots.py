"""Export curated Gold marts from DuckDB to compact Parquet files for the public Streamlit app."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
from pandas.testing import assert_frame_equal

GOLD_EXPORTS: dict[str, str] = {
    "mart_india_trade": "SELECT * FROM main_gold.mart_india_trade",
    "mart_sourcing_risk": "SELECT * FROM main_gold.mart_sourcing_risk",
    "mart_hormuz_energy_impact": "SELECT * FROM main_gold.mart_hormuz_energy_impact",
    "mart_commodity_intelligence": """
        SELECT * FROM main_gold.mart_commodity_intelligence
        WHERE price_month >= CAST('2015-01-01' AS DATE)
    """,
    "mart_maritime_structural_events": "SELECT * FROM main_gold.mart_maritime_structural_events",
    "mart_maritime_chokepoints_daily": """
        SELECT
            activity_date, facility_id, facility_name, daily_vessel_count, daily_tanker_count,
            pre_disruption_baseline_avg_vessels, rolling_30d_avg_vessels,
            structural_deviation_pct, acute_z_score, is_acute_shock,
            is_structural_disruption, structural_disruption_direction, ais_undercounting_note
        FROM main_gold.mart_maritime_disruption
        WHERE facility_type = 'chokepoint'
    """,
    "mart_data_reliability": "SELECT * FROM main_gold.mart_data_reliability",
    "mart_trade_balance": "SELECT * FROM main_gold.mart_trade_balance",
    "mart_global_trade": "SELECT * FROM main_gold.mart_global_trade",
    "mart_product_sourcing_risk": "SELECT * FROM main_gold.mart_product_sourcing_risk",
    "mart_alternative_suppliers": "SELECT * FROM main_gold.mart_alternative_suppliers",
    "mart_mirror_reconciliation": "SELECT * FROM main_gold.mart_mirror_reconciliation",
    "mart_price_import_link": "SELECT * FROM main_gold.mart_price_import_link",
    "mart_product_trade_monthly": "SELECT * FROM main_gold.mart_product_trade_monthly",
    "mart_product_partners_12m": "SELECT * FROM main_gold.mart_product_partners_12m",
    "mart_data_revisions": "SELECT * FROM main_gold.mart_data_revisions",
    "top_import_partners_annual": """
        WITH totals AS (
            SELECT ref_year, hs2_code, trade_flow_key, SUM(trade_value_usd) AS ranked_tot
            FROM main_gold.fct_bilateral_trade
            WHERE reporter_country_key = 699
              AND partner_type IN ('COUNTRY', 'TAIWAN_PROXY')
            GROUP BY 1, 2, 3
        ),
        agg AS (
            SELECT
                ref_year, hs2_code, industry_key, trade_flow_key, valuation_basis,
                partner_country_key, partner_country_name, partner_type,
                SUM(trade_value_usd) AS trade_value_usd
            FROM main_gold.fct_bilateral_trade
            WHERE reporter_country_key = 699
              AND partner_type IN ('COUNTRY', 'TAIWAN_PROXY')
            GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
        )
        SELECT
            a.*,
            (a.trade_value_usd / NULLIF(t.ranked_tot, 0)) * 100.0 AS partner_share_pct,
            ROW_NUMBER() OVER (
                PARTITION BY a.ref_year, a.hs2_code, a.trade_flow_key
                ORDER BY a.trade_value_usd DESC, a.partner_country_key, a.partner_type
            ) AS partner_rank
        FROM agg a
        JOIN totals t
          ON a.ref_year = t.ref_year
         AND a.hs2_code = t.hs2_code
         AND a.trade_flow_key = t.trade_flow_key
    """,
}


def same_data(old: pd.DataFrame, new: pd.DataFrame) -> bool:
    """True if only the row order or tiny rounding differences changed."""
    if list(old.columns) != list(new.columns) or len(old) != len(new):
        return False
    keys = sorted(new.columns, key=lambda c: new[c].dtype.kind == "f")
    try:
        assert_frame_equal(
            old.sort_values(keys, ignore_index=True),
            new.sort_values(keys, ignore_index=True),
            rtol=1e-9,
            atol=1e-6,
        )
    except AssertionError:
        return False
    return True


def export_gold_snapshots(
    db_path: Path = Path("data/warehouse/tradeatlas.duckdb"),
    out_dir: Path = Path("app/data"),
) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    counts: dict[str, int] = {}
    for name, query in GOLD_EXPORTS.items():
        out_path = out_dir / f"{name}.parquet"
        # Keep the saved file when nothing changed, so an update never looks new when it is not
        new = con.execute(query).df()
        old = con.execute(f"FROM read_parquet('{out_path.as_posix()}')").df() if out_path.exists() else None
        if old is None or not same_data(old, new):
            con.execute(f"COPY ({query}) TO '{out_path.as_posix()}' (FORMAT PARQUET)")
        cnt = con.execute(f"SELECT COUNT(*) FROM read_parquet('{out_path.as_posix()}')").fetchone()[0]
        counts[name] = int(cnt)
        print(f"Exported {out_path} ({cnt:,} rows, {out_path.stat().st_size:,} bytes)")
    con.close()
    return counts


if __name__ == "__main__":
    export_gold_snapshots()
