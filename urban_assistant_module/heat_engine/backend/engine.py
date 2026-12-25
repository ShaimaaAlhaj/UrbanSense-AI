"""
Dynamic urban-greening scenario engine.

Reproduces the Phase 8B v2 methodology exactly (see
backend_inputs/notebooks/08B_refined_urban_greening_scenario_v2.ipynb and
backend/reproduce_check.py, which verifies this reproduction cell-by-cell
against the supplied reference CSVs) but accepts an arbitrary user-chosen
tree-cover increment, in percentage points, and an arbitrary rectangular
spatial extent -- it is not limited to the G1 (+3pp) / G2 (+6pp)
reproducibility test points.

Key invariants, preserved from the reference methodology:
  - Eligibility (the hottest-20% threshold + rules B/C1/C2/C3/D) is a FIXED
    citywide computation, done once in load_state(). A caller's spatial
    selection only intersects this mask; it never recomputes the hottest-20%
    threshold within a sub-rectangle.
  - delta_tree = min(requested_increment, max(0, 1 - built_up_wc2021 - tree_fraction)),
    applied only to eligible cells inside the selection.
  - NDVI is updated by the same empirical slope (B_NDVI) fit on comparable
    urban cells, clipped to the training NDVI range. All other predictors
    are unchanged.
  - delta_lst = XGBoost(scenario) - XGBoost(baseline); scenario_corrected =
    baseline_corrected + delta_lst. The residual spatial trend is never
    refit or added twice -- it only ever enters through baseline_corrected.
  - Multivariate support is recomputed for every call using the SAME fixed
    reference population (comparable urban cells) and the SAME
    leave-one-out calibrated thresholds used for G1/G2 -- these are not
    recomputed per request, only the query scenario changes.

This module also provides a transparent, deterministic (no LLM) suggestion
layer: eligibility_breakdown() for the pre-run "will anything happen" check,
and run_scenario_with_suggestions() which, alongside the primary result,
evaluates a small set of alternative increments through this SAME engine
and derives evidence-based recommendations from the actual numbers --
never generic advice, never invented feasibility/cost/planting claims.
"""
import os
import json
import hashlib
import threading

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from pyproj import Transformer
import xgboost as xgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BI = os.path.join(ROOT, "backend_inputs")
EXPECTED_N = 41524
SOURCE_CRS = "EPSG:32636"   # UTM 36N, matches the grid_crs in Final_Model_Metadata.json
TARGET_CRS = "EPSG:4326"
CELL_HALF_M = 50.0          # 100 m grid -> 50 m half-width
CELL_AREA_KM2 = 0.01

PATHS = {
    "extended": os.path.join(BI, "data", "Phase4_Extended_Dataset.csv"),
    "model": os.path.join(BI, "model", "final_xgboost_model.json"),
    "order": os.path.join(BI, "model", "Final_Predictor_Order.txt"),
    "meta": os.path.join(BI, "model", "Final_Model_Metadata.json"),
    "baseline": os.path.join(BI, "data", "Final_Baseline_LST_Predictions.csv"),
    "config": os.path.join(BI, "scenario_reference", "Refined_Scenario_Config.json"),
}

# OPTIONAL: measured per-cell building-footprint fraction (see DATA_SOURCES.md,
# Microsoft Global ML Building Footprints, and scripts/build_roof_fraction.py).
# Not in PATHS above because, unlike every other input, this one is genuinely
# optional -- its absence degrades the cool-roof scenario to its prior,
# literature-only behaviour rather than failing backend startup, since it is
# a local enrichment of ONE scenario's assumption, not a core model input.
ROOF_FRACTION_PATH = os.path.join(ROOT, "data", "roof_fraction_by_cell.csv")

# OPTIONAL: per-cell PAVEMENT (road-surface) area-fraction layer for the
# EXPLORATORY "reflective pavement" scenario -- see scripts/build_pavement_fraction.py,
# pilot_pavement/PILOT_REPORT.md, DATA_SOURCES.md section 11, SCENARIO_FEASIBILITY.md
# section 3. Remotely-sensed (GHS-BUILT-C satellite classification), NOT a
# survey measurement -- kept optional for the same reason ROOF_FRACTION_PATH
# is: its absence degrades this one scenario to unavailable, not a backend
# startup failure. NEVER confused with "permeable paving" (a different,
# unimplemented, hydrological mechanism).
PAVEMENT_PATH = os.path.join(ROOT, "data", "pavement_fraction_by_cell.csv")

# OPTIONAL: per-cell RESIDENT POPULATION layer (see DATA_SOURCES.md, WorldPop
# Jordan constrained/UN-adjusted 2020, and scripts/build_population_by_cell.py).
# This is a SEPARATE EXPOSURE-CONTEXT LAYER, never a model predictor and never
# used by retraining or by any eligibility/physical-applicability rule above --
# see the "POPULATION EXPOSURE LAYER" section near the bottom of this file for
# the full methodology note and the indicators this backs. Optional for the
# same reason ROOF_FRACTION_PATH is optional: its absence degrades population
# reporting to "not available" rather than failing backend startup.
POPULATION_PATH = os.path.join(ROOT, "data", "population_by_cell.csv")

# The deployed frontend's own copy of the baseline grid (scripts/prepare_baseline.py
# derives it from data/baseline, but it is a SEPARATE file served independently of
# this process) -- included in the version fingerprint below so staleness between
# the two is itself detectable, not just staleness of the backend's own inputs.
FRONTEND_BASELINE_PATH = os.path.join(ROOT, "dist", "assets", "baseline_lst.geojson")

# Bump this ONLY when the scenario-computation methodology itself changes
# (e.g. a different capacity formula, a different support-diagnostic
# definition) -- independent of whether any input FILE changed. Together with
# the artifact hashes below this is what the version fingerprint actually
# measures: "would re-running this exact request today reproduce the exact
# same numbers as the run being compared against".
ENGINE_METHODOLOGY_VERSION = "phase8b-v2-dynamic-greening-1+coolroof-v3+population-v3+custom-v2+pavement-v1-exploratory"

# Every artifact whose actual byte content can change what a scenario run
# computes. Hashed from the REAL deployed files (not from values someone
# typed into a metadata JSON), so swapping any of these -- even without
# remembering to also update Final_Model_Metadata.json -- correctly flips
# the fingerprint and invalidates saved runs computed against the old files.
VERSION_ARTIFACT_PATHS = {
    "model": PATHS["model"],
    "predictor_order": PATHS["order"],
    "predictor_dataset": PATHS["extended"],
    "baseline_dataset": PATHS["baseline"],
    "scenario_config": PATHS["config"],
    "frontend_baseline_geojson": FRONTEND_BASELINE_PATH,
    # Optional -- see ROOF_FRACTION_PATH above. Included here so that obtaining,
    # updating, or losing this file changes the version fingerprint, exactly
    # like every other artifact that can change what a scenario run computes.
    "roof_fraction_by_cell": ROOF_FRACTION_PATH,
    "population_by_cell": POPULATION_PATH,
    "pavement_fraction_by_cell": PAVEMENT_PATH,
}


def _hash_file(path, chunk_size=1 << 20):
    """SHA-256 of a file's actual bytes, read in chunks so multi-MB inputs
    (the predictor dataset, the frontend baseline GeoJSON) do not need to be
    loaded whole just to fingerprint them. Returns None if the file is
    missing rather than raising, so a missing OPTIONAL artifact (the
    frontend baseline, served independently by StaticFiles and not required
    for the API itself to function) degrades the fingerprint's coverage
    instead of crashing backend startup over a static-asset concern that
    belongs to a different part of the deployment."""
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()

FORBIDDEN = ["x_utm", "y_utm", "longitude", "latitude", "cell_id", "row", "col", "gam_frac", "fold_2km", "block_2km"]

# ---------------------------------------------------------------------------
# Input policy. See INTEGRATION.md "Tree-cover increment policy" for the full
# rationale; derived from backend/reproduce_check_report.txt (comparable-urban
# tree_fraction distribution and per-cell capacity/"room" data), not assumed.
#
# IMPORTANT: INTERP_RANGE_PP is a *sampling-density* boundary (how much of the
# comparable-urban tree_fraction distribution the NDVI slope was fit on). It
# says nothing by itself about whether a SPECIFIC run's predictor combination
# is statistically supported -- that is always decided per-run by the actual
# k-NN support diagnostic (thr_low/thr_vlow below), never inferred from the
# requested pp value alone. A request at pp=10 can still produce low-support
# cells; a request at pp=40 can still be mostly well-supported. Both tiers are
# reported, never conflated.
# ---------------------------------------------------------------------------
MIN_INCREMENT_PP = 0.0
MAX_INCREMENT_PP = 100.0        # hard mathematical ceiling: tree_fraction is a share of a cell, bounded in [0,1]
INTERP_RANGE_PP = 20.0          # soft boundary: densely-sampled comparable-urban tree_fraction region (see report)
REFERENCE_TESTED_PP = (3.0, 6.0)  # G1, G2: exact cell-by-cell reproducibility test points
MAX_ALTERNATIVES = 4            # keep the comparison set small, per spec

DISCLAIMER = (
    "Empirical ML what-if: model-predicted LST response to changed predictors within the observed "
    "data domain. NOT a causal or guaranteed real-world cooling. Candidate cells are a preliminary "
    "open-data screening, not proof of land availability."
)

# ---------------------------------------------------------------------------
# COOL-ROOF SCENARIO (Stage 2). A SEPARATE scenario module reusing the same
# saved model and the same baseline/residual-trend methodology, but with its
# own eligibility rules and its own predictor-translation assumption.
#
# What the model's `albedo` predictor represents: a single whole-cell
# broadband shortwave reflectance value per 100 m cell, range ~0.10-0.55
# across the study area, median ~0.24. CONFIRMED (2026-10-24, via a
# user-supplied Phase 4A output archive) AND CODE-VERIFIED (2026-10-25,
# correcting the prior claim that the extraction script/notebook was
# unavailable): the actual GEE extraction notebook was located in the
# separate research repository, Amman_Heat_Twin_GitHub/notebooks/
# 04_physical_predictors_and_data_diagnostics.ipynb ("Phase 4A"), NOT
# inside the output-only archive supplied to this website package. Its
# Section 2 contains executable Python/`ee` API code, with stored run
# output embedded in the notebook (a prior execution produced columns
# matching this project's own GEE_Extraction_Raw.csv exactly). Reading
# that code directly confirms, at the code level (not just a metadata
# label): source collections LANDSAT/LC08|LC09/C02/T1_L2 (Collection 2
# Level 2); SR scaling 0.0000275 and offset -0.2 applied to bands
# SR_B2/B4/B5/B6/B7 (official USGS Collection 2 L2 factors) before the
# albedo formula -- confirming the Liang (2001) coefficients are indeed
# applied to atmospherically-corrected SURFACE reflectance, not raw DN or
# TOA; QA_PIXEL bits 0-5 (fill/dilated cloud/cirrus/cloud/shadow/snow) and
# QA_RADSAT==0 masking plus an SR-in-[0,1] and LST-sanity-range filter;
# JJA (Jun-Aug) 2021-2025, per-pixel temporal MEDIAN composite; spatial
# aggregation via a 20 m sub-grid (5x5 samples per 100 m cell, simple mean
# of unmasked sub-samples, cell is NaN only if every sub-sample is masked);
# the sampling grid's origin/resolution/CRS (EPSG:32636) are derived
# directly from this project's own baseline x_utm/y_utm (not a separately
# assumed grid), with an explicit pyproj round-trip check against the
# baseline's longitude/latitude (max error <1e-4 deg) before extraction
# proceeds. Liang (2001) narrowband-to-broadband shortwave conversion
# (Remote Sensing of Environment 76(2):213-238, Equation 11, printed
# p.227: 0.356*B2 + 0.130*B4 + 0.373*B5 + 0.085*B6 + 0.072*B7 - 0.0018).
# See DATA_SOURCES.md section 6 for the full dated correction trail,
# including the earlier (wrong) claim that these coefficients required
# top-of-atmosphere input -- re-checked against Liang (2001)'s own primary
# text, which states its formulae are explicitly FOR atmospherically-
# corrected surface input, matching what the code above does.
#
# What is still NOT verified even with the code in hand: the notebook
# calls live GEE (`ee.data.computePixels`) rather than reading cached raw
# band values from a file, so the exact per-pixel arithmetic cannot be
# re-executed and checked bit-for-bit without Google Earth Engine access
# (a public/free-tier GEE account tied to a Google Cloud project is
# sufficient -- all collections used are public; no private asset is
# involved) -- this remains a documented, bounded gap, not a reason to
# discount the code-level confirmation above. One further minor imprecision
# was found while reading the code: the metadata's claim that GHSL building
# height is an "area-weighted mean" onto the 100 m cell is not quite what
# the code does -- it samples a 20 m sub-grid against GHSL's native 100 m
# Mollweide raster with no explicit `.reproject()`/`.resample('bilinear')`
# call, so Earth Engine's default (nearest-neighbour) resampling applies;
# this affects only building_height_ghsl2018, not albedo, and only in a
# minor precision sense (its native cell is already close to 100 m).
# The genuine remaining nuance for albedo is narrower: Liang (2001)'s
# formula formally takes narrowband hemispherical ALBEDO, while Landsat SR
# is a DIRECTIONAL reflectance (one view/sun geometry); the two are equal
# only under a Lambertian-surface assumption, which Liang's own paper flags
# as an approximation (not verified for Amman, and widely tolerated
# elsewhere in the Landsat-albedo literature using this same formula).
#
# This whole-cell aggregate correlates most strongly with bare_fraction
# (+0.58, consistent with bright semi-arid bare ground) and negatively with
# built-up share (-0.23 to -0.30) and tree_fraction (-0.33) -- consistent
# with a mixed-surface aggregate (roofs, roads, bare ground, vegetation
# together), not a roof-only measurement. Corroborated only weakly by this
# project's own prior research: notebook 08B's Phase-8 "C3" comparison
# scenario (an earlier, non-deployed exploratory scenario) raised albedo
# for whole HOT, BUILT-UP cells (built_up_wc2021 >= 0.5) toward an observed
# city-wide percentile target with no attempt to isolate roofs -- evidence
# that a prior analyst in this project also treated albedo as whole-cell,
# not independent confirmation of what it physically represents.
#
# No building-footprint or roof-area dataset was present in backend_inputs/
# at the time this module was first written. See DATA_SOURCES.md for the
# building-footprint acquisition actually attempted for this revision
# (Microsoft Global ML Building Footprints, Jordan region) and its outcome.
# Treating built_up_wc2021 itself AS roof area would silently overstate
# treatable surface (it also counts roads, parking, courtyards), which this
# module avoids regardless of which data source backs the roof-share figure.
#
# Roof-share-of-built-up citation (VERIFIED against primary sources, not
# recalled from training data -- see DATA_SOURCES.md for full citation
# records and access dates):
#   Akbari, H., Rose, L.S., & Taha, H. (2003). "Analyzing the land cover of
#   an urban environment using high-resolution orthophotos." Landscape and
#   Urban Planning, 63(1), 1-14. https://doi.org/10.1016/S0169-2046(02)00165-2
#   -- orthophoto-interpreted land cover of Sacramento, CA, ~1998-2002, BY
#   LAND-USE TYPE, denominator = TOTAL LAND AREA (not impervious surface):
#   downtown core 23% roof / 41% paved / 30% vegetation; residential ~20%
#   roof / ~28% paved / ~36% vegetation; industrial, office and commercial
#   fall in between. A companion report covering Houston, TX (Rose, L.S.,
#   Akbari, H., & Taha, H. (2003). "Characterizing the Fabric of the Urban
#   Environment: A Case Study of Greater Houston, Texas." LBNL-51448,
#   Lawrence Berkeley National Laboratory) underlies the oft-cited "roofs
#   are 20-25% of urban land cover" figure reproduced in the US EPA's
#   Reducing Urban Heat Islands: Compendium of Strategies -- Cool Roofs
#   chapter (2008, https://www.epa.gov/heatislands/heat-island-compendium),
#   which reports 20-25% roof cover across Salt Lake City, Sacramento,
#   Houston and Chicago. IMPORTANT: that EPA/Houston figure uses the SAME
#   total-land-area denominator as the Sacramento paper (it is the SAME LBNL
#   Heat Island Group research programme, not an independent corroborating
#   source) -- it is NOT a "roof share of built-up/impervious area" figure
#   and must not be read as one.
#
#   COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP needs roof AS A SHARE OF
#   IMPERVIOUS SURFACE (built_up_wc2021 is a built-up/impervious land-cover
#   fraction, not total land area including vegetation), which the sources
#   above do not report directly. Dividing their own land-use-type figures
#   (roof / (roof + paved)) gives a DERIVED range of roughly 22% (industrial)
#   to 36% (downtown core) to 42% (residential) -- wide, and dependent on
#   which land-use type best matches a given Amman cell, which is unknown.
#   0.35 falls inside this derived range (close to the downtown-core value)
#   but was NOT computed as an Amman-weighted average of these categories --
#   it is a single, disclosed, defensible-but-uncertain point estimate, not
#   a measurement. It also carries two further, unverified transfer
#   assumptions that must be read alongside it: (1) these are U.S. Sunbelt
#   / temperate-city orthophoto measurements from imagery dated 1998-2002,
#   transferred to Amman's semi-arid Middle Eastern urban fabric (different
#   building typology, street width and courtyard density) with no local
#   validation; (2) ESA WorldCover's satellite-classified "built-up" class
#   (built_up_wc2021) is assumed, not confirmed, to correspond to Akbari et
#   al.'s orthophoto-interpreted "impervious surface" (roof + paved)
#   category -- the two were produced by different sensors, resolutions and
#   classification methods decades apart.
#
# MEASURED, PER-CELL replacement for the above, where available: this
# revision acquired Microsoft Global ML Building Footprints for Jordan (see
# DATA_SOURCES.md) and built a per-cell building-footprint-area fraction via
# scripts/build_roof_fraction.py (data/roof_fraction_by_cell.csv), using a
# UNION-based per-cell area (buildings overlapping each other within a cell
# are merged before intersecting with the cell, never summed individually --
# avoids double-counting) and a FULL-GEOMETRY coverage classification (a
# cell's entire 100x100 m polygon is tested against the available tiles'
# true boundaries, not just its centroid) that distinguishes full / partial
# / unavailable tile coverage, and 'has_buildings' / 'zero_detected' (NOT
# "verified absence" -- Microsoft's own documentation states that imagery
# filtering "results in squares of missing data" even inside a downloaded
# tile, so a zero-detection cell cannot be presented as a confirmed-empty
# one) / 'partial_tile_coverage' / 'no_tile_coverage'.
#
# UPDATE (2026-10-25): the 4th quadkey tile (122112233, NE Amman) that had
# repeatedly failed to download intact in earlier sessions (12+ attempts,
# always corrupting mid-stream) downloaded cleanly and passed its gzip
# integrity check on the first attempt this session -- the instability was
# specific to the earlier sandbox's network path, not the dataset or URL, as
# already suspected in DATA_SOURCES.md. `scripts/build_roof_fraction.py` was
# re-run on all 4/4 tiles: coverage is now FULL for all 41,524 cells
# (previously full=25,158 / partial=249 / none=16,117). STANDARD mode
# therefore no longer excludes any cell for lack of coverage, and
# standard-mode and exploratory-mode citywide eligible counts are now
# identical (31,986 of 41,524 -- see GET /api/policy, recomputed live, not
# hand-edited here) since there is nothing left for the fallback to fill.
# The empirical roof-share-of-built-up ratio recomputed on full coverage:
# median 0.284, mean 0.277 (P10-P90: 0.109-0.423, see
# data/roof_fraction_build_report.txt) -- consistent with the prior
# partial-coverage estimate (median 0.268/0.263), confirming the full-
# coverage rebuild changed completeness, not the headline finding. This
# number is still reported as a finding, not used to silently overwrite
# COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP (0.35): the two datasets being
# compared (ML-detected 2014-2024 footprints vs. a 2003 US land-cover study)
# remain different enough in era, geography and method that replacing a
# disclosed literature constant with this project's own single empirical
# estimate is a judgement call, not purely mechanical -- left to a human
# decision rather than changed silently; see the "Human action required"
# section of the delivery report. EXPLORATORY mode (fallback-filling of
# uncovered/partially-covered cells) is kept in the code even though it is
# currently a no-op citywide, since a future re-run with fewer/older tiles,
# or an extended study area, could reintroduce partial coverage. Known
# temporal mismatch (unaffected by the coverage fix): the building-footprint
# detections span imagery from 2014-2024 (undated per building), while
# built_up_wc2021 is a 2021 snapshot and the LST baseline spans summer
# 2021-2025 -- some footprint/land-cover disagreement at the margins is
# expected and not corrected for.
COOLROOF_MIN_PP = 0.0
COOLROOF_MAX_PP = 100.0                        # hard MATHEMATICAL ceiling only: reflectance is a fraction in [0,1], so a change cannot exceed 100 pp
# APPLICATION INPUT LIMIT -- NOT a claimed universal physical maximum. Whether a given REAL
# roof can actually reach a particular final reflectance depends on its (unmeasured, unknown
# per-cell) starting reflectance and the specific coating product used -- this project has
# neither. What IS documented: traditional roofing materials have initial solar reflectance of
# roughly 5-15%, and the best published cool-roof coatings reach roughly 85-90% (EPA Reducing
# Urban Heat Islands: Compendium of Strategies -- Cool Roofs, Section 1.2 "Solar Reflectance" and
# Table 5 ENERGY STAR criteria; see DATA_SOURCES.md). This ceiling is a conservative, SOURCED
# application-level input limit derived from that range (darkest realistic start to brightest
# published product), not a per-roof physical guarantee, and is independent of the statistical
# model-domain clip (TRAIN_MAX["albedo"]) applied separately below -- passing one does not imply
# the other. A request above this limit is NEVER silently substituted: it is capped, and both the
# requested and applied values are reported together with the reason (see scenario_meta).
COOLROOF_APPLICATION_INPUT_MAX_PP = 85.0
# Literature-transferred constant, used ONLY as the EXPLORATORY-MODE fallback for cells lacking
# full measured building-footprint coverage (see docstring above) -- NEVER used where measured
# data exists, and NEVER used at all in standard mode.
#
# DORMANT as of 2026-10-25: since scripts/build_roof_fraction.py achieved full
# 4/4-tile coverage (see its own module docstring and DATA_SOURCES.md), EVERY
# cell now has full measured coverage, so this fallback has NO cell left to
# apply to -- confirmed live (GET /api/policy / /api/health): standard-mode
# and exploratory-mode citywide eligible counts are now IDENTICAL (31,986),
# and a live exploratory-mode run reports n_modified_cells_using_fallback=0.
# Whether to update this constant toward the full-coverage empirical finding
# (median ~0.28, see data/roof_fraction_build_report.txt) is therefore NOT an
# urgent decision -- it currently has ZERO effect on any run's output either
# way, only a latent effect if a future re-run of the pipeline with fewer or
# older tiles reintroduces partial coverage. Left at the disclosed literature
# value (not auto-changed to the sample median, which is a local empirical
# ratio from one ML-detected-footprint dataset, not a calibrated replacement
# constant) until a human decides whether to prefer it -- see the delivery
# report's "Human action required" table, listed there as low-priority/
# non-blocking precisely because of this dormancy.
COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP = 0.35  # see docstring citation above; disclosed point estimate within a 22-44% derived range, not a measurement
# Heat-prioritisation cutoff: an OPTIONAL per-request filter (prioritize_hottest_pct20 param),
# computed ONCE here from the FIXED, full-study-area corrected baseline -- never recomputed
# within a caller's selection. Intentionally the SAME 80th-percentile convention greening's HOT20
# uses (a declared, consistent city-wide policy, not a coincidence), but is NOT baked into a
# fixed citywide eligibility mask any more -- cooler cells are never excluded as "infeasible"
# merely for being outside this optional policy filter.
COOLROOF_HOT_PERCENTILE = 80
# Used ONLY within the exploratory-mode fallback path (no role where measured roof-area data
# exists): a documented SCREENING heuristic for "is there plausibly roof area here at all",
# NOT proof of roof availability by itself -- see DATA_SOURCES.md.
COOLROOF_MIN_BUILTUP_WC = 0.25
# A documented SCREENING CHOICE (excludes cells with little statistical headroom left to
# increase albedo before leaving the model's trained range), not a universal physical-feasibility
# rule -- some screened-out cells may in reality still be physically treatable.
COOLROOF_MAX_ALBEDO_PERCENTILE = 90
# Matches scripts/build_roof_fraction.py's own threshold for calling a cell "fully" tile-covered.
COOLROOF_FULL_COVERAGE_THRESHOLD = 0.999
COOLROOF_MAX_ALTERNATIVES = 4
COOLROOF_DATA_MODES = ("standard", "exploratory")

