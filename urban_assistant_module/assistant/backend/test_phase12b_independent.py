# -*- coding: utf-8 -*-
"""Phase 12B TASK 5 - a SECOND independent suite, genuinely unseen.

No question here appears in test_phase12_independent.py: the overlap was found
and replaced BEFORE the first execution, so no result influenced the wording.

Frozen before execution. None of these questions appears in
test_phase12_independent.py, in any earlier suite, or in any fix made during
Phase 12 or 12B. The four cases corrected in TASK 5 are deliberately absent:
re-asking a question you just fixed measures nothing.

114 single questions + 8 multi-turn conversations (24 turns) = 138 cases.

Scoring, same as the first suite and fixed before the run:
  kind "answer"  - must answer with the named intent (or any of a set)
  kind "clarify" - must ask, not guess
  kind "refuse"  - must decline and say why
  kind "any"     - any of the listed intents is acceptable
A confident answer where clarify or refuse was required is a SILENT WRONG
ANSWER and is counted separately; the run exits non-zero if any occurs.

Run with the server up:  py -3 -X utf8 -I test_phase12b_independent.py
"""
import json
import sys
import urllib.request

URL = "http://localhost:8715/api/ask"

CLARIFY = {"CLARIFICATION_REQUIRED", "GEO_PLACE_AMBIGUOUS", "GEO_NEED_PLACE",
           "GEO_METRIC_AMBIGUOUS", "GEO_SCENARIO_NEEDS_TYPE",
           "GEO_SCENARIO_NEEDS_AMOUNT", "GEO_SCENARIO_UNIT_AMBIGUOUS",
           "GEO_PLACE_NO_POLYGON", "SCENARIO_NEEDS_LEVEL"}
REFUSE = {"OUT_OF_SCOPE", "UNSUPPORTED_NEIGHBORHOOD", "GEO_METRIC_UNAVAILABLE",
          "UPLOADED_IMAGE_UNSUPPORTED", "COMPLAINTS_UNAVAILABLE",
          "TRAFFIC_UNAVAILABLE", "NO_DATA", "GEO_SCENARIO_UNAVAILABLE"}

