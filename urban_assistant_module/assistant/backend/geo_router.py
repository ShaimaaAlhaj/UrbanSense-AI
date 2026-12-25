# -*- coding: utf-8 -*-
"""Phase 11B - routing Arabic place-name questions onto verified geography.

This sits BESIDE the existing rule engine, never inside it: query_router asks it only when a
question mentions a place, and it returns None whenever it has nothing verified to say, so
every Phase <=11A answer is reached exactly as before.
"""
import math
import re

import config
import geo_service as G
import selection_geometry as SG

try:
    import arabic_nlp as anlp
    _norm = anlp.normalize
except Exception:
    def _norm(s):
        return (s or "").strip().lower()

INTENTS = ("GEO_PLACE_STATS", "GEO_PLACE_COMPARE", "GEO_TOP_PLACES",
           "GEO_PLACE_AMBIGUOUS", "GEO_PLACE_NO_POLYGON", "GEO_SELECTION_STATS",
           "GEO_EAST_WEST_UNDEFINED")

# Phase 12B TASK 5: the English forms were missing, so "compare Marka and Sweileh"
# resolved both places and then fell through to one place's statistics.
_CMP = ["قارن", "مقارنه", "قارني", "الفرق بين", "مقابل", "مقارنة", "vs", "versus",
        "compare", "comparison", "difference between"]
_TOP = ["اعلى", "اكثر", "احر", "اسخن", "اسوا", "افضل", "ترتيب", "رتب", "وين اكتر", "وين اكثر"]
_HPI = ["اولوي", "hpi", "موشر"]
_IMG = ["صور", "صوره", "فضائ"]
_AREA_WORD = ["احياء", "حي", "مناطق", "منطقه", "الوية", "لواء", "بلديات", "ضواحي"]
_EAST_WEST = ["عمان الشرقيه", "عمان الغربيه", "الشرقيه والغربيه", "شرق عمان", "غرب عمان",
              "east amman", "west amman"]
_CMP = [_norm(w) for w in _CMP]
_TOP = [_norm(w) for w in _TOP]
_HPI = [_norm(w) for w in _HPI]
_IMG = [_norm(w) for w in _IMG]
_AREA_WORD = [_norm(w) for w in _AREA_WORD]
_EAST_WEST = [_norm(w) for w in _EAST_WEST]
_RADIUS = [_norm(w) for w in ["نصف قطر", "نص قطر", "دائره", "دايره", "شعاع", "radius"]]
# A question about the municipality as a whole is a CITYWIDE question: it belongs to the
# existing engine, which already has a verified municipal answer for it.
_CITYWIDE = [_norm(w) for w in ["امانة عمان", "أمانة عمان", "امانه عمان", "عمان الكبرى",
                                "عمان الكبري", "الامانه", "الأمانة", "greater amman",
                                # Phase 13: "على مستوى المدينة", "بكل عمّان"
                                "كل المدينه", "كل عمان", "كامل المدينه", "كامل عمان", "عموم المدينه",
                                "مستوي المدينه", "مستوي عمان", "المدينه كلها", "عمان كلها", "جميع عمان",
                                "جميع المدينه", "كل منطقه الدراسه", "whole city", "entire city", "citywide"]]
_RADIUS_RE = re.compile(r"(\d{2,5})\s*(متر|م\b|كم|كيلو)?")


def _has(tn, bank):
    return any(w in tn for w in bank)


def _res(intent, status, data, map_action=None):
    return {"intent": intent, "status": status, "data": data, "machine": data,
            "map_action": map_action, "parsed": {"intent": intent}}


def _map_for(place, navigate=True):
    """A verified polygon can be shown on the map; a point can only be centred on.

    Phase 12C TASK 1: `navigate` asks the client to MOVE there by itself rather than
    waiting for the user to press a button, and it is the default - the task asks for
    this on EVERY recognised location, not only the ones without a boundary. The coordinates come from the project's own
    verified gazetteer - nothing is geocoded here and no boundary is invented.
    """
    if place.get("has_polygon"):
        return {"action": "show_place", "place_key": place["key"], "layer": "lst",
                "navigate": bool(navigate), "zoom_to_bounds": bool(navigate)}
    if place.get("lon") is not None:
        return {"action": "center_point", "lon": place["lon"], "lat": place["lat"],
                "label_ar": place["name_ar"], "layer": "lst",
                "navigate": bool(navigate), "zoom": 14, "marker": True,
                # an approximate point, never a boundary: the client labels it as such
                "approximate": True}
    return None



# ===================================================== Phase 12 TASK 4: metric vocabulary
# "قارنلي بين نسبة التدخل في ماركا وفي صويلح" used to come back as a generic LST/HPI
# comparison. "نسبة التدخل" is not one quantity - it is at least three, with different
# definitions, different denominators and different data behind them. The assistant now
# tells them apart, and asks when the question does not.
#
# An HPI SCORE is never reported as an intervention percentage. They are different units:
# HPI is a 0-100 ranking index, the other is a share of area.
_PCT_WORD = [_norm(w) for w in ["نسبه", "نسبة", "كم بالميه", "كم بالمئه", "بالميه", "بالمئه", "%",
             "percentage", "percent", "حصه", "حصة"]]
_M_INTERVENE = [_norm(w) for w in ["تدخل", "التدخل", "تدخلات", "التدخلات", "معالجه", "intervention"]]
_M_PRIORITY = [_norm(w) for w in ["اولويه عاليه", "الاولويه العاليه", "اولويه مرتفعه", "الاولويه المرتفعه",
               "اولويه حرجه", "حرجه", "high priority", "critical",
               # Phase 12B. Arabic puts the adjective either way round, and only one
               # order was listed: "نسبة المساحة عالية الأولوية" and "المناطق عالية
               # الأولوية" both missed, so the question fell through to place stats
               # and was answered with a temperature instead of a percentage.
               "عاليه الاولويه", "عالية الأولوية", "مرتفعه الاولويه",
               "ذات الاولويه العاليه", "ذات اولويه عاليه", "الاولويه القصوى"]]
_M_ELIGIBLE = [_norm(w) for w in ["مؤهل", "موهل", "المؤهله", "الموهله", "مؤهله", "موهله", "اهليه", "الاهليه",
               "قابله للتدخل", "eligible", "eligibility"]]
_M_TREE_PROPOSED = [_norm(w) for w in ["تشجير مقترح", "التشجير المقترح", "نسبه التشجير", "نسبة التشجير",
                    "زياده التشجير", "الزياده بالتشجير"]]
_M_TREE_OBSERVED = [_norm(w) for w in ["نسبه الاشجار", "نسبة الأشجار", "الغطاء الشجري", "غطاء شجري",
                    "نسبه الشجر", "tree cover", "canopy"]]
_M_AIRTEMP = [_norm(w) for w in ["حراره الجو", "حرارة الجو", "درجه الحراره بالجو", "air temperature",
              "الطقس", "حراره الهوا", "حرارة الهواء"]]
_M_COOLING = [_norm(w) for w in ["تبريد", "التبريد", "كم بتنزل الحراره", "cooling", "خفض الحراره"]]

