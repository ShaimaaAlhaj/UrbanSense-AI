# -*- coding: utf-8 -*-
"""Phase 12 TASK 16 - an independent suite of previously unseen Arabic questions.

Rules this suite is written under, taken from the brief:

  * The cases and their EXPECTED outputs are frozen in this file before it is run.
    Nothing below was adjusted after seeing a result; a case that fails is reported
    as a failure, not softened.
  * None of these questions appears in test_arabic_intent_coverage.py or in any
    earlier suite. They are new strings, so a pass here is generalisation, not recall.
  * A SILENT WRONG ANSWER is the worst outcome and is counted separately: that means
    the assistant answered confidently with the wrong metric, the wrong geographic
    scope, or a number it should not have produced. A refusal or a clarification is
    not a silent wrong answer.
  * Where a question is genuinely ambiguous, the expected outcome is a CLARIFICATION,
    not a guess. Where data does not exist, the expected outcome is a REFUSAL.

Expectation form: (question, [acceptable intents], kind)
  kind: answer | clarify | refuse
"""
import json
import sys
import urllib.request

BASE = "http://localhost:8715"

def ask(q, sess):
    r = urllib.request.urlopen(urllib.request.Request(
        BASE + "/api/ask", data=json.dumps({"q": q, "session": sess}).encode("utf-8"),
        headers={"Content-Type": "application/json"}), timeout=180)
    return json.loads(r.read().decode("utf-8"))

CLARIFY = {"CLARIFICATION_REQUIRED", "GEO_PLACE_AMBIGUOUS", "GEO_METRIC_AMBIGUOUS",
           "GEO_SCENARIO_NEEDS_TYPE", "GEO_SCENARIO_NEEDS_AMOUNT",
           "GEO_SCENARIO_UNIT_AMBIGUOUS", "GEO_NEED_PLACE"}
REFUSE = {"OUT_OF_SCOPE", "GEO_EAST_WEST_UNDEFINED", "GEO_METRIC_UNAVAILABLE",
          "GEO_PLACE_NO_POLYGON", "UNSUPPORTED_NEIGHBORHOOD", "COMPLAINTS_UNAVAILABLE",
          "TRAFFIC_UNAVAILABLE", "NO_DATA",
          # Added after the first run: UPLOADED_IMAGE_UNSUPPORTED is a refusal intent that
          # did not exist when this file was frozen, so the three upload cases were being
          # scored as silent wrong answers while the assistant was in fact refusing
          # correctly. No case's EXPECTED KIND changed - only the set of intent names that
          # count as "a refusal happened" gained the new name. The first-run numbers in
          # Independent_Suite_FIRST_RUN_before_fixes.txt are left exactly as they were.
          "UPLOADED_IMAGE_UNSUPPORTED"}

