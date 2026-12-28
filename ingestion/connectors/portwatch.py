"""IMF PortWatch ArcGIS FeatureServer connector with full pagination & upstream reconciliation."""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from pathlib import Path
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
from ingestion.schemas.records import (
    PortWatchChokepointActivityRecord,
    PortWatchPortActivityRecord,
)
from ingestion.validators import validate_records
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage

_RETRY_AFTER_PATTERN = re.compile(r"Retry after (\d+) sec", re.IGNORECASE)


class PortWatchConnector:
    """Queries IMF PortWatch daily port & chokepoint layers with deterministic pagination."""

    def __init__(
        self,
        settings: Settings | None = None,
        registry: CoverageRegistry | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or CoverageRegistry()

    def _query_json(
        self,
        client: httpx.Client,
        url: str,
        params: dict[str, Any],
        *,
        max_rate_limit_waits: int = 2,
    ) -> tuple[dict[str, Any], int]:
        """GET an ArcGIS query, honouring rate limits that arrive as an error body with HTTP 200."""
        retries = 0
        waits = 0
        while True:
            resp, http_retries = request_with_retry(
                client, "GET", url, params=params, max_attempts=self.settings.http_max_retries
            )
            retries += http_retries
            payload = resp.json()
            error = payload.get("error")
            if not error:
                return payload, retries
            if error.get("code") != 429 or waits >= max_rate_limit_waits:
                raise RuntimeError(f"PortWatch ArcGIS error: {error}")
            match = _RETRY_AFTER_PATTERN.search(str(error))
            time.sleep(min(int(match[1]) if match else 60, 120) + 1)
            waits += 1
            retries += 1

    def _get_upstream_count(
        self,
        client: httpx.Client,
        service_name: str,
        where: str,
    ) -> int | None:
        url = f"{self.settings.portwatch_base_url}/{service_name}/FeatureServer/0/query"
        payload, _ = self._query_json(client, url, {"where": where, "returnCountOnly": "true", "f": "json"})
        return int(payload["count"]) if "count" in payload else None

    def _query_all_pages(
        self,
        client: httpx.Client,
        service_name: str,
        *,
        where: str,
        page_size: int = 2000,
    ) -> tuple[list[dict[str, Any]], int]:
        """Deterministically paginate an ArcGIS FeatureServer layer using ObjectId keyset pagination."""
        url = f"{self.settings.portwatch_base_url}/{service_name}/FeatureServer/0/query"
        all_records: list[dict[str, Any]] = []
        last_oid: int | None = None
        total_retries = 0

        while True:
            page_where = f"({where}) AND ObjectId > {last_oid}" if last_oid is not None else where
            params: dict[str, Any] = {
                "where": page_where,
                "outFields": "*",
                "returnGeometry": "false",
                "orderByFields": "ObjectId ASC",
                "resultRecordCount": page_size,
                "f": "json",
            }
            payload, retries = self._query_json(client, url, params)
            total_retries += retries
            features = payload.get("features", [])
            if not features:
                break
            attrs = [f.get("attributes", {}) for f in features]
            all_records.extend(attrs)
            max_oid = attrs[-1].get("ObjectId")
            if max_oid is None or (len(features) < page_size and not payload.get("exceededTransferLimit")):
                break
            last_oid = int(max_oid)

        return all_records, total_retries

    def backfill_port_activity_by_year(
        self,
        *,
        iso3: str = "IND",
        start_year: int = 2021,
        end_year: int | None = None,
        force: bool = False,
        refresh_from_year: int | None = None,
    ) -> list[BatchManifest]:
        """Backfill complete daily port activity for a country, partitioned by year.

        Verified years are skipped unless ``force`` is set or the year is >= ``refresh_from_year``
        (years that are still receiving new daily data upstream).
        """
        end_year = end_year or datetime.now(UTC).year
        source_name = "portwatch_port_activity"
        manifests: list[BatchManifest] = []

        with httpx.Client(timeout=self.settings.http_timeout_seconds) as client:
            for year in range(start_year, end_year + 1):
                partition_key = f"ISO3={iso3}|year={year}"
                still_open = refresh_from_year is not None and year >= refresh_from_year
                if (
                    not force
                    and not still_open
                    and self.registry.is_partition_complete(source_name, partition_key)
                ):
                    continue

                where = f"ISO3='{iso3}' AND year={year}"
                manifest = BatchManifest(
                    source_name=source_name,
                    request_parameters={"where": where, "iso3": iso3, "year": year},
                    requested_period=str(year),
                )
                try:
                    expected_count = self._get_upstream_count(client, "Daily_Ports_Data", where)
                    raw_records, retries = self._query_all_pages(
                        client, "Daily_Ports_Data", where=where
                    )
                    manifest.retry_count = retries
                    valid, quarantined = validate_records(raw_records, PortWatchPortActivityRecord)
                    manifest.quarantined_row_count = len(quarantined)

                    if quarantined:
                        write_quarantine_parquet(
                            quarantined,
                            self.settings.tradeatlas_bronze_dir,
                            source_name=source_name,
                            batch_id=manifest.batch_id,
                        )

                    out_path: Path = (
                        self.settings.tradeatlas_bronze_dir
                        / "portwatch"
                        / "port_activity"
                        / f"country={iso3}"
                        / f"year={year}"
                        / f"batch_{manifest.batch_id}.parquet"
                    )
                    row_count, checksum = write_bronze_parquet(
                        valid,
                        out_path,
                        batch_id=manifest.batch_id,
                        source_name=source_name,
                        extracted_at_utc=manifest.extracted_at_utc,
                    )
                    unique_hashes = len({compute_record_hash(r) for r in valid})
                    manifest.row_count = row_count
                    manifest.file_checksum = checksum
                    manifest.file_path = str(out_path) if row_count > 0 else ""
                    manifest.status = "success" if row_count > 0 else "empty"

                    mismatch = (
                        expected_count is not None
                        and (row_count + len(quarantined)) != expected_count
                    )
                    self.registry.record_partition(
                        PartitionCoverage(
                            source_name=source_name,
                            partition_key=partition_key,
                            domain="maritime",
                            reporter_code=iso3,
                            period=str(year),
                            upstream_expected_rows=expected_count,
                            extracted_rows=row_count,
                            unique_record_hashes=unique_hashes,
                            quarantined_rows=len(quarantined),
                            api_limit_hit=mismatch,
                            status=(
                                "TRUNCATED"
                                if mismatch
                                else ("VERIFIED" if row_count > 0 else "NOT_PUBLISHED")
                            ),
                            batch_id=manifest.batch_id,
                            file_path=manifest.file_path,
                            file_checksum=checksum,
                            source_field_count=len(valid[0]) if valid else 0,
                        )
                    )
                except Exception as exc:
                    manifest.status = "failed"
                    manifest.error_message = str(exc)
                    self.registry.record_failure(
                        PartitionCoverage(
                            source_name=source_name,
                            partition_key=partition_key,
                            domain="maritime",
                            reporter_code=iso3,
                            period=str(year),
                            status="FAILED",
                            batch_id=manifest.batch_id,
                            error_message=str(exc),
                        )
                    )
                write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
                manifests.append(manifest)
        return manifests

    def backfill_chokepoint_activity_by_year(
        self,
        *,
        start_year: int = 2021,
        end_year: int | None = None,
        force: bool = False,
        refresh_from_year: int | None = None,
    ) -> list[BatchManifest]:
        """Backfill complete daily maritime chokepoint activity, partitioned by year.

        Verified years are skipped unless ``force`` is set or the year is >= ``refresh_from_year``
        (years that are still receiving new daily data upstream).
        """
        end_year = end_year or datetime.now(UTC).year
        source_name = "portwatch_chokepoint_activity"
        manifests: list[BatchManifest] = []

        with httpx.Client(timeout=self.settings.http_timeout_seconds) as client:
            for year in range(start_year, end_year + 1):
                partition_key = f"chokepoints|year={year}"
                still_open = refresh_from_year is not None and year >= refresh_from_year
                if (
                    not force
                    and not still_open
                    and self.registry.is_partition_complete(source_name, partition_key)
                ):
                    continue

                where = f"year={year}"
                manifest = BatchManifest(
                    source_name=source_name,
                    request_parameters={"where": where, "year": year},
                    requested_period=str(year),
                )
                try:
                    expected_count = self._get_upstream_count(
                        client, "Daily_Chokepoints_Data", where
                    )
                    raw_records, retries = self._query_all_pages(
                        client, "Daily_Chokepoints_Data", where=where
                    )
                    manifest.retry_count = retries
                    valid, quarantined = validate_records(
                        raw_records, PortWatchChokepointActivityRecord
                    )
                    manifest.quarantined_row_count = len(quarantined)

                    if quarantined:
                        write_quarantine_parquet(
                            quarantined,
                            self.settings.tradeatlas_bronze_dir,
                            source_name=source_name,
                            batch_id=manifest.batch_id,
                        )

                    out_path: Path = (
                        self.settings.tradeatlas_bronze_dir
                        / "portwatch"
                        / "chokepoint_activity"
                        / f"year={year}"
                        / f"batch_{manifest.batch_id}.parquet"
                    )
                    row_count, checksum = write_bronze_parquet(
                        valid,
                        out_path,
                        batch_id=manifest.batch_id,
                        source_name=source_name,
                        extracted_at_utc=manifest.extracted_at_utc,
                    )
                    unique_hashes = len({compute_record_hash(r) for r in valid})
                    manifest.row_count = row_count
                    manifest.file_checksum = checksum
                    manifest.file_path = str(out_path) if row_count > 0 else ""
                    manifest.status = "success" if row_count > 0 else "empty"

                    mismatch = (
                        expected_count is not None
                        and (row_count + len(quarantined)) != expected_count
                    )
                    self.registry.record_partition(
                        PartitionCoverage(
                            source_name=source_name,
                            partition_key=partition_key,
                            domain="maritime",
                            period=str(year),
                            upstream_expected_rows=expected_count,
                            extracted_rows=row_count,
                            unique_record_hashes=unique_hashes,
                            quarantined_rows=len(quarantined),
                            api_limit_hit=mismatch,
                            status=(
                                "TRUNCATED"
                                if mismatch
                                else ("VERIFIED" if row_count > 0 else "NOT_PUBLISHED")
                            ),
                            batch_id=manifest.batch_id,
                            file_path=manifest.file_path,
                            file_checksum=checksum,
                            source_field_count=len(valid[0]) if valid else 0,
                        )
                    )
                except Exception as exc:
                    manifest.status = "failed"
                    manifest.error_message = str(exc)
                    self.registry.record_failure(
                        PartitionCoverage(
                            source_name=source_name,
                            partition_key=partition_key,
                            domain="maritime",
                            period=str(year),
                            status="FAILED",
                            batch_id=manifest.batch_id,
                            error_message=str(exc),
                        )
                    )
                write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
                manifests.append(manifest)
        return manifests
