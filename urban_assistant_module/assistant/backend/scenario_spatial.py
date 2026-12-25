# -*- coding: utf-8 -*-
"""Phase 12 TASK 6 - the existing citywide scenario engine, applied to a chosen area.

WHAT WAS CHECKED BEFORE ANY OF THIS WAS WRITTEN
-----------------------------------------------
The brief asks for two operations to be told apart:

  A  run the citywide scenario and summarise its per-cell outputs inside an area
  B  run a genuinely localized intervention, where only the chosen area is modified

The engine supports B natively: every entry point takes `bounds`, and
`_resolve_selection` turns it into a boolean mask, so a scoped run really does leave
the rest of the city untouched.

The question that decides whether A and B differ is whether a cell's simulated response
depends on anything outside itself. It was read in the engine source and then measured:

  * `_make_scenario`  - headroom from that cell's own tree_fraction and built_up_wc2021
  * `_predict`        - XGBoost on each row's own 12 predictors; no neighbourhood term
  * `_support`        - k-NN in predictor space against st["ref_tree"], a FIXED reference
                        set built in load_state(); it does not depend on the selection
  * MU, SD, B_NDVI, COND_P95, thr_low, thr_vlow, TRAIN_MIN/MAX - all global state

Measured on Liwa Marka's bounding box, greening +3.0 pp:
    modified citywide 2289 | modified in scope 1249 | in both 1249 | in scope only 0
    max |delta_A - delta_B| = 0.000e+00   support_class disagreements = 0

So for any cell inside the selection the two operations give the SAME number, exactly.
They differ in which cells are treated and in the selection-level aggregates - not in
the per-cell physics as this model represents it.

WHAT THIS MODULE THEREFORE DOES, AND SAYS
-----------------------------------------
It runs the engine ONCE citywide and reports its per-cell outputs over exactly the cells
of the chosen place, area-weighted by each cell's intersection with the boundary. That is
operation A by construction and numerically identical to B inside the area, which the
answer states rather than leaves implied. It is preferred over a scoped run because the
engine's `bounds` is a RECTANGLE: a bbox run on an irregular polygon would treat cells
outside the place, which is a different question from the one asked.

Nothing here re-implements the heat model, eligibility, capacity limiting or support
classification. Every number is read from the engine's own per-cell output.
"""
import config
import geo_service as G
import scenario_service


def _weights(place_key):
    w = G.cells_for_place(place_key) or []
    pairs = w.items() if isinstance(w, dict) else w
    return {int(c): float(v) for c, v in pairs}


def run_for_place(place_key, spec, label_ar=None):
    """Engine scenario `spec`, summarised over one verified place. Area-weighted."""
    import selection_geometry as SG
    st = SG.place_status(place_key)
    if st["status"] != "OK":                     # never an empty area dressed as a result
        return {"status": st["status"], "place_key": place_key,
                "reason": st["status"], "reason_ar": st.get("reason_ar")}
    res = scenario_service.run(dict(spec, scope="all"))
    if res.get("status") != "OK":
        return res
    sel = SG.select("place", place_key=place_key)
    return summarise_over(res, dict(sel["pairs"]), label_ar or place_key,
                          selection_kind="verified_polygon", place_key=place_key,
                          coverage=sel["coverage"])


def run_for_cells(cell_weights, spec, label_ar, selection_kind="user_defined", coverage=None):
    """Same, for any {cell_id: weight_m2} set - a drawn polygon, a circle, picked cells."""
    res = scenario_service.run(dict(spec, scope="all"))
    if res.get("status") != "OK":
        return res
    return summarise_over(res, cell_weights, label_ar, selection_kind=selection_kind,
                          coverage=coverage)


EPS_C = 1e-6          # the engine rounds lst_after to 6 decimals; below this is "no change"


