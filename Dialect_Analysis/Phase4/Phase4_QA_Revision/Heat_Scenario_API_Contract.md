# Heat Scenario HTTP API — Contract (as-built)
### UrbanSense-AI · Amman Urban Digital Twin · Phase 4.1 · 2026-12-05

**What this is.** The exact, as-built HTTP contract of the existing heat-scenario service, documented
from a **read-only** inspection of `C:\Users\Dell\Desktop\Amman-Heat-Website\backend\app.py` and
`backend\engine.py`. It is the reference the future assistant↔heat bridge is designed against
(see [`Assistant_Heat_Integration_Spec.md`](Assistant_Heat_Integration_Spec.md)).

> **No code was modified.** Nothing here changes the heat model, the website, the engine, or the
> scenario results. This is a specification of what already exists. Every field below was read from
> the running service's source; none is invented. G1/G2 definitions, eligibility rules, model config
> and the 83,048 stored results are **preserved untouched**.

**Service:** FastAPI, title `"Amman Heat -- Urban Greening & Cool-Roof Scenario API"`.
**Mounting:** `/api/*` routes are matched first; the static frontend (`dist/`) is mounted last at `/`.
No other part of the filesystem is exposed. `engine.load_state()` runs at startup and fails loudly if
the model/data cannot be loaded or does not reproduce the reference figures.

---

## 0. Endpoint summary

| Method & path | Purpose | XGBoost inference? |
|---|---|:--:|
| `POST /api/scenario` | Run a scenario for a chosen increment + spatial extent; returns per-cell GeoJSON + meta (+ suggestions/population) | **yes** |
| `POST /api/eligibility` | Cheap pre-run check: selected/eligible cell counts + exclusion-reason breakdown + eligible cell_ids | no |
| `POST /api/population` | Baseline-only resident-population exposure for a selection | no |
| `GET /api/policy` | Increment input-policy constants (all interventions), display-only | no |
| `GET /api/health` | Confirms model/data loaded & self-checked; version fingerprint inputs | no (self-check) |
| `GET /api/docs/{filename}` | Serves only an explicit allow-list of docs (DATA_SOURCES.md, INTEGRATION.md, SCENARIO_FEASIBILITY.md, data_sources_manifest.json) | no |

**Server trusts nothing from the client** for eligibility or spatial selection — it re-validates and
re-computes every request itself.

---

## 1. Spatial model (shared by all POST endpoints)

- Grid: **41,524 cells** (100 m). `scope` + `bounds` select a subset.
- `scope`:
  - `"all"` or omitted/`null` → whole city (`bounds` ignored).
  - `"area"` → **requires** `bounds`; a missing `bounds` is **400** (`"scope is 'area' but no bounds were supplied"`).
  - any other value → **400** (`"Unknown scope: …"`).
- `bounds` format: `[[south, west], [north, east]]` (lat/lon). Must be finite and satisfy
  `south ≤ north`, `west ≤ east`, else **400** (`InvalidScenarioInput`). An extent that contains **no**
  baseline cells → 400 (`"The selected extent contains no baseline cells"`).
- **Cell-level vs area-level:** there is no per-cell-id route. A single cell is addressed by passing a
  tight `bounds` around that cell (`scope:"area"`); the response's per-feature `cell_id` identifies it.
  Area-level = any larger `bounds` or `scope:"all"`. (The assistant composes cell comparisons
  client-side — see the integration spec.)

---

## 2. `POST /api/scenario`

### 2.1 Request body — `ScenarioRequest`
`model_config = extra="forbid"` → any **unknown top-level field is 422**.

| field | type | default | notes |
|---|---|---|---|
| `type` | str | — | one of `trees`, `cool-roofs`, `custom`, `pavement` (`SUPPORTED_INTERVENTIONS`). Anything else → **400** "not connected to a model". |
| `scope` | str? | `"all"` | see §1 |
| `bounds` | `[[float,float],[float,float]]`? | `null` | see §1 |
| `parameters` | object | `{}` | free-form at the Pydantic layer; **keys validated explicitly** per type (see §2.2). |
| `name` | str? | `null` | passthrough label (not used by the engine) |
| `notes` | str? | `null` | passthrough |

