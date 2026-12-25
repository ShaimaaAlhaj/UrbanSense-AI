# -*- coding: utf-8 -*-
"""Phase 13 TASK 8 - answer from the whole FRAME of a question, not from its first keyword.

Runs before the keyword routes. It either accounts for every part it recognised (place, level,
direction, "inside it", why, amount...) or returns None and leaves the message to the routes
that existed before. It never invents a boundary, a value or a default intensity.

An AREA here is {"label_ar", "pairs", "coverage", "selection", "key"?, "place"?}: a verified
unit or something the user drew. Every metric is computed the same way for both.
"""
import re

import arabic_nlp as anlp
import geo_router as GR
import geo_service as G
import query_frame as QF
import selection_geometry as SG

_res = GR._res
LIMITS_PP = {"trees": 100.0, "cool-roofs": 85.0, "pavement": 40.0}   # the heat site's own inputs
TYPE_AR = {"trees": "التشجير", "cool-roofs": "الأسطح العاكسة", "pavement": "الرصف العاكس"}
_OFF1 = [w for w in GR._OFF_TOPIC if " " not in w]
_OFF2 = [w for w in GR._OFF_TOPIC if " " in w]
_RANKW = QF._bank("رتب رتبي رتبلي رتبيلي ترتيب rank ranking sort")
_HOT_Q = QF._bank("سخنة سخن حارة حار باردة بارد ساخنة")
SEL_METRICS = ("hottest", "coolest", "priority", "why", "eligible_area_pct", "high_priority_area_pct",
               "proposed_intervention_pp", "tree_fraction_observed")


# ---------------------------------------------------------------------------- areas
def area_of_place(p):
    g = GR.place_group(p)
    return {"label_ar": p["name_ar"], "pairs": g["cells"], "coverage": g["coverage"],
            "selection": "verified_polygon", "key": p["key"], "place": p,
            "level": p.get("kind")}


def area_city():
    import cell_predictors as CP
    return {"label_ar": "منطقة الدراسة كلها", "pairs": list(CP.city_weights().items()),
            "coverage": None, "selection": "citywide", "key": None}


def _agg(a):
    return G.aggregate(a["pairs"], a["label_ar"], a["selection"],
                       weight_basis=("exact_polygon" if a["selection"] == "verified_polygon"
                                     else "exact_selection"), coverage=a.get("coverage"))


def _map(areas, layer="lst"):
    ks = [a["key"] for a in areas if a.get("key")]
    if not ks:
        return None
    if len(ks) == 1:
        return {"action": "show_place", "place_key": ks[0], "layer": layer, "navigate": True,
                "zoom_to_bounds": True}
    return {"action": "show_places", "place_keys": ks, "layer": layer, "navigate": True,
            "zoom_to_bounds": True}


# ---------------------------------------------------------------------------- answers
def need_place(what):
    return _res("GEO_NEED_PLACE", "CLARIFICATION_REQUIRED", {
        "status": "CLARIFICATION_REQUIRED", "need": "place", "for": what,
        "reason": "the question refers to an area and none is in play",
        "examples_ar": ["لصويلح", "لواء ماركا"], "offer_tools": True})


def no_boundary(name, pending, kind="landmark", place=None, note_ar=None):
    p = place or {}
    return _res("GEO_PLACE_NO_POLYGON", "CLARIFICATION_REQUIRED", {
        "status": "CLARIFICATION_REQUIRED", "location_status": SG.NO_BOUNDARY,
        "name_ar": name, "kind": p.get("kind") or kind, "key": p.get("key"),
        "lon": p.get("lon"), "lat": p.get("lat"),
        "radius_possible": p.get("lon") is not None, "default_radius_m": 1000,
        "note_ar": note_ar, "reason": "no verified boundary for this name",
        "pending": pending, "offer_tools": True},
        GR._map_for(p, navigate=True) if p.get("lon") is not None else None)


def pending(metric):
    return {"intent": "GEO_SELECTION_METRIC", "intervention": None, "scenario_params": {},
            "missing": ["geometry"], "metric": metric}


def area_cells(a, how, n):
    """The hottest / coolest / highest-priority cells inside ANY area."""
    C = G._cells()
    ids = sorted({int(c) for c, w in a["pairs"] if w > 0 and int(c) in C})
    if how == "priority":
        ids = [c for c in ids if C[c]["hpi"] is not None and C[c]["hpi_eligible"]]
        ids.sort(key=lambda c: (-C[c]["hpi"], c))
        method = "أعلى مؤشر أولوية بين الخلايا المؤهّلة"
    else:
        ids = [c for c in ids if C[c]["lst"] is not None]
        ids.sort(key=lambda c: ((C[c]["lst"] if how == "coolest" else -C[c]["lst"]), c))
        method = "أقل حرارة سطح مرصودة" if how == "coolest" else "أعلى حرارة سطح مرصودة"
    ids = ids[:max(1, min(int(n), 12))]
    if not ids:
        return _res("GEO_PLACE_CELLS", "NO_DATA", {
            "status": "NO_DATA", "name_ar": a["label_ar"], "how": how,
            "reason": "no cell in this area qualifies"})
    import answer_formatter as af
    rows = [{"cell_id": c, "lst": C[c]["lst"], "hpi": C[c]["hpi"],
             "tier": af.hpi_tier_ar(C[c]["tier"]), "observed_lst_c": C[c]["lst"],
             "hpi_corrected": C[c]["hpi"], "hpi_tier": C[c]["tier"],
             "lon": C[c]["lon"], "lat": C[c]["lat"]} for c in ids]
    layer = "hpi" if how == "priority" else "lst"
    return _res("GEO_PLACE_CELLS", "OK", {
        "status": "OK", "place_key": a.get("key"), "name_ar": a["label_ar"], "how": how,
        "method_ar": method, "sampling_doc_ar": None, "scientific_only": False,
        "cells": ids, "rows": rows, "rank_field": layer, "coverage": a.get("coverage")},
        ({"action": "show_cells_in_place", "place_key": a["key"], "cell_ids": ids, "layer": layer}
         if a.get("key") else {"action": "show_cells", "cell_ids": ids, "layer": layer}))


