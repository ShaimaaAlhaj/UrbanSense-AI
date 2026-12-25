"""
FastAPI backend for the Amman Urban Heat Digital Twin -- urban greening and
cool-roof dynamic scenario engines.

Routes:
  POST /api/scenario    -- run the dynamic scenario engine for a user-chosen
                           increment (percentage points) and a spatial
                           extent. Body is the same `plan` object the
                           frontend already keeps (type/scope/bounds/
                           parameters); `type` selects which engine and
                           which parameter key is read (see
                           SCENARIO_PARAM_KEY below). Response includes the
                           primary GeoJSON result plus a `suggestions` block
                           (alternatives + recommendations) for `trees`/
                           `cool-roofs`. `type:"custom"` combines the tree
                           and roof pathways in ONE model call (optional
                           `tree_increase_pp`/`roof_reflectance_pp`, see
                           SCENARIO_FEASIBILITY.md) -- API-complete, but not
                           yet exposed on the setup-page UI, and returns no
                           `suggestions` block.
  POST /api/eligibility -- cheap pre-run check: selected/eligible cell counts
                           and exclusion-reason breakdown for a scope/bounds
                           and intervention `type`, independent of any
                           requested increment. No XGBoost inference, safe to
                           call often (e.g. on every extent edit) for the
                           "before you run" eligibility panel.
  POST /api/population  -- baseline-only (no scenario run needed) resident-
                           population exposure indicators for a scope/bounds
                           selection: population in the selection and
                           population in cells at/above the same disclosed
                           hottest-20% baseline threshold used elsewhere.
                           Scenario-dependent population indicators
                           (cooling/warming cells, population-weighted mean
                           delta-LST) are returned inline by POST
                           /api/scenario's `population_summary` block
                           instead. Population is a separate exposure-context
                           layer, never a model predictor.
  GET  /api/policy      -- the increment input policy constants (both
                           interventions), for display only. The server
                           re-validates every request itself; nothing from
                           the client is trusted for eligibility or spatial
                           selection.
  GET  /api/health      -- confirms the model/data loaded and self-checked
                           correctly (eligibility counts, support thresholds,
                           version fingerprint inputs).

Everything else is the static frontend in dist/, mounted at "/". No other
part of the project filesystem (backend_inputs/, data/, scripts/, this
backend/ source) is exposed through any route -- only dist/ and the
explicit /api/* endpoints above.
"""
import difflib
import os
import sys
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(ROOT, "dist")

# Each supported intervention names its own increment parameter -- the
# request's `parameters` dict is free-form per plan.type, so the key to read
# (and which engine entry point to call) is resolved from this one place.
# "custom" is handled separately in post_scenario() below: it takes up to
# TWO optional increment keys (tree_increase_pp, roof_reflectance_pp), not
# one, so it has no single SCENARIO_PARAM_KEY entry -- see
# SCENARIO_FEASIBILITY.md section 4 for why it is scoped to exactly these
# two already-validated pathways, combined in one model call, rather than an
# open-ended predictor control.
SCENARIO_PARAM_KEY = {"trees": "tree_increase_pp", "cool-roofs": "roof_reflectance_pp",
                       "pavement": "pavement_reflectance_pp"}
SUPPORTED_INTERVENTIONS = set(SCENARIO_PARAM_KEY) | {"custom"}

# The complete, exhaustive set of `parameters` keys each intervention type
# accepts -- anything else (a typo such as "tree_increas_pp", or a
# UI-internal flag such as "enable_tree" that must never reach the backend,
# see dist/setup.js) is a 400, not a silently-ignored extra key. This is what
# turns "misspell a parameter -> silent zero-effect run with HTTP 200" into
# "misspell a parameter -> explicit 400 naming the bad key". Activation of a
# custom-scenario component has NO separate key on this side of the API at
# all -- the existing tree_increase_pp==0 / roof_reflectance_pp==0 contract
# (already required for each standalone scenario's own zero-control case) IS
# the disabled-component contract; the frontend is responsible for not
# sending a stale nonzero value for a component the user turned off (see
# dist/scenario-core.js buildScenarioParameters).
ALLOWED_SCENARIO_PARAMS = {
    "trees": {"tree_increase_pp"},
    "cool-roofs": {"roof_reflectance_pp", "treated_fraction_pct", "data_mode", "prioritize_hottest_20pct"},
    "custom": {"tree_increase_pp", "roof_reflectance_pp", "treated_fraction_pct", "data_mode", "prioritize_hottest_20pct"},
    # No data_mode: the pavement layer (GHS-BUILT-C) has no partial-coverage
    # concept in this study area -- see engine._pavement_resolve_eligibility.
    "pavement": {"pavement_reflectance_pp", "treated_fraction_pct", "prioritize_hottest_20pct"},
}


