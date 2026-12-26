"""UrbanSense-AI — route a ParsedQuery to the EXISTING heat_retrieval.py functions.
No numbers are produced here; every value comes from heat_retrieval (which reads validated CSVs).
Returns a structured dict: {intent, status, data, map_action, image_ref, machine}."""
import sys, importlib.util
import config
import arabic_nlp as anlp
import intent_classifier          # the pluggable intent seam (rules today, MARBERTv2 later)
import image_resolver   # Phase 4 unified resolver (serves research + operational; on-demand flagged)
import caption_service   # Phase 7 deterministic evidence-grounded captioning (no model inference)
import scenario_service  # Phase 9: bridge to the EXISTING heat-website scenario engine

_HR = None
def hr():
    global _HR
    if _HR is None:
        # do not write a .pyc into the READ-ONLY Heat_Integration_2026 source directory
        prev = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec = importlib.util.spec_from_file_location("heat_retrieval", config.HEAT_RETRIEVAL_PY)
            _HR = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(_HR)
        finally:
            sys.dont_write_bytecode = prev
    return _HR

def verified_gam_name():
    areas = hr().verified_admin_areas()
    return areas[0] if areas else None

def _result(parsed, status, data=None, map_action=None, image_ref=None, machine=None):
    return {"intent": parsed.intent, "status": status, "data": data,
            "map_action": map_action, "image_ref": image_ref,
            "machine": machine if machine is not None else data,
            "parsed": parsed.to_dict()}

