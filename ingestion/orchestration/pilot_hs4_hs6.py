"""Task E Pilot: Fetch 2024-01 HS4 & HS6 (M & X) with subscription key and verify HS6->HS4->HS2 sums."""

from __future__ import annotations

import sys

import duckdb
import httpx
from rich.console import Console

from ingestion.config.settings import get_settings
from ingestion.connectors.comtrade import ComtradeConnector
from ingestion.orchestration.backfill_comtrade import (
    MVP_CHAPTERS,
    chunk_list,
    load_hs_codes_from_reference,
)
from monitoring.coverage_registry import CoverageRegistry

console = Console()


def run_pilot(period: str = "202401", reporter: str = "699") -> None:
    settings = get_settings()
    if not settings.comtrade_subscription_key.strip():
        console.print(
            "[yellow]COMTRADE_SUBSCRIPTION_KEY is not configured in .env. "
            "Add your key (and set COMTRADE_USE_PUBLIC_PREVIEW=false) to run the HS4/HS6 pilot.[/yellow]"
        )
        sys.exit(2)

    registry = CoverageRegistry()
    connector = ComtradeConnector(settings, registry, min_request_interval_sec=0.5)
    api_calls = 0
    rows_by_level_flow: dict[tuple[int, str], int] = {}

    with httpx.Client(timeout=settings.http_timeout_seconds) as client:
        for level in (4, 6):
            codes = load_hs_codes_from_reference(
                settings.tradeatlas_bronze_dir, MVP_CHAPTERS, level
            )
            chunks = chunk_list(codes, 50)
            for flow in ("M", "X"):
                total_rows = 0
                for chunk in chunks:
                    manifests = connector.fetch_partition(
                        reporter_code=reporter,
                        period=period,
                        cmd_codes=chunk,
                        flow_code=flow,
                        aggr_level=level,
                        force=True,
                        client=client,
                    )
                    api_calls += len(manifests)
                    total_rows += sum(m.row_count for m in manifests)
                rows_by_level_flow[(level, flow)] = total_rows

    console.print(f"\n[bold]Pilot Summary (period={period}, reporter={reporter})[/bold]")
    console.print(f"Total API calls used: {api_calls}")
    for (lvl, flw), cnt in sorted(rows_by_level_flow.items()):
        console.print(f"  HS{lvl} | flow={flw}: {cnt:,} rows")

    # Reconcile HS6 -> HS4 and HS4 -> HS2 per partner (report exceptions, never force match)
    bronze = settings.tradeatlas_bronze_dir.as_posix()
    con = duckdb.connect()
    for parent_lvl, child_lvl in [(4, 6), (2, 4)]:
        df_exc = con.execute(
            f"""
            WITH latest AS (
                SELECT
                    CAST(partnerCode AS INTEGER) AS partner_code,
                    CAST(flowCode AS VARCHAR) AS flow_code,
                    CAST(cmdCode AS VARCHAR) AS cmd_code,
                    LENGTH(CAST(cmdCode AS VARCHAR)) AS lvl,
                    CAST(primaryValue AS DOUBLE) AS val,
                    ROW_NUMBER() OVER (
                        PARTITION BY reporterCode, partnerCode, COALESCE(partner2Code, 0),
                                     period, flowCode, cmdCode, COALESCE(customsCode, 'C00'),
                                     COALESCE(motCode, 0)
                        ORDER BY _extracted_at_utc DESC
                    ) AS rn
                FROM read_parquet('{bronze}/comtrade/**/*.parquet', union_by_name=true)
                WHERE CAST(period AS VARCHAR) = '{period}'
                  AND CAST(reporterCode AS VARCHAR) = '{reporter}'
            ),
            cur AS (SELECT * FROM latest WHERE rn = 1),
            parents AS (
                SELECT partner_code, flow_code, cmd_code AS parent_code, SUM(val) AS parent_val
                FROM cur WHERE lvl = {parent_lvl}
                GROUP BY 1, 2, 3
            ),
            children AS (
                SELECT partner_code, flow_code, LEFT(cmd_code, {parent_lvl}) AS parent_code, SUM(val) AS child_sum
                FROM cur WHERE lvl = {child_lvl}
                GROUP BY 1, 2, 3
            )
            SELECT
                COALESCE(p.partner_code, c.partner_code) AS partner_code,
                COALESCE(p.flow_code, c.flow_code) AS flow_code,
                COALESCE(p.parent_code, c.parent_code) AS parent_code,
                COALESCE(p.parent_val, 0) AS parent_val,
                COALESCE(c.child_sum, 0) AS child_sum,
                ABS(COALESCE(p.parent_val, 0) - COALESCE(c.child_sum, 0)) AS abs_diff
            FROM parents p
            FULL OUTER JOIN children c
                ON p.partner_code = c.partner_code
               AND p.flow_code = c.flow_code
               AND p.parent_code = c.parent_code
            WHERE ABS(COALESCE(p.parent_val, 0) - COALESCE(c.child_sum, 0)) > 1.0
            ORDER BY abs_diff DESC
            """
        ).fetchdf()
        console.print(
            f"HS{child_lvl} -> HS{parent_lvl} per-partner exceptions (|diff| > $1): {len(df_exc)}"
        )
        if not df_exc.empty:
            console.print(df_exc.head(15).to_string(index=False))
    con.close()


if __name__ == "__main__":
    run_pilot()
