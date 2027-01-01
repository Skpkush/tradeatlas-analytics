# TradeAtlas — Power BI 7-Page Report Specification (PBIP / TMDL)

## How to Connect Power BI Desktop Locally
1. Ensure curated Gold Parquet exports are fresh:
   ```powershell
   .\.venv\Scripts\python powerbi\export_for_powerbi.py
   ```
2. Open **Power BI Desktop** → **File → Open report → Browse** → select `powerbi/TradeAtlas.pbip` (or connect directly to `powerbi/data/*.parquet` via **Get Data → Parquet**).
3. Run `python -m powerbi.configure_data_folder` once per clone. It sets the `DataFolder` parameter to that clone's `powerbi/data` (the pipeline also does this).
4. To deploy to **Microsoft Fabric**, push the repository to GitHub/Azure DevOps and connect your Fabric workspace to the `powerbi/` folder via **Workspace Settings → Git Integration**.

---

## Look and Feel

- **Pages**: 1440 x 900, light grey background, white rounded cards on a 12-column grid.
- **Side menu**: page buttons, then "How to read this page" in plain words and the data source.
- **Top of every page**: a title, slicers, one sentence with the main point (a DAX measure, so it follows the slicers), and five coloured headline numbers. Each number has a line under it that explains it.
- **Theme**: `powerbi/TradeAtlas.Report/StaticResources/RegisteredResources/TradeAtlas_theme.json`.
- **Colours keep one meaning**: imports blue `#1F5FBF`, exports teal `#0F9B8E`, energy orange `#E07A1F`, electronics purple `#8A4FBF`, pharmaceuticals pink `#D6336C`, context grey. The five pass a colour-blindness check. The map of suppliers on page 2 uses one colour per country.
- Change visuals in `powerbi/generate_pbir_visuals.py`, then run `python -m powerbi.generate_pbir_visuals`. The script also removes visuals it no longer defines.

## Seven Report Pages

| Page | Slicers (starting value) | Charts and tables |
| --- | --- | --- |
| 1. Executive Overview | Year (2025) | Monthly imports and exports; sector shares of both; top 8 suppliers and buyers; yearly totals |
| 2. India Trade Intelligence | Year, sector | Monthly imports by sector; 12 largest suppliers; top 8 buyers; growth by sector; yearly totals |
| 3. Supply Chain Risk (HS2) | Sector (Electronics) | HHI by year; share held by the largest suppliers; top 8 suppliers; three sectors compared; largest partner by year |
| 4. Commodity & Hormuz Impact | Benchmark (Brent) | World price; price and quantity effects (`MAR_AUG_MAIN` only); energy suppliers; imports by fuel; cost per tonne |
| 5. Maritime Disruptions | Year | Ships per day at four chokepoints; normal against disrupted; Hormuz by ship type; length of running disruptions; all events |
| 6. Engineering Operations | Dataset | Checks by dataset; downloads collected; rows; revised figures; how data is published |
| 7. Alternative Suppliers | Product (chips), supply lost (30%) | Other exporters; India's other suppliers; 10 hardest products to replace; supplier details; risk map |

Charts that compare every year, sector or product ignore the slicer that would narrow them (`visualInteractions` in `page.json`).

**Limits shown on the pages**: HHI is for whole HS2 chapters, not products. Records changed in 2023, so earlier supplier shares are not fully comparable. Energy cost changes are associated with the Hormuz disruption, not proven to be caused by it. Ships with trackers off are not counted. Exports sold elsewhere show scale, not free capacity. Page 1 starts on 2025, the latest full year: change `p1_slicer_year` once 2026 is complete.
