"""Generate the visuals, layout and navigation of all 7 TradeAtlas Power BI report pages."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

PAGE_WIDTH, PAGE_HEIGHT = 1440, 900
PAGES_DIR = Path("powerbi/TradeAtlas.Report/definition/pages")
VISUAL_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    "visualContainer/1.7.0/schema.json"
)

# One colour means one thing on every page
NAVY, NAVY_LIGHT = "#12263F", "#1D3A5F"
IMPORTS, EXPORTS = "#1F5FBF", "#0F9B8E"
SECTOR_COLORS = {"Energy": "#E07A1F", "Electronics": "#8A4FBF", "Pharmaceuticals": "#D6336C"}
FUEL_COLORS = {"Crude oil": "#E07A1F", "Coal": "#5B7FA6", "Gas and LNG": "#0F9B8E", "Refined fuels": "#8A4FBF"}
GREY = "#9AA8BA"
TILE_BLUE, TILE_TEAL, TILE_PURPLE, TILE_RUST = "#1F5FBF", "#0B766C", "#7440A6", "#A84F12"

# Content grid: 12 columns to the right of the side menu
SIDE = 196
LEFT, COLUMN, GAP = 212, 90, 12
ROWS = ((222, 327), (561, 327))
B = 1_000_000_000

CHOKEPOINTS = (
    ("Strait of Hormuz", "Hormuz: Deepest Drop, %"),
    ("Bab el-Mandeb Strait", "Bab el-Mandeb: Deepest Drop, %"),
    ("Suez Canal", "Suez Canal: Deepest Drop, %"),
    ("Cape of Good Hope", "Cape of Good Hope: Peak Rise, %"),
)
CHOKEPOINT_COLORS = {
    "Strait of Hormuz": "#E07A1F",
    "Bab el-Mandeb Strait": "#8A4FBF",
    "Suez Canal": "#D6336C",
    "Cape of Good Hope": "#0F9B8E",
}

Json = dict[str, Any]


# --- Fields ---------------------------------------------------------------


def _named(projection: Json, label: str | None = None, fmt: str | None = None) -> Json:
    """Show a readable name, and optionally another number format, instead of the model's own."""
    if label:
        projection["displayName"] = label
    if fmt:
        projection["format"] = fmt
    return projection


def _measure(prop: str, entity: str = "_Measures") -> Json:
    return {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
    }


def _col(entity: str, prop: str) -> Json:
    return {
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
        "queryRef": f"{entity}.{prop}",
    }


def _agg_col(entity: str, prop: str, func: int = 0) -> Json:
    """Aggregate a column. func: 0=Sum, 1=Avg, 3=Min, 4=Max."""
    return {
        "field": {"Aggregation": {"Expression": _col(entity, prop)["field"], "Function": func}},
        "queryRef": f"Sum({entity}.{prop})",
    }


# --- Formatting -----------------------------------------------------------


def _literal(value: str) -> Json:
    return {"expr": {"Literal": {"Value": value}}}


def _text(value: str) -> Json:
    return _literal("'" + value.replace("'", "''") + "'")


def _solid(color: str) -> Json:
    return {"solid": {"color": _literal(f"'{color}'")}}


TRUE, FALSE = _literal("true"), _literal("false")


def _title(title: str, subtitle: str | None = None) -> Json:
    objects: Json = {"title": [{"properties": {"show": TRUE, "text": _text(title)}}]}
    if subtitle:
        objects["subTitle"] = [
            {"properties": {"show": TRUE, "text": _text(subtitle), "fontColor": _solid("#5A6A80"), "fontSize": _literal("9D")}}
        ]
    return objects


def _plain_box(color: str | None, **padding: int) -> Json:
    """Container with a flat colour (or none), no border and no title."""
    background: Json = {"show": FALSE}
    if color:
        background = {"show": TRUE, "color": _solid(color), "transparency": _literal("0D")}
    return {
        "background": [{"properties": background}],
        "border": [{"properties": {"show": FALSE}}],
        "title": [{"properties": {"show": FALSE}}],
        "padding": [{"properties": {side: _literal(f"{size}D") for side, size in padding.items()}}],
    }


def _visual(name: str, kind: str, box: tuple[int, int, int, int], **visual: Any) -> Json:
    x, y, w, h = box
    return {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": 1, "height": h, "width": w, "tabOrder": 1},
        "visual": {"visualType": kind, **visual},
    }


def _cell(row: int, first: int, span: int) -> tuple[int, int, int, int]:
    """Position on the 12-column grid."""
    y, h = ROWS[row]
    return LEFT + first * (COLUMN + GAP), y, span * COLUMN + (span - 1) * GAP, h


# --- Filters and sorting --------------------------------------------------


def _in_filter(entity: str, prop: str, values: list[str]) -> Json:
    """Semantic query filter: ``entity[prop] IN values`` (values are DAX-style literals)."""
    column = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}
    return {
        "Version": 2,
        "From": [{"Name": "t", "Entity": entity, "Type": 0}],
        "Where": [
            {"Condition": {"In": {"Expressions": [column], "Values": [[{"Literal": {"Value": v}}] for v in values]}}}
        ],
    }


def _add_filter(visual: Json, entity: str, prop: str, kind: str, query: Json) -> Json:
    visual.setdefault("filterConfig", {"filters": []})["filters"].append(
        {"name": f"{visual['name']}_{prop}", "field": _col(entity, prop)["field"], "type": kind, "filter": query}
    )
    return visual


def _filtered(visual: Json, entity: str, prop: str, values: list[str]) -> Json:
    return _add_filter(visual, entity, prop, "Categorical", _in_filter(entity, prop, values))


def _from_year(visual: Json, year: int) -> Json:
    """Keep dates from ``year`` onward."""
    column = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": "calendar_year"}}
    query = {
        "Version": 2,
        "From": [{"Name": "t", "Entity": "dim_date", "Type": 0}],
        "Where": [
            {"Condition": {"Comparison": {"ComparisonKind": 2, "Left": column, "Right": {"Literal": {"Value": f"{year}L"}}}}}
        ],
    }
    return _add_filter(visual, "dim_date", "calendar_year", "Advanced", query)


