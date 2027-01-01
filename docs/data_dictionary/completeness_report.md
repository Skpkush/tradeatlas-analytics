# TradeAtlas — Source Data Coverage Audit & Completeness Report

- **Generated (UTC)**: `2027-01-01T15:27:41.349043+00:00`

## 1. Per-Domain Gold Modelling Gate
*`NOT_PUBLISHED` partitions do not block any gate, but remain eligible for re-polling on subsequent runs.*

| Domain | Gate | Total | VERIFIED | EXTRACTED_UNVERIFIED | NOT_PUBLISHED | TRUNCATED | FAILED | PENDING | Blockers |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `maritime` | **APPROVED** | 12 | 12 | 0 | 0 | 0 | 0 | 0 | None |
| `commodity` | **APPROVED** | 1 | 1 | 0 | 0 | 0 | 0 | 0 | None |
| `trade_hs2` | **APPROVED** | 172 | 164 | 0 | 8 | 0 | 0 | 0 | None |
| `trade_hs4_energy` | **APPROVED** | 68 | 68 | 0 | 0 | 0 | 0 | 0 | None |
| `trade_hs4` | **BLOCKED** | 144 | 77 | 0 | 8 | 0 | 1 | 58 | 1 FAILED partition(s); 58 PENDING partition(s) |
| `trade_hs6` | **BLOCKED** | 144 | 0 | 0 | 8 | 0 | 0 | 136 | 136 PENDING partition(s); 0 VERIFIED partitions |
| `trade_annual` | **APPROVED** | 155 | 155 | 0 | 0 | 0 | 0 | 0 | None |

## 2. Unified Bronze Inventory & Totals (Single SQL Query)
*Includes all 4 fact sources and all 11 reference tables (resolving the prior 86-row discrepancy where `comtrade_flows`, `comtrade_qty_units`, `comtrade_customs`, and `comtrade_mot` were omitted from the summary query).*

| Dataset | Total Bronze Rows | Unique `_record_hash` | Batches | Source Fields Preserved |
| --- | ---: | ---: | ---: | ---: |
| `comtrade` | 256,748 | 248,698 | 310 | 47 |
| `comtrade_annual` | 40,549 | 29,588 | 217 | 49 |
| `world_bank` | 346,409 | 95,203 | 8 | 6 |
| `portwatch_port_activity` | 94,369 | 93,869 | 9 | 30 |
| `portwatch_chokepoint_activity` | 71,648 | 71,147 | 9 | 21 |
| `reference_comtrade_reporters` | 256 | 256 | 1 | 11 |
| `reference_comtrade_partners` | 310 | 310 | 1 | 11 |
| `reference_comtrade_hs` | 8,262 | 8,262 | 1 | 7 |
| `reference_comtrade_flows` | 10 | 10 | 1 | 3 |
| `reference_comtrade_qty_units` | 41 | 41 | 1 | 4 |
| `reference_comtrade_customs` | 17 | 17 | 1 | 3 |
| `reference_comtrade_mot` | 18 | 18 | 1 | 3 |
| `reference_comtrade_availability` | 940 | 188 | 5 | 22 |
| `reference_hs_correspondence` | 26,883 | 26,883 | 2 | 8 |
| `reference_portwatch_ports` | 2,071 | 2,071 | 1 | 24 |
| `reference_portwatch_chokepoints` | 28 | 28 | 1 | 24 |
| **GRAND_TOTAL** | **848,559** | **576,589** | **569** | — |

## 3. Coverage Registry Summary (6-State Taxonomy)
| Source | Total | VERIFIED | EXTRACTED_UNVERIFIED | NOT_PUBLISHED | TRUNCATED | FAILED | PENDING | Upstream Expected | Extracted Rows | Unique Hashes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `comtrade` | 528 | 309 | 0 | 24 | 0 | 1 | 194 | DA-Verified | 256,471 | 256,471 |
| `comtrade_annual` | 155 | 155 | 0 | 0 | 0 | 0 | 0 | 29,588 | 29,588 | 29,588 |
| `portwatch_chokepoint_activity` | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 61,236 | 61,236 | 61,236 |
| `portwatch_port_activity` | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 80,845 | 80,845 | 80,845 |
| `reference` | 11 | 11 | 0 | 0 | 0 | 0 | 0 | 32,471 | 32,471 | 32,471 |
| `world_bank` | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 57,013 | 57,013 | 57,013 |

