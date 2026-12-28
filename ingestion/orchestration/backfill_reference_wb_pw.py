"""Complete historical backfill for Reference datasets, World Bank Pink Sheet, and IMF PortWatch."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from rich.console import Console
from rich.table import Table

from ingestion.config.settings import get_settings
from ingestion.connectors.portwatch import PortWatchConnector
from ingestion.connectors.reference import ReferenceConnector
from ingestion.connectors.world_bank import WorldBankConnector
from monitoring.coverage_registry import CoverageRegistry

console = Console()


def first_open_year(today: date | None = None, lookback_days: int = 90) -> int:
    """Earliest year whose PortWatch data may still change (late data can revise the prior year)."""
    return ((today or datetime.now(UTC).date()) - timedelta(days=lookback_days)).year


def run_backfill(*, force: bool = False, refresh_open_years: bool = False) -> None:
    """Backfill all non-Comtrade sources; ``refresh_open_years`` re-pulls years still in progress."""
    refresh_from = first_open_year() if refresh_open_years else None
    settings = get_settings()
    registry = CoverageRegistry()

    console.rule("[bold blue]TradeAtlas Backfill — Reference, World Bank & IMF PortWatch[/bold blue]")

    ref = ReferenceConnector(settings, registry)
    console.print("[cyan]1/5 Fetching UN Comtrade reference tables...[/cyan]")
    ref.fetch_comtrade_references(force=force)

    console.print("[cyan]2/5 Fetching IMF PortWatch global ports & chokepoints reference tables...[/cyan]")
    ref.fetch_portwatch_references(force=force)

    wb = WorldBankConnector(settings, registry)
    console.print("[cyan]3/5 Fetching complete World Bank monthly commodity history (1960–latest)...[/cyan]")
    wb.fetch_monthly_prices(min_year=1960, force=force)

    pw = PortWatchConnector(settings, registry)
    console.print("[cyan]4/5 Backfilling IMF PortWatch Indian daily port activity (2021–present)...[/cyan]")
    pw.backfill_port_activity_by_year(iso3="IND", start_year=2021, force=force, refresh_from_year=refresh_from)

    console.print("[cyan]5/5 Backfilling IMF PortWatch global daily chokepoint activity (2021–present)...[/cyan]")
    pw.backfill_chokepoint_activity_by_year(start_year=2021, force=force, refresh_from_year=refresh_from)

    # Print registry summary
    summary = registry.summary_by_source()
    table = Table(title="Coverage Registry Summary (Post Reference / WB / PortWatch Backfill)")
    table.add_column("Source", style="bold")
    table.add_column("Partitions", justify="right")
    table.add_column("Verified", justify="right")
    table.add_column("Not published", justify="right")
    table.add_column("Truncated", justify="right")
    table.add_column("Failed", justify="right")
    table.add_column("Upstream Expected", justify="right")
    table.add_column("Extracted Rows", justify="right")
    table.add_column("Unique Hashes", justify="right")
    table.add_column("Fields", justify="right")

    for row in summary:
        exp = row["sum_upstream_expected_rows"]
        table.add_row(
            str(row["source_name"]),
            str(row["total_partitions"]),
            str(row["verified"]),
            str(row["not_published"]),
            str(row["truncated"]),
            str(row["failed"]),
            "N/A" if exp is None or str(exp) == "nan" else f"{int(exp):,}",
            f"{int(row['sum_extracted_rows']):,}",
            f"{int(row['sum_unique_hashes']):,}",
            str(row["max_source_fields"]),
        )
    console.print(table)


if __name__ == "__main__":
    run_backfill()
