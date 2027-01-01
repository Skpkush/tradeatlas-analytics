"""Download India's monthly trade for every HS4 product in the three sectors, without an API key.

The free preview returns at most 500 rows per call. Each request therefore holds as many products as fit,
judged by how many rows they had in the month fetched before. A month and flow is saved only when all its
products have arrived, so the command can be stopped and run again at any time.
"""

from __future__ import annotations

import argparse
import time
from typing import Any

import httpx

from ingestion.config.settings import Settings, get_settings
from ingestion.manifest import (
    BatchManifest,
    compute_record_hash,
    write_bronze_parquet,
    write_manifest,
    write_quarantine_parquet,
)
from ingestion.orchestration.backfill_comtrade import (
    MVP_CHAPTERS,
    load_hs_codes_from_reference,
)
from ingestion.retry import request_with_retry
from ingestion.schemas.records import ComtradeTradeRecord
from ingestion.validators import validate_records
from monitoring.coverage_registry import (
    REFRESH_FAILED_PREFIX,
    CoverageRegistry,
    PartitionCoverage,
)

INDIA = "699"
RECORD_LIMIT = 500
TARGET_ROWS = 400
# First guess of rows per product: India sells most products to more countries than it buys them from
FIRST_GUESS = {"M": 45, "X": 110}


def plan_requests(codes: list[str], rows: dict[str, int], guess: int, target: int = TARGET_ROWS) -> list[list[str]]:
    """Group products so that each request should stay below the record limit."""
    groups: list[list[str]] = []
    total = 0
    for code in codes:
        size = rows.get(code, guess) + 2
        if not groups or total + size > target:
            groups.append([])
            total = 0
        groups[-1].append(code)
        total += size
    return groups


