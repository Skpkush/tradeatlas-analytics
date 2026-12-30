# TradeAtlas — Data Contracts & Quality Expectations

## 1. Ingestion Manifest Contract (`data/bronze/manifests/*.json`)
Every extraction batch emitted by `ingestion/` MUST write a manifest record adhering to the following contract:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `batch_id` | string (UUID4) | Yes | Globally unique ingestion batch identifier |
| `source_name` | enum | Yes | `comtrade`, `comtrade_annual`, `world_bank`, `portwatch_ports`, `portwatch_port_activity`, `portwatch_chokepoint_activity` |
| `request_parameters` | object | Yes | Exact query parameters (redacted of secrets) |
| `requested_period` | string | Yes | Period or date window requested |
| `extracted_at_utc` | ISO-8601 string | Yes | UTC timestamp of extraction |
| `source_publication_date` | string / null | No | Publication timestamp/date reported by source |
| `row_count` | integer (>=0) | Yes | Valid rows persisted to Bronze Parquet |
| `quarantined_row_count` | integer (>=0) | Yes | Rows routed to `data/bronze/quarantine/` |
| `file_checksum` | string (SHA-256) | Yes | SHA-256 hex digest of the written Bronze Parquet file |
| `file_path` | string | Yes | Relative path to Bronze Parquet artifact |
| `retry_count` | integer (>=0) | Yes | Number of HTTP retries performed |
| `status` | enum | Yes | `success`, `empty`, `partial`, `failed` |
| `error_message` | string / null | No | Error detail when `status != success` |

## 2. Bronze Metadata Columns
Every Bronze Parquet table MUST append these audit columns:
- `_batch_id` (string)
- `_source_name` (string)
- `_extracted_at_utc` (timestamp/string)
- `_record_hash` (SHA-256 hex digest of canonical business payload)

## 3. Data Quality Check Categories (Target: 60–80 checks across Python & dbt)
1. **Schema & Contracts**: Expected column names and types enforced via Pydantic (ingestion) and dbt `contract: {enforced: true}` (marts).
2. **Uniqueness**: Composite primary key uniqueness at declared grain (e.g., `reporter_code + partner_code + hs_code + reporting_period + flow_code`).
3. **Completeness**: Expected reporter-period partitions present; non-null mandatory keys (`trade_value_usd`, `date_key`).
4. **Validity**: Accepted values for `flow_code` (`M`, `X`), valid ISO-3 / UN M49 country codes, non-negative trade values and vessel counts.
5. **Referential Integrity**: Every fact foreign key matches its conformed dimension (`dim_country`, `dim_date`, `dim_commodity`, `dim_port`, `dim_chokepoint`).
6. **Aggregation Consistency**: Explicit exclusion of `partnerCode = 0` and `cmdCode = "TOTAL"` from bilateral detail facts.
7. **Freshness SLAs**:
   - IMF PortWatch: warn > 3 days, error > 7 days.
   - World Bank Pink Sheet: warn > 45 days, error > 75 days.
   - UN Comtrade: warn > 60 days, error > 120 days (reflecting national customs reporting lag).
8. **Quarantine Policy**: Schema-breaking or null-key rows are routed to `data/bronze/quarantine/` with `_quarantine_reason` rather than crashing or silently dropping.