def _top(visual: Json, count: int, entity: str, prop: str, measure: str) -> Json:
    """Keep the ``count`` largest values of a column by a measure, largest first."""
    column = {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": prop}}
    ranked = {
        "Version": 2,
        "From": [{"Name": "d", "Entity": entity, "Type": 0}, {"Name": "m", "Entity": "_Measures", "Type": 0}],
        "Select": [{**column, "Name": "field"}],
        "OrderBy": [
            {"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": measure}}}
        ],
        "Top": count,
    }
    query = {
        "Version": 2,
        "From": [
            {"Name": "subquery", "Expression": {"Subquery": {"Query": ranked}}, "Type": 2},
            {"Name": "d", "Entity": entity, "Type": 0},
        ],
        "Where": [{"Condition": {"In": {"Expressions": [column], "Table": {"SourceRef": {"Source": "subquery"}}}}}],
    }
    return _add_filter(visual, entity, prop, "TopN", query)


def _sorted(visual: Json, projection: Json, direction: str = "Descending") -> Json:
    visual["visual"]["query"]["sortDefinition"] = {"sort": [{"field": projection["field"], "direction": direction}]}
    return visual


def _direct_suppliers_only(visual: Json) -> Json:
    """Leave out re-export hubs and suppliers tied to the top supplier."""
    for prop in ("is_reexport_hub", "linked_to_top_supplier"):
        _filtered(visual, "mart_alternative_suppliers", prop, ["false"])
    return visual


# --- Visuals --------------------------------------------------------------


def _tile(name: str, index: int, color: str, title: str, value: str | Json, note: str, big: int = 22,
          units: int | None = None, decimals: int | None = None) -> list[Json]:
    """Coloured headline number with one line underneath that explains it."""
    x, width = LEFT + index * 244, 232 if index < 4 else 236
    labels: Json = {"color": _solid("#FFFFFF"), "fontSize": _literal(f"{big}D")}
    if units:
        labels["labelDisplayUnits"] = _literal(f"{units}D")
    if decimals is not None:
        labels["labelPrecision"] = _literal(f"{decimals}L")
    box = _plain_box(color, left=12, right=8, top=6, bottom=0)
    box["title"] = [
        {"properties": {"show": TRUE, "text": _text(title), "fontColor": _solid("#FFFFFF"), "fontSize": _literal("10D")}}
    ]
    projection = _measure(value) if isinstance(value, str) else value
    number = _visual(
        name, "card", (x, 112, width, 70),
        query={"queryState": {"Values": {"projections": [projection]}}},
        objects={"labels": [{"properties": labels}]},
        visualContainerObjects=box,
    )
    below = _visual(
        f"{name}_note", "card", (x, 182, width, 28),
        query={"queryState": {"Values": {"projections": [_measure(note)]}}},
        objects={"labels": [{"properties": {"color": _solid("#FFFFFF"), "fontSize": _literal("9D"), "fontFamily": _text("Segoe UI")}}]},
        visualContainerObjects=_plain_box(color, left=8, right=8, top=0, bottom=4),
    )
    return [number, below]


def _colored(visual: Json, entity: str, prop: str, colors: dict[str, str]) -> Json:
    """Give each category or series its fixed colour."""
    left = _col(entity, prop)["field"]
    visual["visual"].setdefault("objects", {})["dataPoint"] = [
        {
            "properties": {"fill": _solid(color)},
            "selector": {
                "data": [
                    {"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": left, "Right": {"Literal": {"Value": f"'{value}'"}}}}}
                ]
            },
        }
        for value, color in colors.items()
    ]
    return visual


def _chart(name: str, kind: str, box: tuple[int, int, int, int], title: str, category: Json, values: list[Json],
           subtitle: str | None = None, colors: list[str] | None = None, series: Json | None = None,
           units: int | None = None, decimals: int | None = None, labels: bool | None = None) -> Json:
    """Bar, column, line, area or donut chart. ``colors`` follow ``values``."""
    state: Json = {"Category": {"projections": [category]}, "Y": {"projections": values}}
    if series:
        state["Series"] = {"projections": [series]}
    objects: Json = {}
    label: Json = {}
    if kind == "clusteredBarChart":
        objects["categoryAxis"] = [{"properties": {"maxMarginFactor": _literal("45L")}}]
    if kind == "areaChart":
        objects["valueAxis"] = [{"properties": {"start": _literal("0D")}}]
    if labels is not None:
        label["show"] = TRUE if labels else FALSE
    if units:
        label["labelDisplayUnits"] = _literal(f"{units}D")
        objects.setdefault("valueAxis", [{"properties": {}}])[0]["properties"]["labelDisplayUnits"] = _literal(f"{units}D")
    if decimals is not None:
        label["labelPrecision"] = _literal(f"{decimals}L")
    if label:
        objects["labels"] = [{"properties": label}]
    if colors:
        objects["dataPoint"] = (
            [{"properties": {"defaultColor": _solid(colors[0]), "fill": _solid(colors[0])}}]
            if len(values) == 1
            else [
                {"properties": {"fill": _solid(c)}, "selector": {"metadata": v["queryRef"]}}
                for c, v in zip(colors, values, strict=True)
            ]
        )
    return _visual(
        name, kind, box, query={"queryState": state}, objects=objects, visualContainerObjects=_title(title, subtitle)
    )


def _donut(name: str, box: tuple[int, int, int, int], title: str, category: Json | None, values: list[Json],
           subtitle: str | None = None, colors: list[str] | None = None, style: str = "Percent of total") -> Json:
    state: Json = {"Y": {"projections": values}}
    if category:
        state["Category"] = {"projections": [category]}
    objects: Json = {
        "labels": [{"properties": {"show": TRUE, "labelStyle": _text(style)}}],
        "slices": [{"properties": {"innerRadiusRatio": _literal("62L")}}],
        "legend": [{"properties": {"show": TRUE, "position": _text("Bottom"), "showTitle": FALSE}}],
    }
    if colors:
        objects["dataPoint"] = [
            {"properties": {"fill": _solid(c)}, "selector": {"metadata": v["queryRef"]}}
            for c, v in zip(colors, values, strict=True)
        ]
    return _visual(
        name, "donutChart", box, query={"queryState": state}, objects=objects, visualContainerObjects=_title(title, subtitle)
    )


