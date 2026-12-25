# -*- coding: utf-8 -*-
"""Phase 13: write a message out in full before anything tries to answer it.

Two jobs, both done on the PARTS of a message (query_frame), never on whole sentences:

1. latin(text)            Arabizi words and Latin spellings of verified places -> Arabic words
2. complete(text, state)  a message that only makes sense after the previous turn -> the same
                          question in full ("و6؟" after a scenario over a drawn area becomes
                          "لو زدنا التشجير 6 نقاط مئوية بالمنطقة اللي رسمتها")

A message is completed only when EVERY word in it is accounted for. One unknown word and it is
left alone, so a new question is never swallowed by an old context. Values always come from the
message or from what the user already said; none is supplied here.
"""
import re

import arabic_nlp as anlp
import geo_service as G
import query_frame as QF

# ------------------------------------------------------------------------------ Arabizi
_AZ = {}
for _k, _v in (
        ("law lw", "لو"), ("iza eza", "إذا"), ("zedna zidna zdna zedna", "زدنا"), ("zid zeed", "زيد"),
        ("zra3na zara3na", "زرعنا"), ("tashjeer tashjir tashjer", "تشجير"), ("shajar shajr ashjar sajar", "شجر"),
        ("no2at no2a no2ta noqat nu2at ne2at", "نقاط"), ("m2aweye m2awiye me2aweye maweye mi2awiye", "مئوية"),
        ("khalye khaliye khaleye khalyeh 5alye 5aliye", "خلية"), ("khalaya 5alaya", "خلايا"),
        ("adesh 2adesh 2adeish 2addeish 2addesh addesh adeish 2adeh adde gaddesh 2addeh", "قديش"), ("kam", "كم"),
        ("7arara 7arareh harara hrara 7rara", "حرارة"), ("7araret hararet", "حرارة"),
        ("7araretha hararetha 7arareta", "حرارتها"), ("wein wen weyn fen", "وين"),
        ("as5an askhan a7ar a7arr", "أسخن"), ("abrad", "أبرد"), ("a3la", "أعلى"), ("a2al", "أقل"),
        ("mean meen mein min", "مين"), ("wala walla willa", "ولا"), ("nisbet nesbet nisbit nisbe nesbe", "نسبة"),
        ("shu sho shou", "شو"), ("lesh leish laish", "ليش"), ("hon hoon houn", "هون"),
        ("awlaweye awlawiye awlawyet awlaweyet awlawiyet", "أولوية"), ("manta2a mante2a manti2a", "منطقة"),
        ("liwa2 liwaa liwa", "لواء"), ("asta7 aste7 astu7 sto7", "أسطح"), ("3akse 3aksa 3akseh", "عاكسة"),
        ("rasef raseef", "رصف"), ("3akes", "عاكس"), ("2arn 2aren qaren 2arenli", "قارن"), ("ben bein bayn", "بين"),
        ("fiha feeha", "فيها"), ("tayeb tayyeb", "طيب"), ("bas", "بس"), ("3an", "عن"), ("jarreb jareb", "جرب"),
        ("hala2 halla2 hassa", "هلأ"), ("nzeed nzid nzeedo", "نزيد"), ("bseer byseer bysir", "بصير"), ("jaw jaww", "جو"), ("soura sura so2ra", "صورة"), ("kol kull kul", "كل"),
        ("sar beseer beser bseer", "بصير"), ("3amman amman", "عمّان"), ("wadi", "وادي")):
    for _w in _k.split():
        _AZ[_w] = _v
_GLUE = {"b": "ب", "bi": "ب", "be": "ب", "w": "و", "wa": "و", "we": "و", "la": "ل", "lal": "لل",
         "l": "ال", "el": "ال", "il": "ال", "al": "ال"}
# words that are also English: they never decide on their own that a message is Arabizi
_WEAK = {"law", "mean", "min", "ben", "bas", "kam", "hon", "sar", "wen", "fen", "amman", "liwa", "kul", "jaw", "adde", "wadi"}
_EN = set("the what is are of in show compare how which where and with for temperature surface average cover tree "
          "priority cells cell hottest heat map image points point add cool roofs".split())
