"""World Bank Commodity Markets ('Pink Sheet') connector — dynamic discovery & freshness checks."""

from __future__ import annotations

import io
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

from ingestion.config.settings import Settings, get_settings
from ingestion.manifest import (
    BatchManifest,
    compute_record_hash,
    write_bronze_parquet,
    write_manifest,
    write_quarantine_parquet,
)
from ingestion.retry import request_with_retry
from ingestion.schemas.records import WorldBankPriceRecord
from ingestion.validators import validate_records
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage

PERIOD_PATTERN = re.compile(r"^(\d{4})M(\d{2})$")
XLSX_LINK_PATTERN = re.compile(
    r'https://thedocs\.worldbank\.org/[^"\'\s<>]+CMO-Historical-Data-Monthly\.xlsx',
    re.IGNORECASE,
)


def check_monthly_freshness(
    latest_month_iso: str,
    run_date: date | None = None,
    max_stale_months: int = 2,
) -> tuple[bool, int]:
    """Return (is_fresh, lag_months). Fails if latest_month is > max_stale_months behind run_date."""
    ref_date = run_date or datetime.now(UTC).date()
    latest = date.fromisoformat(latest_month_iso)
    lag_months = (ref_date.year - latest.year) * 12 + (ref_date.month - latest.month)
    return (lag_months <= max_stale_months), lag_months