COOLROOF_DISCLAIMER = (
    "Empirical ML what-if: model-predicted LST response to an assumed change in WHOLE-CELL surface "
    "albedo, not a causal or guaranteed real-world cooling and not air temperature. The estimated roof "
    "area is a building-footprint-DERIVED estimate (from satellite-detected building outlines), not a "
    "survey of usable, structurally-suitable, or paintable roof area, and does not indicate ownership. "
    "Treat the requested reflectance value as a roof-coating reflectance change, and the resulting "
    "cell-level number as a capacity-limited, assumption-based translation of it, using whichever "
    "treated-roof-area fraction you selected. Cells are screened by data availability, positive "
    "estimated roof area, and model-domain headroom; an optional heat-prioritisation filter may further "
    "narrow the selection if enabled. Eligible cells are a preliminary open-data screening, not proof of "
    "treatable roof area."
)

# ---------------------------------------------------------------------------
# REFLECTIVE PAVEMENT SCENARIO (EXPLORATORY, added 2026-10-29). Changes
# `albedo` via a road-surface reflectance coating -- mechanically identical
# to the cool-roof pathway above, reusing the SAME TRAIN_MAX domain clip and
# k-NN support diagnostic, but using a PAVEMENT area layer
# (scripts/build_pavement_fraction.py, GHS-BUILT-C satellite classification)
# instead of the ML building-footprint layer. Labelled EXPLORATORY and kept
# behind its own, separate scenario id because this area layer has not been
# validated to the same standard as the roof-footprint one: see
# pilot_pavement/PILOT_REPORT.md for the feasibility investigation and
# scripts/build_pavement_fraction.py / data/pavement_build_report.txt for the
# statistical validation actually performed (an OLS decomposition of this
# project's own real, satellite-measured `albedo` predictor on
# {roof,pavement,tree,bare}_fraction across all 41,524 cells: the pavement
# term is highly significant, p < 1e-300, and adds +0.068 to R^2 -- i.e. road
# presence measurably explains real variance in the model's own albedo
# predictor, not noise or an assumed effect).
#
# MUST NEVER be confused with "permeable paving" -- a completely different,
# NOT implemented, mechanism (infiltration/moisture-dependent cooling; see
# SCENARIO_FEASIBILITY.md section 3, which found convergent evidence that
# permeable pavement likely WARMS, not cools, in Amman's dry summer). This
# scenario represents ONLY a reflectance/colour change to existing pavement,
# never permeability, infiltration, or runoff.
PAVEMENT_MIN_PP = 0.0
PAVEMENT_MAX_PP = 100.0  # hard mathematical ceiling only, same reasoning as COOLROOF_MAX_PP
# APPLICATION INPUT LIMIT -- narrower than the cool-roof ceiling (85 pp)
# because this scenario represents a COATING applied to existing pavement
# (same "treated fraction" framing as cool roofs), not full reflective-
# concrete reconstruction. EPA/LBNL cool-pavement references: new asphalt
# ~0.05-0.10, aged asphalt ~0.10-0.15; reflective coatings on asphalt reach
# an initial albedo >0.5 (reflective CONCRETE, a full-material choice not
# modelled here, reaches up to ~0.77) -- see DATA_SOURCES.md section 10. A
# conservative coating-only ceiling of 40 pp (0.10 -> ~0.50) is used; this is
# a documented, sourced INPUT limit, not a per-road physical guarantee.
PAVEMENT_APPLICATION_INPUT_MAX_PP = 40.0
# The baseline pavement reflectance this scenario's reflectance CHANGE is
# measured from. 0.12 is the value this project's OWN regression (see
# scripts/build_pavement_fraction.py) statistically implies for Amman
# (intercept + pavement coefficient = 0.249 - 0.129 = 0.121, rounded) --
# independently consistent with the EPA-sourced asphalt range (0.05-0.15)
# already used for cool roofs, but it remains a STATISTICAL ATTRIBUTION from
# an OLS decomposition (R^2=0.49, i.e. half the variance unexplained), not a
# direct per-cell measurement of any specific road's reflectance.
PAVEMENT_ASSUMED_BASE_ALBEDO = 0.12
# Cells with less than 1% detected pavement are excluded outright rather
# than "eligible for an effectively-zero treatment" -- avoids reporting
# capacity-limited/near-zero modifications that are really just classification
# noise at the margin.
PAVEMENT_MIN_FRACTION = 0.01
PAVEMENT_SCHEMA_VERSION = 1
PAVEMENT_SOURCE_NOTE = (
    "GHS-BUILT-C-MSZ R2023A (JRC Global Human Settlement Layer), 10 m, World Mollweide, reference "
    "epoch 2018, road-surface class (value 5 of the built_characteristics legend). Public, "
    "no-authentication access via the AWS Open Data Registry mirror "
    "(s3://jrc-ghsl/ghs-built-c-msz/...). See DATA_SOURCES.md section 11 and "
    "scripts/build_pavement_fraction.py for the full extraction and validation method."
)
PAVEMENT_DISCLAIMER = (
    "EXPLORATORY scenario, separate from -- and never a replacement for -- 'permeable paving' (a "
    "different, hydrological mechanism, NOT implemented; see SCENARIO_FEASIBILITY.md). This scenario "
    "represents ONLY a reflectance (colour/coating) change to existing pavement, never infiltration, "
    "runoff, or moisture-dependent cooling. The pavement-area basis is a remotely-sensed, "
    "statistically-validated ESTIMATE (GHS-BUILT-C satellite classification), not a survey "
    "measurement, and likely UNDERSTATES true paved area -- 10 m pixels tend to miss narrow (<10 m) "
    "residential streets -- a conservative, not inflated, basis for the cooling estimate below. The "
    "assumed baseline pavement reflectance is a statistical attribution from this project's own data "
    "(cross-checked, not replaced, by EPA-sourced asphalt literature). Raising pavement reflectance "
    "can also increase reflected glare and pedestrian-level radiant heat -- a real trade-off this "
    "surface-temperature-only estimate does not capture."
)


class InvalidScenarioInput(ValueError):
    pass


def classify_policy(increment_pp):
    """Returns (tier, message). Never blocks a mathematically valid value --
    only classifies it for transparent reporting to the user. This tier is a
    SAMPLING-DENSITY classification, not a per-run support verdict -- see the
    module docstring note above INTERP_RANGE_PP."""
    if increment_pp == 0:
        return "zero", "Zero increment: control case, no tree-cover change is applied."
    if any(abs(increment_pp - r) < 1e-9 for r in REFERENCE_TESTED_PP):
        return "reference_tested", f"Matches a directly reference-tested scenario (+{increment_pp:g} percentage points)."
    if 0 < increment_pp <= INTERP_RANGE_PP:
        return "interpolation_range", (
            "Within the densely-sampled tree-cover range used to fit the reference scenarios. "
            "This exact value was not itself independently tested, only interpolated the same way. "
            "This does not by itself guarantee every cell in this run is statistically well supported -- "
            "see the support diagnostic for this specific run."
        )
    return "exploratory", (
        "Exploratory value: outside the densely-sampled reference range. A growing share of eligible "
        "cells will be capacity-limited and/or rely on extrapolating the empirical NDVI relationship "
        "beyond its best-sampled tree-cover range. This is an application-level caution, not an "
        "established scientific threshold."
    )


_state_lock = threading.Lock()
_STATE = None


def knn_mean_excl_self(tree, ref_idx, Zq, q_idx, k):
    """Mean distance to the k nearest reference points, excluding the match
    equal to the query's own index (identical method to the notebook)."""
    dd, ii = tree.query(Zq, k=k + 1)
    keep = ref_idx[ii] != q_idx[:, None]
    sel = keep & (np.cumsum(keep, axis=1) <= k)
    assert (sel.sum(1) == k).all()
    return (dd * sel).sum(1) / k, (~keep).sum(1)


def _build_geometries(x_utm, y_utm):
    """Builds the same 100 m square per cell, with the same UTM->WGS84
    reprojection and the same 5 dp rounding, as scripts/prepare_baseline.py
    (which produces dist/assets/baseline_lst.geojson). Returns both the
    GeoJSON geometries and the polygon centroid (mean of the 4 corners)
    computed from those same rounded corners -- this is exactly what the
    frontend's center(f) recomputes from the baseline GeoJSON it already has,
    so using it here (instead of the raw, unrounded CSV longitude/latitude)
    keeps the backend's spatial-extent test bit-consistent with the
    frontend's own containment test for boundary cells."""
    half = CELL_HALF_M
    corners_utm = np.stack([
        np.stack([x_utm - half, y_utm - half], axis=1),
        np.stack([x_utm + half, y_utm - half], axis=1),
        np.stack([x_utm + half, y_utm + half], axis=1),
        np.stack([x_utm - half, y_utm + half], axis=1),
    ], axis=1)
    transformer = Transformer.from_crs(SOURCE_CRS, TARGET_CRS, always_xy=True)
    n = len(x_utm)
    flat_x = corners_utm[:, :, 0].ravel()
    flat_y = corners_utm[:, :, 1].ravel()
    lon_flat, lat_flat = transformer.transform(flat_x, flat_y)
    corners_wgs84 = np.round(np.stack([lon_flat, lat_flat], axis=1).reshape(n, 4, 2), 5)
    centroid_lon = corners_wgs84[:, :, 0].mean(axis=1)
    centroid_lat = corners_wgs84[:, :, 1].mean(axis=1)
    geometries = []
    for i in range(n):
        ring = corners_wgs84[i]
        coords = [[float(lon), float(lat)] for lon, lat in ring]
        coords.append(coords[0])
        geometries.append({"type": "Polygon", "coordinates": [coords]})
    return geometries, centroid_lon, centroid_lat


def _load_roof_fraction(cell_id_order):
    """Loads the OPTIONAL measured per-cell building-footprint fraction (see
    ROOF_FRACTION_PATH, DATA_SOURCES.md, scripts/build_roof_fraction.py --
    union-based per-cell area, full-geometry coverage classification).

    Returns a dict of arrays, all aligned to cell_id_order:
      roof_fraction   : measured building_footprint_fraction, NaN where no
                        tile data exists at all for this cell.
      coverage_status : 'has_buildings' / 'zero_detected' / 'partial_tile_coverage'
                        / 'no_tile_coverage' (if the file is absent entirely,
                        every cell is 'no_tile_coverage' -- the standard-mode
                        path then excludes every cell, explicitly, rather
                        than silently falling back).
      full_coverage   : bool, True only for coverage_status in
                        {'has_buildings','zero_detected'} (i.e. tile_coverage_fraction
                        >= COOLROOF_FULL_COVERAGE_THRESHOLD) -- the STANDARD-mode
                        "do we trust this cell's measured value" gate.
      tile_coverage_fraction : 0..1, how much of the cell's own area falls
                        inside a downloaded tile boundary (not a centroid test).

    'zero_detected' cells have roof_fraction = 0.0 (a real, usable value for
    the standard-mode positive-roof-area screen) -- but are NOT described as
    "verified absence of buildings" anywhere downstream, because Microsoft's
    own published documentation states that imagery/detection-probability
    filtering "results in squares of missing data" even inside a
    successfully downloaded tile (see DATA_SOURCES.md); this project cannot
    distinguish a confirmed-empty location from one that fell inside such an
    unprocessed square."""
    n = len(cell_id_order)
    out = {
        "roof_fraction": np.full(n, np.nan),
        "coverage_status": np.full(n, "no_tile_coverage", dtype=object),
        "full_coverage": np.zeros(n, dtype=bool),
        "tile_coverage_fraction": np.zeros(n),
    }
    if not os.path.exists(ROOF_FRACTION_PATH):
        return out
    df = pd.read_csv(ROOF_FRACTION_PATH, dtype={"cell_id": str})
    df = df.set_index("cell_id")
    if not df.index.is_unique:
        raise RuntimeError(f"{ROOF_FRACTION_PATH}: cell_id is not unique")
    missing_ids = set(cell_id_order) - set(df.index)
    if missing_ids:
        raise RuntimeError(f"{ROOF_FRACTION_PATH} is missing rows for {len(missing_ids)} of this project's "
                            f"{n} cell_ids -- a partial/mismatched file is worse than none (silently misaligned "
                            f"coverage); fix or regenerate it")
    df = df.reindex(cell_id_order)
    status = df["data_coverage_status"].to_numpy()
    full = np.isin(status, ["has_buildings", "zero_detected"])
    if "tile_coverage_fraction" in df.columns:
        out["tile_coverage_fraction"] = df["tile_coverage_fraction"].to_numpy(float)
    else:
        out["tile_coverage_fraction"] = full.astype(float)  # legacy file without this column: binary fallback
    out["coverage_status"] = status
    out["full_coverage"] = full
    out["roof_fraction"] = np.where(full, df["building_footprint_fraction"].to_numpy(float), np.nan)
    return out


def _load_pavement_fraction(cell_id_order):
    """Loads the OPTIONAL per-cell pavement (road-surface) area-fraction
    layer -- see PAVEMENT_PATH, scripts/build_pavement_fraction.py. Unlike
    the roof-footprint layer, GHS-BUILT-C gives full PIXEL coverage
    everywhere in this study area (confirmed when the layer was built), so
    there is no "data_mode"/partial-tile concept here -- only whether a cell
    falls inside GHS-BUILT-C's classified settlement zone at all
    ('classified') or not ('outside_settlement_zone', strongly correlated
    with genuinely low built_up_wc2021 -- i.e. real rural/non-urban area,
    not a processing gap; see the build script's own validation). Returns a
    dict aligned to cell_id_order: pavement_fraction (0.0 where
    'outside_settlement_zone' -- a real, not a missing, value for that
    classification), coverage_status, available (bool)."""
    n = len(cell_id_order)
    out = {
        "pavement_fraction": np.zeros(n),
        "coverage_status": np.full(n, "no_data", dtype=object),
        "available": False,
    }
    if not os.path.exists(PAVEMENT_PATH):
        return out
    df = pd.read_csv(PAVEMENT_PATH, dtype={"cell_id": str})
    df = df.set_index("cell_id")
    if not df.index.is_unique:
        raise RuntimeError(f"{PAVEMENT_PATH}: cell_id is not unique")
    missing_ids = set(cell_id_order) - set(df.index)
    if missing_ids:
        raise RuntimeError(f"{PAVEMENT_PATH} is missing rows for {len(missing_ids)} of this project's "
                            f"{n} cell_ids -- a partial/mismatched file is worse than none (silently "
                            "misaligned coverage); fix or regenerate it")
    df = df.reindex(cell_id_order)
    out["pavement_fraction"] = df["pavement_fraction"].to_numpy(float)
    out["coverage_status"] = df["pavement_data_coverage_status"].to_numpy()
    out["available"] = True
    return out


