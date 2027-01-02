# TradeAtlas — Analytical Findings & Publishability Register

Every finding below is grounded directly in the TradeAtlas DuckDB Gold warehouse (`data/warehouse/tradeatlas.duckdb`), with exact numbers, reproducible SQL queries, methodological caveats, and an explicit publishability status (`PUBLISHABLE` or `NOT_PUBLISHABLE`).

---

## Finding 1 — Strait of Hormuz 2026 Structural Disruption & India Fuel-Level Price vs. Quantity Decomposition
- **Status**: **`PUBLISHABLE`**
- **Claim**: Between March and August 2026 (`MAR_AUG_MAIN`), Strait of Hormuz AIS-tracked vessel transits suffered a sustained structural collapse (backdated start `2025-11-21`, detected `2025-12-12`, max depth `-97.2%`, `ONGOING`), with average daily tankers falling from `48–58/day` (Mar–Aug 2025) to `0.9–5.4/day` (Mar–Aug 2026). Over the same Mar–Aug window, India's import bill across the four core HS4 energy fuels (`2701` Coal, `2709` Crude Oil, `2710` Refined Petroleum, `2711` Petroleum Gases/LNG — covering `97.17%` of Chapter 27) rose **+\$13.00B**, driven **more than 100% by higher customs unit values (price effect)** while **physical import quantities fell across all four fuels**.
- **Exact Numbers (`MAR_AUG_MAIN`: Mar–Aug 2025 vs. Mar–Aug 2026, CIF, 100% net-weight coverage)**:
  - **Crude Petroleum (`HS 2709`)**: `\$75.65B → \$85.09B` (`+\$9.44B`, `+12.5%`) = **`+\$25.25B` price effect** (`\$535.6 → \$733.6/t`) + **`-\$15.81B` quantity effect**; HHI rose `1,791 → 2,414`.
  - **Coal (`HS 2701`)**: `\$13.83B → \$15.76B` (`+\$1.93B`, `+14.0%`) = **`+\$2.75B` price effect** + **`-\$0.82B` quantity effect**.
  - **Petroleum Gases / LNG (`HS 2711`)**: `\$13.73B → \$15.36B` (`+\$1.63B`, `+11.9%`) = **`+\$2.89B` price effect** + **`-\$1.26B` quantity effect**.
  - **Refined Petroleum (`HS 2710`)**: `\$5.86B → \$5.86B` (`\$0.00B`) = **`+\$2.14B` price effect** + **`-\$2.14B` quantity effect**.
- **Reproducible Query**:
  ```sql
  SELECT window_type, hs_code, fuel_name,
         ROUND(value_2025_usd/1e9, 2) AS v25_bn, ROUND(value_2026_usd/1e9, 2) AS v26_bn,
         ROUND(total_value_change_usd/1e9, 2) AS dv_bn,
         ROUND(price_effect_usd/1e9, 2) AS price_eff_bn,
         ROUND(quantity_effect_usd/1e9, 2) AS qty_eff_bn,
         ROUND(weight_coverage_2025_pct, 1) AS cov25, ROUND(weight_coverage_2026_pct, 1) AS cov26
  FROM main_gold.mart_hormuz_energy_impact
  ORDER BY window_type DESC, hs_code;
  ```
- **Caveats**:
  1. Describes **observed temporal association only**, not causal attribution.
  2. AIS-based maritime counts undercount ships operating with AIS transponders switched off (dark ships).
  3. Customs unit values (`USD/ton`) reflect product-grade mix as well as market prices, and `1.13%–5.68%` of HS4 energy value carries UN Comtrade `is_net_wgt_estimated = true`.

---

## Finding 2 — Red Sea / Bab el-Mandeb, Suez Canal & Cape of Good Hope Structural Rerouting (Late 2023 – Present)
- **Status**: **`PUBLISHABLE`**
- **Claim**: Using a smooth circular day-of-year pre-disruption baseline (`2021–2022`, excluding the Ever Given blockage & backlog `2021-03-23`–`2021-04-10`) and a 28-consecutive-day recovery requirement, IMF PortWatch records continuous, still-`ONGOING` structural maritime shifts across the Red Sea corridor and Cape of Good Hope since late 2023 / early 2024.
- **Exact Numbers**:
  - **Cape of Good Hope (`STRUCTURAL_REROUTING_SURGE`)**: started `2023-12-18` (detected `2024-01-08`), `1,106` days, max surge `+135.0%`, `ONGOING`.
  - **Bab el-Mandeb Strait (`STRUCTURAL_DROP`)**: started `2024-01-01` (detected `2024-01-23`), `1,092` days, max depth `-61.0%`, `ONGOING`.
  - **Suez Canal (`STRUCTURAL_DROP`)**: started `2024-01-25` (detected `2024-02-11`), `1,068` days, max depth `-47.0%`, `ONGOING`.
