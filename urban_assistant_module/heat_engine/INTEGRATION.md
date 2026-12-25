# Urban Heat: two-page application

`dist/index.html` defines a named intervention and optional description. `dist/simulate.html` restores the draft from sessionStorage, is the **only** place the spatial extent is chosen, reviews settings and runs connected data. All UI labels support Arabic/RTL and English/LTR. Language persists locally. Serve `dist/` as static assets.

## Single source of truth for the application extent
`plan.scope` (`'all'|'area'`) and `plan.bounds` (`[[south,west],[north,east]]|null`) are the only state. There is exactly one control that writes them: the "Application extent" radio pair on `dist/simulate.html`. The setup page (`dist/index.html`) no longer has a scope control at all — it only collects name, intervention type, parameters and notes; editing those and resubmitting carries the existing `scope`/`bounds` forward unchanged (changing intervention type does not touch the extent).

Drawing a rectangle is a three-stage, explicit flow, not an immediate two-click commit:
1. **corner1 / corner2** — clicking "Select area" (or "Redraw area" if one is already confirmed) arms the map; the first click sets one corner (a small marker appears), the second sets the opposite corner. A degenerate click (same point, or a zero-width/zero-height box) is ignored and the control stays armed for a better second click.
2. **preview (pending)** — once two distinct corners exist, a dashed amber rectangle is drawn and the sidebar shows the live cell count and area for that rectangle, computed with the exact same inclusion rule used everywhere else (`cellsInBounds()`/`statsFor()` in `dist/simulation.js`, wrapping `L.latLngBounds(...).contains(cellCentroid)`). **Nothing is written to `plan.bounds` yet.** If the rectangle matches zero baseline cells, "Confirm area" stays disabled and an explanatory message is shown instead of a count.
3. **confirm / redraw / cancel** — "Confirm area" commits the pending rectangle to `plan.bounds` (replacing, never accumulating, any previous one), saves the draft and invalidates any existing scenario result. "Redraw" discards the pending rectangle and returns to step 1. "Cancel" (its own button, or the Escape key) discards the pending rectangle and leaves `plan.bounds` exactly as it was before drawing started — because it was never touched mid-draw, nothing needs to be "restored."

Switching to "Entire study area" clears `plan.bounds`, the confirmed rectangle layer, any pending rectangle and the draw state, and invalidates results. "Clear selection" (visible only once an area is confirmed) clears just `plan.bounds`, keeping scope at `'area'` (an explicit "incomplete, select an area to continue" state — `run` stays disabled). Re-selecting the radio option that is already active is a no-op and never touches an existing valid selection. A saved draft's `scope:'area'` bounds are re-validated against the real baseline the moment it loads (`setBaseline()`); if they now match zero cells (e.g. an old test draft, or a baseline that changed), they are silently cleared back to the incomplete state rather than kept as a phantom selection.

## Area selection and results
Bounds are sent as `[[south,west],[north,east]]`. Inclusion uses each cell's centroid (vertex average of the four corners, equivalent to the bounding-box centre for these axis-aligned 100 m cells) — **polygons are not clipped at the selection edge**, whole cells are included or excluded. This is the same rule used by the live draw preview, the confirmed-area summary, the baseline map's in/out-of-scope dimming, and the scenario merge (`included()`), so the number shown while drawing always matches what a run would actually use. Model endpoints should apply interventions to the same cells and may return wider-extent outputs; outside the selection the view retains baseline temperatures.

Both compared means use the same valid matched cells in the selected extent and are weighted by cell area. Change = scenario minus baseline. Affected area sums selected cells with absolute change greater than 0.000001 °C. Both maps share a temperature scale. Export includes the scenario settings and joined geometry/properties.

### Stale-result prevention
Any committed extent change (confirm, clear, or an actual scope flip) immediately clears any existing result, hides the comparison panel and disables the result downloads — `commitExtentChange()` in `dist/simulation.js`. A monotonic `runToken`, bumped both by a new run and by any committed extent change, is captured together with a JSON snapshot of `{type, scope, bounds, parameters}` when `run` is clicked; if either has changed by the time the (possibly async) scenario response arrives, the response is discarded (logged to console, not shown as an error) instead of being applied over a now-different configuration. Reset (`reset()`) only clears the in-memory result/view mode — it never touches `plan.name/type/scope/bounds/parameters`. Panning, zooming, the heat-layer opacity slider and language switching never call `commitExtentChange()` and so never invalidate a result; this was verified by running a scenario and then exercising all four without the result or the export buttons changing.

The new before/after city illustration and moving contour lines on the setup page are conceptual visuals, not measured outcomes. Motion can be paused and respects reduced-motion preferences.

## Connect your map and model
Configure `dist/data.js`:
- `baselineUrl`: GET GeoJSON baseline endpoint.
- `modelEndpoint`: POST endpoint accepting the scenario draft `{name,type,scope,parameters,notes,bounds}` and returning scenario GeoJSON.
- `scenarioUrls`: optional per-intervention GET endpoints for precomputed results. Only use these when the output matches the displayed settings; they cannot dynamically simulate changed parameters.
- `scenarioCatalog`: approved intervention definitions with unique `id`, bilingual `name`, optional bilingual `hint`, `icon`, and `parameters` definitions `{key,label:{ar,en},unit,min,max,step}`. Without a catalogue the setup page offers six planning categories; these are not connected scientific models.

On the second page you may instead call `HeatUI.setBaseline(geojson)` and `HeatUI.setScenario(interventionId,geojson)`. `HeatUI.getMap()` exposes Leaflet for your own licensed basemap; `HeatUI.getPlan()` returns a copy of the user's settings. Data are supplied by you; the UI contains no synthetic temperatures or invented scenario results. Do not embed API secrets in client code.

## GeoJSON
Nonempty FeatureCollection of Polygon/MultiPolygon cells, WGS84 `[longitude,latitude]`. Unique `cell_id`; baseline temperature `lst_before` or `lst_c` in °C; scenario `lst_after` in °C. Null values excluded from comparisons. Optional positive `area_km2`, otherwise spherical polygon area is calculated. Optional `ndvi` for inspection. Scenario cells join by ID to baseline geometry.

## Phase 9A: real baseline LST dataset
`dist/assets/baseline_lst.geojson` is generated from the scientific source CSV at `data/Final_Baseline_LST_Predictions.csv` (41,524 cells, never modified) by `scripts/prepare_baseline.py`. Regenerate it with:

```
pip install pandas numpy pyproj
python scripts/prepare_baseline.py
```

New Python dependency: `pyproj` (pandas/numpy were already present). The script:
- Reads the CSV and asserts the expected columns are present, `cell_id` is unique and non-null, and the grid spacing is exactly 100 m in both axes (derived from the data, not assumed).
- Builds each cell's 100 m square footprint directly in UTM (centroid ± 50 m), then reprojects the four corners from **EPSG:32636 (WGS 84 / UTM 36N)** to **EPSG:4326** with `pyproj.Transformer` — vertices are transformed properly, not approximated by buffering the lat/lon point.
- Verifies the reprojected centroid of every cell against the CSV's own `longitude`/`latitude` columns (max error measured at ~0.000 m in the current dataset) and checks every polygon is non-degenerate.
- Maps `baseline_corrected_lst_c` to the contract's `lst_before` (the model-corrected baseline LST used by the scenario workflow). `observed_lst_c` and a pre-computed exact `area_km2` (0.01, since every cell is exactly 100 m × 100 m in UTM) are also included so the client doesn't redo that math for 41k cells. `predictor_model_lst_c` and `residual_trend_c` are intentionally left out of the shipped file to keep it smaller; they remain in the source CSV if needed later.
- Coordinates are rounded to 5 decimal places (~1.1 m, far finer than the 100 m cell) and temperatures to 1 decimal (the precision the UI ever displays) to keep the file as small as possible without discarding accuracy that is ever shown or used.
- Fails loudly (non-zero exit, no output file) if any check doesn't pass, rather than silently writing bad data.

Output: 41,524 features, all unique `cell_id`, `lst_before` range 36.0–53.6 °C, file size ~11 MB. `dist/data.js` points `HeatConfig.baselineUrl` at this file using the existing fetch contract — no other wiring changed.

### Map rendering and performance
The map (`dist/simulation.js`) already used Leaflet's Canvas renderer (`preferCanvas:true`) and a single `L.geoJSON(...)` layer, which avoids creating 41,524 DOM nodes — this was kept rather than introducing a new tiling/chunking layer, per "prefer the simplest solution." Measured in this development environment: fetch + JSON.parse of the 11 MB file takes under 1 second; building the Leaflet layer and painting it onto canvas takes roughly another 1–2 seconds; the full end-to-end time from navigation to a fully rendered map was measured between ~12–14 seconds in the sandboxed preview tool used for this session, which also showed unrelated signs of its own overhead (CSS-animation and screenshot stalls unconnected to this feature, also seen in earlier phases). The actual productive JS work (fetch, validate, construct, paint), measured independently via internal timestamps, consistently completed in 1–7 seconds. Pan/zoom after load was measured at roughly 0.3–2 seconds per interaction with the full dataset, even using non-animated moves. **This was measured, not assumed — but it was only measured inside this sandboxed tool, not in an end user's own browser, so treat the exact seconds as indicative rather than a guarantee.** If Phase 9B finds this too slow on real hardware, the next lever (not yet implemented) is spatial chunking by viewport/zoom rather than one 41k-feature file.

Two small performance fixes were made while wiring this up:
- `area_km2` is now supplied by the data (see above) instead of being computed per-feature at runtime via spherical polygon math.
- `center()` (used for "is this cell inside the selected rectangle" checks) was rewritten to average raw ring coordinates instead of constructing a temporary `L.geoJSON`/`getBounds()` object per feature — same result for axis-aligned cells, much cheaper at this scale.