### 2.2 `parameters` keys allowed, per `type` (`ALLOWED_SCENARIO_PARAMS`)
Any key outside its type's set → **400** naming the bad key, with a `difflib` "did you mean …?" hint.
(This turns a misspelled parameter from a silent zero-effect HTTP-200 run into an explicit 400.)

| type | allowed `parameters` keys | required |
|---|---|---|
| `trees` | `tree_increase_pp` | `tree_increase_pp` (missing → 400) |
| `cool-roofs` | `roof_reflectance_pp`, `treated_fraction_pct`, `data_mode`, `prioritize_hottest_20pct` | `roof_reflectance_pp` **and** `treated_fraction_pct` (no default for either) |
| `custom` | `tree_increase_pp`, `roof_reflectance_pp`, `treated_fraction_pct`, `data_mode`, `prioritize_hottest_20pct` | (combined; disabled component = its `*_pp == 0`) |
| `pavement` | `pavement_reflectance_pp`, `treated_fraction_pct`, `prioritize_hottest_20pct` (no `data_mode`) | `pavement_reflectance_pp`, `treated_fraction_pct` |

Value validation (inside the engine, strict — never Python-truthiness coerced):
- `tree_increase_pp` ∈ `[MIN_INCREMENT_PP, MAX_INCREMENT_PP]`, finite, numeric (bool rejected).
- `roof_reflectance_pp` ∈ `[COOLROOF_MIN_PP, COOLROOF_MAX_PP]`; `pavement_reflectance_pp` ∈ `[PAVEMENT_MIN_PP, PAVEMENT_MAX_PP]`.
- `treated_fraction_pct` ∈ `[0, 100]`, **required, no default** (pass `100` explicitly for "treat all").
- `data_mode` ∈ `COOLROOF_DATA_MODES` (default `"standard"`); an empty string is rejected, not coerced.
- `prioritize_hottest_20pct` — strict JSON boolean only; `"true"`/`"false"` strings, numbers, etc. → 400.
  (Exact constant values are reported live by `GET /api/policy`; this doc does not hard-code them.)

### 2.3 Engine entry point per type
- `trees` → `engine.run_scenario_with_suggestions(increment, bounds)`
- `cool-roofs` → `engine.run_coolroof_scenario_with_suggestions(increment, bounds, treated_fraction_pct, data_mode, prioritize_hot)`
- `custom` → `engine.run_custom_combined_scenario_with_suggestions(params, bounds)` (tree + roof in **one** model call; **no** `suggestions` block)
- `pavement` → `engine.run_pavement_scenario_with_suggestions(increment, bounds, treated_fraction_pct, prioritize_hot)`

### 2.4 Response (200) — `FeatureCollection`
```jsonc
{
  "type": "FeatureCollection",
  "features": [
    { "type": "Feature",
      "geometry": <cell polygon GeoJSON>,
      "properties": {
        "cell_id": <str>,
        "lst_after": <float>,                 // SCENARIO LST (°C) = baseline_corrected + delta_lst
        "eligible": <bool>,                   // in the fixed citywide eligibility mask
        "modified": <bool>,                   // this cell actually changed under the scenario
        "delta_tree_pp_actual": <float>,      // actual applied canopy increase (pp); capacity-capped
        "support_class": "well_supported|low_support|very_low_support|unmodified",
        "resident_population_est": <float|null>,            // exposure context only
        "settled_pixel_coverage_fraction": <float|null>     // 0..1; null = layer not built
      } } , ...
  ],
  "scenario_meta": { ... see §2.5 ... },
  "suggestions": { "alternatives": [ ... ], "recommendations": [ ... ] },  // trees/cool-roofs only
  "population_summary": { ... see §2.6 ... }
}
```