- **Reproducible Query**:
  ```sql
  SELECT facility_name, structural_disruption_direction, event_start_date, detected_date,
         duration_days, ROUND(max_depth_pct, 1) AS max_depth_pct, event_status, recovery_date
  FROM main_gold.mart_maritime_structural_events
  WHERE facility_name IN ('Strait of Hormuz', 'Bab el-Mandeb Strait', 'Suez Canal', 'Cape of Good Hope')
  ORDER BY facility_name, event_start_date;
  ```
- **Caveats**: AIS-based counts undercount vessels with AIS transponders switched off. PortWatch maritime activity is distinct from customs merchandise trade (which also includes air, land, and pipeline transport).

---

## Finding 3 — India Energy (Chapter 27) Import Concentration Shift (2021 vs. 2025)
- **Status**: **`PUBLISHABLE`** (with `partner_basis_regime` warning)
- **Claim**: India's Chapter 27 (Energy) import concentration increased materially between 2021 and 2025 as the Russian Federation rose to `#1` (`\$53.84B`, `25.75%` of ranked partners in 2025), while Iraq fell from `#1` (`15.52%`) to `#2` (`12.90%`).
- **Exact Numbers (`COUNTRY` + `TAIWAN_PROXY` denominator, CIF)**:
  - **2021** (`HS2017`, `PRE_2023`): Total `\$170.13B`, HHI **`794.8`** (`12.58` effective partners), Top-3 share `39.82%`.
  - **2025** (`HS2022`, `POST_2023`): Total `\$209.10B`, HHI **`1,213.3`** (`8.24` effective partners), Top-3 share `49.87%`.
- **Reproducible Query**:
  ```sql
  SELECT ref_year, hs_regime, partner_basis_regime, ROUND(total_bilateral_usd/1e9, 2) AS total_bn,
         ROUND(hhi_as_reported, 1) AS hhi, ROUND(effective_number_of_partners, 2) AS eff_partners,
         top_1_partner_name, ROUND(top_1_partner_share_pct, 2) AS top1_pct, regime_comparison_warning_vs_2021
  FROM main_gold.mart_sourcing_risk
  WHERE reporter_country_key = 699 AND trade_flow_key = 'M' AND hs2_code = '27' AND ref_year IN (2021, 2025);
  ```
- **Caveats**: Chapter-level (`HS2`) concentration, not product-level. Crosses `partner_basis_regime` (`PRE_2023 → POST_2023`), though Singapore's 2023-01 drop in Ch. 27 (`\$409.6M → \$52.5M`) was small relative to Russia's multi-billion-dollar crude surge. Chapter 27 has `0` non-1:1 mappings across HS2017–HS2022.

---

## Finding 4 — India Electronics (Chapter 85) Concentration: As-Reported Jump vs. China+HK Combined Decline
- **Status**: **`NOT_PUBLISHABLE`** as an unqualified "concentration surged from 2021 to 2025" headline; **`PUBLISHABLE`** only as a methodological/sensitivity finding with regime warnings.
- **Claim**: As-reported Chapter 85 import HHI appears to rise from `2,511.4` (2021) to `3,421.6` (2025), but **combining China (`156`) + Hong Kong SAR (`344`) reverses the direction**: combined HHI actually **fell** from **`3,915.7` (2021) to `3,493.4` (2025)** as China+HK combined share declined (`61.61% → 57.41%`) and **Taiwan (`490`, reported as Other Asia, nes)** rose to `#2` (`\$9.13B`, `9.10%` in 2025; `12.57%` by `2026-07`).
- **Exact Numbers**:
  - Abrupt `2023-01` level shift: Hong Kong Ch. 85 share dropped from `8.2%` (`2022-12`) to `0.8%` (`2023-01`); Singapore dropped `5.6% → 1.4%`; China jumped `39.6% → 57.4%`; UN Comtrade `getDa.isExtendedPartner2Code` flipped `False → True` in `2023-01` (`totalRecords: 260,271 → 641,790`).
- **Reproducible Query**:
  ```sql
  SELECT ref_year, hs_regime, partner_basis_regime,
         ROUND(hhi_as_reported, 1) AS hhi_rep, ROUND(hhi_china_hk_combined, 1) AS hhi_cnhk,
         regime_comparison_warning_vs_2021
  FROM main_gold.mart_sourcing_risk
  WHERE reporter_country_key = 699 AND trade_flow_key = 'M' AND hs2_code = '85' AND ref_year IN (2021, 2025);
  ```
- **Caveats**:
  1. Crosses **both** `hs_regime` (`HS2017 → HS2022`, with `10,115` non-1:1 Ch. 85 mappings) **and** `partner_basis_regime` (`PRE_2023 → POST_2023`).
  2. Direct proof of consignment-via-Hong-Kong via `partner2` is **unavailable**: querying UN Comtrade public preview for `partner=156 (China)` with `partner2Code=344,702,156,0` in `2022-12`, `2023-01`, and `2023-02` returned only `partner2=0`.