POPULATION_DATA_YEAR = 2020
# See DATA_SOURCES.md for the full citation/methodology/licence record.
POPULATION_SOURCE_NOTE = ("WorldPop 'Global 2000-2020 Constrained Individual countries, UN-adjusted' "
                           f"population COUNT raster, Jordan, {POPULATION_DATA_YEAR} (100 m / 3 arcsec, CC BY 4.0). "
                           "A modelled dasymetric estimate (Stevens et al. 2015 method) of 2020 UN-adjusted national "
                           "totals, redistributed onto a Built-Settlement Growth Model (BSGM, Nieves et al. 2020) "
                           "settlement mask -- NOT a census enumeration. IMPORTANT: per WorldPop's own BSGM "
                           "methodology description, the settlement mask itself is interpolated for 2000-2014 and "
                           "PROJECTED/extrapolated (from population-change and night-lights trends) for 2015-2020 -- "
                           "so while the population COUNT targets 2020, the underlying settlement extent is not "
                           "claimed here to be free of any projection-based input. See DATA_SOURCES.md.")
POPULATION_DISCLAIMER = (
    "Residential, spatial EXPOSURE-CONTEXT indicator: estimated where people are modelled to LIVE "
    f"(WorldPop {POPULATION_DATA_YEAR}), not measured daytime presence, footfall, personal heat exposure, "
    "air temperature, or a health outcome. Population is NEVER a model predictor and plays no role in any "
    "scenario's physical eligibility or applicability -- it is reported purely as a separate context layer "
    "alongside the LST results. The population data year (2020) does not match the LST baseline's JJA "
    "2021-2025 window; no population growth/change model is applied to close that gap. The settlement mask "
    "underlying this product is partly projected/extrapolated (2015-2020) per WorldPop's own documentation, "
    "not a fresh direct observation for every input year."
)


def _load_population(cell_id_order):
    """Loads the optional per-cell resident-population layer built by
    scripts/build_population_by_cell.py. Returns None (not zeros, not a
    silent fallback) if the file does not exist, so callers can distinguish
    'population layer not built' from 'zero people estimated here'.

    Validates (raising RuntimeError with an ACTIONABLE message, never
    silently coercing bad data) -- see SCENARIO_FEASIBILITY.md/DATA_SOURCES.md
    section 8 for why each check exists:
      - cell_id is unique and complete (every one of this project's cell_ids
        is present -- a partial/mismatched file is worse than none).
      - resident_population_est is finite and non-negative everywhere.
      - settled_pixel_coverage_fraction lies in [0, 1] (the pipeline itself
        already asserts this before writing the file -- re-checked here so
        a hand-edited or stale file cannot silently reach the API).
      - population_data_year is a single consistent value across all rows
        (a file that silently mixed two vintages would be worse than one
        that fails loudly)."""
    if not os.path.exists(POPULATION_PATH):
        return None
    df = pd.read_csv(POPULATION_PATH, dtype={"cell_id": str})

    if not df["cell_id"].is_unique:
        dupes = df["cell_id"][df["cell_id"].duplicated()].unique()[:5]
        raise RuntimeError(f"{POPULATION_PATH}: cell_id is not unique (example duplicates: {list(dupes)}). "
                            f"Regenerate with scripts/build_population_by_cell.py.")
    df = df.set_index("cell_id")
    missing_ids = set(cell_id_order) - set(df.index)
    if missing_ids:
        raise RuntimeError(f"{POPULATION_PATH} is missing rows for {len(missing_ids)} of this project's "
                            f"{len(cell_id_order)} cell_ids (example: {sorted(missing_ids)[:5]}) -- a partial/"
                            f"mismatched file is worse than none. Regenerate with scripts/build_population_by_cell.py.")
    df = df.reindex(cell_id_order)

    pop = df["resident_population_est"].to_numpy(float)
    if not np.isfinite(pop).all():
        bad = df.index[~np.isfinite(pop)][:5].tolist()
        raise RuntimeError(f"{POPULATION_PATH}: resident_population_est has {int((~np.isfinite(pop)).sum())} "
                            f"non-finite value(s) (example cell_id(s): {bad}) -- a population layer with NaN/inf "
                            f"must not reach the API. Regenerate with scripts/build_population_by_cell.py.")
    if (pop < 0).any():
        bad = df.index[pop < 0][:5].tolist()
        raise RuntimeError(f"{POPULATION_PATH}: resident_population_est has {int((pop < 0).sum())} negative "
                            f"value(s) (example cell_id(s): {bad}) -- a population count cannot be negative. "
                            f"Regenerate with scripts/build_population_by_cell.py.")

    cov = df["settled_pixel_coverage_fraction"].to_numpy(float)
    if not np.isfinite(cov).all() or (cov < -1e-9).any() or (cov > 1 + 1e-9).any():
        raise RuntimeError(f"{POPULATION_PATH}: settled_pixel_coverage_fraction must be finite and within [0, 1] "
                            f"for every cell (found min={np.nanmin(cov):.6f}, max={np.nanmax(cov):.6f}) -- this is "
                            f"exactly the symptom of the bounding-box double-counting bug fixed on 2026-10-25; "
                            f"regenerate with the current scripts/build_population_by_cell.py.")

    years = df["population_data_year"].unique()
    if len(years) != 1:
        raise RuntimeError(f"{POPULATION_PATH}: population_data_year is not consistent across rows "
                            f"(found values: {sorted(years.tolist())}) -- a file that silently mixed vintages "
                            f"must not reach the API. Regenerate with scripts/build_population_by_cell.py.")

    return {
        "population_est": pop,
        "settled_coverage_fraction": np.clip(cov, 0.0, 1.0),
        "data_year": int(years[0]),
    }


def load_state(force=False):
    global _STATE
    with _state_lock:
        if _STATE is not None and not force:
            return _STATE

        for k, p in PATHS.items():
            if not os.path.exists(p):
                raise RuntimeError(f"Missing required backend input file ({k}): {p}")

        PRED = [l.strip() for l in open(PATHS["order"], encoding="utf-8").read().splitlines() if l.strip()]
        META = json.load(open(PATHS["meta"], encoding="utf-8"))
        CONFIG = json.load(open(PATHS["config"], encoding="utf-8"))

        # Deterministic fingerprint of the ACTUAL DEPLOYED ARTIFACTS, computed
        # ONCE here at startup (load_state() is cached; this never re-runs
        # per request). Hashes the real bytes of the model file, predictor
        # order, predictor dataset, corrected baseline dataset, scenario
        # config and the frontend's own baseline GeoJSON copy -- NOT values
        # recorded inside Final_Model_Metadata.json, which could in
        # principle go stale relative to the files actually on disk (e.g. a
        # model file swapped without remembering to also hand-edit the
        # metadata's training_date/md5 fields). Combined with an explicit
        # engine-methodology version so a pure CODE change to the scenario
        # math (no input file touched at all) also correctly invalidates
        # previously-saved runs. missing_artifacts lists any artifact that
        # could not be hashed (e.g. the frontend baseline not yet built) --
        # exposed via get_health()/get_policy_info() so a version check is
        # never silently presented as more complete than it actually was.
        ARTIFACT_HASHES = {name: _hash_file(p) for name, p in VERSION_ARTIFACT_PATHS.items()}
        MISSING_ARTIFACTS = sorted(name for name, h in ARTIFACT_HASHES.items() if h is None)
        MODEL_VERSION = hashlib.sha256(json.dumps(
            {"engine_methodology_version": ENGINE_METHODOLOGY_VERSION, "artifact_sha256": ARTIFACT_HASHES},
            sort_keys=True,
        ).encode("utf-8")).hexdigest()[:16]

        booster = xgb.Booster()
        booster.load_model(PATHS["model"])
        if booster.feature_names != PRED or PRED != META["final_predictors_in_order"]:
            raise RuntimeError("Predictor order mismatch between model, Final_Predictor_Order.txt and metadata")
        if set(PRED) & set(FORBIDDEN) or "ndmi" in PRED:
            raise RuntimeError("Predictor list contains a forbidden column (coordinates/ids/ndmi)")

        ext = pd.read_csv(PATHS["extended"])
        base = pd.read_csv(PATHS["baseline"])
        if len(ext) != EXPECTED_N or not ext.cell_id.is_unique:
            raise RuntimeError("Phase4_Extended_Dataset.csv failed the row-count/uniqueness check")
        if len(base) != EXPECTED_N or not base.cell_id.is_unique:
            raise RuntimeError("Final_Baseline_LST_Predictions.csv failed the row-count/uniqueness check")

        df = base.merge(ext[["cell_id"] + PRED], on="cell_id", how="inner", validate="one_to_one")
        if len(df) != EXPECTED_N:
            raise RuntimeError("Join by cell_id did not preserve all 41524 cells")

        X0 = df[PRED].astype(float).copy()
        if not (X0.notna().all().all() and np.isfinite(X0.to_numpy()).all()):
            raise RuntimeError("Non-finite or missing predictor values in the joined dataset")

        def predict(Xm):
            return booster.predict(xgb.DMatrix(Xm[PRED], feature_names=PRED)).astype(float)

        P0 = predict(X0)
        base_diff = float(np.abs(P0 - df["predictor_model_lst_c"].to_numpy(float)).max())
        if base_diff >= 1e-3:
            raise RuntimeError(f"Saved baseline prediction not reproduced (max diff {base_diff:.3e} C >= 1e-3 C)")

        BC = df["baseline_corrected_lst_c"].to_numpy(float)
        TRAIN_MIN, TRAIN_MAX = X0.min(), X0.max()

        # ---- fixed citywide eligibility (never recomputed per-request) ----
        RULES = {"hot20_threshold_C": float(np.percentile(BC, 80)), "urban_min_built_wc": 0.25, "max_built_wc": 0.90,
                  "max_bare_fraction": 0.50, "max_slope_deg": 15.0, "max_existing_tree_fraction": 0.10}
        HOT20 = BC >= RULES["hot20_threshold_C"]
        wc, bf, tf, sl = (X0[c].to_numpy() for c in ["built_up_wc2021", "bare_fraction", "tree_fraction", "slope_deg"])
        CRIT = {"B_urban_context": wc >= RULES["urban_min_built_wc"], "C1_not_fully_sealed": wc <= RULES["max_built_wc"],
                "C2_not_bare_dominated": bf <= RULES["max_bare_fraction"], "C3_slope_ok": sl <= RULES["max_slope_deg"],
                "D_not_tree_covered": tf < RULES["max_existing_tree_fraction"]}
        ELIG = HOT20.copy()
        for m in CRIT.values():
            ELIG &= m
        if int(ELIG.sum()) != 2289:
            raise RuntimeError(f"Eligibility reproduction mismatch: expected 2289 cells, got {int(ELIG.sum())}")

        # Cascading exclusion reason per cell, identical logic/order to the
        # notebook (cell 6): used only for pre-run transparency (which rule
        # excludes a given selection), never to alter the eligibility mask.
        reason = np.full(EXPECTED_N, "not_hot20", dtype=object)
        reason[HOT20] = "eligible"
        for name in ["B_urban_context", "C1_not_fully_sealed", "C2_not_bare_dominated", "C3_slope_ok", "D_not_tree_covered"]:
            fail = HOT20 & (reason == "eligible") & ~CRIT[name]
            reason[fail] = "excluded_" + name

        # ---- empirical NDVI ~ tree_fraction slope on comparable urban cells ----
        COMPARABLE = CRIT["B_urban_context"] & CRIT["C1_not_fully_sealed"] & CRIT["C2_not_bare_dominated"] & CRIT["C3_slope_ok"]
        tf_c = tf[COMPARABLE]
        nd = X0["ndvi"].to_numpy()
        qb = pd.cut(tf_c, [-0.001, 0, 0.02, 0.05, 0.1, 0.2, 0.4, 1.0])
        binned = pd.DataFrame({"tree": tf_c, "ndvi": nd[COMPARABLE], "b": qb}).groupby("b", observed=True).agg(
            n=("ndvi", "size"), tree_med=("tree", "median"), ndvi_med=("ndvi", "median"))
        binned = binned[binned.n >= 30]
        B_NDVI = float(np.polyfit(binned.tree_med, binned.ndvi_med, 1, w=np.sqrt(binned.n))[0])
        if abs(B_NDVI - 0.3116478440464945) >= 1e-6:
            raise RuntimeError(f"B_NDVI reproduction mismatch: got {B_NDVI!r}")

        # ---- multivariate support: fixed reference population + LOO thresholds ----
        MU, SD = X0.mean(), X0.std().replace(0, 1)
        Z0 = ((X0 - MU) / SD).to_numpy()
        K = 10
        ref_idx = np.where(COMPARABLE)[0]
        ref_tree = cKDTree(Z0[ref_idx])
        d_loo, _ = knn_mean_excl_self(ref_tree, ref_idx, Z0[ref_idx], ref_idx, K)
        thr_low, thr_vlow = (float(x) for x in np.percentile(d_loo, [95, 99]))
        if abs(thr_low - CONFIG["support_diagnostic"]["low_threshold_P95"]) >= 1e-5:
            raise RuntimeError("Support P95 threshold reproduction mismatch")

        wc_bin = np.clip((wc * 10).astype(int), 0, 9)
        COND_P95 = pd.Series(tf).groupby(wc_bin).quantile(0.95)

        # ---- fixed citywide cool-roof building blocks (own rules -- NOT the
        # greening mask). Each piece below answers exactly ONE question, is
        # computed ONCE here, and is combined per-REQUEST in
        # _coolroof_resolve_eligibility() -- data_mode and heat-prioritisation
        # are user choices made at request time, not baked into one fixed mask.
        albedo0 = X0["albedo"].to_numpy()
        CR_HEADROOM = albedo0 <= np.percentile(albedo0, COOLROOF_MAX_ALBEDO_PERCENTILE)  # documented screening choice, not a physical rule
        CR_HOT = BC >= np.percentile(BC, COOLROOF_HOT_PERCENTILE)  # optional heat-prioritisation filter, fixed over the FULL baseline

        cell_id_arr = df["cell_id"].astype(str).to_numpy()
        rf = _load_roof_fraction(cell_id_arr)
        n_full_coverage = int(rf["full_coverage"].sum())

        # STANDARD-mode roof-area-fraction array: measured value where fully
        # covered, NaN (never silently filled) elsewhere.
        CR_ROOF_FRACTION_STANDARD = rf["roof_fraction"].copy()
        # EXPLORATORY-mode array: measured value where fully covered, the
        # documented literature fallback (0.35 x built_up_wc2021, scoped to
        # cells with wc >= COOLROOF_MIN_BUILTUP_WC per its own screening
        # role) everywhere else -- ALWAYS has a usable number, by design.
        fallback_fraction = np.where(wc >= COOLROOF_MIN_BUILTUP_WC, COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP * wc, 0.0)
        CR_ROOF_FRACTION_EXPLORATORY = np.where(rf["full_coverage"], rf["roof_fraction"], fallback_fraction)
        CR_USED_FALLBACK_EXPLORATORY = ~rf["full_coverage"]

        geometry, centroid_lon, centroid_lat = _build_geometries(df["x_utm"].to_numpy(float), df["y_utm"].to_numpy(float))

        # ---- OPTIONAL pavement (road-surface) layer for the EXPLORATORY
        # reflective-pavement scenario -- see PAVEMENT_PATH. Reuses CR_HEADROOM/
        # CR_HOT directly (NOT a coincidence: both are the SAME statistical
        # screening choice -- "not already near the model's trained albedo
        # ceiling" / "within the hottest 20% of the study area" -- applied to
        # the same `albedo`/`BC` arrays, independent of which surface the
        # reflectance change comes from).
        pv = _load_pavement_fraction(cell_id_arr)
        n_pavement_classified = int((pv["coverage_status"] == "classified").sum())

        # ---- OPTIONAL population exposure layer (see POPULATION EXPOSURE LAYER
        # section below) -- loaded here, NEVER joined into X0/PRED, so it can
        # never reach the model as a predictor regardless of what later code
        # does with _STATE. pop is None if the layer has not been built yet.
        pop = _load_population(cell_id_arr)
        POP_EST = pop["population_est"] if pop else None
        POP_COVERAGE = pop["settled_coverage_fraction"] if pop else None
        HOT20_THRESHOLD_C = RULES["hot20_threshold_C"]

        _STATE = dict(
            booster=booster, PRED=PRED, X0=X0, P0=P0, BC=BC, TRAIN_MIN=TRAIN_MIN, TRAIN_MAX=TRAIN_MAX,
            ELIG=ELIG, ELIGIBILITY_REASON=reason, B_NDVI=B_NDVI, MU=MU, SD=SD, K=K,
            ref_idx=ref_idx, ref_tree=ref_tree, thr_low=thr_low, thr_vlow=thr_vlow,
            wc_bin=wc_bin, COND_P95=COND_P95, built_up_wc=wc, tree_fraction=tf,
            cell_id=cell_id_arr, lat=centroid_lat, lon=centroid_lon,
            geometry=geometry, config=CONFIG, meta=META,
            n_reference_cells=int(len(ref_idx)), n_eligible_citywide=int(ELIG.sum()),
            model_version=MODEL_VERSION, model_version_missing_artifacts=MISSING_ARTIFACTS,
            CR_HEADROOM=CR_HEADROOM, CR_HOT=CR_HOT,
            CR_COVERAGE_STATUS=rf["coverage_status"], CR_TILE_COVERAGE_FRACTION=rf["tile_coverage_fraction"],
            CR_FULL_COVERAGE=rf["full_coverage"], n_coolroof_full_coverage_citywide=n_full_coverage,
            CR_ROOF_FRACTION_STANDARD=CR_ROOF_FRACTION_STANDARD,
            CR_ROOF_FRACTION_EXPLORATORY=CR_ROOF_FRACTION_EXPLORATORY,
            CR_USED_FALLBACK_EXPLORATORY=CR_USED_FALLBACK_EXPLORATORY,
            n_coolroof_eligible_citywide=int(((CR_ROOF_FRACTION_STANDARD > 0) & CR_HEADROOM).sum()),
            PV_FRACTION=pv["pavement_fraction"], PV_COVERAGE_STATUS=pv["coverage_status"],
            PV_AVAILABLE=pv["available"], n_pavement_classified_citywide=n_pavement_classified,
            n_pavement_eligible_citywide=(int(((pv["coverage_status"] == "classified")
                & (pv["pavement_fraction"] >= PAVEMENT_MIN_FRACTION) & CR_HEADROOM).sum()) if pv["available"] else 0),
            POP_EST=POP_EST, POP_COVERAGE=POP_COVERAGE, HOT20_THRESHOLD_C=HOT20_THRESHOLD_C,
            population_data_year=(pop["data_year"] if pop else None),
            n_population_cells_with_data=(int((POP_COVERAGE > 0).sum()) if pop else 0),
            population_total_citywide=(float(POP_EST.sum()) if pop else None),
        )
        return _STATE