def why(a, b, metric="lst", claim_ar=None):
    """Measured differences between two areas and how the existing model used them."""
    import cell_predictors as CP
    sa, sb = _agg(a), _agg(b)
    if sa.get("status") != "OK" or sb.get("status") != "OK":
        return None
    ex = CP.explain(dict(a["pairs"]), dict(b["pairs"]), sa["mean_observed_lst_c"],
                    sb["mean_observed_lst_c"])
    if ex is None:
        return None
    return _res("GEO_WHY", "OK", {
        "status": "OK", "metric": metric, "a": sa, "b": sb, "a_label": a["label_ar"],
        "b_label": b["label_ar"], "b_is_city": b["selection"] == "citywide",
        "explanation": ex, "premise_holds": sa["mean_observed_lst_c"] > sb["mean_observed_lst_c"],
        "place_keys": [x["key"] for x in (a, b) if x.get("key")],
        "key": a.get("key"),
        "groups": [{"key": x["key"]} for x in (a, b) if x.get("key")],
        "limits_ar": ("هاد وصف لفروقات مقاسة ولكيف استعملها النموذج، مش إثبات سبب. "
                      "عوامل مثل حركة السير أو الرياح أو الحرارة الناتجة عن النشاط البشري "
                      "مش داخلة بالنموذج، فما بقدر أحكي عنها.")}, _map([a, b]))


def area_metrics(areas, metric):
    """Observed tree cover, eligible share and priority share - for one or two areas."""
    import cell_predictors as CP
    import scenario_spatial as SP
    out = []
    for a in areas[:2]:
        s = _agg(a)
        if s.get("status") != "OK":
            continue
        m = CP.means(dict(a["pairs"])) or {}
        r = SP.run_for_cells({int(c): float(w) for c, w in a["pairs"]},
                             {"type": "trees", "parameters": {"tree_increase_pp": 3.0}},
                             a["label_ar"], coverage=a.get("coverage"))
        out.append({"key": a.get("key"), "name_ar": a["label_ar"], "level": a.get("level"),
                    "tree_fraction_pct": round(100 * m["tree_fraction"], 2) if m else None,
                    "ndvi": round(m["ndvi"], 3) if m else None,
                    "area_eligible_km2": r.get("area_eligible_km2"),
                    "area_valid_km2": r.get("area_valid_km2"),
                    "eligible_area_pct": r.get("eligible_area_pct"),
                    "high_priority_area_pct": s.get("high_priority_area_pct"),
                    "hpi_eligible_area_km2": s.get("hpi_eligible_area_km2"),
                    "coverage": a.get("coverage")})
    if not out:
        return None
    return _res("GEO_AREA_METRIC", "OK", {
        "status": "OK", "metric": metric, "places": out, "key": out[0]["key"],
        "rule_ar": ("القاعدة: حرارة متوقَّعة ضمن أعلى 20٪ بالمدينة، بناء بين 25٪ و90٪، أرض جرداء "
                    "لحد 50٪، انحدار لحد 15°، وغطاء شجري أقل من 10٪. هاد فرز أولي ببيانات "
                    "مفتوحة، مش حكم على إمكانية الزراعة بالموقع.")}, _map(areas))


def scenario(area, stype, amount, unit_points=True):
    """A scenario over one area, or a named reason it cannot run as asked."""
    import scenario_spatial as SP
    base = {"name_ar": area["label_ar"], "place_key": area.get("key"), "type": stype}
    if stype is None:
        return _res("GEO_SCENARIO_NEEDS_TYPE", "NEEDS_CLARIFICATION", dict(
            base, status="NEEDS_CLARIFICATION", value=amount,
            question_ar="أي تدخّل بالضبط: تشجير، أسطح عاكسة، ولا رصف عاكس؟",
            options=["تشجير", "أسطح عاكسة", "رصف عاكس (استكشافي)"]))
    if amount is None:
        return _res("GEO_SCENARIO_NEEDS_AMOUNT", "NEEDS_CLARIFICATION", dict(
            base, status="NEEDS_CLARIFICATION",
            question_ar=("قديش الزيادة بالنقاط المئوية؟ المستويات المختبرة بالمشروع 3 و6."
                         if stype == "trees" else
                         "قديش الزيادة بالانعكاسية، بالنقاط المئوية؟ (مثلاً 20)")))
    lim = LIMITS_PP[stype]
    if not 0 < amount <= lim:
        return _res("GEO_SCENARIO_INVALID_AMOUNT", "INVALID_INPUT", dict(
            base, status="INVALID_INPUT", value=amount, limit_pp=lim,
            reason_ar=("رفضت أشغّل %s بقيمة %g نقطة مئوية، لأن القيمة لازم تكون أكبر من صفر "
                       "ولحد %g. ما رح أقرّب الرقم من عندي، اكتبلي قيمة ضمن هاد المدى."
                       % (TYPE_AR[stype], amount, lim))))
    if not unit_points:
        return _res("GEO_SCENARIO_UNIT_AMBIGUOUS", "NEEDS_CLARIFICATION", dict(
            base, status="NEEDS_CLARIFICATION", value=amount,
            question_ar=("قصدك %g نقاط مئوية بتنضاف على نسبة الغطاء الحالية، ولا زيادة %g بالمئة "
                         "من قيمتها الحالية؟" % (amount, amount)),
            why_ar="التنتين مش نفس الشي، والنموذج بيشتغل بالنقاط المئوية."))
    if stype == "trees":
        par = {"tree_increase_pp": float(amount)}
    elif stype == "cool-roofs":
        par = {"roof_reflectance_pp": float(amount), "treated_fraction_pct": 100.0,
               "data_mode": "standard", "prioritize_hottest_20pct": False}
    else:
        par = {"pavement_reflectance_pp": float(amount), "treated_fraction_pct": 100.0,
               "prioritize_hottest_20pct": False}
    spec = {"type": stype, "parameters": par}
    if area.get("key"):
        r = SP.run_for_place(area["key"], spec, area["label_ar"])
    else:
        r = SP.run_for_cells({int(c): float(w) for c, w in area["pairs"]}, spec,
                             area["label_ar"], selection_kind="user_defined",
                             coverage=area.get("coverage"))
    if r.get("status") != "OK":
        return _res("GEO_SCENARIO_UNAVAILABLE", r.get("status", "UNAVAILABLE"), r)
    if stype == "trees" and amount > 20:
        r["policy_note_ar"] = ("%g نقطة مئوية قيمة استكشافية: برّا المدى اللي بياناته كثيفة (لحد 20)، "
                               "فاعتبر النتيجة تقريبية وشوف حصة الخلايا ضعيفة الإسناد بالتفاصيل."
                               % amount)
    return _res("GEO_AREA_SCENARIO", "OK", r, (
        {"action": "scenario_in_place", "place_key": area["key"], "layer": "lst",
         "scenario": spec} if area.get("key") else None))