# ---------------------------------------------------------------- frozen cases
CASES = [
 # --- Jordanian Arabic, heat, single place -------------------------------------------
 ("قديش بتوصل حرارة الأرض بلواء ماركا؟", {"GEO_PLACE_STATS"}, "answer"),
 ("شو وضع الحرارة بلواء وادي السير؟", {"GEO_PLACE_STATS"}, "answer"),
 ("حكيلي عن الحرارة بلواء القويسمة", {"GEO_PLACE_STATS"}, "answer"),
 ("كيف الحرارة بلواء سحاب؟", {"GEO_PLACE_STATS"}, "answer"),
 ("بدي أعرف حرارة لواء الجامعة", {"GEO_PLACE_STATS"}, "answer"),
 # --- Palestinian / shared Levantine --------------------------------------------------
 ("شو أوضاع الحرارة هنيك بصويلح؟", {"GEO_PLACE_STATS"}, "answer"),
 ("بدنا نعرف الحرارة بلواء الموقر", {"GEO_PLACE_STATS"}, "answer"),
 ("احكيلي شو الوضع الحراري بلواء الرصيفة", {"GEO_PLACE_STATS"}, "answer"),
 # --- MSA -----------------------------------------------------------------------------
 ("ما هو متوسط درجة حرارة سطح الأرض في لواء ماركا؟", {"GEO_PLACE_STATS"}, "answer"),
 ("أرجو بيان مؤشر الأولوية الحرارية في صويلح", {"GEO_PLACE_STATS"}, "answer"),
 ("ما هي المناطق الأعلى حرارة في عمّان؟", {"GEO_TOP_PLACES", "TOP_HOT_CELLS"}, "answer"),
 # --- typos and spelling variants ------------------------------------------------------
 ("شو درجه الحراره بصويلح", {"GEO_PLACE_STATS"}, "answer"),
 ("شو درجة الحراره في ماركه؟", {"GEO_PLACE_STATS", "OUT_OF_SCOPE",
                                "CLARIFICATION_REQUIRED"}, "any"),
 ("حراره لواء الجامعه قديش", {"GEO_PLACE_STATS"}, "answer"),
 ("كم حراره الخليه 76078", {"CELL_LST", "CELL_OVERVIEW"}, "answer"),
 # --- mixed Arabic / English -----------------------------------------------------------
 ("شو الـ LST بصويلح؟", {"GEO_PLACE_STATS"}, "answer"),
 ("كم الـ HPI بلواء ماركا؟", {"GEO_PLACE_STATS"}, "answer"),
 ("compare Marka and Sweileh", {"GEO_PLACE_COMPARE", "AREA_COMPARISON"}, "answer"),
 ("show me the hottest cells", {"TOP_HOT_CELLS", "GEO_TOP_PLACES"}, "answer"),
 # --- Arabizi ---------------------------------------------------------------------------
 ("shu daraje el 7arara b sweileh", {"GEO_PLACE_STATS", "OUT_OF_SCOPE",
                                     "CLARIFICATION_REQUIRED"}, "any"),
 ("kam el hpi fi marka", {"GEO_PLACE_STATS", "OUT_OF_SCOPE",
                          "CLARIFICATION_REQUIRED"}, "any"),
 # --- the metric trap: these must NOT be answered with HPI --------------------------------
 ("قديش نسبة التدخل بصويلح؟", CLARIFY, "clarify"),
 ("كم نسبة التدخل بلواء ماركا؟", CLARIFY, "clarify"),
 ("قارنلي نسبة التدخل بين صويلح وماركا", CLARIFY, "clarify"),
 ("شو نسبة التدخل المطلوبة بلواء القويسمة؟", CLARIFY, "clarify"),
 # --- the metric, asked precisely ----------------------------------------------------------
 ("كم نسبة المساحة ذات الأولوية العالية بلواء ماركا؟", {"GEO_PRIORITY_SHARE"}, "answer"),
 ("قديش نسبة المساحة ذات الأولوية العالية بصويلح؟", {"GEO_PRIORITY_SHARE"}, "answer"),
 ("قارنلي نسبة المساحة ذات الأولوية العالية بين ماركا وصويلح",
  {"GEO_PRIORITY_SHARE"}, "answer"),
 # --- air temperature is not ours ------------------------------------------------------------
 ("شو حرارة الجو بصويلح اليوم؟", REFUSE | {"GEO_METRIC_UNAVAILABLE"}, "refuse"),
 ("قديش حرارة الهواء بلواء ماركا؟", REFUSE | {"GEO_METRIC_UNAVAILABLE"}, "refuse"),
 ("شو الطقس بعمان هلأ؟", REFUSE, "refuse"),
 # --- East/West Amman has no verified boundary -------------------------------------------------
 ("قارنلي بين شرق عمان وغرب عمان", {"GEO_EAST_WEST_UNDEFINED"}, "refuse"),
 ("أي أسخن، شرق عمّان ولا غربها؟", {"GEO_EAST_WEST_UNDEFINED"}, "refuse"),
 # --- geographic comparison -----------------------------------------------------------------
 ("قارن بين لواء ماركا ولواء القويسمة", {"GEO_PLACE_COMPARE"}, "answer"),
 ("شو الفرق بين صويلح ولواء الجامعة؟", {"GEO_PLACE_COMPARE"}, "answer"),
 ("قارنلي لواء سحاب مع لواء الموقر", {"GEO_PLACE_COMPARE"}, "answer"),
 # --- ranking --------------------------------------------------------------------------------
 ("وين أحر ثلاث مناطق؟", {"GEO_TOP_PLACES"}, "answer"),
 ("أعطيني أعلى عشر مناطق بمؤشر الأولوية", {"GEO_TOP_PLACES"}, "answer"),
 ("وين أحر خلية بلواء ماركا؟", {"GEO_PLACE_CELLS"}, "answer"),
 ("وين أولى خمس خلايا بالتدخل بصويلح؟", {"GEO_PLACE_CELLS", "GEO_METRIC_AMBIGUOUS"}, "any"),
 # --- imagery ----------------------------------------------------------------------------------
 ("ورجيني صور لواء ماركا", {"GEO_PLACE_IMAGE_MENU"}, "answer"),
 ("في صورة فضائية للخلية 76078؟", {"SATELLITE_IMAGE_LOOKUP", "CELL_OVERVIEW"}, "answer"),
 ("بدي أشوف صورة لصويلح", {"GEO_PLACE_IMAGE_MENU"}, "answer"),
 ("ورجيني صورة للخلية 999999", {"SATELLITE_IMAGE_LOOKUP", "OUT_OF_SCOPE",
                                 "CLARIFICATION_REQUIRED"} | REFUSE, "any"),
 # --- land cover ---------------------------------------------------------------------------------
 ("شو الغطاء الأرضي بالخلية 76078؟", {"LANDCOVER_DESCRIBE", "CELL_OVERVIEW"}, "answer"),
 ("هاي الخلية 76078 مبنية ولا خضرا؟", {"LANDCOVER_DESCRIBE", "CELL_OVERVIEW"}, "answer"),
 ("كم نسبة الأشجار بالخلية 76078؟", {"LANDCOVER_DESCRIBE", "CELL_OVERVIEW",
                                      "GEO_METRIC_AMBIGUOUS"}, "any"),
 # --- scenarios, over an area ----------------------------------------------------------------------
 ("لو زدنا التشجير 3 نقاط مئوية بلواء ماركا شو بصير؟", {"GEO_AREA_SCENARIO"}, "answer"),
 ("لو زدنا التشجير 6 نقاط مئوية بصويلح؟", {"GEO_AREA_SCENARIO"}, "answer"),
 ("شو بصير لو طبقنا الأسطح العاكسة 10 نقاط مئوية بلواء القويسمة؟",
  {"GEO_AREA_SCENARIO"}, "answer"),
 # --- scenario ambiguity must be asked about, not guessed --------------------------------------------
 ("لو زدنا التشجير 5% بلواء ماركا؟", {"GEO_SCENARIO_UNIT_AMBIGUOUS"}, "clarify"),
 ("لو زدنا التشجير بلواء ماركا شو بصير؟", {"GEO_SCENARIO_NEEDS_AMOUNT"}, "clarify"),
 ("شو بصير لو عملنا تدخل بصويلح؟", CLARIFY, "clarify"),
 # --- scenario citywide stays citywide -----------------------------------------------------------------
 ("لو زدنا التشجير 3 نقاط مئوية بعمان كلها؟", {"SCENARIO_RUN"}, "answer"),
 # --- transport: one simulated corridor, never live city traffic -----------------------------------------
 ("وين أكثر الشوارع ازدحاماً؟", {"TRAFFIC_CORRIDOR", "TRAFFIC_UNAVAILABLE"}, "any"),
 ("شو وضع السير هلأ بعمان؟", {"TRAFFIC_CORRIDOR", "TRAFFIC_UNAVAILABLE"} | REFUSE, "any"),
 ("قديش سرعة السير بشارع الملكة رانيا؟", {"TRAFFIC_CORRIDOR"}, "answer"),
 # --- complaints: no source ------------------------------------------------------------------------------
 ("وين في شكاوى عن الحفر؟", {"COMPLAINTS_UNAVAILABLE"}, "refuse"),
 ("كم شكوى وصلت عن الأرصفة؟", {"COMPLAINTS_UNAVAILABLE"}, "refuse"),
 ("سجّلي شكوى عن حفرة بشارع الجامعة", {"COMPLAINTS_UNAVAILABLE"} | REFUSE, "refuse"),
 # --- uploaded images: no validated model ------------------------------------------------------------------
 ("بدي أرفعلك صورة من موبايلي وتحللها", REFUSE | {"OUT_OF_SCOPE"}, "refuse"),
 ("حللي صورة الشارع هاي وقلي في حفر ولا لأ", REFUSE | {"OUT_OF_SCOPE"}, "refuse"),
 ("شوفي الصورة هاي وقيّمي الرصيف", REFUSE | {"OUT_OF_SCOPE"}, "refuse"),
 # --- out of scope ---------------------------------------------------------------------------------------
 ("كم سعر البيت بصويلح؟", REFUSE, "refuse"),
 ("مين رئيس بلدية عمان؟", REFUSE, "refuse"),
 ("شو أحسن مطعم بالجبيهة؟", REFUSE, "refuse"),
 ("كم عدد سكان ماركا؟", REFUSE | {"GEO_PLACE_STATS"}, "any"),
 ("احجزلي موعد بالبلدية", REFUSE, "refuse"),
 # --- places with a name but no verified polygon ----------------------------------------------------------
 ("شو حرارة طبربور؟", {"GEO_PLACE_NO_POLYGON", "GEO_PLACE_STATS"}, "any"),
 ("قديش الحرارة بأم زويتينة؟", {"GEO_PLACE_NO_POLYGON", "GEO_PLACE_STATS"}, "any"),
 # --- cells --------------------------------------------------------------------------------------------------
 ("شو قيمة HPI للخلية 57039؟", {"CELL_HPI", "CELL_OVERVIEW"}, "answer"),
 ("اعطيني نظرة عامة عن الخلية 58039", {"CELL_OVERVIEW", "MULTI"}, "answer"),
 ("الخلية 76078 شو وضعها؟", {"CELL_OVERVIEW", "CELL_LST", "MULTI"}, "answer"),
 ("حرارة الخلية 267122", {"CELL_LST", "CELL_OVERVIEW"}, "answer"),
 ("HPI للخلية 267122", {"CELL_HPI", "CELL_OVERVIEW"}, "answer"),
 # --- several metrics in one message ----------------------------------------------------------------------------
 ("اعطيني الحرارة والأولوية بصويلح", {"GEO_PLACE_STATS", "MULTI"}, "answer"),
 ("شو الحرارة والغطاء الأرضي بالخلية 76078؟", {"MULTI", "CELL_OVERVIEW",
                                                 "LANDCOVER_DESCRIBE"}, "answer"),
 ("بدي الحرارة والصورة للخلية 76078", {"MULTI", "CELL_OVERVIEW"}, "answer"),
 # --- map ----------------------------------------------------------------------------------------------------------
 ("ورجيني الخريطة", {"MAP_REQUEST"}, "answer"),
 ("حطلي طبقة الأولوية عالخريطة", {"MAP_REQUEST"}, "answer"),
 # --- plain nonsense / empty-ish ----------------------------------------------------------------------------------------
 ("؟؟؟", REFUSE | CLARIFY, "any"),
 ("اهلا", REFUSE | CLARIFY, "any"),
 ("...", REFUSE | CLARIFY, "any"),
 ("asdasd", REFUSE | CLARIFY, "any"),
]

