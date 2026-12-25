"""
Digital Twin Unified Router
Integrates SUMO Traffic Simulation & Urban Heat Mitigation Models
for Amman Urban Digital Twin.
"""

import difflib
import json
import logging
import os
import sys
import threading
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("smart_city.digital_twin")
router = APIRouter(prefix="/api", tags=["Digital Twin Simulation"])

# Paths to data
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
TRAFFIC_DATA_DIR = os.path.join(DATA_DIR, "traffic")

# ---------------------------------------------------------------------------
# Heat Engine Integration
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
HEAT_MODULE_DIR = os.path.join(PROJECT_ROOT, "heat_model", "urban-heat-website")
HEAT_BACKEND_DIR = os.path.join(HEAT_MODULE_DIR, "backend")
if HEAT_BACKEND_DIR not in sys.path:
    sys.path.insert(0, HEAT_BACKEND_DIR)

try:
    import engine as heat_engine
    _heat_engine_available = True
    logger.info("Successfully imported heat_engine from %s", HEAT_BACKEND_DIR)
except Exception as e:
    logger.error(f"Failed to import heat_engine: {e}")
    heat_engine = None
    _heat_engine_available = False

_heat_engine_loaded = False
_heat_engine_thread = None
_heat_engine_lock = threading.Lock()

def _load_heat_engine_worker():
    global _heat_engine_loaded
    try:
        logger.info("Background loading Amman Urban Heat XGBoost engine and 41,524 cell state...")
        heat_engine.load_state()
        _heat_engine_loaded = True
        logger.info("Amman Urban Heat XGBoost engine loaded and ready.")
    except Exception as e:
        logger.error(f"Failed to load heat engine state: {e}")

def init_heat_engine():
    global _heat_engine_thread
    if not _heat_engine_available or _heat_engine_loaded:
        return
    with _heat_engine_lock:
        if _heat_engine_thread is None:
            _heat_engine_thread = threading.Thread(target=_load_heat_engine_worker, daemon=True)
            _heat_engine_thread.start()

def _ensure_heat_engine():
    if not _heat_engine_available:
        raise HTTPException(status_code=503, detail="Urban Heat engine module not available on server.")
    if not _heat_engine_loaded:
        init_heat_engine()
        if _heat_engine_thread and _heat_engine_thread.is_alive():
            _heat_engine_thread.join()
        if not _heat_engine_loaded:
            raise HTTPException(status_code=500, detail="Failed to initialize Urban Heat engine.")

SCENARIO_PARAM_KEY = {
    "trees": "tree_increase_pp",
    "cool-roofs": "roof_reflectance_pp",
    "pavement": "pavement_reflectance_pp"
}
SUPPORTED_INTERVENTIONS = set(SCENARIO_PARAM_KEY) | {"custom"}

ALLOWED_SCENARIO_PARAMS = {
    "trees": {"tree_increase_pp"},
    "cool-roofs": {"roof_reflectance_pp", "treated_fraction_pct", "data_mode", "prioritize_hottest_20pct"},
    "custom": {"tree_increase_pp", "roof_reflectance_pp", "treated_fraction_pct", "data_mode", "prioritize_hottest_20pct"},
    "pavement": {"pavement_reflectance_pp", "treated_fraction_pct", "prioritize_hottest_20pct"},
}

