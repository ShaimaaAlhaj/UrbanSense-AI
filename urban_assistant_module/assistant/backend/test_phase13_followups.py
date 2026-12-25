# -*- coding: utf-8 -*-
"""Phase 13 regression checks for conversation defects found late in the phase.
Part 1: every place with a boundary, asked fresh and right after another place ("مع" inside "الجامعة").
Part 2: follow-ups that must keep, change or clear the subject."""
import os, re, sys; sys.dont_write_bytecode = True; os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import conversation as C, geo_service as G
ok = bad = 0
def check(name, cond, seen=""):
    global ok, bad
    if cond: ok += 1
    else: bad += 1; print("FAIL", name, "|", seen)
def ask(q, s):
    r = C.ask(q, s); return r["intent"], r.get("place_name_ar"), re.sub("[\u2066-\u2069]", "", r["text"] or "")
seen, places = set(), []
for g in G._gazetteer():
    if g.get("has_polygon") and g["key"] not in seen: seen.add(g["key"]); places.append(g["name_ar"])
for i, p in enumerate(places):
    for j, f in enumerate(("شو حرارة %s؟", "قديش الأولوية الحرارية ب%s؟", "كم نسبة الشجر في %s؟", "كم مساحة %s؟")):
        a = ask(f % p, "f%d-%d" % (i, j)); s = "c%d-%d" % (i, j); ask("شو حرارة %s؟" % ("لواء ناعور" if p != "لواء ناعور" else "لواء سحاب"), s); b = ask(f % p, s)
        check(f % p, a[:2] == b[:2], (a[:2], b[:2]))
T = [ # conversation: (message, intent, text that must be shown)
 [("شو حرارة صويلح؟", "GEO_PLACE_STATS", "41.93"), ("كم سعر الأرض هناك؟", "OUT_OF_SCOPE", ""), ("طيب رجعني للحرارة، قديش الأولوية؟", "GEO_PLACE_STATS", "صويلح")],
 [("شو حرارة صويلح؟", "GEO_PLACE_STATS", ""), ("كم سعر الأرض بماركا؟", "OUT_OF_SCOPE", ""), ("قديش الأولوية؟", "CLARIFICATION_REQUIRED", "")],
 [("لو زدنا التشجير 8 نقاط مئوية بصويلح؟", "GEO_AREA_SCENARIO", "1911"), ("طيب ليش ما طلعت نتيجة؟", "GEO_AREA_SCENARIO", "1911"), ("ليش صفر؟", "GEO_AREA_SCENARIO", "1911")],
 [("شو حرارة صويلح؟", "GEO_PLACE_STATS", ""), ("انسى صويلح، شو حرارة ماركا؟", "GEO_PLACE_STATS", "46.20"), ("انسى كل شي وابدأ من أول", "CONTEXT_RESET", ""), ("وأولويتها؟", "CLARIFICATION_REQUIRED", "")],
 [("قارن بين ماركا وصويلح", "GEO_PLACE_COMPARE", ""), ("طيب والأولوية؟", "GEO_PLACE_COMPARE", "60.75"), ("ونسبة الشجر؟", "GEO_AREA_METRIC", "16.31"), ("وأولويتها؟", "CLARIFICATION_REQUIRED", "ولا «صويلح»")],
 [("شو حرارة ماركا وقديش نسبة الشجر فيها؟", "GEO_AREA_METRIC", "46.20")], [("كم حرارة القويسمة وكم حرارة سحاب؟", "GEO_PLACE_COMPARE", "48.71")]]
for i, t in enumerate(T):
    for q, want, shown in t:
        got = ask(q, "t%d" % i); check(q, got[0] == want and shown in got[2], (got[0], got[2][:90]))
print("PASS %d   FAIL %d" % (ok, bad)); sys.exit(bad > 0)
