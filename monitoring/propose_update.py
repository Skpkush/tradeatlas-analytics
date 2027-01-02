"""Refresh all data, then open a pull request with the new app data.

Meant for a monthly scheduled run. Nothing reaches the public app until the pull request is merged.
The work happens in a separate checkout, so files being edited in this folder are left alone.
"""

from __future__ import annotations

import filecmp
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from ingestion.orchestration.run_pipeline import run_pipeline

ROOT = Path(__file__).resolve().parents[1]
# Everything the pipeline writes that belongs in the repository
PUBLISHED = (
    "app/data",
    "monitoring/completeness_report.json",
    "monitoring/last_pipeline_run.json",
    "docs/data_dictionary/completeness_report.md",
)


def _run(*command: str, cwd: Path = ROOT) -> str:
    return subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def copy_changed(source: Path, target: Path) -> list[str]:
    """Copy published files that differ from ``target``. Returns their paths."""
    changed = []
    for item in PUBLISHED:
        path = source / item
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for file in (f for f in files if f.is_file()):
            relative = file.relative_to(source)
            destination = target / relative
            if not destination.exists() or not filecmp.cmp(file, destination, shallow=False):
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, destination)
                changed.append(relative.as_posix())
    return changed


def propose_update() -> str:
    branch = f"data-update-{date.today():%Y-%m-%d}"
    _run("git", "fetch", "origin", "main")
    with tempfile.TemporaryDirectory(prefix="tradeatlas-") as folder:
        checkout = Path(folder) / "repo"
        _run("git", "worktree", "add", "-B", branch, str(checkout), "origin/main")
        try:
            if not any(f.startswith("app/data/") for f in copy_changed(ROOT, checkout)):
                return "No new data to publish."
            _run(sys.executable, "-m", "pytest", "-q", "tests/app", cwd=checkout)
            _run("git", "add", *PUBLISHED, cwd=checkout)
            _run("git", "commit", "-m", f"data: update to {date.today():%d %B %Y}", cwd=checkout)
            _run("git", "push", "--force-with-lease", "-u", "origin", branch, cwd=checkout)
            open_pull_request = _run(
                "gh", "pr", "list", "--head", branch, "--json", "url", "--jq", ".[].url", cwd=checkout
            )  # fmt: skip
            if open_pull_request:
                return open_pull_request
            body = "New data from the monthly refresh. All data checks and app tests passed. Merge to update the live app."
            return _run("gh", "pr", "create", "--base", "main", "--head", branch,
                        "--title", f"Data update, {date.today():%B %Y}", "--body", body, cwd=checkout)  # fmt: skip
        finally:
            _run("git", "worktree", "remove", "--force", str(checkout))


if __name__ == "__main__":
    run_pipeline(live_extract=True)
    print(propose_update())