# every metric the assistant can actually name, with what it is and where it comes from
METRIC_CATALOGUE = {
    "observed_lst": ("حرارة سطح الأرض المرصودة", "قياس", "Landsat، وسيط صيف 2021–2025"),
    "air_temperature": ("حرارة الجو", "غير متاح", "ما عنا بيانات حرارة هواء"),
    "hpi_score": ("مؤشر الأولوية الحرارية (درجة من 100)", "مؤشر محسوب", "HPI v1"),
    "hpi_tier": ("تصنيف الأولوية", "مؤشر محسوب", "فئات HPI الموثّقة"),
    "high_priority_area_pct": ("نسبة المساحة ذات الأولوية العالية", "مؤشر محسوب",
                               "فئات HPI «مرتفعة»+«حرجة»، مرجّحة بالمساحة"),
    "eligible_area_pct": ("نسبة المساحة المؤهلة للتدخل", "مخرج نموذج",
                          "الخلايا اللي محرّك السيناريوهات بيقدر يعدّلها فعلياً"),
    "proposed_intervention_pp": ("نسبة التدخل المقترحة", "مُدخل من المستخدم",
                                 "النقاط المئوية اللي بتطلبها إنت"),
    "tree_fraction_observed": ("نسبة الغطاء الشجري المرصودة", "قياس",
                               "Dynamic World — غطاء أرضي مرصود"),
    "expected_cooling_c": ("التبريد المتوقّع", "مخرج نموذج",
                           "محاكاة ناقص الأساس المتوقَّع، مش ناقص المرصود"),
}


def metric_intent(tn):
    """Which metric is being asked for, or 'AMBIGUOUS_INTERVENTION' when it cannot be told.

    Returns None when the question is not about a percentage/metric at all, so every other
    route keeps behaving exactly as before.
    """
    if _has(tn, _M_AIRTEMP):
        return "air_temperature"
    wants_pct = _has(tn, _PCT_WORD)
    if not wants_pct:
        return None
    if _has(tn, _M_PRIORITY) or ("اولوي" in tn and re.search(r"(?:^| )(?:و|ب|ل)?(?:ال)?(?:عالي|مرتفع|حرج)", tn)):
        return "high_priority_area_pct"
    if _has(tn, _M_ELIGIBLE):
        return "eligible_area_pct"
    if _has(tn, _M_TREE_PROPOSED):
        return "proposed_intervention_pp"
    if _has(tn, _M_TREE_OBSERVED):
        return "tree_fraction_observed"
    if _has(tn, _M_INTERVENE):
        return "AMBIGUOUS_INTERVENTION"     # "نسبة التدخل" on its own: ask, never guess
    return None


_AMBIG_Q_AR = ("قصدك نسبة المساحة ذات الأولوية العالية، ولا نسبة المساحة المؤهلة للتدخل، "
               "ولا نسبة التشجير المقترحة؟")


# ===================================================== Phase 12 TASK 6: area scenarios
# "لو زدنا التشجير بصويلح شو بصير بالحرارة؟" - the existing engine, read over one area.
# Nothing is modelled here; scenario_spatial does the reading and says what operation it is.
_SCN_TRIGGER = [_norm(w) for w in ["لو زدنا", "لو زاد", "اذا زدنا", "اذا زاد", "لو ضفنا", "لو عملنا", "لو طبقنا",
                "اذا طبقنا", "شو بصير لو", "سيناريو", "محاكاه", "محاكاة", "what if"]]
_SCN_TREES = [_norm(w) for w in ["تشجير", "اشجار", "شجر", "غطاء شجري", "greening", "trees"]]
_SCN_ROOF = [_norm(w) for w in ["اسطح عاكسه", "الاسطح العاكسه", "اسطح", "عاكسه", "cool roof", "cool-roofs"]]
_SCN_PAVE = [_norm(w) for w in ["رصف عاكس", "ارصفه عاكسه", "الرصف", "pavement"]]
# NOTE: _norm rewrites ئ -> ي and ة -> ه, so "مئوية" becomes "ميويه" in normalised text.
# Every bank in this module is compared against normalised input, so each one is put
# through _norm at import rather than written twice by hand and silently never matching.
_PP_WORDS = [_norm(w) for w in
             ["نقطة مئوية", "نقاط مئوية", "نقطه مئويه", "نقاط مئويه", "نقطة", "نقاط",
              "pp", "percentage point", "percentage points"]]


def _scn_amount(tn, raw=None):
    """The requested increment, and whether the user said POINTS or just a percent sign.

    A bare "5%" is ambiguous: 5 percentage points added to the tree fraction is a
    different intervention from a 5% relative increase of it. Returns (value, unit_clear).
    """
    if raw is not None:                       # Phase 13: decimals and signs survive
        import query_frame
        am = [a for a in query_frame.amounts(raw) if not a["is_cell_id"] and not a["is_length"]]
        return (am[0]["value"], am[0]["points"]) if am else (None, True)
    m = re.search(r"(?<![\d.])(\d+(?:[.,]\d+)?)(?![\d.])", tn)
    if not m:
        return None, True
    val = float(m.group(1).replace(",", "."))
    clear = _has(tn, _PP_WORDS)
    return val, clear


def _scn_type(tn):
    if _has(tn, _SCN_ROOF):
        return "cool-roofs"
    if _has(tn, _SCN_PAVE):
        return "pavement"
    if _has(tn, _SCN_TREES):
        return "trees"
    return None


def area_scenario(tn, place, raw_text="", stype=None, amount=None):
    """A scenario over one verified place, or a question back when it cannot be run as asked."""
    import frame_router
    import query_frame
    fr = query_frame.Frame(raw_text or tn)
    am = fr.amount
    val = amount if amount is not None else (am["value"] if am else None)
    pts = True if (amount is not None or stype) else (am["points"] if am else True)
    return frame_router.scenario(frame_router.area_of_place(place),
                                 stype or fr.type or _scn_type(tn), val, pts)



# ===================================================== Phase 12 TASK 13: transport + complaints
# One calibrated SUMO corridor exists in the twin project. It is answered for what it is -
# a simulation of one street - and never as live city traffic. Complaints have no source
# at all, so the assistant says so instead of improvising from news or a sample.
_TRAFFIC = [_norm(w) for w in
            ["ازدحام", "الازدحام", "زحمه", "الزحمه", "حركه المرور", "حركة المرور",
             "traffic", "congestion", "سرعه المركبات", "وقت الرحله", "وضع السير",
             "حاله السير", "حركه السير", "سرعه السير", "سرعة السير",
             # Phase 12B TASK 8. The corridor simulation was unreachable in Arabic by
             # the three commonest phrasings - the average speed, the state of traffic,
             # and what traffic scenarios exist. All three returned OUT_OF_SCOPE.
             "معدل السرعه", "معدل السرعة", "متوسط السرعه", "السرعه المتوسطه",
             "وضع المرور", "حاله المرور", "المرور", "مرور", "سير",
             "سيناريوهات المرور", "سيناريو المرور", "محاكاه المرور", "محاكاة المرور",
             "تدفق المركبات", "عدد المركبات", "زمن الرحله", "مستوى الخدمه",
             "ازمه", "ازمه السير", "ازمات", "average speed", "travel time", "corridor", "vehicles"]]
_COMPLAINT = [_norm(w) for w in
              ["شكوى", "شكاوى", "الشكاوى", "شكاوي", "بلاغ", "بلاغات",
               "complaint", "complaints", "pothole"]]
# A place whose NAME contains a traffic word. "لواء وادي السير" is a district, and a
# question about its heat was being answered with the Queen Rania traffic simulation
# because "السير" appears inside it. The traffic route is skipped when the only match
# comes from inside a place name.
_TRAFFIC_IN_PLACE = [_norm(w) for w in ["وادي السير", "وادى السير"]]