def intervention_first(areas):
    """"مين أولى بالتدخل؟" for places already named: the documented priority share decides."""
    found = [{"place": a["place"]} for a in areas if a.get("place")]
    r = GR._priority_share(found, "")
    if r is None:
        return None
    ps = [p for p in r["data"]["places"] if p.get("high_priority_area_pct") is not None]
    if ps:
        top = max(ps, key=lambda p: p["high_priority_area_pct"])
        r["data"]["first_ar"] = top["name_ar"]
    return r


# ---------------------------------------------------------------------------- names
def find_places(text):
    """(matches, how_it_was_read). Elongated letters are read through, and said so."""
    f = G.find_distinct(text)
    if f:
        return f, None
    t2 = respell(text)
    if t2 != text:
        f = G.find_distinct(t2)
        if f:
            return f, f[0]["place"]["name_ar"]
    return [], None


def respell(text):
    """The message with a place name spelled the usual way, or the message as it is."""
    t2 = QF.collapse_elongation(text)
    if G.find_distinct(t2):
        return t2
    # a final ا written ه (ماركه): one sound, two spellings. Only when it lands exactly
    # on a place we have, and always said back to the user.
    t3 = re.sub(r"(?<=\w{3})[هة](?=[\s؟?!.،]|$)", "ا", text)
    if t3 != text:
        if any(m["place"].get("has_polygon") for m in G.find_distinct(t3)):
            return t3
    return t2


def suggest(text, fr):
    """One spelling away from exactly one place we have a boundary for -> ask, don't assume."""
    names = {}
    for g in G._gazetteer():
        if g["has_polygon"]:
            for v in G._variants(g["norm_ar"]):
                if len(v) >= 4 and " " not in v:
                    names.setdefault(v, g)
    hit = {}
    for w, st in zip(fr.words, fr.stems):
        if len(w) < 4 or any(s in QF.HEAT or s in QF.HPIW or s in QF.AREAW for s in st):
            continue
        for s in st:
            for v, g in names.items():
                if len(s) >= 4 and QF.edit1(s, v):
                    hit[g["key"]] = (g, w, v)
    return list(hit.values())[0] if len({G._base(h[0]["name_ar"]) for h in hit.values()}) == 1 else None


# ---------------------------------------------------------------------------- the router
def answer(text, state=None, sel_area=None, fr=None):
    """A routed result, or None when an earlier-phase route should handle the message.

    sel_area: a zero-argument callable returning the drawn area in play, or None.
    """
    fr = fr or QF.Frame(text)
    st = state or {}
    tn = fr.tn
    if not tn or GR.upload_answer(tn) is not None:
        return None
    # ---- subjects with no data behind them, settled before any place or pronoun ---------------
    found, read_as = find_places(text)
    nd = no_data_subject(text, fr, found)
    if nd is not None:
        return nd
    # east and west of the city in one question, however it is worded ("شرق عمّان ولا غربها؟")
    if not found and re.search(r"(?:^|\W)[وبلف]?(?:ال)?شرق", tn) and re.search(r"(?:^|\W)[وبلف]?(?:ال)?غرب", tn):
        return GR.maybe_answer("قارن بين عمان الشرقية وعمان الغربية")
    return _answer_in_scope(text, fr, st, tn, found, read_as, sel_area, state)


def no_data_subject(text, fr, found=None):
    """Prices, opening hours, accidents, live weather: refused before a place name or a
    pronoun can turn them into heat statistics."""
    tn = fr.tn
    if found is None:
        found, _ = find_places(text)
    if fr.accident and not GR._has(tn, GR._COMPLAINT):
        return _res("TRAFFIC_UNAVAILABLE", "NOT_SUPPORTED", {
            "status": "NOT_SUPPORTED", "topic": "accidents",
            "reason_ar": ("ما عندي بيانات حوادث، لا حيّة ولا مؤرشفة. اللي عندي بموضوع السير هو "
                          "محاكاة لممر واحد بشارع الملكة رانيا، مش حالة الشوارع هلأ.")})
    nm = found[0]["place"]["name_ar"] if found else None
    r = _no_such_data(fr, tn, nm) or _other_period(fr, nm) or _other_road(fr, tn, found)
    if r is not None:
        return r
    in_scope = fr.heat or fr.hpi or fr.type or GR._has(tn, GR._IN_SCOPE_SUBJECT)
    off = fr.opening or bool(fr.all & set(_OFF1)) or GR._has(tn, _OFF2)
    if off and not in_scope:
        return _res("OUT_OF_SCOPE", "NOT_SUPPORTED", {
            "status": "NOT_SUPPORTED",
            "named_place": found[0]["place"]["name_ar"] if found else None,
            "reason_ar": ("هاد الموضوع خارج نطاق النظام. اللي عندي: حرارة سطح الأرض، مؤشر "
                          "الأولوية الحرارية، الغطاء الأرضي، الصور الفضائية، وسيناريوهات التدخّل.")})
    if (fr.air or (fr.live and fr.heat)) and not fr.type and not GR._has(tn, GR._TRAFFIC):
        nm = found[0]["place"]["name_ar"] if found else None
        if nm is None:
            import arabic_nlp
            if arabic_nlp.parse(text).intent == "OUT_OF_SCOPE":
                return None                    # the citywide refusal, which offers the LST mean
        return _res("GEO_METRIC_UNAVAILABLE", "NOT_SUPPORTED", {
            "status": "NOT_SUPPORTED", "metric": "air_temperature", "name_ar": nm,
            "suggested_query": "شو حرارة سطح الأرض %s؟" % ("ب" + nm if nm else "بأمانة عمان"),
            "reason_ar": ("ما عندي حرارة الجو ولا قياسات مباشرة لليوم. اللي عندي حرارة سطح الأرض: "
                          "وسيط صيفي من لاندسات للسنوات 2021–2025. إذا بتناسبك، اسألني «شو حرارة "
                          "سطح الأرض %s؟»" % ("ب" + nm if nm else "بصويلح"))})
    return None


HAVE_AR = ("اللي عندي: حرارة سطح الأرض، مؤشر الأولوية الحرارية، الغطاء الشجري والأرضي، الصور الفضائية، "
           "وتجارب التشجير والأسطح العاكسة والرصف.")