def _coolroof_resolve_eligibility(st, data_mode, prioritize_hot):
    """Combines the fixed per-cell pieces from load_state() into this
    REQUEST's actual roof-area-fraction array and eligibility mask,
    separating every concept the spec calls out individually:
      data_available      -- standard: full tile coverage; exploratory: always
                              (the fallback fills every remaining cell)
      positive_roof_area  -- roof_area_fraction > 0 (fixes the bug where a
                              built_up_wc2021 threshold alone, with zero
                              actually-detected roof area, was treated as
                              eligible)
      headroom            -- CR_HEADROOM, a documented screening choice
      hot                 -- CR_HOT, applied ONLY if prioritize_hot is True
    Returns (roof_area_fraction, used_fallback, data_available, eligible, reason)."""
    if data_mode == "exploratory":
        roof_area_fraction = st["CR_ROOF_FRACTION_EXPLORATORY"]
        used_fallback = st["CR_USED_FALLBACK_EXPLORATORY"]
        data_available = np.ones(EXPECTED_N, dtype=bool)
    else:
        roof_area_fraction = st["CR_ROOF_FRACTION_STANDARD"]
        used_fallback = np.zeros(EXPECTED_N, dtype=bool)
        data_available = st["CR_FULL_COVERAGE"]
    roof_area_fraction = np.where(data_available, np.nan_to_num(roof_area_fraction, nan=0.0), 0.0)

    positive_roof_area = data_available & (roof_area_fraction > 1e-9)
    headroom = st["CR_HEADROOM"]
    base_eligible = positive_roof_area & headroom
    eligible = base_eligible & (st["CR_HOT"] if prioritize_hot else np.ones(EXPECTED_N, dtype=bool))

    # Cascading exclusion reason -- data availability screened first, then
    # positive roof area, then headroom, then (only if enabled) heat priority.
    reason = np.full(EXPECTED_N, "excluded_no_coverage_data", dtype=object)
    reason[data_available] = "excluded_zero_roof_area"
    reason[positive_roof_area] = "excluded_no_albedo_headroom"
    reason[base_eligible] = "eligible"
    if prioritize_hot:
        reason[base_eligible & ~st["CR_HOT"]] = "excluded_not_in_hottest_20pct"
        reason[eligible] = "eligible"

    return roof_area_fraction, used_fallback, data_available, eligible, reason


def _predict(st, Xm):
    return st["booster"].predict(xgb.DMatrix(Xm[st["PRED"]], feature_names=st["PRED"])).astype(float)


def _make_scenario(st, inc, mask):
    X0 = st["X0"]
    tree = X0["tree_fraction"].to_numpy()
    wc = X0["built_up_wc2021"].to_numpy()
    room = np.clip(1.0 - wc - tree, 0, None)
    d_tree = np.where(mask, np.minimum(inc, room), 0.0)
    new_tree = np.clip(tree + d_tree, None, 1.0)
    d_tree = new_tree - tree
    Xs = X0.copy()
    Xs["tree_fraction"] = new_tree
    ndvi = X0["ndvi"].to_numpy()
    Xs["ndvi"] = np.clip(ndvi + st["B_NDVI"] * d_tree, st["TRAIN_MIN"]["ndvi"], st["TRAIN_MAX"]["ndvi"])
    return Xs, d_tree > 0, d_tree


def _classify(d, mod, lo, vlo):
    return np.where(~mod, "unmodified", np.where(d > vlo, "very_low_support", np.where(d > lo, "low_support", "well_supported")))


def _support(st, Xs, mod):
    Zs = ((Xs - st["MU"]) / st["SD"]).to_numpy()
    q = np.where(mod)[0]
    d = np.full(EXPECTED_N, np.nan)
    if mod.any():
        dm, _ = knn_mean_excl_self(st["ref_tree"], st["ref_idx"], Zs[mod], q, st["K"])
        d[mod] = dm
    tf_now = Xs["tree_fraction"].to_numpy()
    cond_exceed = mod & (tf_now > st["COND_P95"].reindex(st["wc_bin"]).to_numpy())
    return d, _classify(d, mod, st["thr_low"], st["thr_vlow"]), cond_exceed


def _resolve_selection(st, bounds):
    """Parses/validates bounds and returns the boolean selection mask. Shared
    by run_custom_scenario, eligibility_breakdown and the alternatives
    evaluator so "which cells are selected" has exactly one implementation."""
    n = EXPECTED_N
    if bounds is None:
        return np.ones(n, dtype=bool)
    try:
        (south, west), (north, east) = bounds
        south, west, north, east = float(south), float(west), float(north), float(east)
    except (TypeError, ValueError, IndexError):
        raise InvalidScenarioInput("bounds must be [[south, west], [north, east]]")
    if not all(np.isfinite(v) for v in (south, west, north, east)):
        raise InvalidScenarioInput("bounds must contain finite numbers")
    if south > north or west > east:
        raise InvalidScenarioInput("bounds must satisfy south <= north and west <= east")
    lat, lon = st["lat"], st["lon"]
    sel = (lat >= south) & (lat <= north) & (lon >= west) & (lon <= east)
    if not sel.any():
        raise InvalidScenarioInput("The selected extent contains no baseline cells")
    return sel


def _validate_increment(increment_pp):
    if isinstance(increment_pp, bool) or not isinstance(increment_pp, (int, float)):
        raise InvalidScenarioInput("tree_increase_pp must be a number")
    increment_pp = float(increment_pp)
    if not np.isfinite(increment_pp):
        raise InvalidScenarioInput("tree_increase_pp must be finite")
    if increment_pp < MIN_INCREMENT_PP or increment_pp > MAX_INCREMENT_PP:
        raise InvalidScenarioInput(f"tree_increase_pp must be between {MIN_INCREMENT_PP} and {MAX_INCREMENT_PP}")
    return increment_pp


def _or_none(x):
    return x if (x is not None and np.isfinite(x)) else None


# ---------------------------------------------------------------------------
# POPULATION EXPOSURE LAYER. Entirely separate from the XGBoost model: the
# population array is never part of X0/PRED, never influences eligibility,
# capacity, support classification or any predictor value, and is not
# retrained or refit with the model. It is read from the OPTIONAL file at
# POPULATION_PATH (see scripts/build_population_by_cell.py, DATA_SOURCES.md)
# and reported purely as residential exposure CONTEXT alongside a scenario's
# LST results -- e.g. "how many people live in cells that warmed/cooled",
# never "how many people were helped/harmed" (a health/causal claim this
# project does not make). Both functions below return None when the layer
# has not been built, so absence is always explicit, never a silent zero.
# ---------------------------------------------------------------------------
def _population_coverage_fields(sel, pop, cov):
    """Shared coverage-semantics block for both population_baseline_summary
    and _population_scenario_summary -- kept in ONE place so the two never
    drift into reporting the same concept under different names or math.

    Separates, per the audit brief, concepts that the earlier single
    "population data coverage" label conflated:
      - n_selected_cells: the denominator.
      - n_selected_cells_with_any_settled_area: cells where WorldPop's BSGM
        classifies AT LEAST SOME of the cell's area as settled (> 0). This
        is NOT "cells with data" vs "cells missing data" -- every cell in
        this layer has a definite, validated value (see _load_population's
        loader checks); a cell with 0 settled area has a confident "model
        classifies this as unsettled" result, not an unprocessed gap.
      - pct_selected_area_settled: the AREA-WEIGHTED share of the selected
        land that WorldPop classifies as settled -- a more informative
        single number than a cell-count threshold, since it is not sensitive
        to how a 1%-settled cell and a 100%-settled cell both count as "1"
        in the cell-count version.
      - population_layer_row_complete: True iff every one of this project's
        cell_ids has a validated row in population_by_cell.csv (checked by
        _load_population at process startup, which raises loudly rather
        than silently degrading if not). This is the genuinely distinct
        "do we have ANY classification for this cell at all" concept --
        geographic/processing completeness -- separate from the settled-
        vs-unsettled classification above. As of the 2026-10-25 pipeline
        fix (conservative 4-corner+densified read window, verified before
        processing begins), this is always True for the deployed layer;
        exposed explicitly rather than assumed so a future regression would
        be visible here, not silently absorbed into a cell's estimate."""
    n_sel = int(sel.sum())
    n_sel_with_any_settled = int((sel & (cov > 0)).sum())
    area_settled_pct = round(100 * float(cov[sel].mean()), 1) if n_sel else None
    return {
        "n_selected_cells": n_sel,
        "n_selected_cells_with_any_settled_area": n_sel_with_any_settled,
        "pct_selected_cells_with_any_settled_area": round(100 * n_sel_with_any_settled / n_sel, 1) if n_sel else None,
        "pct_selected_area_settled": area_settled_pct,
        "population_layer_row_complete": True,
    }


def population_baseline_summary(bounds):
    """Selection-level indicators that need ONLY the baseline (no scenario
    run): population in the selection, and population in cells at/above the
    same disclosed hottest-20% citywide threshold used by the greening and
    cool-roof eligibility rules (RULES['hot20_threshold_C'] / HOT20_THRESHOLD_C
    -- reused, not a new invented cut-off). Used by GET /api/population."""
    st = load_state()
    sel = _resolve_selection(st, bounds)
    pop = st["POP_EST"]
    if pop is None:
        return {"available": False, "reason": "population_by_cell.csv not found -- run scripts/build_population_by_cell.py"}
    cov = st["POP_COVERAGE"]
    hot = st["BC"] >= st["HOT20_THRESHOLD_C"]
    n_sel = int(sel.sum())
    return {
        "available": True,
        "population_data_year": st["population_data_year"],
        "population_source": POPULATION_SOURCE_NOTE,
        **_population_coverage_fields(sel, pop, cov),
        "resident_population_est_selected": round(float(pop[sel].sum()), 0),
        "baseline_hot_threshold_c": round(float(st["HOT20_THRESHOLD_C"]), 3),
        "baseline_hot_threshold_definition": "hottest 20% of cells citywide by baseline_corrected_lst_c (same convention as greening/cool-roof eligibility)",
        "n_selected_cells_at_or_above_hot_threshold": int((sel & hot).sum()),
        "resident_population_est_selected_at_or_above_hot_threshold": round(float(pop[sel & hot].sum()), 0),
        "disclaimer": POPULATION_DISCLAIMER,
    }


def _population_scenario_summary(st, sel, modified, delta_lst):
    """Scenario-run-dependent population indicators: population in modified/
    cooling/warming cells, the population-WEIGHTED mean predicted delta-LST
    (never an unweighted mean presented as if it were population-weighted),
    and the SAME baseline-hotspot indicator population_baseline_summary()
    reports for GET /api/population -- included here too (not just there) so
    a completed run's OWN population_summary is a self-contained snapshot:
    dist/results.js must never need a second, separate /api/population call
    just to show "population in baseline-hot cells" for an already-completed
    run (see INTEGRATION.md Phase 18 -- that second call made the figure
    silently re-fetched/re-computed on every page load/refresh instead of
    being part of the immutable saved run).
    Called from both run_scenario_with_suggestions and
    run_coolroof_scenario_with_suggestions with their own sel/modified/
    delta_lst arrays -- the computation itself is intervention-agnostic."""
    pop = st["POP_EST"]
    if pop is None:
        return {"available": False, "reason": "population_by_cell.csv not found -- run scripts/build_population_by_cell.py"}
    cov = st["POP_COVERAGE"]
    cooling = modified & (delta_lst < -1e-6)
    warming = modified & (delta_lst > 1e-6)
    hot = st["BC"] >= st["HOT20_THRESHOLD_C"]
    n_sel = int(sel.sum())
    n_mod = int(modified.sum())
    pop_sel = float(pop[sel].sum())
    pop_mod = float(pop[modified].sum())

    def pw_mean(mask):
        w = pop[mask]
        if w.sum() <= 0:
            return None
        return float(np.average(delta_lst[mask], weights=w))

    return {
        "available": True,
        "population_data_year": st["population_data_year"],
        "population_source": POPULATION_SOURCE_NOTE,
        **_population_coverage_fields(sel, pop, cov),
        "n_modified_cells_with_any_settled_area": int((modified & (cov > 0)).sum()),
        "pct_modified_area_settled": round(100 * float(cov[modified].mean()), 1) if n_mod else None,
        "n_modified_cells": n_mod,
        "resident_population_est_selected": round(pop_sel, 0),
        "resident_population_est_modified_cells": round(pop_mod, 0),
        "resident_population_in_cooling_cells": round(float(pop[cooling].sum()), 0),
        "resident_population_in_warming_cells": round(float(pop[warming].sum()), 0),
        "population_weighted_mean_delta_lst_c_selected_extent": _or_none(
            round(pw_mean(sel), 6) if pw_mean(sel) is not None else None),
        "population_weighted_mean_delta_lst_c_modified_cells": _or_none(
            round(pw_mean(modified), 6) if pw_mean(modified) is not None else None),
        "baseline_hot_threshold_c": round(float(st["HOT20_THRESHOLD_C"]), 3),
        "baseline_hot_threshold_definition": "hottest 20% of cells citywide by baseline_corrected_lst_c (same convention as greening/cool-roof eligibility)",
        "n_selected_cells_at_or_above_hot_threshold": int((sel & hot).sum()),
        "resident_population_est_selected_at_or_above_hot_threshold": round(float(pop[sel & hot].sum()), 0),
        "disclaimer": POPULATION_DISCLAIMER,
    }


def _compute_core(st, increment_pp, sel):
    """The scenario math only -- no GeoJSON features. Returns (meta, delta_lst,
    modified, d_tree, cls). Shared by the primary run and every alternative
    evaluated for the suggestions panel, so they are always the exact same
    computation, just with a different increment."""
    mask = st["ELIG"] & sel
    inc = increment_pp / 100.0
    Xs, modified, d_tree = _make_scenario(st, inc, mask)

    ps = _predict(st, Xs)
    delta_lst = ps - st["P0"]
    d_support, cls, cond_exceed = _support(st, Xs, modified)

    tier, tier_msg = classify_policy(increment_pp)
    n_selected = int(sel.sum())
    n_eligible_sel = int((st["ELIG"] & sel).sum())
    n_modified = int(modified.sum())
    cap_limited = modified & (100 * d_tree < increment_pp - 1e-9)
    n_cap_limited = int(cap_limited.sum())
    low_sup = modified & (cls == "low_support")
    vlow_sup = modified & (cls == "very_low_support")
    warming = modified & (delta_lst > 1e-6)

    sel_area_km2 = n_selected * CELL_AREA_KM2
    mean_change_selected = float(delta_lst[sel].mean()) if n_selected else float("nan")
    mean_change_modified = float(delta_lst[modified].mean()) if n_modified else float("nan")

    meta = {
        "intervention": "urban-greening",
        "requested_increment_pp": increment_pp,
        "policy_tier": tier,
        "policy_message": tier_msg,
        "n_selected_cells": n_selected,
        "selected_area_km2": round(sel_area_km2, 2),
        "n_eligible_cells": n_eligible_sel,
        "n_modified_cells": n_modified,
        "modified_area_km2": round(n_modified * CELL_AREA_KM2, 2),
        "n_capacity_limited_cells": n_cap_limited,
        "mean_actual_delta_tree_pp_modified": _or_none(round(float(100 * d_tree[modified].mean()), 4)) if n_modified else None,
        "min_actual_delta_tree_pp_modified": _or_none(round(float(100 * d_tree[modified].min()), 4)) if n_modified else None,
        "max_actual_delta_tree_pp_modified": _or_none(round(float(100 * d_tree[modified].max()), 4)) if n_modified else None,
        "n_low_support_modified": int(low_sup.sum()),
        "n_very_low_support_modified": int(vlow_sup.sum()),
        "n_warming_modified": int(warming.sum()),
        "mean_delta_lst_c_selected_extent": _or_none(round(mean_change_selected, 6)),
        "mean_delta_lst_c_modified_cells": _or_none(round(mean_change_modified, 6)),
        "disclaimer": DISCLAIMER,
        "model_version": st["model_version"],
    }
    return meta, delta_lst, modified, d_tree, cls


def _population_feature_property(st):
    """Per-cell population fields to merge into every exported GeoJSON
    feature's properties (and therefore into the CSV export, which is built
    from the same features -- see dist/downloads.js). Returns a function
    taking a cell index and returning a dict, so callers can do
    `**pop_fn(i)` inline. When the population layer is not built,
    returns explicit `None`s (never 0 -- a missing layer is not the same
    as a cell with zero estimated residents, see
    backend/engine.py's POPULATION EXPOSURE LAYER section and
    DATA_SOURCES.md section 8). Units: resident_population_est is a COUNT
    of people (not a density); settled_pixel_coverage_fraction is a
    dimensionless share in [0, 1] of the cell's area classified as settled
    by the source model (WorldPop BSGM) -- 0 means "classified unsettled",
    not "no data" (see populationCoverageNote in the UI)."""
    pop = st["POP_EST"]
    cov = st["POP_COVERAGE"]
    if pop is None:
        return lambda i: {"resident_population_est": None, "settled_pixel_coverage_fraction": None}
    return lambda i: {
        "resident_population_est": round(float(pop[i]), 2),
        "settled_pixel_coverage_fraction": round(float(cov[i]), 4),
    }


def _build_features(st, sel, scenario_corrected, modified, d_tree, cls):
    idx = np.where(sel)[0]
    geometry = st["geometry"]
    cell_id = st["cell_id"]
    elig = st["ELIG"]
    pop_fields = _population_feature_property(st)
    return [
        {
            "type": "Feature",
            "geometry": geometry[i],
            "properties": {
                "cell_id": cell_id[i],
                "lst_after": round(float(scenario_corrected[i]), 6),
                "eligible": bool(elig[i]),
                "modified": bool(modified[i]),
                "delta_tree_pp_actual": round(float(100 * d_tree[i]), 6),
                "support_class": str(cls[i]),
                **pop_fields(i),
            },
        }
        for i in idx
    ]


def run_custom_scenario(increment_pp, bounds):
    """Single-scenario entry point (no suggestions). Kept for the reproduction
    script and for any caller that only needs one result."""
    increment_pp = _validate_increment(increment_pp)
    st = load_state()
    sel = _resolve_selection(st, bounds)
    meta, delta_lst, modified, d_tree, cls = _compute_core(st, increment_pp, sel)
    scenario_corrected = st["BC"] + delta_lst
    features = _build_features(st, sel, scenario_corrected, modified, d_tree, cls)
    return {"type": "FeatureCollection", "features": features, "scenario_meta": meta}


def _exclusion_breakdown(st, sel):
    reasons = st["ELIGIBILITY_REASON"][sel]
    vals, counts = np.unique(reasons, return_counts=True)
    return {str(v): int(c) for v, c in zip(vals, counts)}


