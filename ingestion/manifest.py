"""Ingestion batch manifest, SHA-256 checksumming, and Bronze Parquet persistence."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, Field


class BatchManifest(BaseModel):
    batch_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    source_name: str
    request_parameters: dict[str, Any] = Field(default_factory=dict)
    requested_period: str
    extracted_at_utc: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )
    source_publication_date: str | None = None
    row_count: int = 0
    quarantined_row_count: int = 0
    file_checksum: str = ""
    file_path: str = ""
    retry_count: int = 0
    status: Literal["success", "empty", "partial", "failed"] = "success"
    error_message: str | None = None


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_record_hash(record: dict[str, Any]) -> str:
    canonical = json.dumps(record, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def write_bronze_parquet(
    records: list[dict[str, Any]],
    output_path: Path,
    *,
    batch_id: str,
    source_name: str,
    extracted_at_utc: str,
) -> tuple[int, str]:
    """Write validated records to an immutable Bronze Parquet file with audit columns."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not records:
        return 0, ""

    enriched = []
    for rec in records:
        row = dict(rec)
        row["_record_hash"] = compute_record_hash(rec)
        row["_batch_id"] = batch_id
        row["_source_name"] = source_name
        row["_extracted_at_utc"] = extracted_at_utc
        enriched.append(row)

    df = pd.DataFrame(enriched)
    df.to_parquet(output_path, index=False, engine="pyarrow")
    checksum = compute_file_sha256(output_path)
    return len(df), checksum


def write_quarantine_parquet(
    quarantined: list[dict[str, Any]],
    bronze_dir: Path,
    *,
    source_name: str,
    batch_id: str,
) -> Path | None:
    """Persist rejected records to bronze/quarantine/ with rejection reasons."""
    if not quarantined:
        return None
    out_path = bronze_dir / "quarantine" / source_name / f"batch_{batch_id}.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(quarantined)
    df.to_parquet(out_path, index=False, engine="pyarrow")
    return out_path


def write_manifest(manifest: BatchManifest, bronze_dir: Path) -> Path:
    """Write a JSON batch manifest to bronze/manifests/."""
    manifests_dir = bronze_dir / "manifests"
    manifests_dir.mkdir(parents=True, exist_ok=True)
    out_path = manifests_dir / f"{manifest.source_name}_{manifest.batch_id}.json"
    out_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return out_path