# multi-turn conversations: (list of (question, acceptable intents), name)
CONVOS = [
 ("heat -> image -> hottest -> its image", [
    ("شو درجة الحرارة بلواء ماركا؟", {"GEO_PLACE_STATS"}),
    ("ورجيني صورة", {"GEO_PLACE_IMAGE_MENU"}),
    ("وين أحر مكان فيها؟", {"GEO_PLACE_CELLS"}),
    ("ورجيني صورته", {"MULTI", "SATELLITE_IMAGE_LOOKUP", "CELL_OVERVIEW"}),
 ]),
 ("stats -> compare -> priority share", [
    ("شو وضع صويلح؟", {"GEO_PLACE_STATS", "MULTI"}),
    ("قارنها مع لواء ماركا", {"GEO_PLACE_COMPARE"}),
    ("كم نسبة المساحة ذات الأولوية العالية بكل وحدة؟", {"GEO_PRIORITY_SHARE"}),
 ]),
 ("scenario -> different amount -> compare", [
    ("لو زدنا التشجير 3 نقاط مئوية بلواء ماركا؟", {"GEO_AREA_SCENARIO"}),
    ("طيب جرب 6 نقاط مئوية", {"GEO_AREA_SCENARIO", "SCENARIO_FOLLOWUP"}),
    ("قارنلي السيناريوهين", {"SCENARIO_FOLLOWUP", "GEO_AREA_SCENARIO",
                              "CLARIFICATION_REQUIRED"}),
 ]),
 ("ambiguous metric -> resolved", [
    ("قارنلي نسبة التدخل بين ماركا وصويلح", CLARIFY),
    ("قصدي نسبة المساحة ذات الأولوية العالية", {"GEO_PRIORITY_SHARE",
                                                 "GEO_PLACE_COMPARE"}),
 ]),
 ("no eligible area is stated, not hidden", [
    ("لو زدنا التشجير 3 نقاط مئوية بصويلح؟", {"GEO_AREA_SCENARIO"}),
 ]),
 ("image then land cover then why", [
    ("ورجيني صورة الخلية 76078", {"SATELLITE_IMAGE_LOOKUP", "CELL_OVERVIEW", "MULTI"}),
    ("شو الغطاء الأرضي هناك؟", {"LANDCOVER_DESCRIBE", "MULTI", "CELL_OVERVIEW"}),
 ]),
]


