"""Reference datasets connector (UN Comtrade reference tables + IMF PortWatch ports & chokepoints)."""

from __future__ import annotations

import io
from datetime import UTC, datetime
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
)
from ingestion.retry import request_with_retry
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage

COMTRADE_REF_BASE = "https://comtradeapi.un.org/files/v1/app/reference"

# Standard UN Comtrade public reference files
COMTRADE_REF_TABLES: dict[str, str] = {
    "comtrade_reporters": f"{COMTRADE_REF_BASE}/Reporters.json",
    "comtrade_partners": f"{COMTRADE_REF_BASE}/partnerAreas.json",
    "comtrade_hs": f"{COMTRADE_REF_BASE}/HS.json",
    "comtrade_flows": f"{COMTRADE_REF_BASE}/tradeflow.json",
    "comtrade_qty_units": f"{COMTRADE_REF_BASE}/qtyUnitCode.json",
    "comtrade_customs": f"{COMTRADE_REF_BASE}/customsCode.json",
    "comtrade_mot": f"{COMTRADE_REF_BASE}/motCode.json",
}


class ReferenceConnector:
    """Ingests complete country, commodity, classification, port, and chokepoint reference datasets."""

    def __init__(
        self,
        settings: Settings | None = None,
        registry: CoverageRegistry | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.registry = registry or CoverageRegistry()

    def _discover_comtrade_ref_urls(self, client: httpx.Client) -> dict[str, str]:
        """Try ListofReferences.json to resolve exact upstream filenames for Comtrade metadata."""
        resolved = dict(COMTRADE_REF_TABLES)
        try:
            resp, _ = request_with_retry(
                client,
                "GET",
                f"{COMTRADE_REF_BASE}/ListofReferences.json",
                max_attempts=2,
            )
            items = resp.json().get("results", [])
            for item in items:
                cat = str(item.get("category", "")).lower()
                uri = str(item.get("fileuri", ""))
                if not uri:
                    continue
                if "flow" in cat:
                    resolved["comtrade_flows"] = uri
                elif "quantity" in cat or "qty" in cat:
                    resolved["comtrade_qty_units"] = uri
                elif "customs" in cat:
                    resolved["comtrade_customs"] = uri
                elif "transport" in cat or "mot" in cat:
                    resolved["comtrade_mot"] = uri
        except Exception:
            pass
        return resolved

    def fetch_comtrade_references(self, *, force: bool = False) -> list[BatchManifest]:
        """Fetch all UN Comtrade reference tables into bronze/reference/."""
        manifests: list[BatchManifest] = []
        today = datetime.now(UTC).strftime("%Y-%m-%d")

        with httpx.Client(
            timeout=self.settings.http_timeout_seconds,
            follow_redirects=True,
        ) as client:
            urls = self._discover_comtrade_ref_urls(client)
            for name, url in urls.items():
                partition_key = f"{name}|full"
                if not force and self.registry.is_partition_complete("reference", partition_key):
                    continue

                manifest = BatchManifest(
                    source_name=f"reference_{name}",
                    request_parameters={"url": url},
                    requested_period="reference_latest",
                )
                try:
                    resp, retries = request_with_retry(
                        client,
                        "GET",
                        url,
                        max_attempts=self.settings.http_max_retries,
                    )
                    manifest.retry_count = retries
                    payload = resp.json()
                    raw_records: list[dict[str, Any]] = (
                        payload.get("results", [])
                        if isinstance(payload, dict)
                        else list(payload)
                    )
                    # Normalize nested or scalar entries into flat dicts
                    records = [
                        r if isinstance(r, dict) else {"value": r}
                        for r in raw_records
                    ]
                    out_path: Path = (
                        self.settings.tradeatlas_bronze_dir
                        / "reference"
                        / name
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
                    field_count = len(records[0]) if records else 0
                    manifest.row_count = row_count
                    manifest.file_checksum = checksum
                    manifest.file_path = str(out_path) if row_count > 0 else ""
                    manifest.status = "success" if row_count > 0 else "empty"

                    self.registry.record_partition(
                        PartitionCoverage(
                            source_name="reference",
                            partition_key=partition_key,
                            period="reference_latest",
                            upstream_expected_rows=len(records),
                            extracted_rows=row_count,
                            unique_record_hashes=unique_hashes,
                            status="VERIFIED" if row_count > 0 else "NOT_PUBLISHED",
                            batch_id=manifest.batch_id,
                            file_path=manifest.file_path,
                            file_checksum=checksum,
                            source_field_count=field_count,
                        )
                    )
                except Exception as exc:
                    manifest.status = "failed"
                    manifest.error_message = str(exc)
                    self.registry.record_partition(
                        PartitionCoverage(
                            source_name="reference",
                            partition_key=partition_key,
                            period="reference_latest",
                            status="FAILED",
                            batch_id=manifest.batch_id,
                            error_message=str(exc),
                        )
                    )
                write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
                manifests.append(manifest)
        return manifests

    def fetch_portwatch_references(self, *, force: bool = False) -> list[BatchManifest]:
        """Fetch complete PortWatch global ports (2,071) and chokepoints (28) databases."""
        services = [
            ("portwatch_ports_reference", "PortWatch_ports_database"),
            ("portwatch_chokepoints_reference", "PortWatch_chokepoints_database"),
        ]
        manifests: list[BatchManifest] = []
        today = datetime.now(UTC).strftime("%Y-%m-%d")

        with httpx.Client(timeout=self.settings.http_timeout_seconds) as client:
            for name, svc in services:
                partition_key = f"{name}|full"
                if not force and self.registry.is_partition_complete("reference", partition_key):
                    continue

                url = f"{self.settings.portwatch_base_url}/{svc}/FeatureServer/0/query"
                manifest = BatchManifest(
                    source_name=f"reference_{name}",
                    request_parameters={"service": svc, "where": "1=1"},
                    requested_period="reference_latest",
                )
                try:
                    # 1. Upstream count
                    cnt_resp, _ = request_with_retry(
                        client,
                        "GET",
                        url,
                        params={"where": "1=1", "returnCountOnly": "true", "f": "json"},
                        max_attempts=self.settings.http_max_retries,
                    )
                    expected_count = cnt_resp.json().get("count")

                    # 2. Deterministic ArcGIS pagination
                    all_records: list[dict[str, Any]] = []
                    offset = 0
                    page_size = 1000
                    total_retries = 0
                    while True:
                        resp, retries = request_with_retry(
                            client,
                            "GET",
                            url,
                            params={
                                "where": "1=1",
                                "outFields": "*",
                                "returnGeometry": "false",
                                "orderByFields": "ObjectId ASC",
                                "resultOffset": offset,
                                "resultRecordCount": page_size,
                                "f": "json",
                            },
                            max_attempts=self.settings.http_max_retries,
                        )
                        total_retries += retries
                        payload = resp.json()
                        if "error" in payload:
                            raise RuntimeError(f"ArcGIS error: {payload['error']}")
                        feats = payload.get("features", [])
                        if not feats:
                            break
                        all_records.extend(f.get("attributes", {}) for f in feats)
                        if len(feats) < page_size and not payload.get("exceededTransferLimit"):
                            break
                        offset += len(feats)

                    manifest.retry_count = total_retries
                    out_path = (
                        self.settings.tradeatlas_bronze_dir
                        / "reference"
                        / name
                        / f"extracted_date={today}"
                        / f"batch_{manifest.batch_id}.parquet"
                    )
                    row_count, checksum = write_bronze_parquet(
                        all_records,
                        out_path,
                        batch_id=manifest.batch_id,
                        source_name=manifest.source_name,
                        extracted_at_utc=manifest.extracted_at_utc,
                    )
                    unique_hashes = len({compute_record_hash(r) for r in all_records})
                    field_count = len(all_records[0]) if all_records else 0
                    manifest.row_count = row_count
                    manifest.file_checksum = checksum
                    manifest.file_path = str(out_path) if row_count > 0 else ""
                    manifest.status = "success" if row_count > 0 else "empty"

                    self.registry.record_partition(
                        PartitionCoverage(
                            source_name="reference",
                            partition_key=partition_key,
                            period="reference_latest",
                            upstream_expected_rows=expected_count,
                            extracted_rows=row_count,
                            unique_record_hashes=unique_hashes,
                            status="VERIFIED" if row_count > 0 else "NOT_PUBLISHED",
                            batch_id=manifest.batch_id,
                            file_path=manifest.file_path,
                            file_checksum=checksum,
                            source_field_count=field_count,
                        )
                    )
                except Exception as exc:
                    manifest.status = "failed"
                    manifest.error_message = str(exc)
                    self.registry.record_partition(
                        PartitionCoverage(
                            source_name="reference",
                            partition_key=partition_key,
                            period="reference_latest",
                            status="FAILED",
                            batch_id=manifest.batch_id,
                            error_message=str(exc),
                        )
                    )
                write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
                manifests.append(manifest)
        return manifests

    def fetch_hs_correspondence(self, *, force: bool = False) -> BatchManifest:
        """Fetch official UNSD HS2022 (H6) <-> HS2017 (H5) correspondence table into Bronze."""
        name = "hs_correspondence"
        partition_key = f"{name}|H6_to_H5"
        url = self.settings.hs_correspondence_url
        today = datetime.now(UTC).strftime("%Y-%m-%d")

        manifest = BatchManifest(
            source_name=f"reference_{name}",
            request_parameters={"url": url},
            requested_period="HS2022_to_HS2017",
        )
        if not force and self.registry.is_partition_complete("reference", partition_key):
            manifest.status = "success"
            return manifest

        try:
            with httpx.Client(
                timeout=self.settings.http_timeout_seconds,
                follow_redirects=True,
            ) as client:
                resp, retries = request_with_retry(
                    client,
                    "GET",
                    url,
                    max_attempts=self.settings.http_max_retries,
                )
            manifest.retry_count = retries
            manifest.source_publication_date = resp.headers.get("Last-Modified")

            xl = pd.ExcelFile(io.BytesIO(resp.content), engine="openpyxl")
            records: list[dict[str, Any]] = []
            for sheet_name in xl.sheet_names:
                raw_df = pd.read_excel(xl, sheet_name=sheet_name, dtype=str)
                raw_df = raw_df.dropna(how="all")
                if "correlation" in sheet_name.lower():
                    # Row 0 contains actual headers: HS2022, HS2017, Relationship
                    first_row = [str(v).strip() for v in raw_df.iloc[0].tolist()]
                    if any("hs2022" in v.lower() for v in first_row):
                        raw_df = raw_df.iloc[1:].copy()
                        raw_df.columns = first_row
                    table_type = "correlation"
                else:
                    raw_df.columns = [str(c).strip() for c in raw_df.columns]
                    table_type = "conversion"

                for row in raw_df.to_dict(orient="records"):
                    vals = list(row.values())
                    hs2022 = None if len(vals) < 1 or pd.isna(vals[0]) else str(vals[0]).strip()
                    hs2017 = None if len(vals) < 2 or pd.isna(vals[1]) else str(vals[1]).strip()
                    unsd_rel = (
                        None if len(vals) < 3 or pd.isna(vals[2]) else str(vals[2]).strip()
                    )
                    if not hs2022 and not hs2017:
                        continue
                    records.append(
                        {
                            "sheet_name": sheet_name,
                            "table_type": table_type,
                            "hs2022_code": hs2022,
                            "hs2017_code": hs2017,
                            "unsd_relationship": unsd_rel,
                        }
                    )

            out_path = (
                self.settings.tradeatlas_bronze_dir
                / "reference"
                / name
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
                    period="HS2022_to_HS2017",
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
            self.registry.record_partition(
                PartitionCoverage(
                    source_name="reference",
                    partition_key=partition_key,
                    domain="reference",
                    period="HS2022_to_HS2017",
                    status="FAILED",
                    batch_id=manifest.batch_id,
                    error_message=str(exc),
                )
            )

        write_manifest(manifest, self.settings.tradeatlas_bronze_dir)
        return manifest
