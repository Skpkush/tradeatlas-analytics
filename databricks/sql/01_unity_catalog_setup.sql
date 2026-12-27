-- TradeAtlas — Databricks Unity Catalog & Medallion Schema Setup
-- Run once on a Databricks SQL Warehouse with catalog-creation privileges.

CREATE CATALOG IF NOT EXISTS tradeatlas
COMMENT 'TradeAtlas Global Trade & Supply Chain Intelligence Platform';

USE CATALOG tradeatlas;

CREATE SCHEMA IF NOT EXISTS bronze     COMMENT 'Immutable raw Parquet snapshots, manifests, and quarantine';
CREATE SCHEMA IF NOT EXISTS reference  COMMENT 'Conformed reference seeds (HS, countries, ports, correspondence)';
CREATE SCHEMA IF NOT EXISTS staging    COMMENT 'Full-schema staging views over Bronze Parquet';
CREATE SCHEMA IF NOT EXISTS silver     COMMENT 'Deduplicated, version-aware Silver tables and revision history';
CREATE SCHEMA IF NOT EXISTS gold       COMMENT 'Dimensional star schemas and analytical business marts';
CREATE SCHEMA IF NOT EXISTS monitoring COMMENT 'Coverage registry, freshness SLAs, and pipeline observability';

CREATE VOLUME IF NOT EXISTS tradeatlas.bronze.raw_landing
COMMENT 'Landing volume for Bronze Parquet partitions synced from Python ingestion connectors';
