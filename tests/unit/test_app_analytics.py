"""Unit tests for the TradeAtlas Streamlit app analytics and shock simulator."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app.analytics import load_gold_table, rank_products_by_replacement_difficulty, simulate_sourcing_shock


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


def test_product_ranking_uses_latest_year_and_direct_suppliers_only() -> None:
    risk = pd.DataFrame(
        {
            "ref_year": [2024, 2025, 2025, 2025],
            "hs4_code": ["A", "A", "B", "C"],
            "top_supplier_imports_usd": [999.0, 50.0, 10.0, 5.0],
        }
    )
    alternatives = pd.DataFrame(
        {
            "hs4_code": ["A", "A", "A", "B", "C"],
            "spare_exports_usd": [100.0, 1000.0, 1000.0, 100.0, 0.0],
            "is_reexport_hub": [False, True, False, False, False],
            "linked_to_top_supplier": [False, False, True, False, False],
        }
    )
    ranked = rank_products_by_replacement_difficulty(risk, alternatives).set_index("hs4_code")
    assert ranked.index.tolist() == ["C", "A", "B"]
    assert ranked.loc["A", "share_needed_pct"] == 50.0
    assert ranked.loc["B", "share_needed_pct"] == 10.0
    assert pd.isna(ranked.loc["C", "share_needed_pct"])
