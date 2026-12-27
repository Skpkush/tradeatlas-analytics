"""One-command end-to-end TradeAtlas automation pipeline.

Runs:
  1. Optional live incremental extraction (--live)
  2. Source-to-target reconciliation & per-domain gate check
  3. dbt build (Staging -> Silver -> Gold + all 199 data tests; aborts export on test failure)
  4. Curated Gold exports for Streamlit (app/data/) and Power BI (powerbi/data/ + TMDL)
  5. Writes structured execution summary to monitoring/last_pipeline_run.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from rich.console import Console

from app.export_gold_snapshots import export_gold_snapshots
from monitoring.reconciliation import generate_completeness_report
from powerbi.export_for_powerbi import export_for_powerbi
from powerbi.generate_tmdl import generate_tmdl_tables

console = Console()


def _run_dbt_build() -> None:
    dbt_bin = Path(".venv/Scripts/dbt.exe")
    cmd = [
        str(dbt_bin) if dbt_bin.exists() else "dbt",
        "build",
        "--project-dir",
        "dbt",
        "--profiles-dir",
        "dbt",
    ]
    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"dbt build failed with exit code {proc.returncode}; aborting Gold exports.")


def run_pipeline(*, live_extract: bool = False) -> dict[str, object]:
    t0 = time.perf_counter()
    started = datetime.now(UTC).isoformat()
    steps_log: list[dict[str, object]] = []

    console.rule("[bold blue]TradeAtlas End-to-End Automated Pipeline[/bold blue]")

    if live_extract:
        console.print("[cyan]Step 1/5: Running live incremental source refresh...[/cyan]")
        from ingestion.connectors.world_bank import WorldBankConnector
        from ingestion.orchestration.backfill_reference_wb_pw import run_backfill

        run_backfill(force=False)
        WorldBankConnector().fetch_monthly_prices(min_year=1960, force=True)
        steps_log.append({"step": "live_extract", "status": "ok"})
    else:
        console.print("[cyan]Step 1/5: Skipping live API extract (offline rebuild mode).[/cyan]")
        steps_log.append({"step": "live_extract", "status": "skipped"})

    console.print("[cyan]Step 2/5: Running source-to-target reconciliation & domain gates...[/cyan]")
    rep = generate_completeness_report()
    steps_log.append({"step": "reconciliation", "status": "ok", "domain_gates": {k: v["gate"] for k, v in rep["domain_gates"].items()}})

    console.print("[cyan]Step 3/5: Running dbt build (46 models, 199 data tests)...[/cyan]")
    _run_dbt_build()
    steps_log.append({"step": "dbt_build", "status": "ok"})

    console.print("[cyan]Step 4/5: Exporting curated Gold snapshots for Streamlit...[/cyan]")
    st_counts = export_gold_snapshots()
    steps_log.append({"step": "streamlit_export", "status": "ok", "tables": len(st_counts)})

    console.print("[cyan]Step 5/5: Exporting Gold tables & refreshing Power BI PBIP/TMDL...[/cyan]")
    pbi_counts = export_for_powerbi()
    generate_tmdl_tables()
    steps_log.append({"step": "powerbi_export_and_tmdl", "status": "ok", "tables": len(pbi_counts)})

    duration_sec = round(time.perf_counter() - t0, 2)
    summary = {
        "started_at_utc": started,
        "completed_at_utc": datetime.now(UTC).isoformat(),
        "duration_seconds": duration_sec,
        "live_extract": live_extract,
        "status": "SUCCESS",
        "steps": steps_log,
    }
    out_path = Path("monitoring/last_pipeline_run.json")
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    console.print(f"[bold green]Pipeline completed cleanly in {duration_sec}s -> {out_path}[/bold green]")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run end-to-end TradeAtlas pipeline")
    parser.add_argument("--live", action="store_true", help="Also run live incremental API extraction")
    args = parser.parse_args()
    try:
        run_pipeline(live_extract=args.live)
    except Exception as exc:
        console.print(f"[bold red]Pipeline failed: {exc}[/bold red]")
        sys.exit(1)
