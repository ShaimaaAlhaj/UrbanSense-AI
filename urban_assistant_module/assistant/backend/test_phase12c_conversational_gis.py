# -*- coding: utf-8 -*-
"""Phase 12C - pending intents, selection events, geographic context, map/chat sync.

Written against the behaviour Phase 12C requires, not against the implementation. It
runs IN PROCESS (no server) so it can inspect the session store directly, and it never
asserts a number the engine produces - only that the right geometry and the right
question were used.
"""
import io, sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True

import conversation as C
import session_store as S
import pending_intent as PI

P = F = 0
FAILED = []

def check(name, cond, got=""):
    global P, F
    if cond:
        P += 1
        print("  PASS  " + name)
    else:
        F += 1
        FAILED.append(name)
        print("  FAIL  " + name + ("   -> " + str(got)[:110] if got else ""))

def section(t):
    print("\n" + t + "\n" + "-" * 86)

HOT = [[36.00, 31.97], [36.06, 31.97], [36.06, 32.01], [36.00, 32.01]]
SMALL = [[36.00, 31.97], [36.02, 31.97], [36.02, 31.98], [36.00, 31.98]]
FAR = [[39.0, 33.0], [39.01, 33.0], [39.01, 33.01], [39.0, 33.01]]

def confirm(sid, ring):
    """What api.py does when the map posts a confirmed selection."""
    st = S.remember(sid, bump_selection_version=True)
    sel = {"kind": "polygon", "ring": ring, "version": st["selection_version"],
           "sid": sid, "made": time.time()}
    S.remember(sid, geo_selection=sel, geo_scope="polygon")
    return C.resume_after_selection(sid)

# =============================================================== 1 - the parked request
section("1 - a question about a place with no boundary is PARKED, not dropped")
sid = S.new_id()
r1 = C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid)
pr = S.get(sid).get("pending_request")
check("1.1 the place is recognised and not averaged", r1["intent"] == "GEO_PLACE_NO_POLYGON", r1["intent"])
check("1.2 the request is stored, not thrown away", bool(pr))
check("1.3 it remembers the intervention that was asked for",
      (pr or {}).get("intervention") == "trees", (pr or {}).get("intervention"))
check("1.4 it remembers the place", (pr or {}).get("place_name_ar") == "أم الحيران",
      (pr or {}).get("place_name_ar"))
check("1.5 it knows what is still missing",
      set((pr or {}).get("missing") or []) == {"geometry", "intensity"}, (pr or {}).get("missing"))
check("1.6 the original wording is kept verbatim",
      (pr or {}).get("question") == "شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران")
check("1.7 the map is told to navigate by itself",
      (r1.get("map") or {}).get("navigate") is True, (r1.get("map") or {}).get("navigate"))
check("1.8 the point is offered as approximate, not as a boundary",
      (r1.get("map") or {}).get("approximate") is True)
check("1.9 drawing tools are offered as buttons",
      [a["id"] for a in (r1.get("actions") or [])]
      == ["draw_polygon", "draw_circle", "pick_point", "cancel"],
      [a.get("id") for a in (r1.get("actions") or [])])

section("2 - the answer is short, and the provenance is kept but folded")
t = r1["text"]
check("2.1 no OpenStreetMap / ODbL / polygon jargon in the main answer",
      not any(w in t.split("<<<DETAILS")[0] for w in ("OpenStreetMap", "ODbL", "مضلّع", "EPSG")),
      t.split("<<<DETAILS")[0][:60])
check("2.2 the scientific provenance is still present, in the details",
      "<<<DETAILS" in t and ("OpenStreetMap" in t or "أمانة عمّان" in t))
check("2.3 the limitation that would mislead if hidden stays in the main answer",
      "مش كحدود رسمية للحي" in t.split("<<<DETAILS")[0])