## 4. UN Comtrade HS2 Independent Verification (Data Availability + Partner-Sum Check)
- **Upstream Published Periods (`getDa`, >=202101)**: 68 (`202101` to `202608`, latest release: `2026-10-30T20:51:29.82`)
- **Missing Published Periods**: None
- **Partner Sum == World Total (`partnerCode=0`) Check**: **408 / 408** `period × flow × chapter` cells passed (tolerance: 0.01% or $1)
- **Reconciliation Exceptions**: 0
- **Energy HS4 Partner Sum == World Total Check**: **272 / 272** cells passed
- **All Products HS4 Partner Sum == World Total Check**: **5174 / 5174** cells passed

### Classification Code (`classificationCode`) by Period Range (India `699`)
| Classification | Min Period | Max Period | Distinct Months | Unique Records |
| --- | --- | --- | ---: | ---: |
| `H5` | 202101 | 202203 | 15 | 43,403 |
| `H6` | 202204 | 202608 | 53 | 205,295 |

## 5. World Bank Commodity Markets Freshness & Coverage
- **Date Range**: `1960-01-01` to `2026-11-01` (803 months × 71 commodities)
- **Latest Unique Observations**: 57,013 (50,587 non-null, 6,426 missing preserved as `NULL`)
- **Freshness Check (<= 2 months lag)**: **PASS** (lag = 2 months)

## 6. Business-Key Grain Uniqueness & Multi-Version History
*`_record_hash` is computed strictly over the validated source record payload and excludes `_batch_id`, `_source_name`, and `_extracted_at_utc`. PortWatch versions also ignore `ObjectId`, which IMF renumbers between downloads.*

| Source | Business Key Columns | Distinct Keys | Total Bronze Rows | Within-Batch Key Dups | Keys With Multiple Versions |
| --- | --- | ---: | ---: | ---: | ---: |
| `comtrade` | `reporterCode, partnerCode, COALESCE(partner2Code, 0), period, flowCode, cmdCode, COALESCE(customsCode, 'C00'), COALESCE(motCode, 0)` | 248,698 | 256,748 | 0 | 0 |
| `world_bank` | `price_month, commodity_name` | 57,013 | 346,409 | 0 | 38,190 |
| `portwatch_port_activity` | `portid, year, month, day` | 80,845 | 94,369 | 0 | 2,877 |
| `portwatch_chokepoint_activity` | `portid, year, month, day` | 61,236 | 71,648 | 0 | 219 |

#### Sample Multi-Version Keys in `world_bank` (Revised Across Batches)
- `1960-01-01|Aluminum`: 2 distinct hashes across 6 batches
- `1960-01-01|Banana, US`: 2 distinct hashes across 6 batches
- `1960-01-01|Barley`: 2 distinct hashes across 6 batches
- `1960-01-01|Beef **`: 2 distinct hashes across 6 batches
- `1960-01-01|Chicken **`: 2 distinct hashes across 6 batches
- `1960-01-01|Cocoa`: 2 distinct hashes across 6 batches
- `1960-01-01|Coffee, Arabica`: 2 distinct hashes across 6 batches
- `1960-01-01|Coffee, Robusta`: 2 distinct hashes across 6 batches
- `1960-01-01|Copper`: 2 distinct hashes across 6 batches
- `1960-01-01|Cotton, A Index`: 2 distinct hashes across 6 batches

#### Sample Multi-Version Keys in `portwatch_port_activity` (Revised Across Batches)
- `port1199|2026|10|26`: 2 distinct hashes across 2 batches
- `port1199|2026|11|12`: 2 distinct hashes across 2 batches
- `port1199|2026|11|13`: 2 distinct hashes across 2 batches
- `port1199|2026|11|17`: 2 distinct hashes across 2 batches
- `port1199|2026|11|27`: 2 distinct hashes across 2 batches
- `port1199|2026|12|17`: 2 distinct hashes across 4 batches
- `port1199|2026|1|1`: 2 distinct hashes across 2 batches
- `port1199|2026|1|15`: 2 distinct hashes across 2 batches
- `port1199|2026|1|23`: 2 distinct hashes across 2 batches
- `port1199|2026|1|25`: 2 distinct hashes across 2 batches

#### Sample Multi-Version Keys in `portwatch_chokepoint_activity` (Revised Across Batches)
- `chokepoint10|2026|10|14`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|10|1`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|10|10`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|10|14`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|10|16`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|10|27`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|11|14`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|11|2`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|11|24`: 2 distinct hashes across 2 batches
- `chokepoint11|2026|11|26`: 2 distinct hashes across 2 batches
