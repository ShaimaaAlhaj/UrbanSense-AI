# Data Dictionary — Integrated Heat-HPI-Image Dataset 2026
File: `Integrated_Heat_HPI_Image_Dataset_2026.csv` · **41,524 rows (one per 100 m grid cell) × 51 columns** · CRS **EPSG:32636**.
Build: `master LEFT JOIN HPI_Rank_Stability LEFT JOIN standardized-RGB image metadata`, keyed on `cell_id`. All 41,524 Heat-Master cells are preserved; cells without imagery keep every heat/HPI field.

**Nulls are meaningful, never an assumed value:** 585 nulls on population/HPI = *population data unavailable* (NOT zero, NOT low priority); 41,024 nulls on image fields = *no image extracted* (NOT absence of a heat observation); 41,224 nulls on `rgb_brightness_screen_flag` = screen only applies to the 300 Batch-1 cells.

## Identity & geography
| Column | Type | Meaning |
|---|---|---|
| `cell_id` | int | Unique 100 m cell id (join key across all datasets) |
| `row`, `col` | int | Grid indices (100 m) |
| `x_utm`, `y_utm` | float | Cell-centre, EPSG:32636 (metres) |
| `longitude`, `latitude` | float | Cell-centre, WGS84 |
| `crs_epsg` | int | Constant 32636 (source raster/grid CRS) |
| `in_gam_boundary` | bool | Cell centre inside the Greater Amman Municipality polygon (point-in-polygon) |
| `block_2km`, `fold_2km` | str/int | Pre-built 2 km spatial block & 5-fold CV id (used for leakage-aware splits) |

## Heat — observed vs model (kept separate)
| Column | Type | Meaning |
|---|---|---|
| `observed_lst_c` | float | **Observed** land-surface temperature (Landsat JJA 2021–2025 median). Not air temp, not real-time, not a 2025 value. |
| `lst_c` | float | Duplicate of `observed_lst_c` carried from master (kept for traceability) |
| `predictor_model_lst_c` | float | XGBoost predictor model LST (model output — **do not** mix with observed) |
| `residual_trend_c` | float | Residual trend term |
| `baseline_corrected_lst_c` | float | Model baseline = predictor + residual trend (kept separate from observed) |

## Spectral & land cover (from master; not recomputed)
`ndvi`, `ndbi`, `ndmi`, `albedo`, `tree_fraction`, `bare_fraction`, `built_up_fraction` (floats). Note SWIR-derived `ndbi`/`ndmi` inherit the ~20 m effective resolution of B11/B12.

## Population
| Column | Type | Meaning |
|---|---|---|
| `worldpop_data_status_2025` | str | ESTIMATED_POSITIVE (40,937) / NO_DATA (585) / VALID_ZERO (2) |
| `population_count_2025_whole_cell` | float | WorldPop count (null where NO_DATA) |
| `population_density_2025_per_km2_whole_cell` | float | Density (null where NO_DATA) |

## Experimental HPI (from HPI_Rank_Stability — authoritative, not recomputed)
| Column | Type | Meaning |
|---|---|---|
| `hpi_eligible` | bool | True for 40,939 cells; False for 585 (population unavailable) |
| `hpi_corrected` | float | Corrected experimental HPI (null for 585 ineligible) |
| `hpi_tier` | str | Corrected tier: Critical/High/Moderate/Low/Very_Low, or `Population_Data_Unavailable` |
| `hpi_tier_v1_stored` | str | Original stored v1 tier (for comparison) |
| `hpi_scenario_lower`, `hpi_scenario_upper` | float | **Missing-population exposure scenario** (verified against `step4_hpi_sensitivity.py:283-304` and `New_Columns_Data_Dictionary.csv`). For the 585 NO_DATA cells the exposure term (weight 0.30) is unknown, so HPI is bounded by exposure=0 (lower) and exposure=1 (upper) → a fixed **30-point HYPOTHETICAL range**. For the 40,939 eligible cells **lower = upper = the point `hpi_corrected`** (population is known). **This is NOT a statistical confidence interval and NOT a certainty/robustness claim.** |
| `hpi_std_alts`, `hpi_rank_std_alts` | float | **Methodological sensitivity** — SD of the HPI value / SD of the HPI rank across the *alternative methodological configurations* (weights/LST/facility/combined). Higher = less stable. This is sensitivity, **not** independent scientific validation. Null for the 585 NO_DATA cells. |
| `always_critical_all_methods` | bool | Cell is Critical under *every* tested method (robust-critical core) |
| `always_top10pct_all_methods` | bool | Cell in top-10% under *every* tested method |
| `hpi_population_status` | str | Population status as recorded in the HPI table |

> **Four distinct concepts — do not conflate (enforced in `heat_retrieval.py`):**
> 1. **Corrected baseline HPI** (`hpi_corrected`) — the point priority value.
> 2. **Missing-population scenario** (`hpi_scenario_lower/upper`) — hypothetical exposure range for NO_DATA cells only; collapses to the point value for eligible cells; **not** a confidence interval.
> 3. **Methodological sensitivity** (`hpi_std_alts`, `hpi_rank_std_alts`, `always_*_all_methods`) — how much the index moves under alternative design choices.
> 4. **Independent scientific validation** — **has NOT been performed.** A collapsed scenario range (lower = upper) therefore means *population is known*, **not** that the HPI is certain or validated.

## Satellite image linkage (500 imaged cells; null elsewhere)
| Column | Type | Meaning |
|---|---|---|
| `image_available` | bool | True for exactly 500 cells (200 pilot + 300 Batch-1) |
| `image_source` | str | `existing_pilot` / `batch1_new` |
| `rgb_archive` | str | Standardized display archive (`UrbanSense_Sentinel2_500_RGB_Standardized.zip`) |
| `rgb_internal_path` | str | Path to the 224×224 RGB inside that archive |
| `multispectral_source_zip` | str | Source archive holding the 6-band NPZ (pilot zip **or** Batch-1 zip) |
| `multispectral_internal_npz_path` | str | Path to the `[6,32,32]` NPZ inside that archive |
| `rgb_display_range_max` | float | 0.6 (standardized display stretch) |
| `rgb_interpolation` | str | `bilinear` (224 px is interpolated from 32 px native) |
| `rgb_display_review_flag` | bool | True for the 3 visual-review cells (65193, 83267, 179219) |
| `rgb_brightness_screen_flag` | bool | Batch-1 brightness screen (42 flagged; null for pilot) |
| `image_quality_status` | str | `OK` (458) / `BRIGHTNESS_SCREEN_FLAG` (39) / `VISUAL_REVIEW` (3) / `NO_IMAGE` (41,024) |
| `satellite_composite_period` | str | "summer 2025 median composite" — **REPORTED** by pilot, not embedded in the GeoTIFF |
| `satellite_provenance` | str | Source raster + band/resolution provenance |
| `caption_status` | str | `not_generated` (no captions exist yet) |

## Companion files
- `Cell_to_Area_Lookup.csv` — municipal membership only (see QA report §A3).
- `MapReady_Cells_LST_HPI.csv` — compact per-cell LST/HPI for mapping (41,524 rows).
- `Image_Points_500.geojson` — the 500 imaged cells as WGS84 points (small).
- `heat_retrieval.py` — tested retrieval functions · `Retrieval_Function_Tests.md` — their verified output.
