# TradeAtlas — Performance Benchmark Report

- **Executed (UTC)**: `2026-12-27T07:08:40.497452+00:00`
- **Environment**: `Windows 10`, Python `3.11.9`, DuckDB `2.0.1`
- **Methodology**: Median of 5 runs (`time.perf_counter`) on live TradeAtlas Gold & Bronze datasets.

## 1. Storage Format Benchmark (`fct_port_activity`: 80,586 rows × 29 columns)
| Format | File Size (MB) | Compression vs. JSON | Full Group-By Scan (ms) | Speedup vs. JSON |
| --- | ---: | ---: | ---: | ---: |
| NDJSON (uncompressed) | 66.15 | 1.0× | 557.9 | 1.0× |
| CSV (uncompressed) | 20.35 | 3.3× | 345.0 | 1.6× |
| **Parquet (Snappy)** | **7.31** | **9.0×** | **9.5** | **58.9×** |

## 2. Query Optimization Benchmarks
| Benchmark | Baseline (ms) | Optimized (ms) | Speedup |
| --- | ---: | ---: | ---: |
| Predicate Pushdown (`fct_port_activity` full scan vs single port + 2025+) | 9.5 | 9.0 | **1.0×** |
| Partition Pruning (Bronze Comtrade full glob vs `aggr=2/flow=M/year=2025`) | 453.0 | 10.7 | **42.4×** |
| Aggregate Mart vs. Detailed Fact (recomputing HHI on `fct_bilateral_trade` vs reading `mart_sourcing_risk`) | 10.5 | 0.9 | **12.3×** |
