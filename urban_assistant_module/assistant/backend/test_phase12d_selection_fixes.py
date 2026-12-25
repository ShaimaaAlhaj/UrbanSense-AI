# -*- coding: utf-8 -*-
"""Phase 12D fixes - the two defects found while checking «درجة الحرارة بالبلد».

  A. A plain question about a place with no verified boundary was parked correctly,
     but the reply - which asks the user to draw the area - carried no draw buttons.
  B. After an area had been drawn and confirmed, «رسمتها» was answered with
     «لسه ما وصلني تحديد المنطقة», which is false and looks like forgetting.

In process, no server. No engine number is asserted, only which geometry and which
question were used, and that the same area gives the same answer by either route.
"""
import os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import conversation as C
import session_store as S

P = F = 0
def check(name, cond, got=""):
    global P, F
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if cond or not got else "   -> " + str(got)[:120]))
    if cond: P += 1
    else: F += 1

def confirm(sid, ring):
    """What api.py does when the map posts a confirmed selection."""
    st = S.remember(sid, bump_selection_version=True)
    sel = {"kind": "polygon", "ring": ring, "version": st["selection_version"],
           "sid": sid, "made": time.time()}
    S.remember(sid, geo_selection=sel, geo_scope="polygon")
    return C.resume_after_selection(sid)

DOWNTOWN = [[35.9280, 31.9470], [35.9420, 31.9470], [35.9440, 31.9545],
            [35.9330, 31.9575], [35.9270, 31.9530]]
FAR = [[39.0, 33.0], [39.01, 33.0], [39.01, 33.01], [39.0, 33.01]]
LST = re.compile(r"حرارة سطح الأرض:\s*\S*?([\d.]+)")

print("\nA - a parked plain question offers the drawing tools")
print("-" * 80)
sa = S.new_id()
ra = C.ask("درجة الحرارة بالبلد", sa)
check("A.1 downtown has no verified boundary", ra["intent"] == "GEO_PLACE_NO_POLYGON", ra["intent"])
ids = [a.get("id") for a in (ra.get("actions") or [])]
check("A.2 the reply carries the four selection buttons",
      ids == ["draw_polygon", "draw_circle", "pick_point", "cancel"], ids)
check("A.3 the waiting-request chip names the place",
      "البلد" in (ra.get("pending_summary") or ""), ra.get("pending_summary"))
pr = S.get(sa).get("pending_request") or {}
check("A.4 the request is parked as an analysis of the drawn area",
      pr.get("intent") == "GEO_SELECTION_METRIC" and pr.get("place_name_ar") == "البلد", pr)
check("A.5 the chip describes exactly the request that was stored",
      ra.get("pending_summary") == C._pending_summary_ar(pr), ra.get("pending_summary"))
rb = C.ask("قديش الحرارة بماركا؟", S.new_id())
check("A.6 a place WITH a boundary gets an answer and no drawing buttons",
      rb["intent"] == "GEO_PLACE_STATS" and not rb.get("actions"), (rb["intent"], rb.get("actions")))

print("\nB - an area that arrived is never reported as missing")
print("-" * 80)
res = confirm(sa, DOWNTOWN)
check("B.1 confirming the drawing resumes the parked question",
      (res or {}).get("intent") == "GEO_SELECTION_STATS", (res or {}).get("intent"))
r1 = C.ask("رسمتها", sa)
check("B.2 «رسمتها» after a confirmed area is NOT 'no selection arrived'",
      r1["intent"] != "SELECTION_MISSING" and "ما وصلني" not in r1["text"], r1["intent"])
check("B.3 it acknowledges the area and reports on it",
      r1["intent"] == "GEO_SELECTION_STATS" and r1["text"].startswith("وصلني التحديد"),
      r1["text"][:60])
r2 = C.ask("شو درجة الحرارة هون؟", sa)
m1, m2 = LST.search(r1["text"]), LST.search(r2["text"])
check("B.4 the area is still active afterwards", r2["intent"] == "GEO_SELECTION_STATS", r2["intent"])
check("B.5 same area, same number, by either route",
      bool(m1 and m2) and m1.group(1) == m2.group(1),
      (m1 and m1.group(1), m2 and m2.group(1)))

sn = S.new_id()
C.ask("درجة الحرارة بالبلد", sn)
rn = C.ask("رسمتها", sn)
check("B.6 with NO area drawn, the claim is still answered honestly as missing",
      rn["intent"] == "SELECTION_MISSING", rn["intent"])

se = S.new_id()
confirm(se, FAR)
re_ = C.ask("رسمتها", se)
check("B.7 an area with no study cells is reported as received but empty",
      re_["intent"] == "SELECTION_EMPTY" and "وصلني التحديد" in re_["text"],
      (re_["intent"], re_["text"][:60]))

print("\nTOTAL %d/%d   FAIL %d" % (P, P + F, F))
sys.exit(1 if F else 0)