def _reject_unknown_params(scenario_type: str, params: Dict[str, Any]) -> None:
    allowed = ALLOWED_SCENARIO_PARAMS.get(scenario_type, set())
    unknown = sorted(set(params.keys()) - allowed)
    if not unknown:
        return
    hints = []
    for key in unknown:
        close = difflib.get_close_matches(key, allowed, n=1, cutoff=0.6)
        hints.append(f"{key!r} (did you mean {close[0]!r}?)" if close else repr(key))
    raise HTTPException(
        status_code=400,
        detail=f"Unknown parameter(s) for type {scenario_type!r}: {', '.join(hints)}. "
               f"Allowed parameters: {', '.join(sorted(allowed))}.",
    )

# Explicit, individually-served documentation files -- NOT a directory mount,
# so this cannot grow into exposing the rest of the project filesystem. Add
# new filenames here deliberately, one at a time.
PUBLIC_DOCS = {
    "DATA_SOURCES.md": os.path.join(ROOT, "DATA_SOURCES.md"),
    "data_sources_manifest.json": os.path.join(ROOT, "data_sources_manifest.json"),
    "INTEGRATION.md": os.path.join(ROOT, "INTEGRATION.md"),
    "SCENARIO_FEASIBILITY.md": os.path.join(ROOT, "SCENARIO_FEASIBILITY.md"),
}

app = FastAPI(title="Amman Heat -- Urban Greening & Cool-Roof Scenario API")


class ScenarioRequest(BaseModel):
    # extra="forbid": an unrecognised TOP-LEVEL field (e.g. a typo'd sibling
    # of `parameters`) is a 422, not a silently-ignored extra key. The
    # `parameters` dict's OWN keys are free-form at the Pydantic layer (each
    # intervention has a different allowed set) and are checked explicitly by
    # _reject_unknown_params() in post_scenario() instead.
    model_config = ConfigDict(extra="forbid")
    type: str
    scope: Optional[str] = "all"
    bounds: Optional[List[List[float]]] = None
    parameters: Optional[Dict[str, Any]] = Field(default_factory=dict)
    name: Optional[str] = None
    notes: Optional[str] = None


class PopulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Optional[str] = "all"
    bounds: Optional[List[List[float]]] = None


class EligibilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Optional[str] = "trees"
    scope: Optional[str] = "all"
    bounds: Optional[List[List[float]]] = None
    # Cool-roofs/custom only; ignored for 'trees'. See ScenarioRequest.parameters
    # for why data_mode/prioritize_hottest_20pct live at top level here instead
    # of inside a free-form dict -- the pre-run eligibility check needs them
    # before a full `parameters` payload (which also carries the increment)
    # necessarily exists on the client.
    data_mode: Optional[str] = "standard"
    # strict=True: by default Pydantic v2 happily coerces "true"/"false"/0/1
    # into a bool for a plain `Optional[bool]` field -- exactly the lax
    # coercion engine._validate_bool_param's docstring calls out as unsafe,
    # and exactly what made this endpoint accept values /api/scenario's own
    # free-form-dict validator (which IS strict) would reject. strict=True
    # makes this named Pydantic field reject the same non-boolean JSON types
    # the engine validator does, so the two endpoints agree. An explicit JSON
    # `null` still parses to Python None (Pydantic's default is only used
    # when the key is absent), which engine._validate_bool_param already
    # treats as "use the default" -- so the two layers stay consistent.
    prioritize_hottest_20pct: Optional[bool] = Field(default=False, strict=True)


def _resolve_bounds(scope: Optional[str], bounds: Optional[List[List[float]]]):
    if scope == "area":
        if not bounds:
            raise HTTPException(status_code=400, detail="scope is 'area' but no bounds were supplied")
        return bounds
    if scope not in (None, "all"):
        raise HTTPException(status_code=400, detail=f"Unknown scope: {scope!r}")
    return None


@app.on_event("startup")
def _startup():
    # Fail fast and loudly (in the server log) if the model/data cannot be
    # loaded or does not reproduce the reference figures, rather than on the
    # first user request.
    engine.load_state()


