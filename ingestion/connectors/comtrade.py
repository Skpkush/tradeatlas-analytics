"""UN Comtrade API v1 connector — partitioned, rate-limited, API-limit-aware, full-field."""

from __future__ import annotations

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
from ingestion.schemas.records import ComtradeTradeRecord
from ingestion.validators import validate_records
from monitoring.coverage_registry import CoverageRegistry, DomainName, PartitionCoverage


class ComtradeConnector:
    """Parameterized UN Comtrade API v1 connector with automatic subdivision & checkpointing."""

    source_name = "comtrade"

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

    @property
    def _use_subscription(self) -> bool:
        return bool(self.settings.comtrade_subscription_key) and (
            not self.settings.comtrade_use_public_preview
        )

    @property
    def max_records_per_call(self) -> int:
        return 100_000 if self._use_subscription else 500

    def _endpoint(self, freq: str = "M", classification: str = "HS") -> str:
        base = (
            self.settings.comtrade_subscription_base_url
            if self._use_subscription
            else self.settings.comtrade_public_base_url
        )
        return f"{base}/{freq}/{classification}"

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._use_subscription:
            headers["Ocp-Apim-Subscription-Key"] = self.settings.comtrade_subscription_key
        return headers

    def _pace(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.min_request_interval_sec:
            time.sleep(self.min_request_interval_sec - elapsed)
        self._last_request_ts = time.monotonic()

    def fetch_partition(
        self,
        *,
        reporter_code: str = "699",
        period: str = "202401",
        cmd_codes: list[str],
        flow_code: str = "M",
        aggr_level: int = 2,
        freq: str = "M",
        classification: str = "HS",
        force: bool = False,
        client: httpx.Client | None = None,
        domain: DomainName | None = None,
    ) -> list[BatchManifest]:
        """Fetch a Comtrade partition; auto-subdivide cmd_codes if the API record limit is hit."""
        cmd_str = ",".join(cmd_codes)
        partition_key = (
            f"reporter={reporter_code}|period={period}|flow={flow_code}"
            f"|aggr={aggr_level}|cmd={cmd_str}"
        )

        if not force and self.registry.is_partition_complete(self.source_name, partition_key):
            return []

        max_recs = self.max_records_per_call
        params: dict[str, Any] = {
            "reporterCode": reporter_code,
            "period": period,
            "cmdCode": cmd_str,
            "flowCode": flow_code,
            "partner2Code": "0",
            "customsCode": "C00",
            "motCode": "0",
            "maxRecords": max_recs,
        }

        manifest = BatchManifest(
            source_name=self.source_name,
            request_parameters={
                **params,
                "freq": freq,
                "classification": classification,
                "aggr_level": aggr_level,
                "mode": "subscription" if self._use_subscription else "public_preview",
            },
            requested_period=period,
        )

        url = self._endpoint(freq=freq, classification=classification)
        owns_client = client is None
        http_client = client or httpx.Client(timeout=self.settings.http_timeout_seconds)

        try:
            self._pace()
            resp, retries = request_with_retry(
                http_client,
                "GET",
                url,
                params=params,
                headers=self._headers(),
                max_attempts=self.settings.http_max_retries,
            )
            manifest.retry_count = retries
            payload = resp.json()
            raw_records: list[dict[str, Any]] = payload.get("data", [])

            # API limit detection + automatic subdivision if multiple cmd_codes were requested
            hit_limit = len(raw_records) >= max_recs
            if hit_limit and len(cmd_codes) > 1:
                mid = len(cmd_codes) // 2
                left = self.fetch_partition(
                    reporter_code=reporter_code,
                    period=period,
                    cmd_codes=cmd_codes[:mid],
                    flow_code=flow_code,
                    aggr_level=aggr_level,
                    freq=freq,
                    classification=classification,
                    force=force,
                    client=http_client,
                    domain=domain,
                )
                right = self.fetch_partition(
                    reporter_code=reporter_code,
                    period=period,
                    cmd_codes=cmd_codes[mid:],
                    flow_code=flow_code,
                    aggr_level=aggr_level,
                    freq=freq,
                    classification=classification,
                    force=force,
                    client=http_client,
                    domain=domain,
                )
                # The combined request is superseded by its two halves
                self.registry.delete_partition(self.source_name, partition_key)
                return left + right

            valid, quarantined = validate_records(raw_records, ComtradeTradeRecord)
            manifest.quarantined_row_count = len(quarantined)

            if quarantined:
                write_quarantine_parquet(
                    quarantined,
                    self.settings.tradeatlas_bronze_dir,
                    source_name=self.source_name,
                    batch_id=manifest.batch_id,
                )

            year = period[:4]
            month = period[4:6] if len(period) >= 6 else "00"
            out_path: Path = (
                self.settings.tradeatlas_bronze_dir
                / "comtrade"
                / f"reporter={reporter_code}"
                / f"aggr={aggr_level}"
                / f"flow={flow_code}"
                / f"year={year}"
                / f"month={month}"
                / f"batch_{manifest.batch_id}.parquet"
            )
            row_count, checksum = write_bronze_parquet(
                valid,
                out_path,
                batch_id=manifest.batch_id,
                source_name=self.source_name,
                extracted_at_utc=manifest.extracted_at_utc,
            )
            unique_hashes = len({compute_record_hash(r) for r in valid})
            manifest.row_count = row_count
            manifest.file_checksum = checksum
            manifest.file_path = str(out_path) if row_count > 0 else ""
            manifest.status = (
                "partial" if hit_limit else ("success" if row_count > 0 else "empty")
            )

            self.registry.record_partition(
                PartitionCoverage(
                    source_name=self.source_name,
                    partition_key=partition_key,
                    domain=domain,
                    reporter_code=reporter_code,
                    period=period,
                    flow_code=flow_code,
                    aggr_level=aggr_level,
                    cmd_scope=cmd_str,
                    extracted_rows=row_count,
                    unique_record_hashes=unique_hashes,
                    quarantined_rows=len(quarantined),
                    api_limit_hit=hit_limit,
                    status=(
                        "TRUNCATED"
                        if hit_limit
                        else ("EXTRACTED_UNVERIFIED" if row_count > 0 else "NOT_PUBLISHED")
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
                    source_name=self.source_name,
                    partition_key=partition_key,
                    domain=domain,
                    reporter_code=reporter_code,
                    period=period,
                    flow_code=flow_code,
                    aggr_level=aggr_level,
                    cmd_scope=cmd_str,
                    status="FAILED",
                    batch_id=manifest.batch_id,
                    error_message=str(exc),
                )
            )
        finally:
            if owns_client:
                http_client.close()

        write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
        return [manifest]

    def fetch_trade(
        self,
        *,
        reporter_code: str = "699",
        period: str = "202401",
        cmd_code: str = "85,27,30",
        flow_code: str = "M",
        freq: str = "M",
        classification: str = "HS",
        max_records: int = 500,
    ) -> BatchManifest:
        """Backward-compatible wrapper around fetch_partition."""
        codes = [c.strip() for c in cmd_code.split(",") if c.strip()]
        aggr = len(codes[0]) if codes else 2
        results = self.fetch_partition(
            reporter_code=reporter_code,
            period=period,
            cmd_codes=codes,
            flow_code=flow_code,
            aggr_level=aggr,
            freq=freq,
            classification=classification,
            force=True,
        )
        return results[0]

    def fetch_data_availability(
        self,
        *,
        reporter_code: str = "699",
        freq: str = "M",
        classification: str = "HS",
        force: bool = False,
    ) -> BatchManifest:
        """Fetch UN Comtrade Data Availability metadata (published periods, release dates, classification)."""
        name = "comtrade_availability"
        partition_key = f"{name}|reporter={reporter_code}|freq={freq}|cls={classification}"
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        url = f"{self.settings.comtrade_public_da_url}/{freq}/{classification}"

        manifest = BatchManifest(
            source_name=f"reference_{name}",
            request_parameters={
                "url": url,
                "reporterCode": reporter_code,
                "freq": freq,
                "classification": classification,
            },
            requested_period="all_published",
        )
        if not force and self.registry.is_partition_complete("reference", partition_key):
            manifest.status = "success"
            return manifest

        try:
            with httpx.Client(timeout=self.settings.http_timeout_seconds) as client:
                self._pace()
                resp, retries = request_with_retry(
                    client,
                    "GET",
                    url,
                    params={"reporterCode": reporter_code},
                    headers={"Accept": "application/json"},
                    max_attempts=self.settings.http_max_retries,
                )
            manifest.retry_count = retries
            records: list[dict[str, Any]] = resp.json().get("data", [])

            out_path = (
                self.settings.tradeatlas_bronze_dir
                / "reference"
                / name
                / f"reporter={reporter_code}"
                / f"extracted_date={today}"
                / f"batch_{manifest.batch_id}.parquet"
            )
            row_count, checksum = write_bronze_parquet(
                records,
                out_path,
                batch_id=manifest.batch_id,
                source_name=manifest.source_name,
                extracted_at_utc=manifest.extracted_at_utc,
            )
            unique_hashes = len({compute_record_hash(r) for r in records})
            manifest.row_count = row_count
            manifest.file_checksum = checksum
            manifest.file_path = str(out_path) if row_count > 0 else ""
            manifest.status = "success" if row_count > 0 else "empty"

            self.registry.record_partition(
                PartitionCoverage(
                    source_name="reference",
                    partition_key=partition_key,
                    domain="reference",
                    reporter_code=reporter_code,
                    period="all_published",
                    upstream_expected_rows=len(records),
                    extracted_rows=row_count,
                    unique_record_hashes=unique_hashes,
                    status="VERIFIED" if row_count > 0 else "NOT_PUBLISHED",
                    batch_id=manifest.batch_id,
                    file_path=manifest.file_path,
                    file_checksum=checksum,
                    source_field_count=len(records[0]) if records else 0,
                )
            )
        except Exception as exc:
            manifest.status = "failed"
            manifest.error_message = str(exc)
            self.registry.record_failure(
                PartitionCoverage(
                    source_name="reference",
                    partition_key=partition_key,
                    domain="reference",
                    reporter_code=reporter_code,
                    period="all_published",
                    status="FAILED",
                    batch_id=manifest.batch_id,
                    error_message=str(exc),
                )
            )

        write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
        return manifest
