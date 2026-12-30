"""Annual UN Comtrade extracts that need no API key.

One preview call returns up to 500 rows: enough for every country's exports of a couple of products.
Each dataset fixes one side of the trade, so results stay below that limit:

  global_totals   every country's trade with the world, by HS chapter
  world_exporters every country's exports of a product to the world
  india_imports   India's imports of a product, by supplier (CIF)
  mirror_exports  every country's reported exports of a product to India (FOB)
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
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
from ingestion.retry import request_with_retry
from ingestion.schemas.records import ComtradeTradeRecord
from ingestion.validators import validate_records
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage

INDIA = "699"
RECORD_LIMIT = 500
FIRST_YEAR = 2021

# Keep in step with dbt/seeds/product_hs4_map.csv
PRODUCTS = [
    "2701", "2709", "2710", "2711",  # energy
    "8471", "8507", "8517", "8534", "8541", "8542",  # electronics
    "2941", "3002", "3004",  # pharmaceuticals
    "3102", "3104", "3105",  # fertilisers
    "1511", "1512",  # edible oils
    "7108", "8708",  # gold, vehicle parts
]  # fmt: skip

# dataset: (fixed query parameters, commodity codes, codes per request)
DATASETS: dict[str, tuple[dict[str, str], list[str], int]] = {
    "global_exports": ({"partnerCode": "0", "flowCode": "X"}, ["TOTAL", "27", "30", "85"], 2),
    "global_imports": ({"partnerCode": "0", "flowCode": "M"}, ["TOTAL", "27", "30", "85"], 2),
    "world_exporters": ({"partnerCode": "0", "flowCode": "X"}, PRODUCTS, 2),
    "india_imports": ({"reporterCode": INDIA, "flowCode": "M"}, PRODUCTS, 2),
    "mirror_exports": ({"partnerCode": INDIA, "flowCode": "X"}, PRODUCTS, 3),
}


class ComtradeAnnualConnector:
    source_name = "comtrade_annual"

    def __init__(
        self,
        settings: Settings | None = None,
        registry: CoverageRegistry | None = None,
        min_request_interval_sec: float = 1.25,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or CoverageRegistry()
        self.min_request_interval_sec = min_request_interval_sec
        self._last_request_ts = 0.0

    def fetch(
        self, dataset: str, year: int, cmd_codes: list[str], client: httpx.Client, *, force: bool = False
    ) -> list[BatchManifest]:
        """Fetch one partition, splitting it when the record limit is reached."""
        fixed, _, _ = DATASETS[dataset]
        cmd = ",".join(cmd_codes)
        partition_key = f"dataset={dataset}|year={year}|cmd={cmd}"
        if not force and self.registry.is_partition_complete(self.source_name, partition_key):
            return []

        params: dict[str, Any] = {
            "period": str(year), "cmdCode": cmd, "partner2Code": "0", "customsCode": "C00", "motCode": "0",
            "maxRecords": RECORD_LIMIT, **fixed,
        }  # fmt: skip
        manifest = BatchManifest(
            source_name=self.source_name,
            request_parameters={**params, "dataset": dataset, "freq": "A"},
            requested_period=str(year),
        )
        coverage = PartitionCoverage(
            source_name=self.source_name,
            partition_key=partition_key,
            domain="trade_annual",
            reporter_code=fixed.get("reporterCode", "ALL"),
            period=str(year),
            flow_code=fixed["flowCode"],
            aggr_level=len(cmd_codes[0]) if cmd_codes[0].isdigit() else 0,
            cmd_scope=cmd,
            batch_id=manifest.batch_id,
        )
        try:
            time.sleep(max(0.0, self._last_request_ts + self.min_request_interval_sec - time.monotonic()))
            self._last_request_ts = time.monotonic()
            resp, manifest.retry_count = request_with_retry(
                client,
                "GET",
                f"{self.settings.comtrade_public_base_url}/A/HS",
                params=params,
                headers={"Accept": "application/json"},
                max_attempts=self.settings.http_max_retries,
            )
            payload = resp.json()
            raw: list[dict[str, Any]] = payload.get("data") or []
            truncated = len(raw) >= RECORD_LIMIT
            if truncated and len(cmd_codes) > 1:
                mid = len(cmd_codes) // 2
                parts = self.fetch(dataset, year, cmd_codes[:mid], client, force=force)
                parts += self.fetch(dataset, year, cmd_codes[mid:], client, force=force)
                self.registry.delete_partition(self.source_name, partition_key)
                return parts

            valid, quarantined = validate_records(raw, ComtradeTradeRecord)
            write_quarantine_parquet(
                quarantined,
                self.settings.tradeatlas_bronze_dir,
                source_name=self.source_name,
                batch_id=manifest.batch_id,
            )
            rows = [{**r, "dataset": dataset} for r in valid]
            out_path = (
                self.settings.tradeatlas_bronze_dir
                / "comtrade_annual" / f"dataset={dataset}" / f"year={year}" / f"batch_{manifest.batch_id}.parquet"
            )  # fmt: skip
            manifest.row_count, manifest.file_checksum = write_bronze_parquet(
                rows,
                out_path,
                batch_id=manifest.batch_id,
                source_name=self.source_name,
                extracted_at_utc=manifest.extracted_at_utc,
            )
            manifest.quarantined_row_count = len(quarantined)
            manifest.file_path = str(out_path) if rows else ""

            expected = payload.get("count")
            coverage.upstream_expected_rows = expected
            coverage.extracted_rows = manifest.row_count
            coverage.unique_record_hashes = len({compute_record_hash(r) for r in rows})
            coverage.quarantined_rows = len(quarantined)
            coverage.api_limit_hit = truncated
            coverage.file_path = manifest.file_path
            coverage.file_checksum = manifest.file_checksum
            coverage.source_field_count = len(valid[0]) if valid else 0
            if truncated:
                manifest.status, coverage.status = "partial", "TRUNCATED"
            elif not raw:
                manifest.status, coverage.status = "empty", "NOT_PUBLISHED"
            else:
                matches = expected == len(raw)
                coverage.status = "VERIFIED" if matches else "EXTRACTED_UNVERIFIED"
            self.registry.record_partition(coverage)
        except Exception as exc:
            manifest.status = "failed"
            manifest.error_message = coverage.error_message = str(exc)
            coverage.status = "FAILED"
            self.registry.record_failure(coverage)
        write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
        return [manifest]


def last_complete_year(today: datetime | None = None) -> int:
    return (today or datetime.now(UTC)).year - 1


def run_annual_fetch(years: list[int] | None = None, *, force: bool = False) -> dict[str, int]:
    """Fetch every dataset for ``years`` (default: 2021 to last year). Returns counts by outcome."""
    connector = ComtradeAnnualConnector()
    outcomes: dict[str, int] = {}
    with httpx.Client(timeout=connector.settings.http_timeout_seconds) as client:
        for year in years or range(FIRST_YEAR, last_complete_year() + 1):
            for dataset, (_, codes, size) in DATASETS.items():
                for i in range(0, len(codes), size):
                    for m in connector.fetch(dataset, year, codes[i : i + size], client, force=force):
                        outcomes[m.status] = outcomes.get(m.status, 0) + 1
                        if "Quota Exceeded" in (m.error_message or ""):
                            print("UN Comtrade quota reached; run this again later to fetch the rest.", flush=True)
                            return outcomes
            print(f"{year}: {outcomes}", flush=True)
    return outcomes


if __name__ == "__main__":
    run_annual_fetch()
