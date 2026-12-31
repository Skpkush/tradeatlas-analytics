"""Generate PBIR visual.json containers across all 7 TradeAtlas Power BI report pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

NAVY = "#12263F"
BLUE = "#1F5FBF"
PAGE_HEIGHT = 800
CHOKEPOINTS = (
    ("Strait of Hormuz", "Hormuz: Deepest Drop, %"),
    ("Bab el-Mandeb Strait", "Bab el-Mandeb: Deepest Drop, %"),
    ("Suez Canal", "Suez Canal: Deepest Drop, %"),
    ("Cape of Good Hope", "Cape of Good Hope: Peak Rise, %"),
)
PAGES_DIR = Path("powerbi/TradeAtlas.Report/definition/pages")
VISUAL_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "visualContainer/1.7.0/schema.json"
)


def _named(projection: dict[str, Any], label: str | None = None, fmt: str | None = None) -> dict[str, Any]:
    """Show a readable name, and optionally another number format, instead of the model's own."""
    if label:
        projection["displayName"] = label
    if fmt:
        projection["format"] = fmt
    return projection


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


def _literal(value: str) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": value}}}


def _solid(color: str) -> dict[str, Any]:
    return {"solid": {"color": _literal(f"'{color}'")}}


def _page_header(page: str, title: str, subtitle: str) -> list[dict[str, Any]]:
    """Title band and page buttons, the same on every page."""
    runs = [
        {"value": title, "textStyle": {"fontSize": "18pt", "fontWeight": "bold", "color": "#FFFFFF"}},
        {"value": f"    {subtitle}", "textStyle": {"fontSize": "10pt", "color": "#C9D6EA"}},
    ]
    band = {
        "$schema": VISUAL_SCHEMA,
        "name": f"{page}_header",
        "position": {"x": 0, "y": 0, "z": 0, "height": 56, "width": 1280, "tabOrder": 0},
        "visual": {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": runs}]}}]},
            "visualContainerObjects": {
                "background": [
                    {"properties": {"show": _literal("true"), "color": _solid(NAVY), "transparency": _literal("0D")}}
                ],
                "border": [{"properties": {"show": _literal("false")}}],
                "padding": [{"properties": {"left": _literal("20D"), "top": _literal("10D")}}],
            },
        },
    }

    def by_state(state: str, **properties: Any) -> dict[str, Any]:
        return {"properties": properties, "selector": {"id": state}}

    buttons = {
        "$schema": VISUAL_SCHEMA,
        "name": f"{page}_nav",
        "position": {"x": 20, "y": 62, "z": 1000, "height": 34, "width": 1240, "tabOrder": 1000},
        "visual": {
            "visualType": "pageNavigator",
            "objects": {
                "fill": [
                    by_state("default", show=_literal("true"), fillColor=_solid("#FFFFFF"), transparency=_literal("0D")),
                    by_state("hover", show=_literal("true"), fillColor=_solid("#DCE7F7"), transparency=_literal("0D")),
                    by_state("selected", show=_literal("true"), fillColor=_solid(BLUE), transparency=_literal("0D")),
                ],
                "text": [
                    by_state("default", fontColor=_solid(NAVY), fontSize=_literal("9D")),
                    by_state("hover", fontColor=_solid(NAVY), fontSize=_literal("9D")),
                    by_state("selected", fontColor=_solid("#FFFFFF"), fontSize=_literal("9D"), bold=_literal("true")),
                ],
                "outline": [by_state(s, show=_literal("false")) for s in ("default", "hover", "selected")],
            },
            "visualContainerObjects": {
                "background": [{"properties": {"show": _literal("false")}}],
                "border": [{"properties": {"show": _literal("false")}}],
                "title": [{"properties": {"show": _literal("false")}}],
            },
        },
    }
    return [band, buttons]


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


def _whole_numbers(visual: dict[str, Any]) -> dict[str, Any]:
    """Show 28 as 28, not 0.0K."""
    visual["visual"]["objects"] = {"labels": [{"properties": {"labelDisplayUnits": _literal("1D")}}]}
    return visual


