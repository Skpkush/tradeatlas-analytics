from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from monitoring import propose_update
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


def test_update_is_pushed_to_its_own_branch_and_main_is_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"

    def git(*args: str, cwd: Path = repo) -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    git("init", "-b", "main", str(repo), cwd=tmp_path)
    for name, value in (("user.name", "Test"), ("user.email", "test@example.com"), ("core.autocrlf", "false")):
        git("config", name, value)
    for item in PUBLISHED:
        file = repo / item / "a.parquet" if item == "app/data" else repo / item
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("old")
    git("add", ".")
    git("commit", "-m", "start")
    git("remote", "add", "origin", str(origin))
    git("push", "-u", "origin", "main")
    before = git("rev-parse", "main", cwd=origin)

    real_run = propose_update._run
    calls: list[tuple[str, ...]] = []

    def fake_run(*command: str, cwd: Path = repo) -> str:
        calls.append(command)
        if command[0] == "git":
            return real_run(*command, cwd=cwd)
        created = any(c[:3] == ("gh", "pr", "create") for c in calls)
        return "https://example.com/pull/1" if created else ""

    monkeypatch.setattr(propose_update, "ROOT", repo)
    monkeypatch.setattr(propose_update, "_run", fake_run)

    assert propose_update.propose_update() == "No new data to publish."
    assert git("branch", "--format=%(refname:short)", cwd=origin) == "main"

    (repo / "app/data/a.parquet").write_text("new")
    (repo / "notes.txt").write_text("private")
    for _ in range(2):  # Running twice on one day updates the same branch
        assert propose_update.propose_update() == "https://example.com/pull/1"
    branch = next(b for b in git("branch", "--format=%(refname:short)", cwd=origin).split() if b != "main")
    assert git("diff", "--name-only", "main", branch, cwd=origin) == "app/data/a.parquet"
    assert git("rev-parse", "main", cwd=origin) == before
    assert len(git("worktree", "list").splitlines()) == 1
    assert any("pytest" in c for c in calls)
    assert sum(c[:3] == ("gh", "pr", "create") for c in calls) == 1
