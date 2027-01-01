from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from app import export_gold_snapshots as exporter


def test_file_is_rewritten_only_when_numbers_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "gold.duckdb"
    duckdb.connect(str(db)).close()
    out = tmp_path / "sample.parquet"

    def export(rows: str) -> bytes:
        query = f"SELECT * FROM (VALUES {rows}) t(name, value)"
        monkeypatch.setattr(exporter, "GOLD_EXPORTS", {"sample": query})
        exporter.export_gold_snapshots(db, tmp_path)
        return out.read_bytes()

    first = export("('a', 1000.0::DOUBLE), ('b', 2.0::DOUBLE)")
    assert export("('b', 2.0::DOUBLE), ('a', 1000.0000000001::DOUBLE)") == first
    assert export("('a', 1001.0::DOUBLE), ('b', 2.0::DOUBLE)") != first
    changed = export("('a', 1001.0::DOUBLE), ('b', NULL::DOUBLE)")
    assert export("('a', 1001.0::DOUBLE), ('b', NULL::DOUBLE)") == changed
    assert export("('a', 1001.0::DOUBLE)") != changed