# Latin spellings of the VERIFIED places only (one sound pattern per place)
_PLACES = [(re.compile("^(?:%s)$" % p), ar) for p, ar in (
    (r"marka+h?", "ماركا"), (r"s[aou]?h?weile?[ih7]?|s[uo]?w[ae][iy]l[eia]?[h7]|sweile[h7]", "صويلح"),
    (r"sa[h7]+ab", "سحاب"), (r"[qk]u?w?[ae][iy]?w?[aeiy]*s+[ie]*m[ae]h?|2wesme|2wayesme", "القويسمة"),
    (r"na3?'?[ou]+r", "ناعور"), (r"mu?w?a[qk]{1,2}ar", "الموقر"), (r"rus+[ae][iy]?f+[ae]h?", "الرصيفة"),
    (r"dab+ou?[qk]", "دابوق"))]


def latin(text):
    """The message with Arabizi and place spellings written in Arabic, or unchanged."""
    raw = text or ""
    if not re.search("[A-Za-z]", raw):
        return raw
    toks = re.findall(r"[A-Za-z0-9']+|[^A-Za-z0-9']+", raw)
    low = [t.lower() for t in toks]
    place_at = [any(rx.match(t) for rx, _ in _PLACES) for t in low]
    # a joining letter right before a place name ("w sweileh?") is Arabizi whatever else is there
    joined = any(low[i] in ("w", "b", "bi", "wa") and i + 2 < len(low) and place_at[i + 2] for i in range(len(low)))
    az = joined or any(t in _AZ and t not in _WEAK or any(rx.match(t) for rx, _ in _AZ_RX) for t in low)
    english = sum(t in _EN for t in low) > sum(t in _AZ for t in low)
    out, glue = [], ""
    for t, l in zip(toks, low):
        if not re.match("[A-Za-z0-9']", t):
            if not (glue and t.isspace()):
                out.append(glue + t if glue else t)
                glue = ""
            continue
        ar = next((a for rx, a in _PLACES if rx.match(l)), None)
        if az and not english:
            if l in _GLUE:
                glue += _GLUE[l]
                continue
            ar = ar or _AZ.get(l) or next((a for rx, a in _AZ_RX if rx.match(l)), None)
        if ar and glue.endswith("ال") and ar.startswith("ال"):
            glue = glue[:-2]
        out.append(glue + (ar or t))
        glue = ""
    return "".join(out) + glue


# ------------------------------------------------------------------------------ follow-ups
SCN = {"GEO_AREA_SCENARIO", "SCENARIO_RUN", "SCENARIO_COMPARE", "SCENARIO_FOLLOWUP"}
ASK = {"trees": "التشجير", "cool-roofs": "انعكاسية الأسطح", "pavement": "انعكاسية الرصف"}
METRIC_Q = {"lst": "شو حرارة سطح الأرض%s؟", "hpi": "شو مؤشر الأولوية الحرارية%s؟", "tree": "كم نسبة الغطاء الشجري%s؟",
            "share": "شو نسبة المساحة عالية الأولوية%s؟"}
_FILL = QF._bank("طيب طب و واذا اذا إذا لو ولو شو خليها خليه خلينا خليهم زدنا زدناها زدناه زيدها زيد زيدي جرب جربي جربها جربلي بس كمان "
                 "كانت كان صارت تصير يصير بصير بيصير مئوية نقطة نقاط نقط مثلا هلأ هلا هاي هاد هادا نفس ونفس قصدي بقصد اقصد أقصد يعني "
                 "وعن عن بالنسبة بالنسبه ل إلها الها كم قديش هي هو اي أي مين ماذا وماذا احكيلي اعطيني عطيني رجعني رجعنا ارجع نرجع خلص المهم نسيت بدي بدنا ممكن لو سمحت كيف الشي شي متل مثل برضه برضو "
                 "what about and how if its their the is it then make for of ok okay try in on to with at now show me")
_PT = QF._bank("نقطة نقاط نقط نقطتين مئوية pp point points percentage")
_UNIT_AR = re.compile(r"(?:%|٪|بالمية|بالميه|بالمئة|بالمئه|في المية|في المئة|percent)")
# heat words are spelled a dozen ways in Latin letters: the consonants 7-r-r carry the word
_AZ_RX = [(re.compile(r"^(?:el|il|l)?7a?r+[ae]*r[ae]*[th]?(?:ha|a)?$"), "حرارة"),
          (re.compile(r"^(?:el|il|l)?sh?[ae]?j[ae]*r[ae]*[th]?$"), "الشجر")]
_ORD = [(re.compile(r"(?:^|(?<= ))(عن |ل|ب|و)?(?:%s)(?: %s)(?= |$)" % (o, "(?:وحده|واحد|واحده|خليه|مكان|موقع|منطقه)")), i)
        for i, o in enumerate(("اول", "تاني|ثاني", "تالت|ثالث", "رابع", "خامس"))] + \
       [(re.compile(r"(?:^|(?<= ))(عن |ل|ب|و)?(?:%s)(?= |$)" % o), i)
        for i, o in enumerate(("الاولي", "التانيه|الثانيه", "التالته|الثالثه", "الرابعه", "الخامسه"))]
