-- Bronze views that dbt sources resolve to on Databricks. Upload data/bronze to the volume first.
USE CATALOG tradeatlas;

CREATE OR REPLACE VIEW bronze.commodity_prices AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/commodity_prices',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.comtrade AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/comtrade',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.comtrade_annual AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/comtrade_annual',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ops_domain_gates AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/ops/domain_gates',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ops_quarantined_records AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/ops/quarantined_records',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.portwatch_chokepoint_activity AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/portwatch/chokepoint_activity',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.portwatch_port_activity AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/portwatch/port_activity',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ref_comtrade_hs AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/reference/comtrade_hs',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ref_comtrade_partners AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/reference/comtrade_partners',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ref_comtrade_reporters AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/reference/comtrade_reporters',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ref_hs_correspondence AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/reference/hs_correspondence',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ref_portwatch_chokepoints_reference AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/reference/portwatch_chokepoints_reference',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);

CREATE OR REPLACE VIEW bronze.ref_portwatch_ports_reference AS
SELECT * FROM read_files(
  '/Volumes/tradeatlas/bronze/raw_landing/reference/portwatch_ports_reference',
  format => 'parquet', recursiveFileLookup => true, mergeSchema => true
);
