# Data Sources

This document records every external dataset and literature source used by the
cool-roof scenario module (`backend/engine.py`, "COOL-ROOF SCENARIO" section),
the population-exposure layer (`backend/engine.py`, "POPULATION EXPOSURE
LAYER" section), and the provenance status of the model predictors it relies
on. It exists
because an earlier revision of this module cited sources from memory without
verifying them against primary documents. Every entry below was checked
against a primary or official source during this revision; where something
could not be verified, that is stated explicitly rather than guessed.

A machine-readable version of the same records is in
[`data_sources_manifest.json`](data_sources_manifest.json).

Field "unknown / not documented" means exactly that -- it is not a placeholder
for a value I did not bother to look up, it is the honest answer after
checking.

---

## 1. Microsoft Global ML Building Footprints (Jordan region)

| Field | Value |
|---|---|
| Title | Global ML Building Footprints |
| Publisher | Microsoft (Bing Maps team) |
| Landing page | https://github.com/microsoft/GlobalMLBuildingFootprints |
| Dataset index (machine-readable) | https://bfppub.blob.core.windows.net/$web/2026-08-13/dataset-links.csv |
| Exact download URLs used | See `data_sources_manifest.json` -> `microsoft_building_footprints.tiles[].url` (4 quadkey tiles: 122112232, 122112233, 122130010, 122130011, `RegionName=Jordan`) |
| Version / release date | Index dated 2026-08-13 (per the dataset-links.csv filename path); underlying detections are from Bing Maps imagery 2014-2024 (Maxar, Airbus, IGN France) |
| Access date | 2026-10-23 |
| Licence | CDLA Permissive 2.0 (per the GitHub repository) |
| Attribution / redistribution terms | CDLA Permissive 2.0 permits redistribution and derivative works; attribute "Microsoft" as the source per the licence text |
| Original CRS | EPSG:4326 (WGS84 lon/lat), per the repository documentation |
| Original resolution / format | Vector building polygons, line-delimited GeoJSON compressed as `.csv.gz`, partitioned by Bing Maps quadkey |
| Coverage evidence | Jordan is explicitly listed as a `RegionName` in the official `dataset-links.csv` index (29 Jordan quadkey tiles total; 4 identified as covering Amman's study-area bounding box, lon 35.7739-36.0834, lat 31.8107-32.0766, computed from `Final_Baseline_LST_Predictions.csv`) |
| Local filename(s) + SHA-256 | See `data_sources_manifest.json` -> `microsoft_building_footprints.tiles[].local_path` / `.sha256` |
| Detection method | Deep-learning semantic segmentation of aerial/satellite imagery followed by polygonization (per repository documentation); NOT a cadastral or survey dataset |
| Processing script | `scripts/build_roof_fraction.py` (see Section "Building-footprint pipeline" below) |
| Derived outputs | `data/roof_fraction_by_cell.csv` (if the pipeline completed -- see that section for status) |
| Limitations / fitness for use | ML-detected footprints, not surveyed; may miss small or occluded structures, may merge adjacent buildings, and roof **polygon area is not the same as roof PLAN area for sloped/complex roofs photographed near-nadir** (orthophoto foreshortening). Detection vintage varies by tile (2014-2024) and is not necessarily contemporaneous with the ESA WorldCover 2021 built-up layer or the LST imagery used elsewhere in this project. |
| Citation | Microsoft. *Global ML Building Footprints* [data set]. https://github.com/microsoft/GlobalMLBuildingFootprints |

---

## 2. Akbari, Rose & Taha (2003) -- Sacramento land-cover study

| Field | Value |
|---|---|
| Title | Analyzing the land cover of an urban environment using high-resolution orthophotos |
| Authors | Hashem Akbari, Leanna S. Rose, Haider Taha |
| Publisher / journal | *Landscape and Urban Planning*, Volume 63, Issue 1, pp. 1-14 |
| Year | 2003 |
| DOI | https://doi.org/10.1016/S0169-2046(02)00165-2 |
| Access date | 2026-10-23 (summary verified via publisher/LBNL public pages; full text not downloaded -- paywalled journal article) |
| Licence | Copyright Elsevier; used here only as a citation for publicly reported summary statistics, not for text/figure reproduction |
| What it measures | Orthophoto-interpreted (aerial imagery, ~1998-2002) land cover of Sacramento, CA, broken down **by land-use type**, denominator = **total land area** (roof + paved + vegetation + other, summing to 100%) -- NOT a fraction of impervious/built-up surface alone |
| Reported figures used here | Downtown core: 23% roof / 41% paved / 30% vegetation. Residential: ~20% roof / ~28% paved / ~36% vegetation. Industrial, office and commercial fall between these (see `data_sources_manifest.json` for the full per-category table as reported in secondary summaries of this paper; the primary article was not re-derived from, only its commonly-reported summary table) |
| Derived (NOT directly reported) figure used in this project | Roof as a fraction of impervious surface alone = roof / (roof + paved), computed from the table above: ~36% (downtown), ~42% (residential). This division was performed by this project, not published by the source -- flagged as derived in `backend/engine.py`'s COOL-ROOF SCENARIO docstring. |
| Coverage | Sacramento, CA, USA only |
| Limitations / fitness for use | US Sunbelt/Mediterranean-climate city, low-rise/mixed urban form, imagery from 1998-2002. Transfer to Amman's semi-arid Middle Eastern urban fabric (denser masonry construction, narrower streets, flat roofs, courtyard typology) is **not validated** -- used here only as the best available published estimate, not a locally verified figure. |
| Citation | Akbari, H., Rose, L.S., & Taha, H. (2003). Analyzing the land cover of an urban environment using high-resolution orthophotos. *Landscape and Urban Planning*, 63(1), 1-14. https://doi.org/10.1016/S0169-2046(02)00165-2 |

---

## 3. Rose, Akbari & Taha (2003) -- Houston companion report

| Field | Value |
|---|---|
| Title | Characterizing the Fabric of the Urban Environment: A Case Study of Greater Houston, Texas |
| Authors | Leanna S. Rose, Hashem Akbari, Haider Taha |
| Publisher | Lawrence Berkeley National Laboratory |
| Report number | LBNL-51448 |
| Year | 2003 |
| Access date | 2026-10-23 (citation and role verified via the EPA compendium's own endnote 1; full report text not independently fetched) |
| What it measures | Companion study to source #2 above, same methodology, applied to Greater Houston, TX |
| Role in this project | This report is the primary source **underlying** the "roofs = 20-25% of urban land cover" figure that the US EPA compendium (source #4) reproduces for Houston -- it is part of the SAME Lawrence Berkeley National Laboratory Heat Island Group research programme as source #2, not an independent study. Both are cited together here so that figure is not mistakenly presented as two independent corroborating sources. |
| Citation | Rose, L.S., Akbari, H., & Taha, H. (2003). *Characterizing the Fabric of the Urban Environment: A Case Study of Greater Houston, Texas*. Paper LBNL-51448. Lawrence Berkeley National Laboratory, Berkeley, CA. |

---

## 4. US EPA (2008) -- Reducing Urban Heat Islands: Compendium of Strategies, Cool Roofs chapter

| Field | Value |
|---|---|
| Title | Reducing Urban Heat Islands: Compendium of Strategies -- Cool Roofs |
| Publisher | U.S. Environmental Protection Agency, Office of Atmospheric Programs |
| Year | 2008 (draft) |
| URL (fetched and read in full for this revision) | https://www.epa.gov/sites/default/files/2017-05/documents/reducing_urban_heat_islands_ch_4.pdf |
| Landing page | https://www.epa.gov/heatislands/heat-island-compendium |
| Access date | 2026-10-23 (PDF fetched and read directly, not taken from a secondary summary) |
| Licence | US Government work, public domain |
| Figures used in this project | (a) p.1, Figure 1: roof cover 20-25% across Salt Lake City (~22%), Sacramento (~20%), Houston (~21%) and Chicago (~25%), data from 1998-2002, denominator = total land cover -- cited in source #1's endnote as coming from source #3 above (the Houston LBNL report), i.e. the SAME research programme, not independent corroboration. (b) Section 1.2 "Solar Reflectance": "Traditional roofing materials have low solar reflectance of 5 to 15 percent... The coolest roof materials have a high solar reflectance of more than 65 percent" -- used in this project as the basis for `COOLROOF_PHYSICAL_MAX_REFLECTANCE_INCREASE_PP = 85.0` (a real coating going from a dark ~5% baseline to a best-in-class ~90% reflectance is an ~85 percentage-point increase; see Table 5 in the same chapter, which lists ENERGY STAR qualifying reflectance of 65%+ for low-sloped roofs). |
| Limitations / fitness for use | US-specific; the 20-25% land-cover figure is NOT a built-up/impervious-denominator figure and must not be read as one (see source #1/#2 for the corrected, derived denominator). The reflectance figures (5-15% traditional, up to ~90% best cool coatings) are product-physics facts, not land-cover statistics, and are more directly transferable. |
| Citation | U.S. Environmental Protection Agency. (2008). "Cool Roofs." In: *Reducing Urban Heat Islands: Compendium of Strategies*. Draft. https://www.epa.gov/heatislands/heat-island-compendium |

---

## 5. ESA WorldCover 10 m 2021 v200 (pre-existing project input, re-verified here)

| Field | Value |
|---|---|
| Title | ESA WorldCover 10 m 2021 v200 |
| Authors | Zanaga, D., Van De Kerchove, R., Daems, D., De Keersmaecker, W., Brockmann, C., Kirches, G., Wevers, J., Cartus, O., Santoro, M., Fritz, S., Lesiv, M., Herold, M., Tsendbazar, N.E., Xu, P., Ramoino, F., Arino, O. |
| Publisher | European Space Agency / VITO / Zenodo |
| Year | 2022 |
| DOI | https://doi.org/10.5281/zenodo.7254221 |
| Landing page | https://worldcover2021.esa.int/ |
| Access date | 2026-10-23 (citation verified; this project's existing `built_up_wc2021` column predates this audit and was not re-downloaded) |
| Licence | CC BY 4.0 |
| Original resolution | 10 m, derived from Sentinel-1 (radar) and Sentinel-2 (optical) |
| Role in this project | Source of the `built_up_wc2021` predictor (confirmed via `backend_inputs/notebooks` markdown: "وفق WorldCover 2021 (10 م)"). This is the denominator that `COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP` is applied to. |
| Open question flagged by this audit | Whether WorldCover's satellite-classified "built-up" land-cover class (source #1-4 above were derived from direct orthophoto interpretation, a different sensor/method/era) corresponds closely enough to Akbari et al.'s orthophoto-interpreted "impervious surface" category to transfer a roof-share ratio between them. **Not verified either way** -- flagged as an open assumption in `backend/engine.py`. |
| Citation | Zanaga, D., Van De Kerchove, R., Daems, D., De Keersmaecker, W., Brockmann, C., Kirches, G., Wevers, J., Cartus, O., Santoro, M., Fritz, S., Lesiv, M., Herold, M., Tsendbazar, N.E., Xu, P., Ramoino, F., Arino, O. (2022). ESA WorldCover 10 m 2021 v200. https://doi.org/10.5281/zenodo.7254221 |

---

## 6. `albedo` predictor -- Phase 4A provenance (resolved 2026-10-24, user-supplied archive)

**Update:** the Phase 4A archive (`phase4a_outputs.zip`, supplied directly by the user on 2026-10-24; not independently located online) was inspected. This replaces the earlier "not documented" status below with what the archive actually contains, and separates that from what remains unverified.

| Field | Value |
|---|---|
| Archive | `phase4a_outputs.zip`, 13,509,910 bytes, supplied 2026-10-24. Extracted to `raw_data/phase4a_outputs/`. Contains 17 files: `Phase4_New_Predictor_Metadata.csv`, `GEE_Extraction_Raw.csv`, `Phase4_Extended_Dataset.csv`, `Landsat_Sampling_Diagnostics.csv`/`.png`, `New_Predictor_Contribution.csv`, model-fit/diagnostic CSVs and PNGs (fold metrics, semivariograms, residual maps, Moran's I). **No extraction script, GEE code export, or notebook is present** -- the archive is outputs only, confirmed by direct file listing before extraction. |
| What the metadata documents (`Phase4_New_Predictor_Metadata.csv`, read directly, verbatim) | `albedo,Landsat 8/9 C2 L2 SR (USGS) via GEE,JJA 2021-2025,30 m,"Liang (2001) shortwave: 0.356*B2 + 0.130*B4 + 0.373*B5 + 0.085*B6 + 0.072*B7 - 0.0018 (SR reflectance); per-pixel median; 100 m cell mean of 20 m sub-samples",unitless (0-1),...,mean of 5x5 nearest-neighbour samples at 20 m (30 m median composite)`. Reported stats: min=0.1012, P01=0.1606, median=0.2411, P99=0.3730, max=0.5450. |
| What was independently confirmed by this project (not just the metadata's claim) | (1) **Value identity, re-verified**: `GEE_Extraction_Raw.csv`'s `albedo` column (41,524 rows, unique `cell_id`) is **byte-identical** (max abs diff = 0.0) to the archive's own `Phase4_Extended_Dataset.csv`, which is in turn **byte-identical** (max abs diff = 0.0, all 41,524 cells) to this project's deployed `backend_inputs/data/Phase4_Extended_Dataset.csv`. So whatever process produced these numbers, the website's predictor data is confirmed to be exactly that output, not a separately-altered copy. (2) **No raw Landsat bands are present** in the archive (`GEE_Extraction_Raw.csv` has only the final `albedo` value, not B2/B4/B5/B6/B7 reflectance) -- so the arithmetic itself (did `0.356*B2 + ...` actually get computed correctly from real band values) **cannot be independently recomputed from this archive**; only the metadata's *description* of the formula, and the resulting values' internal consistency, are confirmed. |
| Original GEE extraction code | **Found** (2026-10-25) in the separate research repository: `Amman_Heat_Twin_GitHub/notebooks/04_physical_predictors_and_data_diagnostics.ipynb`, SHA-256 `5838d8a9724a65af4f288f60b4f5845953a1bf3b22cf6efee48d21bf5ea1d2b6`. The extraction code itself is that notebook's code cell at index 6 (under the markdown header "## 2. Earth Engine Extraction" at cell index 5); the grid/CRS setup it depends on is at cell index 4. Reading it required no authentication, GEE account, or special access -- it is a local file already present on this machine. See "Current status" below the table for what reading that code confirmed. Only a hypothetical LIVE re-execution of its `ee.data.computePixels` calls against the real Earth Engine service would need GEE credentials -- not attempted in this session (see below), and this is an availability/bandwidth matter, not a permissions one, since every collection used is a public GEE asset. |
| **Verification of the formula's applicability to Landsat 8/9 OLI against primary/official sources** | See the dedicated finding below -- this uncovered a genuine, documented methodological question, not present in the archive's own self-description. |
| Citation (as stated in the metadata; primary paper not re-derived from by this project) | Liang, S. (2001). Narrowband to broadband conversions of land surface albedo I: Algorithms. *Remote Sensing of Environment*, 76(2), 213-238. https://doi.org/10.1016/S0034-4257(00)00205-4 (confirmed title/journal/volume/pages via ADS: https://ui.adsabs.harvard.edu/abs/2001RSEnv..76..213L/abstract -- abstract text itself could not be fetched in this session, so this is a bibliographic confirmation, not a read of the abstract). |

### Current status (as of 2026-10-25) -- read this first

One unambiguous summary, so a reader never has to reconstruct "what do we currently believe" by
sequencing multiple dated correction notes below:

- The `albedo` predictor is Landsat 8/9 Collection 2 Level 2 **surface reflectance** (official USGS
  scale/offset 0.0000275/-0.2 applied before the formula), JJA 2021-2025 per-pixel median, run through
  Liang (2001) Equation 11's shortwave coefficients. This is **code-confirmed** (not just metadata-asserted)
  by reading `Amman_Heat_Twin_GitHub/notebooks/04_physical_predictors_and_data_diagnostics.ipynb` directly.
- Applying Equation 11 to atmospherically-corrected surface reflectance is **consistent with Liang (2001)'s
  own stated design** (verified against the primary source's own text, printed p.226-227 and p.236) -- an
  earlier (2026-10-24) claim that this was a TOA/SR "mismatch" was checked against that primary source and
  found to be **wrong**; it has been superseded and is kept below only as dated correction history, not as a
  current finding.
- Two narrower, still-genuine approximations remain open and are **not** resolved by the above: (1) Liang
  (2001)'s formula formally takes hemispherical narrowband *albedo*, while Landsat SR is a *directional*
  reflectance -- equal only under a Lambertian assumption Liang's own paper flags as an approximation, not
  independently quantified for Amman; (2) the TM/ETM+-derived coefficients are applied to OLI's
  spectrally-close-but-not-identical bands, a literature-precedented approximation, not an
  independently-recalibrated transfer.
- **Not performed, and not claimed as performed:** a live re-execution of the notebook's Earth Engine calls
  to verify the per-pixel arithmetic bit-for-bit. This would need a free-tier GEE account/credentials (all
  collections used are public assets, so this is an access-setup matter, not a permissions-denial one) and
  was out of scope for this session, which verified the code's logic and the official scaling constants by
  direct reading instead. This project does **not** claim causal validation of the model from any
  reproduction check passing (see the model-selection notes in the research repository's own README) --
  reproduction confirms numerical consistency with a documented methodology, not a real-world causal effect.

### History: correction made 2026-10-25 -- the GEE extraction code was NOT "unavailable", it was in the research repository, unchecked

The 2026-10-24 entries above (and the engine.py docstring, before this correction) stated the original GEE
extraction script/notebook was unavailable and that only the archive's metadata description and numeric
outputs could be checked. **This was wrong because the wrong location was searched.** The user-supplied
`phase4a_outputs.zip` archive genuinely contains outputs only (confirmed again: 17 files, no notebook) --
but the separate research repository (`Amman_Heat_Twin_GitHub`, the project's data-science/modelling
directory, distinct from this website repository) contains `notebooks/04_physical_predictors_and_data_
diagnostics.ipynb`, titled "Phase 4A" in its own first markdown cell, which **does** contain the actual
executable extraction code, with stored run output embedded in the notebook from a prior execution
(its own printed log, `"GEE extraction done in 154s; columns: [...]"`, lists exactly the columns found in
this project's `GEE_Extraction_Raw.csv`).

Reading that code (Section 2, "Earth Engine Extraction") directly, rather than relying on the
`Phase4_New_Predictor_Metadata.csv` text description, the extraction details asked for by this audit are
now **code-confirmed**, not just metadata-asserted:

| Detail | Code-confirmed value |
|---|---|
| Source collections | `LANDSAT/LC08/C02/T1_L2` merged with `LANDSAT/LC09/C02/T1_L2` (Collection 2, Level 2) |
| SR scaling/offset | `SR_B2,B4,B5,B6,B7` x 0.0000275 + (-0.2) -- the official USGS Collection 2 L2 factors, applied **before** the Liang (2001) formula, confirming the formula runs on atmospherically-corrected surface reflectance, not raw DN or TOA radiance |
| Band mapping | OLI B2=blue, B4=red, B5=NIR, B6=SWIR1, B7=SWIR2 -- matches Liang (2001) Eq.11's a1(blue)/a3(red)/a4(NIR)/a5(SWIR1)/a7(SWIR2) assignment |
| Cloud/saturation/QA masking | `QA_PIXEL` bits 0-5 (fill, dilated cloud, cirrus, cloud, cloud shadow, snow) all zero; `QA_RADSAT == 0`; additionally SR values sanity-checked in [0,1] and reconstructed LST sanity-checked in (-20, 80) degC before a pixel counts as valid |
| Dates / temporal aggregation | JJA (Jun-Aug) calendar filter, 2021-2025, per-pixel temporal **median** composite (`col.select("ALBEDO").median()`) |
| Sampling / spatial aggregation | 20 m sub-grid, 5x5 sub-samples per 100 m cell, simple mean of unmasked sub-samples (a cell is NaN only if all 25 are masked) -- an approximation of an area-weighted mean, not an exact one |
| CRS / grid alignment | EPSG:32636; grid origin/resolution derived directly from this project's own baseline `x_utm`/`y_utm` (not a separately assumed grid), cross-checked against `longitude`/`latitude` via `pyproj` before extraction (max error <1e-4 deg) |
| Missing-value handling | No imputation; a predictor is left `NaN` for a cell only if every one of its 25 sub-samples was masked; the notebook asserts <5% missingness per new predictor and a strict one-to-one merge back onto the 41,524-cell baseline |

One genuine imprecision was found in the metadata's own description while reading the code: `Phase4_New_
Predictor_Metadata.csv` calls the GHSL building-height aggregation an "area-weighted mean", but the code
samples GHSL's native 100 m Mollweide raster on a 20 m sub-grid with no explicit `.reproject()`/
`.resample('bilinear')` call, so Earth Engine's default **nearest-neighbour** resampling applies. This
affects `building_height_ghsl2018` only (not `albedo`, which is derived straight from Landsat at its own
native 30 m resolution with no cross-CRS resampling step), and is a minor precision point, not a
methodology error.

**What is still not verified, even with the code in hand:** the notebook calls live Earth Engine
(`ee.data.computePixels`) rather than reading cached raw band values from a file, so the exact per-pixel
arithmetic cannot be re-executed and checked bit-for-bit without Google Earth Engine access. All
collections used (`LANDSAT/LC08|LC09/C02/T1_L2`, `ESA/WorldCover/v200`, `JRC/GHSL/P2023A/GHS_BUILT_H/2018`)
are public GEE assets -- a free-tier GEE account linked to a Google Cloud project would be sufficient to
re-run it, but no such credentials were available in this session, so this remains an open, disclosed gap
rather than something silently assumed resolved. This correction does not change any predictor value or
retrain the model; it only corrects what was previously, incorrectly, reported as an unavailable/
unreadable source.

### History: correction made 2026-10-24 -- the "TOA-vs-surface-reflectance mismatch" finding was WRONG (superseded, kept for traceability only)

An earlier revision of this document claimed Liang (2001)'s coefficients were calibrated against top-of-atmosphere (TOA) reflectance, making their application to Landsat surface reflectance (SR) in Phase 4A a methodological mismatch. **This was independently re-checked against the primary source (the actual Liang 2001 paper, not a secondary description of it) and found to be incorrect.** The error, what the evidence actually shows, and the corrected (narrower, still genuine) open question are below. The wrong claim is struck through rather than deleted outright, so the correction is traceable.

**The error, precisely:** the earlier revision read He, T., Liang, S., et al. (2018), *Remote Sensing of Environment* 204:181-196, https://doi.org/10.1016/j.rse.2017.10.031 (fetched and read in full; local copy `raw_data/phase4a_outputs/unified_albedo_paper_text.txt`), which describes a TOA-input method, and incorrectly treated that as describing the SAME method as Liang (2001). It is not. He et al. (2018) itself attributes the TOA-input method to a **different, earlier paper**, verbatim: *"Liang et al. (1999) proposed a statistical method, the so-called direct estimation approach, to estimate surface albedo directly from TOA reflectance without requiring atmospheric correction."* (He et al. 2018, Section 2, around p.183 of the printed article). "Liang et al. 1999" and "Liang (2001)" are different publications. The earlier revision conflated them.

**What Liang (2001) itself says, read directly from the primary source:**

> Liang, S. (2001). "Narrowband to broadband conversions of land surface albedo I: Algorithms." *Remote Sensing of Environment*, 76(2), 213-238. https://doi.org/10.1016/S0034-4257(00)00205-4. Full text obtained from the NASA-hosted copy: https://misr.jpl.nasa.gov/media/documents/ShunlinLiang2000-RSE.pdf (fetched and read in full, 26 pages; local copy `raw_data/phase4a_outputs/liang2001_full_text.txt`).

- **Equation 11, printed p.227** (verbatim, OCR'd from the PDF, operators lost in extraction but coefficients intact): `ashort = 0.356·a1 + 0.130·a3 + 0.373·a4 + 0.085·a5 + 0.072·a7 − 0.0018` -- this is an **exact match**, coefficient for coefficient, to what Phase 4A's metadata labels "Liang (2001) shortwave." The `a1, a3, a4, a5, a7` terms are TM/ETM+ band numbers (blue, red, NIR, SWIR1, SWIR2 respectively) -- the same spectral bands Phase 4A's OLI-numbered B2/B4/B5/B6/B7 correspond to under OLI's own (different) band-numbering convention.
- **Text immediately preceding Eq. 11, printed p.226-227** (verbatim): *"...by performing the atmospheric correction procedure (e.g., Liang et al., 1997), **the equations presented in this study are only suitable for surface spectral albedos.**"*
- **Discussion section, printed p.236** (verbatim, the exact passage the user pointed to): *"All formulae discussed earlier are only suitable for converting land surface narrowband albedos to broadband albedos. **The satellite TOA narrowband observations need to be converted into surface albedos through the atmospheric correction procedure.** ... For AVHRR and TM/ETM+ users, an atmospheric correction procedure needs to be applied although it is not trivial."*
- **The same paragraph explicitly separates out the TOA-direct method as something this paper does NOT do** (verbatim): *"...it is possible to make the direct linkages between TOA observations and broadband shortwave albedos. We explored this in our previous study by using a neural network method (Liang et al., 1999). Because of the scope, **the further exploration of this topic is beyond this paper.**"*

**Conclusion, with the evidence/interpretation distinction kept explicit:**
- **Evidence**: Equation 11 (the exact formula Phase 4A implements) is textually, repeatedly, and unambiguously stated by its own author to require atmospherically-corrected SURFACE input, and to explicitly exclude the TOA-direct method as a different, separate approach addressed elsewhere.
- **Interpretation**: Phase 4A's choice to apply Equation 11's coefficients to Landsat Collection 2 Level 2 **surface reflectance** (already atmospherically corrected by the USGS Collection 2 processing chain) is therefore **consistent with, not contrary to, Liang (2001)'s own stated design** -- the opposite of the earlier revision's conclusion. The "methodological mismatch" did not exist as described.

### Remaining genuine nuance: directional surface reflectance vs. narrowband surface albedo

Liang (2001) itself flags a real, narrower distinction, still read directly from printed p.236 (verbatim): *"Atmospheric correction produces surface spectral **reflectance**. If the surface is a **Lambertian**, spectral reflectance is equal to spectral **albedo**. For multiangle observations, this is also a less important issue. Otherwise, certain algorithms are needed to generate spectral albedo. For example, the MODIS science team converted spectral reflectance to spectral albedo based on observations accumulated during the period of 16 days (Lucht et al., 2000)."* And earlier, p.235-236, on the Lambertian assumption used in deriving the formulae themselves: *"Because the angular dependences of these surface reflectance spectra are not available, we simply assumed that these land surfaces are Lambertian (isotropic in reflectance) in our simulation. The Lambertian assumption may be far from the actual situations."*

**What this means, evidence separated from interpretation:**
- **Evidence**: Equation 11's `a_i` terms are formally narrowband (hemispherical) surface *albedo*. Landsat Collection 2 Level 2 SR is a *directional* surface reflectance (a single view/illumination geometry per acquisition), not a hemispherical albedo. The two are equal only under a Lambertian-surface assumption or after an explicit angular/BRDF correction (Liang's own paper cites the MODIS team's 16-day multi-angle compositing as one such correction).
- **Interpretation (ours, not the paper's)**: Phase 4A's documented workflow (per-pixel temporal median of SR, JJA 2021-2025, then spatial sub-sampling to 100 m) does not describe an explicit BRDF/angular correction step. Using directional SR as a stand-in for narrowband albedo is therefore an **approximation**, not a documented error -- it is extremely common practice in the Landsat-albedo literature using exactly this formula (the Traversa et al. 2021 OLI application, https://doi.org/10.3390/rs13040799, appears to follow the same pattern, though its exact input reflectance type could not be confirmed from the accessible text -- MDPI returned HTTP 403 in this session). Landsat's narrow, near-nadir viewing swath (±~7.5°) limits the directional/hemispherical divergence relative to wide-swath sensors, and multi-year JJA temporal compositing provides an informal (not rigorous) averaging across varying sun angles across the season and across years. **Neither the direction nor the magnitude of any resulting bias has been quantified for Amman** -- this is disclosed as an open, modest, widely-tolerated approximation, not invented as a specific numeric error.

### Other methodological questions audited (2026-10-24), evidence vs. interpretation kept separate

**Sensor transfer, TM/ETM+ to OLI (He et al. 2018, Table 1, printed p.183, read directly):** TM bands are 0.45-0.52 / 0.52-0.60 / 0.63-0.69 / 0.76-0.90 / 1.55-1.75 / [6 unused] / 2.08-2.35 micrometres; OLI bands (2,3,4,5,6,7) are 0.45-0.51 / 0.53-0.59 / 0.64-0.67 / 0.85-0.88 / 1.57-1.65 / 2.11-2.29 micrometres. **Evidence**: the spectral ranges are close but not identical -- OLI's bands are consistently narrower. He et al. (2018) itself states band-specific conversion coefficients are needed "to reduce uncertainties when applying the MODIS BRDF database" within their own, different (direct-estimation) framework -- this does not by itself say Liang (2001)'s simple conversion formula requires OLI-specific recalibration. **Interpretation**: applying Liang (2001)'s TM/ETM+-derived coefficients directly to OLI's spectrally-closest bands (as Phase 4A did, and as the Traversa et al. 2021 published OLI application appears to also do) is a **reasonable, literature-precedented approximation**, not a validated sensor-specific recalibration. No OLI-specific re-derivation of Equation 11's coefficients was found in the sources checked.

**Temporal/spatial aggregation (Phase4_New_Predictor_Metadata.csv, read directly):** per-pixel temporal MEDIAN composite over JJA 2021-2025 (summer, 5 years), then spatial mean of 5x5 20 m sub-samples within each 100 m cell. **Interpretation**: a cell's albedo value represents a multi-year summer-average reflectance condition, not a single date -- a hypothetical "roof reflectance increase" intervention is therefore being applied against a baseline that already blends 5 years of roof/surface conditions (reroofing, dust, weathering), and the model has no mechanism to represent a single-date, single-building intervention at finer-than-100 m, multi-year-median resolution. This is a scale/temporal-resolution limitation inherent to the predictor, not a new error.

**Reproducibility (confirmed directly, this project's own check):** the exact value-identity check (archive `GEE_Extraction_Raw.csv` vs. archive `Phase4_Extended_Dataset.csv` vs. deployed `backend_inputs/data/Phase4_Extended_Dataset.csv`, byte-identical across all 41,524 cells) establishes that the website's data is exactly what the supplied archive's extraction produced. **It does not establish, and this project cannot establish from the files on hand, that the extraction correctly implemented the documented formula** -- no GEE script/notebook is present in the archive, only its numeric outputs and a text description.

**Intervention interpretation (ours):** the current area-weighted `change in cell albedo = roof-area fraction x treated fraction x reflectance increase` remains, as before, a **defensible exploratory approximation for a what-if scenario**, not a physically-resolved radiative model. This conclusion is unchanged by the TOA/SR correction above: prediction accuracy (the model fits observed LST well) and physical/causal interpretation (does a cell-level albedo delta correctly represent a real roof coating's effect) are kept as separate claims, and only the former is supported by the model's cross-validation metrics.

**Action taken:** no predictor value was altered, the model was not retrained, and the previously-identified genuine uncertainties (Lambertian/directional approximation, sensor-transfer approximation, temporal-aggregation scale mismatch, extraction-code absence) remain open and disclosed, narrower and better-evidenced than before. A dedicated, separate, reproducible open-data comparison of albedo derivation choices was considered per the user's instruction and judged not yet warranted: the corrected findings above identify tolerated, literature-precedented approximations rather than a specific, quantifiable error that a comparison would resolve, and no suitable independent open ground-truth albedo dataset for Amman was identified in this session.

---

## 6b. `tree_fraction` and `built_up_fraction` predictors -- provenance status (2026-10-31 audit)

Both are among the model's 12 fixed predictors (`backend_inputs/model/Final_Predictor_Order.txt`) and are used directly by the tree-cover and cool-roof/custom/pavement scenarios (`backend/engine.py`'s `_make_scenario`, `_coolroof_resolve_eligibility`, and the pavement OLS validation). Their exact generating source could **not be traced** in this repository: only two notebooks are present (`backend_inputs/notebooks/06_final_model_fit_and_export.ipynb` and `08B_refined_urban_greening_scenario_v2.ipynb`), both of which consume `Phase4_Extended_Dataset.csv` as an already-finished input rather than compute these two columns from a raw source. Earlier project documentation (`SCENARIO_FEASIBILITY.md` section 1) asserts that `tree_fraction` represents "ground-level woody tree canopy specifically... derived from satellite land-cover classification," distinct from NDVI's general-vegetation signal -- **this assertion is not independently verifiable from any file in this repository** and should be read as an inherited claim, not a confirmed one, until the defining notebook/pipeline is located or re-documented.

**What could be established instead (2026-10-31 audit, computed from existing files, not assumed):**
- `built_up_fraction` is NOT the same quantity as `built_up_wc2021` (ESA WorldCover, section 5): they correlate at r=0.88 but `built_up_fraction` reads a mean of 0.40 LOWER, and the two differ by more than 0.05 in 82.5% of all 41,524 cells, and by more than 0.20 in 73% of cells. This is a large, systematic, pre-existing offset between two predictors the model already uses side by side -- evidence that `built_up_fraction` uses a different definition and/or denominator than WorldCover's built-up class, not evidence of an error in either.
- `building_footprint_fraction` (the measured roof-area layer, section 1 above) correlates with `built_up_fraction` at r=0.85 (mean diff −0.05), and with `built_up_wc2021` at r=0.79 (only 0.6% of cells show footprint exceeding WorldCover's built-up share by >0.05, consistent with roofs being a plausible subset of total built-up land). Where `building_footprint_fraction` exceeds `built_up_fraction` by more than 0.05 (7.5% of cells), those same cells independently read as highly built-up by WorldCover (mean `built_up_wc2021` = 0.58) -- consistent with `built_up_fraction` being a lower-reading, differently-denominated measure, not with the footprint data over-counting buildings.
- `building_footprint_fraction` itself is confirmed geometrically valid across all 41,524 cells: strictly within [0.0, 0.8456], zero cells below 0 or above 1.0 (no union/double-counting artifact reached an invalid fraction).

**Label**: provenance of `tree_fraction` and `built_up_fraction` is **Unverified** (per this audit's evidence standard) pending location of their source pipeline; the cross-predictor consistency checks above are **Verified** computations, and support treating existing disagreements between built-coverage predictors as a definitional difference rather than a data-quality defect, without resolving what either variable precisely measures.

---

## 7. Sources investigated and NOT used

| Source | Why not used |
|---|---|
| Google Open Buildings (https://sites.research.google/gr/open-buildings/) | Coverage is Africa, South Asia, South-East Asia, Latin America and the Caribbean only (confirmed via the project's own documentation pages). **Jordan/Middle East is outside its coverage area** -- verified before attempting any download, not assumed. |
| OpenStreetMap via the live Overpass API (`overpass-api.de`, `overpass.kumi.systems`) | A prior revision of this module relied on a single live-query test against these endpoints (which returned 502/406/timeout errors) to conclude no building data was obtainable. This audit treats that as insufficient diligence; Microsoft Global ML Building Footprints (source #1) was identified instead as a reproducible bulk-download source with an explicit licence and was used. A bulk Geofabrik/HOT OSM `.osm.pbf` regional extract was considered as a cross-validation source but not pursued once source #1 was confirmed to cover Amman, for time reasons -- this is a scope limitation of this revision, not a finding that OSM data is unavailable. |

---

## 8. WorldPop Jordan population count, 2020 (population-exposure layer, added 2026-10-25)

| Field | Value |
|---|---|
| Title | Global 2000-2020 Constrained Individual countries, UN-adjusted (Jordan, 2020) |
| Publisher | WorldPop (University of Southampton), disaggregation by Maksym Bondarenko and David Kerr |
| Landing page | https://hub.worldpop.org/geodata/summary?id=50001 |
| Exact download URL used | https://data.worldpop.org/GIS/Population/Global_2000_2020_Constrained/2020/BSGM/JOR/jor_ppp_2020_UNadj_constrained.tif |
| Version / year | 2020 (most recent constrained/UN-adjusted product for Jordan at the time of access -- NOT a projection to a later year) |
| Access date | 2026-10-25 |
| Licence | CC BY 4.0 |
| Original CRS / resolution | EPSG:4326 (WGS84), 3 arc-seconds (~100 m at the equator; ~93 m N-S x ~79 m E-W at Amman's latitude) |
| Units | People per pixel (a COUNT product, not a density product -- chosen specifically so this project's redistribution step sums/splits counts rather than resampling a density surface) |
| Local filename + SHA-256 | `raw_data/population/jor_ppp_2020_UNadj_constrained.tif`, see `data_sources_manifest.json` |
| Methodology | Random-forest dasymetric redistribution (Stevens, F.R. et al. 2015, "Disaggregating Census Data for Population Mapping Using Random Forests with Remotely-Sensed and Ancillary Data", *PLOS ONE* 10(2)) of national census-derived admin-unit totals, constrained to the Built-Settlement Growth Model's settlement extent and adjusted to match UN World Population Prospects (2019 Revision) country totals for 2020. NOT a census enumeration or field survey; carries its own (unquantified here) dasymetric modelling uncertainty. |
| Verification performed | Downloaded file size matched the server's declared `Content-Length` exactly (1,665,837 bytes); raster opened and read with `rasterio`; whole-of-Jordan valid-pixel sum = 10,203,139, consistent with Jordan's circa-2020 UN population estimate (~10.2 million), confirming the UN-adjustment was applied as documented. |
| Limitations / fitness for use | (1) Year 2020 is 1-5 years older than this project's JJA 2021-2025 LST baseline window -- a disclosed temporal mismatch, not corrected for (no sub-city Amman population growth model is available to this project). (2) Modelled estimate, not ground truth. (3) "Unsettled" areas (per the Built-Settlement Growth Model) are encoded as NODATA, which this project's pipeline treats as a genuine, disclosed population of zero for the overlapping area (consistent with the source's own semantics), not a missing-data gap to be filled. (4) Residential/night-time population estimate -- says nothing about daytime presence, workplace population, or actual heat exposure. |
| Citation | WorldPop (www.worldpop.org - School of Geography and Environmental Science, University of Southampton). Jordan 100m Population (2020), constrained individual countries 2020 UN-adjusted. doi: 10.5258/SOTON/WP00671 (WorldPop's standard DOI for this constrained-population product series; see landing page). Methodology: Stevens, F.R., Gaughan, A.E., Linard, C., & Tatem, A.J. (2015). *PLOS ONE*, 10(2), e0107042. https://doi.org/10.1371/journal.pone.0107042 |
| Alternative considered, not used | GHS-POP (JRC, Global Human Settlement Layer) was also reviewed: its 2025/2030 epochs are explicitly PROJECTIONS (not observations) per the publisher's own documentation, which would have mixed a demographic projection with the "estimate" framing this project otherwise insists on; its 2020 epoch is a genuine estimate but ships as a global Mollweide mosaic/tile set rather than a ready per-country file, adding reprojection/tiling complexity without a clear accuracy benefit for this use case. WorldPop's ready-made, directly-downloadable Jordan 2020 file was judged the simpler, equally-defensible, more reproducible choice. This is a documented judgement call, not a claim that GHS-POP is unsuitable in general. |

### Population-to-grid pipeline (`scripts/build_population_by_cell.py`)

Population pixels (~93 m x ~79 m at Amman's latitude, WGS84) are NOT aligned to this project's 100 m UTM
grid, so cell totals are built by a conservative areal-weighted overlay, never by resampling a density
surface or nearest-neighbour/bilinear interpolation of counts (which would not conserve population): each
population pixel's exact footprint is reprojected (4 corners via `pyproj`, matching the approach already
used by `scripts/prepare_baseline.py`/`build_roof_fraction.py`) into EPSG:32636, intersected against the
41,524 model cells via a `shapely` `STRtree` spatial index, and `pixel_count x (intersection_area /
pixel_area)` is accumulated into every cell it overlaps. NODATA ("unsettled") pixels contribute an explicit
zero rather than being skipped or filled. Pixel area that falls outside every model cell (rural/peri-urban
land within the padded bounding-box window but outside the "Urban GAM" operational study area) is tallied
separately, never force-allocated to the nearest cell.

**Run result (2026-10-25):** read window 316 x 386 pixels (121,976 total, 65,355 settled/valid); total
population allocated to the 41,524-cell grid = **3,462,713**; population inside the padded bbox but outside
the grid (rural/peri-urban) = 1,254,655; reconciliation check (grid + outside-grid vs. raw valid-pixel sum)
passed at < 1e-6 relative tolerance (QA assertion in the script, not eyeballed). 35,987 of 41,524 cells
(86.7%) have `settled_pixel_coverage_fraction > 0`; the remaining 5,537 cells are entirely unsettled per the
source's own Built-Settlement Growth Model (consistent with industrial/transport/vacant-land areas inside
"Urban GAM" with no modelled residents) or fall in genuinely zero-population pixels -- not a data gap.

Output: [`data/population_by_cell.csv`](data/population_by_cell.csv) (`cell_id`, `resident_population_est`,
`n_contributing_settled_pixels`, `settled_pixel_coverage_fraction`, `population_data_year`); full run log:
[`data/population_build_report.txt`](data/population_build_report.txt).

**Scope, deliberately limited:** population is a SEPARATE exposure-context layer. It is never joined into
the XGBoost predictor matrix, never used to retrain the model, and never used to decide any scenario's
physical eligibility or applicability (see `backend/engine.py`'s "POPULATION EXPOSURE LAYER" section). It
backs exactly four indicators, each reported with its own coverage/denominator and the disclaimer above:
resident population in a selection, resident population in cells at/above the disclosed hottest-20%
baseline threshold (`POST /api/population`), resident population in cells with predicted cooling/warming,
and the population-weighted mean predicted delta-LST (`POST /api/scenario`'s `population_summary` block).
These are residential, spatial exposure indicators -- not measured daytime presence, personal heat
exposure, health benefits, or verified beneficiaries, and must not be read as such.

---

## Building-footprint pipeline -- UPDATE (2026-10-25): full 4/4 tile coverage achieved

The 4th quadkey tile (122112233, north-east Amman) that failed to download intact across 12+ attempts in
every prior session (always corrupting mid-stream, as documented below) **downloaded cleanly and passed
its gzip integrity check on the first attempt in this session** (`curl`, no special chunking needed; file
size matched the server's declared `Content-Length` of 38,191,759 bytes exactly; SHA-256 recorded in
`data_sources_manifest.json`). This confirms the earlier sessions' own conclusion that the instability was
specific to that sandbox's network path to the source, not the dataset, the URL, or this project's download
method. The corrupted 260 MB partial from a previous session (itself proof the old attempts were failing,
not silently succeeding) was overwritten.

`scripts/build_roof_fraction.py` was re-run on all 4/4 tiles (idempotent, as previously documented). Result:
**coverage is now FULL for all 41,524 cells** (previously full=25,158 / partial=249 / none=16,117 with 3/4
tiles). `data_coverage_status` now takes only two values citywide, `has_buildings` (34,696 cells) and
`zero_detected` (6,828 cells, still NOT presented as verified absence -- see the publisher's own
"squares of missing data" caveat, unchanged below). 900,209 raw polygons were loaded across all 4 tiles (27
repaired via `buffer(0)`, 0 unrepairable, 0 exact duplicates). The union-vs-naive-sum overlap correction
remains active and was recomputed on the full dataset: naive per-cell-summed area 72,923,668 m^2 vs.
correct union-based area 72,909,418 m^2 (14,250 m^2, 0.020%, double-counted across 8,286 cells with
overlapping buildings) -- the same methodology as the 3-tile run, just over more cells.

**Practical effect on the deployed cool-roof scenario:** STANDARD mode (default, no fallback) no longer
excludes any cell for lack of building-footprint coverage -- its citywide eligible count rose from 20,021
to **31,986** (live value from `GET /api/policy`, re-verified in this session, not hand-computed). EXPLORATORY
mode's citywide eligible count is now identical (31,986), since there are no remaining uncovered/partially-
covered cells left for its fallback to fill. The exploratory-mode code path and the
`COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP` fallback constant are both kept in place (not removed) since a
future re-run with a smaller or older tile set, or an expanded study area, could reintroduce partial
coverage.

**Empirical roof-share-of-built-up finding, recomputed on full coverage:** for the (now larger) set of
29,674 fully-covered cells with detected buildings and `built_up_wc2021 >= 0.25`, the ratio
`building_footprint_fraction / built_up_wc2021` has **median 0.284, mean 0.277 (P10-P90: 0.109-0.423)** --
consistent with the prior partial-coverage estimate (median 0.268, then 0.263), confirming the coverage fix
changed completeness, not the headline number. Still noticeably below the literature-transferred
`COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP = 0.35`. This project does not treat "noticeably below" as licence to
silently overwrite a disclosed literature constant with its own single empirical estimate -- the two
datasets differ enough in era, geography, and detection method (ML building-footprint polygons from mixed
2014-2024 imagery vs. a 2003 US orthophoto land-cover study) that replacing one with the other is a
judgement call, not a mechanical update. **Updated 2026-10-25: this is NOT an urgent decision.** Live
verification (`GET /api/policy`, `GET /api/health`, and a live exploratory-mode run reporting
`n_modified_cells_using_fallback=0`) confirms the fallback constant now has **zero effect on any current
run's output**, in either standard or exploratory mode, precisely because full coverage means no cell is
left for it to fall back onto. It remains listed (as low-priority, non-blocking) in the delivery report's
"Human action required" table only because a future re-run with reduced tile coverage could reactivate it --
not because today's behaviour depends on the choice.

Updated outputs: [`data/roof_fraction_by_cell.csv`](data/roof_fraction_by_cell.csv) (41,524 rows, all
`tile_coverage_fraction = 1.0`), full run log:
[`data/roof_fraction_build_report.txt`](data/roof_fraction_build_report.txt). The three paragraphs below
describe the prior (3-tile) state of this pipeline and are kept for history/traceability, not because they
still describe the deployed data.

## Building-footprint pipeline -- prior outcome (revised 2026-10-24: union-based area, geometry-aware coverage; SUPERSEDED by the full-coverage update above)

A roof-fraction-per-cell layer **was** built from source #1 and **is live** in the deployed cool-roof scenario, with partial, documented coverage. This section was revised on 2026-10-24 to fix two methodological issues identified in a second audit round: (1) per-cell building area was being SUMMED per overlapping polygon rather than computed from the UNION of overlapping geometries, double-counting any overlap; (2) coverage was classified by whether a cell's CENTROID fell inside a downloaded tile's bounding box, which wrongly labelled boundary cells as fully covered when only part of their area actually was.

**Download attempt, re-verified against the current official index (not assumed from a prior session):** the GitHub repository's dataset index (`https://bfppub.blob.core.windows.net/$web/2026-08-13/dataset-links.csv`, re-fetched 2026-10-24) confirmed the same 2026-08-13 release is still current and gave the same tile URLs as before. 3 of the 4 quadkey tiles covering Amman (122112232, 122130010, 122130011) downloaded completely and passed a gzip integrity check; the 4th (122112233, north-east Amman, ~36.4 MB) was attempted repeatedly -- sequential, chunked (4 MB/2 MB/1 MB Range requests), and resumed -- across more than a dozen attempts in this sandboxed environment and never completed without a mid-stream corruption, despite the final byte count matching exactly once. This specific tile's instability is particular to this sandbox's network path to the source blob storage, not a property of the dataset or its URL (confirmed current and correctly resolving for the other 3 tiles). `scripts/build_roof_fraction.py` fails loudly (never silently substitutes) for any tile that does not pass a gzip integrity check, and proceeds only on the subset that does.

**Geometry processing (corrected):** 498,547 raw building polygons loaded from the 3 available tiles; 12 had invalid geometry and were repaired via `buffer(0)` (counted, not silently fixed); 0 were unrepairable; 0 exact-duplicate geometries were found. Per-cell area is now computed by taking the **union of all building polygons intersecting that cell FIRST, intersecting the union with the cell boundary SECOND, then measuring that one combined area** -- not summing each building's own intersection area. Effect of this correction: naive per-cell-summed area totalled 41,757,299 m², the correct union-based total is 41,749,272 m² -- **8,027 m² (0.019%) was being double-counted** across 4,762 cells with overlapping buildings. The resulting per-cell fraction can no longer mathematically exceed 1.0 (checked by assertion, not papered over with a clip).

**Coverage (corrected to full cell geometry, not centroid):** each cell's own 100x100 m polygon is intersected against the TRUE boundary polygons of the downloaded tiles (reprojected to EPSG:32636), not just tested for centroid containment. Result: **full coverage 25,158 cells, partial coverage 249 cells, no coverage 16,117 cells** (of 41,524) -- compare to the prior centroid-only method's single "covered" count of 25,247, which conflated full and partial coverage into one number. 16,369 cells have geometry intersecting the missing tile's boundary at all.

**The "cells wrongly labelled covered" issue, reproduced directly (not hard-coded):** re-running the OLD centroid-only logic against the 3 available tiles and checking which of its "covered" cells also geometrically intersect the missing tile's boundary gives **92 such cells** in this run (a prior review had separately found 122 under what was evidently a close but not identical methodology -- the exact figure depends on fine details not available to reproduce bit-for-bit, such as the precise tile/cell boundary tolerance used). Both figures are non-zero instances of the same underlying bug class (centroid-only coverage silently overstating true coverage at tile edges), which the geometry-based fix in this revision eliminates structurally -- these 92 (or however many) cells are now correctly split into the `partial_tile_coverage` bucket instead of being counted as fully covered.

**Status distinction, honestly worded:** `has_buildings` (21,072 cells) / `zero_detected` (4,086 cells, buildings expected-covered area but none detected) / `partial_tile_coverage` (249 cells) / `no_tile_coverage` (16,117 cells). `zero_detected` is explicitly NOT described as "verified absence of buildings" anywhere in this project: Microsoft's own GitHub documentation (fetched 2026-10-24) states "We excluded imagery from processing if tiles were dated before 2014 or there was a low-probability of detection... This filtering and tile exclusion results in squares of missing data" -- i.e. even a successfully downloaded tile can have internal unprocessed sub-areas, and this project has no way to tell those apart from a genuinely empty location.

Full output: [`data/roof_fraction_by_cell.csv`](data/roof_fraction_by_cell.csv) (now includes a `tile_coverage_fraction` column and the 4-way status); full run log: [`data/roof_fraction_build_report.txt`](data/roof_fraction_build_report.txt).

**Empirical finding (the actual payoff), recomputed on the corrected pipeline:** for the 17,697 FULLY tile-covered cells with detected buildings and `built_up_wc2021 >= 0.25`, the ratio `building_footprint_fraction / built_up_wc2021` has **median 0.268, mean 0.264 (P10-P90: 0.098-0.411)** -- consistent with the pre-correction estimate (median 0.263), confirming the union/coverage fixes did not materially change this finding, only its correctness and precision. Still noticeably below the literature-transferred `COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP = 0.35`. Full distribution: [`data/empirical_roof_share_check.csv`](data/empirical_roof_share_check.csv).

**How this is used in the deployed engine (revised model, see INTEGRATION.md Phase 13):** a **standard mode** (default) excludes any cell without full measured coverage -- no silent 0.35 fallback. A separate, explicitly-selected **exploratory mode** fills only the gaps (partial/no coverage) with the disclosed literature fallback, flagging every such cell (`used_fallback`) in the map data and exports, and reporting `n_modified_cells_using_fallback` vs `n_modified_cells` in every run's metadata.

**Full-city coverage: ACHIEVED 2026-10-25.** Quadkey tile `122112233` downloaded cleanly in this session (see
the "UPDATE (2026-10-25)" section above); `scripts/build_roof_fraction.py` was re-run on all 4 tiles and all
41,524 cells now have full measured coverage. The empirical roof-share comparison was re-run on full
coverage as recommended (median 0.284, see above); the remaining open item is a human decision on whether to
act on that finding by changing `COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP`, not a data-acquisition task.

**Temporal mismatch, disclosed per DATA_SOURCES guidance:** the building detections span Bing Maps imagery from 2014-2024 with no per-building date recorded; `built_up_wc2021` is a 2021 snapshot; the LST baseline this project predicts onto spans summer 2021-2025. Some disagreement between a cell's detected building footprint and its 2021 land-cover/current LST context is expected at the margins (new construction after a tile's imagery date, or demolition before it) and is not corrected for.

---

## 11. OpenStreetMap road geometry — reflective-pavement feasibility PILOT only (2026-10-29)

| Field | Value |
|---|---|
| Source | OpenStreetMap, via the Overpass API (`overpass-api.de`) |
| Licence | ODbL (Open Database License) — attribution: © OpenStreetMap contributors |
| Access date | 2026-10-29 (Overpass `timestamp_osm_base` 2026-10-29T08:56:23Z) |
| Extent | ONE 1 km² pilot window only (grid rows 118–127, cols 137–146; lon 35.9181–35.9290, lat 31.9614–31.9706) — NOT citywide |
| Role in this project | **Pilot/feasibility only.** Used to test whether a defensible per-cell pavement-AREA basis can be obtained for a possible future reflective-pavement scenario. Raw data and derived layer live under `pilot_pavement/`, OUTSIDE `data/`. It is **not** a model input, not consumed by the backend, and does not affect any operational scenario. |
| What was obtained | 192 highway centre-lines (79% `surface`-tagged, 0% `width`-tagged), 2,161 building footprints, 0 mapped pavement polygons. |
| Limitations / fitness for use | Road **widths are 100% assumed** (0% tagged), so the derived pavement area is an ESTIMATE (~30% sensitivity spread), never a measurement; no mapped pavement polygons means parking/plazas are under-counted; and the estimate has no independent per-cell validation source in current project data (both `built_up_*`-based proxies correlate ≈0 with it). See `pilot_pavement/PILOT_REPORT.md` for the full assessment and the exact next step before this could become a production layer. |

## 12. JRC GHS-BUILT-C-MSZ R2023A — reflective-pavement PRODUCTION area layer (2026-10-30)

The pilot in section 11 above concluded OSM-only pavement area was not yet shippable (no
independent validation path). This section documents the DIFFERENT, citywide source that
replaced it and is now the actual production input for the `pavement` scenario.

| Field | Value |
|---|---|
| Source | Joint Research Centre (JRC), European Commission — Global Human Settlement Layer, GHS-BUILT-C-MSZ (Built-up Characteristics, Morphological Settlement Zone product), release R2023A |
| Licence | CC BY 4.0 (public, no-authentication access) |
| Access method | Public S3 bucket, read via GDAL `/vsicurl/` windowed reads (no full-file download) — `rasterio` in `scripts/build_pavement_fraction.py` |
| Access date | 2026-10-30 |
| Resolution / projection | 10 m native resolution, World Mollweide (ESRI:54009) |
| Extent | Full study grid, citywide — all 41,524 model cells (not a pilot subset) |
| Legend values used | `5 = road surface` (pavement numerator); `1–3 = vegetation`, `4 = water`, `11–25 = residential/non-residential built-up by height` (used to determine settlement-zone coverage) |
| Role in this project | **Production input** for the EXPLORATORY `pavement` scenario's per-cell pavement-fraction predictor. Computed once citywide by `scripts/build_pavement_fraction.py`, stored at `data/pavement_fraction_by_cell.csv` (columns: `cell_id, pavement_fraction, pavement_data_coverage_status, n_pixels, build_schema_version`), and loaded by `backend/engine.py`'s `_load_pavement_fraction`. |
| Correction disclosed during sourcing | The first fetch attempt pulled a DIFFERENT GHS-BUILT-C product variant (`ghs-built-c-fun`, functional-use classification, only 3 coarse classes) instead of the needed `-msz` (morphological settlement zone) variant with the detailed road/vegetation/water/built-up legend. The mistake was caught because the `-fun` file's windowed read returned only values `{0, 1, 2}`, inconsistent with the expected legend — the correct `-msz` file was then fetched for the identical window and confirmed to carry the full expected value range. The `-fun` file was never used in any output. This correction is also documented in `pilot_pavement/fetch_ghs_built_c.py`'s own docstring. |
| Coverage semantics | Every cell gets an explicit `pavement_data_coverage_status` of either `classified` (26,851 cells) or `outside_settlement_zone` (14,673 cells). A cell outside the settlement zone is NEVER silently recorded as zero pavement; it is excluded from the pavement scenario's eligible set entirely (see `backend/engine.py`'s `_pavement_resolve_eligibility`, reason `excluded_outside_settlement_zone`). **Unresolved as of the 2026-10-31 audit**: whether "outside the settlement zone" genuinely means non-urban land, or whether some of these cells are unclassified/nodata pixels, could not be verified from any file in this repository (see "Corrections" below). |
| Statistical validation performed | An OLS decomposition of `albedo ~ roof_fraction + pavement_fraction + tree_fraction + bare_fraction` was run across all cells with complete land-cover data. Adding `pavement_fraction` raises R² from 0.4179 (without it) to 0.4858 (with it); the pavement coefficient is -0.1285 (t ≈ -74.1, p ≈ 0). This independently implies a local pavement albedo of ≈0.121, consistent with EPA/LBNL's published asphalt reflectance range (0.05–0.15) without having been tuned to match it. Full numeric report: `data/pavement_build_report.txt`. A 2026-10-31 audit (see "Corrections" below) independently re-ran this regression, ran a placebo/permutation test, computed a spatial out-of-fold (2km-block) re-estimate, and checked Moran's I on the residuals — the association is real and not a large-sample artifact, but the reported significance level (t, p) should not be read as precisely stated because of confirmed spatial autocorrelation. |
| Limitations / fitness for use | **10 m pixels under-detect streets narrower than ~10 m.** This makes the pavement-fraction estimate **conservative (biased low in narrow-street areas), not inflated** — disclosed in the `pavement` scenario's UI notice, `scenarioDisclaimer_pavement`, and `backend/engine.py`'s `PAVEMENT_SOURCE_NOTE`/`PAVEMENT_DISCLAIMER` constants. A 2026-10-31 audit found this undercount is far more severe than "narrow streets" alone: in a systematic 300-cell sample of cells independently classified ≥95% built-up by WorldCover, GHS-BUILT-C's own classification assigned a mean of 48% of the SAME area to "vegetation" rather than road or built, and 82.5% of all settlement-classified cells show exactly zero detected pavement. The layer is used ONLY for the `pavement` (reflective-pavement) scenario, shipped as EXPLORATORY, and is kept strictly separate from "permeable paving" (a different, unimplemented mechanism; see `SCENARIO_FEASIBILITY.md` section 3). |

### Corrections and follow-up findings (2026-10-31 audit)

A dedicated audit of this layer found and corrected the following. Full detail: `SCENARIO_FEASIBILITY.md`'s pavement sections.

- **Withdrawn, unsupported claim**: an earlier revision of `scripts/build_pavement_fraction.py` asserted that GHS-BUILT-C legend value 0 "correlates at r=0.88 with low `built_up_wc2021`, confirming real rural/non-urban area, not a data gap." No computation supporting this number exists anywhere in this repository, and it directly conflicted with a sibling script (`pilot_pavement/fetch_ghs_built_c.py`), which calls the same value "nodata." **This claim has been removed from the script's docstring** and replaced with an explicit statement that value 0's semantics are unresolved from files in this repository.
- **Overstated independence**: the r=0.41 correlation between the OSM-pilot pavement estimate and the GHS-BUILT-C estimate (section 11's companion finding) was previously framed as "independent corroboration." Published summaries of GHS-BUILT-C's methodology indicate its own open-space/road classification uses OpenStreetMap highway data as one input — this was not independently re-verified against JRC's primary technical report (not retrievable as parseable text during the audit), but if accurate, the two estimates are not fully independent. **The script's docstring has been corrected** to describe this as a cross-method comparison with a disclosed circularity caveat, not independent corroboration.
- **Spatial generalization check (new, 2026-10-31)**: the pavement-vs-albedo OLS coefficient was re-estimated on four of the project's existing five `fold_2km` spatial blocks and evaluated against the fifth, repeated for all five folds. The out-of-fold incremental R² (+0.0690) closely matched the in-sample figure (+0.0679), and the coefficient was stable (−0.126 to −0.132 across folds vs. −0.1285 in-sample) — evidence that the statistical association generalizes geographically. **This shows the association is not an in-sample artifact; it does not show that `pavement_fraction`'s absolute values are an accurate measurement of true paved area**, which remains unverified without independent ground-truth data.
- **Representativeness**: eligible pavement cells (4,430 of 41,524, 10.7% of the city) are not described as "major road" cells in any current documentation, because no road-classification or traffic-hierarchy data exists in this project to support that specific label. What can be said, and is now documented: eligible cells are concentrated among the minority of settlement-classified cells where GHS-BUILT-C actually detected substantial road-surface pixels, which the 300-cell sample above shows is a non-random, fabric-dependent subset of the city, not a representative cross-section of Amman's street network.
