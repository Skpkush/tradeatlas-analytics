# TradeAtlas — Global Trade & Supply Chain Intelligence

An end-to-end, revision-aware analytical intelligence platform monitoring global merchandise trade, sourcing-country concentration (HHI), commodity benchmark prices, and maritime supply chain disruptions.

## Architecture Overview

TradeAtlas follows a **Medallion Architecture** built **local-first (DuckDB + Parquet + dbt-duckdb)** with a planned port to **Databricks** ([draft, not run yet](databricks/README.md)).

- **Sources**:
  1. **UN Comtrade API v1** — Bilateral imports/exports (`HS2` chapters `27, 30, 85` + `HS4` Energy fuels `2701, 2709, 2710, 2711` + Data Availability `getDa` + official reference tables).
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

# 3. Verify upstream coverage, partner sums, grain uniqueness, and per-domain Gold gates
.\.venv\Scripts\python -m monitoring.reconciliation

# 4. Build Staging, Silver, and approved Gold models + run all dbt tests
.\.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt
```

### Option 3: Refresh Everything With One Command (after Option 2)
```powershell
.\.venv\Scripts\python -m ingestion.orchestration.run_pipeline --live
```
This fetches new or revised data, checks the domain gates, runs dbt, and exports data for the app and Power BI. It stops before exporting if a published domain's gate is `BLOCKED` or a dbt test fails. If a source is temporarily unavailable, the last verified data is kept and the run is logged as `partial`.

### Open the Power BI Report
Run `python -m powerbi.configure_data_folder` once per clone, open `powerbi/TradeAtlas.pbip`, then select **Refresh**.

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
