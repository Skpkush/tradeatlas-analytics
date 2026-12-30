# Running TradeAtlas on Databricks

> **Status: prepared, never run on Databricks.** The bundle matches the official schema and all compiled models parse as Databricks SQL. Neither proves it works: file reading, type conversion and permissions can only be tested in a workspace.

Python ingestion stays outside Databricks, because its registry is a local DuckDB file. Databricks receives the finished Bronze files and builds Silver and Gold from them.

1. Choose a CLI profile and a SQL warehouse. Every command below needs both.
2. Run `databricks/sql/01_unity_catalog_setup.sql` once in the SQL editor. It creates the catalog, schemas and volume.
3. Upload the Bronze files:
   ```powershell
   databricks fs cp data/bronze dbfs:/Volumes/tradeatlas/bronze/raw_landing --recursive --overwrite --profile <PROFILE>
   ```
4. Check, deploy and run:
   ```powershell
   databricks bundle validate --strict --var "warehouse_id=<ID>" --profile <PROFILE>
   databricks bundle deploy --var "warehouse_id=<ID>" --profile <PROFILE>
   databricks bundle run tradeatlas_refresh --var "warehouse_id=<ID>" --profile <PROFILE>
   ```

`databricks/sql/02_bronze_views.sql` creates one view per dbt source, so the same models run on both engines. The weekly schedule is paused until you turn it on.
