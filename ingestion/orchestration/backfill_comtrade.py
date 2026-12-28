"""Partitioned, checkpointed UN Comtrade historical backfill (2021–latest, M & X, HS2/HS4/HS6)."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx
from rich.console import Console

from ingestion.config.settings import get_settings
from ingestion.connectors.comtrade import ComtradeConnector
from monitoring.coverage_registry import CoverageRegistry, PartitionCoverage

console = Console()

MVP_CHAPTERS = ["27", "30", "85"]


def generate_monthly_periods(start_year: int = 2021, end_year: int | None = None) -> list[str]:
    now = datetime.now(UTC)
    max_y = end_year or now.year
    periods: list[str] = []
    for y in range(start_year, max_y + 1):
        max_m = now.month if y == now.year else 12
        for m in range(1, max_m + 1):
            periods.append(f"{y:04d}{m:02d}")
    return periods


def load_hs_codes_from_reference(
    bronze_dir: Path,
    chapters: list[str],
    aggr_level: int,
) -> list[str]:
    """Read official HS codes at the requested digit length (2, 4, or 6) from bronze/reference/comtrade_hs."""
    if aggr_level == 2:
        return list(chapters)

    hs_glob = str(bronze_dir / "reference" / "comtrade_hs" / "**" / "*.parquet")
    con = duckdb.connect()
    prefixes = tuple(chapters)
    like_clause = " OR ".join(f"CAST(id AS VARCHAR) LIKE '{c}%'" for c in prefixes)
    rows = con.execute(
        f"""
        SELECT DISTINCT CAST(id AS VARCHAR) AS code
        FROM read_parquet('{hs_glob}', union_by_name=true)
        WHERE LENGTH(CAST(id AS VARCHAR)) = {aggr_level}
          AND ({like_clause})
        ORDER BY code
        """
    ).fetchall()
    con.close()
    return [r[0] for r in rows]


def chunk_list(items: list[str], chunk_size: int) -> list[list[str]]:
    return [items[i : i + chunk_size] for i in range(0, len(items), chunk_size)]


def run_comtrade_backfill(
    *,
    reporters: list[str] | None = None,
    flows: list[str] | None = None,
    chapters: list[str] | None = None,
    levels: list[int] | None = None,
    start_year: int = 2021,
    end_year: int | None = None,
    periods: list[str] | None = None,
    register_unexecuted_levels: list[int] | None = None,
    force: bool = False,
) -> None:
    settings = get_settings()
    registry = CoverageRegistry()
    connector = ComtradeConnector(settings, registry)

    reporters = reporters or ["699"]
    flows = flows or ["M", "X"]
    chapters = chapters or MVP_CHAPTERS
    levels = levels or [2]
    periods = periods or generate_monthly_periods(start_year=start_year, end_year=end_year)

    console.rule(
        f"[bold blue]TradeAtlas UN Comtrade Backfill "
        f"(reporters={reporters}, flows={flows}, levels={levels}, periods={periods[0]}..{periods[-1]})[/bold blue]"
    )

    with httpx.Client(timeout=settings.http_timeout_seconds) as client:
        for reporter in reporters:
            for level in levels:
                codes = load_hs_codes_from_reference(
                    settings.tradeatlas_bronze_dir, chapters, level
                )
                # Batch size: all 3 HS2 chapters together (auto-subdivides if >=500);
                # for HS4/HS6 use larger chunks if subscription key, smaller if preview
                chunk_size = (
                    50
                    if connector._use_subscription
                    else (3 if level == 2 else (5 if level == 4 else 10))
                )
                code_chunks = chunk_list(codes, chunk_size)
                console.print(
                    f"[cyan]Reporter {reporter} | HS{level} ({len(codes)} codes in "
                    f"{len(code_chunks)} chunks) × {len(periods)} months × {len(flows)} flows[/cyan]"
                )

                consecutive_empty_months = 0
                for period in periods:
                    period_had_data = False
                    for flow in flows:
                        for chunk in code_chunks:
                            manifests = connector.fetch_partition(
                                reporter_code=reporter,
                                period=period,
                                cmd_codes=chunk,
                                flow_code=flow,
                                aggr_level=level,
                                force=force,
                                client=client,
                            )
                            if any(m.row_count > 0 for m in manifests):
                                period_had_data = True
                            # If skipped due to checkpoint, check registry
                            if not manifests:
                                period_had_data = True
                    if period_had_data:
                        consecutive_empty_months = 0
                    else:
                        consecutive_empty_months += 1
                    # Log progress every 12 months
                    if period.endswith("12") or period == periods[-1]:
                        console.print(f"  Completed through period {period}")

            # Explicitly register any unexecuted levels (e.g., HS4/HS6 when preview-limited) as pending
            for pending_level in register_unexecuted_levels or []:
                pending_codes = load_hs_codes_from_reference(
                    settings.tradeatlas_bronze_dir, chapters, pending_level
                )
                for flow in flows:
                    for period in periods:
                        pkey = (
                            f"reporter={reporter}|period={period}|flow={flow}"
                            f"|aggr={pending_level}|cmd=ALL_{len(pending_codes)}_CODES"
                        )
                        if not registry.is_partition_complete("comtrade", pkey):
                            registry.record_partition(
                                PartitionCoverage(
                                    source_name="comtrade",
                                    partition_key=pkey,
                                    reporter_code=reporter,
                                    period=period,
                                    flow_code=flow,
                                    aggr_level=pending_level,
                                    cmd_scope=f"{len(pending_codes)} HS{pending_level} codes under {','.join(chapters)}",
                                    status="PENDING",
                                    error_message=(
                                        "Pending: UN Comtrade public preview is capped at 500 rows/call "
                                        "and ~1 req/sec. Configure COMTRADE_SUBSCRIPTION_KEY in .env "
                                        "(100,000 rows/call free tier) to backfill HS4/HS6 in minutes."
                                    ),
                                )
                            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="UN Comtrade partitioned historical backfill")
    parser.add_argument("--levels", default="2", help="Comma-separated HS levels to fetch (e.g. 2 or 2,4,6)")
    parser.add_argument("--register-pending", default="4,6", help="Comma-separated HS levels to register as pending")
    parser.add_argument("--start-year", type=int, default=2021)
    parser.add_argument("--end-year", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    levels = [int(x) for x in args.levels.split(",") if x.strip()]
    pending = [int(x) for x in args.register_pending.split(",") if x.strip()]
    run_comtrade_backfill(
        levels=levels,
        register_unexecuted_levels=pending,
        start_year=args.start_year,
        end_year=args.end_year,
        force=args.force,
    )
