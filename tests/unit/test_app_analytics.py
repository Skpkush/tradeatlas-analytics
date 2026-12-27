"""Unit tests for the TradeAtlas Streamlit app analytics and shock simulator."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analytics import load_gold_table, simulate_sourcing_shock


def test_simulate_sourcing_shock_exact_math() -> None:
    res = simulate_sourcing_shock(
        annual_import_usd_m=1000.0,
        partner_share_pct=60.0,
        supply_reduction_pct=30.0,
    )
    assert res.exposed_trade_usd_m == 180.0
    assert res.exposed_share_of_total_pct == 18.0
    assert "gross exposure" in res.caveat.lower()


def test_simulate_sourcing_shock_validates_bounds() -> None:
    with pytest.raises(ValueError):
        simulate_sourcing_shock(-10.0, 50.0, 20.0)
    with pytest.raises(ValueError):
        simulate_sourcing_shock(100.0, 110.0, 20.0)
    with pytest.raises(ValueError):
        simulate_sourcing_shock(100.0, 50.0, -5.0)


def test_load_gold_table_raises_helpful_error_when_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="export_gold_snapshots"):
        load_gold_table("nonexistent", data_dir=tmp_path)