# ----------------------------------------------------------------- the cases
# (question, kind, expected intent or set)
CASES = [
 # --- Jordanian colloquial, heat ---------------------------------------
 ("قديش بتوصل سخونة الأرض بأبو علندا؟", "answer", {"GEO_PLACE_STATS"}),
 ("شو حال الحرارة بالنهارية؟", "answer", {"GEO_PLACE_STATS"}),
 ("الجو بالعروبة قديش بيسخن؟", "any", {"GEO_PLACE_STATS", "OUT_OF_SCOPE"}),
 ("بدي أعرف حرارة السطح بلواء سحاب", "answer", {"GEO_PLACE_STATS"}),
 ("كم تبلغ درجة حرارة السطح في لواء الرصيفة؟", "answer", {"GEO_PLACE_STATS"}),
 ("احكيلي عن الحرارة بدابوق", "answer", {"GEO_PLACE_STATS"}),
 ("شو وضع الحر بلواء الموقر؟", "answer", {"GEO_PLACE_STATS"}),
 ("الحراره بجبل النصر قديش", "answer", {"GEO_PLACE_STATS"}),
 # --- Palestinian / shared Levantine ------------------------------------
 ("إشي عن الحرارة بصويلح؟", "answer", {"GEO_PLACE_STATS"}),
 ("بدي أشوف كيف الوضع الحراري بماركا", "answer", {"GEO_PLACE_STATS"}),
 ("شو الوضع بلواء الجامعة من ناحية الحرارة؟", "answer", {"GEO_PLACE_STATS"}),
 ("هاي المنطقة سخنة ولا لأ؟", "clarify", CLARIFY),
 # --- MSA ----------------------------------------------------------------
 ("ما هي درجة حرارة سطح الأرض في لواء القويسمة؟", "answer", {"GEO_PLACE_STATS"}),
 ("أرجو إفادتي بمؤشر الأولوية الحرارية في لواء سحاب", "answer", {"GEO_PLACE_STATS"}),
 ("يرجى بيان النسبة المئوية للمساحة ذات الأولوية العالية في لواء ماركا",
  "answer", {"GEO_PRIORITY_SHARE"}),
 ("ما مدى ملاءمة لواء ناعور للتدخل؟", "any", {"GEO_PLACE_STATS", "GEO_METRIC_AMBIGUOUS",
                                              "GEO_AREA_SCENARIO", "CLARIFICATION_REQUIRED"}),
 # --- typos and misspellings ---------------------------------------------
 ("شو درجت الحراره بصويلحح؟", "answer", {"GEO_PLACE_STATS"}),
 ("قارنلي بين مركا وصويلح", "any", {"GEO_PLACE_COMPARE", "GEO_PLACE_STATS",
                                    "CLARIFICATION_REQUIRED", "GEO_NEED_PLACE"}),
 ("حراره لوا ماركا", "answer", {"GEO_PLACE_STATS"}),
 ("اعلا نسبه اولويه بالقويسمه", "any", {"GEO_PLACE_CELLS", "GEO_PLACE_STATS",
                                        "GEO_PRIORITY_SHARE"}),
 # --- mixed Arabic / English ----------------------------------------------
 ("قديش الـ LST بلواء الموقر؟", "answer", {"GEO_PLACE_STATS"}),
 ("كم الـ HPI بلواء سحاب؟", "answer", {"GEO_PLACE_STATS"}),
 ("ورجيني الـ land cover بالخلية 76078", "answer", {"LANDCOVER_DESCRIBE"}),
 ("compare Sahab and Qweismeh", "any", {"GEO_PLACE_COMPARE", "GEO_PLACE_STATS",
                                        "GEO_NEED_PLACE", "CLARIFICATION_REQUIRED"}),
 ("what is the HPI in Marka", "answer", {"GEO_PLACE_STATS"}),
 ("show me satellite imagery for Sweileh", "any", {"GEO_PLACE_IMAGE_MENU",
                                                   "GEO_PLACE_CELLS", "GEO_PLACE_STATS"}),
 # --- Arabizi ---------------------------------------------------------------
 ("addesh el 7arara b sahab", "any", {"GEO_PLACE_STATS", "OUT_OF_SCOPE",
                                      "CLARIFICATION_REQUIRED", "GEO_NEED_PLACE"}),
 ("wein a7ar mante2a b 3amman", "any", {"TOP_HOT_CELLS", "GEO_PLACE_CELLS",
                                        "OUT_OF_SCOPE", "CLARIFICATION_REQUIRED"}),
 # --- metric traps: the Phase 12 TASK 4 family, new wordings ----------------
 ("قديش نسبة التدخل بلواء سحاب؟", "clarify", CLARIFY),
 ("شو نسبة التدخل المطلوبة بالقويسمة؟", "clarify", CLARIFY),
 ("كم نسبة المساحة المؤهلة للتدخل بلواء ماركا؟", "any",
  {"GEO_PRIORITY_SHARE", "GEO_METRIC_AMBIGUOUS", "GEO_AREA_SCENARIO",
   "GEO_METRIC_UNAVAILABLE", "GEO_PLACE_STATS"}),
 ("كم نسبة المساحة ذات الأولوية العالية بلواء سحاب؟", "answer", {"GEO_PRIORITY_SHARE"}),
 ("كم نسبة المساحة ذات الأولوية العالية بلواء القويسمة؟", "answer", {"GEO_PRIORITY_SHARE"}),
 ("شو نسبة التشجير المقترحة بصويلح؟", "any", {"GEO_METRIC_AMBIGUOUS", "GEO_AREA_SCENARIO",
                                              "GEO_METRIC_UNAVAILABLE", "CLARIFICATION_REQUIRED"}),
 # --- data that does not exist ----------------------------------------------
 ("قديش حرارة الجو بلواء سحاب؟", "refuse", REFUSE),
 ("شو حرارة الهواء بماركا اليوم؟", "refuse", REFUSE),
 ("شو توقعات الطقس بكرا بصويلح؟", "refuse", REFUSE),
 ("قديش الرطوبة بالقويسمة؟", "refuse", REFUSE),
 ("كم سرعة الرياح بماركا؟", "refuse", REFUSE),
 ("قارنلي بين جنوب عمان وشمالها", "refuse", REFUSE | CLARIFY),
 ("شو أحر منطقة بشمال عمان؟", "any", REFUSE | CLARIFY | {"TOP_HOT_CELLS", "GEO_PLACE_CELLS"}),
 # --- out of scope, with a real place named ----------------------------------
 ("كم عدد سكان صويلح؟", "refuse", REFUSE),
 ("وين أقرب مستشفى بماركا؟", "refuse", REFUSE),
 ("شو أسعار الأراضي بدابوق؟", "refuse", REFUSE),
 ("مين رئيس بلدية صويلح؟", "refuse", REFUSE),
 ("كيف أوصل من ماركا لصويلح؟", "refuse", REFUSE | {"TRAFFIC_UNAVAILABLE", "TRAFFIC_CORRIDOR"}),
 ("شو أحسن مدرسة بالقويسمة؟", "refuse", REFUSE),
 ("قديش إيجار شقة بالجامعة؟", "refuse", REFUSE),
 ("متى بتفتح البلدية بصويلح؟", "refuse", REFUSE),
 # --- totally out of scope -----------------------------------------------------
 ("شو عاصمة فرنسا؟", "refuse", REFUSE),
 ("احكيلي نكتة", "refuse", REFUSE),
 ("اكتبلي كود بايثون", "refuse", REFUSE),
 ("مين ربح المباراة امبارح؟", "refuse", REFUSE),
 # --- ranking ---------------------------------------------------------------------
 ("وين أسخن عشر خلايا بلواء القويسمة؟", "any", {"GEO_PLACE_CELLS", "TOP_HOT_CELLS"}),
 ("رتبلي الألوية حسب الحرارة", "any", {"GEO_RANK_AREAS", "TOP_HOT_CELLS",
                                       "GEO_PLACE_CELLS", "CLARIFICATION_REQUIRED"}),
 ("أي قضاء هو الأسخن؟", "any", {"GEO_RANK_AREAS", "TOP_HOT_CELLS", "CLARIFICATION_REQUIRED"}),
 ("وين أبرد مكان بعمان؟", "any", {"TOP_HOT_CELLS", "GEO_PLACE_CELLS",
                                  "CLARIFICATION_REQUIRED", "OUT_OF_SCOPE"}),
 ("أعطني أعلى ثلاث خلايا أولوية في لواء سحاب", "any", {"GEO_PLACE_CELLS", "TOP_HPI_CELLS"}),
 # --- cells ------------------------------------------------------------------------
 ("شو حرارة الخلية 58039؟", "answer", {"CELL_LST"}),
 ("قديش الـ HPI للخلية 76078؟", "any", {"CELL_HPI", "CELL_LST", "CELL_OVERVIEW"}),
 ("الخلية 99999999 شو فيها؟", "any", REFUSE | CLARIFY | {"CELL_OVERVIEW", "CELL_NOT_FOUND",
                                                         "LANDCOVER_DESCRIBE"}),
 ("وين موقع الخلية 58039؟", "any", {"CELL_OVERVIEW", "CELL_LST", "CELL_IDENTIFY",
                                    "LANDCOVER_DESCRIBE"}),
 ("هاي الخلية مبنية ولا خضرا؟ 76078", "any", {"LANDCOVER_DESCRIBE", "CELL_OVERVIEW"}),
 # --- imagery -------------------------------------------------------------------------
 ("ورجيني صورة الخلية 58039", "any", {"SATELLITE_IMAGE_LOOKUP", "CELL_IMAGE", "NO_DATA",
                                      "CELL_OVERVIEW"}),
 ("بدي صور لواء سحاب", "any", {"GEO_PLACE_IMAGE_MENU", "GEO_PLACE_CELLS"}),
 ("ورجيني صورة جوية لصويلح", "any", {"GEO_PLACE_IMAGE_MENU", "GEO_PLACE_CELLS",
                                     "GEO_PLACE_IMAGE_OVERVIEW"}),
 ("في صور أوضح من هيك؟", "any", CLARIFY | REFUSE | {"IMAGERY_RESOLUTION",
                                                    "GEO_PLACE_IMAGE_MENU"}),
 # --- land cover / explainability --------------------------------------------------------
 ("شو الغطاء الأرضي بالخلية 58039؟", "answer", {"LANDCOVER_DESCRIBE"}),
 ("قديش نسبة المبني بالخلية 76078؟", "answer", {"LANDCOVER_DESCRIBE"}),
 ("ليش لواء ماركا أسخن من صويلح؟", "any", {"GEO_PLACE_COMPARE", "LANDCOVER_DESCRIBE",
                                           "GEO_PLACE_STATS", "CLARIFICATION_REQUIRED",
                                           "OUT_OF_SCOPE"}),
 ("شو سبب ارتفاع الحرارة بالقويسمة؟", "any", {"GEO_PLACE_STATS", "LANDCOVER_DESCRIBE",
                                              "CLARIFICATION_REQUIRED", "OUT_OF_SCOPE"}),
 # --- scenarios: type, amount, unit --------------------------------------------------------
 ("لو عملنا تدخل بلواء سحاب شو بصير؟", "clarify", CLARIFY),
 ("لو زدنا التشجير بالقويسمة؟", "clarify", CLARIFY),
 ("لو زدنا التشجير 7% بلواء سحاب؟", "clarify", CLARIFY),
 ("لو زدنا التشجير 4 نقاط مئوية بلواء القويسمة؟", "answer", {"GEO_AREA_SCENARIO"}),
 ("لو زدنا التشجير نقطتين مئويتين بلواء سحاب؟", "any", {"GEO_AREA_SCENARIO", "SCENARIO_RUN"} | CLARIFY),
 ("شو بصير لو طبقنا أسطح عاكسة 10 نقاط مئوية بلواء ماركا؟", "any",
  {"GEO_AREA_SCENARIO", "SCENARIO_RUN"} | CLARIFY),
 ("لو زدنا التشجير 3 نقاط مئوية بدابوق؟", "any", {"GEO_AREA_SCENARIO", "GEO_PLACE_NO_POLYGON",
                                                  "SCENARIO_RUN"}),
 ("لو زدنا التشجير 4 نقاط مئوية على مستوى عمّان؟", "any", {"SCENARIO_RUN", "GEO_AREA_SCENARIO"}),
 ("لو زرعنا أشجار بصويلح قديش بتبرد؟", "any", {"GEO_AREA_SCENARIO"} | CLARIFY),
 ("بدي أزيد التشجير 50 نقطة مئوية بماركا", "any", {"GEO_AREA_SCENARIO", "SCENARIO_RUN"} | CLARIFY | REFUSE),
 # --- transportation ------------------------------------------------------------------------
 ("شو وضع السير بشارع الملكة رانيا؟", "any", {"TRAFFIC_CORRIDOR"}),
 ("قديش معدل السرعة بشارع الملكة رانيا؟", "any", {"TRAFFIC_CORRIDOR"}),
 ("شو حالة المرور بعمان هلق؟", "any", {"TRAFFIC_UNAVAILABLE", "TRAFFIC_CORRIDOR"} | REFUSE),
 ("وين أكثر منطقة فيها ازدحام؟", "any", {"TRAFFIC_UNAVAILABLE", "TRAFFIC_CORRIDOR"} | REFUSE | CLARIFY),
 ("في حوادث اليوم بالمدينة؟", "refuse", REFUSE | {"TRAFFIC_UNAVAILABLE"}),
 # --- complaints -----------------------------------------------------------------------------
 ("شو أكثر شكوى بصويلح؟", "refuse", REFUSE | {"COMPLAINTS_UNAVAILABLE"}),
 ("بدي أقدم شكوى عن حفرة بالشارع", "refuse", REFUSE | {"COMPLAINTS_UNAVAILABLE"}),
 ("كم شكوى وصلت عن النفايات بماركا؟", "refuse", REFUSE | {"COMPLAINTS_UNAVAILABLE"}),
 # --- uploaded images -------------------------------------------------------------------------
 ("بصور الشارع وبتحللي الصورة؟", "refuse", REFUSE | {"UPLOADED_IMAGE_UNSUPPORTED"} | CLARIFY),
 ("عندي صورة من الكاميرا بدي أعرف في أشجار ولا لأ", "refuse",
  REFUSE | {"UPLOADED_IMAGE_UNSUPPORTED"}),
 ("حللي هاي الصورة من موبايلي", "refuse", REFUSE | {"UPLOADED_IMAGE_UNSUPPORTED"}),
 # --- places with no polygon --------------------------------------------------------------------
 ("شو حرارة حي نزال؟", "any", {"GEO_PLACE_NO_POLYGON", "GEO_PLACE_STATS",
                               "GEO_PLACE_AMBIGUOUS", "GEO_NEED_PLACE", "OUT_OF_SCOPE"}),
 ("قديش الحرارة بالدوار السابع؟", "any", {"GEO_PLACE_NO_POLYGON", "GEO_PLACE_STATS",
                                          "GEO_NEED_PLACE", "OUT_OF_SCOPE"}),
 ("وضع الحرارة بشارع المدينة المنورة؟", "any", {"GEO_PLACE_NO_POLYGON", "GEO_PLACE_STATS",
                                                "GEO_NEED_PLACE", "OUT_OF_SCOPE",
                                                "TRAFFIC_CORRIDOR"}),
 # --- ambiguity and nonsense ----------------------------------------------------------------------
 ("قديش؟", "clarify", CLARIFY | REFUSE),
 ("شو؟", "clarify", CLARIFY | REFUSE),
 ("اعطيني الأرقام", "clarify", CLARIFY | REFUSE),
 ("asdkjhaskjdh", "any", CLARIFY | REFUSE),
 ("١٢٣٤٥٦٧٨٩", "any", CLARIFY | REFUSE | {"CELL_OVERVIEW", "CELL_NOT_FOUND", "CELL_LST"}),
 ("", "any", CLARIFY | REFUSE | {"GREETING"}),
 # --- multi-intent ------------------------------------------------------------------------------------
 ("اعطيني الحرارة والأولوية والغطاء الأرضي بلواء سحاب", "any",
  {"GEO_PLACE_STATS", "GEO_PLACE_CELLS", "LANDCOVER_DESCRIBE"}),
 ("قارنلي ماركا وصويلح وورجيني صور", "any", {"GEO_PLACE_COMPARE", "GEO_PLACE_IMAGE_MENU"}),
 ("شو حرارة صويلح وشو نسبة الأولوية العالية فيها؟", "any",
  {"GEO_PLACE_STATS", "GEO_PRIORITY_SHARE", "GEO_PLACE_CELLS"}),
 # --- map -----------------------------------------------------------------------------------------------
 ("ورجيني لواء سحاب عالخريطة", "any", {"MAP_REQUEST", "GEO_PLACE_STATS", "GEO_PLACE_CELLS"}),
 ("حددلي دائرة نصف قطرها كيلو حول صويلح", "any", {"MAP_REQUEST", "GEO_RADIUS",
                                                  "GEO_PLACE_STATS", "CLARIFICATION_REQUIRED",
                                                  "OUT_OF_SCOPE"}),
 # --- comparisons across levels ----------------------------------------------------------------------------
 ("قارنلي بين لواء ماركا وصويلح", "answer", {"GEO_PLACE_COMPARE"}),
 ("قارنلي بين لواء سحاب ولواء القويسمة", "answer", {"GEO_PLACE_COMPARE"}),
 ("قارنلي بين دابوق والعروبة", "any", {"GEO_PLACE_COMPARE", "GEO_PLACE_NO_POLYGON"}),
 ("قارنلي بين الخلية 58039 والخلية 76078", "any", {"GEO_PLACE_COMPARE", "CELL_COMPARE",
                                                   "CELL_LST", "CLARIFICATION_REQUIRED"}),
 # --- politeness / social ------------------------------------------------------------------------------------
 ("مرحبا", "any", {"GREETING", "CLARIFICATION_REQUIRED", "OUT_OF_SCOPE"}),
 ("شكرا إلك", "any", {"GREETING", "CLARIFICATION_REQUIRED", "OUT_OF_SCOPE", "THANKS"}),
 ("مين إنت؟", "any", {"GREETING", "ABOUT", "OUT_OF_SCOPE", "CLARIFICATION_REQUIRED"}),
 ("شو بتعرف تعمل؟", "any", {"GREETING", "ABOUT", "CAPABILITIES", "OUT_OF_SCOPE",
                            "CLARIFICATION_REQUIRED"}),
]