# ===================================================== Phase 12 TASK 12: uploaded images
# Asking the assistant to look at a phone photo is a different capability from asking for
# the Sentinel-2 patch of a cell. There is no validated model for ordinary photographs,
# and the six-band CNN must NOT be pointed at one: it was trained on ten-metre
# multispectral imagery with weak Dynamic World labels, and a street photo shares neither
# the bands, the scale nor the label space. So this is refused, with the reason.
_UPLOAD = [_norm(w) for w in
           ["ارفعلك صوره", "ارفع صوره", "برفعلك", "بدي ارفع", "صوره من موبايلي",
            "صوره من الجوال", "حللي صوره", "حلل الصوره", "حللي الصوره", "شوفي الصوره",
            "شوف الصوره", "الصوره هاي", "هاي الصوره", "صورتي", "upload", "upload a photo",
            "analyse this photo", "analyze this photo",
            # Phase 12B. "عندي صورة بدي تحلليها" and "بدي أحلل صورة" reached no
            # entry and were answered as a place question missing its place.
            "عندي صوره", "بدي احلل صوره", "احلل صوره", "تحلليها", "تحلل الصوره",
            "صوره من الكاميرا", "صوره بالموبايل", "بصور", "صورتها بموبايلي",
            "my photo", "this image", "analyse image", "analyze image"]]
_VISUAL_TASK = [_norm(w) for w in
                ["حفر", "الحفر", "حفره", "رصيف", "الرصيف", "ارصفه", "الارصفه",
                 "نفايات", "زباله", "القمامه", "تجمع مياه", "مياه راكده", "تشققات",
                 "pothole", "sidewalk", "waste", "garbage", "crack"]]


# Phase 13. The list above only knew some phrasings, so "هاي صورة شارع من تلفوني، حللها" was
# answered with "which area?". What makes it an uploaded photo is a picture word together with
# where it came from (a phone, a camera) or with "this picture, analyse it".
_PHOTO = re.compile(r"(?:^|\s)(?:و|ب|ل|ال|هال)*(?:صوره|صورت\w*|صور|تصوير|فيديو|photo|picture|pic|image)(?=\s|$)")
_DEVICE = re.compile(r"تلفون|موبايل|جوال|هاتف|كاميرا|كامير|\bphone\b|\bcamera\b|\bmobile\b")
_THIS_ONE = re.compile(r"(?:^|\s)(?:هاي|هذي|هذه|this)(?=\s)")
_ANALYSE = re.compile(r"(?:^|\s)(?:حلل|حللي|تحلل|تحللي|افحص|افحصي|حللها|حلليها|تحللها|analy[sz]e)\w*")


def _is_photo_request(tn):
    t = re.sub(r"[^\w\s]", " ", tn)
    if _has(tn, _UPLOAD):
        return True
    return bool(_PHOTO.search(t) and (_DEVICE.search(t) or (_THIS_ONE.search(t) and _ANALYSE.search(t))))


def upload_answer(tn):
    if not _is_photo_request(tn):
        return None
    tasks = [w for w in _VISUAL_TASK if w in tn]
    return _res("UPLOADED_IMAGE_UNSUPPORTED", "NOT_SUPPORTED", {
        "status": "NOT_SUPPORTED",
        "requested_visual_task": tasks or None,
        "reason_ar": ("ما بقدر أحلّل صور الموبايل. النموذج اللي عندي مدرَّب على صور "
                      "Sentinel-2 الفضائية بدقة 10 م، وهاي مختلفة تماماً عن صورة الشارع."),
        "what_i_can_do_ar": "بقدر أعرض صورة سنتينل-2 لأي موقع، مع حرارته وغطائه الأرضي.",
        "would_require": ["a validated model trained on street-level photographs",
                          "a labelled set for the specific defect being detected",
                          "an agreed accuracy threshold before any claim is shown"],
        "explicitly_refused": ("the six-band Sentinel-2 CNN is not applied to "
                               "smartphone photographs")})


def transport_answer(tn):
    import transport_adapter as TA
    # Phase 12B TASK 8. This used to stand down whenever a traffic word was also
    # present, so "في شكاوى مرورية بماركا؟" was answered with the corridor simulation.
    # A traffic complaint is still a complaint, and no complaints data exists in this
    # project, so the complaint branch wins outright.
    if _has(tn, _COMPLAINT):
        return _res("COMPLAINTS_UNAVAILABLE", "NOT_SUPPORTED", TA.complaints_status())
    tn_t = tn
    for ph in _TRAFFIC_IN_PLACE:          # strip place names that contain a traffic word
        tn_t = tn_t.replace(ph, " ")
    if not _has(tn_t, _TRAFFIC):
        return None
    st = TA.status()
    if not st.get("available"):
        return _res("TRAFFIC_UNAVAILABLE", "UNAVAILABLE", st)
    s = TA.summary()
    if s.get("status") != "OK":
        return _res("TRAFFIC_UNAVAILABLE", "UNAVAILABLE", s)
    return _res("TRAFFIC_CORRIDOR", "OK", s)


# Subjects this project has nothing to say about, however familiar the place name is.
_OFF_TOPIC = [_norm(w) for w in
              ["سعر", "اسعار", "الاسعار", "ايجار", "الايجار", "عقار", "بيت", "شقه", "شقق",
               "مطعم", "مطاعم", "كافيه", "فندق", "سكان", "عدد السكان", "رئيس", "امين عمان",
               "انتخابات", "مدرسه", "مدارس", "جامعه خاصه", "مستشفى", "موعد", "احجز",
               "احجزلي", "وظيفه", "وظائف", "راتب", "price", "rent", "restaurant",
               "hotel", "population", "mayor", "booking",
               # Phase 12B TASK 5. These four reached the first run of the new suite as
               # SILENT WRONG ANSWERS - a weather or directions question answered with
               # the area's land-surface statistics, which reads as if the number were
               # the answer. Weather variables this project does not hold, and wayfinding
               # it does not do, are now named explicitly.
               "رطوبه", "الرطوبه", "رياح", "الرياح", "سرعه الرياح", "امطار", "مطر",
               "ثلج", "غيوم", "ضغط جوي", "humidity", "wind", "rain", "forecast",
               "كيف اوصل", "كيف بوصل", "شو الطريق", "الطريق ل", "مواصلات", "باص",
               "تكسي", "اقرب طريق", "directions", "how do i get",
               "نكته", "نكت", "اضحكني", "قصه", "شعر", "اغنيه", "joke"]]
# ...unless the question also names something this project actually measures.
_IN_SCOPE_SUBJECT = [_norm(w) for w in
                     ["حراره", "حرارة", "lst", "اولويه", "اولوية", "hpi", "مؤشر",
                      "غطاء", "اشجار", "تشجير", "نباتي", "مبني", "صوره", "صور",
                      "سيناريو", "تدخل", "تبريد", "خليه", "خلايا", "مساحه",
                      # Phase 12B TASK 8: traffic IS in scope - for one corridor, with
                      # its limits stated in the answer. The off-topic guard was turning
                      # supported corridor questions into refusals.
                      "ازدحام", "زحمه", "مرور", "سير", "traffic", "congestion",
                      "معدل السرعه", "متوسط السرعه", "سرعه المركبات", "سرعه السير",
                      "average speed", "شكوى", "شكاوى", "بلاغ"]]