@app.post("/api/scenario")
def post_scenario(plan: ScenarioRequest):
    if plan.type not in SUPPORTED_INTERVENTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Intervention '{plan.type}' is not connected to a model. "
                   f"Operational interventions: {', '.join(sorted(SUPPORTED_INTERVENTIONS))}.",
        )

    params = plan.parameters or {}
    _reject_unknown_params(plan.type, params)
    bounds = _resolve_bounds(plan.scope, plan.bounds)

    if plan.type == "custom":
        try:
            result = engine.run_custom_combined_scenario_with_suggestions(params, bounds)
        except engine.InvalidScenarioInput as e:
            raise HTTPException(status_code=400, detail=str(e))
        return JSONResponse(content=result)

    param_key = SCENARIO_PARAM_KEY[plan.type]
    increment = params.get(param_key)
    if increment is None:
        raise HTTPException(status_code=400, detail=f"Missing required parameter: {param_key}")

    try:
        if plan.type == "cool-roofs":
            # treated_fraction_pct is REQUIRED with no server-side default --
            # a missing value is a 400, not a silently-assumed 100%.
            # Raw values passed straight through -- each is validated INSIDE the engine
            # entry point (treated_fraction_pct/data_mode/prioritize_hottest_20pct all
            # have their own strict checks there), never coerced here with Python
            # truthiness (see engine._validate_bool_param for why bool(x) is unsafe for
            # values coming out of a free-form `parameters` dict that Pydantic does not
            # type-check field-by-field).
            treated_fraction_pct = params.get("treated_fraction_pct")
            data_mode = params.get("data_mode")
            prioritize_hot = params.get("prioritize_hottest_20pct")
            result = engine.run_coolroof_scenario_with_suggestions(
                increment, bounds, treated_fraction_pct, data_mode, prioritize_hot)
        elif plan.type == "pavement":
            # EXPLORATORY: see engine.py's reflective-pavement module comment
            # and SCENARIO_FEASIBILITY.md section 3. No data_mode (the GHS-BUILT-C
            # pavement layer has no partial-coverage concept in this study area).
            treated_fraction_pct = params.get("treated_fraction_pct")
            prioritize_hot = params.get("prioritize_hottest_20pct")
            result = engine.run_pavement_scenario_with_suggestions(
                increment, bounds, treated_fraction_pct, prioritize_hot)
        else:
            result = engine.run_scenario_with_suggestions(increment, bounds)
    except engine.InvalidScenarioInput as e:
        raise HTTPException(status_code=400, detail=str(e))

    return JSONResponse(content=result)


@app.post("/api/eligibility")
def post_eligibility(body: EligibilityRequest):
    if body.type not in SUPPORTED_INTERVENTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown intervention type: {body.type!r}")
    bounds = _resolve_bounds(body.scope, body.bounds)
    # body.data_mode/prioritize_hottest_20pct are already Pydantic-validated (str/bool)
    # top-level fields -- passed through as-is; each engine function re-validates them
    # anyway (defense in depth), never re-coerced with Python truthiness here.
    try:
        if body.type == "cool-roofs":
            result = engine.coolroof_eligibility_breakdown(bounds, body.data_mode, body.prioritize_hottest_20pct)
        elif body.type == "custom":
            # FIXED 2026-10-25: this previously fell through to the `else` branch
            # below (greening-only eligibility_breakdown()), silently mislabelling
            # it as the combined-scenario picture. See custom_eligibility_breakdown's
            # own docstring for the full fix.
            result = engine.custom_eligibility_breakdown(bounds, body.data_mode, body.prioritize_hottest_20pct)
        elif body.type == "pavement":
            result = engine.pavement_eligibility_breakdown(bounds, body.prioritize_hottest_20pct)
        else:
            result = engine.eligibility_breakdown(bounds)
    except engine.InvalidScenarioInput as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


@app.post("/api/population")
def post_population(body: PopulationRequest):
    """Baseline-only (no scenario run needed) population-exposure indicators
    for a scope/bounds selection: resident population estimate and how much
    of it sits in cells at/above the same disclosed hottest-20% threshold
    used elsewhere in this project. A SEPARATE scenario-dependent
    `population_summary` block (population in cooling/warming cells,
    population-weighted mean delta-LST) is returned inline by POST
    /api/scenario instead, since those numbers only exist once a scenario has
    actually been run against a specific selection. See DATA_SOURCES.md and
    backend/engine.py's POPULATION EXPOSURE LAYER section for methodology,
    source and limitations -- this is a residential exposure-context layer,
    not a predictor, and not a measure of heat exposure or health impact."""
    bounds = _resolve_bounds(body.scope, body.bounds)
    try:
        return engine.population_baseline_summary(bounds)
    except engine.InvalidScenarioInput as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/policy")
def get_policy():
    return engine.get_policy_info()


@app.get("/api/health")
def get_health():
    try:
        return engine.get_health()
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/api/docs/{filename}")
def get_public_doc(filename: str):
    """Serves ONLY the explicit files listed in PUBLIC_DOCS, by exact
    filename match against that fixed dict -- never a directory listing or
    arbitrary-path read, so this cannot be used to reach anything else in
    the project (backend_inputs/, data/, scripts/, this backend/ source)."""
    path = PUBLIC_DOCS.get(filename)
    if not path or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Not found")
    media_type = "application/json" if filename.endswith(".json") else "text/markdown; charset=utf-8"
    return FileResponse(path, media_type=media_type)


# Static frontend mounted LAST: the /api/* routes above are matched first,
# so nothing under dist/ can shadow the API, and nothing outside dist/ is
# ever served.
app.mount("/", StaticFiles(directory=DIST_DIR, html=True), name="frontend")
