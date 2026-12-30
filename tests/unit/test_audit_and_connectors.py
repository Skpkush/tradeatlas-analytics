"""Comprehensive unit tests covering all 7 audit scenarios + record-hash metadata exclusion."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import httpx
import openpyxl
import pandas as pd
import pytest

from ingestion.config.settings import Settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.connectors.portwatch import PortWatchConnector
from ingestion.connectors.world_bank import WorldBankConnector, check_monthly_freshness
from ingestion.manifest import write_bronze_parquet
from ingestion.retry import request_with_retry
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage
from monitoring.reconciliation import _audit_business_key_grains


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        tradeatlas_data_dir=tmp_path / "data",
        tradeatlas_bronze_dir=tmp_path / "data" / "bronze",
        tradeatlas_duckdb_path=tmp_path / "data" / "warehouse" / "test.duckdb",
        comtrade_subscription_key="",
        comtrade_use_public_preview=True,
        worldbank_pink_sheet_url="",
        worldbank_max_stale_months=2,
    )


def _make_pink_sheet_xlsx(rows: list[list[Any]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Monthly Prices"
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# -----------------------------------------------------------------------------
# 1. Pagination (ArcGIS ObjectId keyset pagination across multiple pages)
# -----------------------------------------------------------------------------
def test_portwatch_keyset_pagination(tmp_path: Path) -> None:
    calls: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        where = params.get("where", "")
        if "ObjectId > 2" not in where:
            return httpx.Response(
                200,
                json={
                    "exceededTransferLimit": True,
                    "features": [
                        {"attributes": {"ObjectId": 1, "portid": "p1", "year": 2024, "month": 1, "day": 1}},
                        {"attributes": {"ObjectId": 2, "portid": "p1", "year": 2024, "month": 1, "day": 2}},
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "exceededTransferLimit": False,
                "features": [
                    {"attributes": {"ObjectId": 3, "portid": "p1", "year": 2024, "month": 1, "day": 3}},
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    settings = _make_settings(tmp_path)
    registry = CoverageRegistry(tmp_path / "registry.duckdb")
    pw = PortWatchConnector(settings, registry)

    with httpx.Client(transport=transport) as client:
        records, _ = pw._query_all_pages(client, "Daily_Ports_Data", where="ISO3='IND'", page_size=2)

    assert len(records) == 3
    assert [r["ObjectId"] for r in records] == [1, 2, 3]
    assert len(calls) == 2
    assert "ObjectId > 2" in calls[1]["where"]


# -----------------------------------------------------------------------------
# 2. Exactly-500-row API cap detection -> TRUNCATED status
# -----------------------------------------------------------------------------
def test_comtrade_exact_500_row_cap_marks_truncated(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        data = [
            {
                "period": "202401",
                "reporterCode": 699,
                "partnerCode": i,
                "flowCode": "M",
                "cmdCode": "85",
                "primaryValue": float(i * 10),
            }
            for i in range(500)
        ]
        return httpx.Response(200, json={"count": 500, "data": data})

    settings = _make_settings(tmp_path)
    registry = CoverageRegistry(tmp_path / "registry.duckdb")
    ct = ComtradeConnector(settings, registry, min_request_interval_sec=0.0)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        manifests = ct.fetch_partition(
            reporter_code="699",
            period="202401",
            cmd_codes=["85"],
            flow_code="M",
            aggr_level=2,
            client=client,
        )

    assert len(manifests) == 1
    assert manifests[0].status == "partial"
    parts = registry.list_partitions("comtrade")
    assert len(parts) == 1
    assert parts[0]["status"] == "TRUNCATED"
    assert parts[0]["api_limit_hit"] is True


# -----------------------------------------------------------------------------
# 3. Automatic request subdivision when multi-code batch hits 500-row cap
# -----------------------------------------------------------------------------
def test_comtrade_auto_subdivision_on_limit_hit(tmp_path: Path) -> None:
    requested_cmds: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        cmd = request.url.params.get("cmdCode", "")
        requested_cmds.append(cmd)
        if "," in cmd:
            # Simulate hitting the 500-record preview cap when multiple codes are combined
            data = [
                {
                    "period": "202401",
                    "reporterCode": 699,
                    "partnerCode": i,
                    "flowCode": "X",
                    "cmdCode": "85",
                    "primaryValue": 100.0,
                }
                for i in range(500)
            ]
            return httpx.Response(200, json={"count": 500, "data": data})
        # Individual codes return < 500 rows cleanly
        return httpx.Response(
            200,
            json={
                "count": 2,
                "data": [
                    {
                        "period": "202401",
                        "reporterCode": 699,
                        "partnerCode": 0,
                        "flowCode": "X",
                        "cmdCode": cmd,
                        "primaryValue": 500.0,
                    },
                    {
                        "period": "202401",
                        "reporterCode": 699,
                        "partnerCode": 842,
                        "flowCode": "X",
                        "cmdCode": cmd,
                        "primaryValue": 500.0,
                    },
                ],
            },
        )

    settings = _make_settings(tmp_path)
    registry = CoverageRegistry(tmp_path / "registry.duckdb")
    ct = ComtradeConnector(settings, registry, min_request_interval_sec=0.0)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        manifests = ct.fetch_partition(
            reporter_code="699",
            period="202401",
            cmd_codes=["27", "85"],
            flow_code="X",
            aggr_level=2,
            client=client,
        )

    assert requested_cmds == ["27,85", "27", "85"]
    assert len(manifests) == 2
    assert all(m.status == "success" for m in manifests)
    parts = registry.list_partitions("comtrade")
    assert len(parts) == 2
    assert all(p["status"] == "EXTRACTED_UNVERIFIED" for p in parts)
    assert all(p["api_limit_hit"] is False for p in parts)


# -----------------------------------------------------------------------------
# 4. HTTP retries on 429 / 503 with exponential backoff
# -----------------------------------------------------------------------------
def test_http_retry_recovers_from_429_and_503(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, text="Rate limited")
        if attempts["n"] == 2:
            return httpx.Response(503, text="Service unavailable")
        return httpx.Response(200, json={"ok": True})

    # Avoid slow sleep in unit tests
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda _s: None)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        resp, retry_count = request_with_retry(client, "GET", "https://example.test/api", max_attempts=3)

    assert resp.status_code == 200
    assert retry_count == 2


# -----------------------------------------------------------------------------
# 5. Checkpoint resume: skips VERIFIED, re-polls NOT_PUBLISHED & FAILED,
#    and NOT_PUBLISHED never blocks per-domain gate
# -----------------------------------------------------------------------------
def test_checkpoint_resume_and_not_published_gate_behavior(tmp_path: Path) -> None:
    registry = CoverageRegistry(tmp_path / "registry.duckdb")
    registry.record_partition(
        PartitionCoverage(
            source_name="comtrade",
            partition_key="p_verified",
            aggr_level=2,
            status="VERIFIED",
            extracted_rows=10,
            unique_record_hashes=10,
        )
    )
    registry.record_partition(
        PartitionCoverage(
            source_name="comtrade",
            partition_key="p_not_pub",
            aggr_level=2,
            status="NOT_PUBLISHED",
        )
    )
    registry.record_partition(
        PartitionCoverage(
            source_name="comtrade",
            partition_key="p_failed",
            aggr_level=4,
            status="FAILED",
        )
    )

    assert registry.is_partition_complete("comtrade", "p_verified") is True
    # NOT_PUBLISHED must be polled again on later runs!
    assert registry.is_partition_complete("comtrade", "p_not_pub") is False
    assert registry.is_partition_complete("comtrade", "p_failed") is False

    gates = registry.evaluate_domain_gates()
    # trade_hs2 has 1 VERIFIED + 1 NOT_PUBLISHED -> APPROVED!
    assert gates["trade_hs2"]["gate"] == "APPROVED"
    assert gates["trade_hs2"]["not_published"] == 1
    # trade_hs4 has 1 FAILED -> BLOCKED!
    assert gates["trade_hs4"]["gate"] == "BLOCKED"


# -----------------------------------------------------------------------------
# 6. Null preservation: World Bank '..' and blank cells stay NULL, never 0
# -----------------------------------------------------------------------------
def test_worldbank_preserves_nulls_and_never_coerces_to_zero(tmp_path: Path) -> None:
    xlsx = _make_pink_sheet_xlsx(
        [
            ["Title", "World Bank Commodity Prices", ""],
            ["", "Crude oil, average", "Copper"],
            ["", "($/bbl)", "($/mt)"],
            ["2026M11", 72.5, ".."],
            ["2026M12", None, 9100.0],
        ]
    )
    settings = _make_settings(tmp_path)
    wb = WorldBankConnector(settings, CoverageRegistry(tmp_path / "reg.duckdb"))
    recs = wb._parse_monthly_sheet(xlsx, min_year=2026)

    by_key = {(r["price_month"], r["commodity_name"]): r["benchmark_price_usd"] for r in recs}
    assert by_key[("2026-11-01", "Crude oil, average")] == 72.5
    assert by_key[("2026-11-01", "Copper")] is None
    assert by_key[("2026-12-01", "Crude oil, average")] is None
    assert by_key[("2026-12-01", "Copper")] == 9100.0


# -----------------------------------------------------------------------------
# 7. Stale source freshness failure (> 2 months behind run date)
# -----------------------------------------------------------------------------
def test_worldbank_freshness_fails_when_stale() -> None:
    ok_fresh, lag_fresh = check_monthly_freshness(
        "2026-11-01", run_date=date(2026, 12, 24), max_stale_months=2
    )
    assert ok_fresh is True
    assert lag_fresh == 1

    ok_stale, lag_stale = check_monthly_freshness(
        "2025-12-01", run_date=date(2026, 12, 24), max_stale_months=2
    )
    assert ok_stale is False
    assert lag_stale == 12


# -----------------------------------------------------------------------------
# 8. _record_hash excludes batch and extraction metadata
# -----------------------------------------------------------------------------
def test_record_hash_excludes_batch_and_extraction_metadata(tmp_path: Path) -> None:
    rec = [{"price_month": "2026-11-01", "commodity_name": "Copper", "benchmark_price_usd": 9100.0}]
    p1 = tmp_path / "b1.parquet"
    p2 = tmp_path / "b2.parquet"

    write_bronze_parquet(
        rec, p1, batch_id="batch-1", source_name="world_bank", extracted_at_utc="2026-12-01T00:00:00Z"
    )
    write_bronze_parquet(
        rec, p2, batch_id="batch-2", source_name="world_bank", extracted_at_utc="2026-12-24T00:00:00Z"
    )

    df1 = pd.read_parquet(p1)
    df2 = pd.read_parquet(p2)
    assert df1["_batch_id"].iloc[0] != df2["_batch_id"].iloc[0]
    assert df1["_extracted_at_utc"].iloc[0] != df2["_extracted_at_utc"].iloc[0]
    assert df1["_record_hash"].iloc[0] == df2["_record_hash"].iloc[0]


def test_portwatch_versions_ignore_renumbered_object_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    base = {"portid": "chokepoint1", "year": 2026, "month": 1, "n_total": 50}
    first = [base | {"day": 1, "ObjectId": 1}, base | {"day": 2, "ObjectId": 2}]
    second = [base | {"day": 1, "ObjectId": 7}, base | {"day": 2, "ObjectId": 8, "n_total": 55}]
    for batch, records in (("b1", first), ("b2", second)):
        write_bronze_parquet(
            records,
            Path("bronze/portwatch/chokepoint_activity") / f"{batch}.parquet",
            batch_id=batch,
            source_name="portwatch",
            extracted_at_utc="2026-01-03T00:00:00+00:00",
        )
    with duckdb.connect() as con:
        audit = _audit_business_key_grains(con, "bronze")
    assert audit[0]["keys_with_multiple_versions"] == 1
    assert audit[0]["sample_multi_version_keys"][0]["business_key"] == "chokepoint1|2026|1|2"