def handle(parsed: anlp.ParsedQuery) -> dict:
    H = hr(); I = parsed.intent

    if I == "CELL_LST":
        if parsed.cell_id is None:
            return _result(parsed, "CLARIFICATION_REQUIRED")
        r = H.get_lst_by_cell(parsed.cell_id)
        ma = {"action": "focus_cell", "cell_id": parsed.cell_id, "layer": "lst"} if r["status"] == "OK" else None
        return _result(parsed, r["status"], data=r, map_action=ma, machine=r)

    if I == "CELL_HPI":
        if parsed.cell_id is None:
            return _result(parsed, "CLARIFICATION_REQUIRED")
        r = H.get_hpi_by_cell(parsed.cell_id)
        ma = {"action": "focus_cell", "cell_id": parsed.cell_id, "layer": "hpi"} if r["status"] in ("OK", "NO_DATA") else None
        return _result(parsed, r["status"], data=r, map_action=ma, machine=r)

    if I == "TOP_HOT_CELLS":
        r = H.top_lst_cells(parsed.n or 10)
        if config.RESOLVER_ENABLED:   # reflect operational-image availability in the ranking flag
            for c in r.get("cells", []):
                if not c.get("image_available") and image_resolver.has_image(c["cell_id"]):
                    c["image_available"] = True
        image_ref = None
        if parsed.want_image and r.get("status") == "OK" and r.get("cells"):
            # "hottest area — show its image + description": attach the single hottest cell's image + caption
            tcid = int(r["cells"][0]["cell_id"])
            r["focus_image_cell"] = tcid
            r["caption"] = caption_service.caption_for_cell(tcid)
            img = image_resolver.resolve(tcid)
            r["image"] = img
            image_ref = img if img.get("status") == "OK" else None
            ma = {"action": "focus_cell", "layer": "lst", "cell_id": tcid}
            return _result(parsed, r["status"], data=r, map_action=ma, image_ref=image_ref, machine=r)
        ma = {"action": "show_cells", "layer": "lst", "cell_ids": [c["cell_id"] for c in r["cells"]]}
        return _result(parsed, r["status"], data=r, map_action=ma, machine=r)

    if I == "TOP_HPI_CELLS":
        r = H.hpi_ranking(parsed.n or 10)
        ma = {"action": "show_cells", "layer": "hpi", "cell_ids": [c["cell_id"] for c in r["cells"]]}
        return _result(parsed, r["status"], data=r, map_action=ma, machine=r)

    if I == "AREA_LST":
        name = verified_gam_name()
        r = H.lst_by_area(name) if name else {"status": "NOT_SUPPORTED", "reason": "no verified area"}
        ma = {"action": "show_layer", "layer": "lst"} if r["status"] == "OK" else None
        return _result(parsed, r["status"], data=r, map_action=ma, machine=r)

    if I == "AREA_COMPARISON":
        two = anlp._find_two_areas(parsed.normalized)
        if len(two) < 2:
            r = {"status": "NOT_SUPPORTED",
                 "reason": "need two areas; verified neighbourhood boundaries are unavailable",
                 "verified_admin_areas": H.verified_admin_areas()}
            return _result(parsed, "NOT_SUPPORTED", data=r, machine=r)
        a, b = two[0][1], two[1][1]            # surface names as written
        r = H.compare_areas(a, b)              # non-verified names -> NOT_SUPPORTED (no fabrication)
        return _result(parsed, r["status"], data=r, machine=r)

    if I == "SATELLITE_IMAGE_LOOKUP":
        if parsed.cell_id is None:
            return _result(parsed, "CLARIFICATION_REQUIRED")
        # unified resolver: research (500) first, then operational (185), then on-demand (flagged off)
        r = dict(image_resolver.resolve(parsed.cell_id))
        if parsed.want_description:     # also describe what is in the image (grounded caption)
            r["caption"] = caption_service.caption_for_cell(parsed.cell_id)
        img = r if r.get("status") == "OK" else None
        return _result(parsed, r.get("status", "NO_DATA"), data=r, image_ref=img, machine=r)

    if I == "LANDCOVER_DESCRIBE":
        if parsed.cell_id is None:
            return _result(parsed, "CLARIFICATION_REQUIRED",
                           data={"status": "CLARIFICATION_REQUIRED", "notes": parsed.notes})
        cap = caption_service.caption_for_cell(parsed.cell_id)
        lst = H.get_lst_by_cell(parsed.cell_id)
        img = image_resolver.resolve(parsed.cell_id)
        data = {"status": cap.get("status", "NO_EVIDENCE"), "cell_id": parsed.cell_id,
                "caption": cap, "lst": (lst if lst.get("status") == "OK" else None),
                "image": (img if img.get("status") == "OK" else None)}
        ma = {"action": "focus_cell", "layer": "lst", "cell_id": parsed.cell_id}
        image_ref = img if img.get("status") == "OK" else None
        # OK as long as we could say SOMETHING grounded (full or spectral-only); else surface NO_EVIDENCE
        st = "OK" if cap.get("status") in ("OK", "SPECTRAL_ONLY") else cap.get("status", "NO_EVIDENCE")
        return _result(parsed, st, data=data, map_action=ma, image_ref=image_ref, machine=data)

    if I == "SCENARIO_RUN":
        # Phase 9. Every number below is produced by the existing scenario engine; this branch only
        # decides WHICH supported scenario to ask it for, and never fills in a level the user did
        # not state (the engine requires each one explicitly).
        st_info = scenario_service.status()
        if not st_info.get("available"):
            data = {"status": "UNAVAILABLE", "reason": st_info.get("reason"),
                    "missing_component": st_info.get("reason"),
                    "scenario_type": parsed.scenario_type}
            return _result(parsed, "UNAVAILABLE", data=data, machine=data)

        pol = scenario_service.policy() or {}
        if parsed.scenario_missing:
            data = {"status": "CLARIFICATION_REQUIRED", "scenario_type": parsed.scenario_type,
                    "missing": list(parsed.scenario_missing),
                    "supported_interventions": st_info.get("supported_interventions"),
                    "reference_tested_pp": pol.get("reference_tested_pp"),
                    "max_increment_pp": pol.get("max_increment_pp"),
                    "exploratory": (parsed.scenario_type == "pavement"),
                    "note": "the engine requires an explicit level for every intervention; "
                            "no default is assumed"}
            return _result(parsed, "CLARIFICATION_REQUIRED", data=data, machine=data)

        r = scenario_service.run({"type": parsed.scenario_type,
                                  "parameters": parsed.scenario_params or {}, "scope": "all"})
        if r.get("status") != "OK":
            return _result(parsed, r.get("status", "UNAVAILABLE"), data=r, machine=r)

        # three-way LST comparison for the single most-cooled cell: observed (heat_retrieval),
        # predicted baseline (engine BC) and simulated scenario (engine lst_after)
        top = (r.get("top_cooling_cells") or [None])[0]
        if top:
            obs = H.get_lst_by_cell(int(top["cell_id"]))
            r["focus_cell_comparison"] = {
                "cell_id": int(top["cell_id"]),
                "observed_lst_c": (obs.get("observed_lst_c") if obs.get("status") == "OK" else None),
                "predicted_baseline_lst_c": top["predicted_baseline_lst_c"],
                "simulated_scenario_lst_c": top["simulated_scenario_lst_c"],
                "delta_lst_c": top["delta_lst_c"],
                "note": "the scenario delta is simulated minus PREDICTED BASELINE; the observed "
                        "value is shown for context and is never the reference for a model delta",
            }
        # level-vs-level comparison (e.g. G1 +3 pp vs G2 +6 pp): the engine already evaluates
        # alternative increments through the SAME run and the SAME selection, so the comparison
        # reuses those numbers instead of recomputing anything here.
        cmp_pp = parsed.scenario_compare_pp
        if cmp_pp is not None:
            alt = next((a for a in (r.get("alternatives") or [])
                        if abs(float(a.get("requested_increment_pp", -1)) - float(cmp_pp)) < 1e-9), None)
            if alt is None:
                alt_run = scenario_service.run({"type": parsed.scenario_type,
                                                "parameters": {"tree_increase_pp": cmp_pp},
                                                "scope": "all"})
                alt = alt_run.get("scenario_meta") if alt_run.get("status") == "OK" else None
            if alt:
                base_m = r.get("scenario_meta") or {}
                r["level_comparison"] = {
                    "a": {"increment_pp": base_m.get("requested_increment_pp"),
                          "mean_delta_lst_c_modified_cells": base_m.get("mean_delta_lst_c_modified_cells"),
                          "mean_delta_lst_c_selected_extent": base_m.get("mean_delta_lst_c_selected_extent"),
                          "n_modified_cells": base_m.get("n_modified_cells"),
                          "n_capacity_limited_cells": base_m.get("n_capacity_limited_cells"),
                          "n_warming_modified": base_m.get("n_warming_modified"),
                          "policy_tier": base_m.get("policy_tier")},
                    "b": {"increment_pp": alt.get("requested_increment_pp"),
                          "mean_delta_lst_c_modified_cells": alt.get("mean_delta_lst_c_modified_cells"),
                          "mean_delta_lst_c_selected_extent": alt.get("mean_delta_lst_c_selected_extent"),
                          "n_modified_cells": alt.get("n_modified_cells"),
                          "n_capacity_limited_cells": alt.get("n_capacity_limited_cells"),
                          "n_warming_modified": alt.get("n_warming_modified"),
                          "policy_tier": alt.get("policy_tier")},
                    "source": "engine alternatives block (same run, same selection)",
                }

        cells = [int(c["cell_id"]) for c in (r.get("top_cooling_cells") or [])]
        ma = {"action": "show_cells", "layer": "lst", "cell_ids": cells} if cells else None
        return _result(parsed, "OK", data=r, map_action=ma, machine=r)

    if I == "CELL_OVERVIEW":
        # a bare cell id. Validate it against the real grid before answering anything.
        if parsed.cell_id is None:
            return _result(parsed, "CLARIFICATION_REQUIRED",
                           data={"status": "CLARIFICATION_REQUIRED"})
        lst = H.get_lst_by_cell(parsed.cell_id)
        # a number that is not in the grid comes back as NO_DATA with that reason: it is NOT a
        # cell, and must not be answered with a confident-looking empty overview.
        not_a_cell = (lst.get("status") != "OK"
                      and "not in grid" in str(lst.get("reason", "")).lower())
        if not_a_cell or lst.get("status") not in ("OK", "NO_DATA"):
            return _result(parsed, "INVALID_CELL",
                           data={"status": "INVALID_CELL", "cell_id": parsed.cell_id,
                                 "reason": lst.get("status"),
                                 "note": "this number is not a cell in the study grid"})
        hpi = H.get_hpi_by_cell(parsed.cell_id)
        img = image_resolver.resolve(parsed.cell_id)
        data = {"status": "OK", "cell_id": parsed.cell_id, "lst": lst, "hpi": hpi,
                "image_available": img.get("status") == "OK",
                "offered": ["lst", "hpi", "image", "landcover"]}
        ma = {"action": "focus_cell", "layer": "lst", "cell_id": parsed.cell_id}
        return _result(parsed, "OK", data=data, map_action=ma)

    if I == "MAP_REQUEST":
        layer = parsed.map_layer or "lst"
        ma = {"action": "show_layer", "layer": layer}
        return _result(parsed, "OK", data={"status": "OK", "layer": layer}, map_action=ma,
                       machine={"status": "OK", "layer": layer})

    if I == "UNSUPPORTED_NEIGHBORHOOD":
        # route through the real function so the refusal is data-grounded, not hand-written
        r = H.lst_by_area(parsed.area_surface or "")
        return _result(parsed, "NOT_SUPPORTED", data=r, machine=r)
    if I == "OUT_OF_SCOPE":
        import transport_adapter as TA
        from complaints_store import detect_category
        raw_q = getattr(parsed, "raw", "") or getattr(parsed, "text", "") or ""
        if detect_category(raw_q) or any(w in raw_q for w in("شكوى", "شكاوى", "بلاغ", "بلاغات", "حفر", "كسور")):
            return _result(parsed, "COMPLAINTS_UNAVAILABLE", data=TA.complaints_status(raw_q))
        return _result(parsed, "OUT_OF_SCOPE",
                       data={"status": "OUT_OF_SCOPE", "reason": parsed.metric or "out of scope"})

    # Phase 11B: questions the cell-level engine cannot answer because they are about a PLACE.# Only these intents may be taken over, and never when the user named a cell id, so every
