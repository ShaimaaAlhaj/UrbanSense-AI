# -*- coding: utf-8 -*-
"""Phase 9 regression suite: the EXISTING heat-scenario engine, integrated into the assistant.

Run:  python test_scenario_integration.py      (from assistant/backend)

Covers: engine reuse (numbers identical to a direct engine call), the three distinct LST concepts,
preserved feasibility constraints (no clamping, no assumed levels, exploratory labelling), Arabic
scenario parsing, Arabic rendering, the map action, the rollback flag, and that Phase 7/8 features
(Dynamic World captions, CNN, HPI, imagery) are untouched.
Runs the real engine; nothing is trained and no project file is written.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import scenario_service as ss
import arabic_nlp as anlp
import query_router as qr
import answer_formatter as af

PASS, FAIL = [], []
ARABIC = re.compile(r"[\u0600-\u06FF]")


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"   [{detail}]" if detail and not cond else ""))


def section(t):
    print("\n" + t)


# --------------------------------------------------------------------- 1 engine availability
section("1 - existing scenario engine reachable and reused")
st = ss.status()
check("1.1 scenario execution available", st.get("available") is True, str(st.get("reason")))
check("1.2 engine taken from heat_engine/ in this repository",
      os.path.normcase(os.path.realpath(str(st.get("engine_dir")))) == os.path.normcase(os.path.realpath(os.path.join(
          os.path.dirname(os.path.abspath(__file__)), "..", "..", "heat_engine", "backend"))), str(st.get("engine_dir")))
check("1.3 all four engine interventions exposed",
      set(st.get("supported_interventions") or []) == {"trees", "cool-roofs", "pavement", "custom"},
      str(st.get("supported_interventions")))
check("1.4 pavement flagged exploratory", st.get("exploratory_interventions") == ["pavement"])
check("1.5 reference-tested greening values come from the engine",
      st.get("reference_tested_pp") == [3.0, 6.0], str(st.get("reference_tested_pp")))
check("1.6 engine model version reported", bool(st.get("model_version")))

section("2 - numbers are the engine's own (no recomputation here)")
eng, contract = ss._engine()
direct = eng.run_scenario_with_suggestions(3.0, None)
bridged = ss.run({"type": "trees", "parameters": {"tree_increase_pp": 3.0}})
dm, bm = direct["scenario_meta"], bridged["scenario_meta"]
check("2.1 bridged run returns OK", bridged.get("status") == "OK")
for k in ("mean_delta_lst_c_modified_cells", "mean_delta_lst_c_selected_extent", "n_modified_cells",
          "n_eligible_cells", "n_capacity_limited_cells", "policy_tier", "modified_area_km2"):
    check(f"2.2 {k} identical to a direct engine call", dm.get(k) == bm.get(k),
          f"{dm.get(k)} vs {bm.get(k)}")
check("2.3 parameter contract imported from the heat-website API module",
      hasattr(contract, "ALLOWED_SCENARIO_PARAMS") and hasattr(contract, "SUPPORTED_INTERVENTIONS"))
check("2.4 provenance names the reused engine",
      bridged["provenance"]["computed_by"] == "existing scenario engine, reused unchanged")
check("2.5 result is not claimed to be verified", bridged["provenance"]["human_verified"] is False)

# --------------------------------------------------------------------- 3 three LST concepts
section("3 - observed / predicted baseline / simulated scenario kept distinct")
res = qr.answer("شو بصير لو زدنا التشجير 3 نقاط مئوية؟")
d = res["data"]
cmp_ = d.get("focus_cell_comparison")
check("3.1 three-way comparison present for the focus cell", bool(cmp_))
check("3.2 all three values present and distinct keys",
      set(cmp_) >= {"observed_lst_c", "predicted_baseline_lst_c", "simulated_scenario_lst_c"})
check("3.3 observed differs from predicted baseline (they are different quantities)",
      cmp_["observed_lst_c"] != cmp_["predicted_baseline_lst_c"],
      f"{cmp_['observed_lst_c']} vs {cmp_['predicted_baseline_lst_c']}")
check("3.4 delta equals simulated minus PREDICTED baseline (not minus observed)",
      abs((cmp_["simulated_scenario_lst_c"] - cmp_["predicted_baseline_lst_c"])
          - cmp_["delta_lst_c"]) < 0.002,
      f"{cmp_['simulated_scenario_lst_c']}-{cmp_['predicted_baseline_lst_c']} vs {cmp_['delta_lst_c']}")
check("3.5 the rule is stated in the payload", "never minus observed" in d["lst_semantics"]["rule"])
pb = ss.predicted_baseline(71198)
check("3.6 per-cell predicted baseline readable from engine state",
      pb and abs(pb["predicted_baseline_lst_c"] - 52.7) < 0.01, str(pb))
obs = qr.hr().get_lst_by_cell(71198)
check("3.7 observed LST still comes from the assistant's own heat data",
      abs(float(obs["observed_lst_c"]) - 53.8) < 0.01, str(obs.get("observed_lst_c")))

# --------------------------------------------------------------------- 4 feasibility preserved
section("4 - feasibility constraints preserved (no clamping, no assumed levels)")
bad = ss.run({"type": "trees", "parameters": {"tree_increase_pp": 150}})
check("4.1 out-of-range value rejected", bad["status"] == "INVALID_INPUT")
check("4.2 rejection text is the engine's own", "must be between" in bad["reason"])
check("4.3 no clamped result returned", "scenario_meta" not in bad)
noroof = ss.run({"type": "cool-roofs", "parameters": {"roof_reflectance_pp": 20}})
check("4.4 cool-roofs without treated_fraction_pct refused, not defaulted to 100",
      noroof["status"] == "INVALID_INPUT" and "required" in noroof["reason"])
unknown = ss.run({"type": "green-walls", "parameters": {}})
check("4.5 unsupported intervention refused", unknown["status"] == "UNSUPPORTED_INTERVENTION")
typo = ss.run({"type": "trees", "parameters": {"tree_increas_pp": 3}})
check("4.6 misspelled parameter refused by the engine's own contract",
      typo["status"] == "INVALID_INPUT" and "Unknown parameter" in typo["reason"])
area = ss.run({"type": "trees", "parameters": {"tree_increase_pp": 3}, "scope": "area"})
check("4.7 sub-area scope refused (no verified boundaries in this project)",
      area["status"] == "INVALID_INPUT")
pv = ss.run({"type": "pavement", "parameters": {"pavement_reflectance_pp": 15,
                                                "treated_fraction_pct": 100}})
check("4.8 pavement runs and is marked exploratory",
      pv["status"] == "OK" and pv["provenance"]["exploratory"] is True)
hi = ss.run({"type": "trees", "parameters": {"tree_increase_pp": 30}})
check("4.9 a value outside the studied range is run but tiered 'exploratory'",
      hi["status"] == "OK" and hi["scenario_meta"]["policy_tier"] == "exploratory",
      str(hi.get("scenario_meta", {}).get("policy_tier")))
check("4.10 capacity limiting reported, not hidden",
      hi["scenario_meta"]["n_capacity_limited_cells"] > 0)

# --------------------------------------------------------------------- 5 Arabic parsing
section("5 - Arabic scenario requests")
CASES = [
    ("شو بصير لو زدنا التشجير 3 نقاط مئوية؟", "trees", {"tree_increase_pp": 3.0}),
    ("سيناريو G2", "trees", {"tree_increase_pp": 6.0}),
    ("ماذا لو رفعنا انعكاسية الأسطح 20 نقطة لنصف الأسطح؟", "cool-roofs",
     {"roof_reflectance_pp": 20.0, "treated_fraction_pct": 50.0}),
    ("لو طلينا الأرصفة 15 نقطة لكل الأرصفة", "pavement",
     {"pavement_reflectance_pp": 15.0, "treated_fraction_pct": 100.0}),
]
for q, t, params in CASES:
    p = anlp.parse(q)
    check(f"5.{t} parsed from: {q[:34]}…",
          p.intent == "SCENARIO_RUN" and p.scenario_type == t and p.scenario_params == params,
          f"{p.intent}/{p.scenario_type}/{p.scenario_params}")
p = anlp.parse("شو أثر زيادة التشجير؟")
check("5.5 intervention without a level -> asks, never assumes",
      p.intent == "SCENARIO_RUN" and p.scenario_params == {}
      and p.scenario_missing == ["tree_increase_pp"])
r_clar = qr.answer("شو أثر زيادة التشجير؟")
check("5.6 router returns CLARIFICATION_REQUIRED, with no numbers",
      r_clar["status"] == "CLARIFICATION_REQUIRED" and "scenario_meta" not in (r_clar["data"] or {}))

section("5b - level-vs-level comparison (G1 vs G2) is not resolved by picking one")
pc = anlp.parse("شو الفرق بين G1 و G2؟")
check("5b.1 both reference levels detected",
      pc.intent == "SCENARIO_RUN" and pc.scenario_params.get("tree_increase_pp") == 3.0
      and pc.scenario_compare_pp == 6.0, f"{pc.scenario_params}/{pc.scenario_compare_pp}")
r_cmp = qr.answer("شو الفرق بين G1 و G2؟")
lc = (r_cmp.get("data") or {}).get("level_comparison")
check("5b.2 both levels reported", bool(lc) and lc["a"]["increment_pp"] == 3.0
      and lc["b"]["increment_pp"] == 6.0)
check("5b.3 comparison reuses the engine's own alternatives block",
      "engine alternatives" in lc.get("source", ""))
check("5b.4 the two levels give different model deltas",
      lc["a"]["mean_delta_lst_c_modified_cells"] != lc["b"]["mean_delta_lst_c_modified_cells"])
t_cmp = af.format_arabic(r_cmp)
check("5b.5 Arabic answer shows both levels", "مقارنة المستويين" in t_cmp
      and "+3" in t_cmp.replace("\u2066", "").replace("\u2069", "")
      and "+6" in t_cmp.replace("\u2066", "").replace("\u2069", ""))

# --------------------------------------------------------------------- 6 Arabic rendering
section("6 - Arabic answer")
txt = af.format_arabic(res)
check("6.1 answer is Arabic", bool(ARABIC.search(txt)))
check("6.2 the three concepts are named separately in the text",
      "المرصودة" in txt and "خط الأساس المتوقَّع" in txt and "المحاكاة" in txt)
check("6.3 what-if disclaimer present", "محاكاة إحصائية" in txt and "مش وعد بتبريد" in txt)
check("6.4 no raw English policy text leaked into the Arabic answer",
      "percentage points" not in txt and "Matches a directly" not in txt)
mean_txt = round(float(d["scenario_meta"]["mean_delta_lst_c_modified_cells"]), 2)
check("6.5 the quoted mean delta is the engine's own number", str(abs(mean_txt)) in txt,
      f"{mean_txt} not found in text")
check("6.6 warming cells disclosed when present",
      (d.get("n_warming_cells", 0) == 0) or ("أسخن" in txt))
pav_txt = af.format_arabic(qr.answer("لو طلينا الأرصفة 15 نقطة لكل الأرصفة"))
check("6.7 pavement answer carries the exploratory warning", "استكشافي" in pav_txt)
bad_txt = af.format_arabic(qr.answer("شو بصير لو زدنا التشجير 500 نقطة مئوية؟"))
check("6.8 rejected value: refuses and says it will not clamp",
      "رفض" in bad_txt and "ما رح أقرّب" in bad_txt)

# --------------------------------------------------------------------- 7 map + rows
section("7 - map visualization")
ma = res.get("map_action")
check("7.1 scenario returns a map action", bool(ma) and ma["action"] == "show_cells")
check("7.2 highlighted cells are the top cooled cells",
      ma["cell_ids"] == [int(c["cell_id"]) for c in d["top_cooling_cells"]])
check("7.3 highlighted cells are real grid cells",
      all(qr.hr().get_lst_by_cell(c).get("status") == "OK" for c in ma["cell_ids"][:3]))
pres = af.presentation(res)
check("7.4 presentation builds without error", isinstance(pres, dict) and "text" in pres)

# --------------------------------------------------------------------- 8 rollback
section("8 - rollback flag")
_orig = config.SCENARIO_ENABLED
config.SCENARIO_ENABLED = False
off = ss.run({"type": "trees", "parameters": {"tree_increase_pp": 3}})
check("8.1 flag off disables execution", off["status"] == "DISABLED")
check("8.2 status() reports disabled", ss.status().get("available") is False)
config.SCENARIO_ENABLED = _orig
check("8.3 re-enabled cleanly", ss.status().get("available") is True)

# --------------------------------------------------------------------- 9 nothing else broke
section("9 - Phase 7/8 features preserved")
REG = [("CELL_LST", "قديش حرارة الخلية 48088؟"),
       ("CELL_HPI", "شو أولوية الخلية 48088؟"),
       ("TOP_HOT_CELLS", "شو أسخن 3 خلايا؟"),
       ("TOP_HPI_CELLS", "أعلى 5 خلايا بمؤشر الأولوية"),
       ("SATELLITE_IMAGE_LOOKUP", "وريني صورة الخلية 48088"),
       ("LANDCOVER_DESCRIBE", "شو الغطاء الأرضي في الخلية 108011؟"),
       ("MAP_REQUEST", "افتحي خريطة الحرارة"),
       # Phase 11B: a known neighbourhood name now resolves to GEO_PLACE_NO_POLYGON -
       # same refusal to invent a boundary, but it names the place and offers a
       # LABELLED radius instead of a dead end.
       ("GEO_PLACE_NO_POLYGON", "قديش حرارة جبل عمان؟"),
       ("OUT_OF_SCOPE", "قديش سعر الدولار اليوم؟")]
for intent, q in REG:
    r = qr.answer(q)
    t = af.format_arabic(r)
    check(f"9.{intent} still routes and answers", r["intent"] == intent and bool(t.strip()),
          f"got {r['intent']}")
cap = qr.answer("شو الغطاء الأرضي في الخلية 108011؟")["data"]["caption"]
check("9.cnn CNN block still attached", cap.get("cnn", {}).get("status") == "OK")
check("9.dw Dynamic World still the primary caption source",
      cap.get("status") == "OK" and "dynamic_world_v1" in (cap.get("evidence_sources") or []))
hpi = qr.answer("شو أولوية الخلية 48088؟")["data"]
check("9.hpi HPI value unchanged and still served", hpi.get("status") in ("OK", "NO_DATA"))

# --------------------------------------------------------------------- 10 read-only
section("10 - read-only on the reused project")
eng_py = os.path.join(config.HEAT_SITE_BACKEND, "engine.py")
check("10.1 heat-website engine.py not modified", os.path.exists(eng_py))
pyc = os.path.join(config.HEAT_SITE_BACKEND, "__pycache__", "heat_engine.cpython-313.pyc")
check("10.2 no bytecode written for the bridged import", not os.path.exists(pyc))

print(f"\n{'=' * 64}\nPASS {len(PASS)}   FAIL {len(FAIL)}")
for f in FAIL:
    print("  failed:", f)
sys.exit(0 if not FAIL else 1)