_NODATA = QF._bank("تلوث التلوث ملوث ملوثة ضجيج ضوضاء كربون انبعاثات غبار تكلفة كلفة يكلف بيكلف تكلف بتكلف ميزانية تمويل "
                   "مي مياه ري سقاية كهربا كهرباء استهلاك فاتورة أمراض مرض وفيات فقر "
                   "cost costs budget pollution noise water electricity")
# asking about a place in general: the area card is the right answer to these
_ABOUT = QF._bank("عمان عمّان الكبرى الأردن امانة أمانة ضمن تقرير كامل شامل كل اشي أشوف اشوف بشوف منشوف هيك هسا هلأ اليوم حاليا amman greater jordan area district report overview summary بين وبين معا الشي شي اشي إشي متل مثل حسب وحدة واحدة كلهم الثنين ثنين أول اول ثاني تاني between vs في فيها موجود موجودة بالضبط تقريبا حوالي وضع أوضاع الوضع حالة حال معلومات معلومة تفاصيل ملخص لمحة نظرة عامة "
                  "أخبار خبرني خبريني احكي احكيلي احكيلنا تحكيلي حكيلي قولي قلي قولولي عطيني اعطيني أعطيني ورجيني فرجيني ورجينا اعرض اعرضلي "
                  "عرض شوف نشوف بشوف أعرف اعرف نعرف بعرف عرفني حابب حابة رجاء شكرا مرحبا اهلا هلو صباح مسا مساء الخير النور سلام بالله عليك "
                  "يا ريت ياريت كثير كتير إلك الك الي إلي سؤال اسأل خريطة الخريطة خارطة حدود موقع موقعها مكانها تحديد حدد حددلي مركز "
                  "روح روحي انتقل افتح افتحي قرب قربي زوم اختار اختاري بيانات بياناتك بياناتكم إحصائيات احصائيات ارقام أرقام قيم مؤشرات عندك عندكم عنا "
                  "كان كانت كيف كيفها شلون منطقتي ساكن ساكنة هناك اليها إليها مع بدون كمان برضه أيضا بينها there info information about tell "
                  "details map please thanks hi hello zoom go")
_VAGUE = QF._bank("وضع الوضع حالة الحالة أوضاع الأوضاع")
_SEASON = QF._bank("شتا شتاء الشتا الشتاء شتوية خريف ربيع winter autumn spring fall")
_FUTURE = QF._bank("توقع توقعلي توقعي توقعيلي توقعات تنبأ تنبؤ مستقبل المستقبل مستقبلا forecast predict future")
_AHEAD = re.compile(r" (?:رح|راح|حت|سوف) (?:ت|ي)?(?:صير|كون|ضل|رتفع|زيد)|بعد (?:\w+ )?(?:سنه|سنين|سنوات|شهر|اشهر|شهور) "
                    r"|(?:السنه|العام|الصيف|الشهر) (?:الجاي|القادم)|in \d+ years|next (?:year|summer)")
_YEAR = re.compile(r"(?:^| )(?:و|ب|ل|سنه |عام |سنه ال|in |by )*((?:19|20)\d\d)(?= |$)")
_ROAD = re.compile(r"(?:^| )(?:و|ب|ل|ع|علي |في )*(?:ال)?(شارع|طريق|نفق|جسر|اوتوستراد|دوار|اشاره) ((?:ال)?\w{3,}(?: (?:ال)\w{3,})?)")


def _refuse(metric, reason_ar, nm=None, suggest=None):
    return _res("GEO_METRIC_UNAVAILABLE", "NOT_SUPPORTED", {
        "status": "NOT_SUPPORTED", "metric": metric, "name_ar": nm, "suggested_query": suggest,
        "reason_ar": reason_ar})


def _no_such_data(fr, tn, nm):
    """Costs, water, pollution, a COUNT of trees, or any quantity we do not hold: named and
    refused, instead of being answered with the area's temperature."""
    at = (" بـ«%s»" % nm) if nm else ""
    hit = next((w for w, st in zip(fr.words, fr.stems) if st & _NODATA), None)
    if hit and not (fr.accident or fr.opening):
        return _refuse("no_data", "ما عندي بيانات عن «%s»%s، فما بقدر أعطيك رقم. %s"
                       % (_shown(fr, hit), at, HAVE_AR), nm)
    if "عدد" in fr.all and fr.all & QF.TREEW and not fr.cells and not fr.scenario:
        return _refuse("tree_count", "ما عندي عدد الأشجار%s. اللي عندي نسبة الغطاء الشجري من المساحة. "
                       "إذا بتناسبك، اسألني «كم نسبة الأشجار%s؟»" % (at, (" ب" + nm) if nm else " بصويلح"), nm,
                       ("كم نسبة الأشجار ب%s؟" % nm) if nm else None)
    if not nm:
        return None
    if (fr.heat or fr.hpi or fr.type or fr.eligible or fr.image or fr.landcover or fr.cells or fr.cooling or fr.proposed
            or fr.scenario or fr.scenario_untyped or fr.compare or fr.air or fr.accident or fr.opening or fr.start
            or GR._has(tn, GR._IN_SCOPE_SUBJECT) or GR._has(tn, GR._OFF_TOPIC) or GR._has(tn, GR._TRAFFIC)
            or GR._has(tn, GR._COMPLAINT) or GR._has(tn, GR._M_INTERVENE) or GR._has(tn, GR._RADIUS) or fr.has(QF.PRIORITY_ACT)):
        return None
    import message_reader as MR
    names = {s for f in G.find_distinct(fr.raw) for v in G._variants(f["place"]["norm_ar"]) for s in v.split()}
    ok = (MR._FILL | QF.QUANT | QF.PCTW | QF.AREAW | QF.WHEREW | QF.WHOW | QF.LIVEW | QF.DEICTIC | names
          | set().union(*QF.LEVEL.values()) | QF.CMPW | QF.HYP | QF.WANT | QF.PROPW | QF.STARTW | QF.WHYW | QF.MAXW
          | QF.MINW | QF.THEM | QF.TRYW | QF.SCNW | QF.LANDW | _ABOUT)
    left = [w for w, st in zip(fr.words, fr.stems)
            if not (st & ok or re.match(r"^[\d.]+$", w) or w in QF._WORDNUM or QF._INSIDE.match(w))]
    if left and fr.has(QF.QUANT):
        return _refuse("unknown", "«%s» مش من الكميات اللي عندي%s، فما رح أعطيك رقم مكانها. %s"
                       % (" ".join(_shown(fr, w) for w in left[:3]), at, HAVE_AR), nm)
    if left:
        return _refuse("unknown", "ما عندي معلومات عن هاد الموضوع%s («%s»). %s"
                       % (at, " ".join(_shown(fr, w) for w in left[:3]), HAVE_AR), nm)
    return None