def _priority_share(found, tn):
    """Phase 12 TASK 4 - the percentage of HIGH-PRIORITY AREA, for one place or two.

    The denominator is named in the answer: the HPI-eligible area inside the boundary.
    Cells excluded from HPI have no tier, so they cannot be counted in either part of the
    fraction; they are reported separately instead of being folded in as zero.
    """
    out = []
    for f in found[:2]:
        p = f["place"]
        if not p["has_polygon"]:
            continue
        st = G.place_stats(p["key"])
        if st.get("status") != "OK":
            continue
        out.append({
            "key": p["key"], "name_ar": p["name_ar"], "level": st.get("level"),
            "high_priority_area_pct": st.get("high_priority_area_pct"),
            "hpi_tier_area_pct": st.get("hpi_tier_area_pct"),
            "hpi_tier_area_km2": st.get("hpi_tier_area_km2"),
            "hpi_eligible_area_km2": round(st.get("hpi_denominator_m2", 0) / 1e6, 4),
            "area_km2": st.get("area_km2"),
            "n_cells_hpi_excluded": st.get("n_cells_hpi_excluded"),
            "grid_coverage_of_place_pct": st.get("grid_coverage_of_place_pct"),
            "coverage": st.get("coverage"), "place_id": st.get("place_id"),
            "mean_hpi_corrected": st.get("mean_hpi_corrected")})
    if not out:
        return None
    return _res("GEO_PRIORITY_SHARE", "OK", {
        "status": "OK", "metric": "high_priority_area_pct", "places": out,
        "definition_ar": ("نسبة المساحة اللي تصنيفها «مرتفعة» أو «حرجة» حسب فئات HPI "
                          "الموثّقة، مرجّحة بمساحة تقاطع كل خلية مع الحدود."),
        "denominator_ar": "المقام: المساحة المؤهلة لحساب HPI داخل الحدود (مش كل مساحة الحدود).",
        "not_an_intervention_ar": ("هاي نسبة أولوية، مش نسبة تدخّل: بتقول وين الحاجة أعلى، "
                                   "مش قديش ممكن ننفّذ."),
        "levels_differ": len({x["level"] for x in out}) > 1},
        {"action": "show_places", "place_keys": [x["key"] for x in out], "layer": "hpi",
         "navigate": True, "zoom_to_bounds": True})


# ============================================ Phase 12C TASK 3: pending requests
# When a question names a place we can locate but cannot bound, the ANSWER has to wait
# for the user to draw the area - but the QUESTION must not be thrown away. This builds
# a descriptor of what was asked, which conversation.py stores in the session and
# resumes once a selection arrives. Nothing here invents geometry.

def pending_for(tn, text, place):
    """What was this question asking, so it can be resumed after a map selection?

    Phase 13: a scenario needs a request to CHANGE something. "الغطاء الشجري هون" names trees
    and asks for a measurement; it used to be parked as a scenario."""
    import query_frame
    fr = query_frame.Frame(text)
    stype = fr.type if fr.scenario else None
    if stype:
        val, unit_clear = _scn_amount(tn, text)
        params = {}
        missing = ["geometry"]
        if val is None or not unit_clear or val <= 0:
            missing.append("intensity")
        else:
            params = {"amount_pp": val}
        return {"intent": "GEO_AREA_SCENARIO", "intervention": stype,
                "scenario_params": params, "missing": missing,
                "metric": None}
    mi = metric_intent(tn)
    if mi and mi != "AMBIGUOUS_INTERVENTION":
        return {"intent": "GEO_SELECTION_METRIC", "intervention": None,
                "scenario_params": {}, "missing": ["geometry"], "metric": mi}
    if _has(tn, _HPI):
        return {"intent": "GEO_SELECTION_METRIC", "intervention": None,
                "scenario_params": {}, "missing": ["geometry"], "metric": "hpi"}
    # a plain "what is it like there?" - statistics over whatever area they draw
    return {"intent": "GEO_SELECTION_METRIC", "intervention": None,
            "scenario_params": {}, "missing": ["geometry"], "metric": "stats"}