def _table(name: str, box: tuple[int, int, int, int], title: str, projections: list[Json], subtitle: str | None = None,
           row_padding: int = 4) -> Json:
    return _visual(
        name, "tableEx", box,
        query={"queryState": {"Values": {"projections": projections}}},
        # Totals would add up or average unrelated rows
        objects={
            "total": [{"properties": {"totals": FALSE}}],
            "columnHeaders": [{"properties": {"columnAdjustment": _text("growToFit")}}],
            "grid": [{"properties": {"rowPadding": _literal(f"{row_padding}L")}}],
        },
        visualContainerObjects=_title(title, subtitle),
    )


def _slicer(name: str, x: int, w: int, title: str, entity: str, prop: str, default: str | None = None) -> Json:
    objects: Json = {
        "data": [{"properties": {"mode": _text("Dropdown")}}],
        "header": [{"properties": {"show": FALSE}}],
    }
    if default is not None:
        objects["general"] = [{"properties": {"filter": {"filter": _in_filter(entity, prop, [default])}}}]
        objects["selection"] = [{"properties": {"singleSelect": TRUE}}]
    box = _title(title)
    box["padding"] = [{"properties": {"left": _literal("8D"), "right": _literal("8D"), "top": _literal("2D"), "bottom": _literal("0D")}}]
    box["title"][0]["properties"]["fontSize"] = _literal("9D")
    return _visual(
        name, "slicer", (x, 8, w, 56),
        query={"queryState": {"Values": {"projections": [_col(entity, prop)]}}},
        objects=objects, visualContainerObjects=box,
    )


def _textbox(name: str, box: tuple[int, int, int, int], paragraphs: list[list[tuple[str, int, str, bool]]], color: str | None,
             **padding: int) -> Json:
    """Text made of (words, size in points, colour, bold) runs."""
    return _visual(
        name, "textbox", box,
        objects={
            "general": [
                {
                    "properties": {
                        "paragraphs": [
                            {
                                "textRuns": [
                                    {
                                        "value": words,
                                        "textStyle": {
                                            "fontSize": f"{size}pt",
                                            "color": ink,
                                            **({"fontWeight": "bold"} if bold else {}),
                                        },
                                    }
                                    for words, size, ink, bold in runs
                                ]
                            }
                            for runs in paragraphs
                        ]
                    }
                }
            ]
        },
        visualContainerObjects=_plain_box(color, **padding),
    )


def _frame(page: str, title: str, source: str, insight: str, guide: list[str], title_width: int) -> list[Json]:
    """Side menu, page title and key point: the same places on every page."""

    def by_state(state: str, **properties: Any) -> Json:
        return {"properties": properties, "selector": {"id": state}}

    states = (("default", NAVY, "#C9D6EA"), ("hover", NAVY_LIGHT, "#FFFFFF"), ("selected", IMPORTS, "#FFFFFF"))
    menu = _visual(
        f"{page}_nav", "pageNavigator", (0, 92, SIDE, 336),
        objects={
            "layout": [{"properties": {"orientation": _literal("1D"), "cellPadding": _literal("4L")}}],
            "fill": [by_state(s, show=TRUE, fillColor=_solid(f), transparency=_literal("0D")) for s, f, _ in states],
            "text": [
                by_state(s, fontColor=_solid(ink), fontSize=_literal("10D"), horizontalAlignment=_text("left"),
                         leftMargin=_literal("14L"))
                for s, _, ink in states
            ],
            "outline": [by_state(s, show=FALSE) for s, _, _ in states],
        },
        visualContainerObjects=_plain_box(NAVY, left=8, right=8, top=0, bottom=0),
    )
    brand = _textbox(
        f"{page}_brand", (0, 0, SIDE, 92),
        [[("TradeAtlas", 18, "#FFFFFF", True)], [("India's trade and supply risk", 9, "#C9D6EA", False)]],
        NAVY, left=16, top=16, right=8, bottom=0,
    )
    lines: list[list[tuple[str, int, str, bool]]] = [[("How to read this page", 11, "#FFFFFF", True)]]
    for line in guide:
        lines += [[(" ", 5, "#FFFFFF", False)], [(line, 9, "#DCE6F4", False)]]
    lines += [[(" ", 5, "#FFFFFF", False)], [(f"Source: {source}", 9, "#9FB3CF", False)]]
    notes = _textbox(f"{page}_guide", (0, 428, SIDE, PAGE_HEIGHT - 428), lines, NAVY, left=16, top=16, right=12, bottom=8)
    header = _textbox(
        f"{page}_header", (LEFT, 8, title_width, 56), [[(title, 20, NAVY, True)]], None, left=0, top=8, right=0, bottom=0
    )
    key_point = _visual(
        f"{page}_insight", "card", (LEFT, 68, 1212, 36),
        query={"queryState": {"Values": {"projections": [_measure(insight)]}}},
        objects={
            "labels": [{"properties": {"color": _solid(NAVY), "fontSize": _literal("11D"), "fontFamily": _text("Segoe UI Semibold")}}]
        },
        visualContainerObjects=_plain_box("#DCE8FA", left=8, right=8, top=2, bottom=2),
    )
    return [brand, menu, notes, header, key_point]


# --- Pages ----------------------------------------------------------------

YEAR = _col("fct_bilateral_trade", "ref_year")
SECTOR = _named(_col("dim_industry", "industry_name"), "Sector")
COUNTRY = _col("dim_country", "Country")
RANKED = ["'COUNTRY'", "'TAIWAN_PROXY'"]
RISK, EVENTS, ALT, HORMUZ = (
    "mart_sourcing_risk", "mart_maritime_structural_events", "mart_alternative_suppliers", "mart_hormuz_energy_impact",
)
SECTORS = [f"'{s}'" for s in SECTOR_COLORS]


def _countries(visual: Json, count: int, measure: str) -> Json:
    """Largest countries only, without 'not specified' areas."""
    _top(visual, count, "dim_country", "Country", measure)
    _filtered(visual, "dim_country", "partner_type", RANKED)
    return visual