def _shown(fr, word):
    """A word as the user typed it."""
    return next((w for w in re.findall(r"[\w\u064b-\u0652]+", fr.raw) if QF._n(w) == word), word)


def _other_period(fr, nm):
    """A year, a season or a forecast the data does not cover."""
    if not (fr.heat or fr.hpi or fr.tree_share) or fr.cells or fr.scenario:
        return None
    ys = [int(y) for y in _YEAR.findall(fr.tn)]
    outside = [y for y in ys if not 2021 <= y <= 2025]
    ahead = fr.has(_FUTURE) or bool(_AHEAD.search(" " + fr.tn + " "))
    if not (outside or fr.has(_SEASON) or ahead or len(ys) == 1):
        return None
    at = (" ب" + nm) if nm else ""
    what = ("ما عندي توقعات للمستقبل" if ahead or any(y > 2025 for y in outside)
            else "ما عندي حرارة سنة %d لحالها" % ys[0] if ys and not outside
            else "ما عندي بيانات عن هالفترة")
    return _refuse("period", what + ". البيانات عندي وسيط أشهر الصيف (حزيران–آب) للسنوات 2021–2025 مع بعض، فما بقدر "
                   "أعطيك سنة أو فصل تاني منها. إذا بتناسبك، اسألني «شو حرارة سطح الأرض%s؟»" % (at or " بصويلح"),
                   nm, "شو حرارة سطح الأرض%s؟" % (at or " بأمانة عمان"))


def _other_road(fr, tn, found):
    """Traffic is modelled for one street. Another street, circle or district is told so."""
    t = tn
    for ph in GR._TRAFFIC_IN_PLACE:
        t = t.replace(ph, " ")
    if not GR._has(t, GR._TRAFFIC) or "رانيا" in t or "rania" in t or GR._has(tn, GR._COMPLAINT) or fr.type or fr.heat or fr.hpi:
        return None
    m = _ROAD.search(" " + t + " ")
    name = fr.circle or (("%s %s" % (_shown(fr, m.group(1)), " ".join(_shown(fr, w) for w in m.group(2).split()))) if m else None) \
        or (found[0]["place"]["name_ar"] if found else None)
    if name is None:
        return None
    return _res("TRAFFIC_UNAVAILABLE", "NOT_SUPPORTED", {
        "status": "NOT_SUPPORTED", "topic": "other_road",
        "reason_ar": ("ما عندي بيانات سير عن «%s»، لا حيّة ولا مؤرشفة. اللي عندي محاكاة لممر واحد: شارع الملكة رانيا "
                      "العبدالله. إذا بدك نتائجها، اسألني «شو وضع السير بشارع الملكة رانيا؟»" % name)})


_ADJ = {"شرقي": "شرق", "غربي": "غرب", "شمالي": "شمال", "جنوبي": "جنوب"}


def _part_of(tn, polys):
    for p in polys:                                   # "نص ماركا الشرقي", "ماركا الشرقية"
        for v in G._variants(p.get("norm_ar") or anlp.normalize(p["name_ar"])):
            bare = re.escape(re.sub(r"^(?:لواء|قضاء|بلديه|منطقه|حي|ناحيه) (?:ال)?|^ال", "", v))
            m = re.search(bare + r" (?:ال)?(شرقي|غربي|شمالي|جنوبي)ه?(?= |$)", tn)
            m = m or re.search(r"(?:قسم|جزء|طرف|جهه|منطقه|ناحيه|نص) (?:ال)(شرقي|غربي|شمالي|جنوبي)ه? (?:من|في|ب|ل)? ?(?:ال|لل|بال)?(?:لواء |قضاء )?(?:ال)?"
                               + bare + r"(?= |$)", tn)
            if m:
                return "%s %s" % (_ADJ[m.group(1)], p["name_ar"])
            if re.search(r"(?:^| )(?:و|ب|ل)?(?:نص|نصف|جزء من|قسم من|طرف|اطراف|ضواحي) (?:لواء |قضاء )?(?:ال)?" + bare + r"(?= |$)", tn):
                return "جزء من " + p["name_ar"]
    for p in polys:
        for v in G._variants(p.get("norm_ar") or anlp.normalize(p["name_ar"])):
            bare = re.sub(r"^(?:لواء|قضاء|بلديه|منطقه|حي) ", "", v)
            m = re.search(r"(?:^| )(?:و|ب|ل|من )?(شمال|جنوب|شرق|غرب) (?:لواء |قضاء |بلديه |منطقه |حي )?(?:ال)?"
                          + re.escape(re.sub(r"^ال", "", bare)) + r"(?= |$)", tn)
            if m:
                return "%s %s" % (m.group(1), p["name_ar"])
    return None