def eligibility_breakdown(bounds):
    """Cheap pre-run check: no XGBoost inference, just the fixed citywide
    eligibility mask intersected with the selection, plus WHY excluded cells
    were excluded. Safe to call frequently (e.g. whenever the user edits the
    extent), independent of any requested increment. Also returns the eligible
    cell_ids within the selection (citywide eligible cells number 2,289, so
    even a whole-city request stays a small, cheap payload of id strings) so
    the frontend can highlight them on the already-loaded baseline layer
    without needing a full scenario run first."""
    st = load_state()
    sel = _resolve_selection(st, bounds)
    elig_sel = st["ELIG"] & sel
    n_selected = int(sel.sum())
    n_eligible = int(elig_sel.sum())
    reasons = _exclusion_breakdown(st, sel)
    return {
        "n_selected_cells": n_selected,
        "n_eligible_cells": n_eligible,
        "exclusion_reasons": reasons,
        "n_eligible_citywide": st["n_eligible_citywide"],
        "eligible_cell_ids": st["cell_id"][elig_sel].tolist(),
    }


def _nonmonotonic_count(pp_a, delta_a, mod_a, pp_b, delta_b, mod_b):
    """Cells modified under BOTH scenarios where the larger-increment scenario
    predicts less cooling than the smaller-increment one -- the same
    definition as the notebook's G1-vs-G2 diagnostic, generalised to any pair
    of increments actually evaluated here (not inferred, not assumed)."""
    if abs(pp_a - pp_b) < 1e-9:
        return 0
    if pp_a < pp_b:
        delta_lo, mod_lo, delta_hi, mod_hi = delta_a, mod_a, delta_b, mod_b
    else:
        delta_lo, mod_lo, delta_hi, mod_hi = delta_b, mod_b, delta_a, mod_a
    both = mod_lo & mod_hi
    if not both.any():
        return 0
    cool_lo = -delta_lo[both]
    cool_hi = -delta_hi[both]
    return int((cool_hi < cool_lo - 1e-6).sum())


def _pick_alternative_candidates(st, primary_pp, primary_meta, sel):
    """Deterministic, explainable selection of a SMALL comparison set. Every
    candidate is tied to a concrete rule -- never arbitrary, never chosen to
    maximise predicted cooling."""
    candidates = []  # list of (pp, rule)

    def add(pp, rule):
        pp = round(float(pp), 4)
        if pp <= 0 or pp > MAX_INCREMENT_PP:
            return
        if abs(pp - primary_pp) < 1e-6:
            return
        if any(abs(pp - c[0]) < 1e-6 for c in candidates):
            return
        candidates.append((pp, rule))

    if primary_meta["n_eligible_cells"] > 0:
        for ref in REFERENCE_TESTED_PP:
            add(ref, "reference_check")

    if primary_meta["n_capacity_limited_cells"] > 0:
        mask = st["ELIG"] & sel
        room = np.clip(1.0 - st["built_up_wc"] - st["tree_fraction"], 0, None)
        room_elig = room[mask]
        if room_elig.size:
            safe_pp = float(np.floor(np.min(room_elig) * 100.0 * 10000) / 10000)
            add(safe_pp, "capacity_safe")

    n_mod = primary_meta["n_modified_cells"]
    if n_mod:
        low_frac = (primary_meta["n_low_support_modified"] + primary_meta["n_very_low_support_modified"]) / n_mod
        if low_frac > 0.05 and primary_pp > 1:
            add(primary_pp / 2.0, "reduced_for_support")

    return candidates[:MAX_ALTERNATIVES]


def _evaluate_alternatives(st, primary_pp, primary_meta, primary_delta, primary_modified, sel):
    candidates = _pick_alternative_candidates(st, primary_pp, primary_meta, sel)
    alternatives = []
    for pp, rule in candidates:
        meta, delta_lst, modified, d_tree, cls = _compute_core(st, pp, sel)
        n_nonmono = _nonmonotonic_count(primary_pp, primary_delta, primary_modified, pp, delta_lst, modified)
        alternatives.append({**meta, "rule": rule, "alternative_id": f"{rule}:{pp:g}", "n_nonmonotonic_vs_current": n_nonmono})
    return alternatives


def _generate_recommendations(primary_pp, meta, alternatives, st, sel):
    """Deterministic, rule-based findings. Each entry: code (maps to a
    bilingual template client-side), severity, numeric evidence, and a
    suggested action code. No tree counts, costs, water needs or planting
    feasibility are invented here -- only what the model/selection/eligibility
    actually show."""
    recs = []
    n_sel = meta["n_selected_cells"]
    n_elig = meta["n_eligible_cells"]
    n_mod = meta["n_modified_cells"]

    if n_elig == 0:
        reasons = _exclusion_breakdown(st, sel)
        excludable = {k: v for k, v in reasons.items() if k not in ("eligible",)}
        top_reason, top_count = max(excludable.items(), key=lambda kv: kv[1]) if excludable else (None, 0)
        recs.append({
            "code": "no_eligible_cells", "severity": "info",
            "evidence": {"n_selected": n_sel, "top_reason": top_reason, "top_reason_count": top_count, "reasons": reasons},
            "action": "edit_area",
        })
        return recs

    if primary_pp == 0:
        recs.append({"code": "zero_increment", "severity": "info", "evidence": {}, "action": "none"})
        return recs

    frac_elig = n_elig / n_sel if n_sel else 0.0
    if frac_elig < 0.05 or n_elig < 10:
        recs.append({
            "code": "few_eligible_cells", "severity": "info",
            "evidence": {"n_eligible": n_elig, "n_selected": n_sel, "pct_eligible": round(100 * frac_elig, 2),
                         "mean_change_selected": meta["mean_delta_lst_c_selected_extent"],
                         "mean_change_modified": meta["mean_delta_lst_c_modified_cells"]},
            "action": "inspect_modified",
        })

    if n_mod and meta["n_capacity_limited_cells"]:
        safe = next((a for a in alternatives if a["rule"] == "capacity_safe"), None)
        recs.append({
            "code": "capacity_limited", "severity": "warning",
            "evidence": {"requested": primary_pp, "n_capacity_limited": meta["n_capacity_limited_cells"], "n_modified": n_mod,
                         "mean_actual": meta["mean_actual_delta_tree_pp_modified"],
                         "safe_alt_pp": safe["requested_increment_pp"] if safe else None},
            "action": "compare_alternative" if safe else "none", "alt_rule": "capacity_safe" if safe else None,
            "alt_id": safe["alternative_id"] if safe else None,
        })

    if n_mod:
        low_frac = (meta["n_low_support_modified"] + meta["n_very_low_support_modified"]) / n_mod
        if low_frac > 0.05:
            # Suggest a lower increase only after its actual support improves.
            better = [a for a in alternatives
                      if a["requested_increment_pp"] < primary_pp and a["n_modified_cells"] > 0
                      and (a["n_low_support_modified"] + a["n_very_low_support_modified"]) / a["n_modified_cells"] < low_frac - 1e-9]
            reduced = min(better, key=lambda a: abs(a["requested_increment_pp"] - primary_pp / 2)) if better else None
            recs.append({
                "code": "low_support_share", "severity": "warning",
                "evidence": {"n_low": meta["n_low_support_modified"], "n_very_low": meta["n_very_low_support_modified"],
                             "pct": round(100 * low_frac, 2), "reduced_alt_pp": reduced["requested_increment_pp"] if reduced else None,
                             "alternative_low_support_pct": 100 * (reduced["n_low_support_modified"] + reduced["n_very_low_support_modified"]) / reduced["n_modified_cells"] if reduced else None},
                "action": "compare_alternative" if reduced else "caution_only", "alt_rule": reduced["rule"] if reduced else None,
                "alt_id": reduced["alternative_id"] if reduced else None,
            })

    if meta["n_warming_modified"]:
        recs.append({
            "code": "warming_detected", "severity": "warning",
            "evidence": {"n_warming": meta["n_warming_modified"], "n_modified": n_mod},
            "action": "inspect_warming",
        })

    nonmono_alts = [a for a in alternatives if a.get("n_nonmonotonic_vs_current", 0) > 0]
    if nonmono_alts:
        worst = max(nonmono_alts, key=lambda a: a["n_nonmonotonic_vs_current"])
        recs.append({
            "code": "nonmonotonic_detected", "severity": "warning",
            "evidence": {"alt_pp": worst["requested_increment_pp"], "n_cells": worst["n_nonmonotonic_vs_current"], "current_pp": primary_pp,
                         "lower_pp": min(primary_pp, worst["requested_increment_pp"]), "higher_pp": max(primary_pp, worst["requested_increment_pp"])},
            "action": "compare_alternative", "alt_rule": worst["rule"], "alt_id": worst["alternative_id"],
        })

    if meta["policy_tier"] == "exploratory":
        recs.append({
            "code": "exploratory_value", "severity": "caution",
            "evidence": {"requested": primary_pp, "interp_range": INTERP_RANGE_PP},
            "action": "compare_alternative" if any(a["rule"] == "reference_check" for a in alternatives) else "caution_only",
            "alt_rule": "reference_check",
            "alt_id": next((a["alternative_id"] for a in alternatives if a["rule"] == "reference_check"), None),
        })

    if n_mod and meta["mean_delta_lst_c_modified_cells"] is not None and meta["mean_delta_lst_c_selected_extent"] is not None:
        mean_mod = meta["mean_delta_lst_c_modified_cells"]
        mean_sel = meta["mean_delta_lst_c_selected_extent"]
        if abs(mean_mod) > 0.05 and abs(mean_sel) < 0.02 and n_sel and n_mod < 0.2 * n_sel:
            recs.append({
                "code": "diluted_average", "severity": "info",
                "evidence": {"mean_modified": mean_mod, "mean_selected": mean_sel, "n_modified": n_mod, "n_selected": n_sel},
                "action": "inspect_modified",
            })

    if not recs:
        recs.append({"code": "no_concerns", "severity": "positive", "evidence": {"n_modified": n_mod}, "action": "none"})

    return recs


def run_scenario_with_suggestions(increment_pp, bounds):
    """Primary entry point for /api/scenario: runs the requested scenario in
    full (features + meta) and additionally evaluates a small, rule-derived
    set of alternative increments through this SAME engine and SAME
    selection, returning a `suggestions` block with the comparison data and
    deterministic recommendations. No LLM; every number is recomputed here,
    not guessed."""
    increment_pp = _validate_increment(increment_pp)
    st = load_state()
    sel = _resolve_selection(st, bounds)

    meta, delta_lst, modified, d_tree, cls = _compute_core(st, increment_pp, sel)
    scenario_corrected = st["BC"] + delta_lst
    features = _build_features(st, sel, scenario_corrected, modified, d_tree, cls)

    alternatives = _evaluate_alternatives(st, increment_pp, meta, delta_lst, modified, sel)
    recommendations = _generate_recommendations(increment_pp, meta, alternatives, st, sel)
    population_summary = _population_scenario_summary(st, sel, modified, delta_lst)

    return {
        "type": "FeatureCollection",
        "features": features,
        "scenario_meta": meta,
        "suggestions": {"alternatives": alternatives, "recommendations": recommendations},
        "population_summary": population_summary,
    }


# ---------------------------------------------------------------------------
# COOL-ROOF SCENARIO entry points. Structurally parallel to the greening
# functions above (same _predict/_support/_nonmonotonic_count/_resolve_selection
# primitives, which are genuinely generic over which predictor changed), but
# kept as separate functions rather than a generalised/parametrised version
# of the greening ones -- this is deliberate: it keeps the working, tested
# greening path completely untouched by this addition. See the COOL-ROOF
# SCENARIO comment above COOLROOF_MIN_PP for the methodology and citation.
# ---------------------------------------------------------------------------

def _validate_increment_coolroof(increment_pp):
    if isinstance(increment_pp, bool) or not isinstance(increment_pp, (int, float)):
        raise InvalidScenarioInput("roof_reflectance_pp must be a number")
    increment_pp = float(increment_pp)
    if not np.isfinite(increment_pp):
        raise InvalidScenarioInput("roof_reflectance_pp must be finite")
    if increment_pp < COOLROOF_MIN_PP or increment_pp > COOLROOF_MAX_PP:
        raise InvalidScenarioInput(f"roof_reflectance_pp must be between {COOLROOF_MIN_PP} and {COOLROOF_MAX_PP}")
    return increment_pp


def _validate_treated_fraction_pct(treated_fraction_pct):
    """REQUIRED, no default -- per spec, a cool-roof request without an
    explicit treated-area choice must fail loudly, not silently assume
    100% (or any other value). "Treat all estimated roof area" is a valid
    explicit choice (pass 100), just never an implicit one."""
    if treated_fraction_pct is None:
        raise InvalidScenarioInput(
            "treated_fraction_pct is required: the percentage of the ESTIMATED roof area that is "
            "treated (0-100). There is no default -- pass 100 explicitly for a 'treat all estimated "
            "roof area' hypothetical scenario if that is what you want."
        )
    if isinstance(treated_fraction_pct, bool) or not isinstance(treated_fraction_pct, (int, float)):
        raise InvalidScenarioInput("treated_fraction_pct must be a number")
    treated_fraction_pct = float(treated_fraction_pct)
    if not np.isfinite(treated_fraction_pct) or treated_fraction_pct < 0 or treated_fraction_pct > 100:
        raise InvalidScenarioInput("treated_fraction_pct must be between 0 and 100")
    return treated_fraction_pct


def _validate_data_mode(data_mode):
    # None (param omitted) -> the documented default; anything else (including
    # an explicitly-sent empty string or a wrong type) is checked against the
    # real allowed set below, never silently coerced by truthiness (the
    # previous `data_mode or "standard"` would have also replaced an
    # explicitly-sent "" with "standard" instead of rejecting it).
    if data_mode is None:
        return "standard"
    if data_mode not in COOLROOF_DATA_MODES:
        raise InvalidScenarioInput(f"data_mode must be one of {COOLROOF_DATA_MODES}, got {data_mode!r}")
    return data_mode


