# -*- coding: utf-8 -*-
"""UrbanSense-AI - Phase 9: bridge to the EXISTING Amman-Heat-Website scenario engine.

Nothing is recalculated here. Every number comes from `backend/engine.py` of the heat-website
project (XGBoost what-if model + its own validated baseline dataset), reached through the SAME
entry points its FastAPI app calls, with the SAME parameter contract:

    trees       -> engine.run_scenario_with_suggestions(tree_increase_pp, bounds)
    cool-roofs  -> engine.run_coolroof_scenario_with_suggestions(roof_reflectance_pp, bounds,
                                                                 treated_fraction_pct, data_mode,
                                                                 prioritize_hot)
    pavement    -> engine.run_pavement_scenario_with_suggestions(...)        [EXPLORATORY]
    custom      -> engine.run_custom_combined_scenario_with_suggestions(params, bounds)

Three LST concepts are kept strictly apart and never averaged together:
  * observed_lst_c            - measured (Landsat summer composite), what actually was.
  * baseline_corrected_lst_c  - the model's PREDICTED baseline for the same cell (bias-corrected).
  * lst_after                 - the SIMULATED scenario value = predicted baseline + model delta.
A scenario delta is a difference between the last two; it is never compared against the observed
value, because the model's own baseline is the only consistent reference for its deltas.

Feasibility is preserved, not re-implemented: validation, eligibility, capacity limiting, support
classes and policy tiers all come from the engine. Invalid or unsupported input raises
engine.InvalidScenarioInput, which is surfaced verbatim - this module never clamps a value into
range, never supplies a missing required parameter, and never invents a result.

Read-only: the heat-website project is imported, never written to (bytecode writing is disabled
for the import so no .pyc lands in that tree).
"""
import os
import sys
import threading
import importlib.util
from collections import OrderedDict

import config

_LOCK = threading.Lock()
_MOD = {"engine": None, "contract": None, "error": None}
_CACHE = OrderedDict()          # (type, frozen params) -> compact result
_CACHE_MAX = 8
# Phase 10: per-cell scenario values for the LAST couple of runs, so a follow-up about one
# cell is answered from the engine's own output for THAT cell instead of a citywide average.
_CELLS = OrderedDict()          # same key -> {cell_id: (baseline, after, delta, support)}
_CELLS_MAX = 2

# The three LST concepts, named once so every caller uses the same vocabulary.
LST_KINDS = {
    "observed": "observed_lst_c",
    "predicted_baseline": "baseline_corrected_lst_c",
    "simulated_scenario": "lst_after",
}


# --------------------------------------------------------------------------- import the engine
def _load_module(name, path):
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True                  # never write .pyc into the heat-website tree
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev


