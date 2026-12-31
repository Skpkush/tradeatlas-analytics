# Running TradeAtlas on Databricks

> **Status: first run on 31 December 2026**, on a 2X-Small serverless SQL warehouse in a Free Edition workspace. All models and tests passed (296 of 296; 2 more entries are documentation only). All 47 Silver, Gold and reference tables match the local DuckDB build in row counts, filled cells and column totals.

Python ingestion stays outside Databricks, because its registry is a local DuckDB file. Databricks receives the finished Bronze files and builds Silver and Gold from them.

1. Choose a CLI profile and a SQL warehouse. Every command below needs both.
2. Run `databricks/sql/01_unity_catalog_setup.sql` once in the SQL editor. It creates the catalog, schemas and volume.
3. Upload the Bronze files:
   ```powershell
   foreach ($d in "commodity_prices", "comtrade", "comtrade_annual", "ops", "portwatch", "reference") {
     databricks fs cp "data/bronze/$d" "dbfs:/Volumes/tradeatlas/bronze/raw_landing/$d" --recursive --overwrite --profile <PROFILE>
   }
   ```
4. Check, deploy and run:
   ```powershell
   databricks bundle validate --strict --var "warehouse_id=<ID>" --profile <PROFILE>
   databricks bundle deploy --var "warehouse_id=<ID>" --profile <PROFILE>
   databricks bundle run tradeatlas_refresh --var "warehouse_id=<ID>" --profile <PROFILE>
   ```

`databricks/sql/02_bronze_views.sql` creates one view per dbt source, so the same models run on both engines. The weekly schedule is paused until you turn it on. dbt writes to `prod_staging`, `prod_silver`, `prod_gold`, `prod_reference` and `prod_snapshots`.

Upload the Bronze files again after each local refresh; the job does not download new data itself.