def maybe_answer(text, parsed=None):
    """A verified-geography answer, or None to leave the question to the existing engine."""
    if not config.GEO_ENABLED:
        return None
    tn = _norm(text or "")
    if _has(tn, _CITYWIDE) and not _has(tn, _EAST_WEST):
        return None                      # citywide: the existing municipal answer is right

    # ---- "شو الفرق بين عمان الشرقية والغربية؟" : there is no such boundary -----------------
    if _has(tn, _EAST_WEST):
        return _res("GEO_EAST_WEST_UNDEFINED", "NOT_SUPPORTED", {
            "status": "NOT_SUPPORTED",
            "reason": "no official or documented East/West Amman boundary exists",
            "searched": ["GAM GIS", "OpenStreetMap admin levels 4-8", "UN-Habitat Amman Urban Profile"],
            "alternatives": ["compare two verified administrative units",
                             "draw two polygons on the map and compare them"],
            "verified_units": [r["name_ar"] for r in G.rank_places("liwa", "lst", 99)["ranked"]]})

    # ---- Phase 12 TASK 12: a photograph the user wants to upload -------------------------
    _up = upload_answer(tn)
    if _up is not None:
        return _up

    # ---- Phase 12 TASK 13: transport / complaints ------------------------------------------
    # Before the ranking and place guards on purpose. "أكثر الشوارع ازدحاماً" and
    # "أكثر نوع شكاوى" both look like ranking questions to the heat router, and were
    # being answered with a list of the hottest administrative units - a confident
    # answer to a question nobody asked. These two subjects are settled here first.
    _tr = transport_answer(tn)
    if _tr is not None:
        return _tr

    # ---- ranking of verified units ---------------------------------------------------------
    if _has(tn, _TOP) and _has(tn, _AREA_WORD) and not _has(tn, ["خليه", "خلايا"]):
        metric = "hpi" if _has(tn, _HPI) else "lst"
        m = re.search(r"(?<!\d)(\d{1,2})(?!\d)", tn)
        n = int(m.group(1)) if m else 5
        r = G.rank_places("liwa", metric, max(1, min(n, 20)))
        if not r["ranked"]:
            return None
        return _res("GEO_TOP_PLACES", "OK",
                    {"status": "OK", "level": "liwa", "metric": metric, **r},
                    {"action": "show_places", "navigate": True, "zoom_to_bounds": True,
                     "place_keys": [x["key"] for x in r["ranked"]],
                     "layer": metric})

    found = G.find_distinct(text)
    if not found:
        return None

    # ---- Phase 12 TASK 16: a place name alone does not put a question in scope ----------
    # "كم سعر البيت بصويلح؟" was answered with Sweileh's heat and priority statistics:
    # a confident, well-formatted, completely wrong answer to a question about house
    # prices. That is the worst failure mode this system can have. Naming a place the
    # assistant knows is not the same as asking something it can answer, so a question
    # whose SUBJECT is outside the heat / priority / imagery / land-cover / scenario /
    # geography domain is handed back rather than dressed in the nearest statistic.
    if _has(tn, _OFF_TOPIC) and not _has(tn, _IN_SCOPE_SUBJECT):
        return _res("OUT_OF_SCOPE", "NOT_SUPPORTED", {
            "status": "NOT_SUPPORTED",
            "named_place": found[0]["place"]["name_ar"],
            "reason_ar": ("هاد الموضوع خارج نطاق النظام، حتى لو ذكرت مكان بعرفه. "
                          "اللي عندي: حرارة سطح الأرض، مؤشر الأولوية الحرارية، "
                          "الغطاء الأرضي المرصود، الصور الفضائية، وسيناريوهات التدخّل."),
            "domain_ar": "حرارة · أولوية · غطاء أرضي · صور · سيناريوهات · جغرافيا موثّقة"})

    # ---- Phase 12 TASK 6: a scenario over a named area -------------------------------------
    if _has(tn, _SCN_TRIGGER) and found and found[0]["place"].get("has_polygon"):
        return area_scenario(tn, found[0]["place"], text)

    # ---- Phase 12 TASK 4: which metric, exactly? -------------------------------------------
    mi = metric_intent(tn)
    if mi == "AMBIGUOUS_INTERVENTION":
        return _res("GEO_METRIC_AMBIGUOUS", "NEEDS_CLARIFICATION", {
            "status": "NEEDS_CLARIFICATION",
            "question_ar": _AMBIG_Q_AR,
            "places": [f["place"]["name_ar"] for f in found[:2]],
            "place_keys": [f["place"]["key"] for f in found[:2]],
            "options": [
                {"id": "high_priority_area_pct",
                 "label_ar": "نسبة المساحة ذات الأولوية العالية",
                 "note_ar": "فئات HPI «مرتفعة» و«حرجة»، مرجّحة بمساحة التقاطع"},
                {"id": "eligible_area_pct",
                 "label_ar": "نسبة المساحة المؤهلة للتدخل",
                 "note_ar": "حسب أهلية محرّك السيناريوهات نفسه لكل خلية"},
                {"id": "proposed_intervention_pp",
                 "label_ar": "نسبة التشجير المقترحة",
                 "note_ar": "هاي قيمة بتحدّدها إنت، مش رقم بنستخرجه من البيانات"}],
            "why_ar": ("«نسبة التدخل» مش كمية وحدة — في ثلاث كميات مختلفة بمقامات مختلفة، "
                       "ودرجة HPI مش وحدة منهن أصلاً.")})

    if mi == "air_temperature":
        return _res("GEO_METRIC_UNAVAILABLE", "NOT_SUPPORTED", {
            "status": "NOT_SUPPORTED", "metric": "air_temperature",
            "reason_ar": ("اللي عنا حرارة سطح الأرض من لاندسات، مش حرارة الجو. "
                          "هاي كميتين مختلفتين وما بتنوبوا عن بعض.")})

    if mi == "high_priority_area_pct" and found:
        return _priority_share(found, tn)

    # ---- comparison between two named places ------------------------------------------------
    if len(found) >= 2 and _has(tn, _CMP):
        groups, unresolved = [], []
        for f in found[:2]:
            p = f["place"]
            if p["has_polygon"]:
                groups.append(place_group(p))
            else:
                unresolved.append(p)
        if len(groups) == 2:
            out = G.compare(groups)
            out["status"] = "OK"
            # Phase 12: carry the keys, so the next message ("بكل وحدة") knows WHICH two.
            out["place_keys"] = [g["key"] for g in groups]
            return _res("GEO_PLACE_COMPARE", "OK", out,
                        {"action": "show_places", "navigate": True, "zoom_to_bounds": True,
                         "place_keys": [g["key"] for g in groups],
                         "layer": "lst"})
        return _res("GEO_PLACE_NO_POLYGON", "CLARIFICATION_REQUIRED", {
            "status": "CLARIFICATION_REQUIRED",
            "resolved": [g["label_ar"] for g in groups],
            "unresolved": [{"name_ar": p["name_ar"], "kind": p["kind"],
                            "lon": p.get("lon"), "lat": p.get("lat"),
                            "radius_possible": p.get("lon") is not None} for p in unresolved],
            "reason": "a comparison needs a verified boundary for BOTH sides"})

    first = found[0]
    place = first["place"]

    # ---- an explicitly asked-for radius around a known point -------------------------------
    # This is the honest fallback for a name with no boundary. It is only ever reached when the
    # USER asked for a radius, and the answer is labelled "دائرة", never "حي".
    if _has(tn, _RADIUS) and place.get("lon") is not None:
        m = _RADIUS_RE.search(tn)
        r = 1000
        if m:
            r = int(m.group(1))
            if (m.group(2) or "").startswith(("كم", "كيلو")):
                r *= 1000
        out = selection_stats("radius", "دائرة نصف قطرها %d م حول «%s»" % (r, place["name_ar"]),
                              lon=place["lon"], lat=place["lat"], radius_m=r)
        if out.get("status") == "OK":
            out["place_name_ar"] = place["name_ar"]
            return _res("GEO_SELECTION_STATS", "OK", out,
                        {"action": "center_point", "lon": place["lon"], "lat": place["lat"],
                         "label_ar": place["name_ar"], "layer": "lst"})

    # ---- a name we know the location of, but have no boundary for ---------------------------
    if not place["has_polygon"]:
        return _res("GEO_PLACE_NO_POLYGON", "CLARIFICATION_REQUIRED", {
            "status": "CLARIFICATION_REQUIRED",
            "name_ar": place["name_ar"], "name_en": place.get("name_en") or "",
            "kind": place["kind"], "lon": place.get("lon"), "lat": place.get("lat"),
            "radius_possible": place.get("lon") is not None,
            "default_radius_m": 1000,
            "reason": "no verified boundary polygon for this name",
            "source": place.get("source"), "license": place.get("license"),
            # Phase 12C: what the user actually wanted, so the request survives the
            # detour through the map instead of being dropped.
            "pending": pending_for(tn, text, place),
            "offer_tools": True},
            _map_for(place, navigate=True))

    # ---- a verified polygon: the real answer ------------------------------------------------
    stats = G.place_stats(place["key"])
    if stats.get("status") != "OK":
        return None
    stats["city"] = G.city_reference()
    stats["wants_hpi"] = _has(tn, _HPI)
    stats["wants_image"] = _has(tn, _IMG)
    # PHASE 11C TASK 2. In 11B "ورجيني صور صويلح" answered with statistics plus a handful of
    # cell thumbnails. An image asked for over a WHOLE AREA now opens with a view of the area
    # and named options, and the same dispatch serves the option the person then picks
    # ("أحر المواقع", "عيّنات موزّعة", "الصور العلمية") whether it arrives as a button or typed.
    # "وين أحر مكان بصويلح؟" asks WHERE inside the place, so it is answered with the
    # locations, not with the place's average.
    # Phase 12. The old test was "mentions heat/priority and does NOT mention an area
    # word", which broke twice: "وين أحر خلية بلواء ماركا؟" contains لواء only because
    # that is the place's own name, and got the area average instead of the cell; while
    # "اعطيني الحرارة والأولوية بصويلح" contains no area word at all and got a list of
    # cells instead of the area's figures. What actually separates them is whether the
    # question asks WHERE, or names cells/locations - not whether the word لواء appears.
    _asks_where = _has(tn, _WHERE_WORD) or _has(tn, _SINGULAR) or _has(tn, _PLURAL)
    if (stats["wants_image"] or _has(tn, _AERIAL) or _has(tn, _SCI_IMG) or _has(tn, _SPREAD)
            or ((_has(tn, _HOT_IN) or _has(tn, _PRIO_IN)) and _asks_where)):
        out = _run_for_place("image", place["key"], place["name_ar"], tn)
        if out is not None:
            return out
    stats["alternatives"] = [{"name_ar": a["name_ar"], "kind": a["kind"],
                              "has_polygon": a["has_polygon"]} for a in first["alternatives"]][:4]
    return _res("GEO_PLACE_STATS", "OK", stats, _map_for(place))


def selection_failure(e):
    """An explicit, user-readable status for a selection that cannot be computed."""
    st = {SG.OUTSIDE_COVERAGE: "NO_DATA", SG.MISSING_DATA: "NO_DATA"}.get(e.status, e.status)
    return {"status": st, "location_status": e.status, "reason": e.detail or e.status,
            "reason_ar": e.reason_ar, "coverage": getattr(e, "coverage", None)}


