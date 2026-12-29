"""Executable Disaster Recovery Simulation Suite (All 6 Production Incident Scenarios)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import httpx
import pandas as pd
import pytest

from ingestion.config.settings import Settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.manifest import write_bronze_parquet
from monitoring.coverage_registry import CoverageRegistry
from monitoring.reconciliation import write_quarantine_summary


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        tradeatlas_data_dir=tmp_path / "data",
        tradeatlas_bronze_dir=tmp_path / "data" / "bronze",
        tradeatlas_duckdb_path=tmp_path / "data" / "warehouse" / "dr.duckdb",
        comtrade_subscription_key="",
        comtrade_use_public_preview=True,
        http_max_retries=3,
    )


# -----------------------------------------------------------------------------
# Incident 1: API Request Fails (503/429) -> Retry, Log, and Alert/Recover
# -----------------------------------------------------------------------------
def test_dr_1_api_failure_retries_and_logs_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda _s: None)
    attempts = {"n": 0}

    def failing_handler(_req: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(503, text="Upstream outage")

    settings = _settings(tmp_path)
    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    ct = ComtradeConnector(settings, registry, min_request_interval_sec=0.0)

    with httpx.Client(transport=httpx.MockTransport(failing_handler)) as client:
        manifests = ct.fetch_partition(
            reporter_code="699", period="202501", cmd_codes=["85"], flow_code="M", aggr_level=2, client=client
        )

    assert attempts["n"] == 3
    assert manifests[0].status == "failed"
    assert manifests[0].error_message is not None
    parts = registry.list_partitions("comtrade")
    assert parts[0]["status"] == "FAILED"


# -----------------------------------------------------------------------------
# Incident 2: Duplicate Ingestion -> Idempotent Execution (Zero Double Counting)
# -----------------------------------------------------------------------------
def test_dr_2_duplicate_ingestion_is_idempotent(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze" / "comtrade"
    rec = [{"reporterCode": 699, "partnerCode": 156, "period": "202501", "flowCode": "M", "cmdCode": "85", "primaryValue": 5000.0}]

    write_bronze_parquet(rec, bronze / "b1.parquet", batch_id="b1", source_name="comtrade", extracted_at_utc="2025-02-01T00:00:00Z")
    write_bronze_parquet(rec, bronze / "b2.parquet", batch_id="b2", source_name="comtrade", extracted_at_utc="2025-02-02T00:00:00Z")

    con = duckdb.connect()
    raw_rows = con.execute(f"SELECT COUNT(*) FROM read_parquet('{bronze.as_posix()}/*.parquet')").fetchone()[0]
    dedup_rows = con.execute(
        f"""
        WITH r AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY reporterCode, partnerCode, period, flowCode, cmdCode ORDER BY _extracted_at_utc DESC) AS rn
            FROM read_parquet('{bronze.as_posix()}/*.parquet')
        )
        SELECT COUNT(*), SUM(primaryValue) FROM r WHERE rn = 1
        """
    ).fetchone()
    con.close()

    assert raw_rows == 2
    assert dedup_rows == (1, 5000.0)


# -----------------------------------------------------------------------------
# Incident 3: Source Revises Old Data -> Versioned Update Preserves Both Versions
# -----------------------------------------------------------------------------
def test_dr_3_source_revision_preserves_version_history(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze" / "comtrade"
    v1 = [{"reporterCode": 699, "partnerCode": 156, "period": "202501", "flowCode": "M", "cmdCode": "85", "primaryValue": 120.0}]
    v2 = [{"reporterCode": 699, "partnerCode": 156, "period": "202501", "flowCode": "M", "cmdCode": "85", "primaryValue": 126.0}]

    write_bronze_parquet(v1, bronze / "b1.parquet", batch_id="b1", source_name="comtrade", extracted_at_utc="2025-03-01T00:00:00Z")
    write_bronze_parquet(v2, bronze / "b2.parquet", batch_id="b2", source_name="comtrade", extracted_at_utc="2025-03-15T00:00:00Z")

    con = duckdb.connect()
    versions = con.execute(
        f"SELECT COUNT(DISTINCT _record_hash) FROM read_parquet('{bronze.as_posix()}/*.parquet')"
    ).fetchone()[0]
    latest_val = con.execute(
        f"""
        SELECT primaryValue FROM read_parquet('{bronze.as_posix()}/*.parquet')
        ORDER BY _extracted_at_utc DESC LIMIT 1
        """
    ).fetchone()[0]
    con.close()

    assert versions == 2
    assert latest_val == 126.0


# -----------------------------------------------------------------------------
# Incident 4: Unexpected Schema Change -> Invalid Rows Quarantined, Not Dropped
# -----------------------------------------------------------------------------
def test_dr_4_schema_breaking_records_routed_to_quarantine(tmp_path: Path) -> None:
    def broken_schema_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": [
                    {"period": "202501", "reporterCode": 699, "partnerCode": 156, "flowCode": "M", "cmdCode": "85", "primaryValue": 100.0},
                    {"period": "202501", "unexpected_col": "broken_payload"},  # Missing mandatory keys
                ]
            },
        )

    settings = _settings(tmp_path)
    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    ct = ComtradeConnector(settings, registry, min_request_interval_sec=0.0)

    with httpx.Client(transport=httpx.MockTransport(broken_schema_handler)) as client:
        manifests = ct.fetch_partition(
            reporter_code="699", period="202501", cmd_codes=["85"], flow_code="M", aggr_level=2, client=client
        )

    assert manifests[0].row_count == 1
    assert manifests[0].quarantined_row_count == 1
    q_files = list((settings.tradeatlas_bronze_dir / "quarantine" / "comtrade").glob("*.parquet"))
    assert len(q_files) == 1

    # The rejected row reaches the file that dbt's quarantined_records model reads
    summary = write_quarantine_summary(settings.tradeatlas_bronze_dir)
    assert summary["source_name"].tolist() == ["comtrade"]
    assert summary["batch_id"].tolist() == [manifests[0].batch_id]
    assert "broken_payload" in summary["raw_payload"][0]


def test_quarantine_summary_keeps_its_schema_when_nothing_was_rejected(tmp_path: Path) -> None:
    write_quarantine_summary(tmp_path)
    df = pd.read_parquet(tmp_path / "ops" / "quarantined_records" / "quarantined_records.parquet")
    assert df.empty
    assert list(df.columns) == ["source_name", "batch_id", "raw_payload", "quarantine_reason", "quarantined_at_utc"]


# -----------------------------------------------------------------------------
# Incident 5: Quality Gate Failure -> Blocks Publication on Invalid Data
# -----------------------------------------------------------------------------
def test_dr_5_quality_gate_blocks_publication_on_violation(tmp_path: Path) -> None:
    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    from monitoring.coverage_registry import PartitionCoverage

    registry.record_partition(
        PartitionCoverage(
            source_name="comtrade",
            partition_key="reporter=699|period=202501|flow=M|aggr=2|cmd=85",
            aggr_level=2,
            status="TRUNCATED",
            api_limit_hit=True,
            extracted_rows=500,
            unique_record_hashes=500,
        )
    )
    gates = registry.evaluate_domain_gates()
    assert gates["trade_hs2"]["gate"] == "BLOCKED"
    assert any("TRUNCATED" in b for b in gates["trade_hs2"]["blockers"])


# -----------------------------------------------------------------------------
# Incident 6: Warehouse Unavailable -> Preserve Raw Bronze & Deterministic Replay
# -----------------------------------------------------------------------------
def test_dr_6_warehouse_unavailable_replay_from_bronze(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze" / "world_bank"
    rec = [{"price_month": "2026-11-01", "commodity_name": "Crude oil, Brent", "benchmark_price_usd": 85.4}]
    write_bronze_parquet(rec, bronze / "b1.parquet", batch_id="b1", source_name="world_bank", extracted_at_utc="2026-12-24T00:00:00Z")

    # Simulate warehouse file deletion / unavailability and deterministic rebuild from immutable Bronze
    wh_path = tmp_path / "rebuilt_warehouse.duckdb"
    con = duckdb.connect(str(wh_path))
    con.execute(
        f"CREATE TABLE silver_prices AS SELECT * FROM read_parquet('{bronze.as_posix()}/*.parquet')"
    )
    rebuilt_count = con.execute("SELECT COUNT(*) FROM silver_prices").fetchone()[0]
    con.close()

    assert rebuilt_count == 1
