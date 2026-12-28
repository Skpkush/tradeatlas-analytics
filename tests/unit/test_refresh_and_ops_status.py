"""Tests for incremental refresh selection, published gates, and measured ops status."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
import pandas as pd
import pytest

from ingestion.config.settings import Settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.connectors.portwatch import PortWatchConnector
from ingestion.orchestration.backfill_reference_wb_pw import first_open_year
from ingestion.orchestration.refresh_comtrade import find_periods_to_refresh
from ingestion.orchestration.run_pipeline import check_published_gates
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage
from monitoring.ops_status import append_run, build_ops_status, read_dbt_test_results


def test_first_open_year_covers_late_revisions_in_january() -> None:
    assert first_open_year(date(2027, 1, 15)) == 2026
    assert first_open_year(date(2026, 12, 28)) == 2026


def test_portwatch_refetches_open_year_but_skips_closed_year(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    for year in (2025, 2026):
        registry.record_partition(
            PartitionCoverage(
                source_name="portwatch_chokepoint_activity",
                partition_key=f"chokepoints|year={year}",
                status="VERIFIED",
            )
        )
    pw = PortWatchConnector(Settings(tradeatlas_bronze_dir=tmp_path / "bronze"), registry)
    queried: list[str] = []
    monkeypatch.setattr(pw, "_get_upstream_count", lambda _c, _s, where: queried.append(where) or 0)
    monkeypatch.setattr(pw, "_query_all_pages", lambda *_a, **_k: ([], 0))

    pw.backfill_chokepoint_activity_by_year(start_year=2025, end_year=2026)
    assert queried == []
    pw.backfill_chokepoint_activity_by_year(start_year=2025, end_year=2026, refresh_from_year=2026)
    assert queried == ["year=2026"]


def test_comtrade_refresh_selects_new_revised_and_failed_periods(tmp_path: Path) -> None:
    da_dir = tmp_path / "reference" / "comtrade_availability"
    trade_dir = tmp_path / "comtrade"
    da_dir.mkdir(parents=True)
    trade_dir.mkdir()
    released = {
        "202601": "2026-03-01T00:00:00.12",  # loaded after release: up to date
        "202602": "2026-12-01T00:00:00.5833333",  # revised after load
        "202603": "2026-05-01T00:00:00",  # export flow never loaded
        "202604": "2026-06-01T00:00:00",  # loaded, but registry says FAILED
        "202605": "2026-07-01T00:00:00",  # never loaded
    }
    pd.DataFrame(
        [
            {"reporterCode": 699, "period": p, "lastReleased": r, "_extracted_at_utc": "2026-12-24"}
            for p, r in released.items()
        ]
    ).to_parquet(da_dir / "da.parquet")
    pd.DataFrame(
        [
            {
                "reporterCode": 699,
                "period": p,
                "flowCode": f,
                "cmdCode": "27",
                "_extracted_at_utc": "2026-08-01T00:00:00.123456+00:00",
            }
            for p, f in [
                ("202601", "M"), ("202601", "X"), ("202602", "M"), ("202602", "X"),
                ("202603", "M"), ("202604", "M"), ("202604", "X"),
            ]
        ]
    ).to_parquet(trade_dir / "t.parquet")
    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    registry.record_partition(
        PartitionCoverage(
            source_name="comtrade", partition_key="p", aggr_level=2, period="202604", status="FAILED"
        )
    )

    periods = find_periods_to_refresh(
        tmp_path, registry, aggr_level=2, domain="trade_hs2", flows=["M", "X"]
    )
    assert periods == ["202602", "202603", "202604", "202605"]


def test_subdivision_removes_superseded_parent_and_keeps_domain(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        cmd = request.url.params["cmdCode"]
        n = 500 if "," in cmd else 1
        row = {"period": "202609", "reporterCode": 699, "flowCode": "M", "cmdCode": cmd[:4], "primaryValue": 1.0}
        return httpx.Response(200, json={"data": [{**row, "partnerCode": i} for i in range(n)]})

    registry = CoverageRegistry(tmp_path / "reg.duckdb")
    parent = "reporter=699|period=202609|flow=M|aggr=4|cmd=2701,2709"
    registry.record_partition(
        PartitionCoverage(source_name="comtrade", partition_key=parent, status="FAILED")
    )
    settings = Settings(tradeatlas_bronze_dir=tmp_path / "bronze", comtrade_subscription_key="")
    ct = ComtradeConnector(settings, registry, min_request_interval_sec=0.0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        ct.fetch_partition(
            period="202609",
            cmd_codes=["2701", "2709"],
            aggr_level=4,
            client=client,
            domain="trade_hs4_energy",
        )
    parts = registry.list_partitions("comtrade")
    assert parent not in {p["partition_key"] for p in parts}
    assert [p["domain"] for p in parts] == ["trade_hs4_energy"] * 2


def _gate(status: str, verified: int = 1, total: int = 1, not_published: int = 0) -> dict[str, object]:
    return {
        "gate": status,
        "blockers": [] if status == "APPROVED" else ["1 FAILED partition(s)"],
        "verified": verified,
        "total_partitions": total,
        "not_published": not_published,
    }


def test_blocked_published_domain_stops_pipeline_but_unmodelled_domain_does_not() -> None:
    gates = {d: _gate("APPROVED") for d in ("maritime", "commodity", "trade_hs2", "trade_hs4_energy")}
    gates["trade_hs6"] = _gate("BLOCKED")
    check_published_gates(gates)
    gates["maritime"] = _gate("BLOCKED")
    with pytest.raises(RuntimeError, match="maritime"):
        check_published_gates(gates)


def test_ops_status_reports_measured_values_and_leaves_unknown_blank(tmp_path: Path) -> None:
    history = tmp_path / "runs.jsonl"
    append_run({"status": "FAILED", "completed_at_utc": "t1"}, history)
    runs = append_run({"status": "SUCCESS", "completed_at_utc": "t2"}, history)
    gates = {"trade_hs2": _gate("APPROVED", 164, 172, 8), "trade_hs4": _gate("BLOCKED", 0, 144, 8)}

    row = build_ops_status(runs, gates, (198, 199)).iloc[0]
    assert (row["pipeline_runs_succeeded"], row["pipeline_runs_total"]) == (1, 2)
    assert (row["dbt_tests_passed"], row["dbt_tests_total"]) == (198, 199)
    assert (row["trade_partitions_verified"], row["trade_partitions_published"]) == (164, 300)

    unknown = build_ops_status(runs, None, None).iloc[0]
    assert pd.isna(unknown["dbt_tests_passed"]) and pd.isna(unknown["trade_partitions_verified"])


def test_stale_dbt_results_are_ignored(tmp_path: Path) -> None:
    path = tmp_path / "run_results.json"
    results = [
        {"unique_id": "test.a", "status": "pass"},
        {"unique_id": "test.b", "status": "fail"},
        {"unique_id": "model.c", "status": "success"},
    ]
    path.write_text(json.dumps({"results": results}), encoding="utf-8")
    assert read_dbt_test_results(path, not_before=0) == (1, 2)
    assert read_dbt_test_results(path, not_before=path.stat().st_mtime + 10) is None


def test_portwatch_waits_out_rate_limit_returned_with_http_200(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limited = {"error": {"code": 429, "message": "Too many requests.", "details": ["Retry after 60 sec."]}}
    bodies = [limited, {"features": [{"attributes": {"ObjectId": 1}}]}]
    sleeps: list[float] = []
    monkeypatch.setattr("ingestion.connectors.portwatch.time.sleep", sleeps.append)
    pw = PortWatchConnector(
        Settings(tradeatlas_bronze_dir=tmp_path), CoverageRegistry(tmp_path / "reg.duckdb")
    )
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json=bodies.pop(0)))
    with httpx.Client(transport=transport) as client:
        records, retries = pw._query_all_pages(client, "Daily_Ports_Data", where="year=2026")
    assert records == [{"ObjectId": 1}]
    assert (sleeps, retries) == ([61], 1)


def test_failed_refresh_keeps_verified_data_but_failed_first_load_blocks(tmp_path: Path) -> None:
    registry = CoverageRegistry(tmp_path / "reg.duckdb")

    def failure(key: str) -> PartitionCoverage:
        return PartitionCoverage(
            source_name="portwatch_port_activity", partition_key=key, status="FAILED", error_message="429"
        )

    registry.record_partition(failure("old").model_copy(update={"status": "VERIFIED", "extracted_rows": 7}))
    registry.record_failure(failure("old"))
    assert registry.evaluate_domain_gates()["maritime"]["gate"] == "APPROVED"
    assert registry.failed_refreshes() == ["portwatch_port_activity|old: Refresh failed: 429"]

    registry.record_failure(failure("new"))
    assert registry.evaluate_domain_gates()["maritime"]["gate"] == "BLOCKED"