def _answer_in_scope(text, fr, st, tn, found, read_as, sel_area, state):
    polys = [f["place"] for f in found if f["place"].get("has_polygon")]
    named_np = [f["place"] for f in found if not f["place"].get("has_polygon")]
    # "غرب ماركا": half of a place is not the place. No line divides it, so none is assumed.
    part = _part_of(tn, polys)
    if part and not GR._has(tn, GR._EAST_WEST):
        return no_boundary(part, GR.pending_for(tn, text, {}), kind="direction")
    if fr.decrease and not fr.why:
        return _res("GEO_SCENARIO_INVALID_AMOUNT", "INVALID_INPUT", {
            "status": "INVALID_INPUT", "name_ar": polys[0]["name_ar"] if polys else None, "type": fr.type,
            "reason_ar": ("التجربة بتحسب الزيادة بس. ما بقدر أحسب أثر تقليل %s أو إزالته، لأن النموذج انفحص على الزيادة "
                          "ومش على النقصان. إذا بدك، بحسبلك أثر زيادة بمقدار بتحدده إنت."
                          % {"cool-roofs": "انعكاسية الأسطح", "pavement": "انعكاسية الرصف"}.get(fr.type, "الشجر"))})
    ctx = GR._geo_of(state)
    ctx = ctx if ctx and ctx.get("has_polygon") else None
    pair = [G.by_key(k) for k in (st.get("geo_compare_keys") or [])]
    pair = [p for p in pair if p and p.get("has_polygon")][:2]
    city = GR._has(tn, GR._CITYWIDE)

    def drawn():
        return sel_area() if (sel_area and not found) else None

    def context_area():
        """The area a pronoun stands for: what was drawn, else the place under discussion."""
        return drawn() or (area_of_place(G.by_key(ctx["key"])) if ctx and not found else None)

    def finish(r):
        if r is not None and read_as:
            r["data"]["read_as_ar"] = read_as
        return r

    # ---- a scenario ------------------------------------------------------------------------
    prev = ((st.get("scenario") or {}).get("spec") or {}).get("type")
    if fr.scenario_bare and not st.get("pending_request") and not GR._has(tn, GR._TRAFFIC):
        return scenario({"label_ar": polys[0]["name_ar"] if polys else "منطقة الدراسة",
                         "key": polys[0]["key"] if polys else None}, None, None)
    if (fr.scenario or (fr.scenario_untyped and not prev)) and not fr.why and len(fr.amounts) <= 1:
        amt = fr.amount["value"] if fr.amount else None
        pts = fr.amount["points"] if fr.amount else True
        if polys:
            return finish(scenario(area_of_place(polys[0]), fr.type, amt, pts))
        if named_np or fr.direction or fr.circle:
            pd = GR.pending_for(tn, text, {})
            if fr.direction or not named_np:
                return no_boundary((fr.direction + " عمّان") if fr.direction else fr.circle, pd)
            return no_boundary(named_np[0]["name_ar"], pd, place=named_np[0])
        # "بكل عمّان" said out loud beats the area or the place we were on
        a = None if (city and not fr.drawn) else drawn()
        if a is None and fr.inside and not city:
            a = context_area()
            if a is None:
                return need_place("scenario")
        if a is not None:
            return scenario(a, fr.type, amt, pts)
        if fr.type is None and not city:
            return None
        if city and fr.type in ("cool-roofs", "pavement") and pts and amt is not None:
            # "على كل المدينة": same definition as for a district (all treatable area), and said so
            r = scenario(area_city(), fr.type, amt, pts)
            r["data"]["citywide"] = True
            return r
        if fr.type and amt is not None and not 0 < amt <= LIMITS_PP[fr.type]:
            return scenario({"label_ar": "منطقة الدراسة", "key": None}, fr.type, amt, pts)
        return None                                # citywide: the existing engine route
    # ---- "طيب بماركا 6 نقاط": the scenario under discussion, moved to a named place ------------------
    if polys and prev and fr.amount and fr.amount["points"] and not fr.type and not fr.why \
            and not (fr.heat or fr.hpi or fr.compare):
        return finish(scenario(area_of_place(polys[0]), prev, fr.amount["value"]))
    if polys and prev and not fr.amount and not fr.type and len(fr.words) <= 3 \
            and st.get("last_intent") == "GEO_AREA_SCENARIO" and not (
                fr.heat or fr.hpi or fr.compare or fr.why or fr.where):
        par = ((st.get("scenario") or {}).get("spec") or {}).get("parameters") or {}
        val = next((par[k] for k in ("tree_increase_pp", "roof_reflectance_pp",
                                     "pavement_reflectance_pp") if par.get(k) is not None), None)
        if val is not None:                         # "وبماركا؟" right after a scenario
            return finish(scenario(area_of_place(polys[0]), prev, val))
    # ---- why ------------------------------------------------------------------------------------
    if fr.why:
        cid = next((int(a["value"]) for a in QF.amounts(text) if a["is_cell_id"]), None)
        if cid is not None and cid in G._cells():
            return why({"label_ar": "الخلية %d" % cid, "pairs": [(cid, 1e4)], "coverage": None,
                        "selection": "cell", "key": None}, area_city())
        if len(polys) >= 2:
            return why(area_of_place(polys[0]), area_of_place(polys[1]))
        if named_np:
            return no_boundary(named_np[0]["name_ar"], pending("why"), place=named_np[0])
        if fr.direction:
            return no_boundary(fr.direction + " عمّان", pending("why"), kind="direction")
        if polys:
            others = [p for p in pair if p["key"] != polys[0]["key"]]
            if len(pair) == 2 and len(others) == 1:
                return finish(why(area_of_place(polys[0]), area_of_place(others[0])))
            return finish(why(area_of_place(polys[0]), area_city()))
        if len(fr.words) <= 3 or fr.heat or fr.hpi or fr.inside:
            a = drawn()
            if a is not None:
                return why(a, area_city())
            if len(pair) == 2 and not fr.inside:
                x, y = [area_of_place(p) for p in pair]
                if (_agg(x)["mean_observed_lst_c"] or 0) < (_agg(y)["mean_observed_lst_c"] or 0):
                    x, y = y, x
                return why(x, y)
            a = context_area()
            if a is not None:
                return why(a, area_city())
            return need_place("why") if (fr.heat or fr.hpi or fr.inside) else None
        return None
    # ---- which should be treated first -----------------------------------------------------------
    if fr.start and not fr.cells:
        if len(polys) >= 2:
            return intervention_first([area_of_place(p) for p in polys[:2]])
        if polys:
            return finish(area_cells(area_of_place(polys[0]), "priority", 5))
        if named_np:
            return no_boundary(named_np[0]["name_ar"], pending("priority"), place=named_np[0])
        a = drawn() or (context_area() if fr.inside else None)
        if a is not None:
            return area_cells(a, "priority", 5)
        if len(pair) == 2:
            return intervention_first([area_of_place(p) for p in pair])
        if fr.level is None:
            import arabic_nlp
            if arabic_nlp.parse(text).intent == "TOP_HPI_CELLS":
                return None                    # "أولى المناطق بالتدخل": the citywide cell ranking
        return ranking(fr.level, "high_priority_pct", 5, True)
    # ---- two places by name: a comparison, on the measurement that was asked for ---------------------
    if len(polys) >= 2 and not fr.amounts and not fr.cells and not fr.image \
            and (fr.compare or fr.sup or fr.has(QF.WHOW) or "بين" in fr.words
                 or ((fr.heat or fr.hpi or fr.share or fr.tree_share) and not fr.scenario)):
        two = [area_of_place(p) for p in polys[:2]]
        if fr.share:
            return GR._priority_share([{"place": p} for p in polys[:2]], tn)
        if fr.tree_share or (fr.type == "trees" and not fr.scenario):
            return area_metrics(two, "tree_fraction_observed")
        if fr.eligible:
            return area_metrics(two, "eligible_area_pct")
        if fr.heat or fr.hpi or (fr.compare and not fr.pct):
            ps = polys[:4]
            out = G.compare([GR.place_group(p) for p in ps])
            out.update(status="OK", place_keys=[p["key"] for p in ps])
            return _res("GEO_PLACE_COMPARE", "OK", out, dict(_map([{"key": p["key"]} for p in ps]),
                                                          layer="hpi" if fr.hpi and not fr.heat else "lst"))
    # "مين منهم أولويته أعلى؟" right after a comparison: which of those two
    if len(pair) == 2 and not found and fr.sup and (fr.heat or fr.hpi) and not fr.cells and not fr.level \
            and not fr.area_word and not fr.spots and (fr.them or fr.has(QF.WHOW) and not fr.inside):
        out = G.compare([GR.place_group(p) for p in pair])
        out.update(status="OK", place_keys=[p["key"] for p in pair])
        return _res("GEO_PLACE_COMPARE", "OK", out, dict(_map([{"key": p["key"]} for p in pair]),
                                                      layer="hpi" if fr.hpi else "lst"))
    # ---- superlatives -------------------------------------------------------------------------------
    about = fr.heat or fr.hpi or fr.tree_share or (fr.type == "trees" and bool(fr.sup) and not fr.scenario)
    by = ("high_priority_pct" if fr.share else "hpi" if fr.hpi and not fr.hot_super
          else "tree" if not (fr.heat or fr.hpi) else "lst")
    how = "priority" if fr.hpi and not fr.hot_super else ("coolest" if fr.sup == "min" else "hottest")
    n = _count(fr)
    if (fr.sup or fr.has(_RANKW)) and about and not fr.compare:
        if fr.direction and not polys:
            return no_boundary(fr.direction + " عمّان", pending(how), kind="direction")
        wants_cells = fr.cells or fr.spots
        if named_np and not polys and (wants_cells or fr.area_word or fr.where):
            return no_boundary(named_np[0]["name_ar"], pending(how), place=named_np[0])
        if polys and len(polys) == 1:
            sub = fr.level if fr.level and fr.level != polys[0]["kind"] else None
            if sub in ("qada_nahiya", "municipality") and polys[0]["kind"] == "liwa" \
                    and not wants_cells:
                return ranking(sub, by, n or 5, fr.sup != "min", inside=polys[0])
            if wants_cells or (fr.where and not fr.level) or (fr.area_word and fr.hot_super):
                return finish(area_cells(area_of_place(polys[0]), how, n or (5 if fr.where and not wants_cells else 1)))
        elif not found:
            a = drawn() if not city else None
            # "أي لواء فيه أعلى نسبة شجر؟": the pronoun is the district being asked about
            if a is None and fr.inside and not (fr.level and not wants_cells):
                a = context_area()
                if a is None:
                    return need_place("cells")
            if a is not None and by in ("lst", "hpi") and (wants_cells or fr.where or fr.area_word or fr.inside):
                return area_cells(a, how, n or 1)
            if wants_cells and how == "coolest" and by == "lst" and a is None:
                return area_cells(area_city(), how, n or 1)     # the existing city list has no coolest end
            if (fr.level or fr.area_word or fr.has(_RANKW)) and not wants_cells:
                every = 20 if fr.has(_RANKW) and not n else None      # "رتب الألوية": all of them
                return ranking(fr.level, by, n or every or 5, fr.sup != "min")
    # "شو الوضع؟", "شو الأخبار؟" with no place in play: ask where, do not call it out of scope
    if not found and not fr.cell_id and not (fr.heat or fr.hpi or fr.amounts or fr.type) and len(fr.words) <= 4 \
            and fr.all & _VAGUE and all(st_ & (_ABOUT | _VAGUE | QF.QUANT | QF.WHOW) or w in ("شو", "كيف", "ايش")
                                        for w, st_ in zip(fr.words, fr.stems)) and not (st.get("geo_place") or st.get("cells")):
        return need_place("stats")
    # "ومين أعلى فيهم؟" with nothing on the table: ask, do not call it out of scope
    if fr.them and (fr.sup or fr.compare) and not found and not pair and not st.get("cells") \
            and not (st.get("scenario_runs") or fr.amounts or fr.type):
        return need_place("compare")
    # ---- compare "them" ------------------------------------------------------------------------------
    if fr.compare and not found and len(pair) == 2 and len(fr.amounts) < 2 \
            and str(st.get("last_intent") or "").startswith("GEO_") \
            and not (st.get("last_intent") or "").startswith("GEO_AREA_SCENARIO"):
        out = G.compare([GR.place_group(p) for p in pair])
        out.update(status="OK", place_keys=[p["key"] for p in pair])
        return _res("GEO_PLACE_COMPARE", "OK", out, _map([{"key": p["key"]} for p in pair]))
    # ---- shares that are not temperatures --------------------------------------------------------------
    if fr.share and not fr.sup and not fr.compare:
        if len(polys) == 1:
            return finish(GR._priority_share([{"place": polys[0]}], tn))
        if named_np and not polys:
            return no_boundary(named_np[0]["name_ar"], pending("high_priority_area_pct"), place=named_np[0])
        if not found and not city:
            a = drawn() or (context_area() if fr.inside else None)
            if a is not None and a.get("place"):
                return GR._priority_share([{"place": a["place"]}], tn)
            if a is not None:
                return area_metrics([a], "high_priority_area_pct")
    # "قديش النسبة بماركا؟": a percentage of what?
    if fr.pct and len(polys) == 1 and not (fr.heat or fr.hpi or fr.type or fr.eligible or fr.proposed or fr.landcover
                                           or fr.image or fr.cells or fr.amounts or fr.cooling
                                           or GR._has(tn, GR._M_INTERVENE)):
        return finish(_res("GEO_METRIC_AMBIGUOUS", "NEEDS_CLARIFICATION", {
            "status": "NEEDS_CLARIFICATION", "places": [polys[0]["name_ar"]], "place_keys": [polys[0]["key"]],
            "key": polys[0]["key"],
            "question_ar": "أي نسبة بتقصد بـ«%s»؟" % polys[0]["name_ar"],
            "options": [{"id": "high_priority_area_pct", "label_ar": "نسبة المساحة عالية الأولوية"},
                        {"id": "tree_fraction_observed", "label_ar": "نسبة الغطاء الشجري"},
                        {"id": "eligible_area_pct", "label_ar": "نسبة المساحة المؤهلة للتشجير"}]}))
    tree_obs = GR._has(tn, GR._M_TREE_OBSERVED) or fr.tree_share or ("trees" == fr.type and fr.pct)
    metric = ("proposed_intervention_pp" if (fr.proposed or (fr.pct and GR._has(tn, GR._M_TREE_PROPOSED)))
              else "eligible_area_pct" if fr.eligible and not fr.hpi
              else "tree_fraction_observed" if tree_obs and not fr.compare else None)
    if metric == "proposed_intervention_pp" and GR.metric_intent(tn) == "AMBIGUOUS_INTERVENTION":
        metric = None                              # "نسبة التدخل المطلوبة": three quantities - ask
    if metric:
        areas = [area_of_place(p) for p in polys[:2]]
        if not areas and named_np:
            return no_boundary(named_np[0]["name_ar"], pending(metric), place=named_np[0])
        if not areas and not city:
            a = drawn() or (context_area() if (fr.inside or fr.proposed) else None)
            areas = [a] if a else []
        if areas:
            return finish(area_metrics(areas, metric))
        if fr.proposed:
            return need_place("proposed")
    # ---- "هاي المنطقة سخنة ولا لأ؟" ---------------------------------------------------------------------
    if about and not found and not fr.sup and not fr.compare and fr.inside and not fr.cells \
            and (fr.area_word or fr.drawn):
        if drawn() is None:
            a = context_area()
            if a is None:
                return need_place("stats")
            return GR._run_for_place("stats", a["key"], a["label_ar"], tn)
    # ---- names we cannot place ----------------------------------------------------------------------------
    if not found and about:
        if fr.circle:
            return no_boundary(fr.circle, GR.pending_for(tn, text, {}), kind="landmark")
        if fr.direction and not GR._has(tn, GR._EAST_WEST):
            return no_boundary(fr.direction + " عمّان", GR.pending_for(tn, text, {}), kind="direction")
        s = suggest(text, fr)
        if s:
            g, word, v = s
            stem = next(x for x in QF.stems(word) if QF.edit1(x, v))
            shown = max((x for x in QF.stems(word) if word.endswith(x)), key=len, default=stem)
            shown = shown if QF.edit1(shown, v) else stem
            return _res("GEO_PLACE_AMBIGUOUS", "CLARIFICATION_REQUIRED", {
                "status": "CLARIFICATION_REQUIRED", "written": shown, "suggested": g["name_ar"],
                "question_ar": "ما لقيت «%s». قصدك «%s»؟" % (shown, g["name_ar"]),
                "suggested_query": tn.replace(word, word.replace(stem, v))})
        nm = unknown_place(fr)
        if nm:
            return _res("GEO_PLACE_AMBIGUOUS", "NOT_FOUND", {
                "status": "NOT_FOUND", "written": nm,
                "question_ar": ("ما لقيت «%s» بقائمة الأماكن الموثّقة عندي. تأكد من الاسم، أو حدد "
                                "المنطقة على الخريطة وبحسبلك عليها." % nm)})
    if read_as and polys:
        return finish(GR.maybe_answer(respell(text)))
    return None