# ============================================================ 3 - the actual failure
section("3 - «رسمت حدوده ع الخريطة» (the screenshot-2 failure)")
sid3 = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid3)
r3 = C.ask("رسمت حدوده ع الخريطة", sid3)
check("3.1 it is NOT answered with a map layer", r3["intent"] != "MAP_REQUEST", r3["intent"])
check("3.2 it does not pretend a geometry arrived", r3["intent"] == "SELECTION_MISSING", r3["intent"])
check("3.3 it says plainly that no selection has arrived", "ما وصلني تحديد المنطقة" in r3["text"])
for phrase in ("رسمتها", "خلص رسمت", "حددت المنطقة", "اعتمدها", "احسبلي عليها",
               "طبق السيناريو هون", "هاي المنطقة"):
    sidp = S.new_id()
    C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sidp)
    rp = C.ask(phrase, sidp)
    check("3.4 «%s» is read as a selection claim" % phrase,
          rp["intent"] in ("SELECTION_MISSING", "GEO_AREA_SCENARIO", "SCENARIO_NEEDS_INTENSITY"),
          rp["intent"])
sidq = S.new_id()
rq = C.ask("افتحلي طبقة الحرارة على الخريطة", sidq)
check("3.5 a genuine map-layer request still works", rq["intent"] == "MAP_REQUEST", rq["intent"])

# ================================================= 4 - resume without repeating anything
section("4 - confirming the drawing resumes the original question")
sid4 = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid4)
res = confirm(sid4, HOT)
check("4.1 the drawing alone continues the conversation", res is not None)
check("4.2 it asks only for what is still missing",
      (res or {}).get("intent") == "SCENARIO_NEEDS_INTENSITY", (res or {}).get("intent"))
check("4.3 the question is not asked again",
      "ام الحيران" not in (res or {}).get("text", "") or "قديش" in (res or {}).get("text", ""))
check("4.4 the offered intensities come from the engine contract",
      [a.get("value_pp") for a in (res or {}).get("actions", [])][:2] == [3.0, 6.0],
      [a.get("value_pp") for a in (res or {}).get("actions", [])])
r44 = C.ask("3 نقاط مئوية", sid4)
check("4.5 the intensity completes the ORIGINAL request",
      r44["intent"] == "GEO_AREA_SCENARIO", r44["intent"])
first_line = r44["text"].split("\n")[0]
check("4.6 the area is labelled as the user's own study area",
      "منطقة الدراسة اللي حددتها" in first_line
      and "حدود" not in first_line and "حي أم" not in first_line,
      first_line[:80])

section("5 - parameters change, the geometry does not")
r51 = C.ask("طيب لو زدناها 6 نقاط؟", sid4)
check("5.1 a new intensity re-runs on the same area",
      r51["intent"] == "GEO_AREA_SCENARIO", r51["intent"])
check("5.2 the area did not change", "حددتها" in r51["text"])   # Phase 13: neutral form of address
r52 = C.ask("شو درجة الحرارة هون؟", sid4)
check("5.3 a metric question answers over the drawn area",
      r52["intent"] == "GEO_SELECTION_STATS", r52["intent"])
check("5.4 and it is still labelled a selection, not a neighbourhood",
      "مش متوسط حي" in r52["text"] or "تحديدك" in r52["text"], r52["text"][:70])
r53 = C.ask("شو درجة الحرارة بصويلح؟", sid4)
check("5.5 naming another place leaves the selection behind",
      r53["intent"] == "GEO_PLACE_STATS", r53["intent"])

section("6 - a scenario asked AFTER drawing targets the drawing, not the city")
sid6 = S.new_id()
confirm(sid6, HOT)
r6 = C.ask("لو زدنا التشجير شو بصير؟", sid6)
check("6.1 it does not silently run a citywide scenario",
      r6["intent"] != "SCENARIO_RUN", r6["intent"])
check("6.2 it asks for the intensity over that area",
      r6["intent"] == "SCENARIO_NEEDS_INTENSITY", r6["intent"])

# ========================================================== 7 - stale and foreign state
section("7 - no stale, foreign or invented selection is ever used")
sid7 = S.new_id()
other = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid7)
confirm(other, HOT)
r7 = C.ask("رسمت حدوده ع الخريطة", sid7)
check("7.1 another session's geometry is not borrowed",
      r7["intent"] == "SELECTION_MISSING", r7["intent"])
sid72 = S.new_id()
st = S.remember(sid72, bump_selection_version=True)
old_sel = {"kind": "polygon", "ring": HOT, "version": st["selection_version"],
           "sid": sid72, "made": time.time()}
