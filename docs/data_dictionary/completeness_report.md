# TradeAtlas — Source Data Coverage Audit & Completeness Report

- **Generated (UTC)**: `2026-12-30T07:06:47.331997+00:00`

## 1. Per-Domain Gold Modelling Gate
*`NOT_PUBLISHED` partitions do not block any gate, but remain eligible for re-polling on subsequent runs.*

| Domain | Gate | Total | VERIFIED | EXTRACTED_UNVERIFIED | NOT_PUBLISHED | TRUNCATED | FAILED | PENDING | Blockers |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `maritime` | **APPROVED** | 12 | 12 | 0 | 0 | 0 | 0 | 0 | None |
| `commodity` | **APPROVED** | 1 | 1 | 0 | 0 | 0 | 0 | 0 | None |
| `trade_hs2` | **APPROVED** | 172 | 164 | 0 | 8 | 0 | 0 | 0 | None |
| `trade_hs4_energy` | **APPROVED** | 68 | 68 | 0 | 0 | 0 | 0 | 0 | None |
| `trade_hs4` | **BLOCKED** | 144 | 0 | 0 | 8 | 0 | 0 | 136 | 136 PENDING partition(s); 0 VERIFIED partitions |
| `trade_hs6` | **BLOCKED** | 144 | 0 | 0 | 8 | 0 | 0 | 136 | 136 PENDING partition(s); 0 VERIFIED partitions |
| `trade_annual` | **APPROVED** | 155 | 155 | 0 | 0 | 0 | 0 | 0 | None |

## 2. Unified Bronze Inventory & Totals (Single SQL Query)
*Includes all 4 fact sources and all 11 reference tables (resolving the prior 86-row discrepancy where `comtrade_flows`, `comtrade_qty_units`, `comtrade_customs`, and `comtrade_mot` were omitted from the summary query).*

| Dataset | Total Bronze Rows | Unique `_record_hash` | Batches | Source Fields Preserved |
| --- | ---: | ---: | ---: | ---: |
| `comtrade` | 60,253 | 59,976 | 233 | 47 |
| `comtrade_annual` | 29,588 | 29,588 | 155 | 49 |
| `world_bank` | 289,396 | 95,203 | 7 | 6 |
| `portwatch_port_activity` | 81,086 | 80,586 | 8 | 30 |
| `portwatch_chokepoint_activity` | 61,540 | 61,040 | 8 | 21 |
| `reference_comtrade_reporters` | 256 | 256 | 1 | 11 |
| `reference_comtrade_partners` | 310 | 310 | 1 | 11 |
| `reference_comtrade_hs` | 8,262 | 8,262 | 1 | 7 |
| `reference_comtrade_flows` | 10 | 10 | 1 | 3 |
| `reference_comtrade_qty_units` | 41 | 41 | 1 | 4 |
| `reference_comtrade_customs` | 17 | 17 | 1 | 3 |
| `reference_comtrade_mot` | 18 | 18 | 1 | 3 |
| `reference_comtrade_availability` | 752 | 188 | 4 | 22 |
| `reference_hs_correspondence` | 26,883 | 26,883 | 2 | 8 |
| `reference_portwatch_ports` | 2,071 | 2,071 | 1 | 24 |
| `reference_portwatch_chokepoints` | 28 | 28 | 1 | 24 |
| **GRAND_TOTAL** | **560,511** | **364,477** | **426** | — |

## 3. Coverage Registry Summary (6-State Taxonomy)
| Source | Total | VERIFIED | EXTRACTED_UNVERIFIED | NOT_PUBLISHED | TRUNCATED | FAILED | PENDING | Upstream Expected | Extracted Rows | Unique Hashes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `comtrade` | 528 | 232 | 0 | 24 | 0 | 0 | 272 | DA-Verified | 59,976 | 59,976 |
| `comtrade_annual` | 155 | 155 | 0 | 0 | 0 | 0 | 0 | 29,588 | 29,588 | 29,588 |
| `portwatch_chokepoint_activity` | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 61,040 | 61,040 | 61,040 |
| `portwatch_port_activity` | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 80,586 | 80,586 | 80,586 |
| `reference` | 11 | 11 | 0 | 0 | 0 | 0 | 0 | 32,471 | 32,471 | 32,471 |
| `world_bank` | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 57,013 | 57,013 | 57,013 |

## 4. UN Comtrade HS2 Independent Verification (Data Availability + Partner-Sum Check)
- **Upstream Published Periods (`getDa`, >=202101)**: 68 (`202101` to `202608`, latest release: `2026-10-30T20:51:29.82`)
- **Missing Published Periods**: None
- **Partner Sum == World Total (`partnerCode=0`) Check**: **408 / 408** `period × flow × chapter` cells passed (tolerance: 0.01% or $1)
- **Reconciliation Exceptions**: 0
- **Energy HS4 Partner Sum == World Total Check**: **272 / 272** cells passed

### Classification Code (`classificationCode`) by Period Range (India `699`)
| Classification | Min Period | Max Period | Distinct Months | Unique Records |
| --- | --- | --- | ---: | ---: |
| `H5` | 202101 | 202203 | 15 | 12,967 |
| `H6` | 202204 | 202608 | 53 | 47,009 |

## 5. World Bank Commodity Markets Freshness & Coverage
- **Date Range**: `1960-01-01` to `2026-11-01` (803 months × 71 commodities)
- **Latest Unique Observations**: 57,013 (50,587 non-null, 6,426 missing preserved as `NULL`)
- **Freshness Check (<= 2 months lag)**: **PASS** (lag = 1 months)

## 6. Business-Key Grain Uniqueness & Multi-Version History
*`_record_hash` is computed strictly over the validated source record payload and excludes `_batch_id`, `_source_name`, and `_extracted_at_utc`.*

| Source | Business Key Columns | Distinct Keys | Total Bronze Rows | Within-Batch Key Dups | Keys With Multiple Versions |
| --- | --- | ---: | ---: | ---: | ---: |
| `comtrade` | `reporterCode, partnerCode, COALESCE(partner2Code, 0), period, flowCode, cmdCode, COALESCE(customsCode, 'C00'), COALESCE(motCode, 0)` | 59,976 | 60,253 | 0 | 0 |
| `world_bank` | `price_month, commodity_name` | 57,013 | 289,396 | 0 | 38,190 |
| `portwatch_port_activity` | `portid, year, month, day` | 80,586 | 81,086 | 0 | 0 |
| `portwatch_chokepoint_activity` | `portid, year, month, day` | 61,040 | 61,540 | 0 | 0 |

#### Sample Multi-Version Keys in `world_bank` (Revised Across Batches)
- `1960-01-01|Aluminum`: 2 distinct hashes across 5 batches
- `1960-01-01|Banana, US`: 2 distinct hashes across 5 batches
- `1960-01-01|Barley`: 2 distinct hashes across 5 batches
- `1960-01-01|Beef **`: 2 distinct hashes across 5 batches
- `1960-01-01|Chicken **`: 2 distinct hashes across 5 batches
- `1960-01-01|Cocoa`: 2 distinct hashes across 5 batches
- `1960-01-01|Coffee, Arabica`: 2 distinct hashes across 5 batches
- `1960-01-01|Coffee, Robusta`: 2 distinct hashes across 5 batches
- `1960-01-01|Copper`: 2 distinct hashes across 5 batches
- `1960-01-01|Cotton, A Index`: 2 distinct hashes across 5 batches
