# -*- coding: utf-8 -*-
"""Phase 12B TASK 1 - why a place has no cells eligible for an intervention.

"No eligible cells" is a true statement that tells nobody anything. Sweileh has
1,914 cells covering 17.94 km2 and not one of them qualifies for greening, and
the reason is neither tree cover nor terrain nor missing data: 1,911 of the
1,914 fall below the engine's hot20 gate, the citywide 80th percentile of
predicted baseline LST (47.15 C). Sweileh's median cell sits at 41.28 C. The
greening scenario is targeted at the hottest fifth of Amman, and Sweileh is not
in it. On every other criterion the place is ordinary: 1,338 cells have enough
built-up context, 1,913 are not bare-dominated, 1,798 have workable slope and
1,258 have room for more trees.

The three cells that do pass hot20 are then removed by the second rule, built-up
fraction >= 0.25, so the count reaches zero in two steps, not one (Phase 13 TASK 6;
the earlier explanation mentioned only the first).

Neither rule says anything about whether trees can physically be planted there:
hot20 is a TARGETING rule, built-up >= 0.25 is an URBAN-CONTEXT condition of the
study, and nothing in this project measures planting suitability (soil, water,
ownership, underground services). The assistant must not claim it either way. This module reads the engine's own masks - it
does not re-implement the rules - and reports both the independent per-criterion
counts and the sequential funnel, because adding overlapping exclusions together
is how you end up claiming more exclusions than you have cells.
"""
import numpy as np

import scenario_service as _ss

# The criteria, in the engine's own order. Each entry is
# (key, Arabic label, how to read the mask off the engine state).
_SPEC = [
    ("A_hot20", "ضمن أسخن 20٪ من المدينة",
     lambda st: st["BC"] >= float(np.percentile(st["BC"], 80))),
    ("B_urban_context", "فيها نسيج عمراني كافٍ (مبنيّ ≥ 25٪)",
     lambda st: st["built_up_wc"] >= 0.25),
    ("C1_not_fully_sealed", "مش مرصوفة بالكامل (مبنيّ ≤ 90٪)",
     lambda st: st["built_up_wc"] <= 0.90),
    ("C2_not_bare_dominated", "مش أرض جرداء غالبة (جرداء ≤ 50٪)",
     lambda st: st["X0"]["bare_fraction"].to_numpy() <= 0.50),
    ("C3_slope_ok", "الانحدار مقبول (≤ 15°)",
     lambda st: st["X0"]["slope_deg"].to_numpy() <= 15.0),
    ("D_not_tree_covered", "في مجال لزيادة الأشجار (أشجار < 10٪)",
     lambda st: st["tree_fraction"] < 0.10),
]

# which family each rule belongs to, and how to read the value behind it
_FAMILY = {"A_hot20": "targeting", "B_urban_context": "urban_context",
           "C1_not_fully_sealed": "land_condition", "C2_not_bare_dominated": "land_condition",
           "C3_slope_ok": "land_condition", "D_not_tree_covered": "headroom"}
_VALUE = {
    "A_hot20": ("الأساس المتوقَّع", "°م", lambda st, i: float(st["BC"][i])),
    "B_urban_context": ("نسبة المبني", "", lambda st, i: float(st["built_up_wc"][i])),
    "C1_not_fully_sealed": ("نسبة المبني", "", lambda st, i: float(st["built_up_wc"][i])),
    "C2_not_bare_dominated": ("نسبة الأرض الجرداء", "",
                              lambda st, i: float(st["X0"]["bare_fraction"].to_numpy()[i])),
    "C3_slope_ok": ("الانحدار", "°", lambda st, i: float(st["X0"]["slope_deg"].to_numpy()[i])),
    "D_not_tree_covered": ("نسبة الأشجار", "", lambda st, i: float(st["tree_fraction"][i])),
}

_CACHE = {}


def _state():
    eng, _contract = _ss._engine()      # returns a (engine, contract) pair
    if eng is None:
        return None
    return eng.load_state()


def _index(st):
    key = id(st)
    if key not in _CACHE:
        cid = st.get("cell_id")
        if cid is None:
            cid = st["df"]["cell_id"].to_numpy()
        _CACHE.clear()
        _CACHE[key] = {int(c): i for i, c in enumerate(cid)}
    return _CACHE[key]


