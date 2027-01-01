"""Source-to-target reconciliation, grain audit, per-domain gates & completeness report."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from rich.console import Console

from ingestion.config.settings import get_settings
from ingestion.connectors.world_bank import check_monthly_freshness
from monitoring.coverage_registry import CoverageRegistry

console = Console()

ENERGY_HS4_CODES = ("2701", "2709", "2710", "2711")

# Complete inventory of all Bronze datasets (4 fact sources + 11 reference datasets)
BRONZE_DATASET_GLOBS: list[tuple[str, str]] = [
    ("comtrade", "comtrade/**/*.parquet"),
    ("comtrade_annual", "comtrade_annual/**/*.parquet"),
    ("world_bank", "commodity_prices/**/*.parquet"),
    ("portwatch_port_activity", "portwatch/port_activity/**/*.parquet"),
    ("portwatch_chokepoint_activity", "portwatch/chokepoint_activity/**/*.parquet"),
    ("reference_comtrade_reporters", "reference/comtrade_reporters/**/*.parquet"),
    ("reference_comtrade_partners", "reference/comtrade_partners/**/*.parquet"),
    ("reference_comtrade_hs", "reference/comtrade_hs/**/*.parquet"),
    ("reference_comtrade_flows", "reference/comtrade_flows/**/*.parquet"),
    ("reference_comtrade_qty_units", "reference/comtrade_qty_units/**/*.parquet"),
    ("reference_comtrade_customs", "reference/comtrade_customs/**/*.parquet"),
    ("reference_comtrade_mot", "reference/comtrade_mot/**/*.parquet"),
    ("reference_comtrade_availability", "reference/comtrade_availability/**/*.parquet"),
    ("reference_hs_correspondence", "reference/hs_correspondence/**/*.parquet"),
    ("reference_portwatch_ports", "reference/portwatch_ports_reference/**/*.parquet"),
    ("reference_portwatch_chokepoints", "reference/portwatch_chokepoints_reference/**/*.parquet"),
]


def _unified_bronze_totals(con: duckdb.DuckDBPyConnection, bronze: str) -> dict[str, Any]:
    """Compute per-dataset and grand totals from ONE unified DuckDB SQL query."""
    select_parts: list[str] = []
    source_fields_by_dataset: dict[str, list[str]] = {}

    for name, rel_glob in BRONZE_DATASET_GLOBS:
        full_glob = f"{bronze}/{rel_glob}"
        matches = list(Path(".").glob(full_glob))
        if not matches:
            continue
        cols = [
            c[0]
            for c in con.execute(
                f"DESCRIBE SELECT * FROM read_parquet('{full_glob}', union_by_name=true)"
            ).fetchall()
        ]
        source_fields_by_dataset[name] = [c for c in cols if not c.startswith("_")]
        select_parts.append(
            f"""
            SELECT
                '{name}' AS dataset_name,
                COUNT(*) AS total_bronze_rows,
                COUNT(DISTINCT _record_hash) AS unique_record_hashes,
                COUNT(DISTINCT _batch_id) AS batch_count,
                {len(source_fields_by_dataset[name])} AS source_field_count
            FROM read_parquet('{full_glob}', union_by_name=true)
            """
        )

    if not select_parts:
        return {"rows": [], "grand_total": {}}

    union_sql = "\nUNION ALL\n".join(select_parts)
    df = con.execute(
        f"""
        WITH per_dataset AS (
            {union_sql}
        )
        SELECT * FROM per_dataset
        UNION ALL
        SELECT
            'GRAND_TOTAL' AS dataset_name,
            CAST(SUM(total_bronze_rows) AS BIGINT) AS total_bronze_rows,
            CAST(SUM(unique_record_hashes) AS BIGINT) AS unique_record_hashes,
            CAST(SUM(batch_count) AS BIGINT) AS batch_count,
            NULL AS source_field_count
        FROM per_dataset
        """
    ).fetchdf()

    records = df.to_dict(orient="records")
    grand_total = next((r for r in records if r["dataset_name"] == "GRAND_TOTAL"), {})
    per_ds = [r for r in records if r["dataset_name"] != "GRAND_TOTAL"]
    return {
        "rows": per_ds,
        "grand_total": grand_total,
        "source_fields_by_dataset": source_fields_by_dataset,
    }


def _verify_comtrade(
    con: duckdb.DuckDBPyConnection,
    bronze: str,
    registry: CoverageRegistry,
    *,
    aggr_level: int = 2,
    domain: str = "trade_hs2",
    cmd_codes: tuple[str, ...] | None = None,
    flows: tuple[str, ...] = ("M", "X"),
    reporter_code: str = "699",
    tolerance_pct: float = 0.01,
) -> dict[str, Any]:
    """Verify one Comtrade domain against Data Availability (getDa) and partner-sum == World total."""
    ct_glob = f"{bronze}/comtrade/**/*.parquet"
    da_glob = f"{bronze}/reference/comtrade_availability/**/*.parquet"
    code_filter = (
        "AND CAST(cmdCode AS VARCHAR) IN (" + ", ".join(f"'{c}'" for c in cmd_codes) + ")"
        if cmd_codes
        else ""
    )

    da_matches = list(Path(".").glob(da_glob))
    da_periods: dict[str, dict[str, Any]] = {}
    if da_matches:
        df_da = con.execute(
            f"""
            SELECT
                CAST(period AS VARCHAR) AS period,
                CAST(classificationCode AS VARCHAR) AS classification_code,
                CAST(totalRecords AS BIGINT) AS total_records,
                CAST(firstReleased AS VARCHAR) AS first_released,
                CAST(lastReleased AS VARCHAR) AS last_released
            FROM read_parquet('{da_glob}', union_by_name=true)
            WHERE CAST(period AS VARCHAR) >= '202101'
            QUALIFY ROW_NUMBER() OVER (PARTITION BY period ORDER BY _extracted_at_utc DESC) = 1
            ORDER BY period
            """
        ).fetchdf()
        for row in df_da.to_dict(orient="records"):
            da_periods[row["period"]] = row

    # Deduplicate Comtrade HS2 to latest extracted version per business key before checking sums
    df_check = con.execute(
        f"""
        WITH latest AS (
            SELECT
                CAST(period AS VARCHAR) AS period,
                CAST(reporterCode AS VARCHAR) AS reporter_code,
                CAST(partnerCode AS INTEGER) AS partner_code,
                COALESCE(CAST(partner2Code AS INTEGER), 0) AS partner2_code,
                CAST(flowCode AS VARCHAR) AS flow_code,
                CAST(cmdCode AS VARCHAR) AS cmd_code,
                CAST(classificationCode AS VARCHAR) AS classification_code,
                COALESCE(CAST(customsCode AS VARCHAR), 'C00') AS customs_code,
                COALESCE(CAST(motCode AS INTEGER), 0) AS mot_code,
                CAST(primaryValue AS DOUBLE) AS primary_value,
                ROW_NUMBER() OVER (
                    PARTITION BY reporterCode, partnerCode, COALESCE(partner2Code, 0),
                                 period, flowCode, cmdCode, COALESCE(customsCode, 'C00'),
                                 COALESCE(motCode, 0)
                    ORDER BY _extracted_at_utc DESC
                ) AS rn
            FROM read_parquet('{ct_glob}', union_by_name=true)
            WHERE LENGTH(CAST(cmdCode AS VARCHAR)) = {aggr_level}
              {code_filter}
              AND CAST(reporterCode AS VARCHAR) = '{reporter_code}'
              AND CAST(flowCode AS VARCHAR) IN ({", ".join(f"'{f}'" for f in flows)})
        ),
        dedup AS (
            SELECT * FROM latest WHERE rn = 1
        )
        SELECT
            period,
            flow_code,
            cmd_code,
            MAX(classification_code) AS classification_code,
            SUM(CASE WHEN partner_code = 0 THEN primary_value ELSE 0 END) AS world_total_usd,
            SUM(CASE WHEN partner_code != 0 THEN primary_value ELSE 0 END) AS partner_sum_usd,
            COUNT(CASE WHEN partner_code = 0 THEN 1 END) AS world_row_count,
            COUNT(CASE WHEN partner_code != 0 THEN 1 END) AS partner_row_count
        FROM dedup
        GROUP BY 1, 2, 3
        ORDER BY 1, 2, 3
        """
    ).fetchdf()

    exceptions: list[dict[str, Any]] = []
    passed_cells = 0
    period_flow_pass: dict[tuple[str, str], bool] = {}

    for row in df_check.to_dict(orient="records"):
        period = row["period"]
        flow = row["flow_code"]
        cmd = row["cmd_code"]
        world_val = float(row["world_total_usd"] or 0.0)
        partner_sum = float(row["partner_sum_usd"] or 0.0)
        diff = abs(world_val - partner_sum)
        pct_diff = (diff / world_val * 100.0) if world_val > 0 else (0.0 if diff == 0 else 100.0)
        in_da = period in da_periods
        cell_ok = (
            row["world_row_count"] == 1
            and in_da
            and (pct_diff <= tolerance_pct or diff <= 1.0)
        )
        if cell_ok:
            passed_cells += 1
        else:
            exceptions.append(
                {
                    "period": period,
                    "flow_code": flow,
                    "cmd_code": cmd,
                    "world_total_usd": round(world_val, 2),
                    "partner_sum_usd": round(partner_sum, 2),
                    "abs_diff_usd": round(diff, 2),
                    "pct_diff": round(pct_diff, 6),
                    "world_row_count": int(row["world_row_count"]),
                    "in_data_availability": in_da,
                }
            )
        key = (period, flow)
        period_flow_pass[key] = period_flow_pass.get(key, True) and cell_ok

    # Check if any published DA period (>= 202101) is missing from Bronze HS2
    extracted_periods = set(df_check["period"].unique())
    missing_da_periods = sorted(set(da_periods.keys()) - extracted_periods)

    # Update Coverage Registry statuses for HS2 partitions based on verification
    for (period, flow), ok in period_flow_pass.items():
        da_info = da_periods.get(period)
        # Note: total_records in getDa is for all HS levels; for HS2 partition verification we record VERIFIED
        if ok and da_info is not None:
            registry.update_status_where(
                source_name="comtrade",
                period=period,
                flow_code=flow,
                aggr_level=aggr_level,
                domain=domain,
                new_status="VERIFIED",
                error_message=None,
                skip_pending=True,
            )
        else:
            registry.update_status_where(
                source_name="comtrade",
                period=period,
                flow_code=flow,
                aggr_level=aggr_level,
                domain=domain,
                new_status="EXTRACTED_UNVERIFIED",
                error_message="Partner-sum != World total or period absent from getDa.",
                skip_pending=True,
            )

    # Also align HS4 and HS6 PENDING partitions against getDa: mark unpublished months (e.g. 202609-202612) NOT_PUBLISHED
    if da_periods:
        published_set = set(da_periods.keys())
        for lvl in (4, 6):
            for part in registry.list_partitions("comtrade"):
                if part.get("aggr_level") != lvl:
                    continue
                p_period = str(part.get("period") or "")
                p_flow = str(part.get("flow_code") or "")
                if p_period and p_period not in published_set and part.get("status") == "PENDING":
                    registry.update_status_where(
                        source_name="comtrade",
                        period=p_period,
                        flow_code=p_flow,
                        aggr_level=lvl,
                        new_status="NOT_PUBLISHED",
                        error_message="Period not published in UN Comtrade getDa.",
                    )

    # ClassificationCode breakdown by period range
    cls_df = con.execute(
        f"""
        SELECT
            CAST(classificationCode AS VARCHAR) AS classification_code,
            MIN(CAST(period AS VARCHAR)) AS min_period,
            MAX(CAST(period AS VARCHAR)) AS max_period,
            COUNT(DISTINCT CAST(period AS VARCHAR)) AS distinct_periods,
            COUNT(DISTINCT _record_hash) AS unique_records
        FROM read_parquet('{ct_glob}', union_by_name=true)
        WHERE CAST(reporterCode AS VARCHAR) = '{reporter_code}'
        GROUP BY 1
        ORDER BY 2
        """
    ).fetchdf()

    return {
        "da_published_periods_since_2021": len(da_periods),
        "da_min_period": min(da_periods.keys()) if da_periods else None,
        "da_max_period": max(da_periods.keys()) if da_periods else None,
        "da_latest_release_date": (
            da_periods[max(da_periods.keys())]["last_released"] if da_periods else None
        ),
        "missing_published_periods": missing_da_periods,
        "cells_checked": len(df_check),
        "cells_passed": passed_cells,
        "exceptions": exceptions,
        "classification_by_period_range": cls_df.to_dict(orient="records"),
    }


def _version_expression(con: duckdb.DuckDBPyConnection, name: str, glob_path: str) -> str:
    """SQL that identifies one version of a record.

    IMF renumbers ObjectId between downloads, so PortWatch rows are compared by their published values.
    """
    if not name.startswith("portwatch"):
        return "_record_hash"
    described = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{glob_path}', union_by_name=true)").fetchall()
    values = [f'"{c[0]}"' for c in described if not c[0].startswith("_") and c[0] != "ObjectId"]
    return f"md5(CAST(ROW({', '.join(values)}) AS VARCHAR))"


def _audit_business_key_grains(con: duckdb.DuckDBPyConnection, bronze: str) -> list[dict[str, Any]]:
    """Test uniqueness on business keys separately from _record_hash and report multi-version keys."""
    specs = [
        (
            "comtrade",
            f"{bronze}/comtrade/**/*.parquet",
            "reporterCode, partnerCode, COALESCE(partner2Code, 0), period, flowCode, cmdCode, COALESCE(customsCode, 'C00'), COALESCE(motCode, 0)",
        ),
        (
            "world_bank",
            f"{bronze}/commodity_prices/**/*.parquet",
            "price_month, commodity_name",
        ),
        (
            "portwatch_port_activity",
            f"{bronze}/portwatch/port_activity/**/*.parquet",
            "portid, year, month, day",
        ),
        (
            "portwatch_chokepoint_activity",
            f"{bronze}/portwatch/chokepoint_activity/**/*.parquet",
            "portid, year, month, day",
        ),
    ]

    results: list[dict[str, Any]] = []
    for name, glob_path, key_expr in specs:
        if not list(Path(".").glob(glob_path)):
            continue
        version = _version_expression(con, name, glob_path)
        row = con.execute(
            f"""
            WITH grouped AS (
                SELECT
                    CONCAT_WS('|', {key_expr}) AS bkey,
                    COUNT(*) AS raw_occurrences,
                    COUNT(DISTINCT {version}) AS distinct_versions,
                    COUNT(DISTINCT _batch_id) AS distinct_batches
                FROM read_parquet('{glob_path}', union_by_name=true)
                GROUP BY 1
            ),
            within_batch_dups AS (
                SELECT COUNT(*) AS dup_count
                FROM (
                    SELECT _batch_id, CONCAT_WS('|', {key_expr}) AS bkey, COUNT(*) AS c
                    FROM read_parquet('{glob_path}', union_by_name=true)
                    GROUP BY 1, 2
                    HAVING COUNT(*) > 1
                )
            )
            SELECT
                COUNT(*) AS distinct_business_keys,
                CAST(SUM(raw_occurrences) AS BIGINT) AS total_bronze_rows,
                CAST(SUM(CASE WHEN distinct_versions > 1 THEN 1 ELSE 0 END) AS BIGINT) AS keys_with_multiple_versions,
                (SELECT dup_count FROM within_batch_dups) AS within_batch_key_duplicates
            FROM grouped
            """
        ).fetchone()

        # Sample keys with multiple versions (if any)
        multi_df = con.execute(
            f"""
            SELECT
                CONCAT_WS('|', {key_expr}) AS business_key,
                COUNT(DISTINCT {version}) AS version_count,
                COUNT(DISTINCT _batch_id) AS batch_count
            FROM read_parquet('{glob_path}', union_by_name=true)
            GROUP BY 1
            HAVING COUNT(DISTINCT {version}) > 1
            ORDER BY version_count DESC, business_key
            LIMIT 10
            """
        ).fetchdf()

        results.append(
            {
                "source_name": name,
                "business_key_columns": key_expr,
                "distinct_business_keys": int(row[0]),
                "total_bronze_rows": int(row[1]),
                "within_batch_key_duplicates": int(row[3]),
                "keys_with_multiple_versions": int(row[2]),
                "sample_multi_version_keys": multi_df.to_dict(orient="records"),
            }
        )
    return results


def write_domain_gates(
    domain_gates: dict[str, dict[str, Any]],
    bronze_dir: Path,
    *,
    evaluated_at_utc: str,
) -> Path:
    """Persist evaluated gates as Parquet so dbt reads real gate status instead of a literal."""
    df = pd.DataFrame(
        [
            {
                "domain_name": domain,
                "gate_status": gate["gate"],
                **{
                    key: int(gate[key])
                    for key in (
                        "total_partitions",
                        "verified",
                        "extracted_unverified",
                        "not_published",
                        "truncated",
                        "failed",
                        "pending",
                    )
                },
                "blockers": "; ".join(gate["blockers"]),
                "evaluated_at_utc": evaluated_at_utc,
            }
            for domain, gate in domain_gates.items()
        ]
    )
    out_path = bronze_dir / "ops" / "domain_gates" / "domain_gates.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    return out_path


def write_quarantine_summary(bronze_dir: Path) -> pd.DataFrame:
    """Combine all quarantine batches into one fixed-schema file, written even when nothing was rejected."""
    rows: list[dict[str, Any]] = []
    for path in sorted((bronze_dir / "quarantine").glob("*/batch_*.parquet")):
        quarantined_at = datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
        for rec in pd.read_parquet(path).to_dict(orient="records"):
            rows.append(
                {
                    "source_name": path.parent.name,
                    "batch_id": path.stem.removeprefix("batch_"),
                    "raw_payload": rec["_raw_payload"],
                    "quarantine_reason": rec["_quarantine_reason"],
                    "quarantined_at_utc": quarantined_at,
                }
            )
    columns = ["source_name", "batch_id", "raw_payload", "quarantine_reason", "quarantined_at_utc"]
    df = pd.DataFrame(rows, columns=columns).astype("string")
    out_path = bronze_dir / "ops" / "quarantined_records" / "quarantined_records.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    return df


def generate_completeness_report() -> dict[str, Any]:
    settings = get_settings()
    registry = CoverageRegistry()
    registry.migrate_legacy_statuses()

    con = duckdb.connect()
    bronze = settings.tradeatlas_bronze_dir.as_posix()
    now_dt = datetime.now(UTC)
    now_iso = now_dt.isoformat()

    # 1. Verify Comtrade HS2 and Energy HS4 against getDa and partner-sum == World total
    comtrade_verification = _verify_comtrade(con, bronze, registry)
    energy_verification = _verify_comtrade(
        con,
        bronze,
        registry,
        aggr_level=4,
        domain="trade_hs4_energy",
        cmd_codes=ENERGY_HS4_CODES,
        flows=("M",),
    )
    products_verification = _verify_comtrade(con, bronze, registry, aggr_level=4, domain="trade_hs4")

    # 2. Unified Bronze totals from ONE SQL query
    unified_totals = _unified_bronze_totals(con, bronze)

    # 3. Business-key grain & multi-version audit
    grain_audit = _audit_business_key_grains(con, bronze)

    # 4. World Bank coverage & freshness check
    wb_coverage: dict[str, Any] = {}
    wb_glob = f"{bronze}/commodity_prices/**/*.parquet"
    if list(Path(".").glob(wb_glob)):
        row = con.execute(
            f"""
            WITH latest AS (
                SELECT
                    price_month,
                    commodity_name,
                    price_unit,
                    benchmark_price_usd,
                    ROW_NUMBER() OVER (
                        PARTITION BY price_month, commodity_name
                        ORDER BY _extracted_at_utc DESC
                    ) AS rn
                FROM read_parquet('{wb_glob}', union_by_name=true)
            )
            SELECT
                MIN(price_month) AS min_month,
                MAX(price_month) AS max_month,
                COUNT(DISTINCT price_month) AS distinct_months,
                COUNT(DISTINCT commodity_name) AS distinct_commodities,
                COUNT(*) AS latest_unique_observations,
                COUNT(benchmark_price_usd) AS non_null_observations,
                SUM(CASE WHEN benchmark_price_usd IS NULL THEN 1 ELSE 0 END) AS null_observations
            FROM latest
            WHERE rn = 1
            """
        ).fetchone()
        max_month = str(row[1])
        is_fresh, lag_months = check_monthly_freshness(
            max_month,
            run_date=now_dt.date(),
            max_stale_months=settings.worldbank_max_stale_months,
        )
        wb_coverage = {
            "min_month": str(row[0]),
            "max_month": max_month,
            "distinct_months": int(row[2]),
            "distinct_commodities": int(row[3]),
            "latest_unique_observations": int(row[4]),
            "non_null_observations": int(row[5]),
            "null_observations_preserved": int(row[6]),
            "freshness_lag_months": lag_months,
            "freshness_pass": is_fresh,
        }

    # 5. Per-domain Gold Gates & Registry summary
    registry_summary = registry.summary_by_source()
    domain_gates = registry.evaluate_domain_gates()
    write_domain_gates(domain_gates, settings.tradeatlas_bronze_dir, evaluated_at_utc=now_iso)
    write_quarantine_summary(settings.tradeatlas_bronze_dir)

    all_partitions = registry.list_partitions()
    failed_partitions = [p for p in all_partitions if p["status"] == "FAILED"]
    truncated_partitions = [p for p in all_partitions if p["status"] == "TRUNCATED"]
    unverified_partitions = [p for p in all_partitions if p["status"] == "EXTRACTED_UNVERIFIED"]
    pending_partitions = [p for p in all_partitions if p["status"] == "PENDING"]
    not_published_partitions = [p for p in all_partitions if p["status"] == "NOT_PUBLISHED"]

    report = {
        "generated_at_utc": now_iso,
        "domain_gates": domain_gates,
        "unified_bronze_totals": unified_totals["rows"],
        "grand_total": unified_totals["grand_total"],
        "registry_summary": registry_summary,
        "comtrade_hs2_verification": comtrade_verification,
        "comtrade_energy_hs4_verification": energy_verification,
        "comtrade_products_hs4_verification": products_verification,
        "world_bank_coverage": wb_coverage,
        "grain_audit": grain_audit,
        "status_counts": {
            "FAILED": len(failed_partitions),
            "TRUNCATED": len(truncated_partitions),
            "EXTRACTED_UNVERIFIED": len(unverified_partitions),
            "PENDING": len(pending_partitions),
            "NOT_PUBLISHED": len(not_published_partitions),
        },
        "failed_partitions": failed_partitions[:50],
        "truncated_partitions": truncated_partitions[:50],
        "unverified_partitions": unverified_partitions[:50],
        "not_published_partitions_sample": not_published_partitions[:30],
    }

    json_path = Path("monitoring/completeness_report.json")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    # Build Markdown report
    md: list[str] = [
        "# TradeAtlas — Source Data Coverage Audit & Completeness Report",
        "",
        f"- **Generated (UTC)**: `{now_iso}`",
        "",
        "## 1. Per-Domain Gold Modelling Gate",
        "*`NOT_PUBLISHED` partitions do not block any gate, but remain eligible for re-polling on subsequent runs.*",
        "",
        "| Domain | Gate | Total | VERIFIED | EXTRACTED_UNVERIFIED | NOT_PUBLISHED | TRUNCATED | FAILED | PENDING | Blockers |",
        "| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for dom, g in domain_gates.items():
        blockers_str = "; ".join(g["blockers"]) if g["blockers"] else "None"
        md.append(
            f"| `{dom}` | **{g['gate']}** | {g['total_partitions']} | {g['verified']} | "
            f"{g['extracted_unverified']} | {g['not_published']} | {g['truncated']} | "
            f"{g['failed']} | {g['pending']} | {blockers_str} |"
        )

    md.extend(
        [
            "",
            "## 2. Unified Bronze Inventory & Totals (Single SQL Query)",
            "*Includes all 4 fact sources and all 11 reference tables (resolving the prior 86-row discrepancy where `comtrade_flows`, `comtrade_qty_units`, `comtrade_customs`, and `comtrade_mot` were omitted from the summary query).*",
            "",
            "| Dataset | Total Bronze Rows | Unique `_record_hash` | Batches | Source Fields Preserved |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in unified_totals["rows"]:
        md.append(
            f"| `{row['dataset_name']}` | {int(row['total_bronze_rows']):,} | "
            f"{int(row['unique_record_hashes']):,} | {int(row['batch_count'])} | "
            f"{int(row['source_field_count'])} |"
        )
    gt = unified_totals["grand_total"]
    if gt:
        md.append(
            f"| **GRAND_TOTAL** | **{int(gt['total_bronze_rows']):,}** | "
            f"**{int(gt['unique_record_hashes']):,}** | **{int(gt['batch_count'])}** | — |"
        )

    md.extend(
        [
            "",
            "## 3. Coverage Registry Summary (6-State Taxonomy)",
            "| Source | Total | VERIFIED | EXTRACTED_UNVERIFIED | NOT_PUBLISHED | TRUNCATED | FAILED | PENDING | Upstream Expected | Extracted Rows | Unique Hashes |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in registry_summary:
        exp = r["sum_upstream_expected_rows"]
        exp_str = "DA-Verified" if r["source_name"] == "comtrade" else (
            "N/A" if exp is None or str(exp) == "nan" else f"{int(exp):,}"
        )
        md.append(
            f"| `{r['source_name']}` | {int(r['total_partitions'])} | {int(r['verified'])} | "
            f"{int(r['extracted_unverified'])} | {int(r['not_published'])} | {int(r['truncated'])} | "
            f"{int(r['failed'])} | {int(r['pending'])} | {exp_str} | "
            f"{int(r['sum_extracted_rows']):,} | {int(r['sum_unique_hashes']):,} |"
        )

    md.extend(
        [
            "",
            "## 4. UN Comtrade HS2 Independent Verification (Data Availability + Partner-Sum Check)",
            f"- **Upstream Published Periods (`getDa`, >=202101)**: {comtrade_verification['da_published_periods_since_2021']} "
            f"(`{comtrade_verification['da_min_period']}` to `{comtrade_verification['da_max_period']}`, "
            f"latest release: `{comtrade_verification['da_latest_release_date']}`)",
            f"- **Missing Published Periods**: {comtrade_verification['missing_published_periods'] or 'None'}",
            f"- **Partner Sum == World Total (`partnerCode=0`) Check**: "
            f"**{comtrade_verification['cells_passed']} / {comtrade_verification['cells_checked']}** "
            f"`period × flow × chapter` cells passed (tolerance: 0.01% or $1)",
            f"- **Reconciliation Exceptions**: {len(comtrade_verification['exceptions'])}",
            f"- **Energy HS4 Partner Sum == World Total Check**: "
            f"**{energy_verification['cells_passed']} / {energy_verification['cells_checked']}** cells passed",
            f"- **All Products HS4 Partner Sum == World Total Check**: "
            f"**{products_verification['cells_passed']} / {products_verification['cells_checked']}** cells passed",
            "",
            "### Classification Code (`classificationCode`) by Period Range (India `699`)",
            "| Classification | Min Period | Max Period | Distinct Months | Unique Records |",
            "| --- | --- | --- | ---: | ---: |",
        ]
    )
    for c in comtrade_verification["classification_by_period_range"]:
        md.append(
            f"| `{c['classification_code']}` | {c['min_period']} | {c['max_period']} | "
            f"{int(c['distinct_periods'])} | {int(c['unique_records']):,} |"
        )

    if comtrade_verification["exceptions"]:
        md.extend(
            [
                "",
                "### Comtrade Partner-Sum Exceptions",
                "| Period | Flow | HS2 | World Total (USD) | Partner Sum (USD) | Abs Diff (USD) | Pct Diff (%) |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for ex in comtrade_verification["exceptions"][:25]:
            md.append(
                f"| {ex['period']} | {ex['flow_code']} | {ex['cmd_code']} | "
                f"{ex['world_total_usd']:,.2f} | {ex['partner_sum_usd']:,.2f} | "
                f"{ex['abs_diff_usd']:,.2f} | {ex['pct_diff']:.6f}% |"
            )

    md.extend(
        [
            "",
            "## 5. World Bank Commodity Markets Freshness & Coverage",
            f"- **Date Range**: `{wb_coverage.get('min_month')}` to `{wb_coverage.get('max_month')}` "
            f"({wb_coverage.get('distinct_months', 0)} months × {wb_coverage.get('distinct_commodities', 0)} commodities)",
            f"- **Latest Unique Observations**: {wb_coverage.get('latest_unique_observations', 0):,} "
            f"({wb_coverage.get('non_null_observations', 0):,} non-null, "
            f"{wb_coverage.get('null_observations_preserved', 0):,} missing preserved as `NULL`)",
            f"- **Freshness Check (<= {settings.worldbank_max_stale_months} months lag)**: "
            f"**{'PASS' if wb_coverage.get('freshness_pass') else 'FAIL'}** "
            f"(lag = {wb_coverage.get('freshness_lag_months')} months)",
            "",
            "## 6. Business-Key Grain Uniqueness & Multi-Version History",
            "*`_record_hash` is computed strictly over the validated source record payload and excludes `_batch_id`, `_source_name`, and `_extracted_at_utc`. PortWatch versions also ignore `ObjectId`, which IMF renumbers between downloads.*",
            "",
            "| Source | Business Key Columns | Distinct Keys | Total Bronze Rows | Within-Batch Key Dups | Keys With Multiple Versions |",
            "| --- | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for g in grain_audit:
        md.append(
            f"| `{g['source_name']}` | `{g['business_key_columns']}` | "
            f"{g['distinct_business_keys']:,} | {g['total_bronze_rows']:,} | "
            f"{g['within_batch_key_duplicates']:,} | {g['keys_with_multiple_versions']:,} |"
        )
    for g in grain_audit:
        if g["sample_multi_version_keys"]:
            md.append(f"\n#### Sample Multi-Version Keys in `{g['source_name']}` (Revised Across Batches)")
            for item in g["sample_multi_version_keys"][:10]:
                md.append(
                    f"- `{item['business_key']}`: {item['version_count']} distinct hashes across {item['batch_count']} batches"
                )

    md_path = Path("docs/data_dictionary/completeness_report.md")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    con.close()
    console.print(f"[green]Wrote {md_path} and {json_path}[/green]")
    return report


if __name__ == "__main__":
    generate_completeness_report()