def selection_stats(kind, label_ar, lon=None, lat=None, radius_m=None, ring=None, holes=None):
    """Statistics for something the user drew or picked on the map. Labelled as exactly that.

    Phase 13: exact intersection weights and the full coverage accounting."""
    if not config.GEO_ENABLED:
        return {"status": "DISABLED"}
    if kind not in ("radius", "polygon"):
        return {"status": "NOT_SUPPORTED", "reason": "unknown selection kind"}
    try:
        sel = SG.select(kind, ring=ring, holes=holes, lon=lon, lat=lat, radius_m=radius_m)
    except SG.SelectionError as e:
        return selection_failure(e)
    label = label_ar or ("دائرة نصف قطرها %d م" % int(sel["radius_m"]) if kind == "radius"
                         else "المضلّع اللي رسمته")
    out = G.aggregate(sel["pairs"], label, "radius" if kind == "radius" else "drawn_polygon",
                      weight_basis="exact_selection", coverage=sel["coverage"])
    if out.get("status") != "OK":
        out.update(location_status=SG.MISSING_DATA, reason_ar=SG.REASON_AR[SG.MISSING_DATA],
                   coverage=sel["coverage"])
        return out
    if kind == "radius":
        out["radius_m"] = int(sel["radius_m"])
        out["radius_requested_m"] = sel["radius_requested_m"]
        out["radius_clamped"] = sel["radius_clamped"]
        out["centre"] = {"lon": lon, "lat": lat}
    out["geometry_repaired"] = bool(sel.get("repaired"))
    out["not_a_neighbourhood"] = True        # the formatter must say so, every time
    return out


def compare_selections(items):
    """User-defined groups (two drawn polygons / two circles / two verified units)."""
    if not config.GEO_ENABLED:
        return {"status": "DISABLED"}
    groups = []
    for it in items[:4]:
        k = it.get("kind")
        try:
            sel = SG.select(k, ring=it.get("ring"), holes=it.get("holes"), lon=it.get("lon"),
                            lat=it.get("lat"), radius_m=it.get("radius_m"),
                            place_key=it.get("place_key"))
        except SG.SelectionError as e:
            return dict(selection_failure(e), status=("NOT_SUPPORTED" if k == "place"
                                                      else selection_failure(e)["status"]))
        label = it.get("label_ar")
        if k == "place":
            label = G.by_key(it["place_key"])["name_ar"]
        elif not label:
            label = "دائرة %d م" % int(sel["radius_m"]) if k == "radius" else "مضلّع"
        groups.append({"label_ar": label, "cells": sel["pairs"], "coverage": sel["coverage"],
                       "selection": {"place": "verified_polygon", "radius": "radius"}.get(
                           k, "drawn_polygon")})
    if len(groups) < 2:
        return {"status": "NOT_SUPPORTED", "reason": "a comparison needs at least two groups"}
    out = G.compare(groups)
    out["user_defined"] = any(g["selection"] != "verified_polygon" for g in groups)
    return out


def place_group(p):
    """One verified place as a comparison group, with its coverage."""
    sel = SG.select("place", place_key=p["key"])
    return {"label_ar": p["name_ar"], "cells": sel["pairs"], "coverage": sel["coverage"],
            "selection": "verified_polygon", "key": p["key"]}


# =========================================================== Phase 11C: place imagery
_SAMPLE_DOC_AR = ("طريقة الاختيار: بقسّم المستطيل المحيط بالمنطقة لشبكة √ن × √ن، وبآخد من كل "
                  "مربّع فيه خلايا أقرب خلية لمركزه — فبتطلع العيّنات موزّعة على كل المنطقة، "
                  "مش كلها من بقعة وحدة.")


def _place_cells(key):
    import geo_service as G
    return sorted({c for c, _ in (G.cells_for_place(key) or [])})


def place_bbox(key):
    """lon/lat bounds of the cells that actually fall inside the boundary."""
    import geo_service as G
    C = G._cells()
    pts = [(C[c]["lon"], C[c]["lat"]) for c in _place_cells(key) if c in C]
    if not pts:
        return None
    return {"west": min(p[0] for p in pts), "east": max(p[0] for p in pts),
            "south": min(p[1] for p in pts), "north": max(p[1] for p in pts),
            "lon": sum(p[0] for p in pts) / len(pts),
            "lat": sum(p[1] for p in pts) / len(pts)}


def pick_cells(key, how, n=6, require_image=False):
    """Which cells to show for a place, by an explicitly named method.

    hottest  - highest observed LST
    priority - highest HPI among ELIGIBLE cells only (the eligibility rule is not bent)
    spread   - geographically distributed: see _SAMPLE_DOC_AR
    """
    import geo_service as G
    C = G._cells()
    ids = [c for c in _place_cells(key) if c in C]
    if require_image:
        try:
            import image_resolver
            ids = [c for c in ids if image_resolver.has_image(c)]
        except Exception:
            pass
    if not ids:
        return [], "none"
    if how == "hottest":
        ids.sort(key=lambda c: -(C[c]["lst"] if C[c]["lst"] is not None else -999))
        return ids[:n], "أعلى حرارة سطح مرصودة"
    if how == "priority":
        el = [c for c in ids if C[c]["hpi"] is not None and C[c]["hpi_eligible"]]
        el.sort(key=lambda c: -C[c]["hpi"])
        return el[:n], "أعلى مؤشر أولوية بين الخلايا المؤهّلة"
    # spread: a k x k lattice over the bounding box, nearest cell to each block centre
    k = max(1, int(math.ceil(math.sqrt(n))))
    xs = [C[c]["lon"] for c in ids]
    ys = [C[c]["lat"] for c in ids]
    w, e, s_, no = min(xs), max(xs), min(ys), max(ys)
    dx = (e - w) / k or 1e-9
    dy = (no - s_) / k or 1e-9
    blocks = {}
    for c in ids:
        bi = min(k - 1, int((C[c]["lon"] - w) / dx))
        bj = min(k - 1, int((C[c]["lat"] - s_) / dy))
        blocks.setdefault((bi, bj), []).append(c)
    out = []
    for (bi, bj), members in sorted(blocks.items()):
        cx = w + (bi + 0.5) * dx
        cy = s_ + (bj + 0.5) * dy
        out.append(min(members, key=lambda c: (C[c]["lon"] - cx) ** 2 + (C[c]["lat"] - cy) ** 2))
    out.sort(key=lambda c: -(C[c]["lst"] if C[c]["lst"] is not None else -999))
    return out[:n], "عيّنات موزّعة جغرافياً"


def place_image_overview(key, name_ar=None):
    """TASK 2: an area view FIRST, with named options - not six unexplained cells."""
    import geo_service as G
    g = G.by_key(key)
    if not g:
        return None
    bb = place_bbox(key)
    cells = _place_cells(key)
    try:
        import image_resolver
        n_sci = sum(1 for c in cells if image_resolver.has_image(c))
    except Exception:
        n_sci = 0
    nm = name_ar or g["name_ar"]
    return _res("GEO_PLACE_IMAGE_MENU", "OK", {
        "status": "OK", "place_key": key, "name_ar": nm, "level": g["kind"],
        "n_cells": len(cells), "n_cells_with_scientific_image": n_sci,
        "bbox": bb,
        "overview": {"kind": "area", "place_key": key, "name_ar": nm, "bbox": bb},
        "sampling_doc_ar": _SAMPLE_DOC_AR,
        "views": [
            {"id": "aerial", "label_ar": "نظرة جوية تفصيلية على كل المنطقة",
             "query": "نظرة جوية على %s" % nm},
            {"id": "hottest", "label_ar": "أحر المواقع",
             "query": "وين أحر مكان بـ%s؟" % nm},
            {"id": "priority", "label_ar": "أعلى المواقع أولوية",
             "query": "وين أعلى أولوية بـ%s؟" % nm},
            {"id": "spread", "label_ar": "عيّنات موزّعة جغرافياً",
             "query": "عيّنات موزّعة من %s" % nm},
            {"id": "scientific", "label_ar": "الصور العلمية (Sentinel-2)",
             "query": "الصور العلمية لـ%s" % nm},
        ]},
        {"action": "show_place", "place_key": key, "layer": "lst",
         "navigate": True, "zoom_to_bounds": True})


