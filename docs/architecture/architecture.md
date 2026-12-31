# TradeAtlas — Architecture & Data Flow

## 1. Architectural Strategy: Local-First, Also Built on Databricks
TradeAtlas uses a **Medallion Architecture** built on open formats (**Parquet / Delta Lake**) and **dbt Core**:

- **Local Development & CI (`dev_duckdb` target)**:
  - Python ingestion writes immutable Parquet files and JSON manifests to `data/bronze/`.
  - DuckDB (`data/warehouse/tradeatlas.duckdb`) queries Bronze Parquet directly via `read_parquet()` and materializes Silver and Gold tables through `dbt-duckdb`.
  - Enables sub-second iteration, zero cloud cost, and deterministic CI testing.
- **Cloud Production Target (`databricks` target)**:
  - First run on 31 December 2026: Bronze Parquet files are uploaded to a Databricks volume, and `databricks/sql/02_bronze_views.sql` exposes them as the same dbt sources.
  - The same dbt SQL models run on Databricks SQL Warehouses using `dbt-databricks` and Unity Catalog Delta tables (`bronze`, `prod_silver`, `prod_gold` schemas).

## 2. End-to-End Data Flow
```mermaid
flowchart LR
    subgraph Sources["External Public Data Sources"]
        S1["UN Comtrade API v1\n(Bilateral Trade)"]
        S2["World Bank Pink Sheet\n(Monthly Commodity Prices)"]
        S3["IMF PortWatch ArcGIS\n(Daily Ports & Chokepoints)"]
    end

    subgraph Ingestion["Python Extraction Layer (ingestion/)"]
        C1["Connectors + Retry/Backoff"]
        V1["Pydantic Schema Validators"]
        M1["Batch Manifest Writer"]
    end

    subgraph Bronze["Bronze Layer (Immutable Parquet)"]
        B1["bronze/comtrade/ (monthly)\nbronze/comtrade_annual/ (yearly, all countries)"]
        B2["bronze/commodity_prices/"]
        B3["bronze/portwatch/{port,chokepoint}_activity/"]
        B4["bronze/manifests/ & bronze/quarantine/"]
    end

    subgraph Warehouse["dbt Core (DuckDB Local / Databricks Cloud)"]
        STG["Staging Views\n(stg_*)"]
        INT["Intermediate Models\n(int_* — dedup, HS map, revisions)"]
        GOLD["Gold Star Schema & Marts\n(fct_*, dim_*, mart_*)"]
    end

    subgraph Serving["Analytical Serving"]
        PBI["Power BI (PBIP)\n7-Page Executive & Risk Report"]
        APP["Streamlit App\nPublic Explorer & Shock Simulator"]
    end

    S1 --> C1
    S2 --> C1
    S3 --> C1
    C1 --> V1
    V1 -->|Valid| B1 & B2 & B3
    V1 -->|Invalid| B4
    C1 --> M1 --> B4
    B1 & B2 & B3 --> STG --> INT --> GOLD
    GOLD --> PBI & APP
```

## 3. Incremental Refresh & Revision Workflow
```mermaid
flowchart TD
    A["Check source releases"] --> B{"New or revised data?"}
    B -- "No" --> C["Record successful no-op check"]
    B -- "Yes" --> D["Extract affected partitions"]
    D --> E["Persist immutable Bronze Parquet + SHA-256 manifest"]
    E --> F["Validate & standardize (Silver)"]
    F --> G["Detect inserted & revised records via record_hash"]
    G --> H["Build affected dbt models"]
    H --> I{"Quality gates pass?"}
    I -- "Yes" --> J["Publish curated Gold marts & public exports"]
    I -- "No" --> K["Quarantine & alert (preserve raw for replay)"]
```

## 4. Bronze Storage Rules
1. **Immutable snapshots**: Never silently overwrite previously acquired raw files; each load includes `batch_id` and `extracted_at_utc`.
2. **Checksum deduplication**: Compute SHA-256 checksums for downloaded payloads and Parquet outputs to detect identical re-downloads.
3. **Quarantine isolation**: Records failing schema or domain validation are written to `data/bronze/quarantine/` with error metadata rather than dropped silently.
4. **Deterministic replay**: Every downstream row traces back to `batch_id` so Silver/Gold can be rebuilt from Bronze at any time.