_PLACE_HEAD = re.compile(r"(?:^| )(?:و|ب|ل|من|في )?(?:ال)?(?:حي|ضاحيه|قريه|بلده|اسكان|مخيم) "
                         r"((?:ال)?\w{3,}(?: (?:ال)\w{3,}){0,2})")
_NOT_NAME = set("هاد هاي هذا هذه هادا اللي يلي تبعي تبعنا مع بدون اسخن ابرد اعلي اقل اكثر عمان كامل كله".split())


def unknown_place(fr):
    """The name after "حي/ضاحية/قرية ..." when it is not one of our places, else None."""
    m = _PLACE_HEAD.search(" " + fr.tn + " ")
    if not m or G.find_distinct(fr.raw):
        return None
    words = []
    for w in m.group(1).split():
        s = QF.stems(w)
        if w in _NOT_NAME or s & (QF.HEAT | QF.HPIW | QF.TREEW | QF.AREAW):
            break
        words.append(w)
    if not words:
        return None
    # show the name as it was typed, not the normalised spelling
    raw = [w for w in re.findall(r"[\u0621-\u0652]+", fr.raw) if QF._n(w) in words]
    return " ".join(raw) or " ".join(words)


def _count(fr):
    for a in fr.amounts:
        if not a["points"] and not a["percent"] and 1 <= a["value"] <= 20:
            return int(a["value"])
    if fr.has(QF._bank("خليتين مكانين موقعين")):
        return 2
    m = [QF._WORDNUM[w] for w in fr.words if w in QF._WORDNUM and QF._WORDNUM[w] <= 20]
    return m[0] if m else (5 if fr.has(QF._bank("خلايا cells أماكن مواقع بقع نقاط spots")) else None)


