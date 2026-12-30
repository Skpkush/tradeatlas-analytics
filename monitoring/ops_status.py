"""Measured pipeline health: run history, dbt test results, and trade coverage for Power BI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

RUN_HISTORY_PATH = Path("data/ops/pipeline_runs.jsonl")
OPS_STATUS_PATH = Path("powerbi/data/ops_status.parquet")
TRADE_DOMAINS = ("trade_hs2", "trade_hs4_energy", "trade_annual", "trade_hs4", "trade_hs6")


def read_dbt_test_results(run_results_path: Path, *, not_before: float) -> tuple[int, int] | None:
    """Return (passed, total) dbt tests, or None when this run produced no fresh results."""
    if not run_results_path.exists() or run_results_path.stat().st_mtime < not_before:
        return None
    results = json.loads(run_results_path.read_text(encoding="utf-8"))["results"]
    statuses = [r["status"] for r in results if r["unique_id"].startswith("test.")]
    return sum(s == "pass" for s in statuses), len(statuses)


def append_run(summary: dict[str, Any], history_path: Path = RUN_HISTORY_PATH) -> list[dict[str, Any]]:
    """Append one run summary and return the complete run history."""
    history_path.parent.mkdir(parents=True, exist_ok=True)
    with history_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, default=str) + "\n")
    lines = history_path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def build_ops_status(
    runs: list[dict[str, Any]],
    domain_gates: dict[str, dict[str, Any]] | None,
    tests: tuple[int, int] | None,
) -> pd.DataFrame:
    """One-row table; unknown values stay null so the report shows blank instead of a made-up 100%."""
    verified = published = None
    if domain_gates:
        trade = [domain_gates[d] for d in TRADE_DOMAINS if d in domain_gates]
        verified = sum(g["verified"] for g in trade)
        published = sum(g["total_partitions"] - g["not_published"] for g in trade)
    row = {
        "last_run_at_utc": runs[-1]["completed_at_utc"] if runs else None,
        "last_run_status": runs[-1]["status"] if runs else None,
        "pipeline_runs_succeeded": sum(r["status"] == "SUCCESS" for r in runs),
        "pipeline_runs_total": len(runs),
        "dbt_tests_passed": tests[0] if tests else None,
        "dbt_tests_total": tests[1] if tests else None,
        "trade_partitions_verified": verified,
        "trade_partitions_published": published,
    }
    return pd.DataFrame([row]).astype(
        {k: ("string" if k.startswith("last_run") else "Int64") for k in row}
    )


def write_ops_status(df: pd.DataFrame, out_path: Path = OPS_STATUS_PATH) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
