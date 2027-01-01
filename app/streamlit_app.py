"""TradeAtlas — Global Trade & Supply Chain Intelligence (Public Streamlit Explorer)."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# `streamlit run` puts app/ on sys.path, not the repository root that holds the `app` package
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.analytics  # noqa: E402

# Streamlit Cloud updates files without restarting, so a helper module from the last version can still be in memory
importlib.reload(app.analytics)
from app.analytics import (  # noqa: E402
    load_gold_table,
    rank_products_by_replacement_difficulty,
    simulate_sourcing_shock,
)

st.set_page_config(
    page_title="TradeAtlas — Global Trade & Supply Chain Intelligence",
    page_icon="🌐",
    layout="wide",
)


@st.cache_data(ttl=3600)
def _load_all() -> dict[str, pd.DataFrame]:
    names = [
        "mart_india_trade",
        "mart_sourcing_risk",
        "mart_hormuz_energy_impact",
        "mart_commodity_intelligence",
        "mart_maritime_structural_events",
        "mart_maritime_chokepoints_daily",
        "mart_data_reliability",
        "top_import_partners_annual",
        "mart_trade_balance",
        "mart_global_trade",
        "mart_product_sourcing_risk",
        "mart_alternative_suppliers",
        "mart_mirror_reconciliation",
        "mart_price_import_link",
        "mart_data_revisions",
        "mart_product_trade_monthly",
        "mart_product_partners_12m",
    ]
    tables = {n: load_gold_table(n) for n in names}
    for table in tables.values():
        for column in table.columns[table.columns.str.endswith("_name")]:
            table[column] = table[column].replace("Taiwan (reported as Other Asia, nes)", "Taiwan")
        if "fuel_name" in table:
            table["fuel_name"] = table["fuel_name"].str.replace(r" \(HS \d+\)", "", regex=True).replace(FUEL_NAMES)
    return tables


def _rename_lines(fig: go.Figure, names: dict[str, str]) -> None:
    """Show readable legend and hover names instead of column names."""
    fig.for_each_trace(
        lambda t: t.update(name=names[t.name], hovertemplate=t.hovertemplate.replace(t.name, names[t.name]))
    )


SECTOR_COLORS = {"Energy": "#E07A1F", "Electronics": "#8A4FBF", "Pharmaceuticals": "#D6336C"}
FLOW_COLORS = {"Imports": "#1F5FBF", "Exports": "#0F9B8E"}
GREY = "#9AA8BA"
FUEL_NAMES = {
    "Crude Petroleum Oils": "Crude oil",
    "Refined Petroleum Oils": "Refined fuels",
    "Petroleum Gases / LNG": "Gas and LNG",
}
DIRECTIONS = {"STRUCTURAL_DROP": "Fewer ships", "STRUCTURAL_REROUTING_SURGE": "More ships"}
DATASET_NAMES = {
    "fct_bilateral_trade": "India's monthly trade",
    "fct_commodity_price": "World prices",
    "fct_port_activity": "Ships at Indian ports",
    "fct_chokepoint_activity": "Ships at chokepoints",
    "trade_annual": "World exports by product",
}
DOMAIN_NAMES = {
    "maritime": "Shipping",
    "commodity": "World prices",
    "trade_hs2": "India's trade by sector",
    "trade_hs4_energy": "India's energy imports",
    "trade_hs4": "India's trade by product (HS4)",
    "trade_hs6": "India's trade by detailed product (HS6)",
    "trade_annual": "World exports by product, yearly",
}
STYLE = """
<style>
.block-container {padding-top: 3.2rem; max-width: 1280px;}
.hero {background: linear-gradient(120deg, #10263F 0%, #1F5FBF 100%); border-radius: 14px; padding: 1.5rem 1.8rem; color: #FFFFFF;}
.hero .name {font-size: 2rem; font-weight: 700; line-height: 1.2;}
.hero .line {font-size: 1.05rem; margin: .35rem 0 .9rem; color: #E6EEF9;}
.hero .chip {display: inline-block; background: rgba(255,255,255,.16); border-radius: 999px; padding: .2rem .75rem; margin: 0 .4rem .3rem 0; font-size: .85rem;}
[data-testid="stMetric"], [data-testid="stPlotlyChart"] {background: #FFFFFF; border: 1px solid #D5DEE9; border-radius: 10px;}
[data-testid="stMetric"] {padding: .8rem 1rem;}
[data-testid="stPlotlyChart"] {box-sizing: border-box; overflow: hidden;}
[data-testid="stPlotlyChart"] .main-svg {background: transparent !important;}
[data-testid="stMetricValue"] {font-size: 1.55rem;}
</style>
"""


def _plot(fig: go.Figure, where: st.delta_generator.DeltaGenerator | None = None) -> None:
    """Draw a chart with the legend under the title, so long names do not squeeze the chart."""
    fig.update_layout(
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom", "title_text": ""},
        margin={"l": 16, "r": 24, "t": 84, "b": 16},
        title={"x": 0.02, "y": 0.96, "yanchor": "top"},
    )
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    (where or st).plotly_chart(fig, width="stretch")


def _billions(value: float, signed: bool = False) -> str:
    sign = "-" if value < 0 else ("+" if signed else "")
    return f"{sign}${abs(value) / 1e9:,.1f}B"


def _hero(latest: pd.Series) -> None:
    chips = (
        f"Trade to {latest['fct_bilateral_trade']:%b %Y}",
        f"Prices to {latest['fct_commodity_price']:%b %Y}",
        f"Shipping to {latest['fct_chokepoint_activity']:%d %b %Y}",
    )
    st.markdown(
        STYLE
        + '<div class="hero"><div class="name">TradeAtlas</div>'
        + '<div class="line">Who India depends on for energy, electronics and medicines, and what happens when supply stops.</div>'
        + "".join(f'<span class="chip">{c}</span>' for c in chips)
        + "</div>",
        unsafe_allow_html=True,
    )


def _overview_tab(data: dict[str, pd.DataFrame]) -> None:
    trade = data["mart_india_trade"]
    full = trade[~trade["is_partial_year"]]
    year = int(full["ref_year"].max())
    totals = full.pivot_table(
        index="ref_year", columns="trade_flow_key", values="bilateral_trade_value_usd", aggfunc="sum"
    )
    growth = 100 * (totals.loc[year] / totals.loc[year - 1] - 1)
    hormuz = data["mart_hormuz_energy_impact"]
    hormuz = hormuz[hormuz["window_type"] == "MAR_AUG_MAIN"]
    events = data["mart_maritime_structural_events"]
    running = events[events["is_ongoing"]]
    daily = data["mart_maritime_chokepoints_daily"].sort_values("activity_date")
    lanes = daily[daily["facility_name"].isin(running["facility_name"])].groupby("facility_name", as_index=False).last()
    lanes = lanes.rename(columns={"rolling_30d_avg_vessels": "now", "pre_disruption_baseline_avg_vessels": "normal"})
    strait = lanes[lanes["facility_name"] == "Strait of Hormuz"]
    ranked = rank_products_by_replacement_difficulty(
        data["mart_product_sourcing_risk"], data["mart_alternative_suppliers"]
    ).dropna(subset=["share_needed_pct"])

    k = st.columns(4)
    k[0].metric(f"Imports, {year}", _billions(totals.loc[year, "M"]), f"{growth['M']:+.1f}% in a year", delta_color="off")
    k[1].metric(f"Exports, {year}", _billions(totals.loc[year, "X"]), f"{growth['X']:+.1f}% in a year", delta_color="off")
    k[2].metric(
        "Energy Bill, Mar to Aug 2026",
        _billions(hormuz["total_value_change_usd"].sum(), signed=True),
        "compared with 2025",
        delta_color="off",
        delta_arrow="off",
    )
    if strait.empty:
        k[3].metric("Shipping Disruptions Running", len(running))
    else:
        k[3].metric(
            "Ships a Day Through Hormuz",
            f"{strait['now'].iloc[0]:.0f}",
            f"normally {strait['normal'].iloc[0]:.0f}",
            delta_color="off",
            delta_arrow="off",
        )

    hardest = ranked.iloc[0]
    st.info(
        f"**Hardest to replace: {hardest['product_name']}.** {hardest['top_supplier_name']} supplies "
        f"{hardest['top_supplier_share_pct']:.0f}% of what India imports. Without it, India would need "
        f"{hardest['share_needed_pct']:.0f}% of everything the other direct exporters sell elsewhere."
    )

    left, right = st.columns([3, 2])
    imports = trade[trade["trade_flow_key"] == "M"].sort_values("reporting_month")
    fig = px.area(
        imports,
        x="reporting_month",
        y=imports["bilateral_trade_value_usd"] / 1e9,
        color="industry_key",
        color_discrete_map=SECTOR_COLORS,
        labels={"reporting_month": "", "y": "Imports ($B)", "industry_key": ""},
        title="India's Imports by Month",
    )
    _plot(fig, left)
    partners = data["top_import_partners_annual"]
    partners = partners[(partners["trade_flow_key"] == "M") & (partners["ref_year"] == year)]
    top = partners.groupby("partner_country_name", as_index=False)["trade_value_usd"].sum().nlargest(8, "trade_value_usd")
    fig = px.bar(
        top,
        x=top["trade_value_usd"] / 1e9,
        y="partner_country_name",
        orientation="h",
        text=(top["trade_value_usd"] / 1e9).map("${:.1f}B".format),
        labels={"x": "Imports ($B)", "partner_country_name": ""},
        title=f"Largest Suppliers, {year}",
    )
    fig.update_yaxes(autorange="reversed")
    _plot(fig, right)

    left, right = st.columns(2)
    five = ranked.head(6)
    fig = px.bar(
        five,
        x="share_needed_pct",
        y="product_name",
        orientation="h",
        text=five["share_needed_pct"].map("{:.0f}%".format),
        color_discrete_sequence=["#8A4FBF"],
        labels={"share_needed_pct": "Share of other countries' exports needed (%)", "product_name": ""},
        title="Hardest Products to Replace",
    )
    fig.update_yaxes(autorange="reversed")
    _plot(fig, left)
    lanes = lanes.sort_values("normal", ascending=False).head(6)
    fig = go.Figure(
        [
            go.Bar(name="Normal", y=lanes["facility_name"], x=lanes["normal"], orientation="h", marker_color=GREY),
            go.Bar(name="Now", y=lanes["facility_name"], x=lanes["now"], orientation="h", marker_color="#E07A1F"),
        ]
    )
    fig.update_layout(barmode="group", title="Ships a Day Where Traffic Is Disrupted, Last 30 Days", xaxis_title="Ships a day")
    fig.update_yaxes(autorange="reversed")
    _plot(fig, right)
    st.caption(
        "These figures cover three sectors: energy (HS 27), medicines (HS 30) and electronics (HS 85). "
        "Use the tabs above to look closer."
    )


def _products_tab(data: dict[str, pd.DataFrame]) -> None:
    monthly = data["mart_product_trade_monthly"]
    monthly = monthly.assign(reporting_month=pd.to_datetime(monthly["reporting_month"]))
    partners = data["mart_product_partners_12m"]
    st.subheader("Look Up a Product")
    flows = [name for name, code in (("Imports", "M"), ("Exports", "X")) if code in set(partners["flow_code"])]
    if not flows:
        st.info("Product data has not been published yet.")
        return
    c1, c2, c3 = st.columns([1, 1, 2])
    flow = c1.radio("Direction", flows, horizontal=True, key="product_flow")
    code = "M" if flow == "Imports" else "X"
    rows = monthly[monthly["flow_code"] == code]
    sector = c2.selectbox("Product Group", ["All", *sorted(rows["sector_name"].unique())], key="product_group")
    if sector != "All":
        rows = rows[rows["sector_name"] == sector]

    end = rows["reporting_month"].max()
    month_number = rows["reporting_month"].dt.year * 12 + rows["reporting_month"].dt.month
    age = end.year * 12 + end.month - month_number
    recent = rows.assign(window=(age // 12).map({0: "latest", 1: "previous"})).dropna(subset=["window"])
    table = recent.pivot_table(
        index="product_name", columns="window", values="trade_value_usd", aggfunc="sum", fill_value=0
    ).reindex(columns=["latest", "previous"], fill_value=0)
    table = table.sort_values("latest", ascending=False).reset_index()
    table["change_pct"] = 100 * (table["latest"] / table["previous"].where(table["previous"] > 0) - 1)
    names = table["product_name"].tolist()
    default = "Integrated circuits (chips)"
    product = c3.selectbox("Product", names, index=names.index(default) if default in names else 0, key="product_name")

    chosen = table[table["product_name"] == product].iloc[0]
    history = rows[rows["product_name"] == product].sort_values("reporting_month")
    newest = history.iloc[-1]
    top = partners[(partners["flow_code"] == code) & (partners["product_name"] == product)].sort_values("partner_rank")
    k = st.columns(4)
    k[0].metric(
        "Last 12 Months",
        _billions(chosen["latest"]) if chosen["latest"] >= 1e9 else f"${chosen['latest'] / 1e6:,.1f}M",
        f"{chosen['change_pct']:+.1f}% in a year" if pd.notna(chosen["change_pct"]) else None,
        delta_color="off",
    )
    k[1].metric("Newest Month", f"${newest['trade_value_usd'] / 1e6:,.0f}M", f"{newest['reporting_month']:%b %Y}", delta_color="off", delta_arrow="off")
    partner_word = "Supplier" if code == "M" else "Buyer"
    if top.empty:
        k[2].metric(f"Largest {partner_word}, Newest Month", newest["top_partner_name"])
    else:
        first = top.iloc[0]
        k[2].metric(f"Largest {partner_word}", first["partner_name"], f"{first['latest_share_pct']:.0f}% of the total", delta_color="off", delta_arrow="off")
    k[3].metric(f"{partner_word}s, Newest Month", int(newest["partner_count"]))

    left, right = st.columns([3, 2])
    fig = px.area(
        history,
        x="reporting_month",
        y=history["trade_value_usd"] / 1e6,
        color_discrete_sequence=[FLOW_COLORS[flow]],
        labels={"reporting_month": "", "y": f"{flow} ($M)"},
        title=f"{product}: {flow} by Month",
    )
    _plot(fig, left)
    if top.empty:
        right.info("No country traded this product in the last 12 months.")
    else:
        fig = go.Figure(
            [
                go.Bar(name="12 months before", y=top["partner_name"], x=top["previous_share_pct"], orientation="h", marker_color=GREY),
                go.Bar(name="Last 12 months", y=top["partner_name"], x=top["latest_share_pct"], orientation="h", marker_color=FLOW_COLORS[flow]),
            ]
        )
        fig.update_layout(barmode="group", title=f"Largest {partner_word}s", xaxis_title=f"Share of {flow.lower()} (%)")
        fig.update_yaxes(autorange="reversed")
        _plot(fig, right)

    st.markdown(f"#### All Products: {flow}, 12 Months to {end:%B %Y}")
    st.dataframe(
        table.assign(latest=table["latest"] / 1e6, previous=table["previous"] / 1e6)[
            ["product_name", "latest", "previous", "change_pct"]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "product_name": "Product",
            "latest": st.column_config.NumberColumn("Last 12 Months ($M)", format="%,.1f"),
            "previous": st.column_config.NumberColumn("12 Months Before ($M)", format="%,.1f"),
            "change_pct": st.column_config.NumberColumn("Change (%)", format="%+.1f"),
        },
    )
    basis = "Imports include freight and insurance (CIF)." if code == "M" else "Exports exclude freight and insurance (FOB)."
    st.caption(
        f"Products are HS4 groups, so one group can hold different goods. {basis} Product codes changed in April 2022, "
        "and India changed how it records partner countries in January 2023, so compare across those dates with care."
    )


def _trade_balance_section(balance: pd.DataFrame, sector: str) -> None:
    st.markdown("#### Trade Balance by Partner")
    rows = balance[balance["hs2_code"] == sector]
    years = sorted(rows["ref_year"].unique(), reverse=True)
    full_years = [y for y in years if not rows.loc[rows["ref_year"] == y, "is_partial_year"].any()]
    year = st.selectbox("Balance Year", years, index=years.index(full_years[0]))
    rows = rows[rows["ref_year"] == year].sort_values("balance_fob_minus_cif_usd")
    if rows["is_partial_year"].any():
        st.warning(f"{year} has only {rows['months_reported'].iloc[0]} months of data.")

    total = rows["balance_fob_minus_cif_usd"].sum() / 1e9
    st.metric(f"Sector Balance, {year}", f"{'-' if total < 0 else '+'}${abs(total):,.1f}B")
    # Keep both ends of the sorted list without repeating partners when there are few
    extremes = pd.concat([rows.head(8), rows.iloc[8:].tail(5)])
    fig = px.bar(
        extremes,
        x=extremes["balance_fob_minus_cif_usd"] / 1e9,
        y="partner_country_name",
        orientation="h",
        labels={"x": "Exports minus imports ($B)", "partner_country_name": ""},
        title="Largest Deficits and Surpluses",
    )
    fig.update_yaxes(autorange="reversed")
    _plot(fig)
    st.caption("Exports exclude freight and insurance (FOB) and imports include them (CIF), so deficits look slightly larger.")


def _product_ranking_section(ranked: pd.DataFrame) -> None:
    st.subheader("Which Products Are Hardest to Replace?")
    hardest = ranked.dropna(subset=["share_needed_pct"]).iloc[0]
    st.markdown(
        f"**{hardest['product_name']}**: {hardest['top_supplier_name']} supplies "
        f"{hardest['top_supplier_share_pct']:.0f}% of India's imports. Replacing all of it would take "
        f"{hardest['share_needed_pct']:.0f}% of what the other direct exporters sell to the rest of the world."
    )
    fig = px.bar(
        ranked,
        x="share_needed_pct",
        y="product_name",
        orientation="h",
        text=ranked["share_needed_pct"].map("{:.1f}%".format),
        height=620,
        labels={"share_needed_pct": "Share of other countries' exports needed (%)", "product_name": ""},
        title=f"If India Lost Its Largest Supplier Completely, {hardest['ref_year']}",
        hover_data={"top_supplier_name": True, "top_supplier_share_pct": ":.1f", "share_needed_pct": ":.1f"},
    )
    fig.update_yaxes(categoryorder="array", categoryarray=ranked["product_name"].tolist()[::-1])
    _plot(fig)
    st.dataframe(
        ranked[["product_name", "top_supplier_name", "top_supplier_share_pct", "total_imports_usd", "share_needed_pct"]]
        .assign(total_imports_usd=lambda d: d["total_imports_usd"] / 1e9),
        width="stretch",
        hide_index=True,
        column_config={
            "product_name": "Product",
            "top_supplier_name": "Largest Supplier",
            "top_supplier_share_pct": st.column_config.NumberColumn("Its Share of Imports (%)", format="%.1f"),
            "total_imports_usd": st.column_config.NumberColumn("India's Imports ($B)", format="%.2f"),
            "share_needed_pct": st.column_config.NumberColumn("Share of Others' Exports Needed (%)", format="%.1f"),
        },
    )
    st.caption(
        "A higher bar means fewer other sellers relative to what India buys. Re-export hubs and suppliers linked to the "
        "largest one are left out. The figure is too high where a big exporter has not reported recently, and too low "
        "where other countries depend on the same supplier for ingredients or parts."
    )


def _share_product() -> None:
    """Put the chosen product in the address bar so the link opens on it."""
    st.query_params["product"] = st.session_state["supplier_product_codes"][st.session_state["supplier_product"]]


def _alternative_suppliers_tab(data: dict[str, pd.DataFrame]) -> None:
    alternatives = data["mart_alternative_suppliers"]
    first, second = st.container(), st.container()
    # A visitor who followed a product link sees that product before the ranking
    linked = st.session_state["linked_product"] in set(alternatives["hs4_code"])
    detail, ranking = (first, second) if linked else (second, first)
    with ranking:
        _product_ranking_section(
            rank_products_by_replacement_difficulty(data["mart_product_sourcing_risk"], alternatives)
        )
    with detail:
        _product_detail_section(data)


def _product_detail_section(data: dict[str, pd.DataFrame]) -> None:
    alternatives = data["mart_alternative_suppliers"]
    st.subheader("Who Else Could Supply India?")
    products = sorted(alternatives["product_name"].unique())
    codes = alternatives.drop_duplicates("product_name").set_index("product_name")["hs4_code"].to_dict()
    st.session_state["supplier_product_codes"] = codes
    names = {code: name for name, code in codes.items()}
    default = names.get(st.session_state["linked_product"], "Integrated circuits (chips)")
    c1, c2 = st.columns([2, 1])
    product = c1.selectbox(
        "Product",
        products,
        index=products.index(default) if default in products else 0,
        key="supplier_product",
        on_change=_share_product,
        help="The page address changes with your choice, so you can share a link to one product.",
    )
    cut = c2.slider("Supply Lost From the Top Supplier (%)", 0, 100, 30, step=5)
    rows = alternatives[alternatives["product_name"] == product].sort_values("alternative_rank")
    first = rows.iloc[0]
    lost = first["top_supplier_imports_usd"] * cut / 100

    k1, k2, k3 = st.columns(3)
    k1.metric(f"Largest Supplier, {first['ref_year']}", first["top_supplier_name"])
    k2.metric("Its Share of India's Imports", f"{first['top_supplier_share_pct']:.1f}%")
    k3.metric("Imports to Replace", f"${lost / 1e6:,.0f}M")

    direct_only = st.checkbox("Hide re-export hubs and suppliers linked to the top supplier", value=True)
    if direct_only:
        rows = rows[~rows["is_reexport_hub"] & ~rows["linked_to_top_supplier"]]
    top = rows.head(10)
    fig = px.bar(
        top,
        x=top["spare_exports_usd"] / 1e9,
        y="supplier_name",
        color=top["already_supplies_india"].map({True: "Already sells to India", False: "New supplier"}),
        orientation="h",
        labels={"x": "Exports to countries other than India ($B)", "supplier_name": "", "color": ""},
        title=f"Largest Alternative Exporters: {product}",
    )
    fig.update_yaxes(categoryorder="array", categoryarray=top["supplier_name"].tolist()[::-1])
    _plot(fig)
    # Share of each country's other exports India would need if it replaced the loss alone
    table = top.assign(share_needed_pct=100 * lost / top["spare_exports_usd"].where(top["spare_exports_usd"] > 0))
    st.dataframe(
        table[["supplier_name", "india_imports_usd", "spare_exports_usd", "share_needed_pct", "supplier_ref_year"]].assign(
            india_imports_usd=lambda d: d["india_imports_usd"] / 1e6,
            spare_exports_usd=lambda d: d["spare_exports_usd"] / 1e6,
        ),
        width="stretch",
        hide_index=True,
        column_config={
            "supplier_name": "Country",
            "india_imports_usd": st.column_config.NumberColumn("India Buys Now ($M)", format="%.0f"),
            "spare_exports_usd": st.column_config.NumberColumn("Sells Elsewhere ($M)", format="%.0f"),
            "share_needed_pct": st.column_config.NumberColumn("Share of That Needed (%)", format="%.1f"),
            "supplier_ref_year": st.column_config.NumberColumn("Export Data Year", format="%d"),
        },
    )
    st.caption(
        "This shows scale, not available capacity: these exports already have buyers. Price, quality, contracts and "
        "sanctions are not considered, and a product group can hide very different goods. Each country's "
        "exports come from its latest report, up to two years old. Countries silent for longer, such as Russia, are missing."
    )

    st.divider()
    st.markdown("#### Do India's Figures Match Its Partners'?")
    mirror = data["mart_mirror_reconciliation"]
    mirror = mirror[(mirror["product_name"] == product) & (mirror["ref_year"] == first["ref_year"])]
    mirror = mirror.sort_values("india_reported_cif_usd", ascending=False).head(10)
    st.dataframe(
        mirror[["partner_name", "india_reported_cif_usd", "partner_reported_fob_usd", "cif_fob_ratio", "reconciliation_status"]]
        .assign(
            india_reported_cif_usd=lambda d: d["india_reported_cif_usd"] / 1e6,
            partner_reported_fob_usd=lambda d: d["partner_reported_fob_usd"] / 1e6,
            reconciliation_status=lambda d: d["reconciliation_status"].str.replace("_", " ").str.capitalize(),
        ),
        width="stretch",
        hide_index=True,
        column_config={
            "partner_name": "Partner",
            "india_reported_cif_usd": st.column_config.NumberColumn("India Reports Importing ($M)", format="%.0f"),
            "partner_reported_fob_usd": st.column_config.NumberColumn("Partner Reports Exporting ($M)", format="%.0f"),
            "cif_fob_ratio": st.column_config.NumberColumn("Ratio", format="%.2f"),
            "reconciliation_status": "Result",
        },
    )
    st.caption(
        "A ratio slightly above 1 is normal, because imports include freight. Large gaps are common when goods travel "
        "through a third country: India records where they were made, the exporter records where they were sent."
    )


def _global_trade_tab(data: dict[str, pd.DataFrame]) -> None:
    st.subheader("Global Trade: Compare Countries")
    world = data["mart_global_trade"]
    c1, c2 = st.columns([1, 2])
    sector = c1.selectbox("Goods", ["All goods", "Electronics", "Energy", "Pharmaceuticals"])
    measure = c1.radio("Measure", ["Exports", "Imports"], horizontal=True)
    column = "exports_fob_usd" if measure == "Exports" else "imports_cif_usd"
    rows = world[world["sector_name"] == sector]
    countries = c2.multiselect(
        "Countries (type to search)",
        sorted(rows["country_name"].unique()),
        default=[c for c in ("India", "China", "USA", "Germany", "Viet Nam") if c in set(rows["country_name"])],
    )
    picked = rows[rows["country_name"].isin(countries)].dropna(subset=[column]).sort_values("ref_year")
    if picked.empty:
        st.info("Choose at least one country.")
        return
    fig = px.line(
        picked,
        x="ref_year",
        y=picked[column] / 1e9,
        color="country_name",
        markers=True,
        labels={"ref_year": "Year", "y": f"{measure} ($B)", "country_name": ""},
        title=f"{sector}: {measure} by Country",
    )
    fig.update_xaxes(dtick=1)
    _plot(fig)

    year = st.selectbox("Ranking Year", sorted(rows["ref_year"].unique(), reverse=True), index=1)
    ranking = rows[(rows["ref_year"] == year) & rows["export_rank"].notna()].sort_values("export_rank")
    st.dataframe(
        ranking[["export_rank", "country_name", "exports_fob_usd", "export_share_pct", "imports_cif_usd"]].assign(
            exports_fob_usd=lambda d: d["exports_fob_usd"] / 1e9, imports_cif_usd=lambda d: d["imports_cif_usd"] / 1e9
        ),
        width="stretch",
        hide_index=True,
        column_config={
            "export_rank": st.column_config.NumberColumn("Export Rank", format="%d"),
            "country_name": "Country",
            "exports_fob_usd": st.column_config.NumberColumn("Exports ($B, FOB)", format="%.1f"),
            "export_share_pct": st.column_config.NumberColumn("Share of Reported Exports (%)", format="%.1f"),
            "imports_cif_usd": st.column_config.NumberColumn("Imports ($B, CIF)", format="%.1f"),
        },
    )
    st.caption(
        f"{int(ranking['countries_reporting_exports'].iloc[0])} countries have reported {year}. "
        "Ranks and shares cover only those, and a missing point on the chart means that country has not reported."
    )


def _price_link_section(links: pd.DataFrame) -> None:
    st.markdown("#### Do India's Fuel Import Costs Follow World Prices?")
    fig = px.line(
        links.sort_values("lag_months"),
        x="lag_months",
        y="correlation",
        color="fuel_name",
        markers=True,
        labels={"lag_months": "Months after the price change", "correlation": "Correlation", "fuel_name": ""},
        title="Monthly Price Changes vs Changes in India's Import Cost per Tonne",
    )
    band = float(links["noise_band"].max())
    fig.add_hrect(y0=-band, y1=band, fillcolor="gray", opacity=0.15, line_width=0)
    _plot(fig)
    best = links[links["is_strongest_lag"]].sort_values("correlation").iloc[-1]
    st.caption(
        f"Strongest link: {best['fuel_name']}, {best['lag_months']} month(s) after {best['price_benchmark_key']} moves "
        f"(correlation {best['correlation']:.2f}). Points inside the gray band could be chance, and with 28 points tested "
        "one or two outside it could be too. Correlation does not show cause."
    )


def _revisions_section(revisions: pd.DataFrame) -> None:
    st.markdown("#### Figures the Sources Changed After Publishing")
    if revisions.empty:
        st.info("No source has changed a published figure since tracking began.")
        return
    counts = revisions["source_name"].value_counts()
    source = st.selectbox("Source", counts.index.tolist(), format_func=lambda s: f"{s}: {counts[s]:,} changes")
    rows = revisions[revisions["source_name"] == source]
    # Largest changes first; a change from zero has no percentage, so it goes last
    st.dataframe(
        rows.sort_values("change_pct", key=abs, ascending=False)[
            ["record_key", "previous_value", "revised_value", "change_pct"]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "record_key": "Record",
            "previous_value": st.column_config.NumberColumn("Before", format="%.2f"),
            "revised_value": st.column_config.NumberColumn("After", format="%.2f"),
            "change_pct": st.column_config.NumberColumn("Change (%)", format="%.1f"),
        },
    )
    st.caption("Changes are found by comparing downloads, so tracking starts with this project's first download (Dec 2026).")


def main() -> None:
    try:
        data = _load_all()
    except FileNotFoundError as exc:
        st.error(str(exc))
        st.stop()

    latest = data["mart_data_reliability"].set_index("gold_table_name")["max_date"]
    _hero(latest)

    # Read the link once, so later choices do not move the visitor to another tab
    linked = st.session_state.setdefault("linked_product", st.query_params.get("product"))
    suppliers_tab = "Alternative Suppliers"
    tab_names = [
        "Overview",
        "India's Trade",
        "Products",
        "Supplier Risk",
        suppliers_tab,
        "World Trade",
        "Energy and Hormuz",
        "World Prices",
        "Shipping",
        "Data and Downloads",
    ]
    opens_on_product = linked in set(data["mart_alternative_suppliers"]["hs4_code"])
    tabs = st.tabs(tab_names, default=suppliers_tab if opens_on_product else None)

    # -------------------------------------------------------------------------
    # TAB 1: Executive & India Trade Overview
    # -------------------------------------------------------------------------
    with tabs[0]:
        _overview_tab(data)
    with tabs[2]:
        _products_tab(data)
    with tabs[1]:
        st.subheader("India's Trade by Sector")
        st.caption(
            "Imports include freight and insurance (CIF). Exports do not (FOB). They are shown separately for that reason."
        )
        df_trade = data["mart_india_trade"]
        col1, col2 = st.columns(2)
        flow = col1.selectbox(
            "Trade Flow",
            options=["M", "X"],
            format_func=lambda x: "Imports (CIF)" if x == "M" else "Exports (FOB)",
        )
        sector = col2.selectbox(
            "Sector",
            options=["27", "85", "30"],
            format_func=lambda c: {
                "27": "Energy",
                "85": "Electronics",
                "30": "Pharmaceuticals",
            }[c],
        )

        sub = df_trade[(df_trade["trade_flow_key"] == flow) & (df_trade["hs2_code"] == sector)].sort_values(
            "reporting_month"
        )
        latest = sub.iloc[-1]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Latest Month", f"{latest['reporting_month']:%b %Y}")
        k2.metric(
            f"Latest Monthly Value ({'CIF' if flow == 'M' else 'FOB'})",
            f"${latest['bilateral_trade_value_usd'] / 1e9:,.2f}B",
            f"{latest['yoy_growth_pct']:+.1f}% in a year" if pd.notna(latest["yoy_growth_pct"]) else None,
            delta_color="off",
        )
        k3.metric("Partner Countries", int(latest["active_ranked_partners"]))
        k4.metric("Product Code Version", latest["hs_regime"])

        if sector in ("30", "85"):
            st.caption(
                "Product codes changed in April 2022 and partner recording changed in January 2023. "
                "Compare figures across those dates with care."
            )

        fig = px.line(
            sub,
            x="reporting_month",
            y=sub["bilateral_trade_value_usd"] / 1e9,
            markers=True,
            labels={"reporting_month": "Month", "y": f"Trade Value ($B, {'CIF' if flow == 'M' else 'FOB'})"},
            title=f"{latest['industry_key']}: {'Imports' if flow == 'M' else 'Exports'} by Month",
        )
        fig.add_vline(x="2022-04-01", line_dash="dash", line_color="orange")
        fig.add_vline(x="2023-01-01", line_dash="dot", line_color="red")
        _plot(fig)
        st.caption(
            "Dashed orange line: India switched from HS2017 to HS2022 product codes (Apr 2022). "
            "Dotted red line: partner reporting changed (Jan 2023). Compare across these lines with care."
        )
        _trade_balance_section(data["mart_trade_balance"], sector)

    # -------------------------------------------------------------------------
    # TAB 2: Sourcing Risk & Interactive Shock Simulator
    # -------------------------------------------------------------------------
    with tabs[3]:
        st.subheader("How Much Does India Depend on a Few Suppliers?")
        df_risk = data["mart_sourcing_risk"]
        df_partners = data["top_import_partners_annual"]

        c1, c2, c3 = st.columns(3)
        r_sector = c1.selectbox(
            "Sector",
            options=["85", "27", "30"],
            format_func=lambda c: {"27": "Energy", "85": "Electronics", "30": "Pharmaceuticals"}[c],
        )
        years = sorted(df_risk["ref_year"].unique().tolist())
        r_year = c2.selectbox("Year", options=years, index=years.index(2025) if 2025 in years else len(years) - 1)
        hhi_mode = c3.radio(
            "China and Hong Kong",
            options=["As Reported", "Counted as One"],
            horizontal=True,
        )

        row = df_risk[
            (df_risk["trade_flow_key"] == "M")
            & (df_risk["hs2_code"] == r_sector)
            & (df_risk["ref_year"] == r_year)
        ].iloc[0]

        if bool(row["is_partial_year"]):
            st.warning(f"Partial Year: {r_year} contains only {int(row['months_reported'])} months and is never compared directly against full 12-month totals.")
        if pd.notna(row["regime_comparison_warning_vs_2021"]):
            st.caption(
                "Product codes changed in April 2022 and partner recording changed in January 2023, "
                f"so {r_year} is not fully comparable with 2021."
            )

        hhi_val = row["hhi_as_reported"] if hhi_mode == "As Reported" else row["hhi_china_hk_combined"]
        eff_val = row["effective_number_of_partners"] if hhi_mode == "As Reported" else row["effective_partners_china_hk_combined"]
        top1_val = row["top_1_partner_share_pct"] if hhi_mode == "As Reported" else row["top_1_share_china_hk_combined_pct"]

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total Imports (CIF)", f"${row['total_bilateral_usd'] / 1e9:,.2f}B")
        m2.metric("Concentration Score (HHI)", f"{hhi_val:,.1f}")
        m3.metric("Same as Equal Suppliers", f"{eff_val:.1f}")
        m4.metric("Largest Supplier's Share", f"{top1_val:.1f}%", row["top_1_partner_name"], delta_color="off", delta_arrow="off")
        m5.metric("Country Not Known", f"{row['special_or_nes_share_pct']:.2f}%")

        st.caption(
            "The concentration score runs from 0 to 10,000. One supplier for everything scores 10,000. "
            "It covers a whole sector, not single products. Goods with no known country, and Indian goods coming back, are left out of the shares."
        )

        top_p = df_partners[
            (df_partners["trade_flow_key"] == "M")
            & (df_partners["hs2_code"] == r_sector)
            & (df_partners["ref_year"] == r_year)
            & (df_partners["partner_rank"] <= 10)
        ].sort_values("partner_rank")

        fig_p = px.bar(
            top_p,
            x="partner_share_pct",
            y="partner_country_name",
            orientation="h",
            text=top_p["partner_share_pct"].map(lambda x: f"{x:.1f}%"),
            labels={"partner_share_pct": "Share of imports (%)", "partner_country_name": ""},
            title=f"{row['industry_key']}: Ten Largest Suppliers, {r_year}",
        )
        fig_p.update_layout(yaxis={"categoryorder": "total ascending"})
        _plot(fig_p)

        st.divider()
        st.markdown("#### What If a Supplier Sends Less?")
        s1, s2, s3 = st.columns(3)
        sim_val = s1.number_input(
            "Annual Import Value ($M)",
            min_value=0.0,
            value=round(float(row["total_bilateral_usd"]) / 1e6, 1),
            step=500.0,
        )
        sim_share = s2.slider(
            "Supplier's Share (%)",
            min_value=0.0,
            max_value=100.0,
            value=round(float(top1_val), 1),
        )
        sim_cut = s3.slider(
            "Supply Lost (%)",
            min_value=0.0,
            max_value=100.0,
            value=30.0,
        )
        res = simulate_sourcing_shock(sim_val, sim_share, sim_cut)
        r1, r2 = st.columns(2)
        r1.metric("Imports at Risk", f"${res.exposed_trade_usd_m:,.1f}M")
        r2.metric("Share of All Imports", f"{res.exposed_share_of_total_pct:.2f}%")
        st.caption(res.caveat)

    with tabs[4]:
        _alternative_suppliers_tab(data)
    with tabs[5]:
        _global_trade_tab(data)

    # -------------------------------------------------------------------------
    # TAB 5: Hormuz 2026 Energy Impact (Fuel-Level HS4 LMDI)
    # -------------------------------------------------------------------------
    with tabs[6]:
        st.subheader("Why Did India's Energy Bill Change in 2026?")
        st.info(
            "The bill changes for two reasons: the price per tonne, and how many tonnes India buys. This covers coal, crude oil, "
            "refined fuels and gas, about 97% of India's energy imports. The changes happened during the Hormuz disruption, "
            "but that does not prove it caused them."
        )
        df_hz = data["mart_hormuz_energy_impact"]
        win = st.radio(
            "Comparison Window",
            options=["MAR_AUG_MAIN", "JAN_AUG_SECONDARY"],
            format_func=lambda w: "Mar–Aug 2025 vs Mar–Aug 2026 " if w == "MAR_AUG_MAIN" else "Jan–Aug 2025 vs Jan–Aug 2026 ",
            horizontal=True,
        )
        sub_hz = df_hz[df_hz["window_type"] == win].sort_values("hs_code")

        fig_lmdi = go.Figure()
        fig_lmdi.add_trace(go.Bar(name="Higher prices", marker_color="#D6336C", x=sub_hz["fuel_name"], y=sub_hz["price_effect_usd"] / 1e9))
        fig_lmdi.add_trace(go.Bar(name="Change in quantity", marker_color="#0F9B8E", x=sub_hz["fuel_name"], y=sub_hz["quantity_effect_usd"] / 1e9))
        fig_lmdi.add_trace(
            go.Scatter(
                name="Total change",
                x=sub_hz["fuel_name"],
                y=sub_hz["total_value_change_usd"] / 1e9,
                mode="markers",
                marker={"size": 12, "color": "black", "line": {"width": 2, "color": "white"}},
            )
        )
        fig_lmdi.update_layout(
            barmode="relative",
            title="What Changed the Bill, 2025 to 2026",
            yaxis_title="US$ billions",
        )
        _plot(fig_lmdi)

        usd_cols = {
            "value_2025_usd": "2025 Value ($B)",
            "value_2026_usd": "2026 Value ($B)",
            "total_value_change_usd": "Total Change ($B)",
            "price_effect_usd": "From Prices ($B)",
            "quantity_effect_usd": "From Quantity ($B)",
        }
        table_hz = sub_hz[["fuel_name", *usd_cols, "hhi_2025", "hhi_2026"]].copy()
        table_hz[list(usd_cols)] /= 1e9
        st.dataframe(
            table_hz,
            width="stretch",
            hide_index=True,
            column_config={
                "fuel_name": "Fuel",
                **{c: st.column_config.NumberColumn(label, format="%.2f") for c, label in usd_cols.items()},
                "hhi_2025": st.column_config.NumberColumn("HHI 2025", format="%.0f"),
                "hhi_2026": st.column_config.NumberColumn("HHI 2026", format="%.0f"),
            },
        )

    # -------------------------------------------------------------------------
    # TAB 6: Commodity Intelligence
    # -------------------------------------------------------------------------
    with tabs[7]:
        st.subheader("World Prices of Oil, Gas, Metals, Food and More")
        df_comm = data["mart_commodity_intelligence"]
        benchmarks = sorted(df_comm["price_benchmark_key"].unique().tolist())
        default_idx = benchmarks.index("Crude oil, Brent") if "Crude oil, Brent" in benchmarks else 0
        sel_comm = st.selectbox("Commodity", options=benchmarks, index=default_idx)
        sub_c = df_comm[df_comm["price_benchmark_key"] == sel_comm].sort_values("price_month")

        latest_c = sub_c.dropna(subset=["price_analytical"]).iloc[-1]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Latest Month", f"{latest_c['price_month']:%b %Y}")
        c2.metric(f"Price {latest_c['price_unit']}", f"{latest_c['price_analytical']:,.2f}")
        c3.metric("Change in a Year", f"{latest_c['yoy_change_pct']:+.1f}%" if pd.notna(latest_c["yoy_change_pct"]) else "N/A")
        c4.metric(
            "Typical Monthly Swing",
            f"{latest_c['rolling_12m_return_volatility_pct']:.2f}%" if pd.notna(latest_c["rolling_12m_return_volatility_pct"]) else "N/A",
        )

        fig_c = px.line(
            sub_c,
            x="price_month",
            y=["price_analytical", "rolling_12m_avg_price"],
            labels={"price_month": "Month", "value": f"Price {latest_c['price_unit']}", "variable": ""},
            title=f"{sel_comm}: Price by Month",
        )
        _rename_lines(fig_c, {"price_analytical": "Monthly price", "rolling_12m_avg_price": "12-month average"})
        _plot(fig_c)
        _price_link_section(data["mart_price_import_link"])

    # -------------------------------------------------------------------------
    # TAB 7: Maritime Disruptions
    # -------------------------------------------------------------------------
    with tabs[8]:
        st.subheader("Where Is Shipping Disrupted?")
        st.caption(
            "A disruption means the 30-day average of ships stayed far from normal for at least 14 days. Normal is the 2021 to 2022 "
            "average for that time of year, without the weeks the Ever Given blocked Suez. Ships with trackers off are not counted."
        )
        df_ev = data["mart_maritime_structural_events"]
        st.markdown("#### All Long Disruptions")
        st.dataframe(
            df_ev[
                [
                    "facility_name", "structural_disruption_direction", "event_start_date",
                    "detected_date", "duration_days", "max_depth_pct", "event_status", "recovery_date",
                ]
            ]
            .sort_values(["event_status", "duration_days"], ascending=[True, False])
            .replace({"structural_disruption_direction": DIRECTIONS})
            .assign(event_status=lambda d: d["event_status"].str.capitalize()),
            width="stretch",
            hide_index=True,
            column_config={
                "facility_name": "Chokepoint",
                "structural_disruption_direction": "Direction",
                "event_start_date": st.column_config.DateColumn("Started"),
                "detected_date": st.column_config.DateColumn("Detected"),
                "duration_days": "Days",
                "max_depth_pct": st.column_config.NumberColumn("Largest Change (%)", format="%.1f"),
                "event_status": "Status",
                "recovery_date": st.column_config.DateColumn("Recovered"),
            },
        )

        df_daily = data["mart_maritime_chokepoints_daily"]
        chokes = sorted(df_daily["facility_name"].unique().tolist())
        default_ch = chokes.index("Strait of Hormuz") if "Strait of Hormuz" in chokes else 0
        sel_ch = st.selectbox("Shipping Route", options=chokes, index=default_ch)
        sub_ch = df_daily[df_daily["facility_name"] == sel_ch].sort_values("activity_date")

        fig_m = px.line(
            sub_ch,
            x="activity_date",
            y=["rolling_30d_avg_vessels", "pre_disruption_baseline_avg_vessels"],
            labels={"activity_date": "Date", "value": "Ships a day", "variable": ""},
            title=f"{sel_ch}: Ships a Day",
        )
        _rename_lines(
            fig_m,
            {
                "rolling_30d_avg_vessels": "30-day average",
                "pre_disruption_baseline_avg_vessels": "2021–2022 baseline",
            },
        )
        _plot(fig_m)

    # -------------------------------------------------------------------------
    # TAB 8: Data Reliability & Downloads
    # -------------------------------------------------------------------------
    with tabs[9]:
        st.subheader("Can You Trust the Data?")
        st.caption("New data is published only after every check passes. APPROVED means the dataset passed.")
        st.dataframe(
            data["mart_data_reliability"].drop(columns=["domain_name"]).replace({"gold_table_name": DATASET_NAMES}),
            width="stretch",
            hide_index=True,
            column_config={
                "gold_table_name": "Dataset",
                "gate_status": "Check Result",
                "gold_row_count": st.column_config.NumberColumn("Rows", format="%,d"),
                "distinct_batches": "Downloads",
                "min_date": st.column_config.DateColumn("From"),
                "max_date": st.column_config.DateColumn("To"),
                "revision_count": st.column_config.NumberColumn("Figures Changed Later", format="%,d"),
                "quarantined_row_count": "Rows Set Aside",
            },
        )

        rep_path = REPO_ROOT / "monitoring" / "completeness_report.json"
        if rep_path.exists():
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            gates = pd.DataFrame([{"domain": DOMAIN_NAMES.get(k, k), **v} for k, v in rep.get("domain_gates", {}).items()])
            st.markdown("#### How Much of the Planned Data Is Collected?")
            gates["published"] = gates["total_partitions"] - gates["not_published"]
            gates["collected_pct"] = 100 * gates["verified"] / gates["published"].where(gates["published"] > 0)
            st.dataframe(
                gates[["domain", "collected_pct", "verified", "published"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "domain": "Data",
                    "collected_pct": st.column_config.ProgressColumn("Collected", format="%.0f%%", min_value=0, max_value=100),
                    "verified": "Downloads Checked",
                    "published": "Downloads Available",
                },
            )

        _revisions_section(data["mart_data_revisions"])

        st.markdown("#### Download the Data (CSV)")
        d1, d2, d3, d4 = st.columns(4)
        d4.download_button(
            "Alternative Suppliers",
            data["mart_alternative_suppliers"].to_csv(index=False),
            file_name="tradeatlas_alternative_suppliers.csv",
            mime="text/csv",
        )
        d1.download_button(
            "Supplier Risk",
            data["mart_sourcing_risk"].to_csv(index=False),
            file_name="tradeatlas_sourcing_risk.csv",
            mime="text/csv",
        )
        d2.download_button(
            "Energy Bill",
            data["mart_hormuz_energy_impact"].to_csv(index=False),
            file_name="tradeatlas_hormuz_energy_impact.csv",
            mime="text/csv",
        )
        d3.download_button(
            "Shipping Disruptions",
            data["mart_maritime_structural_events"].to_csv(index=False),
            file_name="tradeatlas_maritime_structural_events.csv",
            mime="text/csv",
        )

    st.divider()
    st.caption(
        "Source: UN Comtrade. "
        "Source: International Monetary Fund, PortWatch, https://portwatch.imf.org. "
        "Source: World Bank Commodity Price Data (The Pink Sheet), "
        "https://www.worldbank.org/en/research/commodity-markets. "
        "TradeAtlas transformed these data into aggregates, shares, indices, baselines and decompositions. "
        "Free, non-commercial project; not affiliated with or endorsed by these organizations."
    )


if __name__ == "__main__":
    main()
