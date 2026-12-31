# TradeAtlas — Power BI 7-Page Report Specification (PBIP / TMDL)

## How to Connect Power BI Desktop Locally
1. Ensure curated Gold Parquet exports are fresh:
   ```powershell
   .\.venv\Scripts\python powerbi\export_for_powerbi.py
   ```
2. Open **Power BI Desktop** → **File → Open report → Browse** → select `powerbi/TradeAtlas.pbip` (or connect directly to `powerbi/data/*.parquet` via **Get Data → Parquet**).
3. Run `python -m powerbi.configure_data_folder` once per clone. It sets the `DataFolder` parameter to that clone's `powerbi/data` (the pipeline also does this).
4. To deploy to **Microsoft Fabric**, push the repository to GitHub/Azure DevOps and connect your Fabric workspace to the `powerbi/` folder via **Workspace Settings → Git Integration**.

---

## Look and Feel

- **Pages**: 1280 × 800, light grey background, white rounded cards.
- **Every page** starts with a navy title band (a plain question or topic, plus the source) and a row of page buttons.
- **Theme**: `powerbi/TradeAtlas.Report/StaticResources/RegisteredResources/TradeAtlas_theme.json`. Series colours, in fixed order: blue `#1F5FBF`, orange `#E07A1F`, green `#12876F`, purple `#8A4FBF`. The four pass a colour-blindness check.
- **Tables** use readable column names. Large US dollar totals are shown in billions.
- Change visuals in `powerbi/generate_pbir_visuals.py`, then run `python -m powerbi.generate_pbir_visuals`.

## Seven Report Pages & Visual Blueprint

### Page 1 — Executive Overview
- **KPI Cards**: `Total Imports` (CIF), `Total Exports` (FOB), `Trade Balance` (explicitly labelled FOB − CIF), `Last Reported Month`, `Active Partner Count`.
- **Visuals**:
  - Dual-panel monthly trend (Imports CIF vs. Exports FOB — kept separate, never unlabelled sum).
  - Industry breakdown bar chart (`dim_industry`: Energy HS 27, Electronics HS 85, Pharmaceuticals HS 30).
  - Regime callout banner noting `2022-04` (`HS2017 → HS2022`) and `2023-01` (`PRE_2023 → POST_2023`).

### Page 2 — India Trade Intelligence
- **KPI Cards**: `Import YoY %`, `Export YoY %`, `Import MoM %` (all for the latest month selected), `Last Reported Month`.
- **Slicers**: year, sector.
- **Visuals**:
  - Monthly sector trend with `classification_break` and `partner_basis_break` highlight markers.
  - Top 10 trading partners matrix (`dim_country`, with `490` displayed as `"Taiwan (reported as Other Asia, nes)"`).
  - Trade flow slicer (`Import CIF` / `Export FOB`) and year slicer (flagging `2026` as `is_partial_year = TRUE`).

### Page 3 — Supply Chain Risk (Chapter-Level HS2)
- **KPI Cards**: `HHI` (As Reported), `HHI (China + HK Combined)`, `Top 3 Partner Share`, `Ranked Partners` (one sector; imports in the latest full year).
- **Slicer**: sector, starting on Electronics.
- **Visuals**:
  - Concentration comparison table (`mart_sourcing_risk`) showing **2021 vs. 2025** with a title warning that 2022 onward is not directly comparable with 2021, and explicit `CHAPTER_LEVEL_HS2_NOT_PRODUCT_LEVEL` subtitle.
  - Separate callout for excluded `SPECIAL_OR_NES` (`899`) and `SELF` (`699`) shares over `TOTAL_BILATERAL_USD`.

### Page 4 — Commodity & Hormuz Energy Intelligence
- **KPI Cards**: `Commodity Price Change`, `Rolling Volatility` (both for one benchmark), `Trade Unit Value` (HS4 Energy).
- **Slicer**: commodity benchmark, starting on Brent.
- **Visuals**:
  - World Bank `price_analytical` vs. 12-month rolling average line chart (`fct_commodity_price`).
  - **Hormuz 2026 Fuel-Level LMDI Waterfall** (`mart_hormuz_energy_impact`: `MAR_AUG_MAIN` showing `Price Effect + Quantity Effect = Net Value Change` for HS `2701`, `2709`, `2710`, `2711`, with `OBSERVED_ASSOCIATION_NOT_CAUSATION` footnote).

### Page 5 — Maritime Activity & Chokepoint Disruptions
- **KPI Cards**: largest change during the running disruption at Hormuz, Bab el-Mandeb, Suez and the Cape of Good Hope.
- **Visuals**:
  - Sustained Structural Chokepoint Events table (`mart_maritime_structural_events`: **Strait of Hormuz**, **Bab el-Mandeb**, **Suez Canal**, **Cape of Good Hope** — showing backdated `event_start_date`, `detected_date`, `duration_days`, `max_depth_pct`, and `ONGOING` status).
  - Average daily vessel transits by month at the same four chokepoints.
  - Explicit AIS dark-ship undercounting footnote.

### Page 6 — Engineering Operations & Data Reliability
- **KPI Cards**: `Trade Coverage %`, `Revision Count`, `Test Pass Rate`, `Pipeline Success Rate` (both measured from recorded runs in `ops_status`), `Dataset Freshness`.
- **Visuals**:
  - `mart_data_reliability` table across approved domains (`trade_hs2`, `trade_hs4_energy`, `trade_annual`, `commodity`, `maritime`).
  - Rows by dataset, and published values that sources later changed.

### Page 7 — Alternative Suppliers (Product-Level HS4)
- **Slicers**: product, starting on chips, and the share of supply lost from India's largest supplier (0-100%, starting on 30%).
- **KPI Cards**: `Top Supplier`, `Top Supplier Share %`, `Imports to Replace`, `Share of Other Exports Needed`.
- **Visuals**: other exporters ranked by what they sell outside India, and a table with the year of each country's data. Re-export hubs and suppliers linked to the largest one are filtered out of both.
- **Limits**: shows scale, not free capacity. Price, quality, contracts and sanctions are not considered.