def audit(cell_ids, intervention="trees"):
    """Why these cells are (not) eligible. Returns None if the engine is absent.

    Only greening has a published per-criterion rule set in the engine state;
    for the other interventions we say so rather than invent a breakdown.
    """
    st = _state()
    if st is None:
        return None
    if intervention != "trees":
        return {"supported": False,
                "note_ar": ("تفصيل أسباب عدم الأهلية متوفّر حالياً للتشجير بس، "
                            "لأنه هو التدخّل الوحيد اللي المحرّك بينشر قواعده خطوة خطوة.")}
    idx = _index(st)
    ii = np.array([idx[int(c)] for c in cell_ids if int(c) in idx], dtype=int)
    if ii.size == 0:
        return {"supported": True, "n_cells": 0,
                "note_ar": "ما في ولا خلية من شبكة الدراسة جوّا هاي المنطقة."}

    masks = [(k, ar, fn(st)) for k, ar, fn in _SPEC]
    independent, funnel = [], []
    alive = np.ones(ii.size, bool)
    ids_all = {v: k for k, v in idx.items()}
    last_step = None
    for k, ar, m in masks:
        sub = m[ii]
        independent.append({"criterion": k, "label_ar": ar,
                            "n_pass": int(sub.sum()), "n_fail": int((~sub).sum())})
        before = int(alive.sum())
        removed = ii[alive & ~sub]
        alive &= sub
        after = int(alive.sum())
        step = {"criterion": k, "label_ar": ar, "family": _FAMILY[k], "n_in": before,
                "n_removed_here": before - after, "n_out": after}
        if len(removed) and len(removed) <= 12:      # few enough to name one by one
            step["removed_cells"] = [
                {"cell_id": int(ids_all[int(i)]),
                 "predicted_baseline_lst_c": round(float(st["BC"][i]), 3),
                 "built_up_fraction": round(float(st["built_up_wc"][i]), 4),
                 "tree_fraction": round(float(st["tree_fraction"][i]), 4),
                 "value": round(_VALUE[k][2](st, i), 4)} for i in removed]
        funnel.append(step)
        if before > 0 and after == 0:
            last_step = step

    elig = st["ELIG"][ii]
    bc = st["BC"][ii]
    thr = float(np.percentile(st["BC"], 80))

    # Which single criterion does the damage? The first funnel step that removes
    # most of what reached it, and leaves little behind.
    worst = max(funnel, key=lambda f: f["n_removed_here"])

    out = {
        "supported": True,
        "n_cells": int(ii.size),
        "n_eligible": int(elig.sum()),
        "recomputed_eligible": int(alive.sum()),
        "agrees_with_engine": int(elig.sum()) == int(alive.sum()),
        "independent_per_criterion": independent,
        "sequential_funnel": funnel,
        "dominant_exclusion": worst["criterion"],
        "dominant_exclusion_label_ar": worst["label_ar"],
        "final_exclusion": (last_step or {}).get("criterion"),
        "final_exclusion_step": last_step,
        "planting_suitability": "not_assessed",
        "hot20_threshold_c": round(thr, 2),
        "baseline_median_c": round(float(np.median(bc)), 2),
        "baseline_max_c": round(float(bc.max()), 2),
        "counts_note_ar": ("الأعداد المستقلة لكل شرط ما بتنجمع: خلية وحدة ممكن تفشل "
                           "بأكثر من شرط. القمع التسلسلي هو اللي بيعطي العدد النهائي."),
    }
    out["reason_ar"] = _reason_ar(out)
    out["kind"] = _kind(out)
    return out


def _kind(a):
    """Which of the four scientifically different statements this is."""
    if a["n_eligible"] > 0:
        return "has_eligible"
    if a["dominant_exclusion"] == "A_hot20":
        return "not_targeted_by_this_intervention"
    if a["dominant_exclusion"] == "D_not_tree_covered":
        return "already_tree_covered"
    if a["dominant_exclusion"] == "B_urban_context":
        return "outside_urban_context_rule"
    if a["dominant_exclusion"] in ("C1_not_fully_sealed", "C2_not_bare_dominated",
                                   "C3_slope_ok"):
        return "fails_land_condition_rule"
    return "not_eligible_under_methodology"


_NOT_SUITABILITY_AR = ("هاي قواعد استهداف بالدراسة، مش حكم على إمكانية الزراعة: ما عنا بيانات "
                      "تربة أو مياه أو ملكية تخلّينا نقول إنها بتنزرع أو ما بتنزرع.")


def _final_ar(a):
    """What removed the cells that were still in after the first rule, by name when few."""
    f0, last = a["sequential_funnel"][0], a.get("final_exclusion_step")
    if not last or last["criterion"] == f0["criterion"] or not f0["n_out"]:
        return ""
    n = f0["n_out"]
    head = ("ضلّت خلية وحدة" if n == 1 else "ضلّت خليتين" if n == 2 else "ضلّت %d خلايا" % n
            if n <= 10 else "ضلّت %d خلية" % n)
    t = " %s، وطلعت كمان عند شرط «%s»" % (head, last["label_ar"])
    if last.get("removed_cells"):
        nm = _VALUE[last["criterion"]][0]
        unit = _VALUE[last["criterion"]][1]
        t += " (%s)" % "، ".join(
            "%d: %s %s%s" % (c["cell_id"], nm, ("%.1f%%" % (100 * c["value"])) if not unit
                             else ("%.2f" % c["value"]), unit) for c in last["removed_cells"][:5])
    return t + "."


def _reason_ar(a):
    if a["n_eligible"] > 0:
        return ""
    f0 = a["sequential_funnel"][0]
    if a["dominant_exclusion"] == "A_hot20":
        return (
            "سيناريو التشجير بالدراسة بيستهدف أسخن 20% من خلايا عمّان بس، يعني اللي "
            "أساسها المتوقَّع ≥ {thr}°م. من أصل {n} خلية هون، {out} تحت هاد الحد "
            "(الوسيط {med}°م).{final}\n{ns}"
        ).format(thr=a["hot20_threshold_c"], n=a["n_cells"], out=f0["n_removed_here"],
                 med=a["baseline_median_c"], final=_final_ar(a), ns=_NOT_SUITABILITY_AR)
    if a["dominant_exclusion"] == "D_not_tree_covered":
        return ("معظم خلايا هاي المنطقة غطاؤها الشجري المرصود 10% أو أكثر، والسيناريو "
                "بيستهدف الخلايا اللي تحت 10% بس.\n" + _NOT_SUITABILITY_AR)
    return ("معظم الخلايا طلعت عند شرط «{lbl}». {ns}"
            ).format(lbl=a["dominant_exclusion_label_ar"], ns=_NOT_SUITABILITY_AR)