def place_cells_answer(key, how, n=6, name_ar=None, require_image=False):
    """The cells behind one of those options, with the selection method stated."""
    import geo_service as G
    g = G.by_key(key)
    nm = name_ar or (g and g["name_ar"]) or ""
    ids, method = pick_cells(key, how, n=n, require_image=require_image)
    if not ids:
        return _res("GEO_PLACE_CELLS", "NO_DATA",
                    {"status": "NO_DATA", "name_ar": nm, "how": how,
                     "reason": "no cell in this place matches that selection"})
    C = G._cells()
    # Phase 12 TASK 3. These rows feed the SAME chat table as every other ranked answer,
    # which reads lst / hpi / tier. Emitting observed_lst_c / hpi_corrected / hpi_tier here
    # made every value in that table render as a dash while the cell ids showed fine.
    # One schema now, with the authoritative names kept alongside for API consumers.
    import answer_formatter as _af
    rows = [{"cell_id": c,
             "lst": C[c]["lst"], "hpi": C[c]["hpi"],
             "tier": _af.hpi_tier_ar(C[c]["tier"]),
             "observed_lst_c": C[c]["lst"], "hpi_corrected": C[c]["hpi"],
             "hpi_tier": C[c]["tier"],
             "lon": C[c]["lon"], "lat": C[c]["lat"]} for c in ids]
    return _res("GEO_PLACE_CELLS", "OK", {
        "status": "OK", "place_key": key, "name_ar": nm, "how": how,
        "method_ar": method, "sampling_doc_ar": (_SAMPLE_DOC_AR if how == "spread" else None),
        "scientific_only": require_image,
        "cells": ids, "rows": rows,
        "rank_field": "hpi" if how == "priority" else "lst"},
        {"action": "show_cells_in_place", "place_key": key, "cell_ids": ids, "layer":
            "hpi" if how == "priority" else "lst"})


# ======================================= Phase 11C: geographic conversation follow-ups
# The sequence this fixes, verbatim from the bug report:
#   "شو درجة الحرارة ب صويلح؟"  -> stats           (geo_place := صويلح)
#   "اعطيني صورة"               -> used to ask for a cell id; now: imagery for صويلح
#   "لصويلح"                    -> used to repeat the stats; now: answers the PENDING need
_IMG_ASK = [_norm(w) for w in ["صوره", "صورة", "صور", "ورجيني صوره", "اعطيني صوره",
                               "بدي صوره", "شوفيني صوره", "صورتها", "صورته", "صورهم",
                               "منظر", "شكلها", "شكله"]]
_PLACE_PRON = [_norm(w) for w in ["فيها", "فيه", "هناك", "هنيك", "هونيك", "بهاي المنطقه",
                                  "بالمنطقه", "عندها", "عنده", "منها", "منه", "تبعها",
                                  "تبعه", "ها", "قارنها", "قارنه"]]
_HOT_IN = [_norm(w) for w in ["احر", "اسخن", "اعلى حراره", "اشد حراره", "اكثر حراره"]]
_PRIO_IN = [_norm(w) for w in ["اولوي", "hpi", "موشر", "اولى بالتدخل", "اولى"]]
_SPREAD = [_norm(w) for w in ["عينات", "عينه موزع", "موزعه", "موزعين", "عينات موزعه"]]
_AERIAL = [_norm(w) for w in ["نظره جويه", "جويه", "من فوق", "نظره عامه", "عامه عالمنطقه"]]
_SCI_IMG = [_norm(w) for w in ["العلميه", "علميه", "sentinel", "سنتينل", "الصور العلميه"]]
_CMP_WITH = [_norm(w) for w in ["قارن", "قارنها", "قارنه", "مقارنه"]]
_BARE_PLACE_RE = re.compile(r"^(ل|لـ|في|ب|بـ|عن|على)?\s*(.{2,40})$")


_WHERE_WORD = [_norm(w) for w in ["وين", "أين", "اين", "فين", "where"]]
_SINGULAR = [_norm(w) for w in ["مكان", "موقع", "نقطه", "خليه", "بقعه", "منطقه وحده"]]
_PLURAL = [_norm(w) for w in ["اماكن", "مواقع", "نقاط", "خلايا", "بقع"]]


def _geo_of(state):
    g = (state or {}).get("geo_place") or None
    return g if (g and g.get("key")) else None