**Baseline / predicted / delta / cooling — where each value lives:**
- **Baseline LST** per cell = `baseline_corrected_lst_c` (engine `st["BC"]`); it is **not** re-emitted per
  feature (it is already the loaded baseline layer `Final_Baseline_LST_Predictions.csv`).
- **Predicted (scenario) LST** per cell = `properties.lst_after` (= baseline + `delta_lst`).
- **Delta LST** per cell = `lst_after − baseline` = engine `delta_lst[i]` (negative ⇒ cooling).
- **Cooling** = `−delta_lst` (positive ⇒ cooler). Reported as aggregates in `scenario_meta` /
  `population_summary` (mean deltas); per-cell cooling = `−(lst_after − baseline)`.
- Scenario math (`_make_scenario`): `d_tree = min(increment, room)`, `room = 1 − built_up_wc2021 − tree`;
  `ndvi' = clip(ndvi + B_NDVI·d_tree, train_min, train_max)`; only `tree_fraction` and `ndvi` change;
  then XGBoost predicts; `delta_lst = predict(Xs) − P0`. `B_NDVI` is the `ΔNDVI = 0.31165·Δtree` coupling
  (reported by `/api/health` as `b_ndvi`).

### 2.5 `scenario_meta` fields (from `_compute_core`)
`intervention`, `requested_increment_pp`, `policy_tier`, `policy_message`, `n_selected_cells`,
`selected_area_km2`, `n_eligible_cells`, `n_modified_cells`, `modified_area_km2`,
`n_capacity_limited_cells`, `mean_actual_delta_tree_pp_modified` (+ min/max),
`n_low_support_modified`, `n_very_low_support_modified`, `n_warming_modified`,
`mean_delta_lst_c_selected_extent`, `mean_delta_lst_c_modified_cells`, `disclaimer`, `model_version`.
(`_or_none` ⇒ non-finite becomes `null`, never a fake 0.)

### 2.6 `suggestions` and `population_summary`
- `suggestions.alternatives[]`: each is a `scenario_meta`-shaped block for a **rule-derived** alternative
  increment (`rule` ∈ `reference_check`/`capacity_safe`/`reduced_for_support`), re-computed through the
  SAME engine + selection, plus `alternative_id` and `n_nonmonotonic_vs_current`. Never chosen to
  maximise cooling.
- `suggestions.recommendations[]`: deterministic rule findings — `code` (e.g. `no_eligible_cells`,
  `capacity_limited`, `low_support_share`, `warming_detected`, `nonmonotonic_detected`,
  `exploratory_value`, `diluted_average`, `no_concerns`), `severity`, numeric `evidence`, `action`.
  **No tree counts, costs, water needs, or planting feasibility are invented** — only what the
  model/selection/eligibility show.
- `population_summary` (from `_population_scenario_summary`): `available` flag; coverage block;
  `resident_population_est_selected`, `…_modified_cells`, `resident_population_in_cooling_cells`,
  `…_warming_cells`, `population_weighted_mean_delta_lst_c_{selected_extent,modified_cells}`,
  baseline-hot-threshold indicators, `disclaimer`. Population is **exposure context, never a model
  predictor and never a health/causal claim.** `available:false` with a `reason` when the layer is absent.

---

## 3. `POST /api/eligibility`

Request `EligibilityRequest` (`extra="forbid"`): `type` (default `"trees"`), `scope` (default `"all"`),
`bounds`, `data_mode` (default `"standard"`, cool-roofs/custom only), `prioritize_hottest_20pct`
(strict bool, default `false`). Unknown `type` → 400.

Dispatch: `cool-roofs`→`coolroof_eligibility_breakdown`, `custom`→`custom_eligibility_breakdown`,
`pavement`→`pavement_eligibility_breakdown`, else (`trees`)→`eligibility_breakdown`.

