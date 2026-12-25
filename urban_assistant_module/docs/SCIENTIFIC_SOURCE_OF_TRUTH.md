# Scientific source of truth

One file is authoritative for each number on the site. `data/DATA_MANIFEST.json` holds the SHA-256 of each file.

| Number | Authoritative file | Field | Period |
|---|---|---|---|
| Observed land surface temperature | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | observed_lst_c | Landsat 8/9, June to August 2021–2025, median |
| Predicted baseline temperature | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | baseline_corrected_lst_c | Model fitted 2026-10-06 on the period above |
| Simulated temperature | `heat_engine/backend/engine.py` | lst_after | Hypothetical |
| Simulated change | `heat_engine/backend/engine.py` | delta = simulated − predicted baseline | Hypothetical |
| Heat priority index (HPI) | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | hpi_corrected (joined from HPI_Rank_Stability.csv) | Temperature 2021–2025, WorldPop 2025 |
| Priority class | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | hpi_tier | As the index |
| Tree cover | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | tree_fraction | ESA WorldCover v200, 2021, class 10 |
| Built-up surface | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | built_up_fraction | JRC GHSL GHS-BUILT-S, 2018 |
| Bare ground | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | bare_fraction | ESA WorldCover v200, 2021, class 60 |
| Built-up (model input) | `heat_engine/backend_inputs/data/Phase4_Extended_Dataset.csv` | built_up_wc2021 | ESA WorldCover v200, 2021, class 50 |
| Vegetation index NDVI | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | ndvi | Landsat 8/9, June to August 2021–2025, median |
| Built-up index NDBI | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | ndbi | Landsat 8/9, June to August 2021–2025, median |
| Surface reflectance (albedo) | `data/heat/Integrated_Heat_HPI_Image_Dataset_2026.csv` | albedo | Landsat 8/9, June to August 2021–2025, median |
| Slope and elevation | `heat_engine/backend_inputs/data/Phase4_Extended_Dataset.csv` | slope_deg, elevation_m | NASADEM |
| Roof share | `heat_engine/data/roof_fraction_by_cell.csv` | building_footprint_fraction | Microsoft Global ML Building Footprints, index of 2026-08-13 (pictures 2014–2024) |
| Paved share (exploratory) | `heat_engine/data/pavement_fraction_by_cell.csv` | pavement_fraction | JRC GHSL GHS-BUILT-C R2023A, road surface class |
| Land cover on the map | `data/large/DynamicWorld_Amman_CityWide.tif` | class per pixel | Dynamic World composite prepared for this project |
| Satellite picture | `data/imagery/RGB_Standardized_500_2026/UrbanSense_Sentinel2_500_RGB_Standardized.zip` | picture per cell | Sentinel-2, summer 2025 composite |
| District outline | `data/geo/osm_boundaries_amman_v1.geojson` | geometry | OpenStreetMap, 2026-12-18 |
| Corridor traffic | `traffic_model/` | speed, vehicles, travel time | Single saved SUMO runs, not live |

## Where the files come from

`heat_engine/` is an unchanged copy of the engine, model and inputs of the project Amman-Heat-Website. Its model, predictions and predictors are byte-identical to the research original.

## Datasets that must not be mixed

- **Air or surface temperature.** All temperatures are land surface temperature. No project holds air temperature.
- **WorldPop 2020 and 2025.** The heat page counts people with WorldPop 2020. The priority index uses WorldPop 2025. They answer different questions and are never combined.
- **Dynamic World and ESA WorldCover.** Tree shares used by the model and in answers are ESA WorldCover 2021. The land cover map is Dynamic World. They can disagree in the same cell: cell 58039 has 86.7 % trees in WorldCover and none in Dynamic World.
- **Built-up shares.** built_up_fraction is GHSL 2018 and is used by the tree eligibility rule. built_up_wc2021 is WorldCover 2021 and is a model input. GHSL + trees + bare ground exceed 1 in 109 cells because the sources differ.
- **Phase 8 and phase 8B-v2 scenarios.** Scenario_Cell_Level_Results.csv (290,668 rows) belongs to phase 8 and was replaced. The site never reads it.
- **'Unverified' note in DATA_SOURCES.md, section 6b.** The provenance is in the research repository: gee_scripts/07_additional_features.js names GHSL GHS_BUILT_S 2018 and ESA WorldCover v200.

## Grid check

41,524 cells of 100 m in EPSG:32636, 415.24 km². No duplicate centres. `cell_id = row × 1000 + col` holds for every cell, and longitude and latitude reproduce from the projected centres.
