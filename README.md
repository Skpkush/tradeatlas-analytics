# TradeAtlas — Global Trade & Supply Chain Intelligence

An end-to-end, revision-aware analytical intelligence platform monitoring global merchandise trade, sourcing-country concentration (HHI), commodity benchmark prices, and maritime supply chain disruptions.

**[Open the live app](https://tradeatlas-analytics-mlu3xsbejcgfbu8cvdyxir.streamlit.app/)** (no sign-in needed; it may take a minute to wake up)

![Overview of India's trade, hardest products to replace and disrupted shipping routes](docs/images/app_overview.jpg)
*The main results on one page. Sources: UN Comtrade, IMF PortWatch.*

![Monthly imports and largest suppliers of one product](docs/images/app_products.jpg)
*Look up India's monthly imports or exports of any of 71 products. Source: UN Comtrade.*

![Alternative suppliers of chips to India, ranked by exports to other countries](docs/images/app_alternative_suppliers.jpg)
*Which countries could replace part of India's largest supplier. Source: UN Comtrade.*

## Power BI Report

Seven pages, published to Microsoft Fabric. Each page starts with its main point in one sentence and explains how to read it. The report needs a Power BI sign-in, so here is what it looks like.

![Power BI overview page with India's imports, exports, sector shares and largest partners](docs/images/powerbi_overview.jpg)
*India's trade in energy, electronics and medicines. Source: UN Comtrade.*

![Power BI page showing why India's energy import bill rose in 2026](docs/images/powerbi_energy.jpg)
*Price and quantity effects on India's energy bill. Sources: World Bank, UN Comtrade.*

![Power BI page showing ships per day at Hormuz, Bab el-Mandeb, Suez and the Cape of Good Hope](docs/images/powerbi_shipping.jpg)
*Ships per day at four chokepoints. Source: IMF PortWatch.*

![Power BI page ranking other suppliers of chips and the hardest products to replace](docs/images/powerbi_suppliers.jpg)
*Who else could supply India, product by product. Source: UN Comtrade.*

## Architecture Overview

TradeAtlas follows a **Medallion Architecture** built **local-first (DuckDB + Parquet + dbt-duckdb)** and also built and checked on **Databricks** ([how to run it](databricks/README.md)).

- **Sources**:
  1. **UN Comtrade API v1** — Bilateral imports/exports (`HS2` chapters `27, 30, 85` + `HS4` Energy fuels `2701, 2709, 2710, 2711` + Data Availability `getDa` + official reference tables), plus India's monthly trade in 71 products (HS4) and yearly exports of 20 products from every reporting country.
  2. **World Bank Commodity Markets ("Pink Sheet")** — Dynamically discovered monthly benchmark prices (`1960–present`), with precision-inferred revision tracking and `price_analytical`.
  3. **IMF PortWatch** — Deterministically paginated daily port activity (India) and global maritime chokepoint transits (`2021–present`) with smooth day-of-year structural disruption detection.
  4. **UNSD HS Correspondence** — Official `HS2022 <-> HS2017` conversion (1:1 lookup) and correlation (many-to-many reference) sheets.

## Reproducible Build (No API Keys Required)

### Option 1: Fast Sample-Data Build (matches GitHub Actions CI)
```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m ruff check ingestion monitoring app powerbi benchmarks tests
.\.venv\Scripts\python -m pytest -v
$env:TRADEATLAS_DUCKDB_PATH = "data/warehouse/tradeatlas_sample.duckdb"
.\.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt --vars '{"bronze_dir": "sample_data/bronze"}'
```

### Option 2: Full Live Historical Backfill + Reconciliation + Gold Build
```powershell
# 1. Backfill Reference tables, World Bank (1960-latest), and IMF PortWatch (2021-2026)
.\.venv\Scripts\python -m ingestion.orchestration.backfill_reference_wb_pw

# 2. Backfill UN Comtrade India HS2 (27, 30, 85; M & X; 2021-2026) and Energy HS4 (2701, 2709, 2710, 2711)
.\.venv\Scripts\python -m ingestion.orchestration.backfill_comtrade --levels 2 --register-pending 4,6 --start-year 2021 --end-year 2026
.\.venv\Scripts\python -m ingestion.orchestration.backfill_energy_hs4

# 3. Backfill yearly trade for all countries (waits when the free quota runs out; rerun to fill gaps)
.\.venv\Scripts\python -m ingestion.connectors.comtrade_annual

# 4. Backfill monthly trade for 71 products (HS4). Takes a few hours; stop and rerun at any time
.\.venv\Scripts\python -m ingestion.orchestration.backfill_products_hs4

# 5. Verify upstream coverage, partner sums, grain uniqueness, and per-domain Gold gates
.\.venv\Scripts\python -m monitoring.reconciliation

# 6. Build Staging, Silver, and approved Gold models + run all dbt tests
.\.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt
```

### Option 3: Refresh Everything With One Command (after Option 2)
```powershell
.\.venv\Scripts\python -m ingestion.orchestration.run_pipeline --live
```
This fetches new or revised data, checks the domain gates, runs dbt, and exports data for the app and Power BI. It stops before exporting if a published domain's gate is `BLOCKED` or a dbt test fails. If a source is temporarily unavailable, the last verified data is kept and the run is logged as `partial`.

### Update the Live App Every Month
```powershell
.\.venv\Scripts\python -m monitoring.propose_update
```
This runs the refresh above, tests the app with the new data, and opens a pull request. The live app changes only when you merge it. It needs a signed-in [GitHub CLI](https://cli.github.com/).

To run it on the 5th of every month on Windows, register it once from the repository folder:
```powershell
schtasks /Create /TN "TradeAtlas monthly update" /SC MONTHLY /D 5 /ST 10:00 /TR "cmd /c cd /d \"$PWD\" && .venv\Scripts\python.exe -m monitoring.propose_update"
```
GitHub also checks weekly that the sources still answer and that the published data is not too old. It opens an issue if either check fails.

### Browse the Models
```powershell
.\.venv\Scripts\dbt docs generate --static --project-dir dbt --profiles-dir dbt
```
This writes `dbt/target/static_index.html`, a single page with every model, column, test and the lineage graph.

### Open the Power BI Report
Run `python -m powerbi.configure_data_folder` once per clone, open `powerbi/TradeAtlas.pbip`, then select **Refresh**.

### Publish to Microsoft Fabric
Run `az login`, then:
```powershell
.\.venv\Scripts\python -m powerbi.deploy_to_fabric --capacity-id <FABRIC_CAPACITY_ID>
```
This uploads `powerbi/data` to a lakehouse in a private `tradeatlas` workspace and publishes the model and report. The capacity ID is only needed the first time. Then open the model's **Settings**, sign in under **Data source credentials**, and refresh it.

### Run the App
```powershell
.\.venv\Scripts\python -m pip install -r app/requirements.txt
.\.venv\Scripts\streamlit run app/streamlit_app.py
```
The app reads the curated snapshots in `app/data/`, so it needs no API keys or database. To deploy it on Streamlit Community Cloud, use `app/streamlit_app.py` as the main file and Python 3.11. Each pipeline run updates the snapshots; commit and push them to update the deployed app.

## Key Documentation & Findings
- [Analytical Findings & Publishability Register](docs/findings.md)
- [Source Coverage Audit & Completeness Report](docs/data_dictionary/completeness_report.md)
- [Business Requirements Document](docs/business_requirements/brd.md)
- [Architecture & Data Flow](docs/architecture/architecture.md)
- [Source-to-Target Mapping](docs/data_dictionary/source_to_target_mapping.md)
- [Data Contracts](docs/data_contracts/bronze_silver_contracts.md)

## License
Code is available under the [MIT License](LICENSE). Source data remains subject to its providers' terms, and is not covered by the MIT License:

- Source: UN Comtrade. Free, non-commercial use only here; at most 100,000 records may be shared without a licence.
- Source: International Monetary Fund, PortWatch, https://portwatch.imf.org
- Source: World Bank Commodity Price Data (The Pink Sheet), https://www.worldbank.org/en/research/commodity-markets
