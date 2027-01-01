from __future__ import annotations

from pathlib import Path

from monitoring.propose_update import PUBLISHED, copy_changed


def test_only_changed_published_files_are_copied(tmp_path: Path) -> None:
    source, target = tmp_path / "source", tmp_path / "target"
    for root in (source, target):
        (root / "app/data").mkdir(parents=True)
        (root / "app/data/same.parquet").write_bytes(b"same")
        for item in PUBLISHED[1:]:
            (root / item).parent.mkdir(parents=True, exist_ok=True)
            (root / item).write_text("x")
    (source / "app/data/new.parquet").write_bytes(b"new")
    (source / ".env").write_text("SECRET=1")
    assert copy_changed(source, target) == ["app/data/new.parquet"]
    assert not (target / ".env").exists()
    assert copy_changed(source, target) == []
