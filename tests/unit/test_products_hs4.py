"""Tests for the keyless HS4 product downloader and its place in the coverage checks."""

from __future__ import annotations

from pathlib import Path

import duckdb
import httpx
import pytest

from ingestion.config.settings import Settings
from ingestion.orchestration.backfill_products_hs4 import ProductConnector, plan_requests
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage

CODES = ["8517", "8541", "8542"]


def _client(rows_per_code: int, seen: list[str], broken: str | None = None) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        codes = request.url.params["cmdCode"]
        seen.append(codes)
        if broken and broken in codes:
            return httpx.Response(400)
        rows = [
            {"period": "202601", "refYear": 2026, "reporterCode": 699, "partnerCode": p, "flowCode": "M",
             "cmdCode": c, "primaryValue": 1.0}
            for c in codes.split(",") for p in range(rows_per_code)
        ]  # fmt: skip
        return httpx.Response(200, json={"data": rows[:500]})

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def connector(tmp_path: Path) -> ProductConnector:
    settings = Settings(tradeatlas_bronze_dir=tmp_path / "bronze", http_max_retries=1)
    return ProductConnector(settings, CoverageRegistry(tmp_path / "reg.duckdb"), min_request_interval_sec=0)


def test_requests_are_planned_from_known_row_counts() -> None:
    assert plan_requests(CODES, {"8517": 300, "8541": 50, "8542": 200}, guess=45) == [["8517", "8541"], ["8542"]]
    assert plan_requests(["8517"], {"8517": 900}, guess=45) == [["8517"]]


def test_full_answer_is_split_so_no_partner_is_lost(connector: ProductConnector, tmp_path: Path) -> None:
    seen: list[str] = []
    assert connector.fetch("202601", "M", CODES, _client(240, seen)) == "EXTRACTED_UNVERIFIED"
    files = (tmp_path / "bronze/comtrade").glob("**/*.parquet")
    assert sum(duckdb.sql(f"select count(*) from '{f.as_posix()}'").fetchall()[0][0] for f in files) == 720
    # The next month asks in groups that fit, because the row counts are now known
    seen.clear()
    connector.fetch("202602", "M", CODES, _client(240, seen))
    assert seen == CODES


def test_month_with_one_failed_request_saves_nothing(connector: ProductConnector, tmp_path: Path) -> None:
    connector.rows_seen["M"] = dict.fromkeys(CODES, 300)
    assert connector.fetch("202601", "M", CODES, _client(10, [], broken="8542")) == "FAILED"
    assert not list((tmp_path / "bronze/comtrade").glob("**/*.parquet"))


def test_failed_refresh_keeps_verified_month(connector: ProductConnector) -> None:
    connector.fetch("202601", "M", CODES, _client(10, []))
    registry = connector.registry
    registry.update_status_where(
        source_name="comtrade", period="202601", flow_code="M", aggr_level=4, new_status="VERIFIED"
    )
    connector.fetch("202601", "M", CODES, _client(10, [], broken="85"), force=True)
    assert registry.evaluate_domain_gates()["trade_hs4"]["gate"] == "APPROVED"
    assert len(registry.failed_refreshes()) == 1


def test_month_never_downloaded_is_not_marked_verified(tmp_path: Path) -> None:
    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    registry.record_partition(
        PartitionCoverage(source_name="comtrade", partition_key="k", period="202601", flow_code="M", aggr_level=4)
    )
    registry.update_status_where(
        source_name="comtrade", period="202601", flow_code="M", aggr_level=4, new_status="VERIFIED", skip_pending=True
    )
    assert registry.list_partitions()[0]["status"] == "PENDING"
