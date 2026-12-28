"""Backfill India (699) Energy HS4 Imports (2701, 2709, 2710, 2711) via public preview."""

from __future__ import annotations

import httpx
from rich.console import Console

from ingestion.config.settings import get_settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.orchestration.backfill_comtrade import generate_monthly_periods
from monitoring.coverage_registry import CoverageRegistry

console = Console()
ENERGY_HS4_CODES = ["2701", "2709", "2710", "2711"]


def run_energy_hs4_backfill(
    *,
    start_year: int = 2021,
    end_year: int | None = None,
    max_period: str | None = None,
    periods: list[str] | None = None,
    force: bool = False,
) -> None:
    settings = get_settings()
    registry = CoverageRegistry()
    connector = ComtradeConnector(settings, registry, min_request_interval_sec=1.25)

    periods = periods or [
        p
        for p in generate_monthly_periods(start_year=start_year, end_year=end_year)
        if max_period is None or p <= max_period
    ]
    console.rule(
        f"[bold blue]TradeAtlas Energy HS4 Backfill "
        f"(codes={ENERGY_HS4_CODES}, periods={periods[0]}..{periods[-1]})[/bold blue]"
    )

    with httpx.Client(timeout=settings.http_timeout_seconds) as client:
        for period in periods:
            connector.fetch_partition(
                reporter_code="699",
                period=period,
                cmd_codes=ENERGY_HS4_CODES,
                flow_code="M",
                aggr_level=4,
                force=force,
                client=client,
                domain="trade_hs4_energy",
            )
            if period.endswith("12") or period == periods[-1]:
                console.print(f"  Completed Energy HS4 through {period}")


if __name__ == "__main__":
    run_energy_hs4_backfill()