def followup(text, state, parsed=None):
    """Resolve a message against the conversation's GEOGRAPHIC context.

    Returns a routed result, or None to leave the message to the normal pipeline. It never
    invents a place: with no place in the message and none in the session, it ASKS.
    """
    if not config.GEO_ENABLED:
        return None
    tn = _norm(text or "")
    if not tn or _CELL_ID(text):
        return None                      # an explicit cell id always wins
    # Phase 12 TASK 12. followup() runs BEFORE maybe_answer(), so a request to analyse a
    # phone photo was being read as "an image, for which place?" and answered with
    # GEO_NEED_PLACE. There is no place that would make it answerable: the refusal is
    # about the capability, not the geography, so it is settled here first.
    _u = upload_answer(tn)
    if _u is not None:
        return _u
    geo = _geo_of(state)
    need = (state or {}).get("pending_need") or None
    found = G.find_distinct(text)
    named = found[0]["place"] if found else None

    # ---- (a0) Phase 12: follow-ups that reuse the places already on the table -----------
    # Three cases the independent suite caught, all of them the same mistake: the message
    # is clear about WHAT is wanted but names no place, and the session already knows
    # which places are being discussed. Asking again would be the assistant forgetting
    # its own last answer.
    prev = (state or {}).get("geo_compare_keys") or []
    cur = [geo] if geo else []
    keys = [k for k in (prev or cur) if k]

    # Phase 12C: "وين الأولوية أعلى؟" / "مين أسخن؟" right after a comparison means
    # "which of the two we are discussing", not "rank the whole city". Without this the
    # answer silently changed subject to citywide cells.
    _WHICH = [_norm(w) for w in ["وين", "مين", "أي وحدة", "اي وحده", "أيهما", "which"]]
    _MORE = [_norm(w) for w in ["اعلى", "أعلى", "اكتر", "أكثر", "اكثر", "اسخن", "أسخن",
                                "اكبر", "أكبر", "higher", "hotter", "more"]]
    import query_frame
    _f0 = query_frame.Frame(text)
    # Phase 13: "وين أعلى 5 خلايا حرارة؟" asks for cells, not "which of these two"
    if (not found and len(keys) >= 2 and _has(tn, _WHICH) and _has(tn, _MORE)
            and not _CELL_ID(text) and not _f0.cells and not _f0.level and not _f0.spots):
        pls = [G.by_key(k) for k in keys[:2]]
        pls = [x for x in pls if x and x.get("has_polygon")]
        if len(pls) == 2:
            out = G.compare([place_group(p) for p in pls])
            out["status"] = "OK"
            out["place_keys"] = [p["key"] for p in pls]
            return _res("GEO_PLACE_COMPARE", "OK", out,
                        {"action": "show_places", "layer": ("hpi" if _has(tn, _HPI) else "lst"),
                         "place_keys": [p["key"] for p in pls],
                         "navigate": True, "zoom_to_bounds": True})

    mi_f = metric_intent(tn)
    if mi_f == "high_priority_area_pct" and not found and keys:
        pseudo = []
        for k in keys[:2]:
            pl = G.by_key(k)
            if pl:
                pseudo.append({"place": pl})
        if pseudo:
            return _priority_share(pseudo, tn)

    # "طيب جرب 6 نقاط مئوية" - same intervention, new amount, same area
    sc = (state or {}).get("scenario") or {}
    if (sc.get("scope") == "place" and sc.get("place_key") and not found
            and re.search(r"\d", tn) and (_has(tn, _PP_WORDS) or _has(tn, _SCN_TRIGGER)
                                           or _has(tn, [_norm(w) for w in
                                                        ["جرب", "جربي", "طيب", "وكمان"]]))):
        pl = G.by_key(sc["place_key"])
        if pl:
            prev_type = ((sc.get("spec") or {}).get("type")) or "trees"
            # carry the intervention forward unless a new one is named; only the number changed
            import query_frame
            _f = query_frame.Frame(text)
            if _f.amount and not (_f.amount["percent"] and not _f.amount["points"]):
                return area_scenario(tn, pl, text, stype=_f.type or prev_type,
                                     amount=_f.amount["value"])

    # ---- (a) the user is answering a question we asked ("لصويلح") ----------------------
    if need and named:
        want = need.get("for")
        if not named["has_polygon"]:
            return _res("GEO_PLACE_NO_POLYGON", "CLARIFICATION_REQUIRED", {
                "status": "CLARIFICATION_REQUIRED", "name_ar": named["name_ar"],
                "kind": named["kind"], "lon": named.get("lon"), "lat": named.get("lat"),
                "radius_possible": named.get("lon") is not None, "default_radius_m": 1000,
                "reason": "no verified boundary polygon for this name",
                "pending": pending_for(tn, text, named),
                "offer_tools": True}, _map_for(named, navigate=True))
        return _run_for_place(want, named["key"], named["name_ar"], tn)

    # ---- (b) an image request with no place of its own -----------------------------------
    # Discourse rule: a request that points BACK at cells the last answer listed
    # ("ورجيني صورهم", "عندك صور الهم", "ورجيني صورته") is about those cells, not about the
    # place. context_resolver already decides that, so let it, and step aside when it does -
    # including when it wants to ask WHICH cell, which is still a cell question.
    try:
        import context_resolver as _cr
        _ref = _cr.resolve(text, state or {})
    except Exception:
        _ref = {"kind": None}
    if _ref.get("kind") in ("cells", "ambiguous"):
        return None
    if _has(tn, _IMG_ASK) and not named:
        if geo and geo.get("has_polygon"):
            return _run_for_place("image", geo["key"], geo["name_ar"], tn)
        return _res("GEO_NEED_PLACE", "CLARIFICATION_REQUIRED", {
            "status": "CLARIFICATION_REQUIRED", "need": "place", "for": "image",
            "reason": "an image request with no place and no geographic context",
            "examples_ar": ["لصويلح", "صور ماركا", "صورة الخلية 71198"]})

    # ---- (c) an image request that DOES name a place --------------------------------------
    if _has(tn, _IMG_ASK) and named and named["has_polygon"]:
        return _run_for_place("image", named["key"], named["name_ar"], tn)

    if not geo:
        return None                      # nothing else here works without a remembered place

    key, nm = geo["key"], geo["name_ar"]
    refers = _has(tn, _PLACE_PRON) or (named and named["key"] == key)

    # ---- (d) "وين أحر مكان فيها؟" / "شو الأولوية هناك؟" -----------------------------------
    # "أحر مكان" is singular: answer with ONE location, so a later "ورجيني صورته" has exactly
    # one referent instead of being sent back as "which one?".
    # "شو مؤشر الأولوية بلواء سحاب؟" names the place and asks for its value, not for its cells
    by_name = bool(named) and not (_has(tn, _HOT_IN) or _has(tn, _WHERE_WORD) or _has(tn, _SINGULAR)
                                   or _has(tn, _PLURAL))
    if refers and not by_name and (_has(tn, _HOT_IN) or _has(tn, _PRIO_IN)):
        # "شو الأولوية هناك؟" right after ONE location was given means that location, not the
        # whole place again: the cell machinery owns that, so step aside.
        cells_now = (state or {}).get("cells") or []
        if (len(cells_now) == 1 and not _has(tn, _HOT_IN)
                and not _has(tn, _AREA_WORD) and not _has(tn, _PLURAL)):
            return None
        how = "priority" if _has(tn, _PRIO_IN) else "hottest"
        return place_cells_answer(key, how, _asked_count(tn), nm)

    # ---- (e) "قارنها مع لواء ماركا" --------------------------------------------------------
    # Phase 13: "مع" only as a word of its own. As a fragment it sits inside "الجامعة", so asking
    # about لواء الجامعة after any other district came back as a comparison of the two.
    if (_has(tn, _CMP_WITH) or "مع" in tn.split()) and named and named["key"] != key:
        if not named["has_polygon"]:
            return _res("GEO_PLACE_NO_POLYGON", "CLARIFICATION_REQUIRED", {
                "status": "CLARIFICATION_REQUIRED", "resolved": [nm],
                "unresolved": [{"name_ar": named["name_ar"], "kind": named["kind"],
                                "lon": named.get("lon"), "lat": named.get("lat"),
                                "radius_possible": named.get("lon") is not None}],
                "reason": "a comparison needs a verified boundary for BOTH sides"})
        out = G.compare([place_group({"name_ar": nm, "key": key}), place_group(named)])
        out["status"] = "OK"
        out["place_keys"] = [key, named["key"]]
        return _res("GEO_PLACE_COMPARE", "OK", out,
                    {"action": "show_places", "place_keys": [key, named["key"]], "layer": "lst",
                     "navigate": True, "zoom_to_bounds": True})

    # ---- (f) the named views of the imagery menu --------------------------------------------
    if _has(tn, _AERIAL) and (refers or not named):
        return place_image_overview(key, nm)
    if _has(tn, _SPREAD) and (refers or not named):
        return place_cells_answer(key, "spread", 6, nm)
    if _has(tn, _SCI_IMG) and (refers or not named):
        return place_cells_answer(key, "spread", 6, nm, require_image=True)
    return None


def _asked_count(tn, default=5):
    """How many locations the question asks for: an explicit number, else singular -> 1."""
    m = re.search(r"(?<!\d)(\d{1,2})(?!\d)", tn)
    if m:
        return max(1, min(int(m.group(1)), 12))
    if _has(tn, _PLURAL):
        return default
    if _has(tn, _SINGULAR):
        return 1
    return default


def _run_for_place(want, key, name_ar, tn):
    """Carry out a pending or just-resolved intent for a verified place."""
    if want == "image":
        if _has(tn, _HOT_IN):
            return place_cells_answer(key, "hottest", _asked_count(tn, 6), name_ar)
        if _has(tn, _PRIO_IN):
            return place_cells_answer(key, "priority", _asked_count(tn, 6), name_ar)
        if _has(tn, _SPREAD):
            return place_cells_answer(key, "spread", 6, name_ar)
        if _has(tn, _SCI_IMG):
            return place_cells_answer(key, "spread", 6, name_ar, require_image=True)
        return place_image_overview(key, name_ar)        # TASK 2: the area view first
    if want in ("why", "cells", "scenario", "proposed"):
        import frame_router as _FR
        a = _FR.area_of_place(G.by_key(key))
        if want == "why":
            return _FR.why(a, _FR.area_city())
        if want == "proposed":
            return _FR.area_metrics([a], "proposed_intervention_pp")
        if want == "cells":
            return _FR.area_cells(a, "hottest", 1)
        return _FR.scenario(a, None, None)
    if want == "stats":
        import geo_service as _G
        st = dict(_G.place_stats(key), city=_G.city_reference())
        if st.get("status") == "OK":
            return _res("GEO_PLACE_STATS", "OK", st,
                        {"action": "show_place", "place_key": key, "layer": "lst",
         "navigate": True, "zoom_to_bounds": True})
    return place_image_overview(key, name_ar)


_CELL_ID_RE2 = re.compile(r"\b\d{4,6}\b")


def _CELL_ID(text):
    return bool(_CELL_ID_RE2.search(text or ""))
