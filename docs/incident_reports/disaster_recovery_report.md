# TradeAtlas — Disaster Recovery Simulations & Incident Reports

All 6 production incident scenarios from the TradeAtlas reliability specification are implemented as automated integration tests in [test_disaster_recovery.py](../../tests/integration/test_disaster_recovery.py) and executed in `pytest`.

| # | Incident Scenario | Expected Production Behavior | Automated Verification | Status |
| ---: | --- | --- | --- | :---: |
| 1 | **API Request Fails (429/503)** | Exponential backoff retries (`tenacity`), error logged to Bronze JSON manifest & `coverage_registry.duckdb` (`FAILED`) | `test_dr_1_api_failure_retries_and_logs_manifest` | **PASS** |
| 2 | **Duplicate Ingestion** | Immutable Bronze preserves both batches; Silver business-key deduplication yields exact 1× row count and sum | `test_dr_2_duplicate_ingestion_is_idempotent` | **PASS** |
| 3 | **Source Revises Old Data** | New `_record_hash` recorded as Version 2 while Version 1 remains queryable in version history | `test_dr_3_source_revision_preserves_version_history` | **PASS** |
| 4 | **Unexpected Schema Change** | Pydantic validation isolates malformed payloads to `data/bronze/quarantine/` with `_quarantine_reason` without dropping valid rows; dbt reads them through `quarantined_records` | `test_dr_4_schema_breaking_records_routed_to_quarantine` | **PASS** |
| 5 | **Quality Gate / Limit Failure** | `TRUNCATED` / `FAILED` partition flips the domain Gold Gate to `BLOCKED`, preventing invalid publication | `test_dr_5_quality_gate_blocks_publication_on_violation` | **PASS** |
| 6 | **Warehouse Unavailable (Databricks/DuckDB)** | Immutable Bronze Parquet + manifests remain intact on storage; full deterministic replay rebuilds warehouse cleanly | `test_dr_6_warehouse_unavailable_replay_from_bronze` | **PASS** |