_FORGET = re.compile(r"^\s*(?:طيب\s+)?(?:انسى|انسي|إنسى|اتركك? من|اتركي|سيبك من|forget)\s+[^،,.؛]{2,40}[،,.؛]\s*(\S.{5,})$")
_INSTEAD = re.compile(r"(?:^| )و?(?:بدل|بدال|عوض|مش|غير)(?: عن| من)? (?:ال)?\w+")


def metric_of(fr):
    """The measurement a message names, or None. A share needs all its parts."""
    if fr.share:
        return "share"
    if fr.tree_share or (fr.type == "trees" and not fr.amount and not fr.scenario):
        return "tree"
    return "hpi" if fr.hpi else "lst" if fr.heat else None


def _known(fr, *banks):
    """Every word of the message is a filler, a number or in one of the given banks."""
    ok = _FILL.union(*banks) if banks else _FILL
    return all(re.match(r"^[وبل]?[\d.]+$", w) or w in QF._WORDNUM or st & ok or QF._INSIDE.match(w)
               for w, st in zip(fr.words, fr.stems))


def _drawn(state):
    s = (state or {}).get("geo_selection") or {}
    return bool(s.get("version")) and (state or {}).get("geo_scope") in ("polygon", "radius", "user_defined", "user_defined_polygon")


def _where(scope, label):
    k = (scope or {}).get("kind")
    if k == "city":
        return " بكل عمّان"
    if k == "area":
        return " بالمنطقة اللي رسمتها"
    p = G.by_key((scope or {}).get("place_key"))
    return (" ب" + p["name_ar"]) if p else None


