# TradeAtlas — Source-to-Target Mapping & Data Dictionary

## 1. Primary Data Sources

### 1.1 UN Comtrade API v1 (Bilateral Merchandise Trade)
- **Endpoint (Public Preview)**: `https://comtradeapi.un.org/public/v1/preview/C/{freq}/HS`
- **Endpoint (Subscription)**: `https://comtradeapi.un.org/data/v1/get/C/{freq}/HS` (requires `Ocp-Apim-Subscription-Key` header)
- **Frequency**: Monthly (`M`) and Annual (`A`)
- **Bronze Partitioning**: `data/bronze/comtrade/reporter={reporterCode}/year={year}/month={month}/batch_{batch_id}.parquet`

| Source Field | Bronze Type | Silver Column (`silver.trade_monthly`) | Gold Target (`fct_bilateral_trade`) | Notes |
| --- | --- | --- | --- | --- |
| `refPeriodId` / `period` | string/int | `reporting_period` | `date_key` | `YYYYMM` converted to first-of-month date |
| `reporterCode` | int | `reporter_code` | `reporter_country_key` | UN Comtrade reporter code (e.g., `699` = India, mapped to ISO3 `IND` / M49 `356` in `dim_country`) |
| `partnerCode` | int | `partner_code` | `partner_country_key` | UN M49 partner code (`0` = World; separated from bilateral grain) |
| `partner2Code` | int | `partner2_code` | `secondary_partner_code` | Filtered to `0` (World/Default) for standard bilateral grain |
| `flowCode` | string | `flow_code` | `trade_flow_key` | `M` = Import, `X` = Export |
| `cmdCode` | string | `hs_code` | `commodity_key` | HS4 / HS6 code; `"TOTAL"` separated from product grain |
| `classificationCode` | string | `hs_classification_version` | `hs_classification_key` | e.g., `H5`, `H6` (version-aware mapping) |
| `customsCode` | string | `customs_procedure_code` | `customs_procedure_code` | Filtered to `C00` (All customs procedures) for standard scope |
| `motCode` | int | `transport_mode_code` | `transport_mode_code` | Filtered to `0` (All modes) for standard scope |
| `primaryValue` | float64 | `trade_value_usd` | `trade_value_usd` | Primary trade value in USD (CIF for imports, FOB for exports) |
| `netWgt` | float64 | `net_weight_kg` | `net_weight_kg` | Nullable; explicit `is_quantity_missing` flag in Silver |
| `qty` / `qtyUnitCode` | float64 / int | `quantity` / `qty_unit_code` | `quantity` / `qty_unit_code` | Standardized only where unit conversion is valid |

> **Engineering Notes**:
> - **Totals vs. Detail**: `partnerCode = 0` ("World") and `cmdCode = "TOTAL"` must be filtered out of bilateral product facts to prevent double counting.
> - **CIF vs. FOB**: Import values (typically CIF) and export values (typically FOB) differ structurally; mirror-trade discrepancies are analyzed in `int_trade_reconciled`, not flagged as hard errors.
> - **Revision Tracking**: Each ingestion computes a deterministic `record_hash` over business measures so changes across `extracted_at_utc` feed `fct_trade_revision`.

---

### 1.2 World Bank Commodity Markets ("Pink Sheet")
- **Source**: Monthly Excel workbook (`CMO-Historical-Data-Monthly.xlsx`, sheet `Monthly Prices`)
- **Bronze Storage**: `data/bronze/commodity_prices/extracted_date={YYYY-MM-DD}/batch_{batch_id}.parquet`

| Source Structure | Silver Column (`silver.commodity_prices`) | Gold Target (`fct_commodity_price`) | Notes |
| --- | --- | --- | --- |
| Period column (`1960M01` .. `2026M11`) | `price_month` | `date_key` | Parsed from `YYYYMmm` to `YYYY-MM-01` |
| Column header (e.g., `Crude oil, average`) | `commodity_name` | `price_benchmark_key` | Unpivoted from wide Excel matrix to long format |
| Unit row (e.g., `($/bbl)`, `($/mt)`) | `price_unit` | `price_unit` | Preserved in `dim_price_benchmark` |
| Cell value | `benchmark_price_usd` | `benchmark_price_usd` | Missing `..` markers coerced to `NULL` |

---

### 1.3 IMF PortWatch (Ports & Maritime Chokepoints)
- **Source**: ArcGIS REST FeatureServers under `https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services`
  - Port Reference: `PortWatch_ports_database/FeatureServer/0/query`
  - Daily Port Activity: `Daily_Ports_Data/FeatureServer/0/query`
  - Daily Chokepoint Activity: `Daily_Chokepoints_Data/FeatureServer/0/query`
- **Bronze Storage**:
  - `data/bronze/reference/portwatch_ports/batch_{batch_id}.parquet`
  - `data/bronze/portwatch/port_activity/batch_{batch_id}.parquet`
  - `data/bronze/portwatch/chokepoint_activity/batch_{batch_id}.parquet`

| Source Field | Silver Column | Gold Target | Notes |
| --- | --- | --- | --- |
| `date` / `year`, `month`, `day` | `activity_date` | `date_key` | Daily UTC date |
| `portid` / `portname` / `country` / `ISO3` | `port_id`, `port_name`, `country_iso3` | `port_key` (`dim_port`) | Port identifier & metadata |
| `portcalls_*` (container, dry_bulk, tanker, etc.) | `port_calls_total`, `port_calls_*` | `fct_port_activity` | Vessel arrivals by category |
| `import_*` / `export_*` | `estimated_import_tons`, `estimated_export_tons` | `fct_port_activity` | Modeled maritime tonnage (distinct from customs USD trade) |
| `portid` (chokepoints: `chokepoint1`..`24`) | `chokepoint_id`, `chokepoint_name` | `chokepoint_key` (`dim_chokepoint`) | Suez, Panama, Malacca, Bab el-Mandeb, etc. |
| `n_total`, `n_container`, `n_tanker`, `capacity` | `transit_count_total`, `capacity_tons` | `fct_chokepoint_activity` | Daily chokepoint vessel transits |

## 2. Declared Fact Table Grains (Gold Layer)
| Fact Table | Declared Grain |
| --- | --- |
| `fct_bilateral_trade` | 1 row per `reporter × partner × HS code × month × flow` (standard scope: `partner2=0`, `customs=C00`, `mot=0`) |
| `fct_trade_revision` | 1 row per `source_business_key × observed_version` |
| `fct_commodity_price` | 1 row per `commodity_benchmark × month` |
| `fct_port_activity` | 1 row per `port × date` (with vessel category measures) |
| `fct_chokepoint_activity` | 1 row per `chokepoint × date` (with vessel category measures) |
| `fct_trade_coverage` | 1 row per `reporter × period × requested_dataset` |
| `fct_pipeline_execution` | 1 row per `batch_id` |
| `fct_quality_result` | 1 row per `test_name × execution_id` |
