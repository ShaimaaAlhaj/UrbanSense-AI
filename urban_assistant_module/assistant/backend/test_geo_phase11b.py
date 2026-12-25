# -*- coding: utf-8 -*-
"""Phase 11B regression suite: geographic intelligence + the interactive map's data layer.

Run:  python test_geo_phase11b.py      (from assistant/backend)

What it protects, in order of how much damage a regression would do:
  1. The grid itself: 41,524 cells, area conserved, no cell silently dropped or double-counted.
  2. The honesty rules: a circle is never a neighbourhood, a name without a boundary never gets
     an average, East/West Amman is never invented, HPI never averages ineligible cells.
  3. The science that was already there: LST, HPI, tiers, scenario and cell answers unchanged.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True

import answer_formatter as af
import config
import conversation as C
import geo_router as gr
import geo_service as G
import query_router as qr
import session_store as S

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok   " if cond else "  FAIL ") + name + (("  -- " + str(detail)) if detail and not cond else ""))


def section(t):
    print("\n" + t + "\n" + "-" * len(t))


# =============================================================== 1 - the mapping itself
section("1 - cell mapping integrity")
by_cell, by_place, meta = G._mapping()
check("1.1 every one of the 41,524 cells is mapped", len(by_cell) == 41524, len(by_cell))
deg = {}
for c, rs in by_cell.items():
    deg[len(rs)] = deg.get(len(rs), 0) + 1
check("1.2 cells split across at most three boundaries", max(deg) <= 3, deg)
# v1 joined reconstructed squares and found 1,178 split cells; v2 joins the ACTUAL cell
# polygons and finds 1,177 (ten of them triple). The one cell of difference is a square that
# overhung a boundary its real polygon does not reach - v2 is the authoritative join.
check("1.3 1,177 cells straddle a boundary, 10 of them three (actual-polygon join)",
      sum(v for k, v in deg.items() if k > 1) == 1177 and deg.get(3) == 10, deg)
bad = 0
for c, rs in by_cell.items():
    tot = sum(float(r["overlap_fraction"] or 0) for r in rs)
    if abs(tot - 1.0) > 1e-4:
        bad += 1
check("1.4 each cell's overlap fractions sum to 1 (no area created or lost)", bad == 0, bad)
dups = 0
for c, rs in by_cell.items():
    names = [r["district_ar"] for r in rs]
    if len(names) != len(set(names)):
        dups += 1
check("1.5 no cell is counted twice inside the same unit", dups == 0, dups)
total_km2 = sum(float(r["overlap_fraction"] or 0) * float(r["cell_area_m2"] or 0)
                for rs in by_cell.values() for r in rs) / 1e6
check("1.6 total mapped area is the study area (415.24 km2)", abs(total_km2 - 415.24) < 0.5,
      round(total_km2, 3))

# =============================================================== 2 - aggregation
section("2 - area-weighted aggregation")
mk = G.place_stats("liwa|لواء ماركا")
check("2.1 a verified polygon returns OK", mk["status"] == "OK", mk.get("status"))
check("2.2 the weighting is area-based, not a plain cell mean",
      mk["weighting"].startswith("area-weighted"), mk.get("weighting"))
check("2.3 Marka's mean LST is the value verified in Phase 11A (46.20 C)",
      abs(mk["mean_observed_lst_c"] - 46.199) < 0.01, mk["mean_observed_lst_c"])
check("2.4 its area matches the verified coverage (97.13 km2)",
      abs(mk["area_km2"] - 97.1285) < 0.01, mk["area_km2"])
# HPI keeps its own eligibility rule, and says how many cells it left out
# 9,690 not 9,691 since the Phase 11C verification: weights now come from intersecting each
# cell square with the unit's OWN polygon, which drops one cell whose true overlap with Marka
# is under 1 m2. The eligibility RULE is unchanged, and so is the mean (46.199 C).
check("2.5 HPI excludes ineligible cells and reports them",
      mk["n_cells_hpi_excluded"] == 178 and mk["n_cells_hpi_eligible"] == 9690,
      (mk["n_cells_hpi_eligible"], mk["n_cells_hpi_excluded"]))
check("2.6 eligible + excluded equals the cells in the unit",
      mk["n_cells_hpi_eligible"] + mk["n_cells_hpi_excluded"] == mk["n_cells"])
sw = G.place_stats("municipality|صويلح")
check("2.7 a municipality polygon works too (Sweileh 41.93 C)",
      sw["status"] == "OK" and abs(sw["mean_observed_lst_c"] - 41.93) < 0.01,
      sw.get("mean_observed_lst_c"))
check("2.8 a unit's mean sits inside its own min/max",
      sw["min_observed_lst_c"] <= sw["mean_observed_lst_c"] <= sw["max_observed_lst_c"])

# =============================================================== 3 - honesty rules
section("3 - what the assistant refuses to invent")
r = qr.answer("شو الفرق بين عمان الشرقية والغربية؟")
check("3.1 East/West Amman is refused, not estimated",
      r["intent"] == "GEO_EAST_WEST_UNDEFINED" and r["status"] == "NOT_SUPPORTED", r["intent"])
t = af.format_arabic(r)
check("3.2 the refusal says no official boundary exists", "ما في حدّ رسمي" in t)
check("3.3 and offers verified units or a user-drawn comparison instead",
      "وحدتين إداريتين" in t and "ترسم" in t)   # Phase 13: neutral form of address

r = qr.answer("شو حرارة الجبيهة؟")
check("3.4 a name with no polygon is not averaged",
      r["intent"] == "GEO_PLACE_NO_POLYGON" and r["status"] == "CLARIFICATION_REQUIRED",
      r["intent"])
t = af.format_arabic(r)
check("3.5 it says the boundary is missing rather than guessing",
      "حدود الحي الدقيقة مش متوفرة" in t)   # Phase 12C TASK 7 wording; same claim
check("3.6 it offers a radius and labels it as a circle, not a neighbourhood",
      "دائرة" in t and "مش «حي»" in t)

sel = gr.selection_stats("radius", None, lon=35.8819325, lat=32.0097, radius_m=1000)
check("3.7 a radius result is flagged as not-a-neighbourhood",
      sel.get("not_a_neighbourhood") is True and sel["selection"] == "radius")
t = af.format_arabic({"intent": "GEO_SELECTION_STATS", "status": "OK", "data": sel})
check("3.8 and its Arabic says so out loud", "مش متوسط حي" in t)
# Phase 13: a circle IS intersected exactly now, so it may say so; what it must still never
# claim is a verified boundary. (Was: "area-weighted" not in the weighting text.)
check("3.9 a radius never claims a verified boundary it does not have",
      sel["weight_basis"] == "exact_selection" and "drawn shape" in sel["weighting"]
      and sel["selection"] == "radius", sel["weighting"])
far = gr.selection_stats("radius", None, lon=20.0, lat=20.0, radius_m=1000)
check("3.10 a circle with no cells says so instead of returning zero",
      far["status"] == "NO_DATA", far.get("status"))
big = gr.selection_stats("radius", None, lon=35.93, lat=31.95, radius_m=999999)
check("3.11 a radius is capped at the configured maximum",
      big["radius_m"] == config.GEO_RADIUS_MAX_M, big.get("radius_m"))

# =============================================================== 4 - names
section("4 - Arabic and English place-name resolution")
check("4.1 a bare Arabic name resolves to the biggest verified unit of that name",
      G.find_distinct("شو متوسط حرارة ماركا؟")[0]["place"]["key"] == "liwa|لواء ماركا")
check("4.2 the other readings are kept as alternatives, not dropped",
      len(G.find_distinct("شو متوسط حرارة ماركا؟")[0]["alternatives"]) >= 2)
two = G.find_distinct("قارن بين ماركا ووادي السير")
check("4.3 a comparison finds two DIFFERENT places", len(two) == 2
      and two[0]["place"]["key"] != two[1]["place"]["key"],
      [x["place"]["name_ar"] for x in two])
check("4.4 English names work too",
      bool(G.find_distinct("compare Wadi Essier and Marka")), "")
check("4.5 a name we only have a point for carries its coordinates",
      G.find_distinct("عبدون")[0]["place"]["lon"] is not None)
check("4.6 an unknown name returns nothing rather than the nearest thing",
      G.find_distinct("مدينة الرياض السعودية") == [] or
      all(x["place"]["has_polygon"] is False for x in G.find_distinct("مدينة الرياض السعودية")))

# =============================================================== 5 - ranking + comparison
section("5 - ranking and comparison")
rk = G.rank_places("liwa", "lst", 5)
check("5.1 the hottest verified unit is Sahab", rk["ranked"][0]["name_ar"] == "لواء سحاب",
      rk["ranked"][0]["name_ar"])
check("5.2 the ranking is sorted", all(rk["ranked"][i]["value"] >= rk["ranked"][i + 1]["value"]
                                       for i in range(len(rk["ranked"]) - 1)))
check("5.3 units that barely clip the study area are held out and reported",
      len(rk["excluded_small"]) >= 1 and all(x["area_km2"] < G.MIN_RANK_AREA_KM2
                                             for x in rk["excluded_small"]))
cmpd = gr.compare_selections([{"kind": "place", "place_key": "liwa|لواء ماركا"},
                              {"kind": "place", "place_key": "liwa|لواء وادي السير"}])
check("5.4 two verified units compare cleanly", cmpd["status"] == "OK")
check("5.5 the difference is the difference of the two means",
      abs(cmpd["delta"]["lst_difference_c"]
          - (cmpd["groups"][0]["mean_observed_lst_c"]
             - cmpd["groups"][1]["mean_observed_lst_c"])) < 1e-6)
check("5.6 a comparison of verified units is NOT marked user-defined",
      not cmpd.get("user_defined"))
ud = gr.compare_selections([
    {"kind": "polygon", "label_ar": "شرق (تحديد المستخدم)",
     "ring": [[35.94, 31.90], [36.05, 31.90], [36.05, 32.03], [35.94, 32.03]]},
    {"kind": "polygon", "label_ar": "غرب (تحديد المستخدم)",
     "ring": [[35.78, 31.90], [35.89, 31.90], [35.89, 32.03], [35.78, 32.03]]}])
check("5.7 two drawn polygons compare, as the East/West substitute", ud["status"] == "OK")
check("5.8 and that comparison IS marked user-defined", ud.get("user_defined") is True)
t = af.format_arabic({"intent": "GEO_PLACE_COMPARE", "status": "OK", "data": ud})
check("5.9 its Arabic states the grouping is the user's, not official",
      "مش على تقسيم رسمي" in t)
check("5.10 OSM is credited only where an OSM boundary was used",
      "OpenStreetMap" not in t)
check("5.11 a one-sided comparison is refused",
      gr.compare_selections([{"kind": "place", "place_key": "liwa|لواء ماركا"}])["status"]
      == "NOT_SUPPORTED")
check("5.12 a comparison against a name with no boundary is refused, not approximated",
      gr.compare_selections([{"kind": "place", "place_key": "liwa|لواء ماركا"},
                             {"kind": "place", "place_key": "gam_district|الجبيهة"}])["status"]
      == "NOT_SUPPORTED")

# =============================================================== 6 - conversation
section("6 - multi-turn behaviour")
sid = S.new_id()
a1 = C.ask("شو حرارة الجبيهة؟", sid)
a2 = C.ask("اه", sid)
check("6.1 'اه' after a no-boundary offer runs the labelled radius",
      a2["intent"] == "GEO_SELECTION_STATS" and a2["status"] == "OK", a2["intent"])
check("6.2 and the radius answer still says it is not a neighbourhood",
      "مش متوسط حي" in (a2.get("text") or ""))
a3 = C.ask("شو حرارة عبدون بنصف قطر 800 متر؟", S.new_id())
check("6.3 an explicit radius in Arabic is honoured",
      a3["intent"] == "GEO_SELECTION_STATS" and "800" in (a3.get("text") or ""))
# CHANGED IN PHASE 11C (deliberate, not a regression). In 11B this returned place statistics
# with a handful of cell thumbnails attached. Phase 11C TASK 2 requires that an image asked
# for over a WHOLE AREA open with a view of that area plus named options, instead of a set of
# individual cells nobody asked for. So the contract is now the overview menu, and the cells
# arrive only once the person picks one of the options.
a4 = C.ask("ورجيني صور صويلح", S.new_id())
check("6.4 an image asked for over a place opens with an overview of the place, not loose cells",
      a4["intent"] == "GEO_PLACE_IMAGE_MENU" and a4["status"] == "OK"
      and bool(a4.get("overview")) and len(a4.get("views") or []) >= 4,
      a4["intent"])
a4b = C.ask("أحر المواقع بصويلح", S.new_id())
check("6.4b and the cells behind an option all sit inside the boundary",
      a4b["intent"] == "GEO_PLACE_CELLS" and a4b["status"] == "OK"
      and len(a4b.get("rows") or []) > 0
      and all(G.cell_place(r["cell_id"]).get("neighbourhood_ar") == "صويلح"
              for r in a4b["rows"]),
      [r["cell_id"] for r in (a4b.get("rows") or [])])

# =============================================================== 7 - nothing else moved
section("7 - Phase <=11A behaviour is untouched")
r = qr.answer("شو حرارة الخلية 71198؟")
check("7.1 a cell question still goes to the cell engine",
      r["intent"] == "CELL_LST" and r["status"] == "OK", r["intent"])
check("7.2 its value is unchanged (53.80 C)",
      abs(r["data"]["observed_lst_c"] - 53.8) < 0.01, r["data"].get("observed_lst_c"))
r = qr.answer("وين أعلى 5 خلايا حرارة؟")
check("7.3 top-cells is still the cell ranking, not a place ranking",
      r["intent"] == "TOP_HOT_CELLS" and r["status"] == "OK", r["intent"])
r = qr.answer("شو بصير لو زدنا التشجير 3 نقاط مئوية؟")
check("7.4 the scenario engine still answers scenarios",
      r["intent"] == "SCENARIO_RUN", r["intent"])
r = qr.answer("شو الغطاء الأرضي في الخلية 108011؟")
check("7.5 land cover still answers from Dynamic World / CNN",
      r["status"] in ("OK", "CLARIFICATION_REQUIRED"), r["status"])
# the flag really turns the whole layer off
config.GEO_ENABLED = False
try:
    off = qr.answer("شو متوسط حرارة ماركا؟")
    check("7.6 with GEO_ENABLED=0 the layer disappears and Phase 11A answers return",
          not str(off["intent"]).startswith("GEO_"), off["intent"])
finally:
    config.GEO_ENABLED = True

# =============================================================== 8 - map data contracts
section("8 - what the map is served")
check("8.1 the boundary file is present and parses",
      os.path.exists(config.GEO_BOUNDARIES_GEOJSON))
with open(config.GEO_BOUNDARIES_GEOJSON, encoding="utf-8") as f:
    gj = json.load(f)
check("8.2 it holds the 76 verified polygons", len(gj["features"]) == 76, len(gj["features"]))
ov = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "overlays")
check("8.3 the three raster overlays were generated",
      all(os.path.exists(os.path.join(ov, "overlay_%s.png" % k)) for k in ("lst", "hpi", "tier")))
with open(os.path.join(ov, "overlays.json"), encoding="utf-8") as f:
    meta_ov = json.load(f)
check("8.4 the overlay covers every cell", meta_ov["cells"] == 41524, meta_ov.get("cells"))
check("8.5 its bounds are around Amman",
      31.7 < meta_ov["bounds"][0][0] < 32.1 and 35.7 < meta_ov["bounds"][0][1] < 36.2,
      meta_ov["bounds"])
check("8.6 no provider key is baked into anything the page receives",
      not config.MAP_SAT_KEY or config.MAP_SAT_KEY not in json.dumps(meta_ov))
sel = gr.selection_stats("polygon", None,
                         ring=[[35.88, 31.94], [35.92, 31.94], [35.92, 31.97], [35.88, 31.97]])
check("8.7 a drawn polygon returns statistics for the cells inside it",
      sel["status"] == "OK" and sel["n_cells"] > 100, sel.get("n_cells"))
# Phase 13: a line is an INVALID_GEOMETRY, no longer reported as missing data.
check("8.8 a degenerate polygon returns a named refusal, not a crash",
      gr.selection_stats("polygon", None, ring=[[35.9, 31.9]])["status"] == "INVALID_GEOMETRY")
cp = G.cell_place(71198)
check("8.9 a cell can be named for display while keeping its id",
      cp and cp["cell_id"] == 71198 and cp["district_ar"], cp)

print("\n" + "=" * 64 + "\nPASS %d   FAIL %d" % (len(PASS), len(FAIL)))
for f in FAIL:
    print("  failed:", f)
sys.exit(0 if not FAIL else 1)
