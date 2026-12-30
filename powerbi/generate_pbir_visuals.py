"""Generate PBIR visual.json containers across all 7 TradeAtlas Power BI report pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PAGES_DIR = Path("powerbi/TradeAtlas.Report/definition/pages")
VISUAL_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "visualContainer/1.7.0/schema.json"
)


def _measure(prop: str, entity: str = "_Measures") -> dict[str, Any]:
    return {
        "field": {
            "Measure": {
                "Expression": {"SourceRef": {"Entity": entity}},
                "Property": prop,
            }
        },
        "queryRef": f"{entity}.{prop}",
    }


def _col(entity: str, prop: str) -> dict[str, Any]:
    return {
        "field": {
            "Column": {
                "Expression": {"SourceRef": {"Entity": entity}},
                "Property": prop,
            }
        },
        "queryRef": f"{entity}.{prop}",
    }


def _agg_col(entity: str, prop: str, func: int = 0) -> dict[str, Any]:
    # func: 0=Sum, 1=Avg, 3=Min, 4=Max
    return {
        "field": {
            "Aggregation": {
                "Expression": {
                    "Column": {
                        "Expression": {"SourceRef": {"Entity": entity}},
                        "Property": prop,
                    }
                },
                "Function": func,
            }
        },
        "queryRef": f"Sum({entity}.{prop})",
    }


def _title_obj(title: str) -> dict[str, Any]:
    safe = title.replace("'", "''")
    return {
        "title": [
            {
                "properties": {
                    "show": {"expr": {"Literal": {"Value": "true"}}},
                    "text": {"expr": {"Literal": {"Value": f"'{safe}'"}}},
                }
            }
        ]
    }


def _card(
    name: str,
    title: str,
    measure_name: str,
    x: int,
    y: int,
    w: int = 295,
    h: int = 120,
    z: int = 1,
) -> dict[str, Any]:
    return {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "card",
            "query": {
                "queryState": {
                    "Values": {"projections": [_measure(measure_name)]},
                }
            },
            "visualContainerObjects": _title_obj(title),
        },
    }


def _line_chart(
    name: str,
    title: str,
    category: dict[str, Any],
    values: list[dict[str, Any]],
    x: int,
    y: int,
    w: int,
    h: int,
    z: int = 10,
    series: dict[str, Any] | None = None,
) -> dict[str, Any]:
    qstate: dict[str, Any] = {
        "Category": {"projections": [category]},
        "Y": {"projections": values},
    }
    if series is not None:
        qstate["Series"] = {"projections": [series]}
    return {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "lineChart",
            "query": {"queryState": qstate},
            "visualContainerObjects": _title_obj(title),
        },
    }


def _bar_or_col_chart(
    name: str,
    visual_type: str,
    title: str,
    category: dict[str, Any],
    values: list[dict[str, Any]],
    x: int,
    y: int,
    w: int,
    h: int,
    z: int = 11,
) -> dict[str, Any]:
    return {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": visual_type,
            "query": {
                "queryState": {
                    "Category": {"projections": [category]},
                    "Y": {"projections": values},
                }
            },
            "visualContainerObjects": _title_obj(title),
        },
    }


def _table(
    name: str,
    title: str,
    projections: list[dict[str, Any]],
    x: int,
    y: int,
    w: int,
    h: int,
    z: int = 12,
) -> dict[str, Any]:
    return {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "tableEx",
            "query": {
                "queryState": {
                    "Values": {"projections": projections},
                }
            },
            # Totals would add up or average unrelated rows
            "objects": {"total": [{"properties": {"totals": {"expr": {"Literal": {"Value": "false"}}}}}]},
            "visualContainerObjects": _title_obj(title),
        },
    }


def _in_filter(entity: str, prop: str, values: list[str]) -> dict[str, Any]:
    """Semantic query filter: ``entity[prop] IN values`` (values are DAX-style literals)."""
    return {
        "Version": 2,
        "From": [{"Name": "t", "Entity": entity, "Type": 0}],
        "Where": [
            {
                "Condition": {
                    "In": {
                        "Expressions": [
                            {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}
                        ],
                        "Values": [[{"Literal": {"Value": v}}] for v in values],
                    }
                }
            }
        ],
    }


def _filtered(visual: dict[str, Any], entity: str, prop: str, values: list[str]) -> dict[str, Any]:
    """Add a visual-level filter."""
    visual.setdefault("filterConfig", {"filters": []})["filters"].append(
        {
            "name": f"{visual['name']}_{prop}",
            "field": _col(entity, prop)["field"],
            "type": "Categorical",
            "filter": _in_filter(entity, prop, values),
        }
    )
    return visual


def _direct_suppliers_only(visual: dict[str, Any]) -> dict[str, Any]:
    """Leave out re-export hubs and suppliers tied to the top supplier."""
    for prop in ("is_reexport_hub", "linked_to_top_supplier"):
        _filtered(visual, "mart_alternative_suppliers", prop, ["false"])
    return visual


def _one_decimal(card: dict[str, Any]) -> dict[str, Any]:
    card["visual"]["objects"] = {"labels": [{"properties": {"labelPrecision": {"expr": {"Literal": {"Value": "1L"}}}}}]}
    return card


def _largest_first(visual: dict[str, Any], measure_name: str) -> dict[str, Any]:
    """Sort a chart by a measure instead of alphabetically."""
    visual["visual"]["query"]["sortDefinition"] = {
        "sort": [{"field": _measure(measure_name)["field"], "direction": "Descending"}]
    }
    return visual


def _slicer(
    name: str,
    title: str,
    entity: str,
    prop: str,
    x: int,
    y: int,
    w: int,
    z: int,
    default: str | None = None,
) -> dict[str, Any]:
    objects: dict[str, Any] = {
        "data": [{"properties": {"mode": {"expr": {"Literal": {"Value": "'Dropdown'"}}}}}],
        "header": [{"properties": {"show": {"expr": {"Literal": {"Value": "false"}}}}}],
    }
    if default is not None:
        objects["general"] = [{"properties": {"filter": {"filter": _in_filter(entity, prop, [default])}}}]
        objects["selection"] = [{"properties": {"singleSelect": {"expr": {"Literal": {"Value": "true"}}}}}]
    return {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": z, "height": 70, "width": w, "tabOrder": z},
        "visual": {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [_col(entity, prop)]}}},
            "objects": objects,
            "visualContainerObjects": _title_obj(title),
        },
    }


def build_all_page_visuals() -> dict[str, list[dict[str, Any]]]:
    return {
        # Page 1: Executive Overview
        "page1_executive": [
            _card("p1_kpi_imports", "Imports, 3 Sectors (CIF)", "Total Imports", 20, 20, 295, 120, 1),
            _card("p1_kpi_exports", "Exports, 3 Sectors (FOB)", "Total Exports", 335, 20, 295, 120, 2),
            _card("p1_kpi_balance", "Balance, 3 Sectors (FOB - CIF)", "Trade Balance", 650, 20, 295, 120, 3),
            _card("p1_kpi_partners", "Active Ranked Partners", "Active Partner Count", 965, 20, 295, 120, 4),
            _slicer("p1_slicer_year", "Year", "fct_bilateral_trade", "ref_year", 20, 150, 295, 7),
            _line_chart(
                "p1_trend",
                "Monthly India Imports (CIF) vs Exports (FOB)",
                _col("dim_date", "date_day"),
                [_measure("Total Imports"), _measure("Total Exports")],
                20, 230, 740, 470, 5,
            ),
            _bar_or_col_chart(
                "p1_sector_bar",
                "clusteredBarChart",
                "Imports (CIF) by Industry Sector (HS2)",
                _col("dim_industry", "industry_name"),
                [_measure("Total Imports")],
                780, 230, 480, 470, 6,
            ),
        ],
        # Page 2: India Trade Intelligence
        "page2_india_trade": [
            _card("p2_kpi_imp_yoy", "Import YoY %, Latest Month (CIF)", "Import YoY %", 20, 20, 295, 120, 1),
            _card("p2_kpi_exp_yoy", "Export YoY %, Latest Month (FOB)", "Export YoY %", 335, 20, 295, 120, 2),
            _card("p2_kpi_imp_mom", "Import MoM %, Latest Month (CIF)", "Import MoM %", 650, 20, 295, 120, 3),
            _card("p2_kpi_last_mo", "Last Reported Month", "Last Reported Month", 965, 20, 295, 120, 4),
            _slicer("p2_slicer_year", "Year", "fct_bilateral_trade", "ref_year", 20, 150, 295, 7),
            _slicer("p2_slicer_sector", "Sector", "dim_industry", "industry_name", 335, 150, 295, 8),
            _largest_first(_bar_or_col_chart(
                "p2_top_partners",
                "clusteredBarChart",
                "India Imports (CIF) by Partner (incl. Taiwan 490)",
                _col("dim_country", "country_name"),
                [_measure("Total Imports")],
                20, 230, 600, 470, 5,
            ), "Total Imports"),
            _table(
                "p2_regime_table",
                "Annual Sector Performance & Regime Flags",
                [
                    _col("mart_sourcing_risk", "ref_year"),
                    _col("mart_sourcing_risk", "hs2_code"),
                    _col("mart_sourcing_risk", "industry_key"),
                    _col("mart_sourcing_risk", "trade_flow_key"),
                    _col("mart_sourcing_risk", "hs_regime"),
                    _col("mart_sourcing_risk", "partner_basis_regime"),
                    _agg_col("mart_sourcing_risk", "total_bilateral_usd", 0),
                ],
                640, 230, 620, 470, 6,
            ),
        ],
        # Page 3: Supply Chain Risk (HS2 Chapter-Level)
        "page3_sourcing_risk": [
            _card("p3_kpi_hhi", "HHI (As Reported, HS2)", "HHI", 20, 20, 295, 120, 1),
            _card("p3_kpi_hhi_cnhk", "HHI (China + HK Combined)", "HHI (China + HK Combined)", 335, 20, 295, 120, 2),
            _card("p3_kpi_top3", "Top 3 Partner Share %", "Top 3 Partner Share", 650, 20, 295, 120, 3),
            _card("p3_kpi_partners", "Ranked Partners", "Ranked Partners", 965, 20, 295, 120, 4),
            _slicer("p3_slicer_sector", "Sector (cards: imports, latest full year)", "mart_sourcing_risk", "industry_key", 20, 150, 610, 7, default="'Electronics'"),
            _bar_or_col_chart(
                "p3_hhi_compare",
                "clusteredColumnChart",
                "Import HHI by Year, Selected Sector (As Reported vs China+HK; 2026 is Jan-Aug)",
                _col("mart_sourcing_risk", "ref_year"),
                [_measure("HHI"), _measure("HHI (China + HK Combined)")],
                20, 230, 520, 470, 5,
            ),
            _table(
                "p3_risk_table",
                "Chapter-Level Sourcing Concentration & Regime Warnings",
                [
                    _col("mart_sourcing_risk", "ref_year"),
                    _col("mart_sourcing_risk", "hs2_code"),
                    _col("mart_sourcing_risk", "flow_name"),
                    _col("mart_sourcing_risk", "top_1_partner_name"),
                    _agg_col("mart_sourcing_risk", "top_1_partner_share_pct", 1),
                    _agg_col("mart_sourcing_risk", "hhi_as_reported", 1),
                    _agg_col("mart_sourcing_risk", "hhi_china_hk_combined", 1),
                    _agg_col("mart_sourcing_risk", "special_or_nes_share_pct", 1),
                    _col("mart_sourcing_risk", "regime_comparison_warning_vs_2021"),
                ],
                560, 230, 700, 470, 6,
            ),
        ],
        # Page 4: Commodity & Hormuz Energy Impact
        "page4_commodity_hormuz": [
            _card("p4_kpi_comm_yoy", "Benchmark Price YoY %, Latest Month", "Commodity Price Change", 20, 20, 395, 120, 1),
            _card("p4_kpi_vol", "12m Rolling Volatility", "Rolling Volatility", 440, 20, 395, 120, 2),
            _card("p4_kpi_uv", "Energy Import Unit Value, All Fuels and Months ($/t)", "Trade Unit Value", 860, 20, 400, 120, 3),
            _slicer("p4_slicer_benchmark", "Commodity Benchmark", "dim_price_benchmark", "price_benchmark_key", 660, 150, 600, 6, default="'Crude oil, Brent'"),
            _filtered(_bar_or_col_chart(
                "p4_hormuz_lmdi",
                "clusteredColumnChart",
                "India Energy Imports, Mar-Aug 2026 vs 2025: Price vs Quantity Effect (USD)",
                _col("mart_hormuz_energy_impact", "fuel_name"),
                [
                    _agg_col("mart_hormuz_energy_impact", "price_effect_usd", 0),
                    _agg_col("mart_hormuz_energy_impact", "quantity_effect_usd", 0),
                    _agg_col("mart_hormuz_energy_impact", "total_value_change_usd", 0),
                ],
                20, 160, 620, 540, 4,
            ), "mart_hormuz_energy_impact", "window_type", ["'MAR_AUG_MAIN'"]),
            _line_chart(
                "p4_price_trend",
                "World Bank Price, Selected Benchmark",
                _col("dim_date", "date_day"),
                [_measure("Benchmark Price")],
                660, 230, 600, 470, 5,
            ),
        ],
        # Page 5: Maritime Disruptions
        "page5_maritime_activity": [
            _table(
                "p5_structural_events",
                "Structural Chokepoint Disruptions (Smooth DOY Baseline, Ever Given Excluded, AIS Caveat)",
                [
                    _col("mart_maritime_structural_events", "facility_name"),
                    _col("mart_maritime_structural_events", "structural_disruption_direction"),
                    _col("mart_maritime_structural_events", "event_start_date"),
                    _col("mart_maritime_structural_events", "detected_date"),
                    _agg_col("mart_maritime_structural_events", "duration_days", 0),
                    _agg_col("mart_maritime_structural_events", "max_depth_pct", 1),
                    _col("mart_maritime_structural_events", "event_status"),
                    _col("mart_maritime_structural_events", "recovery_date"),
                ],
                20, 20, 1240, 320, 1,
            ),
            _filtered(_line_chart(
                "p5_chokepoint_daily",
                "Daily Chokepoint Vessel Transits (Hormuz, Bab el-Mandeb, Suez, Cape of Good Hope)",
                _col("dim_date", "date_day"),
                [_agg_col("fct_chokepoint_activity", "transit_count_total", 0)],
                20, 360, 1240, 340, 2,
                series=_col("dim_chokepoint", "chokepoint_name"),
            ), "dim_chokepoint", "chokepoint_name",
                ["'Strait of Hormuz'", "'Bab el-Mandeb Strait'", "'Suez Canal'", "'Cape of Good Hope'"]),
        ],
        # Page 6: Engineering Operations
        "page6_engineering_ops": [
            _card("p6_kpi_cov", "Coverage incl. Planned HS4/HS6", "Trade Coverage %", 20, 20, 295, 120, 1),
            _card("p6_kpi_tests", "dbt Test Pass Rate", "Test Pass Rate", 335, 20, 295, 120, 2),
            _card("p6_kpi_rev", "Material Revisions", "Revision Count", 650, 20, 295, 120, 3),
            _card("p6_kpi_fresh", "Latest Dataset Date", "Dataset Freshness", 965, 20, 295, 120, 4),
            _table(
                "p6_reliability_table",
                "Domain Reliability, Row Counts, Freshness & Quarantine Summary",
                [
                    _col("mart_data_reliability", "domain_name"),
                    _col("mart_data_reliability", "gold_table_name"),
                    _col("mart_data_reliability", "gate_status"),
                    _agg_col("mart_data_reliability", "gold_row_count", 0),
                    _agg_col("mart_data_reliability", "distinct_batches", 0),
                    _col("mart_data_reliability", "min_date"),
                    _col("mart_data_reliability", "max_date"),
                    _agg_col("mart_data_reliability", "revision_count", 0),
                    _agg_col("mart_data_reliability", "quarantined_row_count", 0),
                ],
                20, 160, 1240, 540, 5,
            ),
        ],
        # Page 7: Alternative Suppliers (HS4 products) with a supply-cut simulator
        "page7_alternative_suppliers": [
            _slicer("p7_slicer_product", "Product", "mart_alternative_suppliers", "product_name", 20, 20, 610, 1, default="'Integrated circuits (chips)'"),
            _slicer("p7_slicer_cut", "Supply Lost From the Top Supplier (%)", "Supply Cut", "Supply Cut %", 650, 20, 610, 2, default="30L"),
            _card("p7_kpi_top", "India's Largest Supplier", "Top Supplier", 20, 100, 295, 120, 3),
            _card("p7_kpi_share", "Its Share of Imports", "Top Supplier Share %", 335, 100, 295, 120, 4),
            _one_decimal(_card("p7_kpi_replace", "Imports to Replace (USD)", "Imports to Replace", 650, 100, 295, 120, 5)),
            _direct_suppliers_only(_card("p7_kpi_needed", "Share of Their Exports", "Share of Other Exports Needed", 965, 100, 295, 120, 6)),
            _direct_suppliers_only(_largest_first(_bar_or_col_chart(
                "p7_alternatives",
                "clusteredBarChart",
                "Exports to Countries Other Than India (USD): Scale, Not Free Capacity",
                _col("mart_alternative_suppliers", "supplier_name"),
                [_measure("Exports Sold Elsewhere")],
                20, 230, 610, 470, 7,
            ), "Exports Sold Elsewhere")),
            _direct_suppliers_only(_largest_first(_table(
                "p7_table",
                "Alternatives in Detail (Re-export Hubs and Linked Suppliers Hidden)",
                [
                    _col("mart_alternative_suppliers", "supplier_name"),
                    _measure("Exports Sold Elsewhere"),
                    _measure("Share of Other Exports Needed"),
                    _col("mart_alternative_suppliers", "supplier_ref_year"),
                    _col("mart_alternative_suppliers", "already_supplies_india"),
                ],
                650, 230, 610, 470, 8,
            ), "Exports Sold Elsewhere")),
        ],
    }


def write_visuals() -> int:
    total = 0
    for page_id, visuals in build_all_page_visuals().items():
        for v in visuals:
            v_dir = PAGES_DIR / page_id / "visuals" / v["name"]
            v_dir.mkdir(parents=True, exist_ok=True)
            (v_dir / "visual.json").write_text(json.dumps(v, indent=2), encoding="utf-8")
            total += 1
        print(f"Wrote {len(visuals)} visuals for {page_id}")
    print(f"Total PBIR visuals generated: {total}")
    return total


if __name__ == "__main__":
    write_visuals()
