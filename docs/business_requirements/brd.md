# TradeAtlas — Business Requirements Document (BRD)

## 1. Executive Summary
**TradeAtlas** is a continuously updated analytical intelligence platform that monitors global merchandise trade, sourcing-country concentration, commodity benchmark prices, and maritime supply chain disruptions.

Its primary business objective is to help procurement teams, manufacturers, business analysts, and strategic decision-makers identify sourcing dependencies, quantify concentration risk, and discover alternative sourcing markets.

## 2. Six Fundamental Business Questions
1. Which countries depend heavily on a limited number of sourcing markets?
2. Which products and industries have the highest concentration risk?
3. How are global trade relationships changing over time?
4. Which alternative sourcing countries are emerging?
5. How are commodity prices and maritime disruptions associated with trade flows?
6. How reliable, complete, and current is the underlying trade data?

## 3. Stakeholders & Analytical Requirements
| Stakeholder | Core Business Requirement | Primary Deliverable |
| --- | --- | --- |
| CEO | Global supply chain exposure | Executive Overview (Page 1) |
| CFO | Import costs & commodity price exposure | Commodity Intelligence (Page 4) |
| Procurement Manager | Sourcing-country diversification & shock exposure | Supply Chain Risk (Page 3) + Shock Simulator |
| Supply Chain Analyst | Maritime port & chokepoint disruption monitoring | Maritime Activity (Page 5) |
| Business Analyst | Country & industry trade performance | India Trade Intelligence (Page 2) |
| Strategy Team | Emerging markets & alternative sourcing screening | Alternative Markets Mart + Streamlit Explorer |
| Data Engineering Team | Reliable, reproducible, revision-aware datasets | Engineering Operations (Page 6) + dbt Docs |

## 4. Scope: MVP vs. Full Release
| Parameter | Initial MVP (Phase 0–3) | Full Release |
| --- | --- | --- |
| Reporter Countries | India (UN Comtrade code `699`; ISO/M49 `356`) | 10–20 major economies |
| Trading Partners | All available partners | All available partners |
| Historical Period | 2023–2025 | 2021–2025+ (ongoing) |
| Industrial Sectors | 3: Electronics (`HS 85`), Energy (`HS 27`), Pharmaceuticals (`HS 30`) | 6–10 sectors (+ Automotive `87`, Metals `72–76`, Agriculture) |
| HS Classification | HS4 | HS4 + selected HS6 |
| Maritime Data | Country aggregates + key ports & chokepoints | Full ports & chokepoints |
| Commodity Prices | 5–10 core benchmarks (Crude Oil, Natural Gas, Copper, Gold, etc.) | 30+ benchmarks |

## 5. Analytical Modules
- **Module 1 — Trade Performance**: Total imports/exports, trade balance, MoM/YoY growth, top partners & products, sector trends.
- **Module 2 — Sourcing Concentration**: Top-1 and Top-3 partner shares, active partner count, Herfindahl–Hirschman Index ($HHI = \sum s_i^2$), effective number of sourcing countries.
- **Module 3 — Supply Shock Simulator**: Gross exposed trade value under hypothetical partner supply reductions (explicitly caveated as gross exposure assuming constant prices and no immediate substitution).
- **Module 4 — Alternative Sourcing Screening**: Analytical ranking by export volume, growth, existing share, export stability, specialization, and data completeness.
- **Module 5 — Commodity Price Intelligence**: Monthly benchmark returns, YoY change, rolling volatility, trade unit values (caveated against product mix differences).
- **Module 6 — Maritime Disruption Intelligence**: Daily port calls & chokepoint transits, rolling baselines, anomaly detection, disruption duration, recovery time (kept distinct from customs trade which includes air/land/pipeline).
- **Module 7 — Trade Revision Intelligence**: Observed version history captured across repeated ingestion runs, revision magnitude, and reporting latency.

## 6. Phase 0 Acceptance Criteria
- [ ] All three data sources (UN Comtrade, World Bank Commodity Markets, IMF PortWatch) return usable live sample records.
- [ ] Sample Parquet files are persisted to Bronze with JSON ingestion manifests and queried via DuckDB.
- [ ] At least one dbt model compiles, runs, and passes schema tests against the local warehouse.
- [ ] The automated ingestion proof of concept executes reproducibly via CLI.

## 7. Data Attribution & Licensing Notes
- **UN Comtrade**: Attribution to United Nations Statistics Division (UNSD); subject to UN Comtrade terms of use. Free subscription provides up to 100,000 records/call and 500 calls/day; public preview provides up to 500 records/call without a key.
- **World Bank Commodity Markets ("Pink Sheet")**: Publicly available under CC BY 4.0 with attribution to the World Bank.
- **IMF PortWatch**: Publicly available via IMF PortWatch / UN Global Platform with attribution to the International Monetary Fund.
