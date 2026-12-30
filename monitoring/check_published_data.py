"""Fail when the published app snapshots are older than their source normally allows."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd

RELIABILITY = Path("app/data/mart_data_reliability.parquet")
# Normal publication delay of each source plus time to refresh
MAX_AGE_DAYS = {"fct_bilateral_trade": 200, "fct_commodity_price": 80, "fct_chokepoint_activity": 30}


def find_stale_tables(reliability: pd.DataFrame, today: date) -> list[str]:
    latest = reliability.set_index("gold_table_name")["max_date"]
    messages = []
    for table, limit in MAX_AGE_DAYS.items():
        age = (today - pd.Timestamp(latest[table]).date()).days
        if age > limit:
            messages.append(f"{table}: data ends {age} days ago (limit {limit})")
    return messages


if __name__ == "__main__":
    stale = find_stale_tables(pd.read_parquet(RELIABILITY), date.today())
    print("\n".join(stale) or "Published data is current.")
    sys.exit(1 if stale else 0)
