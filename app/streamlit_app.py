"""TradeAtlas — Global Trade & Supply Chain Intelligence (Public Streamlit Explorer)."""

from __future__ import annotations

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

from app.analytics import load_gold_table, simulate_sourcing_shock  # noqa: E402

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
    ]
    return {n: load_gold_table(n) for n in names}


def _rename_lines(fig: go.Figure, names: dict[str, str]) -> None:
    """Show readable legend and hover names instead of column names."""
    fig.for_each_trace(
        lambda t: t.update(name=names[t.name], hovertemplate=t.hovertemplate.replace(t.name, names[t.name]))
    )


def main() -> None:
    st.title("🌐 TradeAtlas — Global Trade & Supply Chain Intelligence")
    st.caption(
        "Curated Gold-layer analytical explorer for India Merchandise Trade (HS2 & Energy HS4), "
        "World Bank Commodity Benchmarks, and IMF PortWatch Maritime Chokepoints."
    )

    try:
        data = _load_all()
    except FileNotFoundError as exc:
        st.error(str(exc))
        st.stop()

    latest = data["mart_data_reliability"].set_index("gold_table_name")["max_date"]
    st.caption(
        f"Data through: trade {latest['fct_bilateral_trade']:%b %Y} · "
        f"commodity prices {latest['fct_commodity_price']:%b %Y} · "
        f"chokepoints {latest['fct_chokepoint_activity']:%d %b %Y}"
    )

    tabs = st.tabs(
        [
            "1. India Trade Overview",
            "2. Sourcing Risk & Shock Simulator",
            "3. Hormuz 2026 Energy Impact",
            "4. Commodity Intelligence",
            "5. Maritime Disruptions",
            "6. Data Reliability & Exports",
        ]
    )

    # -------------------------------------------------------------------------
    # TAB 1: Executive & India Trade Overview
    # -------------------------------------------------------------------------
    with tabs[0]:
        st.subheader("India Merchandise Trade by Sector (Chapter-Level HS2)")
        st.info(
            "**Valuation Basis Note**: Imports are valued on a **CIF** basis and Exports on an **FOB** basis. "
            "Flows are displayed separately and never summed without explicit valuation labels."
        )
        df_trade = data["mart_india_trade"]
        col1, col2 = st.columns(2)
        flow = col1.selectbox(
            "Trade Flow",
            options=["M", "X"],
            format_func=lambda x: "Imports (CIF)" if x == "M" else "Exports (FOB)",
        )
        sector = col2.selectbox(
            "Sector (HS2 Chapter)",
            options=["27", "85", "30"],
            format_func=lambda c: {
                "27": "HS 27 — Energy",
                "85": "HS 85 — Electronics",
                "30": "HS 30 — Pharmaceuticals",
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
            f"{latest['yoy_growth_pct']:+.1f}% YoY" if pd.notna(latest["yoy_growth_pct"]) else None,
        )
        k3.metric("Active Ranked Partners", int(latest["active_ranked_partners"]))
        k4.metric("Product Code Version", latest["hs_regime"])

        if sector in ("30", "85"):
            st.warning(
                "Regime Notice: India transitioned from HS2017 (H5) to HS2022 (H6) in **2022-04** "
                "and enabled `isExtendedPartner2Code` in **2023-01**. YoY comparisons crossing these "
                "dates carry `classification_break` / `partner_basis_break` flags."
            )

        fig = px.line(
            sub,
            x="reporting_month",
            y=sub["bilateral_trade_value_usd"] / 1e9,
            markers=True,
            labels={"reporting_month": "Month", "y": f"Trade Value ($B, {'CIF' if flow == 'M' else 'FOB'})"},
            title=f"India Monthly {latest['industry_key']} ({'Imports CIF' if flow == 'M' else 'Exports FOB'})",
        )
        fig.add_vline(x="2022-04-01", line_dash="dash", line_color="orange")
        fig.add_vline(x="2023-01-01", line_dash="dot", line_color="red")
        st.plotly_chart(fig, width="stretch")
        st.caption(
            "Dashed orange line: India switched from HS2017 to HS2022 product codes (Apr 2022). "
            "Dotted red line: partner reporting changed (Jan 2023). Compare across these lines with care."
        )

    # -------------------------------------------------------------------------
    # TAB 2: Sourcing Risk & Interactive Shock Simulator
    # -------------------------------------------------------------------------
    with tabs[1]:
        st.subheader("Sourcing Concentration Risk (Chapter-Level HS2 — Not Product-Level)")
        df_risk = data["mart_sourcing_risk"]
        df_partners = data["top_import_partners_annual"]

        c1, c2, c3 = st.columns(3)
        r_sector = c1.selectbox(
            "Risk Sector",
            options=["85", "27", "30"],
            format_func=lambda c: {"27": "HS 27 — Energy", "85": "HS 85 — Electronics", "30": "HS 30 — Pharmaceuticals"}[c],
        )
        years = sorted(df_risk["ref_year"].unique().tolist())
        r_year = c2.selectbox("Year", options=years, index=years.index(2025) if 2025 in years else len(years) - 1)
        hhi_mode = c3.radio(
            "HHI Sensitivity Mode",
            options=["As Reported", "China + Hong Kong Combined"],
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
            st.info(str(row["regime_comparison_warning_vs_2021"]))

        hhi_val = row["hhi_as_reported"] if hhi_mode == "As Reported" else row["hhi_china_hk_combined"]
        eff_val = row["effective_number_of_partners"] if hhi_mode == "As Reported" else row["effective_partners_china_hk_combined"]
        top1_val = row["top_1_partner_share_pct"] if hhi_mode == "As Reported" else row["top_1_share_china_hk_combined_pct"]

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total Imports (CIF)", f"${row['total_bilateral_usd'] / 1e9:,.2f}B")
        m2.metric("HHI (0–10,000)", f"{hhi_val:,.1f}")
        m3.metric("Effective Partners", f"{eff_val:.2f}")
        m4.metric("Top 1 Share", f"{top1_val:.1f}%", row["top_1_partner_name"])
        m5.metric("Excluded (`899` / `SELF`)", f"{row['special_or_nes_share_pct']:.2f}% / {row['self_share_pct']:.2f}%")

        st.caption(
            "Ranked denominator: `COUNTRY` + `TAIWAN_PROXY` (`490`, displayed as Taiwan). "
            "Excluded `SPECIAL_OR_NES` (`899`) and `SELF` (`699`) shown separately over total bilateral imports."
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
            labels={"partner_share_pct": "Share of Ranked Imports (%)", "partner_country_name": "Partner"},
            title=f"Top 10 Import Partners — {row['industry_key']} ({r_year}, CIF)",
        )
        fig_p.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(fig_p, width="stretch")

        st.divider()
        st.markdown("#### Interactive Import Sourcing Shock Simulator")
        s1, s2, s3 = st.columns(3)
        sim_val = s1.number_input(
            "Annual Import Value ($M)",
            min_value=0.0,
            value=round(float(row["total_bilateral_usd"]) / 1e6, 1),
            step=500.0,
        )
        sim_share = s2.slider(
            "Target Partner Share (%)",
            min_value=0.0,
            max_value=100.0,
            value=round(float(top1_val), 1),
        )
        sim_cut = s3.slider(
            "Hypothetical Supply Reduction (%)",
            min_value=0.0,
            max_value=100.0,
            value=30.0,
        )
        res = simulate_sourcing_shock(sim_val, sim_share, sim_cut)
        r1, r2 = st.columns(2)
        r1.metric("Potential Gross Exposed Trade Value", f"${res.exposed_trade_usd_m:,.1f}M")
        r2.metric("Gross Percentage Exposure", f"{res.exposed_share_of_total_pct:.2f}%")
        st.caption(res.caveat)

    # -------------------------------------------------------------------------
    # TAB 3: Hormuz 2026 Energy Impact (Fuel-Level HS4 LMDI)
    # -------------------------------------------------------------------------
    with tabs[2]:
        st.subheader("Hormuz 2026 Energy Impact — Fuel-Level Price vs. Quantity Decomposition (HS4)")
        st.info(
            "**Methodological Note**: Covers HS `2701` (Coal), `2709` (Crude Oil), `2710` (Refined Oil), and `2711` (LNG/Gas) "
            "— **97.17%** of India's Chapter 27 imports, with **100% customs net-weight coverage** in both windows. "
            "Exact additive LMDI decomposition splits customs value change into Price Effect + Quantity Effect. "
            "**Observed association only — not causation.**"
        )
        df_hz = data["mart_hormuz_energy_impact"]
        win = st.radio(
            "Comparison Window",
            options=["MAR_AUG_MAIN", "JAN_AUG_SECONDARY"],
            format_func=lambda w: "Mar–Aug 2025 vs Mar–Aug 2026 (Main)" if w == "MAR_AUG_MAIN" else "Jan–Aug 2025 vs Jan–Aug 2026 (Secondary)",
            horizontal=True,
        )
        sub_hz = df_hz[df_hz["window_type"] == win].sort_values("hs_code")

        fig_lmdi = go.Figure()
        fig_lmdi.add_trace(go.Bar(name="Price Effect ($B)", x=sub_hz["fuel_name"], y=sub_hz["price_effect_usd"] / 1e9))
        fig_lmdi.add_trace(go.Bar(name="Quantity Effect ($B)", x=sub_hz["fuel_name"], y=sub_hz["quantity_effect_usd"] / 1e9))
        fig_lmdi.add_trace(
            go.Scatter(
                name="Net Value Change ($B)",
                x=sub_hz["fuel_name"],
                y=sub_hz["total_value_change_usd"] / 1e9,
                mode="markers",
                marker={"size": 12, "color": "black", "line": {"width": 2, "color": "white"}},
            )
        )
        fig_lmdi.update_layout(
            barmode="relative",
            title="Change in Import Value, 2025 to 2026: Price Effect + Quantity Effect = Net Change",
            yaxis_title="USD Billions (CIF)",
        )
        st.plotly_chart(fig_lmdi, width="stretch")

        usd_cols = {
            "value_2025_usd": "2025 Value ($B)",
            "value_2026_usd": "2026 Value ($B)",
            "total_value_change_usd": "Net Change ($B)",
            "price_effect_usd": "Price Effect ($B)",
            "quantity_effect_usd": "Quantity Effect ($B)",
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
    # TAB 4: Commodity Intelligence
    # -------------------------------------------------------------------------
    with tabs[3]:
        st.subheader("World Bank Commodity Price Intelligence (`price_analytical`)")
        df_comm = data["mart_commodity_intelligence"]
        benchmarks = sorted(df_comm["price_benchmark_key"].unique().tolist())
        default_idx = benchmarks.index("Crude oil, Brent") if "Crude oil, Brent" in benchmarks else 0
        sel_comm = st.selectbox("Commodity Benchmark", options=benchmarks, index=default_idx)
        sub_c = df_comm[df_comm["price_benchmark_key"] == sel_comm].sort_values("price_month")

        latest_c = sub_c.dropna(subset=["price_analytical"]).iloc[-1]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Latest Month", f"{latest_c['price_month']:%b %Y}")
        c2.metric(f"Price {latest_c['price_unit']}", f"{latest_c['price_analytical']:,.2f}")
        c3.metric("YoY Change", f"{latest_c['yoy_change_pct']:+.1f}%" if pd.notna(latest_c["yoy_change_pct"]) else "N/A")
        c4.metric(
            "12m Return Volatility",
            f"{latest_c['rolling_12m_return_volatility_pct']:.2f}%" if pd.notna(latest_c["rolling_12m_return_volatility_pct"]) else "N/A",
        )

        fig_c = px.line(
            sub_c,
            x="price_month",
            y=["price_analytical", "rolling_12m_avg_price"],
            labels={"price_month": "Month", "value": f"Price {latest_c['price_unit']}", "variable": ""},
            title=f"{sel_comm} — Monthly Analytical Price vs 12-Month Rolling Average",
        )
        _rename_lines(fig_c, {"price_analytical": "Monthly price", "rolling_12m_avg_price": "12-month average"})
        st.plotly_chart(fig_c, width="stretch")

    # -------------------------------------------------------------------------
    # TAB 5: Maritime Disruptions
    # -------------------------------------------------------------------------
    with tabs[4]:
        st.subheader("IMF PortWatch — Structural Maritime Disruptions & Acute Shocks")
        st.caption(
            "Structural disruptions compare 30-day rolling transits against a smooth circular day-of-year "
            "2021–2022 baseline (Ever Given 2021-03-23..2021-04-10 excluded; 28-day recovery rule). "
            "AIS-based counts undercount ships operating with AIS transponders switched off."
        )
        df_ev = data["mart_maritime_structural_events"]
        st.markdown("#### Sustained Structural Chokepoint Events (`>= 14` days)")
        st.dataframe(
            df_ev[
                [
                    "facility_name", "structural_disruption_direction", "event_start_date",
                    "detected_date", "duration_days", "max_depth_pct", "event_status", "recovery_date",
                ]
            ].sort_values(["event_status", "duration_days"], ascending=[True, False]),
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
        sel_ch = st.selectbox("Inspect Chokepoint Timeline", options=chokes, index=default_ch)
        sub_ch = df_daily[df_daily["facility_name"] == sel_ch].sort_values("activity_date")

        fig_m = px.line(
            sub_ch,
            x="activity_date",
            y=["rolling_30d_avg_vessels", "pre_disruption_baseline_avg_vessels"],
            labels={"activity_date": "Date", "value": "Daily Vessel Transits", "variable": ""},
            title=f"{sel_ch} — 30-Day Rolling Transits vs Smooth 2021–2022 DOY Baseline",
        )
        _rename_lines(
            fig_m,
            {
                "rolling_30d_avg_vessels": "30-day average",
                "pre_disruption_baseline_avg_vessels": "2021–2022 baseline",
            },
        )
        st.plotly_chart(fig_m, width="stretch")

    # -------------------------------------------------------------------------
    # TAB 6: Data Reliability & Downloads
    # -------------------------------------------------------------------------
    with tabs[5]:
        st.subheader("Data Reliability, Domain Gates & Analytical Downloads")
        st.dataframe(data["mart_data_reliability"], width="stretch", hide_index=True)

        rep_path = REPO_ROOT / "monitoring" / "completeness_report.json"
        if rep_path.exists():
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            gates_df = pd.DataFrame(
                [{"domain": k, **v} for k, v in rep.get("domain_gates", {}).items()]
            )
            st.markdown("#### Per-Domain Gold Modelling Gates")
            st.dataframe(gates_df, width="stretch", hide_index=True)

        st.markdown("#### Download Curated Analytical Summaries (CSV)")
        d1, d2, d3 = st.columns(3)
        d1.download_button(
            "Download Sourcing Risk (CSV)",
            data["mart_sourcing_risk"].to_csv(index=False),
            file_name="tradeatlas_sourcing_risk.csv",
            mime="text/csv",
        )
        d2.download_button(
            "Download Hormuz Energy Impact (CSV)",
            data["mart_hormuz_energy_impact"].to_csv(index=False),
            file_name="tradeatlas_hormuz_energy_impact.csv",
            mime="text/csv",
        )
        d3.download_button(
            "Download Maritime Structural Events (CSV)",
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
