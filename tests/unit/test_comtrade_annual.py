"""Tests for the annual, all-countries UN Comtrade connector and the published-data age check."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pandas as pd
import pytest

from ingestion.config.settings import Settings
from ingestion.connectors import comtrade_annual
from ingestion.connectors.comtrade_annual import DATASETS, PRODUCTS, ComtradeAnnualConnector
from monitoring.check_published_data import find_stale_tables
from monitoring.coverage_registry import CoverageRegistry


def _row(reporter: int, cmd: str) -> dict[str, object]:
    return {
        "period": "2024", "refYear": 2024, "reporterCode": reporter, "partnerCode": 0,
        "flowCode": "X", "cmdCode": cmd, "primaryValue": 10.0,
    }  # fmt: skip


def _connector(tmp_path: Path) -> ComtradeAnnualConnector:
    return ComtradeAnnualConnector(
        Settings(tradeatlas_bronze_dir=tmp_path / "bronze", http_max_retries=1),
        CoverageRegistry(tmp_path / "reg.duckdb"),
        min_request_interval_sec=0,
    )


def _client(rows_per_code: int, seen: list[httpx.QueryParams]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params)
        rows = [_row(r, c) for c in request.url.params["cmdCode"].split(",") for r in range(1, rows_per_code + 1)]
        return httpx.Response(200, json={"count": len(rows[:500]), "data": rows[:500]})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_full_response_is_split_so_no_country_is_lost(tmp_path: Path) -> None:
    connector, seen = _connector(tmp_path), []
    manifests = connector.fetch("world_exporters", 2024, ["8542", "8517"], _client(300, seen))
    assert [p["cmdCode"] for p in seen] == ["8542,8517", "8542", "8517"]
    assert "reporterCode" not in seen[0]
    assert sum(m.row_count for m in manifests) == 600
    assert {p["status"] for p in connector.registry.list_partitions()} == {"VERIFIED"}


def test_single_product_at_the_limit_is_flagged_and_blocks_the_gate(tmp_path: Path) -> None:
    connector = _connector(tmp_path)
    connector.fetch("world_exporters", 2024, ["8542"], _client(500, []))
    assert [p["status"] for p in connector.registry.list_partitions()] == ["TRUNCATED"]
    assert connector.registry.evaluate_domain_gates()["trade_annual"]["gate"] == "BLOCKED"


def test_verified_partition_is_skipped_and_survives_a_failed_refresh(tmp_path: Path) -> None:
    connector, seen = _connector(tmp_path), []
    client = _client(3, seen)
    connector.fetch("world_exporters", 2024, ["8542"], client)
    assert connector.fetch("world_exporters", 2024, ["8542"], client) == []
    assert len(seen) == 1

    broken = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503)))
    assert connector.fetch("world_exporters", 2024, ["8542"], broken, force=True)[0].status == "failed"
    assert connector.registry.list_partitions()[0]["status"] == "VERIFIED"
    assert len(connector.registry.failed_refreshes()) == 1


def test_product_list_matches_the_dbt_seed() -> None:
    seed = pd.read_csv("dbt/seeds/product_hs4_map.csv", dtype=str)
    assert sorted(seed["hs4_code"]) == sorted(PRODUCTS)
    assert all(DATASETS[d][1] == PRODUCTS for d in ("world_exporters", "india_imports", "mirror_exports"))


@pytest.mark.parametrize(("chokepoint_end", "stale"), [("2026-12-20", []), ("2026-10-01", ["fct_chokepoint_activity"])])
def test_published_data_age_check(chokepoint_end: str, stale: list[str]) -> None:
    table = pd.DataFrame(
        {
            "gold_table_name": ["fct_bilateral_trade", "fct_commodity_price", "fct_chokepoint_activity"],
            "max_date": pd.to_datetime(["2026-08-01", "2026-11-01", chokepoint_end]),
        }
    )
    assert [m.split(":")[0] for m in find_stale_tables(table, date(2026, 12, 30))] == stale


def test_run_stops_when_the_quota_is_reached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connector, calls = _connector(tmp_path), []

    def quota(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(403, extensions={"reason_phrase": b"Quota Exceeded"})

    client = httpx.Client(transport=httpx.MockTransport(quota))
    monkeypatch.setattr(comtrade_annual, "ComtradeAnnualConnector", lambda: connector)
    monkeypatch.setattr(comtrade_annual.httpx, "Client", lambda **_k: client)
    assert comtrade_annual.run_annual_fetch([2024, 2025]) == {"failed": 1}
    assert len(calls) == 1