class WorldBankConnector:
    """Dynamically discovers and ingests the current World Bank Pink Sheet monthly price history."""

    source_name = "world_bank"

    def __init__(
        self,
        settings: Settings | None = None,
        registry: CoverageRegistry | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or CoverageRegistry()

    def discover_latest_url(self, client: httpx.Client) -> str:
        """Fetch the World Bank Commodity Markets page and extract the current monthly XLSX link."""
        resp, _ = request_with_retry(
            client,
            "GET",
            self.settings.worldbank_commodity_markets_page_url,
            max_attempts=self.settings.http_max_retries,
        )
        matches = XLSX_LINK_PATTERN.findall(resp.text)
        if not matches:
            raise RuntimeError(
                f"Could not discover CMO-Historical-Data-Monthly.xlsx link on "
                f"{self.settings.worldbank_commodity_markets_page_url}"
            )
        return matches[0]

    def _parse_monthly_sheet(
        self,
        excel_bytes: bytes,
        min_year: int = 1960,
    ) -> list[dict[str, Any]]:
        raw_df = pd.read_excel(
            io.BytesIO(excel_bytes),
            sheet_name="Monthly Prices",
            header=None,
            engine="openpyxl",
        )

        data_start_idx: int | None = None
        for idx, val in enumerate(raw_df.iloc[:, 0]):
            if isinstance(val, str) and PERIOD_PATTERN.match(val.strip()):
                data_start_idx = idx
                break

        if data_start_idx is None or data_start_idx < 2:
            raise ValueError("Unable to locate YYYYMmm period rows in 'Monthly Prices' sheet")

        name_row = raw_df.iloc[data_start_idx - 2].tolist()
        unit_row = raw_df.iloc[data_start_idx - 1].tolist()

        records: list[dict[str, Any]] = []
        for idx in range(data_start_idx, len(raw_df)):
            raw_period = str(raw_df.iloc[idx, 0]).strip()
            match = PERIOD_PATTERN.match(raw_period)
            if not match:
                continue
            year, month = int(match.group(1)), int(match.group(2))
            if year < min_year:
                continue
            price_month = f"{year:04d}-{month:02d}-01"

            for col_idx in range(1, raw_df.shape[1]):
                commodity = name_row[col_idx]
                if pd.isna(commodity) or not str(commodity).strip():
                    continue
                unit = unit_row[col_idx]
                val = raw_df.iloc[idx, col_idx]
                # Never replace missing ('..', '…', blank) with 0 — preserve None/NULL
                numeric_val: float | None = None
                if pd.notna(val):
                    try:
                        numeric_val = float(val)
                    except (TypeError, ValueError):
                        numeric_val = None

                records.append(
                    {
                        "price_month": price_month,
                        "raw_period": raw_period,
                        "commodity_name": str(commodity).strip(),
                        "price_unit": None if pd.isna(unit) else str(unit).strip(),
                        "benchmark_price_usd": numeric_val,
                    }
                )
        return records

    def fetch_monthly_prices(
        self,
        *,
        min_year: int = 1960,
        force: bool = False,
        run_date: date | None = None,
    ) -> BatchManifest:
        """Discover current Pink Sheet URL, ingest as a new immutable batch, and verify freshness."""
        partition_key = f"monthly_prices|min_year={min_year}"
        manifest = BatchManifest(
            source_name=self.source_name,
            request_parameters={"min_year": min_year, "dynamic_discovery": True},
            requested_period=f"{min_year}-present",
        )

        if not force and self.registry.is_partition_complete(self.source_name, partition_key):
            manifest.status = "success"
            return manifest

        try:
            with httpx.Client(
                timeout=self.settings.http_timeout_seconds,
                follow_redirects=True,
            ) as client:
                url = (
                    self.settings.worldbank_pink_sheet_url.strip()
                    or self.discover_latest_url(client)
                )
                manifest.request_parameters["resolved_url"] = url
                resp, retries = request_with_retry(
                    client,
                    "GET",
                    url,
                    max_attempts=self.settings.http_max_retries,
                )

            manifest.retry_count = retries
            manifest.source_publication_date = resp.headers.get("Last-Modified")

            parsed = self._parse_monthly_sheet(resp.content, min_year=min_year)
            valid, quarantined = validate_records(parsed, WorldBankPriceRecord)
            manifest.quarantined_row_count = len(quarantined)

            if quarantined:
                write_quarantine_parquet(
                    quarantined,
                    self.settings.tradeatlas_bronze_dir,
                    source_name=self.source_name,
                    batch_id=manifest.batch_id,
                )

            today = datetime.now(UTC).strftime("%Y-%m-%d")
            out_path: Path = (
                self.settings.tradeatlas_bronze_dir
                / "commodity_prices"
                / f"extracted_date={today}"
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
            latest_month = max((r["price_month"] for r in valid), default="")

            is_fresh, lag_months = (
                check_monthly_freshness(
                    latest_month,
                    run_date=run_date,
                    max_stale_months=self.settings.worldbank_max_stale_months,
                )
                if latest_month
                else (False, 999)
            )
            manifest.request_parameters["latest_price_month"] = latest_month
            manifest.request_parameters["freshness_lag_months"] = lag_months
            manifest.row_count = row_count
            manifest.file_checksum = checksum
            manifest.file_path = str(out_path) if row_count > 0 else ""

            if row_count == 0:
                manifest.status = "empty"
                reg_status = "NOT_PUBLISHED"
                err_msg = "No monthly price rows parsed from workbook."
            elif not is_fresh:
                manifest.status = "failed"
                reg_status = "FAILED"
                err_msg = (
                    f"Freshness check failed: latest price_month={latest_month} is "
                    f"{lag_months} months behind run_date (max allowed: "
                    f"{self.settings.worldbank_max_stale_months} months)."
                )
                manifest.error_message = err_msg
            else:
                manifest.status = "success"
                reg_status = "VERIFIED"
                err_msg = None

            self.registry.record_partition(
                PartitionCoverage(
                    source_name=self.source_name,
                    partition_key=partition_key,
                    domain="commodity",
                    period=f"{min_year}..{latest_month}",
                    upstream_expected_rows=len(parsed),
                    extracted_rows=row_count,
                    unique_record_hashes=unique_hashes,
                    quarantined_rows=len(quarantined),
                    status=reg_status,
                    batch_id=manifest.batch_id,
                    file_path=manifest.file_path,
                    file_checksum=checksum,
                    source_field_count=len(valid[0]) if valid else 0,
                    error_message=err_msg,
                )
            )
        except Exception as exc:
            manifest.status = "failed"
            manifest.error_message = str(exc)
            self.registry.record_partition(
                PartitionCoverage(
                    source_name=self.source_name,
                    partition_key=partition_key,
                    domain="commodity",
                    period=f"{min_year}-latest",
                    status="FAILED",
                    batch_id=manifest.batch_id,
                    error_message=str(exc),
                )
            )

        write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
        return manifest