def _page1() -> list[Json]:
    trend = _chart(
        "p1_trend", "areaChart", _cell(0, 0, 6), "Imports and Exports by Month", _col("dim_date", "month_start"),
        [_named(_measure("Total Imports"), "Imports"), _named(_measure("Total Exports"), "Exports")],
        "US$ billions, all years", [IMPORTS, EXPORTS], units=B, decimals=0, labels=False,
    )
    by_year = _chart(
        "p1_years", "clusteredColumnChart", _cell(1, 8, 4), "Imports and Exports by Year", _named(dict(YEAR), "Year"),
        [_named(_measure("Total Imports"), "Imports"), _named(_measure("Total Exports"), "Exports")],
        "US$ billions; 2026 covers January to August", [IMPORTS, EXPORTS], units=B, decimals=0,
    )
    by_year["visual"]["objects"]["labels"][0]["properties"]["fontSize"] = _literal("8D")
    return [
        _slicer("p1_slicer_year", 1194, 230, "Year", "fct_bilateral_trade", "ref_year", "2025L"),
        *_tile("p1_kpi_imports", 0, TILE_BLUE, "Imports", "Total Imports", "Imports Note", units=B, decimals=1),
        *_tile("p1_kpi_exports", 1, TILE_TEAL, "Exports", "Total Exports", "Exports Note", units=B, decimals=1),
        *_tile("p1_kpi_balance", 2, NAVY_LIGHT, "Exports Minus Imports", "Trade Balance", "Balance Note", units=B, decimals=1),
        *_tile("p1_kpi_supplier", 3, TILE_BLUE, "Largest Supplier", "Largest Supplier", "Largest Supplier Note", 16),
        *_tile("p1_kpi_market", 4, TILE_TEAL, "Largest Export Market", "Largest Market", "Largest Market Note", 16),
        trend,
        _colored(_donut("p1_sector_imports", _cell(0, 6, 3), "What India Buys", SECTOR, [_measure("Total Imports")],
                        "Share of imports by sector"), "dim_industry", "industry_name", SECTOR_COLORS),
        _colored(_donut("p1_sector_exports", _cell(0, 9, 3), "What India Sells", SECTOR, [_measure("Total Exports")],
                        "Share of exports by sector"), "dim_industry", "industry_name", SECTOR_COLORS),
        _sorted(_countries(_chart(
            "p1_suppliers", "clusteredBarChart", _cell(1, 0, 4), "Top 8 Suppliers to India", COUNTRY,
            [_measure("Total Imports")], "Imports, US$ billions", [IMPORTS], units=B, decimals=1,
        ), 8, "Total Imports"), _measure("Total Imports")),
        _sorted(_countries(_chart(
            "p1_markets", "clusteredBarChart", _cell(1, 4, 4), "Top 8 Buyers From India", COUNTRY,
            [_measure("Total Exports")], "Exports, US$ billions", [EXPORTS], units=B, decimals=1,
        ), 8, "Total Exports"), _measure("Total Exports")),
        by_year,
    ]


def _page2() -> list[Json]:
    treemap = _visual(
        "p2_top_partners", "treemap", _cell(0, 7, 5),
        query={"queryState": {"Group": {"projections": [COUNTRY]}, "Values": {"projections": [_measure("Total Imports")]}}},
        objects={
            "labels": [{"properties": {"show": TRUE, "labelDisplayUnits": _literal(f"{B}D"), "labelPrecision": _literal("1L")}}],
            "legend": [{"properties": {"show": FALSE}}],
            "dataPoint": [{"properties": {"fill": _solid(IMPORTS), "defaultColor": _solid(IMPORTS), "showAllDataPoints": FALSE}}],
        },
        visualContainerObjects=_title("Where Imports Come From", "12 largest suppliers; a bigger box means more imports, US$ billions"),
    )
    return [
        _slicer("p2_slicer_year", 950, 230, "Year", "fct_bilateral_trade", "ref_year"),
        _slicer("p2_slicer_sector", 1194, 230, "Sector", "dim_industry", "industry_name"),
        *_tile("p2_kpi_imp_yoy", 0, TILE_BLUE, "Imports, Change in a Year", "Import YoY %", "Latest Month Note"),
        *_tile("p2_kpi_imp_mom", 1, TILE_BLUE, "Imports, Change in a Month", "Import MoM %", "Month Before Note"),
        *_tile("p2_kpi_exp_yoy", 2, TILE_TEAL, "Exports, Change in a Year", "Export YoY %", "Latest Month Note"),
        *_tile("p2_kpi_supplier", 3, TILE_PURPLE, "Largest Supplier", "Largest Supplier", "Largest Supplier Note", 16),
        *_tile("p2_kpi_market", 4, TILE_RUST, "Largest Export Market", "Largest Market", "Largest Market Note", 16),
        _colored(_chart(
            "p2_monthly", "columnChart", _cell(0, 0, 7), "Monthly Imports by Sector", _col("dim_date", "month_start"),
            [_named(_measure("Total Imports"), "Imports")], "US$ billions", series=SECTOR, units=B, decimals=0, labels=False,
        ), "dim_industry", "industry_name", SECTOR_COLORS),
        _countries(treemap, 12, "Total Imports"),
        _sorted(_countries(_chart(
            "p2_markets", "clusteredBarChart", _cell(1, 0, 3), "Top 8 Buyers From India", COUNTRY,
            [_measure("Total Exports")], "Exports, US$ billions", [EXPORTS], units=B, decimals=1,
        ), 8, "Total Exports"), _measure("Total Exports")),
        _filtered(_chart(
            "p2_growth", "clusteredBarChart", _cell(1, 3, 3), "Growth by Sector", SECTOR,
            [_named(_measure("Imports vs Last Year %"), "Imports"), _named(_measure("Exports vs Last Year %"), "Exports")],
            "Latest year vs the same months before", [IMPORTS, EXPORTS],
        ), "dim_industry", "industry_name", SECTORS),
        _sorted(_table("p2_regime_table", _cell(1, 6, 6), "Yearly Totals", [
            _named(_col(RISK, "ref_year"), "Year"),
            _named(_col(RISK, "industry_key"), "Sector"),
            _named(_col(RISK, "flow_name"), "Flow"),
            _named(_agg_col(RISK, "total_bilateral_usd"), "Total", "\\$#,0,,,.0\\B"),
            _named(_agg_col(RISK, "active_ranked_partners"), "Countries", "#,0"),
            _named(_col(RISK, "top_1_partner_name"), "Largest partner"),
            _named(_agg_col(RISK, "top_1_partner_share_pct", 1), "Its share, %", "0.0"),
        ], "US$ billions; 2026 covers January to August"), _col(RISK, "ref_year")),
    ]


