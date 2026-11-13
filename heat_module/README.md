# UrbanSense-AI — Urban Heat Module

This folder contains a **curated, GitHub-friendly subset** of the team's urban heat datasets and pre-trained XGBoost model for Amman, Jordan. It is not the full raw-data archive and does not yet include training, prediction, API, or dashboard source code.

## Structure

- `data/`: a 41,524-cell, 100 m grid master dataset, heat study-area boundary, OSM-derived school and health facility point features, and the original heat-model data dictionary.
- `models/`: two serializations (`.json` and `.ubj`) of the trained XGBoost heat model; these are **alternative formats of the same model**, not two separate models.
- `documentation/`: master-dataset methodology, QA results, population / OSM QA reports, and a healthcare manual-review list.

## Primary analysis files

- `data/Amman_Heat_Master_Dataset_2026.csv`: 41,524 rows, 47 columns; original `cell_id` retained. Fields include surface temperature, model features, population, OSM school/health records and road length within grid cells. The master dataset is a derived analysis table, **not** a reconstruction of every original source feature.
- `data/Urban_GAM_SMOD_2020.geojson`: **actual urban heat study area**. Do not substitute the separate outer GAM administrative working boundary.
- `data/Amman_Schools_OSM_2026_UrbanGAM_Clipped.geojson`: OSM-derived school records clipped to the study area.
- `data/Amman_Health_Facilities_OSM_2026_UrbanGAM_Clipped.geojson`: OSM-derived healthcare facility records clipped to the study area.
- `models/final_xgboost_model.json` and `.ubj`: XGBoost model artifacts. The model uses 12 environmental/built-environment predictors, not population or OSM facility counts.

## Spatial and temporal conventions

- Study-area geometry: `Urban_GAM_SMOD_2020`; 100 m grid analyzed in EPSG:32636 (UTM 36N).
- Heat data: summer 2021–2025. Population: WorldPop modeled 2025. OpenStreetMap facilities and roads: 2026 snapshot. These are **not simultaneous observations**.
- `LST` is **land surface temperature**, not air temperature or direct human heat stress.
- In population columns, **585 cells are `NO_DATA`**. Keep them missing rather than converting them to zero. `worldpop_data_status_2025` distinguishes missing from valid zeros.
- Counts of OSM schools/healthcare facilities are **tagged records**; potential duplicates and classification problems mean these are not verified institutional counts.
- The master dataset already contains road lengths per cell but does **not** contain full street geometries; keep the raw road files in local storage unless road-line visualization or further network analysis requires them.
- No Heat Priority Score has yet been calculated. Define transparent weights, validation and sensitivity tests before publishing priorities.

## What's intentionally not uploaded

Raw national WorldPop raster, intermediate population/heat tables, original OSM road export (~55 MB), clipped road geometry (~27 MB), redundant road summary tables, and other intermediate datasets. The original archive should remain backed up locally. This package intentionally does **not** contain the complaints NLP module or frontend/backend app code.

## Using this with GitHub

Unzip this package. In the existing repository root, upload the **`heat_module` folder** (not the ZIP itself). This should merge with the existing `heat_module/` directory without deleting its `.gitkeep`. On GitHub's browser upload screen, make sure the resulting paths start with `heat_module/data/`, `heat_module/models/`, and `heat_module/documentation/` (not `heat_module/heat_module/`). Every file in this package is below the GitHub browser upload limit of 25 MiB per file.

## Data provenance / attribution

- WorldPop: https://hub.worldpop.org/ — R2025A v1 constrained, modeled 2025 population. Verify and honor its applicable citation and reuse terms.
- © OpenStreetMap contributors: https://www.openstreetmap.org/copyright — OSM data subject to ODbL terms. Maintain attribution and review obligations before publicly republishing OSM-derived databases.
- The `Urban_GAM_SMOD_2020` boundary is the team's GEE-derived study-area layer. Review provenance of its underlying sources before open publication.

See `documentation/UrbanTwin_Heat_Master_README_2026.md` and associated QA files for processing details and cautions.