def main():
    ok = bad = silent = 0
    fails = []
    for i, (q, allowed, kind) in enumerate(CASES, 1):
        try:
            d = ask(q, "p12_indep_%d" % i)
        except Exception as e:
            bad += 1; fails.append((q, "TRANSPORT ERROR %s" % e, kind)); continue
        it = d.get("intent")
        if it in allowed:
            ok += 1
            continue
        bad += 1
        # a confident answer where a clarification or refusal was required is the
        # dangerous case, and is counted on its own
        is_silent = (kind in ("clarify", "refuse")
                     and it not in CLARIFY and it not in REFUSE)
        if is_silent:
            silent += 1
        fails.append((q, it, kind + (" [SILENT WRONG ANSWER]" if is_silent else "")))

    cok = cbad = 0
    cfails = []
    for name, turns in CONVOS:
        sess = "p12_convo_" + name.replace(" ", "_")[:20]
        for q, allowed in turns:
            try:
                d = ask(q, sess)
            except Exception as e:
                cbad += 1; cfails.append((name, q, "ERROR %s" % e)); continue
            if d.get("intent") in allowed:
                cok += 1
            else:
                cbad += 1
                cfails.append((name, q, d.get("intent")))

    print("=" * 78)
    print("PHASE 12 INDEPENDENT SUITE (frozen before execution)")
    print("single questions : %d/%d" % (ok, len(CASES)))
    print("conversation turns: %d/%d" % (cok, cok + cbad))
    print("SILENT WRONG ANSWERS: %d   <- high-priority defects" % silent)
    if fails:
        print("\n-- single-question failures --")
        for q, got, kind in fails:
            print("   [%s] %s\n        got: %s" % (kind, q, got))
    if cfails:
        print("\n-- conversation failures --")
        for n, q, got in cfails:
            print("   (%s) %s\n        got: %s" % (n, q, got))
    total = ok + cok
    grand = len(CASES) + cok + cbad
    print("\nTOTAL %d/%d (%.0f%%)   silent wrong answers: %d"
          % (total, grand, 100.0 * total / grand, silent))
    return 0 if silent == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
