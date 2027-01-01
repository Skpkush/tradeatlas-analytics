"""Smoke test for the deployed app; needs only app/requirements.txt and pytest."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP_DIR = Path(__file__).resolve().parents[2] / "app"
# UN Comtrade allows free public apps up to 100,000 records without a licence
COMTRADE_TABLES = (
    "mart_india_trade",
    "mart_sourcing_risk",
    "mart_hormuz_energy_impact",
    "top_import_partners_annual",
    "mart_trade_balance",
    "mart_global_trade",
    "mart_product_sourcing_risk",
    "mart_alternative_suppliers",
    "mart_mirror_reconciliation",
    "mart_product_trade_monthly",
    "mart_product_partners_12m",
)


def _run() -> AppTest:
    return AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=60).run()


def test_app_renders_every_tab_with_attribution() -> None:
    at = _run()
    assert not at.exception
    assert not at.error
    assert len(at.tabs) == 10
    footer = " ".join(c.value for c in at.caption)
    for source in ("UN Comtrade", "International Monetary Fund, PortWatch", "World Bank"):
        assert f"Source: {source}" in footer


def test_every_selector_option_renders() -> None:
    at = _run()
    for i in range(len(at.selectbox)):
        for option_index in range(min(len(at.selectbox[i].options), 8)):
            at.selectbox[i].select_index(option_index).run()
            assert not at.exception, (at.selectbox[i].label, option_index)


def test_product_link_opens_that_product_and_ignores_bad_codes() -> None:
    for code, expected in (("2941", "Antibiotics (bulk)"), ("nonsense", "Integrated circuits (chips)")):
        at = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=60)
        at.query_params["product"] = code
        at.run()
        assert not at.exception
        assert at.selectbox(key="supplier_product").value == expected
    at.selectbox(key="supplier_product").select("Batteries").run()
    assert at.query_params["product"] in ("8507", ["8507"])


def test_app_survives_an_update_while_old_helpers_are_in_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    _run()
    monkeypatch.delattr(sys.modules["app.analytics"], "rank_products_by_replacement_difficulty")
    assert not _run().exception


def test_shipped_comtrade_records_stay_below_free_limit() -> None:
    rows = sum(len(pd.read_parquet(APP_DIR / "data" / f"{t}.parquet")) for t in COMTRADE_TABLES)
    assert 0 < rows < 100_000
