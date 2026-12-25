# -*- coding: utf-8 -*-
"""Arabic intent-recognition coverage: does the same question, asked differently, land in the
same place? Two sets:

  SET_A  the 59 phrasings of the original audit - FROZEN. They drove the fixes, so they are
         a regression guard, not evidence of generalisation.
  SET_B  40 paraphrases written AFTER the fixes and never used while changing the parser -
         the independent measure.

A "silent misclassification" is the dangerous case: a confident answer (status OK) to a
DIFFERENT question than the one asked. That count must stay at zero.

Run:  python test_arabic_intent_coverage.py      (from assistant/backend)
Nothing is written; the suite only parses and routes.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import arabic_nlp as anlp
import conversation as C
import intent_classifier
import session_store as S

# ----------------------------------------------------------------- SET A (frozen: the audit)
SET_A = [
 ("CELL_LST", [
    "شو درجة حرارة الخلية 71198؟", "قديش حرارة الخلية 71198؟", "حرارة خلية 71198",
    "كم تبلغ درجة حرارة سطح الأرض في الخلية 71198؟", "الخلية 71198 شو حرارتها؟",
    "بدي حرارة الخلية 71198", "اعطيني درجة الحرارة للخلية رقم 71198",
    "شو وضع الحرارة بالخلية 71198؟", "حرارة السطح بالخلية ٧١١٩٨",
    "gimme the temperature of cell 71198"]),
 ("CELL_OVERVIEW", ["71198", "الخليه 71198", "رقم 71198"]),
 ("CELL_HPI", [
    "شو قيمة HPI للخلية 94235؟", "شو أولوية الخلية 94235؟", "أولوية خلية 94235",
    "قديش مؤشر الأولوية للخلية 94235؟", "الخلية 94235 أولويتها شو؟",
    "هل الخلية 94235 أولوية عالية؟", "وين تصنيف الخلية 94235 بالأولوية؟"]),
 # Phase 11B moved the two "أحر منطقة" phrasings out of this bank on purpose: a question
 # about a منطقة now gets a ranking of VERIFIED administrative units (GEO_TOP_PLACES), which
 # is a better answer than five cells. Everything that names a خلية still lands here.
 ("TOP_HOT_CELLS", [
    "شو أسخن 3 خلايا؟", "وين أعلى 5 خلايا حرارة؟", "أعلى عشر خلايا حرارة",
    "اعطيني أسخن الخلايا", "شو أكثر الخلايا سخونة؟",
    "رتبلي الخلايا حسب الحرارة", "أكثر 5 خلايا حرارة من فضلك",
    "وين بتكون الحرارة أعلى شي؟", "أشد الخلايا حرارة"]),
 ("TOP_HPI_CELLS", [
    "أعلى 5 خلايا بمؤشر الأولوية", "شو أعلى الخلايا أولوية؟", "رتبلي الخلايا حسب HPI",
    "وين أولى المناطق بالتدخل؟", "أهم 5 خلايا للتدخل"]),
 ("SATELLITE_IMAGE_LOOKUP", [
    "وريني صورة الخلية 48088", "بدي أشوف صورة الخلية 48088",
    "في صورة فضائية للخلية 48088؟", "اعرضلي الصورة تبع خلية 48088",
    "صورة القمر الصناعي للخلية 48088", "ممكن صورة للخلية 48088؟"]),
 ("LANDCOVER_DESCRIBE", [
    "شو الغطاء الأرضي في الخلية 108011؟", "شو في بالخلية 108011؟", "وصفلي الخلية 108011",
    "شو طبيعة الأرض بالخلية 108011؟", "الخلية 108011 مبنية ولا خضرا؟",
    "شو نوع الاستخدام بالخلية 108011؟"]),
 ("SCENARIO_RUN", [
    "شو بصير لو زدنا التشجير 3 نقاط مئوية؟", "ماذا لو زرعنا أشجار بنسبة 3 نقاط؟",
    "سيناريو G1", "لو زدنا الغطاء الشجري 3 نقاط شو بصير بالحرارة؟",
    "احسبلي أثر زيادة التشجير 3 نقاط مئوية", "شو تأثير زراعة أشجار 3%؟",
    "جرب تشجير 6 نقاط", "لو عملنا تخضير 3 نقاط مئوية"]),
 ("MAP_REQUEST", [
    "افتحي خريطة الحرارة", "وريني الخريطة", "بدي أشوف خريطة الأولويات",
    "اعرض طبقة الحرارة على الخريطة"]),
]

# ------------------------------------------------- SET B (written after the fixes, held out)
SET_B = [
 ("CELL_LST", [
    "شو سخونة الخلية 86248؟", "درجة حرارة سطح الأرض للخلية 86248 كم؟",
    "الخلية 86248 قديش بتوصل حرارتها؟", "ابغى حرارة الخلية 86248",
    "temperature of cell 86248 please"]),
 ("CELL_OVERVIEW", ["108011", "الرقم 94235", "خليه 48088"]),
 ("CELL_HPI", [
    "شو ترتيب الخلية 71198 بالأولوية الحرارية؟", "الخلية 71198 قديش مؤشرها؟",
    "بدي قيمة المؤشر للخلية 71198", "هاي الخلية 71198 أولويتها عالية ولا لأ؟"]),
 ("TOP_HOT_CELLS", [
    "عطيني أعلى سبع خلايا من ناحية الحرارة", "وين بتتركز السخونة بعمان؟",
    "رتب الخلايا من الأحر للأبرد",
    "شو الخلايا الأشد سخونة بالصيف؟", "بدي قائمة بأسخن الخلايا"]),
 ("GEO_TOP_PLACES", ["وين أحر منطقة بعمان؟", "أكثر منطقة حرارة وين؟",
                    "وين أحر خمس ألوية؟"]),
 ("TOP_HPI_CELLS", [
    "رتبيلي الخلايا حسب الأولوية الحرارية", "وين الخلايا اللي بتستاهل تدخل أول شي؟",
    "أعطيني أهم الخلايا حسب المؤشر", "شو الخلايا اللي لازم نبلش فيها؟"]),
 ("SATELLITE_IMAGE_LOOKUP", [
    "ممكن أشوف الصورة الفضائية للخلية 108011؟", "اعرض صورة سنتينل للخلية 108011",
    "في عندك صورة لهاي الخلية 108011؟", "وريني شكل الخلية 108011 من الفضاء"]),
 ("LANDCOVER_DESCRIBE", [
    "شو موجود بالخلية 48088؟", "احكيلي عن طبيعة الخلية 48088",
    "الخلية 48088 عمران ولا زراعة؟", "شو بتشوف بالخلية 48088؟",
    "وصف الغطاء النباتي بالخلية 48088"]),
 ("SCENARIO_RUN", [
    "لو رفعنا انعكاسية الأسطح 20 نقطة لنصف الأسطح شو بصير؟",
    "جربلي سيناريو أسطح عاكسة 15 نقطة لكل الأسطح",
    "شو أثر زيادة الأشجار 6 نقاط مئوية على الحرارة؟",
    "احسب سيناريو تشجير بمقدار 4 نقاط", "ماذا لو طلينا الأرصفة 10 نقاط لكل الأرصفة؟"]),
 ("MAP_REQUEST", ["ورجيني الخارطة", "افتح طبقة الأولوية على الخارطة",
                  "بدي أشوف الخريطة الحرارية", "اعرض الخريطة من فضلك"]),
]

STATUS_CONFIDENT = ("OK", "NO_DATA")


def run_set(name, battery):
    rows = []
    for expected, qs in battery:
        for q in qs:
            sid = S.new_id()                 # judged alone: no conversational context to lean on
            try:
                r = C.ask(q, sid)
                got, st = r["intent"], r["status"]
            except Exception as e:
                got, st = "ERROR:" + type(e).__name__, "ERROR"
            ok = (got == expected)
            # the dangerous failure: a confident answer to a different question
            silent = (not ok) and st in STATUS_CONFIDENT
            rows.append({"set": name, "expected": expected, "q": q, "got": got,
                         "status": st, "ok": ok, "silent": silent})
    return rows


def report(name, rows):
    n = len(rows)
    good = sum(1 for r in rows if r["ok"])
    silent = [r for r in rows if r["silent"]]
    asked = [r for r in rows if not r["ok"] and not r["silent"]]
    print(f"\n{name}: {good}/{n} ({100*good/n:.0f}%)   "
          f"silent misclassifications: {len(silent)}   asked/refused instead: {len(asked)}")
    by = {}
    for r in rows:
        b = by.setdefault(r["expected"], [0, 0])
        b[0] += 1
        b[1] += 1 if r["ok"] else 0
    for k in sorted(by):
        tot, g = by[k]
        print(f"    {k:24s} {g}/{tot}" + ("" if g == tot else "   <-- gap"))
    for r in silent:
        print(f"    SILENT  want {r['expected']} got {r['got']} [{r['status']}]  <-  {r['q']}")
    for r in asked:
        print(f"    ASKED   want {r['expected']} got {r['got']} [{r['status']}]  <-  {r['q']}")
    return good, n, len(silent)


print("=" * 86)
print("Arabic intent-recognition coverage")
print("backend:", intent_classifier.status()["backend"],
      "| intents:", len(anlp.INTENTS))
print("=" * 86)

ra = run_set("SET_A (frozen audit)", SET_A)
rb = run_set("SET_B (unseen paraphrases)", SET_B)
ga, na, sa = report("SET_A  frozen audit set", ra)
gb, nb, sb = report("SET_B  unseen, independent", rb)

print("\n" + "-" * 86)
extra = []
# structural guards: these are the defect classes behind the original failures
unreachable = anlp.unreachable_keywords()
extra.append(("every keyword bank entry is reachable after normalization",
              unreachable == [], str(unreachable[:3])))
extra.append(("a bare cell id is validated, not assumed",
              C.ask("999999", S.new_id())["status"] != "OK", ""))
extra.append(("the classifier seam is in place for a future model backend",
              hasattr(intent_classifier, "register_backend")
              and intent_classifier.status()["backend"] == "rules", ""))
sid = S.new_id()
C.ask("شو أسخن 3 خلايا؟", sid)
ctx = C.ask("ورجيني صورهم", sid)
extra.append(("conversational context still resolves after the NLU changes",
              ctx["intent"] == "MULTI" and len(ctx["images"]) == 3, str(ctx["intent"])))
mi = C.ask("وريني صور الخلايا 48088 و71198 وشو حرارتهم وأولويتهم", S.new_id())
extra.append(("multi-intent still composes",
              len(mi["images"]) == 2 and "HPI" in mi["text"], ""))
for label, cond, det in extra:
    print(("  PASS  " if cond else "  FAIL  ") + label + ("" if cond else f"   [{det}]"))

total_good, total_n = ga + gb, na + nb
total_silent = sa + sb
struct_fail = sum(1 for _, c, _ in extra if not c)
print("-" * 86)
print(f"TOTAL {total_good}/{total_n} ({100*total_good/total_n:.0f}%)   "
      f"silent misclassifications: {total_silent}   structural checks failed: {struct_fail}")
sys.exit(0 if (total_silent == 0 and struct_fail == 0 and total_good == total_n) else 1)
