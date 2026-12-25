# -*- coding: utf-8 -*-
"""Phase 12D TASK 1 - the scenario card must say which area each cooling figure covers.

Pins three facts found by the audit:
  * mean_simulated_change_c is the mean over TREATED cells (unchanged meaning);
  * mean_simulated_change_over_area_c is the mean over the WHOLE valid selected area,
    untreated cells counted as zero, and equals sum(delta*w) / valid area exactly;
  * the Arabic card states both, labelled, and compares observed / baseline /
    simulated over the same cells.
"""
import io, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_service as G
import scenario_service
import scenario_spatial as SS
import answer_formatter as af

OK = BAD = 0
def check(name, cond):
    global OK, BAD
    print(("  PASS  " if cond else "  FAIL  ") + name)
    if cond: OK += 1
    else: BAD += 1

def pairs(r):
    if (isinstance(r, (list, tuple)) and len(r) == 2 and isinstance(r[0], (list, tuple))
            and (not r[0] or isinstance(r[0][0], (list, tuple)))):
        return list(r[0])
    return list(r or [])

RING = [[35.9245, 31.8985], [35.9530, 31.8930], [35.9620, 31.9135],
        [35.9400, 31.9280], [35.9200, 31.9170]]
W = {int(c): float(m) for c, m in pairs(G.cells_in_polygon(RING))}

for label, spec in [("trees +3pp", {"type": "trees", "parameters": {"tree_increase_pp": 3.0}}),
                    ("cool-roofs +20pp", {"type": "cool-roofs", "parameters": {
                        "roof_reflectance_pp": 20.0, "treated_fraction_pct": 100.0,
                        "data_mode": "standard", "prioritize_hottest_20pct": False}})]:
    print("\n%s" % label)
    r = SS.run_for_cells(dict(W), spec, "اختبار", selection_kind="audit")
    check("1 scenario ran", r.get("status") == "OK")
    # independent recomputation from the engine's per-cell rows
    res = scenario_service.run(dict(spec, scope="all"))
    byid = scenario_service.cell_map_full(res.get("spec") or {})
    num = a_mod = a_valid = 0.0
    for cid, w in W.items():
        p = byid.get(cid)
        if p is None or p.get("predicted_baseline_lst_c") is None:
            continue
        a_valid += w
        if p.get("modified") and p.get("simulated_scenario_lst_c") is not None:
            num += (float(p["simulated_scenario_lst_c"]) - float(p["predicted_baseline_lst_c"])) * w
            a_mod += w
    check("2 treated mean = sum(dw) / modified area",
          abs(r["mean_simulated_change_c"] - num / a_mod) < 5e-4)
    check("3 treated mean published under its explicit name",
          r["mean_simulated_change_over_treated_c"] == r["mean_simulated_change_c"])
    check("4 whole-area mean = sum(dw) / valid area",
          abs(r["mean_simulated_change_over_area_c"] - num / a_valid) < 1e-6)
    check("5 whole-area cooling never exceeds treated cooling in magnitude",
          abs(r["mean_simulated_change_over_area_c"]) <= abs(r["mean_simulated_change_c"]) + 1e-9)
    check("6 observed over treated cells is reported",
          r.get("mean_observed_lst_over_treated_c") is not None)
    txt = af.format_arabic({"intent": "GEO_AREA_SCENARIO", "status": "OK", "data": r})
    check("7 card names the treated-cell figure",
          "متوسط التبريد في المواقع اللي انطبق عليها التدخل" in txt)
    check("8 card names the whole-area figure",
          "متوسط التبريد على كامل المنطقة المحددة" in txt)
    check("9 card states the share actually affected", "اتأثّرت فعلاً" in txt)
    check("10 card compares temperatures over the same cells", "نفس الخلايا" in txt)

print("\nTOTAL %d/%d   FAIL %d" % (OK, OK + BAD, BAD))
sys.exit(1 if BAD else 0)
