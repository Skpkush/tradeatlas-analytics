# TradeAtlas — Technical Case Study

## Executive Summary
**TradeAtlas** is an end-to-end, revision-aware global trade and supply chain intelligence platform built on Python, DuckDB/Parquet (portable to Databricks Delta Lake), dbt Core, Power BI (PBIP/TMDL), and Streamlit. It integrates **UN Comtrade**, **World Bank Commodity Markets**, **IMF PortWatch**, and **UNSD HS Correspondence** into a verified Medallion warehouse guarded by **246 dbt build/test checks** and **20 automated Python unit & disaster-recovery tests**.

## Key Analytical Discoveries (Grounded in Verified Gold Marts)
1. **Strait of Hormuz 2026 Disruption & India Fuel-Level Price vs. Quantity Split**:
   - IMF PortWatch detects an ongoing structural collapse in Strait of Hormuz vessel transits (`event_start_date = 2025-11-21`, `detected_date = 2025-12-12`, max depth **`-97.2%`**, `ONGOING`), with daily tankers dropping from `48–58/day` (Mar–Aug 2025) to `0.9–5.4/day` (Mar–Aug 2026).
   - Across India's four core HS4 energy fuels (`2701`, `2709`, `2710`, `2711` — `97.17%` of Ch. 27, `100%` customs net-weight coverage in Mar–Aug 2025 & 2026), exact additive **LMDI decomposition** shows Crude Oil (`HS 2709`) imports rose **+\$9.44B (+12.5%)** = **+\$25.25B price effect** (`\$535.6 → \$733.6/t`) + **-\$15.81B quantity effect** (physical tonnage fell across all four fuels while Crude HHI jumped `1,791 → 2,414`).
2. **Red Sea / Cape of Good Hope Structural Rerouting**:
   - Using a smooth circular day-of-year 2021–2022 baseline (excluding the Ever Given blockage & backlog `2021-03-23`–`2021-04-10`) and a 28-day recovery threshold, Cape of Good Hope (`+135.0%` surge, `1,099` days), Bab el-Mandeb (`-61.0%`, `1,085` days), and Suez Canal (`-47.0%`, `1,061` days) all register as continuous `ONGOING` structural events with zero month-boundary recovery artifacts.
3. **India Electronics Concentration Sensitivity & Reporting-Basis Governance**:
   - As-reported Chapter 85 HHI appears to jump from `2,511.4` (2021) → `3,421.6` (2025), but **combining China + Hong Kong reverses the trend** (`3,915.7 → 3,493.4`) as **Taiwan (`490`, reported as Other Asia, nes)** grew to India's `#2` supplier (`9.10%` in 2025, `12.57%` by `2026-07`). UN Comtrade `getDa` confirms `isExtendedPartner2Code` switched `False → True` in `2023-01` alongside abrupt drops in Hong Kong and Singapore; `hs_regime` and `partner_basis_regime` warnings guard every cross-regime comparison.
4. **World Bank Precision-Rounding Forensics**:
   - Auditing 38,190 raw hash diffs between the 2025-12 and 2026-12 Pink Sheet workbooks proved the upstream 2026 XLSX rounded stored cell values (`1.63000011444 → 1.6`). A precision-inferred Silver rule separates **38,162 `PRECISION_ROUNDING`** diffs from **14 true `REVISION`** and **14 `NULL_TO_VALUE`** rows, restoring higher precision in `price_analytical` for volatility and return analytics while preserving the official latest price.

## Verified Resume Bullets
- Engineered an automated, revision-aware multi-source data pipeline (Python, DuckDB/Parquet, dbt Core, GitHub Actions) processing **330,000+ immutable Bronze observations** across UN Comtrade, World Bank Commodity Markets, IMF PortWatch, and UNSD HS2017–HS2022 correspondence tables with 6-state coverage governance and per-domain Gold gates.
- Designed a portable ANSI SQL Medallion warehouse (**46 dbt models**, **199 automated dbt quality tests**, **20 pytest unit & disaster-recovery simulations**) featuring LMDI fuel-level price/quantity decomposition, smooth day-of-year maritime structural disruption detection, and China+Hong Kong HHI sensitivity analysis.
- Delivered a 6-tab public Streamlit analytical explorer (with an interactive Import Sourcing Shock Simulator) and a version-controlled Power BI PBIP/TMDL semantic model (**21 DAX measures**), automated end-to-end via a single-command refresh pipeline.
