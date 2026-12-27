"""Unit tests for TradeAtlas ingestion manifest, validation, and quarantine."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ingestion.manifest import (
    BatchManifest,
    compute_record_hash,
    write_bronze_parquet,
    write_manifest,
)
from ingestion.schemas.records import ComtradeTradeRecord, WorldBankPriceRecord
from ingestion.validators import validate_records


def test_record_hash_is_deterministic() -> None:
    a = {"reporterCode": 356, "primaryValue": 1234.5, "flowCode": "M"}
    b = {"flowCode": "M", "primaryValue": 1234.5, "reporterCode": 356}
    assert compute_record_hash(a) == compute_record_hash(b)


def test_validate_records_splits_valid_and_quarantined() -> None:
    raw = [
        {
            "period": "202401",
            "reporterCode": 356,
            "partnerCode": 156,
            "flowCode": "M",
            "cmdCode": "85",
            "primaryValue": 1000.0,
        },
        {
            # Missing required reporterCode and flowCode
            "period": "202401",
            "partnerCode": 156,
        },
    ]
    valid, quarantined = validate_records(raw, ComtradeTradeRecord)
    assert len(valid) == 1
    assert len(quarantined) == 1
    assert "_quarantine_reason" in quarantined[0]


def test_write_bronze_parquet_and_manifest(tmp_path: Path) -> None:
    records = [
        {
            "price_month": "2024-01-01",
            "raw_period": "2024M01",
            "commodity_name": "Crude oil, average",
            "price_unit": "($/bbl)",
            "benchmark_price_usd": 77.67,
        }
    ]
    valid, quarantined = validate_records(records, WorldBankPriceRecord)
    assert len(valid) == 1
    assert len(quarantined) == 0

    manifest = BatchManifest(
        source_name="world_bank",
        requested_period="2024-present",
    )
    out_file = tmp_path / "commodity_prices" / "batch_test.parquet"
    row_count, checksum = write_bronze_parquet(
        valid,
        out_file,
        batch_id=manifest.batch_id,
        source_name=manifest.source_name,
        extracted_at_utc=manifest.extracted_at_utc,
    )
    assert row_count == 1
    assert len(checksum) == 64

    df = pd.read_parquet(out_file)
    assert {"_batch_id", "_source_name", "_extracted_at_utc", "_record_hash"}.issubset(df.columns)

    manifest.row_count = row_count
    manifest.file_checksum = checksum
    manifest.file_path = str(out_file)
    manifest_path = write_manifest(manifest, tmp_path)
    assert manifest_path.exists()