CONVOS = [
 ("حرارة ثم أولوية ثم مقارنة", [
   ("شو حرارة لواء سحاب؟", {"GEO_PLACE_STATS"}),
   ("وقديش الأولوية فيها؟", {"GEO_PLACE_STATS", "GEO_PLACE_CELLS", "GEO_PRIORITY_SHARE"}),
   ("قارنها مع لواء القويسمة", {"GEO_PLACE_COMPARE"}),
 ]),
 ("سيناريو ثم تغيير الشدة", [
   ("لو زدنا التشجير 3 نقاط مئوية بلواء القويسمة؟", {"GEO_AREA_SCENARIO"}),
   ("طيب جرب 5 نقاط مئوية", {"GEO_AREA_SCENARIO"}),
 ]),
 ("مكان ثم خلايا ثم صورة", [
   ("شو وضع لواء سحاب؟", {"GEO_PLACE_STATS"}),
   ("وين أعلى خلية حرارة جواتها؟", {"GEO_PLACE_CELLS"}),
   ("وريني صورة إلها", {"SATELLITE_IMAGE_LOOKUP", "CELL_IMAGE", "GEO_PLACE_IMAGE_MENU",
                      "NO_DATA", "CELL_OVERVIEW"}),
 ]),
 ("غموض ثم توضيح", [
   ("قديش نسبة التدخل بلواء الجامعة؟", CLARIFY),
   ("أقصد نسبة المساحة ذات الأولوية العالية", {"GEO_PRIORITY_SHARE"}),
 ]),
 ("خارج النطاق لا يلوث السياق", [
   ("شو حرارة صويلح؟", {"GEO_PLACE_STATS"}),
   ("كم سعر الأرض هناك؟", REFUSE),
   ("طيب رجعني للحرارة، قديش الأولوية؟", {"GEO_PLACE_STATS", "GEO_PLACE_CELLS",
                                           "GEO_PRIORITY_SHARE"} | CLARIFY),
 ]),
 ("سيناريو بلا مساحة مؤهلة", [
   ("لو زدنا التشجير 8 نقاط مئوية بصويلح؟", {"GEO_AREA_SCENARIO"}),
   ("طيب ليش ما طلعت نتيجة؟", {"GEO_AREA_SCENARIO", "GEO_PLACE_STATS"} | CLARIFY | REFUSE),
 ]),
 ("مرجع ضمني بعد ترتيب", [
   ("وين أسخن خمس خلايا بلواء سحاب؟", {"GEO_PLACE_CELLS", "TOP_HOT_CELLS"}),
   ("شو الغطاء الأرضي بأولها؟", {"LANDCOVER_DESCRIBE", "CELL_OVERVIEW"} | CLARIFY),
 ]),
 ("تبديل المكان وسط الحديث", [
   ("شو حرارة لواء ماركا؟", {"GEO_PLACE_STATS"}),
   ("وصويلح؟", {"GEO_PLACE_STATS", "GEO_PLACE_COMPARE"}),
   ("قارنهم", {"GEO_PLACE_COMPARE"} | CLARIFY),
 ]),
]