def _page3() -> list[Json]:
    year = _named(_col(RISK, "ref_year"), "Year")
    return [
        _slicer("p3_slicer_sector", 1092, 332, "Sector", "dim_industry", "industry_name", "'Electronics'"),
        *_tile("p3_kpi_top1", 0, TILE_RUST, "Largest Supplier", "Largest Partner Share %", "Ranked Partners Note"),
        *_tile("p3_kpi_top3", 1, TILE_RUST, "Top 3 Suppliers Together", "Top 3 Partner Share", "Full Year Note"),
        *_tile("p3_kpi_hhi", 2, TILE_BLUE, "Concentration Score (HHI)", "HHI", "HHI Note", units=1, decimals=0),
        *_tile("p3_kpi_hhi_cnhk", 3, TILE_BLUE, "HHI, China + Hong Kong as One", "HHI (China + HK Combined)", "HHI Combined Note", units=1, decimals=0),
        *_tile("p3_kpi_partners", 4, TILE_TEAL, "Countries Supplying India", "Ranked Partners", "Full Year Note", units=1),
        _chart(
            "p3_hhi_compare", "clusteredColumnChart", _cell(0, 0, 5), "Concentration Score by Year", year,
            [_named(_measure("HHI"), "As reported"), _named(_measure("HHI (China + HK Combined)"), "China + Hong Kong as one")],
            "Higher means fewer suppliers; 2026 covers January to August", [IMPORTS, GREY], units=1, decimals=0,
        ),
        _donut(
            "p3_share", _cell(0, 5, 3), "Who Holds the Supply", None,
            [_named(_measure("Largest Partner Share %"), "Largest"), _named(_measure("Second and Third Share %"), "2nd and 3rd"),
             _named(_measure("All Other Suppliers %"), "All others")],
            "Share of imports, latest full year", ["#A84F12", "#E07A1F", GREY],
        ),
        _sorted(_countries(_chart(
            "p3_suppliers", "clusteredBarChart", _cell(0, 8, 4), "Top 8 Suppliers in This Sector", COUNTRY,
            [_named(_measure("Imports, Latest Full Year"), "Imports")], "Latest full year, US$ billions", [IMPORTS], units=B, decimals=1,
        ), 8, "Imports, Latest Full Year"), _measure("Imports, Latest Full Year")),
        _colored(_chart(
            "p3_sectors", "lineChart", _cell(1, 0, 5), "All Three Sectors Compared", year, [_measure("HHI")],
            "Import concentration score as reported", series=SECTOR, units=1, labels=False,
        ), "dim_industry", "industry_name", SECTOR_COLORS),
        _sorted(_table("p3_risk_table", _cell(1, 5, 7), "Largest Partner by Year", [
            year,
            _named(_col(RISK, "flow_name"), "Flow"),
            _named(_col(RISK, "top_1_partner_name"), "Largest partner"),
            _named(_agg_col(RISK, "top_1_partner_share_pct", 1), "Its share, %", "0.0"),
            _named(_agg_col(RISK, "top_3_partner_share_pct", 1), "Top 3, %", "0.0"),
            _named(_agg_col(RISK, "hhi_as_reported", 1), "HHI", "#,0"),
            _named(_agg_col(RISK, "hhi_china_hk_combined", 1), "China + HK", "#,0"),
        ], "2023 onward is recorded differently, so compare it with earlier years carefully"), _col(RISK, "ref_year")),
    ]


def _page4() -> list[Json]:
    fuel = _named(_col(HORMUZ, "Fuel"), "Fuel")

    def main_window(visual: Json) -> Json:
        return _filtered(visual, HORMUZ, "window_type", ["'MAR_AUG_MAIN'"])

    return [
        _slicer("p4_slicer_benchmark", 1092, 332, "Commodity Price", "dim_price_benchmark", "price_benchmark_key", "'Crude oil, Brent'"),
        *_tile("p4_kpi_price", 0, TILE_RUST, "World Price, Latest Month", "Benchmark Price", "Benchmark Note"),
        *_tile("p4_kpi_comm_yoy", 1, TILE_RUST, "Price Change in a Year", "Commodity Price Change", "Benchmark Note"),
        *_tile("p4_kpi_vol", 2, TILE_PURPLE, "Typical Monthly Swing", "Rolling Volatility", "Volatility Note"),
        *_tile("p4_kpi_bill", 3, TILE_BLUE, "Rise in India's Energy Bill", "Energy Bill Change", "Window Note", units=B, decimals=1),
        *_tile("p4_kpi_uv", 4, TILE_BLUE, "Rise in Crude Cost per Tonne", "Energy Unit Cost Change %", "Window Note"),
        _from_year(_chart(
            "p4_price_trend", "areaChart", _cell(0, 0, 6), "World Price by Month", _col("dim_date", "month_start"),
            [_measure("Benchmark Price")], "Price chosen at the top right, since 2015", ["#E07A1F"], labels=False,
        ), 2015),
        main_window(_chart(
            "p4_hormuz_lmdi", "clusteredColumnChart", _cell(0, 6, 6), "Why India's Energy Bill Changed", fuel,
            [_named(_agg_col(HORMUZ, "price_effect_usd"), "Higher prices"),
             _named(_agg_col(HORMUZ, "quantity_effect_usd"), "Smaller quantity"),
             _named(_agg_col(HORMUZ, "total_value_change_usd"), "Total change")],
            "US$ billions, March to August 2026 against 2025", ["#D6336C", "#0F9B8E", "#1F5FBF"], units=B, decimals=1,
        )),
        _filtered(_chart(
            "p4_suppliers", "lineChart", _cell(1, 0, 4), "Who Supplies India's Energy",
            _named(_col("fct_energy_hs4_imports", "ref_year"), "Year"), [_named(_measure("Energy Supplier Share %"), "Share")],
            "Share of energy imports by year", series=COUNTRY, labels=False,
        ), "dim_country", "country_name", ["'Russian Federation'", "'Iraq'", "'Saudi Arabia'", "'United Arab Emirates'", "'USA'"]),
        _colored(_chart(
            "p4_fuels", "columnChart", _cell(1, 4, 4), "Energy Imports by Fuel",
            _named(_col("fct_energy_hs4_imports", "ref_year"), "Year"),
            [_named(_agg_col("fct_energy_hs4_imports", "trade_value_usd"), "Imports")],
            "US$ billions; 2026 covers January to August", series=_named(_col("fct_energy_hs4_imports", "Fuel"), "Fuel"),
            units=B, decimals=0, labels=False,
        ), "fct_energy_hs4_imports", "Fuel", FUEL_COLORS),
        main_window(_chart(
            "p4_unit_cost", "clusteredBarChart", _cell(1, 8, 4), "Cost per Tonne, Before and After", fuel,
            [_named(_agg_col(HORMUZ, "unit_value_2025_usd_per_ton", 1), "Mar-Aug 2025", "\\$#,0"),
             _named(_agg_col(HORMUZ, "unit_value_2026_usd_per_ton", 1), "Mar-Aug 2026", "\\$#,0")],
            "US$ per tonne landed in India", [GREY, "#E07A1F"], units=1,
        )),
    ]