def _validate_bool_param(value, name, default=False):
    """THE ONE explicit, documented boolean-parsing policy for every boolean
    field that arrives inside a free-form JSON object (ScenarioRequest.
    parameters, and any internal function taking a raw request value) --
    values Pydantic does NOT type-check individually, unlike a named
    top-level request-model field (e.g. EligibilityRequest.
    prioritize_hottest_20pct), which Pydantic itself already safely parses
    before this code ever runs.

    STRICT: only an actual JSON boolean (Python True/False after FastAPI's
    JSON decoding) is accepted. Missing/null uses `default`. Every other
    JSON type -- a string (INCLUDING "false"/"true", which Python's own
    bool(x) truthiness would silently and WRONGLY turn into True for any
    non-empty string such as "false") is encoded as a bool, a number, a
    list, an object -- is REJECTED with an actionable 400, never guessed
    at. This is deliberately stricter than some JSON-boolean-ish parsing
    conventions (e.g. accepting "true"/"false" strings case-insensitively)
    because this project prioritises an unambiguous, auditable contract
    over client convenience for a scientific API."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    raise InvalidScenarioInput(f"{name} must be a JSON boolean (true or false), got {type(value).__name__}: {value!r}")


def classify_policy_coolroof(increment_pp):
    """Returns (tier, message). Unlike greening, there are no prior
    cell-by-cell-verified reference points for cool roofs (no equivalent of
    the G1/G2 notebook reproduction), so this never claims a "reference
    tested" or "densely-sampled interpolation range" tier for ANY value --
    doing so would fabricate a confidence this scenario has no basis for.
    The only real reliability signal for any cool-roof run is its own
    multivariate support diagnostic, always computed fresh below."""
    if increment_pp == 0:
        return "zero", "Zero reflectance increase: control case, no roof treatment is applied."
    if increment_pp > COOLROOF_APPLICATION_INPUT_MAX_PP:
        return "exceeds_application_limit", (
            f"Requested increase ({increment_pp:g} pp) exceeds this application's input limit "
            f"(~{COOLROOF_APPLICATION_INPUT_MAX_PP:g} pp, derived from published traditional-vs-cool-coating "
            "reflectance ranges -- see DATA_SOURCES.md). This is NOT a claim that every real roof could "
            "reach exactly this limit (true feasibility depends on each roof's own starting and final "
            "reflectance, which are not measured here); it is a conservative application-level ceiling. "
            "The request is honoured but the applied reflectance term is capped at this limit before any "
            "separate statistical/model-domain capping -- see n_capped_by_application_limit_cells and "
            "application_input_max_reflectance_pp in the response."
        )
    return "evaluated", (
        "Roof-reflectance scenario value. No pre-verified reference points exist for cool roofs "
        "(unlike the +3/+6 percentage-point greening references) -- rely on this run's own support "
        "diagnostic, not on the requested value's size, to judge statistical reliability."
    )


def _make_scenario_coolroof(st, inc, treated_fraction, roof_area_fraction, mask):
    """inc: requested roof-coating reflectance increase, as a fraction
    (already /100). treated_fraction: USER-SUPPLIED fraction (0..1) of the
    estimated roof area that is treated -- no default, see
    _validate_treated_fraction_pct. roof_area_fraction: per-cell array
    already resolved for this request's data_mode by
    _coolroof_resolve_eligibility() (measured and/or literature fallback,
    caller's choice, never decided silently in here). Only `albedo`
    changes; every other predictor (including tree_fraction and ndvi) is
    copied through unmodified.

    The whole-cell albedo change is computed as an explicitly area-weighted
    approximation with THREE separate, independently named, caller-visible
    terms (never collapsed into one undocumented multiplier):

        change in cell albedo = roof_area_fraction * treated_fraction * reflectance_change

    This area-weighted approximation assumes roofs contribute to whole-cell
    albedo in direct proportion to their area share and that the albedo
    predictor responds linearly to a sub-area reflectance change --
    reasonable to first order for a satellite-aggregated broadband
    reflectance value, but not verified against a radiative-transfer or
    sub-pixel unmixing model; treat the result as an approximation, not a
    physically-resolved computation, even where roof_area_fraction itself
    is a real measurement rather than a transferred estimate. Footprint
    area is itself a PROXY for horizontal roof area (orthophoto
    foreshortening, ML-detection omissions/false-positives -- see
    DATA_SOURCES.md), not a survey measurement.

    Two bounds are enforced SEPARATELY and reported separately (see
    _compute_core_coolroof): an APPLICATION INPUT LIMIT on the requested
    reflectance_change itself (NOT a claimed universal physical maximum --
    see COOLROOF_APPLICATION_INPUT_MAX_PP's own docstring), and the existing
    STATISTICAL/model-domain bound on the resulting whole-cell albedo (never
    extrapolate past TRAIN_MAX). Passing the second does not imply the
    first, and vice versa. Neither request is ever silently substituted:
    both the requested and applied values are returned for every cell."""
    X0 = st["X0"]
    albedo = X0["albedo"].to_numpy()

    inc_capped = min(inc, COOLROOF_APPLICATION_INPUT_MAX_PP / 100.0)

    raw_delta = np.where(mask, roof_area_fraction * treated_fraction * inc_capped, 0.0)
    room = np.clip(st["TRAIN_MAX"]["albedo"] - albedo, 0, None)  # SEPARATE check: never extrapolate past the model's trained albedo range
    d_albedo = np.minimum(raw_delta, room)
    Xs = X0.copy()
    Xs["albedo"] = albedo + d_albedo
    modified = d_albedo > 1e-9
    roof_share_x_treated = roof_area_fraction * treated_fraction
    applied_reflectance_fraction = np.where(modified, d_albedo / np.maximum(roof_share_x_treated, 1e-9), 0.0)
    capped_by_application_limit = mask & (inc > inc_capped + 1e-12)
    return Xs, modified, applied_reflectance_fraction, d_albedo, capped_by_application_limit


COOLROOF_SCHEMA_VERSION = 2  # bump whenever scenario_meta/feature-property field NAMES or SEMANTICS change


def _compute_core_coolroof(st, increment_pp, treated_fraction_pct, data_mode, prioritize_hot, sel):
    """Cool-roof analogue of _compute_core, now parametrised by the three
    request-level choices the spec requires (treated_fraction_pct,
    data_mode, prioritize_hot) instead of fixed module constants.
    applied_reflectance_fraction is the direct analogue of greening's
    d_tree: "the real increment achieved, in the SAME units as what was
    requested" (roof-reflectance points), already accounting for the
    roof-area term, the treated-fraction term, and the albedo-headroom cap."""
    roof_area_fraction, used_fallback, data_available, eligible, reason = _coolroof_resolve_eligibility(st, data_mode, prioritize_hot)
    mask = eligible & sel
    inc = increment_pp / 100.0
    treated_fraction = treated_fraction_pct / 100.0
    Xs, modified, applied_reflectance_fraction, d_albedo, capped_by_limit = _make_scenario_coolroof(
        st, inc, treated_fraction, roof_area_fraction, mask)

    ps = _predict(st, Xs)
    delta_lst = ps - st["P0"]
    # The support reference population and LOO-calibrated thresholds are
    # properties of the 12-dimensional predictor SPACE and the
    # comparable-urban reference set, not of which single predictor moved to
    # reach a query point -- reusing st["ref_tree"]/thr_low/thr_vlow here is
    # the SAME statistical machinery applied honestly to a different
    # scenario, not a reuse of the (explicitly forbidden) greening
    # ELIGIBILITY mask, which is a different thing (WHICH cells qualify).
    d_support, cls, _ = _support(st, Xs, modified)

    tier, tier_msg = classify_policy_coolroof(increment_pp)
    n_selected = int(sel.sum())
    n_eligible_sel = int(mask.sum())
    n_data_available_sel = int((data_available & sel).sum())
    n_positive_roof_area_sel = int((data_available & (roof_area_fraction > 1e-9) & sel).sum())
    n_modified = int(modified.sum())
    cap_limited = modified & (100 * applied_reflectance_fraction < increment_pp - 1e-6)
    n_cap_limited = int(cap_limited.sum())
    low_sup = modified & (cls == "low_support")
    vlow_sup = modified & (cls == "very_low_support")
    warming = modified & (delta_lst > 1e-6)

    sel_area_km2 = n_selected * CELL_AREA_KM2
    mean_change_selected = float(delta_lst[sel].mean()) if n_selected else float("nan")
    mean_change_modified = float(delta_lst[modified].mean()) if n_modified else float("nan")
    applied_pp_modified = 100.0 * applied_reflectance_fraction[modified]
    n_capped_by_limit = int((capped_by_limit & sel).sum())
    n_used_fallback_modified = int((used_fallback & modified).sum())

    estimated_roof_area_km2_modified = float(roof_area_fraction[modified].sum()) * CELL_AREA_KM2 if n_modified else 0.0
    assumed_treated_roof_area_km2_modified = estimated_roof_area_km2_modified * treated_fraction

    meta = {
        "schema_version": COOLROOF_SCHEMA_VERSION,
        "intervention": "cool-roofs",
        "requested_increment_pp": increment_pp,
        "treated_fraction_pct": treated_fraction_pct,
        "data_mode": data_mode,
        "prioritize_hottest_20pct": bool(prioritize_hot),
        "policy_tier": tier,
        "policy_message": tier_msg,
        "n_selected_cells": n_selected,
        "selected_area_km2": round(sel_area_km2, 2),
        # Explicit, separately-reported screening counts (never conflated):
        # data availability -> positive estimated roof area -> statistical
        # headroom (+ optional heat priority) -> eligible -> modified.
        "n_data_available_cells": n_data_available_sel,
        "n_positive_roof_area_cells": n_positive_roof_area_sel,
        "n_eligible_cells": n_eligible_sel,
        "n_modified_cells": n_modified,
        "modified_area_km2": round(n_modified * CELL_AREA_KM2, 2),
        # Explicitly NOT the same thing as modified_area_km2 (the full
        # 100x100 m grid-cell area) -- these are the much smaller roof-only
        # sub-areas, estimated vs assumed-treated, within the modified cells.
        "estimated_roof_area_km2_modified": round(estimated_roof_area_km2_modified, 4),
        "assumed_treated_roof_area_km2_modified": round(assumed_treated_roof_area_km2_modified, 4),
        "n_capacity_limited_cells": n_cap_limited,
        "mean_applied_increment_pp_modified": _or_none(round(float(applied_pp_modified.mean()), 4)) if n_modified else None,
        "min_applied_increment_pp_modified": _or_none(round(float(applied_pp_modified.min()), 4)) if n_modified else None,
        "max_applied_increment_pp_modified": _or_none(round(float(applied_pp_modified.max()), 4)) if n_modified else None,
        "n_low_support_modified": int(low_sup.sum()),
        "n_very_low_support_modified": int(vlow_sup.sum()),
        "n_warming_modified": int(warming.sum()),
        "mean_delta_lst_c_selected_extent": _or_none(round(mean_change_selected, 6)),
        "mean_delta_lst_c_modified_cells": _or_none(round(mean_change_modified, 6)),
        "disclaimer": COOLROOF_DISCLAIMER,
        "model_version": st["model_version"],
        "assumed_roof_share_of_builtup_fallback": COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP,
        "application_input_max_reflectance_pp": COOLROOF_APPLICATION_INPUT_MAX_PP,
        "n_capped_by_application_limit_cells": n_capped_by_limit,
        # How many of this run's MODIFIED cells used the literature fallback
        # rather than a real measured roof-area fraction -- always 0 in
        # standard mode (fallback cells are excluded, not filled) and only
        # possibly >0 in exploratory mode. See DATA_SOURCES.md.
        "n_modified_cells_using_fallback": n_used_fallback_modified,
        "requested_exceeds_application_limit": bool(increment_pp > COOLROOF_APPLICATION_INPUT_MAX_PP),
    }
    return meta, delta_lst, modified, applied_reflectance_fraction, d_albedo, cls, roof_area_fraction, used_fallback, reason


def _build_features_coolroof(st, sel, scenario_corrected, modified, applied_reflectance_fraction, d_albedo, cls,
                              roof_area_fraction, used_fallback, eligible):
    idx = np.where(sel)[0]
    geometry = st["geometry"]
    cell_id = st["cell_id"]
    coverage_status = st["CR_COVERAGE_STATUS"]
    bc = st["BC"]
    pop_fields = _population_feature_property(st)
    return [
        {
            "type": "Feature",
            "geometry": geometry[i],
            "properties": {
                "cell_id": cell_id[i],
                "lst_before": round(float(bc[i]), 6),
                "lst_after": round(float(scenario_corrected[i]), 6),
                "delta_lst_c": round(float(scenario_corrected[i] - bc[i]), 6),
                "eligible": bool(eligible[i]),
                "modified": bool(modified[i]),
                "data_coverage_status": str(coverage_status[i]),
                "estimated_roof_fraction": round(float(roof_area_fraction[i]), 6),
                "used_fallback": bool(used_fallback[i]),
                "applied_increment_pp": round(float(100.0 * applied_reflectance_fraction[i]), 6),
                "applied_albedo_change": round(float(d_albedo[i]), 6),
                "support_class": str(cls[i]),
                **pop_fields(i),
            },
        }
        for i in idx
    ]


def _exclusion_breakdown_coolroof(reason, sel):
    reasons = reason[sel]
    vals, counts = np.unique(reasons, return_counts=True)
    return {str(v): int(c) for v, c in zip(vals, counts)}


def coolroof_eligibility_breakdown(bounds, data_mode="standard", prioritize_hot=False):
    """Cool-roof analogue of eligibility_breakdown() -- same cheap,
    no-XGBoost shape, own mask/reasons -- now also request-dependent on
    data_mode/prioritize_hot, since eligibility itself is no longer a single
    fixed citywide mask (see _coolroof_resolve_eligibility)."""
    st = load_state()
    data_mode = _validate_data_mode(data_mode)
    # body.prioritize_hottest_20pct is already a Pydantic-validated bool when this is
    # called from POST /api/eligibility, but validated again here (not re-trusted
    # blindly) so this function is safe regardless of caller -- same strict policy as
    # the scenario endpoints, per the "one explicit policy, both endpoints" requirement.
    prioritize_hot = _validate_bool_param(prioritize_hot, "prioritize_hottest_20pct", default=False)
    sel = _resolve_selection(st, bounds)
    roof_area_fraction, used_fallback, data_available, eligible, reason = _coolroof_resolve_eligibility(st, data_mode, prioritize_hot)
    elig_sel = eligible & sel
    n_selected = int(sel.sum())
    n_eligible = int(elig_sel.sum())
    reasons = _exclusion_breakdown_coolroof(reason, sel)
    n_eligible_citywide = int(eligible.sum())
    return {
        "n_selected_cells": n_selected,
        "n_eligible_cells": n_eligible,
        "exclusion_reasons": reasons,
        "n_eligible_citywide": n_eligible_citywide,
        "eligible_cell_ids": st["cell_id"][elig_sel].tolist(),
        "data_mode": data_mode,
        "prioritize_hottest_20pct": bool(prioritize_hot),
    }


def _pick_alternative_candidates_coolroof(st, primary_pp, primary_meta, roof_area_fraction, treated_fraction, eligible, sel):
    """No reference_check candidate here (unlike greening): no prior
    reference-tested points exist for cool roofs, and inventing one would be
    exactly the kind of fabricated reference this project avoids. Just the
    same capacity-safe and reduced-for-support patterns, each tied to a
    concrete, computed rule. Uses the SAME roof_area_fraction/eligible
    arrays (same data_mode, same prioritize_hot) the primary run resolved --
    an alternative must compare against the identical settings, never a
    silently different basis (this specifically fixes a prior bug where this
    calculation independently reconstructed a 0.35 x built-up-fraction
    estimate instead of reusing the caller's actual roof-area input)."""
    candidates = []

    def add(pp, rule):
        pp = round(float(pp), 4)
        if pp <= 0 or pp > COOLROOF_MAX_PP:
            return
        if abs(pp - primary_pp) < 1e-6:
            return
        if any(abs(pp - c[0]) < 1e-6 for c in candidates):
            return
        candidates.append((pp, rule))

    if primary_meta["n_capacity_limited_cells"] > 0:
        mask = eligible & sel
        roof_share_x_treated = roof_area_fraction * treated_fraction
        albedo = st["X0"]["albedo"].to_numpy()
        room = np.clip(st["TRAIN_MAX"]["albedo"] - albedo, 0, None)
        roof_share_elig = roof_share_x_treated[mask]
        room_elig = room[mask]
        if roof_share_elig.size:
            safe_roof_pp = room_elig / np.maximum(roof_share_elig, 1e-9)
            safe_pp = float(np.floor(np.min(safe_roof_pp) * 100.0 * 10000) / 10000)
            safe_pp = min(safe_pp, COOLROOF_APPLICATION_INPUT_MAX_PP)
            add(safe_pp, "capacity_safe")

    n_mod = primary_meta["n_modified_cells"]
    if n_mod:
        low_frac = (primary_meta["n_low_support_modified"] + primary_meta["n_very_low_support_modified"]) / n_mod
        if low_frac > 0.05 and primary_pp > 1:
            add(primary_pp / 2.0, "reduced_for_support")

    return candidates[:COOLROOF_MAX_ALTERNATIVES]


def _evaluate_alternatives_coolroof(st, primary_pp, primary_meta, primary_delta, primary_modified,
                                     treated_fraction_pct, data_mode, prioritize_hot, roof_area_fraction, eligible, sel):
    candidates = _pick_alternative_candidates_coolroof(
        st, primary_pp, primary_meta, roof_area_fraction, treated_fraction_pct / 100.0, eligible, sel)
    alternatives = []
    for pp, rule in candidates:
        # Same confirmed selection and settings as the primary run -- only the
        # increment itself varies; treated_fraction_pct/data_mode/prioritize_hot
        # are never silently changed for a comparison alternative.
        meta, delta_lst, modified, *_rest = _compute_core_coolroof(st, pp, treated_fraction_pct, data_mode, prioritize_hot, sel)
        n_nonmono = _nonmonotonic_count(primary_pp, primary_delta, primary_modified, pp, delta_lst, modified)
        alternatives.append({**meta, "rule": rule, "alternative_id": f"{rule}:{pp:g}", "n_nonmonotonic_vs_current": n_nonmono})
    return alternatives


def _generate_recommendations_coolroof(primary_pp, meta, alternatives, st, reason, sel):
    """Deterministic, rule-based findings -- same structure/priorities as
    greening's _generate_recommendations, minus the reference-range-specific
    codes that have no cool-roof analogue (no reference_tested/interpolation
    tiers exist for this scenario, see classify_policy_coolroof)."""
    recs = []
    n_sel = meta["n_selected_cells"]
    n_elig = meta["n_eligible_cells"]
    n_mod = meta["n_modified_cells"]

    if n_elig == 0:
        reasons = _exclusion_breakdown_coolroof(reason, sel)
        excludable = {k: v for k, v in reasons.items() if k not in ("eligible",)}
        top_reason, top_count = max(excludable.items(), key=lambda kv: kv[1]) if excludable else (None, 0)
        recs.append({
            "code": "no_eligible_cells", "severity": "info",
            "evidence": {"n_selected": n_sel, "top_reason": top_reason, "top_reason_count": top_count, "reasons": reasons},
            "action": "edit_area",
        })
        return recs

    if primary_pp == 0:
        recs.append({"code": "zero_increment", "severity": "info", "evidence": {}, "action": "none"})
        return recs

    frac_elig = n_elig / n_sel if n_sel else 0.0
    if frac_elig < 0.05 or n_elig < 10:
        recs.append({
            "code": "few_eligible_cells", "severity": "info",
            "evidence": {"n_eligible": n_elig, "n_selected": n_sel, "pct_eligible": round(100 * frac_elig, 2),
                         "mean_change_selected": meta["mean_delta_lst_c_selected_extent"],
                         "mean_change_modified": meta["mean_delta_lst_c_modified_cells"]},
            "action": "inspect_modified",
        })

    if n_mod and meta["n_capacity_limited_cells"]:
        safe = next((a for a in alternatives if a["rule"] == "capacity_safe"), None)
        recs.append({
            "code": "capacity_limited", "severity": "warning",
            "evidence": {"requested": primary_pp, "n_capacity_limited": meta["n_capacity_limited_cells"], "n_modified": n_mod,
                         "mean_applied": meta["mean_applied_increment_pp_modified"],
                         "safe_alt_pp": safe["requested_increment_pp"] if safe else None},
            "action": "compare_alternative" if safe else "none", "alt_rule": "capacity_safe" if safe else None,
            "alt_id": safe["alternative_id"] if safe else None,
        })

    if n_mod:
        low_frac = (meta["n_low_support_modified"] + meta["n_very_low_support_modified"]) / n_mod
        if low_frac > 0.05:
            better = [a for a in alternatives
                      if a["requested_increment_pp"] < primary_pp and a["n_modified_cells"] > 0
                      and (a["n_low_support_modified"] + a["n_very_low_support_modified"]) / a["n_modified_cells"] < low_frac - 1e-9]
            reduced = min(better, key=lambda a: abs(a["requested_increment_pp"] - primary_pp / 2)) if better else None
            recs.append({
                "code": "low_support_share", "severity": "warning",
                "evidence": {"n_low": meta["n_low_support_modified"], "n_very_low": meta["n_very_low_support_modified"],
                             "pct": round(100 * low_frac, 2), "reduced_alt_pp": reduced["requested_increment_pp"] if reduced else None,
                             "alternative_low_support_pct": 100 * (reduced["n_low_support_modified"] + reduced["n_very_low_support_modified"]) / reduced["n_modified_cells"] if reduced else None},
                "action": "compare_alternative" if reduced else "caution_only", "alt_rule": reduced["rule"] if reduced else None,
                "alt_id": reduced["alternative_id"] if reduced else None,
            })

    if meta["n_warming_modified"]:
        recs.append({
            "code": "warming_detected", "severity": "warning",
            "evidence": {"n_warming": meta["n_warming_modified"], "n_modified": n_mod},
            "action": "inspect_warming",
        })

    nonmono_alts = [a for a in alternatives if a.get("n_nonmonotonic_vs_current", 0) > 0]
    if nonmono_alts:
        worst = max(nonmono_alts, key=lambda a: a["n_nonmonotonic_vs_current"])
        recs.append({
            "code": "nonmonotonic_detected", "severity": "warning",
            "evidence": {"alt_pp": worst["requested_increment_pp"], "n_cells": worst["n_nonmonotonic_vs_current"], "current_pp": primary_pp,
                         "lower_pp": min(primary_pp, worst["requested_increment_pp"]), "higher_pp": max(primary_pp, worst["requested_increment_pp"])},
            "action": "compare_alternative", "alt_rule": worst["rule"], "alt_id": worst["alternative_id"],
        })

    if n_mod and meta["mean_delta_lst_c_modified_cells"] is not None and meta["mean_delta_lst_c_selected_extent"] is not None:
        mean_mod = meta["mean_delta_lst_c_modified_cells"]
        mean_sel = meta["mean_delta_lst_c_selected_extent"]
        if abs(mean_mod) > 0.05 and abs(mean_sel) < 0.02 and n_sel and n_mod < 0.2 * n_sel:
            recs.append({
                "code": "diluted_average", "severity": "info",
                "evidence": {"mean_modified": mean_mod, "mean_selected": mean_sel, "n_modified": n_mod, "n_selected": n_sel},
                "action": "inspect_modified",
            })

    if not recs:
        recs.append({"code": "no_concerns", "severity": "positive", "evidence": {"n_modified": n_mod}, "action": "none"})

    return recs


def run_coolroof_scenario_with_suggestions(increment_pp, bounds, treated_fraction_pct, data_mode="standard", prioritize_hot=False):
    """Primary entry point for /api/scenario when type == 'cool-roofs'.
    Structurally mirrors run_scenario_with_suggestions(); see the COOL-ROOF
    SCENARIO docstring above for the methodology this applies.

    treated_fraction_pct is REQUIRED (no default -- see
    _validate_treated_fraction_pct). data_mode selects 'standard' (excludes
    cells lacking full measured building-footprint coverage, no fallback) or
    'exploratory' (fills gaps with the disclosed literature fallback).
    prioritize_hot, if True, additionally restricts to the fixed citywide
    hottest-20% mask (computed once over the full baseline)."""
    increment_pp = _validate_increment_coolroof(increment_pp)
    treated_fraction_pct = _validate_treated_fraction_pct(treated_fraction_pct)
    data_mode = _validate_data_mode(data_mode)
    prioritize_hot = _validate_bool_param(prioritize_hot, "prioritize_hottest_20pct", default=False)
    st = load_state()
    sel = _resolve_selection(st, bounds)

    meta, delta_lst, modified, applied_reflectance_fraction, d_albedo, cls, roof_area_fraction, used_fallback, reason = \
        _compute_core_coolroof(st, increment_pp, treated_fraction_pct, data_mode, prioritize_hot, sel)
    scenario_corrected = st["BC"] + delta_lst
    eligible = reason == "eligible"
    features = _build_features_coolroof(st, sel, scenario_corrected, modified, applied_reflectance_fraction, d_albedo,
                                         cls, roof_area_fraction, used_fallback, eligible)

    alternatives = _evaluate_alternatives_coolroof(st, increment_pp, meta, delta_lst, modified,
                                                    treated_fraction_pct, data_mode, prioritize_hot, roof_area_fraction, eligible, sel)
    recommendations = _generate_recommendations_coolroof(increment_pp, meta, alternatives, st, reason, sel)
    population_summary = _population_scenario_summary(st, sel, modified, delta_lst)

    return {
        "type": "FeatureCollection",
        "features": features,
        "scenario_meta": meta,
        "suggestions": {"alternatives": alternatives, "recommendations": recommendations},
        "population_summary": population_summary,
    }


def _validate_increment_pavement(increment_pp):
    if isinstance(increment_pp, bool) or not isinstance(increment_pp, (int, float)):
        raise InvalidScenarioInput("pavement_reflectance_pp must be a number")
    increment_pp = float(increment_pp)
    if not np.isfinite(increment_pp):
        raise InvalidScenarioInput("pavement_reflectance_pp must be finite")
    if increment_pp < PAVEMENT_MIN_PP or increment_pp > PAVEMENT_MAX_PP:
        raise InvalidScenarioInput(f"pavement_reflectance_pp must be between {PAVEMENT_MIN_PP} and {PAVEMENT_MAX_PP}")
    return increment_pp


def _validate_treated_fraction_pct_pavement(treated_fraction_pct):
    """Separate from _validate_treated_fraction_pct (cool roofs) only because
    that function's error text says 'roof area' -- kept verbatim there (zero
    risk to its existing tests) rather than parameterised, with this pavement-
    specific copy instead. Same [0,100], required-with-no-default contract."""
    if treated_fraction_pct is None:
        raise InvalidScenarioInput(
            "treated_fraction_pct is required: the percentage of the ESTIMATED pavement area that is "
            "treated (0-100). There is no default -- pass 100 explicitly for a 'treat all estimated "
            "pavement area' hypothetical scenario if that is what you want."
        )
    if isinstance(treated_fraction_pct, bool) or not isinstance(treated_fraction_pct, (int, float)):
        raise InvalidScenarioInput("treated_fraction_pct must be a number")
    treated_fraction_pct = float(treated_fraction_pct)
    if not np.isfinite(treated_fraction_pct) or treated_fraction_pct < 0 or treated_fraction_pct > 100:
        raise InvalidScenarioInput("treated_fraction_pct must be between 0 and 100")
    return treated_fraction_pct


def classify_policy_pavement(increment_pp):
    """Pavement analogue of classify_policy_coolroof -- same reasoning, own
    (narrower, coating-only) application limit."""
    if increment_pp == 0:
        return "zero", "Zero reflectance increase: control case, no pavement treatment is applied."
    if increment_pp > PAVEMENT_APPLICATION_INPUT_MAX_PP:
        return "exceeds_application_limit", (
            f"Requested increase ({increment_pp:g} pp) exceeds this EXPLORATORY scenario's application "
            f"input limit (~{PAVEMENT_APPLICATION_INPUT_MAX_PP:g} pp -- a conservative pavement-COATING "
            "ceiling, narrower than cool-roof coatings', derived from published asphalt/reflective-coating "
            "reflectance ranges; see DATA_SOURCES.md). This is NOT a claim that no pavement could reach a "
            "higher reflectance -- reflective CONCRETE products reach higher values, but represent a "
            "full-material choice this coating-framed scenario does not model. The request is honoured but "
            "capped at this limit before any separate statistical model-domain capping."
        )
    return "evaluated", (
        "Reflective-pavement scenario value. EXPLORATORY: no pre-verified reference points exist for this "
        "scenario, and the pavement-area basis is a remotely-sensed estimate, not a survey -- rely on this "
        "run's own support diagnostic, not the requested value's size, to judge statistical reliability."
    )


def _pavement_resolve_eligibility(st, prioritize_hot):
    """Pavement analogue of _coolroof_resolve_eligibility -- simpler, because
    GHS-BUILT-C gives full PIXEL coverage citywide (confirmed when the layer
    was built: scripts/build_pavement_fraction.py), so there is no
    data_mode/partial-tile-coverage concept here. A cell is eligible when it
    (a) falls inside GHS-BUILT-C's classified settlement zone, (b) has at
    least PAVEMENT_MIN_FRACTION detected pavement, (c) has albedo headroom
    (CR_HEADROOM, the SAME screening choice cool roofs use), and (d),
    optionally, is within the hottest 20% (CR_HOT, same convention)."""
    pavement_fraction = st["PV_FRACTION"]
    classified = st["PV_COVERAGE_STATUS"] == "classified"
    positive_pavement = classified & (pavement_fraction >= PAVEMENT_MIN_FRACTION)
    headroom = st["CR_HEADROOM"]
    base_eligible = positive_pavement & headroom
    eligible = base_eligible & (st["CR_HOT"] if prioritize_hot else np.ones(EXPECTED_N, dtype=bool))

    reason = np.full(EXPECTED_N, "excluded_outside_settlement_zone", dtype=object)
    reason[classified] = "excluded_below_min_pavement_fraction"
    reason[positive_pavement] = "excluded_no_albedo_headroom"
    reason[base_eligible] = "eligible"
    if prioritize_hot:
        reason[base_eligible & ~st["CR_HOT"]] = "excluded_not_in_hottest_20pct"
        reason[eligible] = "eligible"
    return pavement_fraction, eligible, reason


def _make_scenario_pavement(st, inc, treated_fraction, pavement_fraction, mask):
    """Pavement analogue of _make_scenario_coolroof -- IDENTICAL area-weighted
    whole-cell albedo update (change = pavement_fraction * treated_fraction *
    reflectance_change), same TRAIN_MAX domain clip, same two-separate-bounds
    convention (application input limit vs statistical domain limit). See
    _make_scenario_coolroof's own docstring for the full reasoning, which
    applies here unchanged -- only the area layer's source differs."""
    X0 = st["X0"]
    albedo = X0["albedo"].to_numpy()
    inc_capped = min(inc, PAVEMENT_APPLICATION_INPUT_MAX_PP / 100.0)
    raw_delta = np.where(mask, pavement_fraction * treated_fraction * inc_capped, 0.0)
    room = np.clip(st["TRAIN_MAX"]["albedo"] - albedo, 0, None)
    d_albedo = np.minimum(raw_delta, room)
    Xs = X0.copy()
    Xs["albedo"] = albedo + d_albedo
    modified = d_albedo > 1e-9
    pavement_x_treated = pavement_fraction * treated_fraction
    applied_reflectance_fraction = np.where(modified, d_albedo / np.maximum(pavement_x_treated, 1e-9), 0.0)
    capped_by_application_limit = mask & (inc > inc_capped + 1e-12)
    return Xs, modified, applied_reflectance_fraction, d_albedo, capped_by_application_limit


def _compute_core_pavement(st, increment_pp, treated_fraction_pct, prioritize_hot, sel):
    pavement_fraction, eligible, reason = _pavement_resolve_eligibility(st, prioritize_hot)
    mask = eligible & sel
    inc = increment_pp / 100.0
    treated_fraction = treated_fraction_pct / 100.0
    Xs, modified, applied_reflectance_fraction, d_albedo, capped_by_limit = _make_scenario_pavement(
        st, inc, treated_fraction, pavement_fraction, mask)

    ps = _predict(st, Xs)
    delta_lst = ps - st["P0"]
    d_support, cls, _ = _support(st, Xs, modified)

    tier, tier_msg = classify_policy_pavement(increment_pp)
    n_selected = int(sel.sum())
    n_eligible_sel = int(mask.sum())
    n_modified = int(modified.sum())
    cap_limited = modified & (100 * applied_reflectance_fraction < increment_pp - 1e-6)
    n_cap_limited = int(cap_limited.sum())
    low_sup = modified & (cls == "low_support")
    vlow_sup = modified & (cls == "very_low_support")
    warming = modified & (delta_lst > 1e-6)

    sel_area_km2 = n_selected * CELL_AREA_KM2
    mean_change_selected = float(delta_lst[sel].mean()) if n_selected else float("nan")
    mean_change_modified = float(delta_lst[modified].mean()) if n_modified else float("nan")
    applied_pp_modified = 100.0 * applied_reflectance_fraction[modified]
    n_capped_by_limit = int((capped_by_limit & sel).sum())
    estimated_pavement_area_km2_modified = float(pavement_fraction[modified].sum()) * CELL_AREA_KM2 if n_modified else 0.0
    assumed_treated_pavement_area_km2_modified = estimated_pavement_area_km2_modified * treated_fraction

    meta = {
        "schema_version": PAVEMENT_SCHEMA_VERSION,
        "intervention": "reflective-pavement",
        "exploratory": True,
        "requested_increment_pp": increment_pp,
        "treated_fraction_pct": treated_fraction_pct,
        "prioritize_hottest_20pct": bool(prioritize_hot),
        "policy_tier": tier,
        "policy_message": tier_msg,
        "n_selected_cells": n_selected,
        "selected_area_km2": round(sel_area_km2, 2),
        "n_eligible_cells": n_eligible_sel,
        "n_modified_cells": n_modified,
        "modified_area_km2": round(n_modified * CELL_AREA_KM2, 2),
        "estimated_pavement_area_km2_modified": round(estimated_pavement_area_km2_modified, 4),
        "assumed_treated_pavement_area_km2_modified": round(assumed_treated_pavement_area_km2_modified, 4),
        "n_capacity_limited_cells": n_cap_limited,
        "mean_applied_increment_pp_modified": _or_none(round(float(applied_pp_modified.mean()), 4)) if n_modified else None,
        "min_applied_increment_pp_modified": _or_none(round(float(applied_pp_modified.min()), 4)) if n_modified else None,
        "max_applied_increment_pp_modified": _or_none(round(float(applied_pp_modified.max()), 4)) if n_modified else None,
        "n_low_support_modified": int(low_sup.sum()),
        "n_very_low_support_modified": int(vlow_sup.sum()),
        "n_warming_modified": int(warming.sum()),
        "mean_delta_lst_c_selected_extent": _or_none(round(mean_change_selected, 6)),
        "mean_delta_lst_c_modified_cells": _or_none(round(mean_change_modified, 6)),
        "disclaimer": PAVEMENT_DISCLAIMER,
        "model_version": st["model_version"],
        "assumed_base_pavement_albedo": PAVEMENT_ASSUMED_BASE_ALBEDO,
        "application_input_max_reflectance_pp": PAVEMENT_APPLICATION_INPUT_MAX_PP,
        "n_capped_by_application_limit_cells": n_capped_by_limit,
        "requested_exceeds_application_limit": bool(increment_pp > PAVEMENT_APPLICATION_INPUT_MAX_PP),
        "pavement_source": PAVEMENT_SOURCE_NOTE,
    }
    return meta, delta_lst, modified, applied_reflectance_fraction, d_albedo, cls, pavement_fraction, reason


def _build_features_pavement(st, sel, scenario_corrected, modified, applied_reflectance_fraction, d_albedo, cls,
                              pavement_fraction, eligible):
    idx = np.where(sel)[0]
    geometry = st["geometry"]
    cell_id = st["cell_id"]
    coverage_status = st["PV_COVERAGE_STATUS"]
    bc = st["BC"]
    pop_fields = _population_feature_property(st)
    return [
        {
            "type": "Feature",
            "geometry": geometry[i],
            "properties": {
                "cell_id": cell_id[i],
                "lst_before": round(float(bc[i]), 6),
                "lst_after": round(float(scenario_corrected[i]), 6),
                "delta_lst_c": round(float(scenario_corrected[i] - bc[i]), 6),
                "eligible": bool(eligible[i]),
                "modified": bool(modified[i]),
                "data_coverage_status": str(coverage_status[i]),
                "estimated_pavement_fraction": round(float(pavement_fraction[i]), 6),
                "applied_increment_pp": round(float(100.0 * applied_reflectance_fraction[i]), 6),
                "applied_albedo_change": round(float(d_albedo[i]), 6),
                "support_class": str(cls[i]),
                **pop_fields(i),
            },
        }
        for i in idx
    ]


def pavement_eligibility_breakdown(bounds, prioritize_hot=False):
    """Pavement analogue of coolroof_eligibility_breakdown() -- same cheap,
    no-XGBoost shape, own mask/reasons. No data_mode parameter (see
    _pavement_resolve_eligibility's docstring: GHS-BUILT-C has no partial-
    coverage concept in this study area)."""
    st = load_state()
    prioritize_hot = _validate_bool_param(prioritize_hot, "prioritize_hottest_20pct", default=False)
    sel = _resolve_selection(st, bounds)
    pavement_fraction, eligible, reason = _pavement_resolve_eligibility(st, prioritize_hot)
    elig_sel = eligible & sel
    n_selected = int(sel.sum())
    n_eligible = int(elig_sel.sum())
    reasons = _exclusion_breakdown_coolroof(reason, sel)  # purely generic (reason array, sel) -> counts; name predates this reuse
    n_eligible_citywide = int(eligible.sum())
    return {
        "n_selected_cells": n_selected,
        "n_eligible_cells": n_eligible,
        "exclusion_reasons": reasons,
        "n_eligible_citywide": n_eligible_citywide,
        "eligible_cell_ids": st["cell_id"][elig_sel].tolist(),
        "prioritize_hottest_20pct": bool(prioritize_hot),
    }


def run_pavement_scenario_with_suggestions(increment_pp, bounds, treated_fraction_pct, prioritize_hot=False):
    """Primary entry point for /api/scenario when type == 'pavement'
    (reflective pavement, EXPLORATORY). Structurally mirrors
    run_coolroof_scenario_with_suggestions() minus data_mode (not applicable
    here) and minus the alternatives/suggestions engine -- deliberately out
    of scope for this first, bounded implementation, same scoping decision
    already made for the 'custom' combined scenario (see its own module
    comment above). The results UI must not imply suggestions exist for this
    type (scenario_meta carries no 'suggestions_available' claim either way;
    the response simply has no 'suggestions' key, exactly like 'custom')."""
    increment_pp = _validate_increment_pavement(increment_pp)
    treated_fraction_pct = _validate_treated_fraction_pct_pavement(treated_fraction_pct)
    prioritize_hot = _validate_bool_param(prioritize_hot, "prioritize_hottest_20pct", default=False)
    st = load_state()
    sel = _resolve_selection(st, bounds)

    meta, delta_lst, modified, applied_reflectance_fraction, d_albedo, cls, pavement_fraction, reason = \
        _compute_core_pavement(st, increment_pp, treated_fraction_pct, prioritize_hot, sel)
    scenario_corrected = st["BC"] + delta_lst
    eligible = reason == "eligible"
    features = _build_features_pavement(st, sel, scenario_corrected, modified, applied_reflectance_fraction,
                                         d_albedo, cls, pavement_fraction, eligible)
    population_summary = _population_scenario_summary(st, sel, modified, delta_lst)

    return {
        "type": "FeatureCollection",
        "features": features,
        "scenario_meta": meta,
        "population_summary": population_summary,
    }


# ---------------------------------------------------------------------------
# CUSTOM (combined) SCENARIO. Per SCENARIO_FEASIBILITY.md section 4: "custom
# scenario" is treated as a CONTROLLED CONFIGURATION MECHANISM over the two
# ALREADY-VALIDATED pathways above (greening's tree_fraction/ndvi update and
# cool-roofs' albedo update) -- never an open-ended "change any predictor"
# control, and never a sum of two independently-computed scenario deltas.
# Both predictor changes are written onto ONE shared copy of X0 (disjoint
# columns: tree_fraction/ndvi vs albedo, so the merge is exact, not
# approximate) and passed through ONE XGBoost call, so any interaction
# between a tree-cover change and an albedo change in the same cell is
# resolved by the actual model, not assumed away or added post hoc. No new
# data and no new coefficients: this reuses _make_scenario (greening) and
# _make_scenario_coolroof (cool-roofs) completely unchanged. Each component
# keeps its OWN eligibility, capacity and data-source rules -- a cell can be
# modified by the tree component, the roof component, both or neither,
# reported separately as well as combined.
#
# Deliberately out of scope for this addition: the alternatives/
# recommendations ("suggestions") engine built for the single-pathway
# scenarios, and setup-page UI wiring (dist/data.js's `custom` catalogue
# entry is left exactly as-is -- "awaiting model connection" -- since the
# results dashboard's detail/reliability cards are built around a single
# selected->eligible->modified chain and a two-pathway display deserves its
# own section rather than a quick retrofit). This entry point is complete,
# tested (see backend/reproduce_check.py) and reachable via POST
# /api/scenario {"type":"custom", ...} today; the remaining UI work is
# tracked, not silently skipped -- see the delivery report.
# ---------------------------------------------------------------------------
CUSTOM_DISCLAIMER = (
    "Empirical ML what-if: model-predicted LST response to a COMBINED change in tree-cover share "
    "and/or whole-cell surface albedo, applied together in one model evaluation (not two scenarios "
    "added together). Each component uses exactly the same eligibility, capacity and data-source rules "
    "as its standalone scenario (urban greening / cool roofs) -- see their own disclaimers for what each "
    "component does and does not represent. NOT a causal or guaranteed real-world effect."
)


def _validate_custom_params(params):
    params = params or {}
    tree_pp = params.get("tree_increase_pp", 0)
    tree_pp = _validate_increment(0 if tree_pp is None else tree_pp)
    roof_pp = params.get("roof_reflectance_pp", 0)
    roof_pp = _validate_increment_coolroof(0 if roof_pp is None else roof_pp)
    if roof_pp > 0:
        treated_fraction_pct = _validate_treated_fraction_pct(params.get("treated_fraction_pct"))
    else:
        treated_fraction_pct = 0.0  # irrelevant: no roof component requested, nothing reads this value
    data_mode = _validate_data_mode(params.get("data_mode"))
    prioritize_hot = _validate_bool_param(params.get("prioritize_hottest_20pct"), "prioritize_hottest_20pct", default=False)
    if tree_pp == 0 and roof_pp == 0:
        pass  # a legitimate zero/zero control case, exactly like each standalone scenario's pp=0 case
    return tree_pp, roof_pp, treated_fraction_pct, data_mode, prioritize_hot


def _compute_core_custom(st, tree_pp, roof_pp, treated_fraction_pct, data_mode, prioritize_hot, sel):
    tree_mask = st["ELIG"] & sel
    Xs_tree, modified_tree, d_tree = _make_scenario(st, tree_pp / 100.0, tree_mask)

    roof_area_fraction, used_fallback, data_available, cr_eligible, cr_reason = _coolroof_resolve_eligibility(st, data_mode, prioritize_hot)
    roof_mask = cr_eligible & sel
    Xs_roof, modified_roof, applied_reflectance_fraction, d_albedo, capped_by_limit = _make_scenario_coolroof(
        st, roof_pp / 100.0, treated_fraction_pct / 100.0, roof_area_fraction, roof_mask)

    # Exact merge onto the untouched baseline: the two updates above touch
    # disjoint columns, so applying both to one copy of X0 is lossless --
    # not an approximation of "doing both at once".
    Xs = st["X0"].copy()
    Xs["tree_fraction"] = Xs_tree["tree_fraction"]
    Xs["ndvi"] = Xs_tree["ndvi"]
    Xs["albedo"] = Xs_roof["albedo"]

    modified = modified_tree | modified_roof
    ps = _predict(st, Xs)  # ONE model call on the COMBINED predictor vector -- this is what makes it a joint evaluation, not a sum of two.
    delta_lst = ps - st["P0"]
    d_support, cls, _ = _support(st, Xs, modified)

    tree_tier, tree_tier_msg = classify_policy(tree_pp)
    roof_tier, roof_tier_msg = classify_policy_coolroof(roof_pp)
    n_selected = int(sel.sum())
    n_eligible_tree = int(tree_mask.sum())
    n_eligible_roof = int(roof_mask.sum())
    n_modified_tree = int(modified_tree.sum())
    n_modified_roof = int(modified_roof.sum())
    n_modified_both = int((modified_tree & modified_roof).sum())
    n_modified = int(modified.sum())
    low_sup = modified & (cls == "low_support")
    vlow_sup = modified & (cls == "very_low_support")
    warming = modified & (delta_lst > 1e-6)
    mean_change_selected = float(delta_lst[sel].mean()) if n_selected else float("nan")
    mean_change_modified = float(delta_lst[modified].mean()) if n_modified else float("nan")

    # Tree-component capacity limiting -- same definition as the standalone
    # greening engine's _compute_core (room ran out before the full requested
    # pp was reached).
    tree_cap_limited = modified_tree & (100 * d_tree < tree_pp - 1e-9)
    n_tree_cap_limited = int(tree_cap_limited.sum())
    # Roof-component provenance and capping -- NEVER discarded when combining
    # (per the audit brief): same fields the standalone cool-roof engine
    # reports, computed from the SAME _coolroof_resolve_eligibility /
    # _make_scenario_coolroof calls above, just also surfaced here.
    roof_cap_limited = modified_roof & (100 * applied_reflectance_fraction < roof_pp - 1e-6)
    n_roof_cap_limited = int(roof_cap_limited.sum())
    n_roof_capped_by_app_limit = int((capped_by_limit & sel).sum())
    n_roof_modified_using_fallback = int((used_fallback & modified_roof).sum())
    estimated_roof_area_km2_modified = float(roof_area_fraction[modified_roof].sum()) * CELL_AREA_KM2 if n_modified_roof else 0.0
    assumed_treated_roof_area_km2_modified = estimated_roof_area_km2_modified * (treated_fraction_pct / 100.0)

    meta = {
        "intervention": "custom-combined",
        "requested_tree_increase_pp": tree_pp,
        "requested_roof_reflectance_pp": roof_pp,
        "treated_fraction_pct": treated_fraction_pct,
        "data_mode": data_mode,
        "prioritize_hottest_20pct": bool(prioritize_hot),
        "policy_tier_tree": tree_tier, "policy_message_tree": tree_tier_msg,
        "policy_tier_roof": roof_tier, "policy_message_roof": roof_tier_msg,
        "n_selected_cells": n_selected,
        "selected_area_km2": round(n_selected * CELL_AREA_KM2, 2),
        # Explicit, independently-reported per-component screening counts --
        # never conflated into one "eligible" figure, since the two
        # components have different, independent eligibility rules.
        "n_eligible_cells_tree": n_eligible_tree,
        "n_eligible_cells_roof": n_eligible_roof,
        "n_modified_cells_tree": n_modified_tree,
        "n_modified_cells_roof": n_modified_roof,
        "n_modified_cells_both": n_modified_both,
        "n_modified_cells": n_modified,
        "modified_area_km2": round(n_modified * CELL_AREA_KM2, 2),
        "mean_actual_delta_tree_pp_modified": _or_none(round(float(100 * d_tree[modified_tree].mean()), 4)) if n_modified_tree else None,
        "mean_applied_increment_pp_modified_roof": _or_none(round(float(100 * applied_reflectance_fraction[modified_roof].mean()), 4)) if n_modified_roof else None,
        "n_capacity_limited_cells_tree": n_tree_cap_limited,
        "n_capacity_limited_cells_roof": n_roof_cap_limited,
        "n_capped_by_application_limit_cells_roof": n_roof_capped_by_app_limit,
        "n_modified_cells_using_fallback_roof": n_roof_modified_using_fallback,
        "estimated_roof_area_km2_modified": round(estimated_roof_area_km2_modified, 4),
        "assumed_treated_roof_area_km2_modified": round(assumed_treated_roof_area_km2_modified, 4),
        "n_low_support_modified": int(low_sup.sum()),
        "n_very_low_support_modified": int(vlow_sup.sum()),
        "n_warming_modified": int(warming.sum()),
        "mean_delta_lst_c_selected_extent": _or_none(round(mean_change_selected, 6)),
        "mean_delta_lst_c_modified_cells": _or_none(round(mean_change_modified, 6)),
        "disclaimer": CUSTOM_DISCLAIMER,
        "model_version": st["model_version"],
        "suggestions_available": False,  # see module docstring: no alternatives/recommendations engine for "custom" yet -- UI must not imply one
    }
    # tree_mask/roof_mask: POTENTIAL per-component eligibility (structural --
    # same ELIG/_coolroof_resolve_eligibility masks used for n_eligible_cells_tree/
    # n_eligible_cells_roof above), restricted to `sel` so every index in
    # `idx = np.where(sel)` downstream in _build_features_custom can read
    # tree_mask[i]/roof_mask[i] directly as "is cell i eligible for this
    # component", regardless of whether tree_pp/roof_pp are currently
    # nonzero. This is deliberately ACTIVATION-INDEPENDENT (a cell is
    # "eligible" even for a component requested at 0pp) -- callers that need
    # "eligible for what was actually requested" must combine this with
    # tree_pp>0 / roof_pp>0 themselves (see dist/scenario-core.js mergeRun).
    return (meta, delta_lst, modified, modified_tree, modified_roof, d_tree, applied_reflectance_fraction, cls,
            roof_area_fraction, used_fallback, st["CR_COVERAGE_STATUS"], d_albedo, tree_mask, roof_mask)


def _build_features_custom(st, sel, scenario_corrected, modified, modified_tree, modified_roof, d_tree, applied_reflectance_fraction, cls,
                            roof_area_fraction, used_fallback, roof_coverage_status, d_albedo, tree_mask, roof_mask):
    idx = np.where(sel)[0]
    geometry = st["geometry"]
    cell_id = st["cell_id"]
    pop_fields = _population_feature_property(st)
    return [
        {
            "type": "Feature",
            "geometry": geometry[i],
            "properties": {
                "cell_id": cell_id[i],
                "lst_after": round(float(scenario_corrected[i]), 6),
                "modified": bool(modified[i]),
                "modified_tree": bool(modified_tree[i]),
                "modified_roof": bool(modified_roof[i]),
                # POTENTIAL per-component eligibility -- structural, independent of
                # whether tree_increase_pp/roof_reflectance_pp were requested as 0 in
                # THIS run (see _compute_core_custom's tree_mask/roof_mask comment).
                # A caller that needs "eligible for the component(s) actually active in
                # this request" must combine these with requested_tree_increase_pp>0 /
                # requested_roof_reflectance_pp>0 from scenario_meta itself -- see
                # dist/scenario-core.js mergeRun's `eligible` (active-only) field,
                # which is kept deliberately distinct from these three.
                "eligible_tree": bool(tree_mask[i]),
                "eligible_roof": bool(roof_mask[i]),
                "eligible_union": bool(tree_mask[i] or roof_mask[i]),
                "delta_tree_pp_actual": round(float(100 * d_tree[i]), 6),
                "applied_reflectance_pp_actual": round(float(100 * applied_reflectance_fraction[i]), 6),
                "support_class": str(cls[i]),
                # Roof provenance/capping -- NEVER discarded when combining interventions
                # (same fields and meaning as the standalone cool-roof scenario's features).
                "roof_data_coverage_status": str(roof_coverage_status[i]),
                "estimated_roof_fraction": round(float(roof_area_fraction[i]), 6),
                "roof_used_fallback": bool(used_fallback[i]),
                "applied_albedo_change": round(float(d_albedo[i]), 6),
                **pop_fields(i),
            },
        }
        for i in idx
    ]


def run_custom_combined_scenario_with_suggestions(params, bounds):
    """Primary entry point for POST /api/scenario when type == 'custom'.
    `params` may supply `tree_increase_pp` and/or `roof_reflectance_pp`
    (both default to 0 -- a legitimate no-op control case, same convention
    as the standalone scenarios); `treated_fraction_pct` is required only
    when roof_reflectance_pp > 0, matching the standalone cool-roof
    contract. No `suggestions` block is produced (see the module comment
    above CUSTOM_DISCLAIMER) -- `dist/results.js`'s renderSuggestions()
    already no-ops when `suggestions` is absent, so this does not break the
    existing single-pathway results dashboard if this endpoint is ever
    pointed at it directly."""
    tree_pp, roof_pp, treated_fraction_pct, data_mode, prioritize_hot = _validate_custom_params(params)
    st = load_state()
    sel = _resolve_selection(st, bounds)
    (meta, delta_lst, modified, modified_tree, modified_roof, d_tree, applied_reflectance_fraction, cls,
     roof_area_fraction, used_fallback, roof_coverage_status, d_albedo, tree_mask, roof_mask) = \
        _compute_core_custom(st, tree_pp, roof_pp, treated_fraction_pct, data_mode, prioritize_hot, sel)
    scenario_corrected = st["BC"] + delta_lst
    features = _build_features_custom(st, sel, scenario_corrected, modified, modified_tree, modified_roof, d_tree, applied_reflectance_fraction, cls,
                                       roof_area_fraction, used_fallback, roof_coverage_status, d_albedo, tree_mask, roof_mask)
    population_summary = _population_scenario_summary(st, sel, modified, delta_lst)
    return {
        "type": "FeatureCollection",
        "features": features,
        "scenario_meta": meta,
        "population_summary": population_summary,
    }


def custom_eligibility_breakdown(bounds, data_mode=None, prioritize_hot=None):
    """Combined-scenario analogue of eligibility_breakdown()/
    coolroof_eligibility_breakdown() -- fixes the bug where POST
    /api/eligibility with type:"custom" silently fell through to
    eligibility_breakdown() (greening-only), mislabelling it as the full
    custom-scenario picture. Cheap, no-XGBoost shape, like the other two.

    Uses the SAME data_mode/prioritize_hot settings the caller intends to
    use for the actual POST /api/scenario {"type":"custom", ...} request --
    the caller (dist/results.js / dist/simulation.js) must pass the
    confirmed run's own values here, not recompute a different combination,
    or the eligibility preview and the real run could disagree (see
    dist/results.js's ensureCitywideEligibleIds()).

    Always computes BOTH components regardless of whether the caller's
    current draft has one of them "disabled" in the UI -- eligibility means
    "would qualify for a nonzero increment of this component", which is
    independent of whether the user has currently enabled that component or
    what increment they plan to request. Returning both unconditionally
    means this endpoint never implies "component X will modify cells"; it
    only ever says "component X's cells would be eligible if used". The
    caller decides which half of the response is relevant to show.

    union_count is verified (by assertion, not just asserted in a comment)
    to equal tree_count + roof_count - both_count -- i.e. counts are never
    summed without removing the tree-AND-roof overlap."""
    st = load_state()
    data_mode = _validate_data_mode(data_mode)
    prioritize_hot = _validate_bool_param(prioritize_hot, "prioritize_hottest_20pct", default=False)
    sel = _resolve_selection(st, bounds)

    tree_elig_sel = st["ELIG"] & sel
    roof_area_fraction, used_fallback, data_available, roof_eligible, roof_reason = _coolroof_resolve_eligibility(st, data_mode, prioritize_hot)
    roof_elig_sel = roof_eligible & sel
    both_sel = tree_elig_sel & roof_elig_sel
    union_sel = tree_elig_sel | roof_elig_sel

    n_selected = int(sel.sum())
    n_tree = int(tree_elig_sel.sum())
    n_roof = int(roof_elig_sel.sum())
    n_both = int(both_sel.sum())
    n_union = int(union_sel.sum())
    assert n_union == n_tree + n_roof - n_both, (
        f"union/intersection arithmetic failed: {n_union} != {n_tree} + {n_roof} - {n_both} "
        f"-- counts must never be summed without removing the tree-AND-roof overlap"
    )

    return {
        "n_selected_cells": n_selected,
        "n_eligible_cells_tree": n_tree,
        "n_eligible_cells_roof": n_roof,
        "n_eligible_cells_both": n_both,
        "n_eligible_cells_union": n_union,
        "union_formula_verified": f"{n_union} = {n_tree} + {n_roof} - {n_both}",
        "exclusion_reasons_tree": _exclusion_breakdown(st, sel),
        "exclusion_reasons_roof": _exclusion_breakdown_coolroof(roof_reason, sel),
        "n_eligible_citywide_tree": st["n_eligible_citywide"],
        "n_eligible_citywide_roof": int(roof_eligible.sum()),
        "eligible_cell_ids_tree": st["cell_id"][tree_elig_sel].tolist(),
        "eligible_cell_ids_roof": st["cell_id"][roof_elig_sel].tolist(),
        "eligible_cell_ids_both": st["cell_id"][both_sel].tolist(),
        "eligible_cell_ids_union": st["cell_id"][union_sel].tolist(),
        "data_mode": data_mode,
        "prioritize_hottest_20pct": bool(prioritize_hot),
        "note": ("Eligibility means a cell would qualify for a nonzero increment of that component -- it does "
                 "NOT mean the component is currently enabled in your draft, and it does not by itself predict "
                 "which cells will actually be modified (that also depends on the requested increment, capacity "
                 "limits, and whichever components you actually enable when running the scenario)."),
    }


def get_policy_info():
    st = load_state()
    n_zero_detected = int((st["CR_COVERAGE_STATUS"] == "zero_detected").sum())
    n_has_buildings = int((st["CR_COVERAGE_STATUS"] == "has_buildings").sum())
    n_partial = int((st["CR_COVERAGE_STATUS"] == "partial_tile_coverage").sum())
    n_no_coverage = int((st["CR_COVERAGE_STATUS"] == "no_tile_coverage").sum())
    standard_elig = (st["CR_ROOF_FRACTION_STANDARD"] > 1e-9) & st["CR_HEADROOM"]
    exploratory_elig = (st["CR_ROOF_FRACTION_EXPLORATORY"] > 1e-9) & st["CR_HEADROOM"]
    return {
        "min_increment_pp": MIN_INCREMENT_PP,
        "max_increment_pp": MAX_INCREMENT_PP,
        "interpolation_range_pp": INTERP_RANGE_PP,
        "reference_tested_pp": list(REFERENCE_TESTED_PP),
        "disclaimer": DISCLAIMER,
        "model_version": st["model_version"],
        "model_version_missing_artifacts": st["model_version_missing_artifacts"],
        "coolroof": {
            "min_increment_pp": COOLROOF_MIN_PP,
            "max_increment_pp": COOLROOF_MAX_PP,
            "application_input_max_reflectance_pp": COOLROOF_APPLICATION_INPUT_MAX_PP,
            "treated_fraction_pct_required": True,
            "treated_fraction_pct_min": 0.0,
            "treated_fraction_pct_max": 100.0,
            "data_modes": list(COOLROOF_DATA_MODES),
            "assumed_roof_share_of_builtup_fallback": COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP,
            "heat_prioritisation_percentile": COOLROOF_HOT_PERCENTILE,
            "heat_prioritisation_default_enabled": False,
            # Building-footprint coverage, by status -- distinguishing data
            # availability from positive detections (see DATA_SOURCES.md for
            # why 'zero_detected' is not described as verified absence).
            "n_cells_has_buildings": n_has_buildings,
            "n_cells_zero_detected": n_zero_detected,
            "n_cells_partial_tile_coverage": n_partial,
            "n_cells_no_tile_coverage": n_no_coverage,
            "n_full_coverage_citywide": st["n_coolroof_full_coverage_citywide"],
            # Eligible-cell counts under each data_mode (positive roof area + headroom,
            # heat-prioritisation OFF -- the default). Scenario runs recompute this per
            # request/bounds; these are informational citywide totals only.
            "n_eligible_citywide_standard_mode": int(standard_elig.sum()),
            "n_eligible_citywide_exploratory_mode": int(exploratory_elig.sum()),
            "disclaimer": COOLROOF_DISCLAIMER,
        },
        "pavement": {
            "exploratory": True,
            "min_increment_pp": PAVEMENT_MIN_PP,
            "max_increment_pp": PAVEMENT_MAX_PP,
            "application_input_max_reflectance_pp": PAVEMENT_APPLICATION_INPUT_MAX_PP,
            "treated_fraction_pct_required": True,
            "treated_fraction_pct_min": 0.0,
            "treated_fraction_pct_max": 100.0,
            "assumed_base_pavement_albedo": PAVEMENT_ASSUMED_BASE_ALBEDO,
            "heat_prioritisation_percentile": COOLROOF_HOT_PERCENTILE,
            "heat_prioritisation_default_enabled": False,
            "pavement_layer_available": bool(st["PV_AVAILABLE"]),
            "n_cells_classified": st["n_pavement_classified_citywide"],
            "n_eligible_citywide": st["n_pavement_eligible_citywide"],
            "pavement_source": PAVEMENT_SOURCE_NOTE,
            "disclaimer": PAVEMENT_DISCLAIMER,
        },
    }


def get_health():
    st = load_state()
    standard_elig = (st["CR_ROOF_FRACTION_STANDARD"] > 1e-9) & st["CR_HEADROOM"]
    return {
        "status": "ok",
        "n_cells": EXPECTED_N,
        "n_eligible_citywide": st["n_eligible_citywide"],
        "n_support_reference_cells": st["n_reference_cells"],
        "b_ndvi": st["B_NDVI"],
        "support_threshold_p95": st["thr_low"],
        "support_threshold_p99": st["thr_vlow"],
        "model_predictors": st["PRED"],
        "model_version": st["model_version"],
        "model_version_inputs": sorted(VERSION_ARTIFACT_PATHS.keys()),
        "model_version_missing_artifacts": st["model_version_missing_artifacts"],
        "engine_methodology_version": ENGINE_METHODOLOGY_VERSION,
        "coolroof_schema_version": COOLROOF_SCHEMA_VERSION,
        "n_coolroof_full_coverage_citywide": st["n_coolroof_full_coverage_citywide"],
        "n_coolroof_eligible_citywide_standard_mode": int(standard_elig.sum()),
        "pavement_schema_version": PAVEMENT_SCHEMA_VERSION,
        "pavement_layer_available": bool(st["PV_AVAILABLE"]),
        "n_pavement_eligible_citywide": st["n_pavement_eligible_citywide"],
        "population_layer_available": st["POP_EST"] is not None,
        "population_layer_row_complete": st["POP_EST"] is not None,  # see _population_coverage_fields' docstring
        "population_data_year": st["population_data_year"],
        "n_cells_with_any_settled_area_citywide": st["n_population_cells_with_data"],
        "population_total_citywide_est": _or_none(round(st["population_total_citywide"], 0)) if st["population_total_citywide"] is not None else None,
    }