def complete(text, state):
    """The full question this message stands for, or None when it already stands on its own."""
    st = state or {}
    last = st.get("last_intent") or ""
    aside = _FORGET.match(text or "")
    if aside:                                             # "انسى صويلح، شو حرارة ماركا؟" is about Marka only
        return aside.group(1)
    if not st.get("turn"):
        return None
    fr = QF.Frame(text)
    if not fr.words or len(fr.words) > 9 or fr.cell_id:
        return None
    found = [f["place"] for f in G.find_distinct(text)]
    whole_city = fr.city and _known(fr, QF.CITYW)
    if whole_city:                                        # "وبكل عمّان؟" is the city, not the sub-district called عمّان
        found = []
    names = {s for p in found for v in G._variants(p["norm_ar"]) for s in v.split()} | {"لواء", "قضاء", "بلديه", "منطقه"}
    runs = st.get("scenario_runs") or []
    prev = (st.get("turns") or [{}])[-1].get("q") or ""

    # -- the unit we asked about: "قصدي نقاط مئوية", with or without the number again ---------------
    if last == "GEO_SCENARIO_UNIT_AMBIGUOUS" and fr.all & _PT and not fr.pct and not found and _known(fr, _PT):
        if len(fr.amounts) <= 1 and _UNIT_AR.search(prev):
            return _UNIT_AR.sub(" نقاط مئوية", prev, 1).replace("  ", " ")

    # -- "ليش ما طلعت نتيجة؟": the answer of that run states which rule left nothing to treat ----------
    if last in SCN and runs and fr.why and not found and not fr.compare and not fr.cells \
            and re.search(r"(?:^| )(?:ما|مافي|مافيش|ولا|صفر|no|not|zero|nothing)(?= |$)", fr.tn):
        r = runs[-1]
        w = _where(r["scope"], r.get("label_ar"))
        if w:
            return "لو زدنا %s %g نقاط مئوية%s شو بصير؟" % (ASK[r["type"]], r["pp"], w)

    # -- another amount, another place or another intervention for the last run ----------------------
    if last in SCN and runs and not (fr.why or fr.compare or fr.cells or fr.sup or fr.share or fr.tree_share):
        r = runs[-1]
        body = _INSTEAD.sub(" ", " " + fr.tn).strip()
        f2 = QF.Frame(re.sub(r"(\d) (\d)", r"\1.\2", body) if body != fr.tn else text)
        kinds = QF.TREEW | QF.ROOFW | QF.PAVEW | QF.REFLW | QF._bank("انعكاسية تشجير")
        if len(f2.amounts) == 1 and _known(f2, kinds, _PT, QF._bank("بالمية بالمئة %"), names, QF.AREAW) \
                and not (fr.heat or fr.hpi):
            a = f2.amounts[0]
            if len(found) <= 1 and all(p.get("has_polygon") for p in found):
                w = (" ب" + found[0]["name_ar"]) if found else _where(r["scope"], r.get("label_ar"))
                if w and (f2.type or a["points"] or not a["percent"]):
                    return "لو زدنا %s %g%s%s شو بصير؟" % (ASK[f2.type or r["type"]], a["value"], "%" if a["percent"] and not a["points"] else " نقاط مئوية", w)
        if not fr.amounts and not fr.type and len(found) == 1 and found[0].get("has_polygon") \
                and not (fr.heat or fr.hpi) and _known(fr, names):
            return "لو زدنا %s %g نقاط مئوية ب%s شو بصير؟" % (ASK[r["type"]], r["pp"], found[0]["name_ar"])
        # "بالمدينة كلها؟"
        if not fr.amounts and not fr.type and whole_city:
            return "لو زدنا %s %g نقاط مئوية بكل عمّان شو بصير؟" % (ASK[r["type"]], r["pp"])
    # "لو زدناه 3 نقاط مئوية؟" right after the tree share of an area: trees, there
    if last == "GEO_AREA_METRIC" and st.get("metric") == "tree" and fr.scenario_untyped and not found and _known(fr, _PT):
        p = G.by_key((st.get("geo_place") or {}).get("key")) if st.get("geo_place") else None
        w = " بالمنطقة اللي رسمتها" if _drawn(st) else (" ب" + p["name_ar"]) if p else None
        if w:
            return "لو زدنا التشجير %g نقاط مئوية%s شو بصير؟" % (fr.amount["value"], w)
    if fr.amounts or fr.scenario or found:
        return None

    # -- the other end of the ranking just given: "والأبرد؟" --------------------------------------------
    rk = st.get("ranking")
    if rk and last in ("GEO_TOP_PLACES", "GEO_PLACE_CELLS", "TOP_HOT_CELLS", "TOP_HPI_CELLS") and fr.sup and not fr.why \
            and not fr.compare and _known(fr, QF.MAXW, QF.MINW, QF.HEAT, QF.HPIW):
        m = "hpi" if fr.hpi else "lst" if fr.hot_super or fr.heat else rk["metric"]
        end = "أقل" if fr.sup == "min" else "أعلى"
        if rk["kind"] == "places":
            return "شو %s %s حسب %s؟" % (end, {"liwa": "لواء", "qada_nahiya": "قضاء", "municipality": "بلدية"}.get(rk["level"], "لواء"),
                                       {"lst": "حرارة سطح الأرض", "hpi": "الأولوية الحرارية", "tree": "نسبة الشجر",
                                        "high_priority_pct": "نسبة المساحة عالية الأولوية"}.get(m, "حرارة سطح الأرض"))
        w = _where(rk.get("scope") or {"kind": "city"}, None)
        if w and m == "lst":
            return "وين %s %s خلايا%s؟" % ("أبرد" if fr.sup == "min" else "أسخن", rk.get("n") or 5, w)

    # -- "the first one", "the second": a cell just listed or a place just compared -----------------------
    hit = next(((rx, i) for rx, i in _ORD if rx.search(fr.tn)), None)
    if hit and not fr.start:
        rx, i = hit
        cells, pair = st.get("cells") or [], st.get("geo_compare_keys") or []
        lead = lambda m, name: (m.group(1) or "") + name
        if last in ("GEO_PLACE_CELLS", "TOP_HOT_CELLS", "TOP_HPI_CELLS", "MULTI", "CELL_OVERVIEW") and len(cells) > i:
            if metric_of(fr) is None and not fr.why and not fr.image and not fr.landcover:
                return "نظرة عامة عن الخلية %d" % cells[i]
            return rx.sub(lambda m: lead(m, "الخلية %d" % cells[i]), fr.tn)
        if len(pair) > i and len(pair) == 2:
            a, b = G.by_key(pair[i]), G.by_key(pair[1 - i])
            if a and b:
                t = rx.sub(lambda m: lead(m, a["name_ar"]), fr.tn)
                return t + (" من " + b["name_ar"] if fr.why and " من " not in t else "")

    # "ليش الأول أعلى من غيره؟" after a ranking of places: the place at the top of it
    top = (rk or {}).get("top") or []
    m0 = re.search(r"(?:^|(?<= ))(?:ال)?(اول|اولي|تاني|ثاني|تانيه|ثانيه)(?= |$)", fr.tn)
    if rk and rk.get("kind") == "places" and last == "GEO_TOP_PLACES" and m0 and top and (fr.why or metric_of(fr)):
        i = 0 if m0.group(1).startswith("اول") else 1
        p = G.by_key(top[i]) if len(top) > i else None
        if p:
            return "ليش حرارة %s هيك؟" % p["name_ar"] if fr.why and rk["metric"] != "hpi" else \
                   "ليش أولوية %s هيك؟" % p["name_ar"] if fr.why else METRIC_Q[metric_of(fr)] % (" ب" + p["name_ar"])
    # "مين منهم أسخن؟" after two places asked about one by one
    rec2 = [k for k in (st.get("recent_places") or []) if k]
    if fr.them and fr.sup and (fr.heat or fr.hpi or fr.hot_super) and not fr.cells and len(rec2) >= 2 \
            and not st.get("geo_compare_keys") and str(last).startswith("GEO_PLACE") and last != "GEO_PLACE_CELLS":
        a, b = G.by_key(rec2[-2]), G.by_key(rec2[-1])
        if a and b:
            return "قارن %sبين %s و%s" % ("الأولوية الحرارية " if fr.hpi else "حرارة ", a["name_ar"], b["name_ar"])

    # -- "compare them" about the last two places --------------------------------------------------------
    them = fr.them or any(re.match(r"^\w{3,}(هم|هن|هما)$", w) for w in fr.words)
    rec = [k for k in (st.get("recent_places") or []) if k]
    if fr.compare and them and last not in SCN and len(rec) >= 2 and not st.get("geo_compare_keys") \
            and str(last).startswith("GEO_") and _known(fr, QF.CMPW, QF.THEM, QF.HEAT, QF.HPIW, QF.TREEW, QF.PCTW):
        a, b = G.by_key(rec[-2]), G.by_key(rec[-1])
        if a and b:
            m = metric_of(fr)
            return "قارن %sبين %s و%s" % ({"tree": "نسبة الشجر ", "share": "نسبة المساحة عالية الأولوية ", "hpi": "الأولوية الحرارية ",
                                         "lst": "حرارة "}.get(m, ""), a["name_ar"], b["name_ar"])

    # -- a measurement on its own, about the area under discussion: "وشو حرارتها؟" -------------------------
    m = metric_of(fr)
    if m and not (fr.why or fr.sup or fr.compare or fr.cells or fr.spots or fr.live or fr.air or fr.city or fr.where
                  or fr.level or fr.eligible or fr.proposed or fr.cooling) \
            and _known(fr, QF.HEAT, QF.HPIW, QF.TREEW, QF.PCTW, QF.HIGHW, QF.AREAW, QF.LANDW, QF._bank("سطح الأرض حرارية الحرارية surface")):
        pr = st.get("pending_request")
        if pr and "geometry" in (pr.get("missing") or []):
            return None                                   # an area is being waited for: that comes first
        one = len(st.get("cells") or []) == 1 and (last.startswith("CELL") or last in ("GEO_PLACE_CELLS", "MULTI", "SATELLITE_IMAGE_LOOKUP", "LANDCOVER_DESCRIBE"))
        if one:
            return None                                   # one cell was shown: the pronoun is that cell
        pair = [G.by_key(k) for k in (st.get("geo_compare_keys") or [])]
        if last in ("GEO_PLACE_COMPARE", "GEO_WHY") and len(pair) == 2 and all(pair) \
                and not any(re.search(r"(?:ها|يته|رته|بته|فيه)$", w) for w in fr.words):
            return "قارن %sبين %s و%s" % ({"tree": "نسبة الشجر ", "share": "نسبة المساحة عالية الأولوية ", "hpi": "الأولوية الحرارية ",
                                         "lst": "حرارة "}[m], pair[0]["name_ar"], pair[1]["name_ar"])
        if _drawn(st):
            return METRIC_Q[m] % " بالمنطقة اللي رسمتها"
        p = G.by_key((st.get("geo_place") or {}).get("key")) if st.get("geo_place") else None
        # a question we do not cover came in between: the place we were talking about is still the place,
        # unless that question named another one
        aside = last in ("OUT_OF_SCOPE", "TRAFFIC_UNAVAILABLE", "COMPLAINTS_UNAVAILABLE", "UPLOADED_IMAGE_UNSUPPORTED") \
            and not [f for f in G.find_distinct(prev) if p and f["place"]["key"] != p["key"]]
        if p and p.get("has_polygon") and (last.startswith("GEO_") or aside) and not (len(st.get("geo_compare_keys") or []) > 1):
            return METRIC_Q[m] % (" ب" + p["name_ar"])
    return None