def _page5() -> list[Json]:
    place = _named(_col(EVENTS, "facility_name"), "Chokepoint")
    four = [f"'{name}'" for name, _ in CHOKEPOINTS]
    tiles: list[Json] = []
    for i, ((chokepoint, title), color) in enumerate(zip(CHOKEPOINTS, (TILE_RUST, TILE_PURPLE, "#B02A59", TILE_TEAL), strict=True)):
        value = _named(_agg_col(EVENTS, "max_depth_pct", 1), title, "+0.0;-0.0")
        for card in _tile(f"p5_kpi_{i + 1}", i, color, title, value, "Disruption Note"):
            _filtered(card, EVENTS, "facility_name", [f"'{chokepoint}'"])
            tiles.append(_filtered(card, EVENTS, "event_status", ["'ONGOING'"]))
    types = ("tanker", "dry_bulk", "container", "general_cargo", "roro")
    labels = ("Tankers", "Dry bulk", "Containers", "General cargo", "Vehicle carriers")
    return [
        _from_year(_slicer("p5_slicer_year", 1194, 230, "Year (for the two trend charts)", "dim_date", "calendar_year"), 2021),
        *tiles,
        *_tile("p5_kpi_running", 4, NAVY_LIGHT, "Disruptions Still Running", "Disruptions Running", "Disruptions Note", units=1),
        _colored(_filtered(_chart(
            "p5_chokepoint_daily", "lineChart", _cell(0, 0, 8), "Ships per Day at Four Chokepoints", _col("dim_date", "month_start"),
            [_named(_agg_col("fct_chokepoint_activity", "transit_count_total", 1), "Ships per day")],
            "Monthly average", series=_col("dim_chokepoint", "chokepoint_name"), labels=False,
        ), "dim_chokepoint", "chokepoint_name", four), "dim_chokepoint", "chokepoint_name", CHOKEPOINT_COLORS),
        _filtered(_filtered(_chart(
            "p5_before_after", "clusteredBarChart", _cell(0, 8, 4), "Normal and During the Disruption", place,
            [_named(_agg_col(EVENTS, "avg_pre_disruption_baseline", 1), "Normal", "0"),
             _named(_agg_col(EVENTS, "avg_daily_vessels_during_event", 1), "During", "0")],
            "Average ships per day", [GREY, "#E07A1F"], units=1,
        ), EVENTS, "facility_name", four), EVENTS, "event_status", ["'ONGOING'"]),
        _filtered(_chart(
            "p5_hormuz_types", "stackedAreaChart", _cell(1, 0, 4), "What Stopped Passing Through Hormuz", _col("dim_date", "month_start"),
            [_named(_agg_col("fct_chokepoint_activity", f"transits_{t}", 1), label) for t, label in zip(types, labels, strict=True)],
            "Ships per day by type", ["#E07A1F", "#1F5FBF", "#0F9B8E", "#8A4FBF", "#D6336C"], labels=False,
        ), "dim_chokepoint", "chokepoint_name", ["'Strait of Hormuz'"]),
        _sorted(_filtered(_chart(
            "p5_days", "clusteredBarChart", _cell(1, 4, 3), "How Long So Far", place,
            [_named(_agg_col(EVENTS, "duration_days", 4), "Days", "#,0")], "Days, disruptions still running", [IMPORTS], units=1,
        ), EVENTS, "event_status", ["'ONGOING'"]), _agg_col(EVENTS, "duration_days", 4)),
        _sorted(_table("p5_structural_events", _cell(1, 7, 5), "All Sustained Disruptions", [
            place,
            _named(_col(EVENTS, "event_start_date"), "Started", "d MMM yyyy"),
            _named(_agg_col(EVENTS, "max_depth_pct", 1), "Peak, %", "+0;-0"),
            _named(_col(EVENTS, "event_status"), "Status"),
            _named(_col(EVENTS, "recovery_date"), "Ended", "d MMM yyyy"),
        ], "Compared with 2021-2022"), _col(EVENTS, "event_start_date")),
    ]