class ProductConnector:
    def __init__(self, settings: Settings | None = None, registry: CoverageRegistry | None = None,
                 min_request_interval_sec: float = 4.0) -> None:  # fmt: skip
        self.settings = settings or get_settings()
        self.registry = registry or CoverageRegistry()
        self.min_request_interval_sec = min_request_interval_sec
        self._last_request_ts = 0.0
        self.rows_seen: dict[str, dict[str, int]] = {"M": {}, "X": {}}

    def _request(self, client: httpx.Client, period: str, flow: str, codes: list[str]) -> list[dict[str, Any]]:
        time.sleep(max(0.0, self._last_request_ts + self.min_request_interval_sec - time.monotonic()))
        self._last_request_ts = time.monotonic()
        response, _ = request_with_retry(
            client,
            "GET",
            f"{self.settings.comtrade_public_base_url}/M/HS",
            params={
                "reporterCode": INDIA, "period": period, "cmdCode": ",".join(codes), "flowCode": flow,
                "partner2Code": "0", "customsCode": "C00", "motCode": "0", "maxRecords": RECORD_LIMIT,
            },
            headers={"Accept": "application/json"},
            # The free service often asks for a few seconds' wait, and one failure would lose the whole month
            max_attempts=self.settings.http_max_retries * 3,
        )  # fmt: skip
        rows = response.json().get("data") or []
        if len(rows) < RECORD_LIMIT:
            return rows
        if len(codes) == 1:
            raise RuntimeError(f"{codes[0]} in {period} has more rows than one free request can return")
        mid = len(codes) // 2
        return self._request(client, period, flow, codes[:mid]) + self._request(client, period, flow, codes[mid:])

    def fetch(self, period: str, flow: str, codes: list[str], client: httpx.Client, *, force: bool = False) -> str:
        """Fetch all products of one month and flow. Returns the status of the partition."""
        key = f"reporter={INDIA}|period={period}|flow={flow}|aggr=4|cmd=ALL_{len(codes)}_CODES"
        if not force and self.registry.is_partition_complete("comtrade", key):
            return "VERIFIED"
        manifest = BatchManifest(
            source_name="comtrade",
            request_parameters={"reporterCode": INDIA, "period": period, "flowCode": flow, "products": len(codes)},
            requested_period=period,
        )
        coverage = PartitionCoverage(
            source_name="comtrade", partition_key=key, domain="trade_hs4", reporter_code=INDIA, period=period,
            flow_code=flow, aggr_level=4, cmd_scope=f"{len(codes)} HS4 codes", batch_id=manifest.batch_id,
        )  # fmt: skip
        try:
            raw: list[dict[str, Any]] = []
            for group in plan_requests(codes, self.rows_seen[flow], FIRST_GUESS[flow]):
                raw += self._request(client, period, flow, group)
            if raw:
                seen = dict.fromkeys(codes, 0)
                for row in raw:
                    seen[str(row["cmdCode"])] = seen.get(str(row["cmdCode"]), 0) + 1
                self.rows_seen[flow] = seen
            valid, quarantined = validate_records(raw, ComtradeTradeRecord)
            write_quarantine_parquet(
                quarantined, self.settings.tradeatlas_bronze_dir, source_name="comtrade", batch_id=manifest.batch_id
            )
            path = (
                self.settings.tradeatlas_bronze_dir
                / "comtrade" / f"reporter={INDIA}" / "aggr=4" / f"flow={flow}"
                / f"year={period[:4]}" / f"month={period[4:]}" / f"batch_{manifest.batch_id}.parquet"
            )  # fmt: skip
            manifest.row_count, manifest.file_checksum = write_bronze_parquet(
                valid, path, batch_id=manifest.batch_id, source_name="comtrade",
                extracted_at_utc=manifest.extracted_at_utc,
            )  # fmt: skip
            manifest.quarantined_row_count = len(quarantined)
            manifest.file_path = str(path) if valid else ""
            manifest.status = "success" if valid else "empty"
            coverage.status = "EXTRACTED_UNVERIFIED" if valid else "NOT_PUBLISHED"
            coverage.extracted_rows = manifest.row_count
            coverage.unique_record_hashes = len({compute_record_hash(r) for r in valid})
            coverage.quarantined_rows = len(quarantined)
            coverage.file_path = manifest.file_path
            coverage.file_checksum = manifest.file_checksum
            coverage.source_field_count = len(valid[0]) if valid else 0
            self.registry.record_partition(coverage)
        except (httpx.HTTPError, RuntimeError) as exc:
            manifest.status = "failed"
            manifest.error_message = coverage.error_message = str(exc)
            coverage.status = "FAILED"
            self.registry.record_failure(coverage)
        write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
        return coverage.status


def run_products_backfill(
    periods: list[str] | None = None, flows: list[str] | None = None, *, force: bool = False
) -> dict[str, int]:
    """Fetch the given months, or every published month that is still missing (newest first)."""
    connector = ProductConnector()
    codes = load_hs_codes_from_reference(connector.settings.tradeatlas_bronze_dir, MVP_CHAPTERS, 4)
    parts = [p for p in connector.registry.list_partitions("comtrade") if p["domain"] == "trade_hs4"]
    outcomes: dict[str, int] = {}
    started = time.monotonic()
    with httpx.Client(timeout=connector.settings.http_timeout_seconds) as client:
        for flow in flows or ["M", "X"]:
            mine = [p for p in parts if p["flow_code"] == flow]
            stale = {p["period"] for p in mine if str(p["error_message"] or "").startswith(REFRESH_FAILED_PREFIX)}
            waiting = {p["period"] for p in mine if p["status"] in ("PENDING", "FAILED")} | stale
            for period in sorted(waiting if periods is None else periods, reverse=True):
                status = connector.fetch(period, flow, codes, client, force=force or period in stale)
                outcomes[status] = outcomes.get(status, 0) + 1
                print(f"{flow} {period}: {status} ({sum(connector.rows_seen[flow].values())} rows, {time.monotonic() - started:.0f}s)", flush=True)
                if status == "FAILED":
                    print("Stopped. Run this again later to fetch the rest.", flush=True)
                    return outcomes
    return outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flows", default="M,X")
    print(run_products_backfill(flows=parser.parse_args().flows.split(",")))