def _newest_first(visual: dict[str, Any], entity: str, prop: str) -> dict[str, Any]:
    field = _col(entity, prop)["field"]
    visual["visual"]["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": "Descending"}]}
    return visual


def _disruption_card(index: int, chokepoint: str, title: str) -> dict[str, Any]:
    """Largest change in vessel traffic during the disruption that is still running."""
    card = _card(f"p5_kpi_{index + 1}", title, "", 20 + 315 * index, 104, 295, 100, 3 + index)
    value = _named(_agg_col("mart_maritime_structural_events", "max_depth_pct", 1), title, "+0.0;-0.0")
    card["visual"]["query"]["queryState"]["Values"]["projections"] = [value]
    _filtered(card, "mart_maritime_structural_events", "facility_name", [f"'{chokepoint}'"])
    return _filtered(card, "mart_maritime_structural_events", "event_status", ["'ONGOING'"])


HEADERS = {
    "page1_executive": ("India's Trade at a Glance", "Energy, electronics and pharmaceuticals. Source: UN Comtrade"),
    "page2_india_trade": ("Who India Trades With", "Largest partners and yearly totals by sector. Source: UN Comtrade"),
    "page3_sourcing_risk": ("How Concentrated Are India's Imports?", "A higher HHI means fewer suppliers. Source: UN Comtrade"),
    "page4_commodity_hormuz": ("Energy Prices and Hormuz", "Association, not proof of cause. Sources: World Bank, UN Comtrade"),
    "page5_maritime_activity": ("Shipping Disruptions", "Vessel traffic at four chokepoints. Source: IMF PortWatch"),
    "page6_engineering_ops": ("Can You Trust the Data?", "Coverage, tests, revisions and freshness"),
    "page7_alternative_suppliers": ("Who Else Could Supply India?", "Choose a product and how much supply is lost. Source: UN Comtrade"),
}


