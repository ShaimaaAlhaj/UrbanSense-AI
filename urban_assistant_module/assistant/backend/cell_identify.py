# -*- coding: utf-8 -*-
"""Phase 12 TASK 2 - one place-readable card for one grid cell.

Everything a click on the map should say, pulled from the services that own each number.
Nothing here recomputes science: heat comes from the heat retrieval, land cover from the
Dynamic World evidence, geography from the verified-polygon mapping, imagery from the
image resolver. Missing stays missing; nothing becomes a zero.

The membership wording matters and is not cosmetic. Three different situations are told
apart in words, because they are three different claims:
  verified_boundary  - the cell really does intersect that place's own polygon
  near_named_place   - no polygon; the nearest gazetteer point, with its distance stated
  no_reference       - nothing close enough to name honestly
"""
import math

import config
import geo_service as G
import evidence_service
import image_resolver

NEAR_LIMIT_M = 1500.0


def _near_place(lon, lat):
    """Nearest gazetteer POINT, with the distance. Never a membership claim."""
    best, bd = None, 1e18
    for g in G._gazetteer():
        if g.get("lon") is None or g.get("lat") is None:
            continue
        dx = (g["lon"] - lon) * 111320.0 * math.cos(math.radians(lat))
        dy = (g["lat"] - lat) * 110540.0
        d = dx * dx + dy * dy
        if d < bd:
            bd, best = d, g
    if best is None:
        return None
    dist = math.sqrt(bd)
    if dist > NEAR_LIMIT_M:
        return None
    return {"name_ar": best["name_ar"], "kind": best["kind"],
            "distance_m": int(round(dist))}


def _landcover(cid):
    try:
        ev = evidence_service.get_evidence(cid) or {}
    except Exception:
        return None
    dw = ev.get("dynamic_world") or {}
    if not dw:
        return None
    out = {"source": dw.get("source"),
           "period": ev.get("acquisition_period"),
           "coverage_fraction": dw.get("coverage_fraction"),
           "confidence_mean": dw.get("topprob_mean"),
           "low_confidence_fraction": dw.get("lowconf_fraction"),
           "fractions": {}}
    for k, v in dw.items():
        if k.startswith("frac_") and v is not None:
            out["fractions"][k[5:]] = round(float(v), 4)
    # the two the card asks for by name, kept explicit so a caller cannot mistake them
    out["vegetation_fraction"] = round(sum(out["fractions"].get(k, 0.0) for k in
                                           ("trees", "grass", "crops", "shrub_and_scrub",
                                            "flooded_vegetation")), 4)
    out["tree_fraction"] = out["fractions"].get("trees")
    out["built_fraction"] = out["fractions"].get("built")
    sp = ev.get("spectral") or {}
    out["ndvi"] = sp.get("ndvi")
    out["ndbi"] = sp.get("ndbi")
    out["evidence_status"] = ev.get("evidence_status")
    return out


def _own_cell(cid):
    """The 100 m cell itself, from the predictor table the heat model uses. The Dynamic World
    fractions in _landcover() describe a 320 m window around the cell, which is a different
    thing and is labelled as surroundings (Phase 13)."""
    try:
        import cell_predictors
        v = cell_predictors.values(cid)
    except Exception:
        return None
    if not v:
        return None

    def ok(k):
        x = v.get(k)
        return x if x is not None and math.isfinite(x) else None
    return {"tree_fraction": ok("tree_fraction"), "built_fraction": ok("built_up_wc2021"),
            "bare_fraction": ok("bare_fraction"), "ndvi": ok("ndvi"),
            "source": "ESA WorldCover", "period": "2021", "ndvi_source": "Landsat 8/9، صيف 2021–2025"}


def identify(cell_id):
    cid = int(cell_id)
    cells = G._cells()
    c = cells.get(cid)
    if not c:
        return {"status": "NOT_FOUND", "cell_id": cid,
                "reason_ar": "هاي الخلية مش ضمن شبكة الدراسة."}

    place = G.cell_place(cid) or {}
    lon, lat = c.get("lon"), c.get("lat")

    # --- how do we know where this is? one of three, never blurred together
    if place.get("neighbourhood_ar"):
        membership = {"kind": "verified_boundary",
                      "label_ar": "داخل حدود موثّقة",
                      "name_ar": place["neighbourhood_ar"],
                      "unit_kind": place.get("neighbourhood_kind"),
                      "overlap_fraction": place.get("overlap_fraction"),
                      "split_by_boundary": bool(place.get("split")),
                      "source": "OpenStreetMap ODbL / أمانة عمّان"}
    else:
        nr = _near_place(lon, lat) if lon is not None else None
        membership = ({"kind": "near_named_place",
                       "label_ar": "قريب من مكان مسمّى (مش انتماء إداري)",
                       "name_ar": nr["name_ar"], "unit_kind": nr["kind"],
                       "distance_m": nr["distance_m"],
                       "source": "نقطة من المعجم الجغرافي — المسافة مذكورة عمداً"}
                      if nr else
                      {"kind": "no_reference",
                       "label_ar": "ما في مرجع جغرافي موثّق قريب",
                       "name_ar": None})

    img = None
    try:
        r = image_resolver.resolve(cid) or {}
        img = {"available": r.get("status") == "OK",
               "status": r.get("status"),
               "dataset": r.get("dataset"),
               "dataset_role": r.get("dataset_role"),
               "source": r.get("source"),
               "period": r.get("composite_period")}
    except Exception:
        img = {"available": None, "status": "UNKNOWN"}

    lc = _landcover(cid)

    # interventions: what the engine supports, said as options - not as a recommendation
    try:
        import scenario_service
        st = scenario_service.status() or {}
        interventions = (st.get("supported_interventions") or []) if st.get("available") else []
        exploratory = st.get("exploratory_interventions") or []
    except Exception:
        interventions, exploratory = [], []

    return {
        "status": "OK",
        "cell_id": cid,                       # technical detail; the UI folds this away
        "lon": lon, "lat": lat,
        "membership": membership,
        "administrative": {
            "district_ar": place.get("district_ar"),
            "subdistrict_ar": place.get("subdistrict_ar"),
            "district_en": place.get("district_en")},
        "heat": {
            "observed_lst_c": c.get("lst"),
            "source": "Landsat — وسيط الصيف",
            "period": "2021–2025 (يونيو–أغسطس)",
            "note_ar": "حرارة سطح الأرض، مش حرارة الجو."},
        "priority": {
            "hpi_corrected": c.get("hpi"),
            "hpi_tier": c.get("tier"),
            "eligible": c.get("hpi") is not None,
            "note_ar": ("مؤشر ترتيب أولويات تجريبي من 100، مش قياس صحي ولا درجة حرارة."
                        if c.get("hpi") is not None else
                        "HPI غير محسوب لهاي الخلية — وهاد ما بيعني أولوية منخفضة.")},
        "own_cell": _own_cell(cid),
        "land_cover": lc,
        "land_cover_window_m": 320,
        "imagery": img,
        "interventions": {"supported": interventions, "exploratory": exploratory,
                          "note_ar": "خيارات المحرّك المتاحة — مش توصية لهاي الخلية."},
        "cell_size_m": 100,
        "grid_note_ar": "مربع 100×100 م من شبكة الدراسة.",
    }