Cells outside a selected intervention rectangle are now dimmed (`fillOpacity 0.2` vs `0.88`) on the baseline map itself, before any scenario is run, so the user can see which cells are actually in scope. This reuses the existing `included()`/`center()` inclusion check; it is only a visual indicator and does not change `plan.bounds` or the export contract.

## Location search (discovery, not proof of a boundary)
`dist/simulate.html` has a "Search location" field in the review panel, above the "Application extent" selector. It is **not** on the setup page, which only collects name/intervention/parameters/notes.

Submission and request handling (`dist/simulation.js`): submit-triggered only (Enter or the Search button), never on keystroke. Each call gets a monotonic `searchToken` and its own local `AbortController`/8 s timeout; results, errors and marker updates from a resolved request are only applied if that token is still current, so a query changed mid-flight, or a language switch, cannot let a stale response overwrite newer state (verified: an artificially delayed first query followed immediately by a second real query ends with only the second query's results shown, and the stale response later settling does not re-disable the Search button). The previous in-flight request is aborted when a new one starts. Nominatim usage-policy compliance is unchanged: a 1.1 s minimum gap between actual network calls, an in-memory cache per `language|query` (verified: identical repeated query makes exactly one network call), and a permanently visible "Location search by OpenStreetMap Nominatim" attribution line.

**Request lifecycle correctness**: `cancelActiveSearch()` is the single place that aborts whatever request is active (used by clear-search and by the language-change handler) — it retires the token, aborts the controller, *and* restores the Search button synchronously in the same call, rather than waiting for that now-superseded request's own cleanup to run. `finishRequest()` inside `runSearch()` only releases the busy/disabled state if `searchController` still refers to *its own* controller by identity; if a cancellation or a newer search has already taken that slot, the older request's eventual settle (success, timeout or error) does nothing further. This is what guarantees controls are always left usable after a cancellation, a language change, or clear-search, while still ensuring an old response can never reset a newer request's loading state. Verified: switching language or clearing search while a deliberately-hung request is pending leaves the Search button immediately clickable and a new search can be submitted right away; a simulated network failure and a simulated "no results" response both leave the button enabled afterward.

Query params: `addressdetails=1` (for the result-card secondary line), `countrycodes=jo`, and a soft `viewbox`/`bounded=0` bias toward the baseline's own bounding box — a *preference*, not a hard filter, per Nominatim's semantics.

Result cards (not a plain address list) show: the matched name (`name` field, falling back to the first `display_name` segment — the name is never dumped into the search input, so the user's typed query and the chosen result stay visually distinct), a translated type badge from a small OSM class/type dictionary with a humanised fallback, a short secondary locality line built from the `address` object, and a coverage badge. No invented confidence/match percentages are shown.

**Coverage classification** (`classifyCoverage()`) is exact point-in-polygon testing against the real loaded baseline cells, not a distance heuristic. A spatial index is built once after the baseline loads: each cell's geometry bounding box is computed and the cell is registered into every ~0.004° bucket its bbox overlaps; because of that, the single bucket containing a query point is always sufficient to find every cell that could possibly contain it (proof: if a point is inside a cell's bbox, the point's own bucket index must fall within the bbox's registered bucket range) — no neighbour-bucket scanning is needed, and no result ever has to be checked against more than a handful of candidate cells instead of all 41,524. Each candidate is tested with standard even-odd ray-casting (Franklin's PNPOLY) against the outer ring, with the point excluded if it falls inside any hole ring, and `MultiPolygon` features are tested polygon-by-polygon. A point counts as `covered` only if it is actually inside a cell polygon (minus holes) with a valid temperature; otherwise it is `nodata` — used uniformly whether the point is just outside a cell or far from the dataset, because the baseline's bounding box is not an authoritative study-area boundary and is never used to claim a point is "outside the study region." Boundary points are handled deterministically: the same point always classifies the same way on repeat evaluation (verified five repeated calls on an exact cell-edge point), even though the ray-casting convention does not special-case which of two adjacent cells "owns" a shared edge. Verified with controlled fixture cells (never shipped with the app): a point inside a cell is `covered`; a point ~100 m from a cell centroid but outside its square is `nodata` — this is the case the old 120 m-radius heuristic got wrong; a point inside an artificial polygon hole is `nodata` while the same outer polygon elsewhere is `covered`; a point far from any cell is `nodata` with the "Outside available heat-data coverage" wording, not "outside the study region." Classification is of the single searched point only — it says nothing about the rest of a campus or neighbourhood the result name refers to.

Selecting a result places a custom divIcon marker (no external image files, so no broken-icon network 404 — confirmed via network inspection) with a concise popup stating it is the *searched location, not the intervention area*; `fitBounds` is used if Nominatim returned a non-trivial `boundingbox`, else `setView(..., 15)`. A sidebar chip (name + coverage label, independent of the map popup) shows the current selection. **Submitting a new, non-empty search immediately removes the previous marker and chip** (`clearSelectedLocation()`, called before the request is even sent) so a failed, empty, or still-pending new search can never be mistaken for one still showing the old location — verified for a search that returns no results and for one still in flight. An empty/whitespace submission does not clear an existing selection. **A geocoder result, including its `boundingbox`, is never written to `plan.bounds` by itself.** "Select an area here" (shown next to the selected-location chip) only flips `plan.scope` to `'area'` if needed and starts the normal corner1→corner2→preview→confirm draw flow at the current map view — it does not pre-fill a rectangle.

Handled explicitly: empty/whitespace query, no results ("no results from this search" wording — not "this place doesn't exist" — with a suggestion to add a district/street or use the map directly), network failure, timeout, non-OK HTTP status, non-array response bodies, and results with unparseable lat/lon. Clearing search (`#clearSearch`) cancels any pending request and resets the query, candidate list, status, marker and chip — it never touches `plan.bounds`/`plan.scope`/the scenario result (verified: a confirmed area and an existing run both survive a search, a cancelled search, and clear-search, unchanged).

## Validation
Syntax checks and a Node VM integration harness verified no-data controls, enabling run after connection, area-weighted results, export, reset and duplicate-ID rejection.

**This session's browser verification** (real browser via the project's preview tooling): fresh scenario defaults to "Entire study area"; English and Arabic searches for the University of Jordan both returned real, correctly-typed, correctly-covered result cards and did not change scope; "Select an area here" switched scope and armed drawing without pre-filling bounds; draw preview showed live, correct cell/area counts; Confirm committed, Redraw discarded and restarted, Escape on a second draw attempt left the *first* confirmed selection completely untouched; a zero-cell rectangle (far outside Amman) correctly disabled Confirm with an explanation, and a degenerate same-point click was rejected without crashing; switching to "Entire study area" cleared bounds/rectangle/map dimming everywhere, and re-clicking an already-active scope option left a valid selection untouched; "Clear selection" returned to the incomplete state with Run disabled; a fixture scenario run followed by an extent change correctly cleared the result and disabled exports, while panning/zooming/opacity/language changes on an existing result left it untouched; a malformed and an obsolete-type sessionStorage draft both safely redirected to the setup page instead of crashing; editing the scenario (changing intervention type) and returning preserved the confirmed extent; refresh preserved full state. Tested at 375 px and desktop widths and in both languages, with zero console or network errors throughout (confirmed via console/network inspection, not assumed). One race condition (an artificially delayed first search query resolving after a second, faster query) was deliberately constructed as a test fixture and correctly resolved to the newer query's results — this fixture is not part of the delivered interface.

Full-page pixel screenshots were unreliable in this session's preview tool (occasional click-targeting misses at the mobile viewport size, worked around by invoking handlers directly where noted); DOM/state inspection, real network calls and targeted screenshots were used as verification instead.

**Three-bug-fix session verification** (real browser, controlled fixtures kept out of the delivered interface): a deliberately-hung search request cancelled by a language switch left the Search button immediately re-enabled and a following search started and completed normally in the new language; the same was verified for clear-search cancelling a pending request; a simulated "no results," a simulated network failure, and the Nominatim-timeout code path (which shares the identical abort→catch→finally route already proven by the two cancellation tests) all left the button usable afterward; an artificially slow first request resolving after a faster second one never overwrote the second's results and did not re-disable the button. For coverage: a fixture cell with no hole, a fixture cell with an artificial polygon hole (real baseline cells have none), a point ~100 m from a cell centroid but outside its square (the case the old 120 m heuristic mis-classified as covered), a point on a cell boundary (tested deterministic across 5 repeated evaluations), and a point far from all data were all classified correctly through the real search UI, not a reimplementation. A real "University of Jordan" search against the full 41,524-cell baseline still returned a correctly-covered result after the rewrite. Throughout every case, `HeatUI.getPlan()` was snapshotted before and after searching, cancelling and clearing search and found byte-for-byte identical, confirming the confirmed intervention area, scope and any scenario result are never touched by search activity.

## Phase 9B: connecting the scenario engine
This is now done for one intervention (urban greening) — see "Phase 10" below for the implementation, the API it exposes, and how it was verified. The general wiring described below is what Phase 10 actually used, unmodified:
- `HeatConfig.modelEndpoint` in `dist/data.js` points at `/api/scenario`, a real backend that accepts the scenario draft and returns scenario GeoJSON keyed by the same `cell_id`s as `dist/assets/baseline_lst.geojson`.
- `plan.bounds` is the only intervention extent sent; it is set exclusively via the Page 2 draw-and-confirm flow described above.
- The UI's `included()`/dimming logic already shows which cells are in scope before a run; the backend applies the intervention to the same cells (and independently recomputes the selection from `bounds` itself — see "A note on spatial-selection consistency" below).
- The `runToken`/snapshot staleness check (above) means the UI already tolerates a slow backend response arriving after the user has changed the configuration — this covers the new `tree_increase_pp` parameter too, since `parameters` was already part of the snapshotted/compared key.
- No other UI change was required for the wiring itself — `HeatUI.setScenario(id, geojson)` and the `run` button's readiness state machine (`needsData` → `needsModel` → `needArea` → `ready`) handle the rest unchanged. The *new* UI (increment input, results detail panel) is additive, described in Phase 10.

## Phase 10: Dynamic urban-greening scenario engine (connected)

Phase 9B above is now implemented for exactly one intervention — urban greening (`id:"trees"`) — not stubbed, not a placeholder, and not limited to the two reproducibility test points. `backend/` (new, outside `dist/`) loads the saved XGBoost model and the full predictor dataset from `backend_inputs/` once at process startup and serves `POST /api/scenario` from the same FastAPI process that serves `dist/` as static files (`backend/app.py`). The other five intervention types remain visibly "awaiting model connection" — only "Urban trees" shows "Simulation connected," per "connect urban greening only."

### What the engine reproduces, and how that was checked
`backend/engine.py` ports the exact methodology in `backend_inputs/notebooks/08B_refined_urban_greening_scenario_v2.ipynb` (eligibility rules, the percentage-point `delta_tree` formula, the NDVI update, the `delta_LST = XGBoost(scenario) - XGBoost(baseline)` / `scenario_corrected = baseline_corrected + delta_LST` relationship, and the corrected multivariate-support diagnostic), generalised to accept *any* requested increment and *any* rectangular selection instead of the two hardcoded G1 (+3 pp) / G2 (+6 pp) scenarios.

`backend/reproduce_check.py` independently recomputes G1 and G2 from the files in `backend_inputs/` and diffs the result **cell by cell** against `backend_inputs/scenario_reference/Refined_Greening_Scenario_Results.csv`, `Urban_Greening_Eligibility.csv`, `Corrected_Multivariate_Support.csv` and `Nonmonotonic_Response_Diagnostics.csv`. Run it with:
```
python backend/reproduce_check.py
```
Result of the run performed for this delivery (full output in `backend/reproduce_check_report.txt`): **every check passed**. Headline numbers:
- Saved baseline prediction reproduced within 1.91e-6 °C (the notebook's own tolerance for this check is 1e-3 °C).
- Eligibility mask: 2,289 eligible cells, 0 mismatches against the reference CSV on any of the five underlying rules.
- `B_NDVI` (the empirical NDVI~tree_fraction slope) recomputed as **0.3116478440464945**, matching the independently-supplied target value to machine precision (0.0 diff) and the config's rounded 0.31165 to 2.16e-6.
- Multivariate-support reference population (12,593 comparable urban cells) and its leave-one-out P95/P99 thresholds matched the config to ~1e-7.
- G1/G2 per-cell `tree_fraction`, `ndvi`, `scenario_prediction`, `delta_lst_c` and `scenario_corrected_lst_c`: max absolute difference **7.1e-15 °C** (floating-point noise, not a methodology difference) across all 41,524 cells x 2 scenarios.
- G1/G2 `modified` and `support_class` flags: 0 mismatches. Non-monotonic (`Cooling_G2 < Cooling_G1`) cell count: 215, exact match.

No tolerance in that script was widened to pass; the one borderline case (the residual-trend formula check, which mathematically inherits the same 1.91e-6 °C gap as the baseline-prediction check) is tied explicitly to that already-accepted figure in the script's own comment, not loosened arbitrarily.

C3 (the original Phase 8 scenario) is intentionally **not** reconstructed anywhere in `backend/` — its two source files (`Scenario_Summary.csv`, `Scenario_Cell_Level_Results.csv`) are not part of `backend_inputs/`, and this engine only needed the greening/support logic, not that unrelated comparison.

### Generalising to a custom increment
For a request of `increment_pp` percentage points and a selection (or the whole city):
1. **Eligibility is fixed citywide** — computed once in `engine.load_state()` from the hottest-20% threshold and rules B/C1/C2/C3/D, exactly as in the notebook. A spatial selection only *intersects* this mask (`mask = ELIGIBLE & selected`); the hottest-20% threshold is never recomputed within a sub-rectangle.
2. For each eligible, selected cell: `delta_tree = min(increment_pp/100, max(0, 1 - built_up_wc2021 - tree_fraction))`, `ndvi_new = clip(ndvi + B_NDVI * delta_tree, train_min, train_max)`. All other predictors are unchanged, matching `Refined_Scenario_Config.json`'s `unchanged_variables`.
3. `delta_lst = XGBoost(scenario_predictors) - XGBoost(baseline_predictors)`; `scenario_corrected = baseline_corrected + delta_lst`. The residual spatial trend is never refit and never added a second time — it only ever enters through `baseline_corrected`.
4. Multivariate support is recomputed for the modified cells against the **same fixed reference population and leave-one-out thresholds** used for G1/G2 — not a cheaper or different method for custom scenarios.

Setting `increment_pp = 0` is a legitimate request, not an error: `delta_tree` is 0 everywhere, so every predictor is unchanged and `delta_lst` is exactly 0.0 for all cells — verified both standalone and through the browser (`statModified: "0"`, `meanChange: "0.0"`, the policy panel showing "Control case: zero increment").

### Tree-cover increment input policy
The setup page's "Tree-cover increase" field (`dist/index.html` via `dist/data.js`'s `scenarioCatalog`) accepts **any** value from 0 to 100 percentage points — it is not restricted to +3/+6. The bounds and the three-tier classification below come from `backend/reproduce_check_report.txt`'s policy-data section (computed from `backend_inputs`, not assumed):
- **0-100 pp is the hard, mathematical bound**: `tree_fraction` is a share of a 100 m cell and cannot exceed 1, so 100 pp is the absolute ceiling, not a scientific claim. Values outside it, non-finite values, and non-numeric values are rejected server-side with HTTP 400 (`engine.InvalidScenarioInput`), regardless of what the client's own `min`/`max` on the number input already blocks.
- **+3 and +6 pp are "reference_tested"**: the only two values independently verified cell-by-cell against `backend_inputs` (see reproduction above).
- **0 < pp <= 20 is "interpolation_range"**: within the densely-sampled part of the comparable-urban tree_fraction distribution the NDVI slope was fit on (bins with n>=30 up to tree_fraction~=0.4; at +20 pp only 12.5% of the 2,289 eligible cells are capacity-limited below the full request). Values here use the *same* mechanism as G1/G2 but were not independently tested at that exact value — the UI says so explicitly, it does not call them "validated."
- **pp > 20 is "exploratory"**: capacity-limiting rises quickly (35% of eligible cells by +40 pp, 51% by +50 pp, 100% by +75 pp, since the single largest "room" among all 2,289 eligible cells is 75 pp) and the NDVI relationship increasingly extrapolates beyond its best-sampled range. The UI labels this tier explicitly as "a cautious application-level limit, not a fixed scientific threshold" (`policyTier_exploratory` in `dist/experience.js`) — it is never presented as scientifically invalidated, only as outside the directly-tested/densely-sampled range.

The server **never silently alters** the requested value: `scenario_meta.requested_increment_pp` (what was asked) and `scenario_meta.mean_actual_delta_tree_pp_modified` / `n_capacity_limited_cells` (what was actually applied, and how many cells hit their physical ceiling) are reported as separate numbers, both in the API response and in the results panel's "Intervention detail" block. A live test at +50 pp (whole city): 1,171 of 2,289 modified cells were capacity-limited, mean actual applied increase 40.4 pp vs the 50 pp requested — shown as two distinct numbers plus an explicit capacity-limited count, not one blended figure.

### API contract
`POST /api/scenario` — body is the same `plan` object the frontend already keeps (`{type, scope, bounds, parameters, name, notes}`); only `type:"trees"` is accepted (HTTP 400 otherwise, "not connected to a model"). `parameters.tree_increase_pp` is required. `bounds` (when `scope:"area"`) is `[[south,west],[north,east]]` in WGS84 degrees, identical to what `dist/simulation.js` already builds and sends — inclusive on all four sides, matching Leaflet's own `LatLngBounds.contains()`.

Response is a GeoJSON `FeatureCollection` (one feature per selected cell, so a small selection returns a small payload) plus a `scenario_meta` object carrying the authoritative, server-computed aggregates: `n_selected_cells`, `n_eligible_cells`, `n_modified_cells`, `modified_area_km2`, `n_capacity_limited_cells`, `mean/min/max_actual_delta_tree_pp_modified`, `n_low_support_modified`, `n_very_low_support_modified`, `n_warming_modified`, `mean_delta_lst_c_selected_extent`, `mean_delta_lst_c_modified_cells`, `policy_tier`, `policy_message`, and the standard scientific `disclaimer`. Per-feature properties add `eligible`, `modified`, `delta_tree_pp_actual` and `support_class` to the existing `cell_id`/`lst_after` contract — `dist/simulation.js`'s `mergeScenario()` now threads both the per-feature extras and the top-level `scenario_meta` through into the merged result (previously, `validate()`'s return value discarded anything beyond `{type, features}`; `scenario_meta` is read from the original response before that validation step runs, not from its output). CSV export (`dist/downloads.js`) and GeoJSON export both carry the same new per-feature columns as the map/metrics, from the same merged object — not three independent derivations of the same numbers.