class _ManyCores:
    """The engine's own nearest-neighbour tree, searched on several cores. Each point is looked up
    independently, so the distances are the same numbers; only the waiting time changes."""

    def __init__(self, tree):
        self._tree = tree

    def query(self, x, k):
        return self._tree.query(x, k=k, workers=max(1, min(6, (os.cpu_count() or 2) // 2)))


def _faster_support(eng):
    """Phase 13: 5 of the 7 seconds of a cool-roof run were this one search. engine.py is not
    edited: its own function still does the work, on a tree that uses more than one core."""
    own = eng.knn_mean_excl_self
    eng.knn_mean_excl_self = lambda tree, ref_idx, Zq, q_idx, k: own(_ManyCores(tree), ref_idx, Zq, q_idx, k)


def _engine():
    """Import the heat-website engine once. Returns (engine, contract) or (None, None); the exact
    missing component is recorded in _MOD['error'] rather than raised at the caller."""
    if _MOD["engine"] is not None:
        return _MOD["engine"], _MOD["contract"]
    with _LOCK:
        if _MOD["engine"] is not None:
            return _MOD["engine"], _MOD["contract"]
        bdir = config.HEAT_SITE_BACKEND
        eng_path, api_path = os.path.join(bdir, "engine.py"), os.path.join(bdir, "app.py")
        for label, p in (("engine.py", eng_path), ("app.py", api_path)):
            if not os.path.exists(p):
                _MOD["error"] = f"missing component: {label} not found at {p}"
                return None, None
        if bdir not in sys.path:
            sys.path.insert(0, bdir)                # engine.py imports its own siblings
        try:
            eng = _load_module("heat_engine", eng_path)
            _faster_support(eng)
        except Exception as e:
            _MOD["error"] = f"missing component: could not import engine.py ({type(e).__name__}: {e})"
            return None, None
        try:
            # the parameter contract (allowed params per type, which engine entry point to call)
            # is reused from the heat-website API module so the two cannot drift apart
            contract = _load_module("heat_scenario_api", api_path)
        except Exception as e:
            _MOD["error"] = f"missing component: could not import app.py parameter contract ({e})"
            return None, None
        _MOD.update(engine=eng, contract=contract, error=None)
        return eng, contract


def status():
    """Is scenario execution available, and if not, WHICH component is missing."""
    if not getattr(config, "SCENARIO_ENABLED", False):
        return {"enabled": False, "available": False,
                "reason": "disabled (URBANSENSE_SCENARIO_ENABLED=0)"}
    eng, contract = _engine()
    if eng is None:
        return {"enabled": True, "available": False, "reason": _MOD["error"],
                "engine_dir": config.HEAT_SITE_BACKEND}
    try:
        eng.load_state()
    except Exception as e:
        return {"enabled": True, "available": False,
                "reason": f"missing component: engine.load_state() failed ({type(e).__name__}: {e})",
                "engine_dir": config.HEAT_SITE_BACKEND}
    pol = eng.get_policy_info()
    return {"enabled": True, "available": True, "reason": None,
            "engine_dir": config.HEAT_SITE_BACKEND,
            "model_version": pol.get("model_version"),
            "supported_interventions": sorted(contract.SUPPORTED_INTERVENTIONS),
            "exploratory_interventions": ["pavement"],
            "reference_tested_pp": pol.get("reference_tested_pp"),
            "max_increment_pp": pol.get("max_increment_pp")}


def policy():
    """The engine's own policy/feasibility block (caps, tested references, disclaimers)."""
    eng, _ = _engine()
    if eng is None:
        return None
    try:
        return eng.get_policy_info()
    except Exception:
        return None


# --------------------------------------------------------------------------- baselines per cell
def predicted_baseline(cell_id):
    """The model's PREDICTED baseline LST for one cell (bias-corrected), from the engine state.

    Deliberately does NOT return the observed value: observed LST is the assistant's own
    heat_retrieval figure, and the caller joins the two so the three concepts stay traceable to
    their own sources. Returns None when the engine is unavailable or the cell is not in the grid.
    """
    eng, _ = _engine()
    if eng is None:
        return None
    try:
        st = eng.load_state()
        import numpy as np
        # the engine state stores cell_id as an object array of STRINGS; compare as text so an
        # int lookup cannot silently miss every row
        ids = np.asarray(st["cell_id"]).astype(str)
        hit = np.where(ids == str(int(cell_id)))[0]
        if not len(hit):
            return None
        return {"cell_id": int(cell_id),
                "predicted_baseline_lst_c": round(float(st["BC"][int(hit[0])]), 3),
                "source": "engine state BC (baseline_corrected_lst_c)"}
    except Exception:
        return None


def scenario_value_for_cell(result, cell_id):
    """Pull one cell's simulated scenario value out of a run() summary (top cooling cells only)."""
    for c in (result or {}).get("top_cooling_cells", []):
        if int(c["cell_id"]) == int(cell_id):
            return c
    return None


# --------------------------------------------------------------------------- run a scenario
def _summarise(eng, result, spec, top_n=10):
    """Compact the engine's 41,524-feature GeoJSON into what a chat answer needs.
    Per-cell values are read from the engine's own features; nothing is recomputed."""
    meta = dict(result.get("scenario_meta") or {})
    feats = result.get("features") or []
    st = eng.load_state()
    import numpy as np
    bc_by_id = dict(zip([int(c) for c in st["cell_id"]], [float(v) for v in st["BC"]]))

    modified = []
    for f in feats:
        p = f.get("properties") or {}
        if not p.get("modified"):
            continue
        cid = int(p["cell_id"])
        after = float(p["lst_after"])
        before = bc_by_id.get(cid)
        if before is None:
            continue
        modified.append((cid, before, after, after - before, p.get("support_class")))

    modified.sort(key=lambda r: r[3])              # most cooling (most negative) first
    top = [{"cell_id": c, "predicted_baseline_lst_c": round(b, 3),
            "simulated_scenario_lst_c": round(a, 3), "delta_lst_c": round(d, 3),
            "support_class": s} for c, b, a, d, s in modified[:top_n]]
    warming = [r for r in modified if r[3] > 0]

    return {
        "status": "OK",
        "spec": spec,
        "scenario_meta": meta,
        "n_modified_cells": len(modified),
        "top_cooling_cells": top,
        "n_warming_cells": len(warming),
        "example_warming_cells": [{"cell_id": c, "delta_lst_c": round(d, 3)}
                                  for c, _b, _a, d, _s in sorted(warming, key=lambda r: -r[3])[:3]],
        "recommendations": (result.get("suggestions") or {}).get("recommendations", []),
        "alternatives": (result.get("suggestions") or {}).get("alternatives", []),
        "population_summary": result.get("population_summary"),
        "lst_semantics": {
            "observed_lst_c": "measured Landsat summer composite (what was actually recorded)",
            "predicted_baseline_lst_c": "the model's predicted baseline for the same cell "
                                        "(bias-corrected) - the reference a scenario delta is measured from",
            "simulated_scenario_lst_c": "predicted baseline + the model's simulated response to the "
                                        "requested intervention",
            "rule": "a scenario delta is simulated minus predicted baseline, never minus observed",
        },
        "provenance": {
            "engine": "Amman-Heat-Website backend/engine.py (XGBoost empirical what-if)",
            "model_version": meta.get("model_version"),
            "intervention": meta.get("intervention"),
            "policy_tier": meta.get("policy_tier"),
            "exploratory": bool(spec.get("type") == "pavement"),
            "scope": "citywide (all 41,524 cells)" if spec.get("scope") in (None, "all") else spec.get("scope"),
            "computed_by": "existing scenario engine, reused unchanged",
            "human_verified": False,
        },
        "disclaimer": meta.get("disclaimer"),
        "policy_message": meta.get("policy_message"),
    }


def _key(stype, params, scope):
    return (stype, tuple(sorted((k, repr(v)) for k, v in params.items())), scope)


_FULL, _FULL_MAX = OrderedDict(), 4


def cell_map_full(spec):
    """Phase 12 TASK 6. Per-cell engine output for EVERY cell the run reports, not only
    the modified ones: a spatial summary has to count eligible-but-unchanged and
    capacity-limited area too, and it cannot do that from the modified set alone.

    {cell_id: {eligible, modified, capacity_limited, predicted_baseline_lst_c,
               simulated_scenario_lst_c, delta_lst_c, support_class}}
    Read from the engine's own features; nothing is recomputed here.
    """
    stype = str(spec.get("type") or "").strip()
    params = dict(spec.get("parameters") or {})
    key = _key(stype, params, "all")
    if key in _FULL:
        _FULL.move_to_end(key)
        return _FULL[key]
    r = run(dict(spec, scope="all"))
    if r.get("status") != "OK":
        return None
    out = _FULL.get(key)
    if out is not None:
        return out
    # Phase 12B. The two caches have different sizes, so the per-cell map can be
    # evicted while the summary is still held - and then run() answers from the
    # summary cache without rebuilding the per-cell map, which used to surface as
    # "the engine run produced no per-cell output" on a long-running server.
    # Drop the summary entry and run the engine once more, for real.
    _CACHE.pop(key, None)
    r = run(dict(spec, scope="all"))
    if r.get("status") != "OK":
        return None
    return _FULL.get(key)


def _OBSERVED():
    """{cell_id: observed_lst_c} - the Landsat composite, read once.

    Phase 12B TASK 4: the before/after view needs all three temperatures, and
    the engine's own output carries only two of them (its predicted baseline and
    its simulated value). The observed one is a measurement and comes from the
    integrated dataset, never from the model.
    """
    if _OBS.get("map") is None:
        import csv as _csv
        m = {}
        try:
            with open(config.INTEGRATED_CSV, encoding="utf-8-sig") as f:
                for r in _csv.DictReader(f):
                    v = (r.get("observed_lst_c") or "").strip()
                    if v:
                        try:
                            m[int(r["cell_id"])] = float(v)
                        except Exception:
                            pass
        except Exception:
            m = {}
        _OBS["map"] = m
    return _OBS["map"]


_OBS = {"map": None}


# which request parameter each intervention's achieved intensity is compared against, and
# which engine field reports what was actually applied to a cell
_REQ_KEY = {"trees": "tree_increase_pp", "cool-roofs": "roof_reflectance_pp",
            "pavement": "pavement_reflectance_pp"}


def _f(v):
    """float, or None. Never `v or default`: 0.0 is a real value here."""
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _build_full_map(eng, result, spec=None):
    """{cell_id: record} for every cell the run reports.

    Phase 13 TASK 4 corrections, none of which changes an engine number:
      * a MODIFIED cell whose simulated value is missing stays missing (None). It used to be
        given its own baseline, i.e. reported as "no change" - an invented result. A cell the
        engine reports as NOT modified does equal its baseline; that is the engine's own
        output (it writes lst_after = baseline there), not a fallback.
      * the capacity limit was looked for in a field the engine does not emit
        (delta_tree_pp_requested), so it was always 0 for greening. The request is known
        from the spec; the achieved value is the engine's own per-cell field.
      * combined scenarios report eligibility as `eligible_union`.
    """
    st = eng.load_state()
    bc = dict(zip([int(c) for c in st["cell_id"]], [float(v) for v in st["BC"]]))
    obs = _OBSERVED()
    params = (spec or {}).get("parameters") or {}
    stype = (spec or {}).get("type")
    req = _f(params.get(_REQ_KEY.get(stype, "")))
    out = {}
    for f in result.get("features") or []:
        p = f.get("properties") or {}
        cid = p.get("cell_id")
        if cid is None:
            continue
        cid = int(cid)
        base = _f(bc.get(cid))
        mod = bool(p.get("modified"))
        after = _f(p.get("lst_after"))
        if after is None and not mod:
            after = base
        act = _f(p.get("applied_increment_pp"))
        if act is None:
            act = _f(p.get("delta_tree_pp_actual"))
        cap = bool(p.get("capacity_limited") or p.get("cap_limited"))
        if stype == "custom" and mod:
            rt, rr = _f(params.get("tree_increase_pp")), _f(params.get("roof_reflectance_pp"))
            at, ar = _f(p.get("delta_tree_pp_actual")), _f(p.get("applied_reflectance_pp_actual"))
            cap = bool((p.get("modified_tree") and rt and at is not None and at < rt - 1e-6)
                       or (p.get("modified_roof") and rr and ar is not None and ar < rr - 1e-6))
        elif not cap and mod and req is not None and act is not None:
            cap = act < req - 1e-6
        el = p.get("eligible")
        if el is None:
            el = p.get("eligible_union")
        out[cid] = {
            "eligible": bool(mod if el is None else el),
            "modified": mod,
            "capacity_limited": cap,
            "observed_lst_c": obs.get(cid),
            "predicted_baseline_lst_c": base,
            "simulated_scenario_lst_c": after,
            "delta_lst_c": (after - base) if (after is not None and base is not None) else None,
            "support_class": p.get("support_class"),
            "applied_pp": (act if mod else 0.0),
            "requested_pp": req,
        }
    return out


def _build_cell_map(eng, result):
    """{cell_id: (predicted_baseline, simulated, delta, support_class)} for MODIFIED cells.
    Read straight from the engine's own features; nothing is recomputed."""
    st = eng.load_state()
    bc_by_id = dict(zip([int(c) for c in st["cell_id"]], [float(v) for v in st["BC"]]))
    out = {}
    for f in result.get("features") or []:
        p = f.get("properties") or {}
        if not p.get("modified"):
            continue
        cid = int(p["cell_id"])
        before = bc_by_id.get(cid)
        if before is None:
            continue
        after = float(p["lst_after"])
        out[cid] = (round(before, 3), round(after, 3), round(after - before, 3),
                    p.get("support_class"))
    return out


def cell_detail(spec, cell_id):
    """One cell's own result for a scenario this session ran.

    Returns {modified: bool, predicted_baseline_lst_c, simulated_scenario_lst_c, delta_lst_c,
    support_class} or None if the scenario cannot be run. A cell the engine did not modify is
    reported as unmodified with its baseline - a citywide mean is never passed off as its value.
    """
    stype = str(spec.get("type") or "").strip()
    params = dict(spec.get("parameters") or {})
    scope = spec.get("scope") or "all"
    key = _key(stype, params, scope)
    if key not in _CELLS:
        _CACHE.pop(key, None)               # force a real run so the per-cell map is rebuilt
        r = run(spec)
        if r.get("status") != "OK":
            return None
    cmap = _CELLS.get(key)
    if cmap is None:
        return None
    cid = int(cell_id)
    if cid in cmap:
        b, a, d, sup = cmap[cid]
        return {"cell_id": cid, "modified": True, "predicted_baseline_lst_c": b,
                "simulated_scenario_lst_c": a, "delta_lst_c": d, "support_class": sup,
                "scope_note": "value for this cell, from the engine's own per-cell output"}
    pb = predicted_baseline(cid)
    return {"cell_id": cid, "modified": False,
            "predicted_baseline_lst_c": (pb or {}).get("predicted_baseline_lst_c"),
            "simulated_scenario_lst_c": (pb or {}).get("predicted_baseline_lst_c"),
            "delta_lst_c": 0.0, "support_class": None,
            "scope_note": "the engine did not modify this cell in this scenario"}


def run(spec):
    """Run a scenario through the existing engine. `spec` = {type, parameters, scope}.

    status: OK | DISABLED | UNAVAILABLE | INVALID_INPUT | UNSUPPORTED_INTERVENTION
    Never fabricates: a rejected parameter is returned with the engine's own message.
    """
    if not getattr(config, "SCENARIO_ENABLED", False):
        return {"status": "DISABLED", "reason": "scenario execution disabled (URBANSENSE_SCENARIO_ENABLED=0)"}
    eng, contract = _engine()
    if eng is None:
        return {"status": "UNAVAILABLE", "reason": _MOD["error"]}

    stype = str(spec.get("type") or "").strip()
    params = dict(spec.get("parameters") or {})
    scope = spec.get("scope") or "all"
    if scope not in (None, "all"):
        return {"status": "INVALID_INPUT",
                "reason": "only citywide scope is available from the assistant "
                          "(no verified sub-area boundaries in this project)"}
    if stype not in contract.SUPPORTED_INTERVENTIONS:
        return {"status": "UNSUPPORTED_INTERVENTION", "requested": stype,
                "supported": sorted(contract.SUPPORTED_INTERVENTIONS),
                "reason": f"intervention {stype!r} is not connected to a model"}
    # the heat-website API's own unknown-parameter check, reused verbatim
    try:
        contract._reject_unknown_params(stype, params)
    except Exception as e:
        return {"status": "INVALID_INPUT", "reason": getattr(e, "detail", str(e))}

    key = _key(stype, params, scope)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        out = dict(_CACHE[key]); out["cached"] = True
        return out

    try:
        eng.load_state()
    except Exception as e:
        return {"status": "UNAVAILABLE",
                "reason": f"missing component: engine.load_state() failed ({type(e).__name__}: {e})"}

    try:
        if stype == "custom":
            result = eng.run_custom_combined_scenario_with_suggestions(params, None)
        elif stype == "cool-roofs":
            result = eng.run_coolroof_scenario_with_suggestions(
                params.get("roof_reflectance_pp"), None, params.get("treated_fraction_pct"),
                params.get("data_mode"), params.get("prioritize_hottest_20pct"))
        elif stype == "pavement":
            result = eng.run_pavement_scenario_with_suggestions(
                params.get("pavement_reflectance_pp"), None, params.get("treated_fraction_pct"),
                params.get("prioritize_hottest_20pct"))
        else:
            result = eng.run_scenario_with_suggestions(params.get("tree_increase_pp"), None)
    except eng.InvalidScenarioInput as e:
        # the engine's own feasibility/validation refusal, passed through unchanged
        return {"status": "INVALID_INPUT", "reason": str(e), "type": stype, "parameters": params}
    except Exception as e:
        return {"status": "UNAVAILABLE", "reason": f"scenario run failed ({type(e).__name__}: {e})"}

    out = _summarise(eng, result, {"type": stype, "parameters": params, "scope": scope})
    _CELLS[key] = _build_cell_map(eng, result)
    _FULL[key] = _build_full_map(eng, result, {"type": stype, "parameters": params})
    while len(_FULL) > _FULL_MAX:
        _FULL.popitem(last=False)
    while len(_CELLS) > _CELLS_MAX:
        _CELLS.popitem(last=False)
    _CACHE[key] = out
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    o = dict(out); o["cached"] = False
    return o
