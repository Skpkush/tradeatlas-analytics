-- TradeAtlas — Databricks Unity Catalog & Medallion Schema Setup
-- Run once on a Databricks SQL Warehouse with catalog-creation privileges.

CREATE CATALOG IF NOT EXISTS tradeatlas
COMMENT 'TradeAtlas Global Trade & Supply Chain Intelligence Platform';

USE CATALOG tradeatlas;

-- dbt creates its own prod_* schemas
CREATE SCHEMA IF NOT EXISTS bronze COMMENT 'Raw Parquet files and the views dbt reads';

CREATE VOLUME IF NOT EXISTS tradeatlas.bronze.raw_landing
COMMENT 'Landing volume for Bronze Parquet partitions synced from Python ingestion connectors';