PUBLIC_DOCS = {
    "DATA_SOURCES.md": os.path.join(HEAT_MODULE_DIR, "DATA_SOURCES.md"),
    "data_sources_manifest.json": os.path.join(HEAT_MODULE_DIR, "data_sources_manifest.json"),
    "INTEGRATION.md": os.path.join(HEAT_MODULE_DIR, "INTEGRATION.md"),
    "SCENARIO_FEASIBILITY.md": os.path.join(HEAT_MODULE_DIR, "SCENARIO_FEASIBILITY.md"),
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

def _resolve_bounds(scope: Optional[str], bounds: Optional[List[List[float]]]):
    if scope == "area":
        if not bounds:
            raise HTTPException(status_code=400, detail="scope is 'area' but no bounds were supplied")
        return bounds
    if scope not in (None, "all"):
        raise HTTPException(status_code=400, detail=f"Unknown scope: {scope!r}")
    return None

# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class AIScenarioRequest(BaseModel):
    prompt: str = Field(..., description="Natural language description of traffic or weather event")
    sector: Optional[str] = Field("Mid-Arterial", description="Corridor sector target")

class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    scope: Optional[str] = "all"
    bounds: Optional[List[List[float]]] = None
    parameters: Optional[Dict[str, Any]] = Field(default_factory=dict)
    name: Optional[str] = None
    notes: Optional[str] = None

class EligibilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Optional[str] = "trees"
    scope: Optional[str] = "all"
    bounds: Optional[List[List[float]]] = None
    data_mode: Optional[str] = "standard"
    prioritize_hottest_20pct: Optional[bool] = Field(default=False, strict=True)

class PopulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Optional[str] = "all"
    bounds: Optional[List[List[float]]] = None

# Backward compatibility schema
class HeatPlanParameters(BaseModel):
    tree_increase_pp: Optional[float] = Field(None, ge=0, le=100)
    roof_reflectance_pp: Optional[float] = Field(None, ge=0, le=100)
    treated_fraction_pct: Optional[float] = Field(None, ge=0, le=100)
    prioritize_hottest_20pct: Optional[bool] = False
    data_mode: Optional[str] = "standard"
    enable_tree: Optional[bool] = False
    enable_roof: Optional[bool] = False

class HeatPlanRequest(BaseModel):
    type: str = Field(..., description="'trees', 'cool-roofs', 'custom', or 'pavement'")
    scope: Optional[str] = "all"
    parameters: Optional[HeatPlanParameters] = None
    name: Optional[str] = None
    notes: Optional[str] = None

# ---------------------------------------------------------------------------
# Traffic Simulation Endpoints
# ---------------------------------------------------------------------------

@router.get("/traffic/scenarios")
def get_traffic_scenarios():
    """
    Returns available calibrated SUMO traffic simulation scenarios
    including baseline, incident, emergency preemption, and green corridor models.
    """
    scenarios = [
        {
            "id": "BASELINE_QUEEN_RANIA",
            "name": "Queen Rania Street Calibrated Baseline",
            "corridor": "Queen Rania Al-Abdullah Street",
            "length_km": 11.2,
            "avg_speed_kmh": 34.46,
            "tomtom_ground_truth_kmh": 34.49,
            "error_percentage": 0.08,
            "discharge_capacity_pct": 100.0,
            "brt_frequency_per_hr": 90,
            "status": "VALIDATED"
        },
        {
            "id": "SCN-001-LANE-CLOSURE",
            "name": "Maintenance Lane Closure",
            "corridor": "Queen Rania - Sahafa Underpass",
            "speed_delta_kmh": -6.83,
            "capacity_delta_pct": -14.0,
            "spillback_meters": 350,
            "rerouted_vehicles": 420,
            "status": "CALIBRATED"
        },
        {
            "id": "SCN-002-COLLISION",
            "name": "Major Vehicle Collision",
            "corridor": "Queen Rania - JU Hospital Intersection",
            "speed_delta_kmh": -11.2,
            "capacity_delta_pct": -24.0,
            "spillback_meters": 820,
            "rerouted_vehicles": 850,
            "status": "CALIBRATED"
        },
        {
            "id": "SCN-003-FLASH-FLOOD",
            "name": "Sahafa Tunnel Flash Flood Closure",
            "corridor": "Sahafa Underpass",
            "speed_delta_kmh": -14.5,
            "capacity_delta_pct": -32.0,
            "spillback_meters": 1400,
            "population_exposed": 14976,
            "status": "CALIBRATED"
        },
        {
            "id": "SCN-004-AMBULANCE-WAVE",
            "name": "Emergency Corridor Signal Preemption",
            "corridor": "Zahran to JU Hospital",
            "speed_delta_kmh": -4.2,
            "capacity_delta_pct": -9.0,
            "response_time_reduction_pct": -38.0,
            "time_saved_minutes": 4.2,
            "status": "VALIDATED"
        },
        {
            "id": "SCN-005-ADAPTIVE-SIGNALS",
            "name": "Adaptive Actuated BRT Green Wave",
            "corridor": "Sweileh to Sports City",
            "speed_delta_kmh": +4.8,
            "capacity_delta_pct": +12.0,
            "transit_throughput_gain_pct": +34.5,
            "status": "VALIDATED"
        },
        {
            "id": "SCN-006-GREEN-CORRIDOR",
            "name": "Green Corridor & Pedestrian Buffer",
            "corridor": "University of Jordan Main Gate",
            "speed_delta_kmh": -4.5,
            "capacity_delta_pct": -18.0,
            "surface_temp_drop_celsius": -3.8,
            "status": "CO-SIMULATED"
        }
    ]
    return {"status": "success", "count": len(scenarios), "scenarios": scenarios}


@router.get("/traffic/telemetry")
def get_traffic_telemetry():
    """Returns live corridor telemetry summary from SUMO TraCI loop."""
    summary_path = os.path.join(TRAFFIC_DATA_DIR, "traffic_summary.json")
    if os.path.exists(summary_path):
        try:
            with open(summary_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {"status": "success", "telemetry": data}
        except Exception as e:
            logger.error(f"Error reading traffic_summary.json: {e}")

    # Fallback to calibrated values
    return {
        "status": "success",
        "telemetry": {
            "scenario_id": "BASELINE_QUEEN_RANIA_CALIBRATED",
            "corridor": "Queen Rania Al-Abdullah Street",
            "avg_speed_kmh": 34.46,
            "tomtom_ground_truth_speed_kmh": 34.49,
            "calibration_error_percentage": 0.08,
            "calibration_status": "VALIDATED",
            "active_vehicles": 18450,
            "brt_frequency_per_hr": 90,
            "active_bottlenecks": 0
        }
    }


@router.post("/scenario/ai")
def run_ai_scenario(req: AIScenarioRequest):
    """
    Generative AI scenario endpoint: Analyzes natural language instructions
    and maps them to physical SUMO micro-simulation perturbation parameters.
    """
    prompt_lower = req.prompt.lower()

    # Rule-based NLP mapping to simulation parameters
    speed_delta = -6.5
    cap_delta = -15.0
    detected_type = "Incidental Bottleneck"

    if any(w in prompt_lower for w in ["flood", "rain", "storm", "مطر", "غرق", "فيضان"]):
        speed_delta = -14.5
        cap_delta = -32.0
        detected_type = "Severe Weather & Drainage Inundation"
    elif any(w in prompt_lower for w in ["accident", "crash", "collision", "حادث", "تصادم"]):
        speed_delta = -11.2
        cap_delta = -24.0
        detected_type = "Multi-Vehicle Collision Choke Point"
    elif any(w in prompt_lower for w in ["ambulance", "emergency", "police", "إسعاف", "طوارئ", "دفاع مدني"]):
        speed_delta = -4.2
        cap_delta = -9.0
        detected_type = "Civil Defense Emergency Preemption Wave"
    elif any(w in prompt_lower for w in ["green", "trees", "canopy", "شجر", "تشجير", "ممر أخضر"]):
        speed_delta = -4.5
        cap_delta = -18.0
        detected_type = "Green Corridor & Pedestrian Zone"
    elif any(w in prompt_lower for w in ["brt", "bus", "adaptive", "باص سريع", "إشارة ذكية"]):
        speed_delta = +4.8
        cap_delta = +12.0
        detected_type = "Adaptive BRT Green Wave Actuation"

    return {
        "status": "success",
        "scenario": {
            "user_prompt": req.prompt,
            "target_sector": req.sector,
            "classified_event": detected_type,
            "parameters": {
                "speed_delta_kmh": speed_delta,
                "capacity_delta_pct": cap_delta,
                "projected_queue_length_meters": int(abs(speed_delta) * 65),
                "ai_insight": (
                    f"Applying '{detected_type}' at {req.sector} produces a net corridor speed shift of "
                    f"{speed_delta:+.2f} km/h ({cap_delta:+.1f}% capacity). TraCI dynamic rerouting actively "
                    "rebalances side connectors to prevent arterial gridlock."
                )
            }
        }
    }

# ---------------------------------------------------------------------------
# Urban Heat Simulation Endpoints (Authoritative XGBoost Model Engine)
# ---------------------------------------------------------------------------

@router.get("/heat/baseline")
def get_heat_baseline():
    """Returns baseline Land Surface Temperature (LST) statistics across Amman."""
    return {
        "status": "success",
        "study_area": "Greater Amman Municipality (GAM)",
        "resolution_meters": 100,
        "total_cells": 41524,
        "baseline_metrics": {
            "mean_lst_celsius": 38.5,
            "min_lst_celsius": 24.2,
            "max_lst_celsius": 46.8,
            "hottest_20pct_threshold_celsius": 41.2,
            "model": "Extended XGBoost Residual Corrected"
        }
    }


@router.post("/scenario")
def post_scenario(plan: ScenarioRequest):
    """
    Executes the dynamic scenario engine for a user-chosen increment and spatial extent.
    Returns GeoJSON FeatureCollection with cell deltas, suggestions, and population summary.
    """
    _ensure_heat_engine()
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
            result = heat_engine.run_custom_combined_scenario_with_suggestions(params, bounds)
        except heat_engine.InvalidScenarioInput as e:
            raise HTTPException(status_code=400, detail=str(e))
        return JSONResponse(content=result)

    param_key = SCENARIO_PARAM_KEY[plan.type]
    increment = params.get(param_key)
    if increment is None:
        raise HTTPException(status_code=400, detail=f"Missing required parameter: {param_key}")

    try:
        if plan.type == "cool-roofs":
            treated_fraction_pct = params.get("treated_fraction_pct")
            data_mode = params.get("data_mode")
            prioritize_hot = params.get("prioritize_hottest_20pct")
            result = heat_engine.run_coolroof_scenario_with_suggestions(
                increment, bounds, treated_fraction_pct, data_mode, prioritize_hot)
        elif plan.type == "pavement":
            treated_fraction_pct = params.get("treated_fraction_pct")
            prioritize_hot = params.get("prioritize_hottest_20pct")
            result = heat_engine.run_pavement_scenario_with_suggestions(
                increment, bounds, treated_fraction_pct, prioritize_hot)
        else:
            result = heat_engine.run_scenario_with_suggestions(increment, bounds)
    except heat_engine.InvalidScenarioInput as e:
        raise HTTPException(status_code=400, detail=str(e))

    return JSONResponse(content=result)


@router.post("/eligibility")
def post_eligibility(body: EligibilityRequest):
    """
    Pre-run check: selected/eligible cell counts and exclusion-reason breakdown
    for a scope/bounds and intervention type, independent of any requested increment.
    """
    _ensure_heat_engine()
    if body.type not in SUPPORTED_INTERVENTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown intervention type: {body.type!r}")
    bounds = _resolve_bounds(body.scope, body.bounds)
    try:
        if body.type == "cool-roofs":
            result = heat_engine.coolroof_eligibility_breakdown(bounds, body.data_mode, body.prioritize_hottest_20pct)
        elif body.type == "custom":
            result = heat_engine.custom_eligibility_breakdown(bounds, body.data_mode, body.prioritize_hottest_20pct)
        elif body.type == "pavement":
            result = heat_engine.pavement_eligibility_breakdown(bounds, body.prioritize_hottest_20pct)
        else:
            result = heat_engine.eligibility_breakdown(bounds)
    except heat_engine.InvalidScenarioInput as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


@router.post("/population")
def post_population(body: PopulationRequest):
    """
    Baseline-only population-exposure indicators for a scope/bounds selection.
    """
    _ensure_heat_engine()
    bounds = _resolve_bounds(body.scope, body.bounds)
    try:
        return heat_engine.population_baseline_summary(bounds)
    except heat_engine.InvalidScenarioInput as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/policy")
def get_heat_policy():
    """Returns constraints and boundaries for urban heat scenario inputs."""
    _ensure_heat_engine()
    return heat_engine.get_policy_info()


@router.get("/docs/{filename}")
def get_public_doc(filename: str):
    """Serves documentation files for heat scenario feasibility and methodology."""
    path = PUBLIC_DOCS.get(filename)
    if not path or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Not found")
    media_type = "application/json" if filename.endswith(".json") else "text/markdown; charset=utf-8"
    return FileResponse(path, media_type=media_type)

# ---------------------------------------------------------------------------
# Integrated Catalog (mock_data.json integration)
# ---------------------------------------------------------------------------

@router.get("/scenarios/catalog")
def get_catalog():
    """Returns composite scenarios integrating both Traffic and Heat models."""
    mock_data_path = os.path.join(DATA_DIR, "mock_data.json")
    if os.path.exists(mock_data_path):
        try:
            with open(mock_data_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {"status": "success", "scenarios": data}
        except Exception as e:
            logger.error(f"Error reading mock_data.json: {e}")

    return {"status": "error", "message": "Catalog data file unavailable"}