def ranking(level, metric, n, desc, inside=None):
    """Verified units at the level that was ASKED for."""
    note = None
    lvl = level or "liwa"
    if lvl == "neighbourhood":
        note = ("ما عندي حدود موثّقة لأحياء عمّان، فما بقدر أرتّبها. هاد ترتيب الألوية بدالها، "
                "وإذا بدك حي معيّن حدده على الخريطة.")
        lvl = "liwa"
    within = None
    if inside is not None:
        host = {int(c) for c, w in G.cells_for_place(inside["key"])}
        within = set()
        for k in G._level_keys().get(lvl, []):
            cs = [int(c) for c, _ in (G.cells_for_place(k) or [])]
            if cs and sum(c in host for c in cs) >= 0.5 * len(cs):
                within.add(k)
    r = G.rank_places(lvl, metric, max(1, min(n, 20)), desc, within)
    if not r["ranked"]:
        return None
    return _res("GEO_TOP_PLACES", "OK", dict(
        r, status="OK", descending=desc, level_note_ar=note, level_assumed=level is None,
        inside_ar=inside["name_ar"] if inside else None),
        {"action": "show_places", "navigate": True, "zoom_to_bounds": True,
         "place_keys": [x["key"] for x in r["ranked"]],
         "layer": "lst" if metric in ("lst", "tree") else "hpi"})


def area_answer(area, metric, text=""):
    """A parked question, resumed over an area that has just been drawn."""
    if metric in ("hottest", "coolest", "priority"):
        return area_cells(area, metric, _count(QF.Frame(text)) or 1)
    if metric == "why":
        return why(area, area_city())
    if metric in SEL_METRICS:
        return area_metrics([area], metric)
    return None