S.remember(sid72, geo_selection=old_sel, geo_scope="polygon")
time.sleep(0.01)
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid72)   # asked AFTER it
r72 = C.ask("رسمت حدوده ع الخريطة", sid72)
check("7.2 a geometry older than the question is refused",
      r72["intent"] == "SELECTION_MISSING", r72["intent"])
sid73 = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid73)
S.reset(sid73)
r73 = C.ask("رسمت حدوده ع الخريطة", sid73)
check("7.3 a reset clears the parked request",
      r73["intent"] == "SELECTION_MISSING" and not S.get(sid73).get("pending_request"),
      r73["intent"])
sid74 = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid74)
res74 = confirm(sid74, FAR)
check("7.4 a polygon with no study cells runs no scenario",
      (res74 or {}).get("intent") == "SELECTION_EMPTY", (res74 or {}).get("intent"))
check("7.5 and it says so instead of returning numbers",
      # Phase 13: the refusal names the reason (outside the study coverage)
      "شبكة الدراسة" in (res74 or {}).get("text", "") and "°م" not in (res74 or {}).get("text", ""))
sid75 = S.new_id()
r75 = C.ask("رسمت المنطقة", sid75)
check("7.6 a selection claim with nothing pending is answered honestly",
      r75["intent"] == "SELECTION_MISSING", r75["intent"])

section("8 - a replaced selection replaces the result too")
sid8 = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid8)
confirm(sid8, HOT)
C.ask("3 نقاط مئوية", sid8)
big = C.ask("شو درجة الحرارة هون؟", sid8)
v1 = S.get(sid8)["selection_version"]
confirm(sid8, SMALL)
small = C.ask("شو درجة الحرارة هون؟", sid8)
v2 = S.get(sid8)["selection_version"]
check("8.1 the selection version advances", v2 > v1, "%s -> %s" % (v1, v2))
check("8.2 the second answer is not the first one reused", big["text"] != small["text"])

section("9 - percent vs percentage points is not silently resolved")
sid9 = S.new_id()
C.ask("شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران", sid9)
confirm(sid9, HOT)
r9 = C.ask("زيديها 10 بالمية", sid9)
check("9.1 an ambiguous unit is asked about, not guessed",
      r9["intent"] == "GEO_SCENARIO_UNIT_AMBIGUOUS", r9["intent"])
check("9.2 and the geometry survives the question",
      bool(S.get(sid9).get("geo_selection")))

section("10 - an intensity given up front is not asked for again")
sid10 = S.new_id()
C.ask("شو بصير لو زدنا التشجير 3 نقاط مئوية بمنطقة ام الحيران؟", sid10)
pr10 = S.get(sid10).get("pending_request")
check("10.1 the stated intensity is captured",
      (pr10 or {}).get("scenario_params", {}).get("amount_pp") == 3.0,
      (pr10 or {}).get("scenario_params"))
res10 = confirm(sid10, HOT)
check("10.2 confirming the area runs it straight away, with no second question",
      (res10 or {}).get("intent") == "GEO_AREA_SCENARIO", (res10 or {}).get("intent"))

section("11 - the page itself")
import re as _re
_html = io.open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "assistant_twin.html"), encoding="utf-8").read()
check("11.1 the legacy map is marked hidden", 'id="maparea" hidden' in _html)
check("11.2 and no author display rule can override that",
      "[hidden]{display:none!important}" in _html)
check("11.3 the legacy map and its handlers are kept, not deleted",
      'data-legacy="1"' in _html and "function selectCell" in _html
      and "مواقع الصور البحثية" in _html)
check("11.4 it can be brought back for research", "function legacyMap" in _html
      and "legacy" in _html)
check("11.5 the cell-number welcome message is gone",
      "عن أي خلية حاب تسأل" not in _html)
check("11.6 the new welcome is in place", "أنا مساعدك الحضري لمدينة عمّان" in _html)
check("11.7 map attribution is untouched",
      "OpenStreetMap" in _html or "attribution" in _html)

print("\n" + "=" * 86)
print("TOTAL %d/%d   FAIL %d" % (P, P + F, F))
for f in FAILED:
    print("  failed: " + f)
