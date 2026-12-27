"""Phase 0 Live API Feasibility Check & Bronze Parquet Verification."""

from __future__ import annotations

import sys

import duckdb
from rich.console import Console
from rich.table import Table

from ingestion.config.settings import get_settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.connectors.portwatch import PortWatchConnector
from ingestion.connectors.world_bank import WorldBankConnector
from ingestion.manifest import BatchManifest

console = Console()


def run_feasibility_checks() -> list[BatchManifest]:
    settings = get_settings()
    console.rule("[bold blue]TradeAtlas Phase 0 — Live API Feasibility Check[/bold blue]")

    manifests: list[BatchManifest] = []

    console.print("[cyan]1/4 Fetching UN Comtrade sample (India 699, HS 85/27/30, 2024-01)...[/cyan]")
    comtrade = ComtradeConnector(settings)
    manifests.append(
        comtrade.fetch_trade(
            reporter_code="699",
            period="202401",
            cmd_code="85,27,30",
            flow_code="M",
            max_records=500,
        )
    )

    console.print("[cyan]2/4 Fetching World Bank Pink Sheet monthly commodity prices...[/cyan]")
    wb = WorldBankConnector(settings)
    manifests.append(wb.fetch_monthly_prices(min_year=2023))

    console.print("[cyan]3/4 Fetching IMF PortWatch daily port activity (India)...[/cyan]")
    pw = PortWatchConnector(settings)
    manifests.append(pw.fetch_port_activity(where="ISO3='IND' AND year>=2024", max_records=250))

    console.print("[cyan]4/4 Fetching IMF PortWatch daily chokepoint activity...[/cyan]")
    manifests.append(pw.fetch_chokepoint_activity(where="year>=2024", max_records=250))

    # Display summary table
    table = Table(title="Phase 0 Feasibility Results")
    table.add_column("Source", style="bold")
    table.add_column("Status")
    table.add_column("Rows", justify="right")
    table.add_column("Quarantined", justify="right")
    table.add_column("DuckDB Verified", justify="center")
    table.add_column("Error / File")

    con = duckdb.connect()
    for m in manifests:
        duckdb_ok = "NO"
        if m.status == "success" and m.file_path:
            cnt = con.execute(
                "SELECT COUNT(*) FROM read_parquet(?)", [m.file_path]
            ).fetchone()[0]
            duckdb_ok = f"YES ({cnt})" if cnt == m.row_count else f"MISMATCH ({cnt})"

        status_style = "green" if m.status == "success" else "red"
        detail = m.error_message if m.error_message else m.file_path
        table.add_row(
            m.source_name,
            f"[{status_style}]{m.status}[/{status_style}]",
            str(m.row_count),
            str(m.quarantined_row_count),
            duckdb_ok,
            detail[:80],
        )

    con.close()
    console.print(table)
    return manifests


if __name__ == "__main__":
    results = run_feasibility_checks()
    if not all(r.status == "success" for r in results):
        sys.exit(1)
