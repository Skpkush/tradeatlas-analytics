# TradeAtlas — Phase-by-Phase Build Plan & Tracker

## Completed & Frozen Phases (Analytics Frozen)
| Phase | Scope | Status | Verification |
| --- | --- | :---: | --- |
| **Phase 0** | BRD, Architecture, Source-to-Target Mapping, Data Contracts, Live API Feasibility | **DONE** | 4/4 live feeds verified |
| **Phase 1–2** | Modular Connectors (Comtrade, World Bank, PortWatch, UNSD HS), Immutable Bronze Lake, Manifests, 6-State Coverage Registry | **DONE** | 330k+ Bronze rows, 0 failures |
| **Phase 3** | Silver Layer (15 tables: precision-inferred WB revisions, `price_analytical`, HS conversion/correlation split, `partner_type` + `TAIWAN_PROXY`, Energy HS4) | **DONE** | 100% Bronze-to-Silver reconciled |
| **Phase 4–5** | Gold Star Schema & Marts (8 dims, 5 facts, 6 marts: `mart_india_trade`, `mart_sourcing_risk`, `mart_hormuz_energy_impact`, `mart_commodity_intelligence`, `mart_maritime_disruption`, `mart_maritime_structural_events`, `mart_data_reliability`) + `docs/findings.md` + CI on `sample_data/` | **DONE** | **246/246 dbt PASS**, **11/11 pytest PASS**, **0 ruff issues** |

---

## Remaining Execution Phases (Phase by Phase)

### Phase 6 — Public Streamlit Analytical Application (`app/`) *(DONE)*
- Export curated Gold snapshots (`app/data/*.parquet`) for zero-login public deployment.
- Build interactive multi-section Streamlit application (`app/streamlit_app.py`) with:
  - Executive & India Trade Overview (explicit CIF/FOB labels + regime warnings)
  - Sourcing Risk & Interactive Import Shock Simulator (as-reported vs. China+HK HHI, Taiwan `490` ranked)
  - Hormuz 2026 Fuel-Level LMDI Price vs. Quantity Explorer
  - Commodity Price Intelligence (`price_analytical`, returns, 12m rolling volatility)
  - Maritime Structural Disruptions & Acute Shocks (Hormuz, Bab el-Mandeb, Suez, Cape of Good Hope)
  - Data Reliability, Per-Domain Gates & CSV Summary Downloads
- Smoke test + unit tests for app data loader & shock simulator math.

### Phase 7 — Power BI Report Product (`powerbi/` PBIP Format) *(DONE)*
- Generate version-controlled PBIP project (`powerbi/TradeAtlas.pbip`, `powerbi/SemanticModel/` TMDL model with all 20 DAX measures, and `powerbi/Report/` 6-page layout definitions) backed by curated Gold Parquet exports.

### Phase 8 — Performance Benchmarks & Disaster Recovery Simulations (`benchmarks/`, `docs/incident_reports/`) *(DONE)*
- Execute reproducible storage & query benchmarks (CSV/JSON vs. Parquet, detailed fact vs. mart, partition pruning) → `benchmarks/benchmark_report.md`.
- Execute & test all 6 disaster recovery scenarios (API retry, duplicate idempotency, source revision versioning, schema quarantine, dbt test gate, Bronze replay) → `tests/integration/test_disaster_recovery.py` + `docs/incident_reports/`.

### Phase 9 — Databricks Cloud Target & Launch Case Study (`databricks/`, `docs/case_study/`) *(DONE)*
- Databricks Unity Catalog setup SQL, notebook/job specs (`databricks/jobs/`, `databricks/sql/`), and `dbt-databricks` runbook.
- Final Technical Case Study (`docs/case_study/tradeatlas_case_study.md`) grounded in verified `docs/findings.md` discoveries + 22/22 deliverable tracker sign-off.

---

## Status (30 December 2026)
"DONE" above means the first version of each phase, built for India and 3 HS2 sectors. Measured against the full plan:

| Stage | Done | Still open |
| --- | --- | --- |
| **1. Stabilise** | Live refresh, measured gates and operations metrics, portable data path, license | None. A full live refresh, including PortWatch, last ran on 30 December 2026 |
| **2. Publish** | Public repository, passing CI, [live Streamlit app](https://tradeatlas-analytics-mlu3xsbejcgfbu8cvdyxir.streamlit.app/) | None |
| **3. Expand data** | Yearly exports of 20 products and total trade for every reporting country, 2021-2025, without a key; India's monthly imports and exports of 71 products (HS4), January 2021 to August 2026 | HS6 and monthly data for other countries need `COMTRADE_SUBSCRIPTION_KEY` |
| **4. Models & dbt** | Global trade, product risk, alternative suppliers, trade balance, mirror and revision marts; sources, incremental facts, snapshot, contract, unit tests, exposures | |
| **5. Analytics** | Supplier ranking, hardest-to-replace products, shareable product links, mirror comparison, price-lag correlation, country comparison in the app, supply-cut simulator in Power BI | |
| **6. Databricks & operations** | Portable SQL, Databricks bundle, weekly health check that opens a GitHub issue, scheduled-task command, first Databricks run (31 December 2026) | - |
| **7. Launch** | Screenshots, model docs command, case study | Publishing the docs site, article, videos and posts |