def build_all_page_visuals() -> dict[str, list[dict[str, Any]]]:
    return {
        # Page 1: Executive Overview
        "page1_executive": [
            _card("p1_kpi_imports", "Imports, 3 Sectors (CIF)", "Total Imports", 20, 104, 295, 100, 1),
            _card("p1_kpi_exports", "Exports, 3 Sectors (FOB)", "Total Exports", 335, 104, 295, 100, 2),
            _card("p1_kpi_balance", "Balance, 3 Sectors (FOB - CIF)", "Trade Balance", 650, 104, 295, 100, 3),
            _card("p1_kpi_partners", "Active Ranked Partners", "Active Partner Count", 965, 104, 295, 100, 4),
            _slicer("p1_slicer_year", "Year", "fct_bilateral_trade", "ref_year", 20, 214, 295, 7),
            _line_chart(
                "p1_trend",
                "Monthly India Imports (CIF) vs Exports (FOB)",
                _col("dim_date", "date_day"),
                [_measure("Total Imports"), _measure("Total Exports")],
                20, 294, 740, 490, 5,
            ),
            _bar_or_col_chart(
                "p1_sector_bar",
                "clusteredBarChart",
                "Imports (CIF) by Industry Sector (HS2)",
                _col("dim_industry", "industry_name"),
                [_measure("Total Imports")],
                780, 294, 480, 490, 6,
            ),
        ],
        # Page 2: India Trade Intelligence
        "page2_india_trade": [
            _card("p2_kpi_imp_yoy", "Import YoY %, Latest Month (CIF)", "Import YoY %", 20, 104, 295, 100, 1),
            _card("p2_kpi_exp_yoy", "Export YoY %, Latest Month (FOB)", "Export YoY %", 335, 104, 295, 100, 2),
            _card("p2_kpi_imp_mom", "Import MoM %, Latest Month (CIF)", "Import MoM %", 650, 104, 295, 100, 3),
            _card("p2_kpi_last_mo", "Last Reported Month", "Last Reported Month", 965, 104, 295, 100, 4),
            _slicer("p2_slicer_year", "Year", "fct_bilateral_trade", "ref_year", 20, 214, 295, 7),
            _slicer("p2_slicer_sector", "Sector", "dim_industry", "industry_name", 335, 214, 295, 8),
            _largest_first(_bar_or_col_chart(
                "p2_top_partners",
                "clusteredBarChart",
                "India Imports (CIF) by Partner (incl. Taiwan 490)",
                _col("dim_country", "country_name"),
                [_measure("Total Imports")],
                20, 294, 600, 490, 5,
            ), "Total Imports"),
            _table(
                "p2_regime_table",
                "Yearly Totals and Recording Rules",
                [
                    _named(_col("mart_sourcing_risk", "ref_year"), "Year"),
                    _named(_col("mart_sourcing_risk", "hs2_code"), "HS2"),
                    _named(_col("mart_sourcing_risk", "industry_key"), "Sector"),
                    _named(_col("mart_sourcing_risk", "flow_name"), "Flow"),
                    _named(_col("mart_sourcing_risk", "hs_regime"), "Product codes"),
                    _named(_col("mart_sourcing_risk", "partner_basis_regime"), "Partner basis"),
                    _named(_agg_col("mart_sourcing_risk", "total_bilateral_usd", 0), "Total value", "\\$#,0,,,.0\\B"),
                ],
                640, 294, 620, 490, 6,
            ),
        ],
        # Page 3: Supply Chain Risk (HS2 Chapter-Level)
        "page3_sourcing_risk": [
            _card("p3_kpi_hhi", "HHI (As Reported, HS2)", "HHI", 20, 104, 295, 100, 1),
            _card("p3_kpi_hhi_cnhk", "HHI (China + HK Combined)", "HHI (China + HK Combined)", 335, 104, 295, 100, 2),
            _card("p3_kpi_top3", "Top 3 Partner Share %", "Top 3 Partner Share", 650, 104, 295, 100, 3),
            _card("p3_kpi_partners", "Ranked Partners", "Ranked Partners", 965, 104, 295, 100, 4),
            _slicer("p3_slicer_sector", "Sector (cards: imports, latest full year)", "mart_sourcing_risk", "industry_key", 20, 214, 610, 7, default="'Electronics'"),
            _bar_or_col_chart(
                "p3_hhi_compare",
                "clusteredColumnChart",
                "Import HHI by Year (2026 Is Jan-Aug)",
                _named(_col("mart_sourcing_risk", "ref_year"), "Year"),
                [_measure("HHI"), _measure("HHI (China + HK Combined)")],
                20, 294, 520, 490, 5,
            ),
            _table(
                "p3_risk_table",
                "Largest Partner by Year (2022 Onward Not Directly Comparable With 2021)",
                [
                    _named(_col("mart_sourcing_risk", "ref_year"), "Year"),
                    _named(_col("mart_sourcing_risk", "hs2_code"), "HS2"),
                    _named(_col("mart_sourcing_risk", "flow_name"), "Flow"),
                    _named(_col("mart_sourcing_risk", "top_1_partner_name"), "Largest partner"),
                    _named(_agg_col("mart_sourcing_risk", "top_1_partner_share_pct", 1), "Its share, %", "0.0"),
                    _named(_agg_col("mart_sourcing_risk", "hhi_as_reported", 1), "HHI", "#,0"),
                    _named(_agg_col("mart_sourcing_risk", "hhi_china_hk_combined", 1), "HHI, China + HK", "#,0"),
                    _named(_agg_col("mart_sourcing_risk", "special_or_nes_share_pct", 1), "Unspecified, %", "0.0"),
                ],
                560, 294, 700, 490, 6,
            ),
        ],
        # Page 4: Commodity & Hormuz Energy Impact
        "page4_commodity_hormuz": [
            _card("p4_kpi_comm_yoy", "Benchmark Price YoY %, Latest Month", "Commodity Price Change", 20, 104, 395, 100, 1),
            _card("p4_kpi_vol", "12m Rolling Volatility", "Rolling Volatility", 440, 104, 395, 100, 2),
            _card("p4_kpi_uv", "Energy Import Cost per Tonne, All Months", "Trade Unit Value", 860, 104, 400, 100, 3),
            _slicer("p4_slicer_benchmark", "Commodity Benchmark", "dim_price_benchmark", "price_benchmark_key", 660, 214, 600, 6, default="'Crude oil, Brent'"),
            _filtered(_bar_or_col_chart(
                "p4_hormuz_lmdi",
                "clusteredColumnChart",
                "Why Energy Import Costs Changed, Mar-Aug 2025 to 2026",
                _col("mart_hormuz_energy_impact", "fuel_name"),
                [
                    _named(_agg_col("mart_hormuz_energy_impact", "price_effect_usd", 0), "Price effect"),
                    _named(_agg_col("mart_hormuz_energy_impact", "quantity_effect_usd", 0), "Quantity effect"),
                    _named(_agg_col("mart_hormuz_energy_impact", "total_value_change_usd", 0), "Total change"),
                ],
                20, 214, 620, 570, 4,
            ), "mart_hormuz_energy_impact", "window_type", ["'MAR_AUG_MAIN'"]),
            _line_chart(
                "p4_price_trend",
                "World Bank Price, Selected Benchmark",
                _col("dim_date", "date_day"),
                [_measure("Benchmark Price")],
                660, 294, 600, 490, 5,
            ),
        ],
        # Page 5: Maritime Disruptions
        "page5_maritime_activity": [
            *(_disruption_card(i, *place) for i, place in enumerate(CHOKEPOINTS)),
            _newest_first(_table(
                "p5_structural_events",
                "Sustained Disruptions Against the 2021-2022 Baseline (Ships With Trackers Off Are Not Counted)",
                [
                    _named(_col("mart_maritime_structural_events", "facility_name"), "Chokepoint"),
                    _named(_col("mart_maritime_structural_events", "event_start_date"), "Started", "d MMM yyyy"),
                    _named(_col("mart_maritime_structural_events", "detected_date"), "Detected", "d MMM yyyy"),
                    _named(_agg_col("mart_maritime_structural_events", "duration_days", 0), "Days", "#,0"),
                    _named(_agg_col("mart_maritime_structural_events", "max_depth_pct", 1), "Largest change, %", "0.0"),
                    _named(_col("mart_maritime_structural_events", "event_status"), "Status"),
                    _named(_col("mart_maritime_structural_events", "recovery_date"), "Recovered", "d MMM yyyy"),
                ],
                20, 524, 1240, 260, 1,
            ), "mart_maritime_structural_events", "event_start_date"),
            _filtered(_line_chart(
                "p5_chokepoint_daily",
                "Average Daily Vessel Transits by Month",
                _col("dim_date", "month_start"),
                [_named(_agg_col("fct_chokepoint_activity", "transit_count_total", 1), "Vessels per day")],
                20, 214, 1240, 300, 2,
                series=_col("dim_chokepoint", "chokepoint_name"),
            ), "dim_chokepoint", "chokepoint_name",
                ["'Strait of Hormuz'", "'Bab el-Mandeb Strait'", "'Suez Canal'", "'Cape of Good Hope'"]),
        ],
        # Page 6: Engineering Operations
        "page6_engineering_ops": [
            _card("p6_kpi_cov", "Coverage incl. Planned HS4/HS6", "Trade Coverage %", 20, 104, 295, 100, 1),
            _card("p6_kpi_tests", "dbt Test Pass Rate", "Test Pass Rate", 335, 104, 295, 100, 2),
            _card("p6_kpi_rev", "Material Revisions", "Revision Count", 650, 104, 295, 100, 3),
            _card("p6_kpi_fresh", "Latest Dataset Date", "Dataset Freshness", 965, 104, 295, 100, 4),
            _table(
                "p6_reliability_table",
                "Checks by Dataset",
                [
                    _named(_col("mart_data_reliability", "domain_name"), "Domain"),
                    _named(_col("mart_data_reliability", "gold_table_name"), "Table"),
                    _named(_col("mart_data_reliability", "gate_status"), "Gate"),
                    _named(_agg_col("mart_data_reliability", "gold_row_count", 0), "Rows", "#,0"),
                    _named(_agg_col("mart_data_reliability", "distinct_batches", 0), "Downloads", "#,0"),
                    _named(_col("mart_data_reliability", "min_date"), "From", "d MMM yyyy"),
                    _named(_col("mart_data_reliability", "max_date"), "To", "d MMM yyyy"),
                    _named(_agg_col("mart_data_reliability", "revision_count", 0), "Revisions", "#,0"),
                    _named(_agg_col("mart_data_reliability", "quarantined_row_count", 0), "Quarantined", "#,0"),
                ],
                20, 214, 1240, 230, 5,
            ),
            _bar_or_col_chart(
                "p6_rows",
                "clusteredColumnChart",
                "Rows by Dataset",
                _col("mart_data_reliability", "gold_table_name"),
                [_named(_agg_col("mart_data_reliability", "gold_row_count", 0), "Rows")],
                20, 460, 610, 324, 6,
            ),
            _whole_numbers(_bar_or_col_chart(
                "p6_revisions",
                "clusteredColumnChart",
                "Published Values That Sources Later Changed",
                _col("mart_data_reliability", "gold_table_name"),
                [_named(_agg_col("mart_data_reliability", "revision_count", 0), "Revisions")],
                650, 460, 610, 324, 7,
            )),
        ],
        # Page 7: Alternative Suppliers (HS4 products) with a supply-cut simulator
        "page7_alternative_suppliers": [
            _slicer("p7_slicer_product", "Product", "mart_alternative_suppliers", "product_name", 20, 104, 610, 1, default="'Integrated circuits (chips)'"),
            _slicer("p7_slicer_cut", "Supply Lost From the Top Supplier (%)", "Supply Cut", "Supply Cut %", 650, 104, 610, 2, default="30L"),
            _card("p7_kpi_top", "India's Largest Supplier", "Top Supplier", 20, 184, 295, 100, 3),
            _card("p7_kpi_share", "Its Share of Imports", "Top Supplier Share %", 335, 184, 295, 100, 4),
            _one_decimal(_card("p7_kpi_replace", "Imports to Replace (USD)", "Imports to Replace", 650, 184, 295, 100, 5)),
            _direct_suppliers_only(_card("p7_kpi_needed", "Share of Their Exports", "Share of Other Exports Needed", 965, 184, 295, 100, 6)),
            _direct_suppliers_only(_largest_first(_bar_or_col_chart(
                "p7_alternatives",
                "clusteredBarChart",
                "Exports to Other Countries: Scale, Not Free Capacity",
                _named(_col("mart_alternative_suppliers", "supplier_name"), "Country"),
                [_measure("Exports Sold Elsewhere")],
                20, 294, 610, 490, 7,
            ), "Exports Sold Elsewhere")),
            _direct_suppliers_only(_largest_first(_table(
                "p7_table",
                "Alternatives in Detail (Re-export Hubs Hidden)",
                [
                    _named(_col("mart_alternative_suppliers", "supplier_name"), "Country"),
                    _named(_measure("Exports Sold Elsewhere"), "Sells elsewhere", "\\$#,0,,,.0\\B"),
                    _named(_measure("Share of Other Exports Needed"), "Share needed"),
                    _named(_col("mart_alternative_suppliers", "supplier_ref_year"), "Data year"),
                    _named(_col("mart_alternative_suppliers", "already_supplies_india"), "Sells to India now"),
                ],
                650, 294, 610, 490, 8,
            ), "Exports Sold Elsewhere")),
        ],
    }


def write_visuals() -> int:
    total = 0
    for page_id, content in build_all_page_visuals().items():
        visuals = [*_page_header(page_id.split("_")[0], *HEADERS[page_id]), *content]
        page_file = PAGES_DIR / page_id / "page.json"
        page = json.loads(page_file.read_text(encoding="utf-8"))
        page["height"] = PAGE_HEIGHT
        page_file.write_text(json.dumps(page, indent=2), encoding="utf-8")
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