def _page6() -> list[Json]:
    rel = "mart_data_reliability"
    table = _named(_col(rel, "Dataset"), "Dataset")
    steps = (
        ("1  Download", "from free public sources"),
        ("2  Keep", "every raw file, unchanged"),
        ("3  Check", "row counts, gaps and duplicates"),
        ("4  Build and test", "the final tables"),
        ("5  Publish", "only if every check passes"),
    )
    runs: list[list[tuple[str, int, str, bool]]] = [[("How Data Gets Here", 11, NAVY, True)]]
    for head, rest in steps:
        runs += [[(" ", 6, NAVY, False)], [(head, 12, IMPORTS, True)], [(rest, 10, "#4A5A70", False)]]
    flow = _textbox("p6_steps", _cell(1, 9, 3), runs, "#FFFFFF", left=14, top=8, right=8, bottom=4)
    return [
        _slicer("p6_slicer_dataset", 1092, 332, "Dataset", rel, "Dataset"),
        *_tile("p6_kpi_tests", 0, TILE_TEAL, "Data Tests Passed", "Test Pass Rate", "Tests Note"),
        *_tile("p6_kpi_cov", 1, TILE_BLUE, "Trade Data Collected", "Trade Coverage %", "Coverage Note"),
        *_tile("p6_kpi_runs", 2, TILE_PURPLE, "Pipeline Runs Finished", "Pipeline Success Rate", "Runs Note"),
        *_tile("p6_kpi_rev", 3, TILE_RUST, "Figures Sources Changed Later", "Revision Count", "Revisions Note", units=1),
        *_tile("p6_kpi_fresh", 4, NAVY_LIGHT, "Newest Data", "Dataset Freshness", "Freshness Note"),
        _table("p6_reliability_table", _cell(0, 0, 9), "Checks by Dataset", [
            table,
            _named(_col(rel, "gate_status"), "Gate"),
            _named(_agg_col(rel, "gold_row_count"), "Rows", "#,0"),
            _named(_agg_col(rel, "distinct_batches"), "Downloads", "#,0"),
            _named(_col(rel, "min_date"), "From", "d MMM yyyy"),
            _named(_col(rel, "max_date"), "To", "d MMM yyyy"),
            _named(_agg_col(rel, "revision_count"), "Changed later", "#,0"),
            _named(_agg_col(rel, "quarantined_row_count"), "Set aside", "#,0"),
        ], "APPROVED means the dataset passed its checks", row_padding=12),
        _donut(
            "p6_coverage", _cell(0, 9, 3), "Planned Trade Downloads", None,
            [_named(_measure("Trade Files Checked"), "Collected"), _named(_measure("Trade Files Still Missing"), "Not yet")],
            "Missing ones need a UN Comtrade key", [IMPORTS, GREY],
        ),
        _sorted(_chart(
            "p6_rows", "clusteredBarChart", _cell(1, 0, 5), "Rows by Dataset", table,
            [_named(_agg_col(rel, "gold_row_count"), "Rows", "#,0")], "Published rows", [IMPORTS], units=1,
        ), _agg_col(rel, "gold_row_count")),
        _sorted(_chart(
            "p6_revisions", "clusteredBarChart", _cell(1, 5, 4), "Figures Sources Changed Later", table,
            [_named(_agg_col(rel, "revision_count"), "Changed later", "#,0")], "Old values are kept", ["#A84F12"], units=1,
        ), _agg_col(rel, "revision_count")),
        flow,
    ]


def _page7() -> list[Json]:
    country = _named(_col(ALT, "Supplier"), "Country")
    product = _named(_col(ALT, "product_name"), "Product")
    elsewhere = _measure("Exports Sold Elsewhere")
    hardest = _named(_measure("Hardest to Replace %"), "Share needed")
    needed = _tile("p7_kpi_needed", 3, TILE_PURPLE, "Share of Their Sales Needed", "Share of Other Exports Needed", "Needed Note")
    _direct_suppliers_only(needed[0])
    scatter = _visual(
        "p7_scatter", "scatterChart", _cell(1, 7, 5),
        query={"queryState": {
            "Category": {"projections": [product]},
            "X": {"projections": [_named(_measure("Top Supplier Share %"), "Share from the largest supplier")]},
            "Y": {"projections": [hardest]},
            "Size": {"projections": [_named(_measure("Top Supplier Imports"), "Imports from the largest supplier")]},
        }},
        objects={
            "categoryLabels": [{"properties": {"show": TRUE, "fontSize": _literal("8D")}}],
            "categoryAxis": [{"properties": {"showAxisTitle": TRUE}}],
            "valueAxis": [{"properties": {"showAxisTitle": TRUE}}],
            "dataPoint": [{"properties": {"defaultColor": _solid("#8A4FBF")}}],
            "legend": [{"properties": {"show": FALSE}}],
        },
        visualContainerObjects=_title("Risk Map", "12 hardest products to replace; top right is riskiest, bigger bubbles mean more imports"),
    )
    return [
        _slicer("p7_slicer_product", 848, 332, "Product", ALT, "product_name", "'Integrated circuits (chips)'"),
        _slicer("p7_slicer_cut", 1194, 230, "Supply Lost, %", "Supply Cut", "Supply Cut %", "30L"),
        *_tile("p7_kpi_top", 0, TILE_RUST, "India's Largest Supplier", "Top Supplier", "Product Note", 18),
        *_tile("p7_kpi_share", 1, TILE_RUST, "Its Share of Imports", "Top Supplier Share %", "Top Supplier Note"),
        *_tile("p7_kpi_replace", 2, TILE_BLUE, "Imports to Replace", "Imports to Replace", "Cut Note", units=B, decimals=1),
        *needed,
        *_tile("p7_kpi_count", 4, TILE_TEAL, "Other Direct Exporters", "Direct Alternatives", "Alternatives Note", units=1),
        _sorted(_top(_direct_suppliers_only(_chart(
            "p7_alternatives", "clusteredBarChart", _cell(0, 0, 4), "Who Else Sells This Product", country,
            [_named(dict(elsewhere), "Sells elsewhere")], "Sales to other countries, US$ billions", [EXPORTS], units=B, decimals=1,
        )), 10, ALT, "Supplier", "Exports Sold Elsewhere"), elsewhere),
        _sorted(_top(_chart(
            "p7_current", "clusteredBarChart", _cell(0, 4, 3), "Who Else Supplies India Now", country,
            [_named(_measure("India Buys Now"), "India buys")], "Besides the largest, US$ billions", [IMPORTS], units=B, decimals=2,
        ), 8, ALT, "Supplier", "India Buys Now"), _measure("India Buys Now")),
        _sorted(_top(_chart(
            "p7_hardest", "clusteredBarChart", _cell(0, 7, 5), "10 Hardest Products to Replace", product, [hardest],
            "Share of other direct exporters' sales needed if the largest supplier stopped", ["#8A4FBF"],
        ), 10, ALT, "product_name", "Hardest to Replace %"), hardest),
        _direct_suppliers_only(_sorted(_table("p7_table", _cell(1, 0, 7), "Other Suppliers in Detail", [
            country,
            _named(_measure("Exports Sold Elsewhere"), "Sells elsewhere", "\\$#,0,,,.0\\B"),
            _named(_measure("Share of Other Exports Needed"), "Share needed"),
            _named(_measure("India Buys Now"), "India buys now", "\\$#,0,,.0\\M"),
            _named(_col(ALT, "supplier_ref_year"), "Data year"),
        ], "Countries that mainly re-export are hidden"), elsewhere)),
        _top(scatter, 12, ALT, "product_name", "Hardest to Replace %"),
    ]


