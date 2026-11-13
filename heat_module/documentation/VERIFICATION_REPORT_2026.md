# UrbanSense-AI Heat Module — File Verification (2026-11-14)

This is a **file/consistency audit**, not independent ground-truth validation of GIS layers or machine-learning predictions.

- Original source archive: `nlp project(1).zip` (user uploaded).
- Every packaged data/model/QA item matches the corresponding source archive member byte-for-byte (SHA-256 comparison).
- Existing package ZIP CRC check: passed for all entries.
- Master: 41,524 rows, 47 columns, 41,524 unique `cell_id` values.
- Population: 40,937 `ESTIMATED_POSITIVE`, 2 `VALID_ZERO`, 585 `NO_DATA`; NO_DATA counts remain blank, not zero.
- Sums of OSM record counts: schools 237; healthcare 107 (70 hospital-tagged, 36 clinic-tagged, 1 centre-tagged). These are unverified OSM record counts.
- Road length sum: 6,793,050.41 m over 36,250 cells.
- Study area GeoJSON: 1 MultiPolygon feature; school GeoJSON: 237 points; health GeoJSON: 107 points.
- Both original XGBoost `.json` and `.ubj` files load in xgboost 3.1.3, contain 12 predictors and 500 boosting rounds.
- No actual code for prediction, training, frontend/backend, or heat-priority scoring is included in this curated upload.

## Interpretation cautions

- Heat values represent *land surface temperature*, not 2 m air temperature or measured personal heat exposure.
- Population is a model-derived WorldPop estimate, not official city census counts.
- Facility coordinates, duplicates, and OSM hospital/clinic classifications still require manual review; no field validation is claimed.
- Road length is the sum of overlapping mapped OSM way segments and is not necessarily unique road-kilometres.
- The master table combines 2021–2025 heat information with 2025 modeled population and 2026 OSM snapshots.
- Original/raw datasets are intentionally not included. Keep the original full archive backed up offline.
