"""Incremental UN Comtrade refresh: fetch only new, revised, or previously unsuccessful periods.

Upstream release dates (getDa ``lastReleased``) are compared with the newest Bronze extraction for
each (period, flow, HS level), so a revised historical month is re-acquired as a new version.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
from rich.console import Console

from ingestion.config.settings import get_settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.orchestration.backfill_comtrade import run_comtrade_backfill
from ingestion.orchestration.backfill_energy_hs4 import run_energy_hs4_backfill
from ingestion.orchestration.backfill_products_hs4 import run_products_backfill
from monitoring.coverage_registry import CoverageRegistry

console = Console()


def find_periods_to_refresh(
    bronze_dir: Path,
    registry: CoverageRegistry,
    *,
    aggr_level: int,
    domain: str,
    flows: list[str],
    reporter_code: str = "699",
    start_period: str = "202101",
) -> list[str]:
    """Published periods that are missing, revised upstream since extraction, or not successfully loaded."""
    da_glob = (bronze_dir / "reference" / "comtrade_availability" / "**" / "*.parquet").as_posix()
    trade_glob = (bronze_dir / "comtrade" / "**" / "*.parquet").as_posix()
    has_trade = any((bronze_dir / "comtrade").glob("**/*.parquet"))

    con = duckdb.connect()
    try:
        released = con.execute(
            f"""
            SELECT CAST(period AS VARCHAR), TRY_CAST(CAST(lastReleased AS VARCHAR) AS TIMESTAMP)
            FROM read_parquet('{da_glob}', union_by_name=true)
            WHERE CAST(reporterCode AS VARCHAR) = ? AND CAST(period AS VARCHAR) >= ?
            QUALIFY ROW_NUMBER() OVER (PARTITION BY period ORDER BY _extracted_at_utc DESC) = 1
            """,
            [reporter_code, start_period],
        ).fetchall()
        extracted: dict[tuple[str, str], object] = {}
        if has_trade:
            rows = con.execute(
                f"""
                SELECT CAST(period AS VARCHAR), CAST(flowCode AS VARCHAR),
                       MAX(CAST(LEFT(CAST(_extracted_at_utc AS VARCHAR), 19) AS TIMESTAMP))
                FROM read_parquet('{trade_glob}', union_by_name=true)
                WHERE CAST(reporterCode AS VARCHAR) = ? AND LENGTH(CAST(cmdCode AS VARCHAR)) = ?
                GROUP BY 1, 2
                """,
                [reporter_code, aggr_level],
            ).fetchall()
            extracted = {(p, f): ts for p, f, ts in rows}
    finally:
        con.close()

    unsuccessful = {
        str(p["period"])
        for p in registry.list_partitions("comtrade")
        if p["domain"] == domain and p["status"] in ("FAILED", "TRUNCATED", "EXTRACTED_UNVERIFIED")
    }

    def is_stale(period: str, last_released: object) -> bool:
        for flow in flows:
            loaded_at = extracted.get((period, flow))
            if loaded_at is None or (last_released is not None and last_released > loaded_at):
                return True
        return period in unsuccessful

    return sorted(period for period, last_released in released if is_stale(period, last_released))


def run_comtrade_refresh() -> dict[str, list[str]]:
    """Poll getDa and fetch only the periods that need it. Returns the refreshed periods per domain."""
    settings = get_settings()
    registry = CoverageRegistry()
    availability = ComtradeConnector(settings, registry).fetch_data_availability(force=True)
    if availability.status != "success":
        raise RuntimeError(f"UN Comtrade availability check failed: {availability.error_message}")

    bronze = settings.tradeatlas_bronze_dir
    hs2 = find_periods_to_refresh(bronze, registry, aggr_level=2, domain="trade_hs2", flows=["M", "X"])
    energy = find_periods_to_refresh(bronze, registry, aggr_level=4, domain="trade_hs4_energy", flows=["M"])

    console.print(f"[cyan]Comtrade periods to refresh: HS2={hs2 or 'none'}, Energy HS4={energy or 'none'}[/cyan]")
    if hs2:
        run_comtrade_backfill(levels=[2], periods=hs2, register_unexecuted_levels=[4, 6], force=True)
    if energy:
        run_energy_hs4_backfill(periods=energy, force=True)
    if hs2:
        run_products_backfill(periods=hs2, force=True)
    # Also retry months that are still missing or whose last refresh failed
    run_products_backfill()
    return {"trade_hs2": hs2, "trade_hs4_energy": energy}


if __name__ == "__main__":
    run_comtrade_refresh()