Greening response (`eligibility_breakdown`):
```json
{ "n_selected_cells": <int>, "n_eligible_cells": <int>,
  "exclusion_reasons": { "<reason>": <count>, ... },
  "n_eligible_citywide": <int>, "eligible_cell_ids": ["<id>", ...] }
```
**Eligibility exclusions (citywide, from `Urban_Greening_Eligibility.csv`, 41,524 cells):**
eligible **2,289**; `not_hot20` 33,219; urban-context(B) 5,343; not-fully-sealed(C1) 416;
bare-dominated(C2) 138; slope(C3) 31; already-tree-covered(D) 88. Rules: hot20 threshold ≈47.15 °C,
urban built ≥0.25, max built 0.9, max bare 0.5, max slope 15°, max existing tree 0.1. **Preserved as-is.**

---

## 4. `POST /api/population`, `GET /api/policy`, `GET /api/health`

- `POST /api/population` (`PopulationRequest`: `scope`,`bounds`): baseline-only exposure —
  `available`, coverage block, `resident_population_est_selected`, `baseline_hot_threshold_c` (+ definition),
  `n_selected_cells_at_or_above_hot_threshold`, `…population…at_or_above…`, `disclaimer`. `available:false`
  + `reason` if the layer is absent.
- `GET /api/policy`: input-policy constants for greening + nested `coolroof` and `pavement` blocks
  (min/max pp, treated-fraction rules, data modes, coverage counts, citywide eligible counts, disclaimers).
  **Display-only.**
- `GET /api/health`: `status`, `n_cells` (41,524), `n_eligible_citywide`, `n_support_reference_cells`,
  `b_ndvi`, support thresholds, `model_predictors` (the 12), `model_version` (+ missing-artifact list),
  engine/coolroof/pavement schema versions, coolroof/pavement/population availability + counts.
  Any exception → **503**.

---

## 5. Error-handling summary

| condition | status |
|---|---|
| unknown top-level request field | 422 (Pydantic `extra="forbid"`) |
| unknown `type` | 400 (`/api/scenario`: "not connected to a model"; `/api/eligibility`: "Unknown intervention type") |
| unknown `parameters` key | 400 + `difflib` suggestion |
| missing required param (`tree_increase_pp`, `roof_reflectance_pp`, `treated_fraction_pct`) | 400 |
| bad value / range / type (incl. non-strict bool) | 400 (`InvalidScenarioInput`) |
| `scope:"area"` without `bounds`; malformed/empty-selection `bounds` | 400 |
| `/api/health` internal failure | 503 |

---

## 6. Interventions: validated vs experimental (audit item 4)

| `type` | Research-model status | Validation | Notes |
|---|---|---|---|
| `trees` (incl. **G1 +3pp**, **G2 +6pp**) | **implemented** | **validated** (Phase 8B v2; 83,048 results; reproduced to 1.9e-6 °C) | the canonical greening pathway; `suggestions` block |
| `cool-roofs` | **implemented** | **validated** | roof-reflectance pathway; `treated_fraction_pct` required; `suggestions` block |
| `custom` | **implemented** | **API-complete, not on the setup-page UI** | tree + roof in one model call; **no** `suggestions` block |
| `pavement` | **implemented** | **experimental / exploratory — NOT validated** | reflective-pavement layer (GHS-BUILT-C); flagged exploratory in `/api/policy`; no `data_mode` |

For the Arabic assistant, **all four are `assistant_integration_status: pending`** (research-implemented,
bridge not built) → `assistant_runtime_capability: currently_unavailable`. When surfaced later, `trees`
(G1/G2) and `cool-roofs` may be offered as normal results; `custom` and especially `pavement` must carry
their "experimental / not yet validated" caveat in the Arabic response.

---

## 7. Provenance

Read-only sources: `backend/app.py`, `backend/engine.py` (`_make_scenario`, `_compute_core`,
`_build_features`, `run_scenario_with_suggestions`, `eligibility_breakdown`,
`population_baseline_summary`, `_population_scenario_summary`, `get_policy_info`, `get_health`),
and the preserved `backend_inputs/scenario_reference/*` result files. See
[`Scenario_Availability_Integration_Report.md`](Scenario_Availability_Integration_Report.md) for the
file inventory and reproduction check.