`GET /api/policy` returns the same policy constants above, for display; `GET /api/health` returns the loaded model's self-check summary (eligible count, support thresholds, `B_NDVI`, predictor order) so a deployer can confirm the backend initialised correctly without running a full scenario.

Server-side, every request is re-validated from scratch: the increment is range/type-checked, the spatial selection is recomputed from `bounds` against the backend's own cell centroids (never trusting a client-supplied eligibility or selection list), and eligibility is the same fixed citywide mask every time. The only things trusted from the client are the requested number and the rectangle.

### A note on spatial-selection consistency (fixed during this work)
The frontend's own "how many cells are in this rectangle" count (shown live while drawing, and in the confirmed-area summary) is computed from each cell's centroid **as re-derived from the baseline GeoJSON's rounded (5 dp, ~1.1 m) polygon corners** (`center()` in `dist/simulation.js`), not from the source CSV's unrounded `longitude`/`latitude` columns. `backend/engine.py` now derives its own selection-test centroid the identical way (round the same UTM corners to 5 dp with the same `pyproj` transform, then average) instead of using the unrounded CSV columns, specifically so that a cell whose true centroid sits within about a metre of a drawn rectangle's edge is included/excluded identically on both sides. This was caught and fixed during this delivery's own testing (a deliberately tight rectangle produced 134 cells in the frontend's live preview but 133 from the backend before the fix; 134/134 after). The gap this closes is below one metre, far under the 100 m cell size — but since the requirement was to *verify* frontend/backend selection consistency rather than assume it, it was tracked down to its exact mechanism and removed rather than left as "close enough."

### Full-precision baseline (fixed during this work)
`dist/assets/baseline_lst.geojson` previously rounded `lst_before`/`observed_lst_c`/`predictor_lst_c` to 1 decimal place. Comparing a full-precision scenario (`lst_after`, computed by the engine above) against a baseline rounded to 0.1 °C would inject up to +-0.05 °C of spurious `lst_change` on cells the engine left completely unmodified, and would distort small real deltas of similar magnitude. `scripts/prepare_baseline.py` now rounds temperatures to 6 decimal places (effectively full precision; file size grew from ~6 MB to ~11.6 MB) instead of 1 — regenerate with the same command as Phase 9A if the source CSV ever changes. The map still only ever *displays* 1 decimal (`HeatExperience.number`); only the stored/exported/compared values changed precision.

### Windows-compatible startup
From the project root (not from inside `dist/` or `backend/`):
```
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```
Then open `http://127.0.0.1:8000`. `backend/app.py` resolves `dist/` and `backend_inputs/` relative to its own file location, not the current working directory, so the two commands above work unchanged regardless of which folder the terminal is in when `uvicorn` is launched. Only `dist/` is served as static content and only the three `/api/*` routes above are exposed — `backend_inputs/`, `data/`, `scripts/` and the `backend/` source itself are never reachable over HTTP (verified: a path-traversal request against the static mount returns 404).

### Verification performed for this delivery
In addition to the cell-by-cell reproduction above: a custom +4 pp whole-city run (2,289 modified cells, mean cooling -0.437712 °C, 76 warming cells, 33/6 low/very-low support, matched a standalone and a browser run exactly); a +0 pp run (zero modified cells, zero mean change); a tight-rectangle area run exercising the centroid fix (134/134 selected cells); a rectangle with cells but zero eligible cells (clear "no eligible cells" notice shown, zero crash); a +50 pp whole-city run exercising capacity-limiting (1,171/2,289 capacity-limited, separate requested/actual figures shown); invalid inputs (negative, NaN, Infinity, >100, non-numeric, wrong intervention type, `area` scope without bounds) all rejected with HTTP 400 and a clear message; a static-file path-traversal attempt (404); full English/Arabic UI rendering of the new results panel, including all four policy-tier messages; CSV and GeoJSON export inspected directly and confirmed to carry the new `eligible`/`modified`/`delta_tree_pp_actual`/`support_class` columns and the `scenario_meta` block at full precision. The pre-existing `runToken`/snapshot staleness guard and the `busy` re-entrancy guard (duplicate-run prevention) were confirmed by code review to already cover the new `tree_increase_pp` parameter, since both were already keyed on the whole `parameters` object.

## Phase 11: adaptive precision, pre-run eligibility, and a deterministic suggestions engine

Builds on Phase 10 without changing its scientific methodology (eligibility, NDVI update, delta/trend formula, support diagnostic are byte-identical; `backend/reproduce_check.py` still passes every check after this phase).

### Adaptive LST-change formatting
`HeatExperience.deltaLST(v)` (`dist/experience.js`) replaces plain `E.number()` for every *signed temperature change* (mean change cards, cell inspector, compare dialog): exact zero renders as `0.00` (never `-0.0`); any other value renders at 3 dp; a nonzero value that would still round to `0.000` at that precision renders as an explicit `< 0.001` label instead of a misleading zero. Counts, areas and percentages are unaffected (still `E.number()`). CSV/GeoJSON exports carry the untouched full-precision float, never this display string.

### Pre-run eligibility (`POST /api/eligibility`)
A new, cheap endpoint (`engine.eligibility_breakdown`, no XGBoost call) returns selected/eligible counts, a cascading exclusion-reason histogram (same rule order as the notebook), and the list of eligible `cell_id`s for the given scope/bounds. The frontend's new `#eligibilityPreview` panel (`dist/simulation.js`'s `fetchEligibility()`) calls it on every committed extent change and shows the counts *before* a run, with "Show eligible cells" (highlights the fixed citywide eligible set on the already-loaded baseline map, panning to it) and "Edit selected area" actions when eligible = 0. The panel hides once a result exists (the results dashboard's own selected→eligible→modified chain supersedes it with the actually-applied numbers) — this hide is a pure state check re-run on every `update()`, not dependent on a fresh network call.

### Deterministic suggestions (no LLM)
`POST /api/scenario` now returns a `suggestions` block alongside the primary result: `engine.run_scenario_with_suggestions` evaluates a small (≤4), rule-derived set of alternative increments through the *same* engine and *same* confirmed selection (always candidates: the reference +3/+6 pp if different from the request; a capacity-safe value — the largest increase that fits every eligible cell's available room — if the primary run was capacity-limited; half the requested value if low/very-low support exceeds 5% of modified cells), then derives recommendations (`no_eligible_cells`, `zero_increment`, `few_eligible_cells`, `capacity_limited`, `low_support_share`, `warming_detected`, `nonmonotonic_detected` — a true per-cell comparison against the primary run, not an aggregate approximation —, `exploratory_value`, `diluted_average`, `no_concerns`) as `{code, severity, evidence, action}` objects. All prose lives client-side as bilingual `rec_<code>_finding`/`_evidence` templates in `dist/experience.js`, filled from the evidence numbers — this is what keeps Arabic and English showing the same finding, not two independently-written texts. "Compare this option" opens `#compareDialog` using the already-fetched alternative's aggregate numbers (no extra request); "Apply this alternative and rerun" is a separate, explicitly-clicked action that updates `plan.parameters.tree_increase_pp` and calls the same `runScenario()` the Run button uses — nothing is ever applied without that click.

### Redesigned results dashboard
`dist/simulate.html`'s results section is now five `.dash-section` blocks matching the requested hierarchy: (A) summary chips (requested increase, applied/not-applied/control-case status); (B) primary results (mean change in modified cells — now the headline metric — mean change across the full selection, modified area, with baseline/scenario means and affected area moved into a collapsed "more metrics" `<details>`); (C) intervention detail (selected→eligible→modified chain, requested vs. actual increase, capacity notice); (D) reliability (support counts, warming count, a compact caution list reusing the same recommendation findings); (E) suggested next step (the cards above). "Show on map" buttons on the primary/reliability cards and the suggestion actions set a `mapHighlight` mode (`modified`/`warming`/`low_support`/`eligible`) that `styleFor()` renders as a distinct stroke colour (never relying on fill colour alone), with a dismissible banner near the map. A completed run is never labelled "successful cooling" — the summary chip only ever says "applied" / "not applied: no eligible cells" / "control scenario," independent of the sign of the predicted change.

### Verification performed for this phase
Reproduction script re-run clean after the `engine.py` refactor (cell-by-cell G1/G2 diff unchanged, see Phase 10 figures). Browser-verified: eligibility panel counts match `/api/health`/`/api/eligibility` exactly and correctly hide once a result exists; a +4 pp whole-city run surfaced real `warming_detected` (76 cells) and `nonmonotonic_detected` (405 cells vs. the +3 pp alternative) recommendations with accurate evidence numbers; the compare dialog's side-by-side table matched the standalone-engine figures exactly; "Apply this alternative and rerun" correctly updated the parameter and produced a fresh, correctly-updated dashboard; a single-cell no-eligible selection showed the exclusion-reason notice, and both "Show eligible cells" (re-centred the map on the citywide eligible cluster) and "Edit selected area" (re-entered draw mode while leaving the previously-confirmed bounds untouched in storage) worked; a zero-increment run showed `0.00`/"control scenario" consistently in both languages; CSV export confirmed to carry the new summary columns (`requested_increment_pp`, `n_eligible_cells`, etc.) at full, unrounded precision (e.g. `lst_change` exported as `-0.14910899999999572`, not a rounded display string); mobile viewport (375 px) showed no horizontal overflow on the new dashboard cards. Not separately re-verified in this phase: a from-scratch "no concerns" (zero recommendations beyond the fallback) run — the rendering path is shared with every other tested code and was not expected to differ, but no scenario in this dataset was found clean enough to reach it, since reference-check alternatives are evaluated whenever eligible cells exist and this dataset's non-monotonic response is common enough (≈9% of eligible cells between +3/+6 pp alone) that most runs surface at least one caution.

## Refined interface
The setup page shows per-intervention connection badges and a live selection summary. Set optional `HeatConfig.modelScenarioIds` to an array to restrict the generic model endpoint to supported interventions; null means the endpoint supports all catalogued interventions. GET scenario URLs remain per-intervention. Badges indicate configuration, not endpoint health.

Optional notes are collapsed initially. The comparison summary is hidden until a successful run, identifies the chosen comparison extent, and disappears on reset. The concept image on the setup page is static; both pages share the same subtle animated leaf background (see "Downloads and consistent background" below).

## Downloads and consistent background
Both pages use the same animated leaves and session-persistent motion control outside the map. Setup can download a validated scenario JSON. The simulation page can also download its settings independently of model availability. CSV and GeoJSON buttons are visible but disabled until a successful result exists, and reset disables them again.

CSV is UTF-8 with a BOM for Arabic/Excel and includes each joined baseline cell, both temperatures, change, area, in-scope flag, optional NDVI and scenario identifiers. **Whole study-area output is always exported, even for a selected-area scenario; `in_scope` is the explicit flag to filter to the selected cells** — it is documented here precisely so a selected-area export is never mistaken for a selected-area-only file. Text cells with spreadsheet formula prefixes are neutralised; numeric negative changes remain numeric and at full stored precision (no re-parsing of a rounded display string). GeoJSON preserves geometry and scenario settings. Download controls use local browser downloads. The map legend explains surface temperature, gives cooler/warmer orientation and only displays numeric thresholds after real data is loaded. "Download settings" (both pages) saves the scenario JSON (name/type/parameters/notes/scope/bounds); "Download results" (Page 2 only, after a successful run) saves CSV/GeoJSON scenario output — the two are visually and functionally separate and are labelled accordingly.

## Phase 12: Cool-roof scenario and a scientific-rigour audit

A second intervention (`type: "cool-roofs"`, parameter `roof_reflectance_pp`) was added alongside urban greening, reusing the same saved XGBoost model, baseline/residual-trend methodology, and multivariate support diagnostic, but with its own eligibility rules and its own predictor-translation assumption (the model's existing `albedo` predictor). A follow-up audit then specifically challenged the scientific rigour of that translation; this section documents what changed as a result. See [`DATA_SOURCES.md`](DATA_SOURCES.md) and [`data_sources_manifest.json`](data_sources_manifest.json) for the full, verified citation trail.

### Three-term scenario formula
The whole-cell albedo change is now computed as three explicit, separately-named terms (`backend/engine.py`, `_make_scenario_coolroof`): `change in cell albedo = roof_area_fraction × treated_fraction × reflectance_change`, where `roof_area_fraction = COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP × built_up_wc2021`, `treated_fraction = COOLROOF_ASSUMED_TREATED_FRACTION_OF_ROOF` (currently 1.0 — disclosed, not silently assumed, since no local adoption-rate data exists), and `reflectance_change` is the user's request after a physical-plausibility clip. Two bounds are enforced and reported **separately**: `COOLROOF_PHYSICAL_MAX_REFLECTANCE_INCREASE_PP = 85.0` (a real-world ceiling, grounded in the EPA Cool Roofs compendium's reported reflectance range for actual products — see DATA_SOURCES.md) and the pre-existing `TRAIN_MAX["albedo"]` statistical/model-domain clip. `scenario_meta` now reports `assumed_treated_fraction_of_roof`, `physical_max_reflectance_increase_pp`, `n_physically_implausible_cells` and `requested_exceeds_physical_bound` so a request exceeding the physical bound is visibly flagged (`policy_tier: "exceeds_physical_bound"`), not silently blended into ordinary capacity-limiting.

### Feasibility vs. heat-prioritisation, separated
The original cool-roof eligibility mask bundled a hottest-20%-of-the-city cutoff into the same boolean as its physical-feasibility rules, while its own docstring claimed independence from exactly that restriction — a direct contradiction, found and fixed. `load_state()` now computes `CR_FEASIBLE` (enough built-up share + statistical albedo headroom — pure physical/data criteria) and `CR_HOT` (the hottest-20% policy cutoff, intentionally the same convention as greening's `HOT20`, for consistent city-wide prioritisation — but a separately-computed array, not a reuse of greening's own) as two named, independently-exposed layers. `CR_ELIG = CR_FEASIBLE & CR_HOT` is unchanged as the mask scenarios actually run against (so results are identical to before), but `n_coolroof_feasible_citywide` and `n_coolroof_eligible_citywide` are now both exposed via `/api/policy` and `/api/health`, so "how many roofs could physically be treated" is never conflated with "how many are being prioritised for heat reasons."

### Roof-share citation, verified
The `COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP = 0.35` constant was previously justified by a training-data recollection of "Akbari & Rose" and "the EPA compendium," without checking either. Both were fetched and read directly for this audit (Akbari, Rose & Taha 2003, *Landscape and Urban Planning* 63(1):1-14; the EPA's 2008 Cool Roofs compendium chapter). The EPA figure turned out to trace back to the *same* Lawrence Berkeley National Laboratory research programme as the Akbari/Rose paper (via a companion Houston report), not an independent corroborating source — and both report roof share as a fraction of *total land area*, not of built-up/impervious area as `COOLROOF_ASSUMED_ROOF_SHARE_OF_BUILTUP` needs. The impervious-surface-denominator ratio this project actually needs was derived (not found pre-stated) from the source's own land-use-type breakdown, giving a ~22-44% range; 0.35 falls inside it but was not computed as an Amman-weighted average. The engine's docstring and `DATA_SOURCES.md` now state this chain, and its remaining unverified transfer assumptions (US-city imagery from 1998-2002; an unconfirmed correspondence between ESA WorldCover's "built-up" class and Akbari et al.'s orthophoto-interpreted "impervious surface" category), explicitly rather than implicitly.

### Building-footprint data acquisition
A prior revision concluded no open building-footprint data was obtainable after a single live Overpass API query failed. This audit instead located and downloaded Microsoft's *Global ML Building Footprints* (Jordan region, CDLA Permissive 2.0 licence) — see `DATA_SOURCES.md` for the exact tiles, and `scripts/build_roof_fraction.py` / `data/roof_fraction_build_report.txt` for the resulting per-cell building-footprint-area pipeline and its outcome (including an empirical, Amman-specific check of the roof-share-of-built-up ratio against the literature-transferred 0.35 constant, where tile coverage allowed it).

### Albedo predictor provenance
Confirmed, not merely re-asserted: the notebook that would document the `albedo` predictor's derivation (Phase 4A) is absent from `backend_inputs/`. `albedo_search_output.txt` records an exhaustive text search of both available notebooks that found only usages of `albedo`, never its definition. The engine's docstring and `DATA_SOURCES.md` state this as an open gap rather than inferring a specific remote-sensing method from the predictor's statistics alone.

## Scientific labelling
`baseline_corrected_lst_c` (→ `lst_before` in the GeoJSON contract) and `observed_lst_c` are distinct values from the source CSV and are never conflated: the map toolbar subtitle reads "Model-corrected baseline LST · summer 2021-2025 · °C", the cell inspector labels the two rows "Baseline LST (model-corrected)" and "Satellite-observed LST" respectively (both languages), and neither is ever called "air temperature" or a future projection anywhere in the UI. A small heat-layer opacity slider (map toolbar) and a second "Fit selection" button (next to the existing "Fit study area" button, enabled only once an area is confirmed) were added for map usability; both are purely client-side view controls and do not touch `plan` state or results.

## Phase 13: Phase 4A albedo provenance + cool-roof controls overhaul (COOLROOF_SCHEMA_VERSION=2)

A second, more detailed audit, backed by a user-supplied Phase 4A archive, resolved the albedo provenance gap, fixed the building-footprint pipeline's area/coverage math, and restructured the cool-roof scenario's user controls, eligibility logic, and output schema. See `DATA_SOURCES.md` for full citations; this section records what changed in the application.

### Albedo provenance: resolved, correctly this time (see 2026-10-24 correction below)
`phase4a_outputs.zip` (user-supplied, inspected directly) confirmed the `albedo` predictor is Landsat 8/9 Collection 2 Level 2 surface-reflectance-based, Liang (2001) shortwave formula (Equation 11), JJA 2021-2025 -- independently re-verified byte-identical (max abs diff 0.0, all 41,524 cells) against the deployed `backend_inputs/data/Phase4_Extended_Dataset.csv`. The archive contains no extraction script/notebook, only outputs -- the formula description is metadata, not inspectable code.

**Correction (2026-10-24):** this section originally claimed, citing He et al. (2018), that Liang (2001)'s coefficients were calibrated against top-of-atmosphere reflectance, making their application to Collection 2 Level 2 surface reflectance a mismatch. **That claim was checked against the primary source (Liang 2001's own full text, NASA-hosted: https://misr.jpl.nasa.gov/media/documents/ShunlinLiang2000-RSE.pdf) and found to be wrong.** The error was conflating two different methods: He et al. (2018)'s TOA-input "direct estimation approach" is explicitly attributed by that same paper to a *different* publication, Liang et al. (1999) -- not Liang (2001). Liang (2001) itself states directly, twice (printed p.226-227, immediately before Equation 11; and printed p.236, in the discussion) that its formulae "are only suitable for surface spectral albedos" and that TOA observations "need to be converted into surface albedos through the atmospheric correction procedure" before use -- i.e. the corrected conclusion is that Phase 4A's use of surface reflectance as input is **consistent with**, not contrary to, Liang (2001)'s own design. Full exact-quote evidence, with page and equation references, is in `DATA_SOURCES.md` section 6. The genuine remaining nuance is narrower: Equation 11 formally operates on narrowband hemispherical *albedo*, while Landsat SR is a *directional* reflectance -- equal only under a Lambertian assumption Liang's own paper flags as an approximation, not independently quantified for Amman. No predictor value was changed and the model was not retrained at any point in this process.

### Building-footprint pipeline: union-based area, full-geometry coverage
`scripts/build_roof_fraction.py` was rewritten: per-cell building area is now the union of overlapping polygons intersected with the cell (not a naive per-polygon sum, which double-counted 8,027 m² / 0.019% of the total across 4,762 cells); coverage is classified from each cell's full geometry against the true tile boundaries (not centroid-in-bbox), giving full/partial/none tiers (25,158 / 249 / 16,117 cells) instead of one "covered" boolean; invalid geometries are repaired and counted (12 repairs); exact duplicates are detected and counted (0 found). A prior centroid-only-coverage bug (cells wrongly called "covered" while actually intersecting the undownloaded tile) was reproduced directly against this project's own data (92 such cells) rather than trusting a hard-coded figure from an earlier review. The empirical roof-share-of-built-up finding was recomputed on the corrected pipeline: median 0.268 (previously 0.263) -- materially unchanged, confirming the fixes affected correctness, not the headline number. The missing 4th tile (122112233) was attempted again via the current, re-verified official download index, with chunked/resumed downloads across 12+ attempts; it never completed without corruption in this sandbox and the pipeline proceeds on the 3 available tiles, exactly as before, with the gap now more precisely characterised (partial vs none, not a single "uncovered" bucket).

### Cool-roof scenario: explicit user controls, optional heat priority, standard/exploratory modes
Three request parameters are now required/available for `type: "cool-roofs"`:
- `treated_fraction_pct` (0-100, **required, no default** -- the UI's "treat all" option explicitly sets 100 rather than it being implicit)
- `data_mode` (`"standard"` default -- excludes any cell lacking full measured building-footprint coverage, no fallback; `"exploratory"` -- fills gaps with the disclosed 0.35 literature fallback, flagging every such cell)
- `prioritize_hottest_20pct` (boolean, default `false` -- an OPTIONAL filter against the fixed, full-study-area hottest-20% baseline; previously this was unconditionally baked into eligibility)

Eligibility is now five explicitly separate, independently-reported concepts (data availability -> positive estimated roof area -> statistical albedo headroom -> optional heat priority -> actual modification), fixing a bug where cells with a high `built_up_wc2021` but zero actually-detected roof area could be marked eligible. The `COOLROOF_PHYSICAL_MAX_REFLECTANCE_INCREASE_PP` constant/framing was renamed to `COOLROOF_APPLICATION_INPUT_MAX_PP` ("exceeds_application_limit" policy tier) and its documentation now explicitly states it is a conservative application-level input ceiling, not a guaranteed physical maximum for every roof. `delta_tree_pp_actual`/`mean_actual_delta_tree_pp_modified` (misleading tree-specific names reused for roofs) were replaced with `applied_increment_pp`/`mean_applied_increment_pp_modified` for cool-roofs (greening's accurately-named fields are unchanged); `scenario_meta.schema_version` (`COOLROOF_SCHEMA_VERSION=2`) now distinguishes this output shape from any earlier saved run. New per-cell fields: `data_coverage_status`, `estimated_roof_fraction`, `used_fallback`, `applied_albedo_change`, `lst_before`, `delta_lst_c`. New meta fields separate selected/modified grid-cell area from the much smaller `estimated_roof_area_km2_modified` / `assumed_treated_roof_area_km2_modified` sub-areas, and report `n_modified_cells_using_fallback` alongside `n_modified_cells`. The results dashboard (`results.html`/`results.js`) now shows data mode, treated-area share, heat-priority setting, fallback-cell count, and estimated/treated roof area directly, not only via the API. `GET /api/docs/{filename}` serves `DATA_SOURCES.md`, `data_sources_manifest.json` and `INTEGRATION.md` individually (fixing a 404 from the prior revision) without exposing any other project path.

### Verification
`backend/reproduce_check.py` passes unchanged throughout (greening untouched). New backend tests cover: missing `treated_fraction_pct` rejected; zero reflectance and zero treated-fraction both correctly yield zero modified cells; standard vs exploratory mode citywide eligible counts (20,021 vs 31,422 at the time this phase was written, with 3/4 building-footprint tiles -- see Phase 14 below, now 31,986 vs 31,986 with full 4/4-tile coverage); optional heat-priority subset relationship; the zero-roof-area eligibility bug is structurally impossible in both modes (0 cells in every test); `n_physically_implausible`-style capping now reports via `n_capped_by_application_limit_cells`. Live-browser fetch tests against the running server confirm the full new `scenario_meta`/feature-property schema, `/api/policy` coverage breakdown, and the 404-safe docs route (including a path-traversal attempt). Setup-page DOM tests confirm `treated_fraction_pct` renders as a required, empty-by-default number input with a working "treat all (100%)" quick-fill button, `prioritize_hottest_20pct` as an unchecked optional checkbox, and `data_mode` as a select defaulting to "standard".

## Phase 14: full building-footprint coverage (2026-10-25)

The 4th Microsoft building-footprint quadkey tile (122112233, NE Amman), which had failed to download intact across 12+ attempts in every prior session, downloaded cleanly on the first attempt this session (plain `curl`, no special chunking) and passed its gzip integrity check; the instability was specific to the earlier sandbox's network path, not the dataset or URL. `scripts/build_roof_fraction.py` was re-run on all 4/4 tiles: coverage is now **full for all 41,524 cells** (previously full=25,158 / partial=249 / none=16,117). Standard-mode cool-roof eligibility therefore rose from 20,021 to **31,986** cells citywide (live `GET /api/policy` value, re-verified), and now equals the exploratory-mode count exactly, since no cell remains for the fallback to fill. The empirical roof-share-of-built-up finding was recomputed on full coverage: median 0.284 (previously 0.268 on 3/4 tiles) -- consistent, confirming the fix changed completeness, not the underlying finding. No scenario formula, predictor, or eligibility *rule* changed -- only the completeness of one input layer. See `DATA_SOURCES.md` for the full before/after accounting and `backend/reproduce_check.py` (re-run, still all-pass) for confirmation that greening is unaffected.

## Phase 15: population-exposure layer (separate from the model)

A RESIDENT POPULATION layer was added as an exposure-CONTEXT indicator, kept entirely outside the XGBoost predictor set (see `backend/engine.py`'s "POPULATION EXPOSURE LAYER" section). Source: WorldPop Jordan, constrained/UN-adjusted, 2020, 100 m people-per-pixel COUNT raster (DATA_SOURCES.md section 8). `scripts/build_population_by_cell.py` conservatively redistributes population onto the 41,524-cell grid via exact areal-weighted polygon overlay (never resampling a density surface), preserving the total: 3,462,713 people allocated to the grid, 1,254,655 in the padded bounding box but outside the "Urban GAM" grid (rural/peri-urban), reconciling against the raw raster sum to <1e-6 relative tolerance. New endpoint `POST /api/population` (scope/bounds only, no scenario run needed) reports resident population in a selection and in cells at/above the SAME disclosed hottest-20% baseline threshold used by greening/cool-roof eligibility. `POST /api/scenario` (both `trees` and `cool-roofs`) now also returns a `population_summary` block: population in modified/cooling/warming cells and the population-WEIGHTED mean predicted delta-LST, with its own coverage/denominator and a disclaimer that this is a residential exposure indicator, not measured heat exposure, daytime presence, or a health outcome. `dist/results.html`'s new "Population exposure" card (`dist/results.js`'s `renderPopulation()`, translations in `dist/experience.js`) renders these numbers, browser-verified (AR/EN, 375 px mobile, zero console errors) for a greening run; the identical, intervention-agnostic rendering code applies to cool-roof runs too (API-level curl-verified for that pathway). See `DATA_SOURCES.md` section 8 for the full source/methodology/limitations record and `SCENARIO_FEASIBILITY.md` is NOT where this lives (population is not a scenario) -- it is documented here and in DATA_SOURCES.md instead.

## Phase 16: custom combined scenario (tree + roof, one model call) -- backend added, UI completed in Phase 17

Per `SCENARIO_FEASIBILITY.md` section 4, `type:"custom"` is a real `POST /api/scenario` entry point (`backend/engine.py`'s `run_custom_combined_scenario_with_suggestions`): it combines the ALREADY-VALIDATED greening (`tree_increase_pp`) and cool-roof (`roof_reflectance_pp` + `treated_fraction_pct`/`data_mode`/`prioritize_hottest_20pct`) pathways by writing both predictor updates onto ONE shared predictor vector and calling XGBoost ONCE -- never by summing two independently-computed scenario deltas. Verified by `backend/custom_scenario_check.py` (8/8 checks): a single-component custom request reproduces its standalone scenario exactly (max diff 0.0); for the 1,641 cells modified by both components in a +6pp/+20pp test, the joint evaluation differed from a naive additive sum by a mean of 0.073 degC -- a measured demonstration of why combining interventions needs one joint model call. (This phase's original text said the setup-page UI deliberately still showed "custom" as awaiting model connection -- superseded by Phase 17 below, which completed that UI.)

## Phase 17: independent bug-fix review -- population GIS pipeline, combined-scenario eligibility, strict validation, and the Phase 16 UI

> **Partially superseded by Phase 18 (2026-10-28).** The population-pipeline and
> eligibility-endpoint fixes below still stand unchanged. The combined-scenario
> UI this phase describes as complete was later found to have five further
> defects (per-cell data loss on export, unpersisted component activation,
> union-instead-of-active eligibility, a misleading roof-treatment default, and
> validation that was still inconsistent between endpoints). Read Phase 18 for
> the current state of that UI; this section is retained as the dated record of
> what was true on 2026-10-25.

A second, independent review (not this project's own prior audit) reproduced and fixed five real defects, each confirmed against the actual code before and after:

1. **Population pipeline, two geometry bugs** (`scripts/build_population_by_cell.py`): (a) the read window was derived from only 2 of the UTM bbox's 4 corners, undershooting the true north/south extent by ~788-796 m and silently excluding edge cells from the raster read entirely -- fixed with a 4-corner + densified-edge conservative window, verified to cover all 41,524 cells before processing begins; (b) pixel polygons were collapsed to their axis-aligned bounding box (`box(min,max)`) instead of the true transformed quadrilateral, overstating pixel area and able to spuriously double-count population across adjacent cells (observed coverage fractions up to ~1.0967 before the fix) -- fixed with the actual ordered-corner polygon. Corrected grid total: 3,462,712.9 -> 3,464,797.6 (+2,084.72, +0.060%), 22 cells changed from a hard zero to a real positive value (e.g. cell_id 2096: 0.0 -> 93.751438), independently matching the diagnostic reference values supplied for this review to the decimal. Full regression suite in `scripts/test_build_population_by_cell.py` (12 tests: real-data conservation, synthetic rotated-pixel/bounding-box-failure cases, analytic partial-overlap allocation, nodata/zero/outside-grid edge cases).
2. **Population coverage semantics**: `settled_pixel_coverage_fraction`/the old "population data coverage" UI label conflated "fraction of a cell's area classified SETTLED" with "whether population data exists for this cell" -- a 0% cell has a confident, loader-validated "unsettled" classification, not a processing gap. Renamed/added fields (`pct_selected_area_settled`, `n_selected_cells_with_any_settled_area`, `population_layer_row_complete`) and UI copy (`populationCoverageNote`) make this explicit in both languages. `_load_population()` now validates cell_id uniqueness/completeness, finite non-negative counts, a `[0,1]` coverage range, and a single consistent data year, each with an actionable error message. WorldPop's BSGM settlement mask is documented as partly interpolated/projected for 2015-2020 per the source's own methodology -- not claimed to be free of any projection-based input.
3. **Population omitted from exports**: `population_summary` was computed and displayed but never reached CSV/GeoJSON/settings-JSON downloads. Fixed in `dist/downloads.js` (new per-cell population columns sourced from new per-feature backend fields, new aggregate population-summary columns) and the three download call sites in `dist/results.js`/`dist/simulation.js`. `ENGINE_METHODOLOGY_VERSION` was bumped so the existing (pre-existing, not new) version-compatibility check correctly flags any run saved before this fix as incompatible rather than silently displaying it with stale field names -- verified live against an actual pre-fix saved run.
4. **`POST /api/eligibility` with `type:"custom"` silently fell through to greening-only eligibility**, mislabelling it as the combined picture. Fixed with a dedicated `custom_eligibility_breakdown()` returning selected/tree-eligible/roof-eligible/both/union counts with `union = tree + roof - both` verified by assertion, plus per-component exclusion reasons -- never summed without removing the overlap.
5. **Boolean truthiness bug**: `bool(params.get("prioritize_hottest_20pct", False))` on a value from a free-form JSON `parameters` object turned the STRING `"false"` into Python `True` (any non-empty string is truthy), silently activating heat-prioritisation and changing eligible counts from 31,986 to 3,659 cells. Confirmed this was specific to untyped `parameters` dict values -- the top-level `EligibilityRequest.prioritize_hottest_20pct` Pydantic field already coerced JSON booleans correctly and was not vulnerable. Fixed with one explicit, documented strict-boolean policy (`engine._validate_bool_param`: only an actual JSON boolean is accepted; every other type, including "true"/"false" strings, is rejected with a 400) applied everywhere a boolean arrives inside a `parameters`/free-form object, including a second occurrence inside `run_coolroof_scenario_with_suggestions` itself and a related `data_mode or "standard"` truthiness issue (`_validate_data_mode`) that would have silently replaced an explicitly-sent empty string with the default instead of rejecting it.

**Phase 16's UI, completed this phase:** the setup page's `custom` catalogue entry (`dist/data.js`) now has explicit "include greening" / "include cool roofs" checkboxes (unchecked components are force-zeroed and the checkboxes themselves stripped before the plan is saved, in `dist/setup.js`'s `collect()` -- never silently left at a stray typed value) plus the tree/roof/treated-fraction/data-mode/heat-priority fields; at least one component must be enabled to submit. `dist/simulation.js`'s eligibility preview and `dist/results.js`'s citywide-eligible-cells cache both gained a `custom` branch (`eligibilityBody()` sends `data_mode`/`prioritize_hottest_20pct`; the preview panel shows tree/roof/both/union counts). `dist/scenario-core.js`'s `responseMatchesRequest()`/`mergeRun()`/`labelSuffixForType()` gained `custom`-aware branches (two independent requested-pp values instead of one `paramKey`, per-cell `modified_tree`/`modified_roof`/roof-provenance fields merged in). The results dashboard has a new `#customDetailCard` (`dist/results.js`'s `renderCustomDetail()`) showing per-component requested/applied values, independently-reported eligible/modified/both/union counts, capacity limits per component, and roof data-coverage/fallback provenance (extended `_compute_core_custom`/`_build_features_custom` in `backend/engine.py` to compute and expose these -- previously computed internally but not returned, which would have silently discarded roof provenance when combining interventions). No suggestions/alternatives engine exists for `custom` yet; the card says so explicitly and the suggestions panel stays empty rather than showing single-component recommendations as if they were joint evidence.

**Verification performed for this phase:** `backend/reproduce_check.py` and `backend/custom_scenario_check.py` re-run clean after every backend change. Full real-browser round-trip (desktop + 375 px mobile, Arabic + English): setup form with both components enabled -> eligibility preview (tree 2,289 / roof 31,986 / both 1,641 / union 32,634, matching the API exactly) -> run -> results dashboard (combined detail card, reliability card, population card, all showing correct, cross-checked numbers) -> CSV export (54 columns, verified a real both-components-modified cell's row) -> page reload (confirmed the saved run reloads from local storage without re-POSTing `/api/scenario`) -> the "enable at least one component" validation path. Zero console errors and no unexpected failed network requests throughout. One test-environment artifact encountered and worked around: this session's preview browser served disk-cached JavaScript across `preview_stop`/`preview_start` cycles and even explicit `location.reload()` calls on the same origin/port, requiring a switch to a second origin (a separate locally-running backend instance on a different port) to guarantee fresh script loads for testing -- noted here because it affects how THIS session's verification was carried out, not because it is a defect in the shipped application (which does not depend on this testing tool's cache behaviour).

---

## Phase 18: second independent review -- custom-scenario data loss, active-component eligibility, unified validation, and the honest intervention catalogue (2026-10-28)

A second external review, carried out after Phase 17, reported five further
defects in the combined-scenario pathway. Each was **reproduced against the
then-current code before being fixed** (not accepted from the report), and
each fix has a regression test that fails on the pre-fix code and passes
after. Two additional defects were found during that work -- one by the new
tests, one in a real browser -- and are recorded here too, since neither was
in the original report.

### 1. Per-cell custom data was lost between the API and the export
**Reproduced:** `POST /api/scenario {"type":"custom", ...}` returned
`delta_tree_pp_actual: 6.0` for cell 295131, but the CSV column was blank and
every merged cell read `eligible: false` -- including cells the same response
marked `modified: true`.

**Two distinct causes, both in `dist/scenario-core.js`'s `mergeRun()`:**
- `delta_tree_pp_actual` was read only as a fallback input to the generic
  `applied_increment_pp` field and never copied onto the merged feature under
  its own name, so `dist/downloads.js`'s `p.delta_tree_pp_actual` column read
  `undefined`.
- The merge read `s.eligible`, a key the combined-scenario response has never
  sent (the backend's `_build_features_custom` emitted no eligibility field at
  all), so `!!undefined` made the generic `eligible` flag unconditionally
  false for every custom-run cell.

**Fixed** on both sides, with an explicit distinction the UI and exports now
carry throughout:
- `backend/engine.py`'s `_compute_core_custom`/`_build_features_custom` now
  return and emit `eligible_tree`, `eligible_roof` and `eligible_union` per
  cell. These are **POTENTIAL** (structural) eligibility: a cell is reported
  tree-eligible even in a run that requested 0pp of tree cover, because that
  is a property of the cell, not of the request.
- `mergeRun()` preserves those three verbatim, preserves
  `delta_tree_pp_actual`/`applied_reflectance_pp_actual` under their own
  names, and computes the generic `eligible` as **ACTIVE-only**: eligible for
  a component this run actually requested at a nonzero increment. A modified
  cell therefore always reads `eligible: true`.
- The ambiguous single-number `applied_increment_pp` is now explicitly `null`
  for a combined run (tree-cover points and reflectance points are different
  units), rather than silently reporting one component's number or a `0` that
  would read as "ran but changed nothing".
- Roof provenance (`roof_data_coverage_status`, `estimated_roof_fraction`,
  `roof_used_fallback`, `applied_albedo_change`), per-component modified flags
  and support class are all preserved through merge -> saved run -> UI ->
  CSV/GeoJSON.

Verified against the **actual downloaded files** (not just the API response):
the exported CSV row for cell 295131 carries `delta_tree_pp_actual=6`,
`eligible=true`, `eligible_tree=true`, `eligible_roof=true`, and the full roof
provenance; the GeoJSON export carries the same values and the complete
`population_summary`.

### 2. Component activation was not persisted
**Reproduced:** `dist/setup.js`'s `collect()` deleted `enable_tree`/
`enable_roof` before saving, while the form re-read them from the saved plan
and defaulted both to `false` -- so returning to setup, refreshing, or
switching language silently reset both components to off.

**Fixed:** activation is now persisted in the draft and restored correctly on
re-entry, refresh, language switch and edit. The flags are stripped exactly
once, at the point a real request is built, by the new shared
`HeatScenarioCore.buildCustomRequestParameters()` -- which is also what
produces the saved `completedRun.plan`, so the saved run and the wire payload
can never disagree. The **API contract is unchanged and deliberately has no
activation concept**: a disabled component is sent as exactly `0`, the same
zero-control contract each standalone scenario already had.

A disabled component's last-typed value is kept in the form (so toggling off
and back on does not lose it) but can never reach a run: its inputs get the
native `disabled` attribute (excluding them from `required`/range validation
so they cannot block submission) and `buildCustomRequestParameters` re-zeroes
them regardless of the UI state.

### 3. Eligibility preview, map highlights and counts ignored which component was active
**Reproduced:** cell 295128 is roof-eligible but not tree-eligible. A
tree-only custom request previewed the tree+roof **union** (32,634 cells),
including that cell -- then the real run modified 2,289 cells, because a
roof-only-eligible cell can never be modified by a tree-only request.

**Fixed** in `dist/simulation.js` and `dist/results.js`:
- The primary pre-run count and the highlighted map now use only the ACTIVE
  component(s): tree-only shows 2,289, and the highlight set excludes 295128
  (verified in-browser: `getEligibleIds()` returns 2,289 ids, `has('295128')`
  is false, `has('295131')` is true).
- Potential eligibility for an inactive component is still shown, but as a
  clearly de-emphasised, separately-labelled row (`.potential-only`), never
  folded into the primary number. The "both" overlap row is hidden entirely
  unless both components are active, since it describes nothing this run
  would do.
- The results page's eligibility cache key now includes component activation
  alongside type/data_mode/heat-priority/model_version.
- Both pages already guarded stale async responses by token; those guards are
  unchanged and were re-verified.

### 4. "Intervention applied" was shown for runs that modified nothing
**Reproduced:** a roof request with `treated_fraction_pct: 0` correctly
modified 0 cells server-side, but the UI still said "Intervention applied"
(the chip only checked requested-increment and eligibility, neither of which
is zero in that case).

**Fixed** with one shared classifier, `HeatScenarioCore.runOutcome()`, used by
both the map summary and the results dashboard so they cannot disagree. It
returns five mutually-exclusive outcomes the brief requires be told apart --
`zero_control`, `zero_treated`, `no_eligible`, `no_change`, `applied` -- and
**only `applied` is ever presented as the intervention having been applied**,
which now requires that cells were actually modified AND the prediction
changed. Each non-applied outcome renders a plain-language explanation with a
concrete next action.

### 5. Validation was inconsistent between endpoints
**Reproduced:** `/api/scenario` rejected string booleans (Phase 17's strict
policy), but `/api/eligibility` accepted `"false"`, `"true"`, `0` and `1`
through Pydantic's default lax coercion -- the same value was accepted by one
endpoint and rejected by the other. Separately, a custom request with the
misspelled `tree_increas_pp` returned **HTTP 200** and silently became a zero
run.

**Fixed** in `backend/app.py`:
- `EligibilityRequest.prioritize_hottest_20pct` is now `Field(strict=True)`,
  matching `engine._validate_bool_param`'s policy exactly.
- All three request models use `extra="forbid"`, so an unknown top-level field
  is a 422 rather than a silently-ignored key.
- New `ALLOWED_SCENARIO_PARAMS` + `_reject_unknown_params()` reject unknown
  `parameters` keys with an actionable 400 that names the bad key and suggests
  the closest valid one (`'tree_increas_pp' (did you mean
  'tree_increase_pp'?)`). This also means the UI-only `enable_tree`/
  `enable_roof` flags are rejected server-side, which is what *guarantees* the
  frontend really strips them rather than merely being expected to.
- Intentional zero-control requests, including an empty `parameters` object,
  still work unchanged.
- Matching client-side validation (`validateCustomParamsClient`) gives the
  same errors before a round trip, without relying on the browser alone.

### 6. Population indicators were re-fetched instead of saved (snapshot completeness)
The results page fetched the baseline hot-threshold population from
`/api/population` on every open -- a second network call for a figure that
belongs to the one immutable run snapshot, meaning a completed run could not
be viewed offline, and the figure was absent from exports.
`_population_scenario_summary` now computes and saves
`baseline_hot_threshold_c`, its definition, the at-or-above-threshold cell
count and population, and `population_source` alongside the existing
indicators. The results page renders entirely from the saved snapshot (verified
in-browser: **0** `/api/population` requests after a reload), older runs
missing these fields render an em dash rather than a silent zero, and a
regression test asserts the inlined figures equal what `/api/population`
returns for the same selection -- an inlined copy that quietly disagreed would
be worse than the fetch it replaced.

CSV exports now carry the full population block (selected / modified / cooling
/ warming / both population-weighted means / hot-threshold / explicit
`population_available` flag). The multi-sentence prose disclaimers were
**removed from the per-row columns** -- repeating a paragraph on 41,524 rows
added no information -- and remain exported in full, once, in the settings/
report JSON produced by the same results-page export action.

### Two further defects found during this work (not in the original report)
- **`isSamePlanForRun` ignored every roof setting for `custom`.**
  `paramKeyForType('custom')` falls back to `'tree_increase_pp'`, so a draft
  that changed only the roof component, treated fraction, data mode or
  heat-priority was wrongly treated as "the same run" and the older result
  kept being presented as current. Found by a new regression test. Fixed with
  a dedicated `custom` branch that compares both components' effective values
  (reducing the draft through `buildCustomRequestParameters` first, so a stale
  value sitting in a *disabled* field is correctly not counted as a change).
- **The component toggles were invisible to `collect()`.** Found in a real
  browser: the new switches had no `data-param` attribute, so the generic DOM
  scan never saw `enable_tree`/`enable_roof`, and enabling a component then
  filling its value still produced "enable at least one component". Fixed by
  giving the toggles `data-param`/`data-ptype` like every other field.

### Intervention catalogue: honest status labels
"Model connection needed/pending" implied an approved model was simply waiting
to be wired up. That was never true for green roofs, rain gardens or permeable
paving -- each is blocked on a substantiated scientific/data reason. All three
are now labelled **"Not available for simulation yet"**, carry a short
plain-language reason drawn from the re-researched evidence in
`SCENARIO_FEASIBILITY.md`, and link to that document (now served at
`/api/docs/SCENARIO_FEASIBILITY.md`). Selecting one shows the reason instead of
a configuration form and cannot be submitted. Operational and research-stage
interventions are visually separated by a labelled divider, with research-stage
cards de-emphasised. `custom` is now named explicitly: **"Combined scenario:
urban greening + cool roofs"** -- no wording implying arbitrary interventions
or open-ended predictor editing.

### Schema/version changes
`ENGINE_METHODOLOGY_VERSION` -> `phase8b-v2-dynamic-greening-1+coolroof-v3+population-v3+custom-v2`
(`population-v3`: hot-threshold fields now saved in the scenario response;
`custom-v2`: per-cell eligibility fields added). The existing version check
therefore flags any run saved before this phase as incompatible and refuses to
render it, rather than displaying it with silently-missing fields.

### Verification performed for this phase
Reported separately by method, as required:

- **Numerical / API tests (new):** `backend/test_session4_review.py` -- 23
  tests, all passing: unified strict validation on both endpoints, misspelled
  and UI-only parameter rejection, booleans in numeric fields, intentional
  zero-control requests still working, the 0%-treated roof case modifying
  nothing, per-cell eligibility fields present/consistent/matching the
  scenario_meta counts, the two reported cells' exact values, activation-
  independence of reported eligibility, population snapshot completeness and
  agreement with `/api/population`, small-area vs full-study runs,
  heat-priority affecting only the roof component, and 0%/50%/100% roof
  treatment ordering.
- **Frontend-logic tests (new):** `dist/test_frontend_logic.js` -- 51 checks,
  all passing, runnable with `node dist/test_frontend_logic.js`. Covers
  `runOutcome`'s five outcomes, `buildCustomRequestParameters`' wire contract,
  `validateCustomParamsClient`, `isSamePlanForRun`'s custom branch, `mergeRun`
  on the two reported cells, and CSV header/row alignment and content.
  **Confirmed these fail on the pre-fix code**: run against
  `dist.backup-pre-session4-20261028/`, the subset covering functions that
  existed pre-fix reports 14 failures (and the three functions added this
  phase did not exist at all).
- **Pre-existing suites, re-run clean:** `backend/test_bugfix_review.py`
  (20/20), `backend/custom_scenario_check.py` (8/8),
  `backend/reproduce_check.py` (all checks passed).
- **Real browser tests** (Arabic + English, desktop + 375 px mobile): the
  honest catalogue with its divider and blocked configuration for unavailable
  interventions; component toggles enabling/disabling their own fields
  independently; blank-by-default `treated_fraction_pct` with its working
  "treat all estimated roof area" button; activation surviving refresh;
  tree-only / roof-only / both-enabled / 0%-treated runs; the active-only
  eligibility preview (tree-only 2,289, both 32,634 = 2,289 + 31,986 - 1,641);
  the outcome chip and its explanation in both languages; CSV and GeoJSON
  exports inspected as actual downloaded blobs and cross-checked by `cell_id`
  against the raw API; and a page reload confirming **0** `/api/scenario` and
  **0** `/api/population` calls. Zero console errors; the only failed network
  request in the whole session was the preview tool's first connection attempt
  before the server had finished starting.
- **Static inspection:** `node --check` on every touched JS file; CSS brace
  balance verified; `data_sources_manifest.json` re-validated as JSON.

**Testing-environment note (unchanged from Phase 17, encountered again):** the
preview browser served disk-cached JavaScript across server restarts and
explicit reloads on the same origin. Verification was completed by pointing the
preview at a different port, which has a separate cache partition. This affects
how this session's testing was carried out; it is not a defect in the shipped
application.