def summarise_over(res, weights, label_ar, selection_kind="verified_polygon",
                   place_key=None, coverage=None, byid=None):
    """Read the engine's per-cell outputs over `weights` = {cell_id: m2 inside the area}.

    Phase 13 TASK 3/4 - the areas, each with one meaning everywhere it is shown:
      A selected      the whole drawn shape / boundary          coverage["selected_m2"]
      B grid          the part of A on the study grid            sum of weights
      C valid obs     cells with an observed LST
      D valid model   cells with a predicted baseline AND a simulated value
      E eligible      part of D the engine marks eligible
      F modified      part of D the engine modified
      G unchanged     D - F
      H missing       A - D        never counted as unchanged, never as zero
    Every percentage of an intervention is over D and says so; coverage percentages are
    over A and say so. The two means are over F and over D respectively.
    """
    cells = G._cells()

    if byid is None:
        byid = scenario_service.cell_map_full(res.get("spec") or {})
    if not byid:
        return {"status": "ENGINE_UNAVAILABLE",
                "reason": "the engine run produced no per-cell output"}

    w_grid = float(sum(weights.values()))
    if w_grid <= 0:
        return {"status": "OUTSIDE_STUDY_COVERAGE", "label_ar": label_ar, "coverage": coverage,
                "reason": "no study cell under this selection"}
    w_all = float((coverage or {}).get("selected_m2") or w_grid)
    w_obs = w_valid = w_elig = w_mod = w_cap = 0.0
    w_cool = w_warm = w_flat = 0.0
    sup_w = {}
    sum_obs = sum_obs_mod = w_obs_mod = 0.0
    sum_base = sum_sim = sum_base_all = 0.0
    sum_cool = sum_warm = sum_app = 0.0
    w_app = 0.0
    app_lo = app_hi = req = None
    n_sel = n_valid = n_mod = n_cap = n_warm = n_cool = n_nodata = 0
    best = []

    for cid, w in weights.items():
        obs = (cells.get(cid) or {}).get("lst")
        if obs is not None:
            sum_obs += obs * w
            w_obs += w
        p = byid.get(cid)
        n_sel += 1
        base = p.get("predicted_baseline_lst_c") if p else None
        after = p.get("simulated_scenario_lst_c") if p else None
        if base is None or after is None:
            n_nodata += 1                 # H: missing, whatever the reason
            continue
        n_valid += 1
        w_valid += w
        sum_base_all += base * w
        if p.get("eligible"):
            w_elig += w
        if not p.get("modified"):
            continue
        d = after - base                  # simulated minus PREDICTED baseline
        n_mod += 1
        w_mod += w
        sum_base += base * w
        sum_sim += after * w
        if obs is not None:
            sum_obs_mod += obs * w
            w_obs_mod += w
        if d > EPS_C:
            n_warm += 1
            w_warm += w
            sum_warm += d * w
        elif d < -EPS_C:
            n_cool += 1
            w_cool += w
            sum_cool += d * w
        else:
            w_flat += w
        sc = p.get("support_class") or "unknown"
        sup_w[sc] = sup_w.get(sc, 0.0) + w
        ap = p.get("applied_pp")
        if ap is not None:
            sum_app += ap * w
            w_app += w
            app_lo = ap if app_lo is None else min(app_lo, ap)
            app_hi = ap if app_hi is None else max(app_hi, ap)
        if p.get("requested_pp") is not None:
            req = p["requested_pp"]
        if p.get("capacity_limited"):
            n_cap += 1
            w_cap += w
        best.append((d, cid, base, after, sc))

    best.sort()
    km = lambda v: round(v / 1e6, 4)
    of = lambda v, den: (round(100.0 * v / den, 2) if den else None)
    pct = lambda v: of(v, w_valid)
    mean = lambda num, den, nd=3: (round(num / den, nd) if den else None)
    well = sup_w.get("well_supported", 0.0)
    app_class = ("none" if not w_mod else "well" if well >= 0.9 * w_mod else
                 "mixed" if well >= 0.5 * w_mod else "weak")

    out = {
        "status": "OK",
        "label_ar": label_ar,
        "place_key": place_key,
        "selection_kind": selection_kind,
        "spec": res.get("spec"),
        "scenario_meta": res.get("scenario_meta"),
        "coverage": coverage,

        # --- what was asked for, and what the engine could actually do
        "requested_intervention": (res.get("spec") or {}).get("parameters"),
        "requested_unit_ar": "نقاط مئوية (مش نسبة مئوية من القيمة الحالية)",
        "requested_intensity_pp": req,
        "achieved_intensity_pp": mean(sum_app, w_app, 4),
        "achieved_intensity_min_pp": app_lo,
        "achieved_intensity_max_pp": app_hi,

        # --- A..H, km2
        "area_selected_km2": km(w_all),                       # A
        "area_grid_km2": km(w_grid),                          # B
        "area_valid_observation_km2": km(w_obs),              # C
        "area_valid_km2": km(w_valid),                        # D
        "area_eligible_km2": km(w_elig),                      # E
        "area_modified_km2": km(w_mod),                       # F
        "area_unchanged_km2": km(w_valid - w_mod),            # G
        "area_missing_km2": km(max(w_all - w_valid, 0.0)),    # H
        "area_capacity_limited_km2": km(w_cap),
        "area_cooling_km2": km(w_cool),
        "area_warming_km2": km(w_warm),
        "area_modified_no_change_km2": km(w_flat),

        # --- coverage percentages: of A, the whole selection
        "grid_coverage_pct": of(w_grid, w_all),
        "model_coverage_pct": of(w_valid, w_all),
        "missing_area_pct": of(max(w_all - w_valid, 0.0), w_all),
        # --- intervention percentages: of D, the part the model can speak for
        "eligible_area_pct": pct(w_elig),
        "modified_area_pct": pct(w_mod),
        "unchanged_area_pct": pct(w_valid - w_mod),
        "cooling_area_pct": pct(w_cool),
        "warming_area_pct": pct(w_warm),
        "warming_pct_of_modified": of(w_warm, w_mod),
        "low_support_area_pct": pct(sup_w.get("low_support", 0.0)),
        "very_low_support_area_pct": pct(sup_w.get("very_low_support", 0.0)),
        "well_supported_pct_of_modified": of(well, w_mod),
        "low_support_pct_of_modified": of(sup_w.get("low_support", 0.0), w_mod),
        "very_low_support_pct_of_modified": of(sup_w.get("very_low_support", 0.0), w_mod),
        "model_applicability": app_class,
        "denominators": {
            "coverage_pct": "area_selected_km2 (A, the whole selection)",
            "intervention_pct": "area_valid_km2 (D, valid model area)",
            "pct_of_modified": "area_modified_km2 (F)"},
        "denominators_ar": {
            "coverage_pct": "من كامل المساحة اللي حددتها",
            "intervention_pct": "من المساحة اللي النموذج بيغطيها جوّا تحديدك",
            "pct_of_modified": "من المساحة اللي انطبق عليها التدخل"},

        "n_cells_selected": n_sel,
        "n_cells_valid": n_valid,
        "n_cells_modified": n_mod,
        "n_cells_capacity_limited": n_cap,
        "n_cells_cooling": n_cool,
        "n_cells_warming": n_warm,
        "n_cells_without_model_output": n_nodata,

        # --- the three temperatures, never mixed up, each over a named population
        "mean_observed_lst_c": mean(sum_obs, w_obs),
        "mean_observed_lst_over_treated_c": mean(sum_obs_mod, w_obs_mod),
        "mean_predicted_baseline_lst_c": mean(sum_base, w_mod),
        "mean_predicted_baseline_over_area_c": mean(sum_base_all, w_valid),
        "mean_simulated_lst_c": mean(sum_sim, w_mod),
        # mean over the TREATED cells (kept under its original name for compatibility)
        "mean_simulated_change_c": mean(sum_sim - sum_base, w_mod),
        "mean_simulated_change_over_treated_c": mean(sum_sim - sum_base, w_mod),
        # mean over the WHOLE valid model area; a cell the engine left alone has change 0
        "mean_simulated_change_over_area_c": mean(sum_sim - sum_base, w_valid, 6),
        "max_cooling_c": (round(best[0][0], 3) if best and best[0][0] < -EPS_C else None),
        "max_warming_c": (round(best[-1][0], 3) if best and best[-1][0] > EPS_C else None),
        "mean_cooling_c": mean(sum_cool, w_cool),
        "mean_warming_c": mean(sum_warm, w_warm),
        "mean_denominators_ar": {
            "treated": "متوسط على المساحة اللي طُبّق عليها التدخل فعلاً",
            "area": ("متوسط على كل المساحة اللي النموذج بيغطيها جوّا تحديدك، والخلايا اللي "
                     "ما تغيّرت محسوبة بصفر")},
        "change_scope_note_ar": (
            "رقمين مختلفين وكلاهما صحيح: التبريد في المواقع اللي انطبق عليها التدخل، "
            "والتبريد كمعدّل على كامل المنطقة. الأول بيوصف أثر التدخل نفسه، والتاني "
            "بيوصف أثره على المنطقة ككل. ما بينفع نقدّم الأول كأنه تبريد الحي كله."),
        "change_rule_ar": ("التغيّر = المحاكاة ناقص الأساس المتوقَّع من النموذج، "
                           "مش ناقص الحرارة المرصودة."),
        "observed_vs_baseline_note_ar": ("المرصود مذكور للسياق فقط؛ ما بينطرح من المحاكاة."),

        "top_cooling_cells": [{"cell_id": c, "predicted_baseline_lst_c": round(b, 3),
                               "simulated_scenario_lst_c": round(a, 3),
                               "delta_lst_c": round(d, 3), "support_class": s}
                              for d, c, b, a, s in best[:10]],

        # --- what this operation is, said plainly
        "operation": "A_citywide_run_summarised_over_area",
        "operation_ar": ("شغّلنا سيناريو المحرّك على المدينة كلها، وبعدين لخّصنا مخرجاته "
                         "لكل خلية داخل المنطقة المحددة، مرجّحة بمساحة التقاطع."),
        "localized_equivalence_ar": (
            "هاد الرقم نفسه اللي بيطلع لو عالجنا هاي المنطقة بس: النموذج بيتنبّأ لكل خلية "
            "من خصائصها هي، وما في عنده أي حدّ جواري أو تفاعل مكاني بين الخلايا — وهاد "
            "انتحقق منه بالقياس، مش افتراض (دلتا متطابقة تماماً، فرق صفر، على 1249 خلية)."),
        "localized_equivalence_evidence": {
            "test": "Liwa Marka bbox, greening +3.0pp, citywide run vs bounds-scoped run",
            "cells_modified_in_both": 1249,
            "max_abs_delta_difference_c": 0.0,
            "support_class_disagreements": 0,
            "why": ("the engine predicts per cell from that cell's own predictors; the "
                    "support reference set and all thresholds are global state, not "
                    "functions of the selection")},
        "bbox_caveat_ar": ("محرّك السيناريوهات بياخد مستطيل، مش مضلّع. عشان هيك ما شغّلناه "
                           "على مستطيل المنطقة — كان رح يعالج خلايا برّا حدودها — وبدل هيك "
                           "قرينا مخرجاته لكل خلية جوّا المضلّع بالضبط."),

        "weighting_ar": "كل خلية مرجّحة بمساحة تقاطعها مع الحدود (EPSG:32636).",
        "provenance": res.get("provenance"),
        "disclaimer": res.get("disclaimer"),
        "policy_message": res.get("policy_message"),
        "human_verified": False,
    }
    if n_mod == 0:
        out["no_eligible_ar"] = (
            "ما في ولا خلية داخل هاي المنطقة مؤهّلة لهاد التدخّل حسب قواعد الأهلية "
            "الموجودة بالمحرّك نفسه، فما في تبريد متوقَّع نعطيه. هاي نتيجة، مش عطل.")
        # Phase 12B TASK 1. The sentence above is true and useless. Say WHY, from
        # the engine's own masks, and keep the four distinct statements apart:
        # not targeted by this intervention / already tree-covered / physically
        # unsuitable / not eligible under the methodology.
        try:
            import eligibility_audit as _EA
            _spec = res.get("spec") or {}
            _kind = (_spec.get("type") or "trees")
            _a = _EA.audit(list(weights.keys()) if isinstance(weights, dict)
                           else [c for c, _ in weights], _kind)
            if _a and _a.get("supported") and _a.get("reason_ar"):
                out["no_eligible_reason_ar"] = _a["reason_ar"]
                out["no_eligible_kind"] = _a["kind"]
                out["eligibility_funnel"] = _a["sequential_funnel"]
                out["eligibility_independent"] = _a["independent_per_criterion"]
                out["eligibility_counts_note_ar"] = _a["counts_note_ar"]
                out["hot20_threshold_c"] = _a["hot20_threshold_c"]
            elif _a and not _a.get("supported"):
                out["no_eligible_reason_ar"] = _a.get("note_ar", "")
        except Exception:
            pass
    return out