# existing answer is reached exactly as before.
_GEO_OPEN = ("UNSUPPORTED_NEIGHBORHOOD", "AREA_COMPARISON", "AREA_LST",
             "CLARIFICATION_REQUIRED", "OUT_OF_SCOPE", "TOP_HOT_CELLS", "TOP_HPI_CELLS",
             "SATELLITE_IMAGE_LOOKUP", "LANDCOVER_DESCRIBE",
             # Phase 12 TASK 6. A scenario that NAMES a verified place is a different
             # question from the citywide one: "لو زدنا التشجير بصويلح" was coming back
             # with the identical all-of-Amman answer it gave for ماركا, which is the
             # "do not present operation A as if it were about this area" failure.
             # geo_router only takes it over when a verified polygon is actually named;
             # otherwise it returns None and the citywide answer is reached as before.
             "SCENARIO_RUN")


def answer(text: str) -> dict:
    """Full pipeline: Arabic text -> classified+parsed -> routed structured result."""
    parsed = intent_classifier.classify(text)
    if config.GEO_ENABLED:
        try:
            import frame_router               # Phase 13: the whole frame of the question first
            f = frame_router.answer(text)
        except Exception:
            f = None
        if f is not None:
            return f
    if config.GEO_ENABLED and parsed.cell_id is None and parsed.intent in _GEO_OPEN:
        try:
            import geo_router
            g = geo_router.maybe_answer(text, parsed)
        except Exception:
            g = None                      # geography must never take the assistant down
        if g is not None:
            return g
    return handle(parsed)