---

## Finding 5 — Product-Level Dependence on China: Batteries Up, Chips Down (2023 vs. 2025)
- **Status**: **`PUBLISHABLE`** for 2023 to 2025 only
- **Claim**: Between 2023 and 2025, the China + Hong Kong share of India's battery imports (`HS 8507`) rose from `81.7%` to `87.4%`, while its share of integrated circuit imports (`HS 8542`) fell from `53.0%` to `41.6%`, even as chip imports grew from `$19.2B` to `$28.6B`.
- **Reproducible Query**:
  ```sql
  SELECT ref_year, product_name, partner_basis_regime, ROUND(total_imports_usd/1e9, 1) AS imports_bn,
         ROUND(china_hk_share_pct, 1) AS china_hk_pct, top_supplier_name, ROUND(top_supplier_share_pct, 1) AS top_pct
  FROM main_gold.mart_product_sourcing_risk
  WHERE hs4_code IN ('8507', '8542') ORDER BY hs4_code, ref_year;
  ```
- **Caveats**:
  1. **Do not compare with 2021 or 2022.** China alone appears to jump from `58.3%` to `87.2%` of batteries since 2021, but much of that is goods once recorded under Hong Kong.
  2. HS4 groups are broad: "batteries" covers car, phone and industrial batteries.
  3. Annual data. India's monthly trade in both products is in `mart_product_trade_monthly`; HS6 detail still needs `COMTRADE_SUBSCRIPTION_KEY`.

---

## Finding 6 — India's Crude Import Cost Follows World Prices With a One-Month Lag
- **Status**: **`PUBLISHABLE`** as an association
- **Claim**: From 2021 to August 2026, monthly changes in India's crude import cost per tonne correlate most strongly with the previous month's change in the World Bank average crude price (`r = 0.70`, 67 months). The same month gives `0.46`, and lags of three months or more are indistinguishable from chance.
- **Reproducible Query**:
  ```sql
  SELECT hs4_code, lag_months, ROUND(correlation, 2) AS r, ROUND(noise_band, 2) AS noise_band, months_compared
  FROM main_gold.mart_price_import_link ORDER BY hs4_code, lag_months;
  ```
- **Caveats**: Correlation, not cause. A lag is expected because cargoes are priced before they clear customs. Coal, gas and refined products show only weak links, and 28 fuel-and-lag pairs were tested, so one or two can pass the threshold by chance.

---

## Finding 7 — Who Could Replace Part of China's Chip Supply
- **Status**: **`PUBLISHABLE`** as a statement of scale only
- **Claim**: Replacing 30% of India's 2025 chip imports from China would take `$3.5B` of supply. That equals about `2.2%` of what Taiwan sells to other countries, `2.5%` for the Republic of Korea or `3.5%` for Malaysia.
- **Reproducible Query**:
  ```sql
  SELECT alternative_rank, supplier_name, supplier_ref_year, ROUND(spare_exports_usd/1e9, 1) AS sells_elsewhere_bn,
         is_reexport_hub, linked_to_top_supplier
  FROM main_gold.mart_alternative_suppliers WHERE hs4_code = '8542' ORDER BY alternative_rank LIMIT 12;
  ```
- **Caveats**: These exports already have buyers, and chips are not interchangeable. Taiwan's figure is for 2024. Countries that have not reported since 2022, such as Russia, are missing.

---

## Finding 8 — Bulk Antibiotics Are India's Hardest Import to Replace
- **Status**: **`PUBLISHABLE`** as a statement of scale only
- **Claim**: Of the 20 products tracked, bulk antibiotics (HS 2941) depend most on one supplier relative to the alternatives. China supplied `87%` of India's `$1.9B` of imports in 2025. Replacing all of it would take about `44%` of what the other direct exporters sell to the rest of the world. The next highest is palm oil at `18.5%`; chips need `2%`.
- **Reproducible Query**:
  ```sql
  WITH others AS (
      SELECT hs4_code, SUM(spare_exports_usd) AS other_exports_usd
      FROM main_gold.mart_alternative_suppliers
      WHERE NOT is_reexport_hub AND NOT linked_to_top_supplier GROUP BY 1
  )
  SELECT r.product_name, r.top_supplier_name, ROUND(r.top_supplier_share_pct, 1) AS top_share_pct,
         ROUND(100 * r.top_supplier_imports_usd / o.other_exports_usd, 1) AS share_needed_pct
  FROM main_gold.mart_product_sourcing_risk r JOIN others o USING (hs4_code)
  WHERE r.ref_year = 2025 ORDER BY share_needed_pct DESC;
  ```
- **Caveats**:
  1. Values are in dollars. Other exporters may sell different or costlier antibiotics, so volumes could differ a lot.
  2. Production inside India is not counted, and other exporters may themselves rely on Chinese ingredients.
  3. Exporters that have not reported since 2022 are missing, which makes the figure too high for products they sell.