PAGES: dict[str, Json] = {
    "page1_executive": {
        "build": _page1, "title": "India's Trade at a Glance", "insight": "Insight Overview", "width": 960,
        "source": "UN Comtrade",
        "guide": [
            "Covers three sectors: energy, electronics and medicines.",
            "Choose a year at the top right. The trend and the yearly chart always show all years.",
            "Imports include shipping and insurance. Exports do not.",
            "Click any bar to filter the rest of the page.",
        ],
        "all_years": ("p1_slicer_year", ("p1_trend", "p1_years")),
    },
    "page2_india_trade": {
        "build": _page2, "title": "Who India Trades With", "insight": "Insight Trade", "width": 720,
        "source": "UN Comtrade",
        "guide": [
            "Choose a year, a sector or both.",
            "The first three numbers compare the newest month with an earlier one.",
            "Before 2023 some Chinese goods were recorded under Hong Kong, so older shares are not fully comparable.",
        ],
    },
    "page3_sourcing_risk": {
        "build": _page3, "title": "How Much Does India Rely on a Few Suppliers?", "insight": "Insight Concentration", "width": 860,
        "source": "UN Comtrade",
        "guide": [
            "Choose a sector at the top right.",
            "The concentration score (HHI) runs from 0 to 10,000. One supplier for everything scores 10,000.",
            "China and Hong Kong are also shown as one, because records changed in 2023.",
            "This is a whole sector, not single products.",
        ],
        "all_years": ("p3_slicer_sector", ("p3_sectors",)),
    },
    "page4_commodity_hormuz": {
        "build": _page4, "title": "Energy Prices and the Hormuz Disruption", "insight": "Insight Energy", "width": 860,
        "source": "World Bank, UN Comtrade",
        "guide": [
            "Choose any of 71 world prices at the top right.",
            "The bill changes for two reasons: the price per tonne, and how many tonnes India buys.",
            "These changes happened during the Hormuz disruption. That does not prove it caused them.",
        ],
    },
    "page5_maritime_activity": {
        "build": _page5, "title": "Where Shipping Is Disrupted", "insight": "Insight Shipping", "width": 960,
        "source": "IMF PortWatch",
        "guide": [
            "A chokepoint is a narrow route that many ships must use.",
            "Normal means the 2021-2022 average.",
            "When ships avoid the Red Sea, they go around the Cape of Good Hope instead.",
            "Ships with their trackers off are not counted.",
        ],
    },
    "page6_engineering_ops": {
        "build": _page6, "title": "Can You Trust the Data?", "insight": "Insight Reliability", "width": 860,
        "source": "TradeAtlas pipeline records",
        "guide": [
            "New data is published only if every check passes.",
            "Sources sometimes correct old figures. The old value is kept, so the change can be seen.",
            "Detailed product data by month is not collected yet.",
        ],
    },
    "page7_alternative_suppliers": {
        "build": _page7, "title": "Who Else Could Supply India?", "insight": "Insight Suppliers", "width": 620,
        "source": "UN Comtrade",
        "guide": [
            "Choose a product, and how much supply is lost.",
            "A higher share needed means the supply is harder to replace.",
            "This shows size only. Those goods already have buyers, and price and quality are not compared.",
        ],
        "all_years": ("p7_slicer_product", ("p7_hardest", "p7_scatter")),
    },
}


def build_all_page_visuals() -> dict[str, list[Json]]:
    pages = {}
    for page_id, spec in PAGES.items():
        frame = _frame(page_id.split("_")[0], spec["title"], spec["source"], spec["insight"], spec["guide"], spec["width"])
        visuals = [*frame, *spec["build"]()]
        for order, visual in enumerate(visuals):
            visual["position"]["z"] = visual["position"]["tabOrder"] = order
        pages[page_id] = visuals
    return pages


def write_visuals() -> int:
    total = 0
    for page_id, visuals in build_all_page_visuals().items():
        page_file = PAGES_DIR / page_id / "page.json"
        page = json.loads(page_file.read_text(encoding="utf-8"))
        page.update(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        # These charts compare everything, so the page's slicer must not narrow them
        slicer, charts = PAGES[page_id].get("all_years", ("", ()))
        page["visualInteractions"] = [{"source": slicer, "target": c, "type": "NoFilter"} for c in charts]
        page_file.write_text(json.dumps(page, indent=2), encoding="utf-8")
        folder = PAGES_DIR / page_id / "visuals"
        names = {v["name"] for v in visuals}
        for old in folder.iterdir():
            if old.name not in names:
                shutil.rmtree(old)
        for v in visuals:
            (folder / v["name"]).mkdir(parents=True, exist_ok=True)
            (folder / v["name"] / "visual.json").write_text(json.dumps(v, indent=2), encoding="utf-8")
        total += len(visuals)
        print(f"Wrote {len(visuals)} visuals for {page_id}")
    print(f"Total PBIR visuals generated: {total}")
    return total


if __name__ == "__main__":
    write_visuals()
