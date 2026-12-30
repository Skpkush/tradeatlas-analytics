"""One-command end-to-end TradeAtlas automation pipeline.

Runs:
  1. Optional live incremental extraction of all sources (--live)
  2. Source-to-target reconciliation; stops if any published domain's gate is BLOCKED
  3. dbt build (Staging -> Silver -> Gold + data tests; stops on test failure)
  4. Curated Gold exports for Streamlit (app/data/) and Power BI (powerbi/data/)
  5. Records the run outcome (success or failure) in data/ops/ and powerbi/data/ops_status.parquet
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rich.console import Console

from app.export_gold_snapshots import export_gold_snapshots
from monitoring.coverage_registry import CoverageRegistry
from monitoring.ops_status import append_run, build_ops_status, read_dbt_test_results, write_ops_status
from monitoring.reconciliation import generate_completeness_report
from powerbi.configure_data_folder import configure_data_folder
from powerbi.export_for_powerbi import export_for_powerbi
from powerbi.generate_tmdl import find_schema_drift

console = Console()

DBT_RUN_RESULTS = Path("dbt/target/run_results.json")
# Domains whose data is published in Gold; the others are not modelled yet and may stay BLOCKED
PUBLISHED_DOMAINS = ("maritime", "commodity", "trade_hs2", "trade_hs4_energy", "trade_annual")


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


def _run_live_extract() -> dict[str, list[str]]:
    from ingestion.connectors.comtrade_annual import last_complete_year, run_annual_fetch
    from ingestion.connectors.world_bank import WorldBankConnector
    from ingestion.orchestration.backfill_reference_wb_pw import run_backfill
    from ingestion.orchestration.refresh_comtrade import run_comtrade_refresh

    run_backfill(refresh_open_years=True)
    WorldBankConnector().fetch_monthly_prices(min_year=1960, force=True)
    # Countries keep publishing and revising the two latest years
    run_annual_fetch([last_complete_year() - 1, last_complete_year()], force=True)
    return run_comtrade_refresh()


def check_published_gates(domain_gates: dict[str, dict[str, Any]]) -> None:
    """Raise if any domain that feeds Gold is not APPROVED."""
    blocked = {
        d: "; ".join(domain_gates[d]["blockers"])
        for d in PUBLISHED_DOMAINS
        if domain_gates[d]["gate"] != "APPROVED"
    }
    if blocked:
        raise RuntimeError(f"Gold gate BLOCKED, nothing published: {blocked}")


def run_pipeline(*, live_extract: bool = False) -> dict[str, Any]:
    started_ts = time.time()
    summary: dict[str, Any] = {
        "started_at_utc": datetime.now(UTC).isoformat(),
        "live_extract": live_extract,
        "status": "FAILED",
        "steps": [],
    }
    steps: list[dict[str, Any]] = summary["steps"]
    domain_gates: dict[str, dict[str, Any]] | None = None

    console.rule("[bold blue]TradeAtlas End-to-End Automated Pipeline[/bold blue]")
    try:
        if live_extract:
            console.print("[cyan]Step 1/5: Running live incremental source refresh...[/cyan]")
            refreshed = _run_live_extract()
            stale = CoverageRegistry().failed_refreshes()
            for message in stale:
                console.print(f"[yellow]Using older verified data for {message}[/yellow]")
            steps.append(
                {
                    "step": "live_extract",
                    "status": "partial" if stale else "ok",
                    "comtrade_periods": refreshed,
                    "failed_refreshes": stale,
                }
            )
        else:
            console.print("[cyan]Step 1/5: Skipping live API extract (offline rebuild mode).[/cyan]")
            steps.append({"step": "live_extract", "status": "skipped"})

        console.print("[cyan]Step 2/5: Running reconciliation & domain gates...[/cyan]")
        domain_gates = generate_completeness_report()["domain_gates"]
        check_published_gates(domain_gates)
        steps.append(
            {
                "step": "reconciliation",
                "status": "ok",
                "domain_gates": {k: v["gate"] for k, v in domain_gates.items()},
            }
        )

        console.print("[cyan]Step 3/5: Running dbt build (models + data tests)...[/cyan]")
        _run_dbt_build()
        steps.append({"step": "dbt_build", "status": "ok"})

        console.print("[cyan]Step 4/5: Exporting curated Gold snapshots...[/cyan]")
        st_counts = export_gold_snapshots()
        steps.append({"step": "streamlit_export", "status": "ok", "tables": len(st_counts)})
        pbi_counts = export_for_powerbi()
        configure_data_folder()
        drift = find_schema_drift()
        for message in drift:
            console.print(f"[yellow]Power BI model differs from exported data: {message}[/yellow]")
        steps.append(
            {"step": "powerbi_export", "status": "ok", "tables": len(pbi_counts), "schema_drift": drift}
        )
        summary["status"] = "SUCCESS"
    except Exception as exc:
        summary["error"] = str(exc)
        raise
    finally:
        console.print("[cyan]Step 5/5: Recording run outcome...[/cyan]")
        summary["completed_at_utc"] = datetime.now(UTC).isoformat()
        summary["duration_seconds"] = round(time.time() - started_ts, 2)
        tests = read_dbt_test_results(DBT_RUN_RESULTS, not_before=started_ts)
        runs = append_run(summary)
        write_ops_status(build_ops_status(runs, domain_gates, tests))
        Path("monitoring/last_pipeline_run.json").write_text(
            json.dumps(summary, indent=2, default=str), encoding="utf-8"
        )
    console.print(f"[bold green]Pipeline completed cleanly in {summary['duration_seconds']}s[/bold green]")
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
