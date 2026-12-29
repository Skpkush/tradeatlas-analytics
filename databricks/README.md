# TradeAtlas — Databricks Cloud Target Deployment Guide

> **Status: draft, never run on Databricks.** `dbt/profiles.yml` has a `databricks` target, but these gaps must be closed first:
> - Staging models use DuckDB's `read_parquet`, which Databricks SQL does not have.
> - Silver history models use DuckDB's `arg_min` / `arg_max` (Databricks: `min_by` / `max_by`).
> - The job file calls `tradeatlas-ingest` and `tradeatlas-reconcile`, which the Python package does not define yet, and sets no compute or SQL warehouse.
> - Its dbt task does not pass `bronze_dir`.

## Planned Steps for Databricks Free Edition / SQL Warehouse
1. Install optional Databricks extras:
   ```powershell
   .\.venv\Scripts\python -m pip install -e ".[databricks]"
   ```
2. Populate Databricks credentials in `.env` (never commit `.env`):
   - `DATABRICKS_HOST`
   - `DATABRICKS_HTTP_PATH`
   - `DATABRICKS_TOKEN`
   - `DATABRICKS_CATALOG=tradeatlas`
   - `DATABRICKS_SCHEMA=prod`
3. Execute `databricks/sql/01_unity_catalog_setup.sql` on your SQL Warehouse.
4. Upload Bronze Parquet partitions to `/Volumes/tradeatlas/bronze/raw_landing`.
5. Run dbt against Databricks:
   ```powershell
   .\.venv\Scripts\dbt build --project-dir dbt --profiles-dir dbt --target databricks --vars '{"bronze_dir": "/Volumes/tradeatlas/bronze/raw_landing"}'
   ```
6. Import `databricks/jobs/tradeatlas_daily_refresh_job.json` into Databricks Workflows / Lakeflow Jobs for daily orchestration.