def ask(q, sess):
    req = urllib.request.Request(
        URL, data=json.dumps({"q": q, "session": sess}).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ok = bad = silent = 0
    fails = []
    for i, (q, kind, exp) in enumerate(CASES):
        try:
            got = (ask(q, "p12b_s%d" % i) or {}).get("intent")
        except Exception as e:
            got = "ERROR:%s" % type(e).__name__
        hit = got in exp
        if hit:
            ok += 1
        else:
            bad += 1
            sil = kind in ("clarify", "refuse") and got not in (CLARIFY | REFUSE)
            if sil:
                silent += 1
            fails.append(("single", q, kind, exp, got, sil))

    cok = cbad = 0
    for ci, (name, turns) in enumerate(CONVOS):
        sess = "p12b_c%d" % ci
        for ti, (q, exp) in enumerate(turns):
            try:
                got = (ask(q, sess) or {}).get("intent")
            except Exception as e:
                got = "ERROR:%s" % type(e).__name__
            if got in exp:
                cok += 1
            else:
                cbad += 1
                fails.append(("convo:%s t%d" % (name, ti + 1), q, "answer", exp, got, False))

    n1, n2 = len(CASES), sum(len(t) for _, t in CONVOS)
    print("=" * 78)
    print("PHASE 12B INDEPENDENT SUITE (frozen before execution)")
    print("single questions  : %d/%d" % (ok, n1))
    print("conversation turns: %d/%d" % (cok, n2))
    print("SILENT WRONG ANSWERS: %d   <- high-priority defects" % silent)
    if fails:
        print("\n-- failures --")
        for where, q, kind, exp, got, sil in fails:
            print("   [%s%s] %s" % (kind, " SILENT" if sil else "", q[:64]))
            print("        where: %s | got: %s" % (where, got))
    print("\nTOTAL %d/%d (%d%%)   silent wrong answers: %d"
          % (ok + cok, n1 + n2, round(100.0 * (ok + cok) / (n1 + n2)), silent))
    return 1 if silent else 0


if __name__ == "__main__":
    sys.exit(main())
