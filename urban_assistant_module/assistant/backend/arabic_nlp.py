"""UrbanSense-AI — deterministic Arabic question understanding (rule-based, no LLM).
Supports Modern Standard Arabic + common Jordanian dialect. Produces a structured ParsedQuery
(intent + entities + flags). Validation and data retrieval happen downstream in query_router.py.

Design notes:
- Normalization is LIGHT: digits (Arabic-Indic + Eastern) -> Western, strip tashkeel/tatweel,
  unify alef/ya/hamza forms, collapse whitespace. Place names and cell IDs are matched AFTER
  normalization but are never themselves mutated in the output.
- When two interpretations are plausible, we return CLARIFICATION_REQUIRED rather than guess.
"""
import re
from dataclasses import dataclass, field

# ---- intent contract (documented in README) ----
INTENTS = [
    "CELL_LST", "CELL_HPI", "TOP_HOT_CELLS", "TOP_HPI_CELLS", "AREA_LST", "AREA_COMPARISON",
    "SATELLITE_IMAGE_LOOKUP", "LANDCOVER_DESCRIBE", "MAP_REQUEST", "UNSUPPORTED_NEIGHBORHOOD",
    "SCENARIO_RUN", "CELL_OVERVIEW", "OUT_OF_SCOPE", "CLARIFICATION_REQUIRED",
]

# verified municipality aliases -> resolved to the real source name by query_router
GAM_ALIASES = [
    "امانه عمان الكبرى", "امانة عمان الكبرى", "امانه عمان", "امانة عمان", "عمان الكبرى",
    "امانه عمّان", "امانة عمّان", "greater amman municipality", "gam", "امانه", "الامانه",
]
# a few well-known Amman neighbourhoods — recognised ONLY to say "not supported" (never fabricated)
KNOWN_NEIGHBOURHOODS = [
    "صويلح", "الجبيهه", "جبيهه", "خلدا", "عبدون", "الصويفيه", "تلاع العلي", "وادي السير",
    "ماركا", "طبربور", "شفا بدران", "ابو نصير", "المقابلين", "الدوار السابع", "الدوار الخامس",
    "جبل عمان", "جبل الحسين", "الهاشمي", "النصر", "القويسمه", "ياجوز", "رغدان", "سحاب",
]

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# the same letters typed on a Persian or Urdu keyboard ("مارکا")
_PERSIAN = str.maketrans({"\u06a9": "\u0643", "\u06cc": "\u064a", "\u06be": "\u0647", "\u06c1": "\u0647", "\u06d5": "\u0647"})
_TASHKEEL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")  # harakat + tatweel
_AR_ORDINALS = {  # spelled-out small counts (for "top N")
    "واحده":1,"وحده":1,"اثنين":2,"اثنتين":2,"ثلاث":3,"ثلاثه":3,"اربع":4,"اربعه":5-1,"خمس":5,"خمسه":5,
    "ست":6,"سته":6,"سبع":7,"سبعه":7,"ثمان":8,"ثمانيه":8,"تسع":9,"تسعه":9,"عشر":10,"عشره":10,"عشرة":10,
}

def normalize(text: str) -> str:
    if text is None:
        return ""
    t = str(text).translate(_AR_DIGITS).translate(_PERSIAN)
    t = _TASHKEEL.sub("", t)
    # "سحاااب", "حراااارة": three or more of one letter is always lengthening
    t = re.sub(r"([\u0621-\u064a])\1{2,}", r"\1", t)
    t = (t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا")
           .replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و").replace("ة", "ه"))
    t = re.sub(r"[^\w؀-ۿ%]+", " ", t)   # keep digits, arabic, %, drop punctuation
    return re.sub(r"\s+", " ", t).strip().lower()

def _norm_list(items):
    return {normalize(x): x for x in items}

_GAM_NORM = _norm_list(GAM_ALIASES)
_NBH_NORM = _norm_list(KNOWN_NEIGHBOURHOODS)

# ---- keyword banks (already normalized forms) ----
KW = {
    "heat": ["temperature", "heat", "hot", "surface temperature",
             "حراره", "حراري", "حراريه", "درجه حراره", "درجه", "تمبرتشر", "lst", "سخونه",
             "coolest", "coldest", "warmest", "hotter",
             "حار", "حاره", "ساخن", "ساخنه", "سخون", "حر"],
    # "اولويت" is the stem shared by اولويتها / اولويته / اولويتهم / اولويتك, so possessive
    # forms are covered without listing them one by one.
    "hpi": ["hpi", "اولويه", "اولويت", "مؤشر", "مؤشر الاولويه", "اولويه حراريه", "الاولويه",
            "priority", "priority index", "heat priority"],
    "cell": ["خليه", "الخليه", "خليت", "cell", "خلايا", "الخلايا", "cells", "grid cell"],
    # ranking is asked for either by a superlative ("أعلى", "أسخن") or by a sort verb
    # ("رتبلي الخلايا حسب…") or by an importance word ("أهم", "أولى") - all mean "rank them".
    "top": ["hottest", "highest", "warmest", "worst", "most",
            "اعلى", "اكثر", "اعلي", "اكبر", "اشد", "top", "الاعلى", "اعلا", "احر", "الاحر",
            "اسخن", "اكثر سخونه", "اهم", "الاهم", "اولى", "الاولى", "اسوا", "الاسوا"],
    "sort": ["رتب", "رتبلي", "رتبي", "ترتيب", "رتبهم", "رتبيلي", "صنف", "تصنيف حسب",
             "حسب الحراره", "حسب الاولويه", "حسب hpi", "من الاعلى", "تنازلي", "sort", "rank",
             # "where is X concentrated / where is it worst" is a ranking question too
             "بتتركز", "تتركز", "يتركز", "بيتركز", "تركز", "وين اكثر", "وين بتكون"],
    "image": ["صوره", "صور", "فضائيه", "قمر", "ستلايت", "satellite", "صوره فضائيه", "صورتها",
              "صورها", "من الفضاء", "من فوق", "شكلها من", "منظر", "لقطه", "سنتينل", "sentinel",
              "رقعه فضائيه", "مشهد"],
    "landcover": ["نسبه الاشجار", "نسبة الأشجار", "نسبه الشجر", "نسبه الخضار",
                  "نسبه المساحات الخضراء", "نسبه المبني", "نسبه البناء", "نسبه الجرداء",
                  "tree cover", "tree fraction", "vegetation", "built up", "land cover",
                  "غطاء", "الغطاء", "غطاء ارضي", "الغطاء الارضي", "تغطيه", "تغطية", "غطاء الارض",
                  "نوع الارض", "نوع الغطاء", "نوع التربه", "شكل الارض", "ground type", "land type",
                  "طبيعه الارض", "طبيعه الغطاء", "استخدام الارض", "الاستخدام", "land cover",
                  "landcover", "landuse",
                  # what a cell physically IS - asked without the words "غطاء أرضي"
                  "مبني", "مبنيه", "معمره", "عمران", "عمراني", "خضرا", "خضراء", "اخضر",
                  "نباتي", "نبات", "صحراويه", "مزروعه", "فاضيه", "طبيعتها", "نوعها",
                  "يغطي الارض", "بيغطي الارض", "مغطي الارض", "مغطيه الارض", "covers the ground"],
    "describe": ["وصف", "وصفها", "صفلي", "احكيلي", "شو فيها", "شو في", "شو يوجد", "شو اللي", "طبيعه",
                 "ماذا", "اوصف", "وصفلي", "شو بهاي", "ايش فيها", "describe",
                 # "what is there / what do you see" - descriptive asks without the word "وصف"
                 "موجود", "شو موجود", "بتشوف", "بشوف", "نشوف", "يظهر", "باين", "شو بيبين",
                 "شو عندنا", "ايش موجود"],
    "map": ["خريطه", "خارطه", "خريطة", "map", "خرائط"],
    "mean": ["متوسط", "معدل", "المتوسط", "المعدل", "average", "mean"],
    "compare": ["قارن", "قارنلي", "مقارنه", "الفرق", "قارني", "فرق",
                # English, same bank - see the note at the head of KW
                "compare", "comparison", "versus", " vs ", "difference between"],
    "current": ["هسا", "هلق", "هلأ", "الحين", "حاليا", "الان", "اليوم", "بكره", "الطقس", "طقس", "درجه الحراره الحاليه"],
    "other_metric": ["سكان", "السكان", "عدد السكان", "مساحه", "ارتفاع", "منسوب", "رطوبه", "ضغط", "امطار", "رياح"],
    # ---- Phase 9: heat-intervention scenarios (executed by the existing engine) ----
    "scenario": ["سيناريو", "سيناريوهات", "تدخل", "تدخلات", "لو زدنا", "اذا زدنا", "لو رفعنا",
                 "شو بصير لو", "ماذا لو", "اثر", "تاثير", "what if", "scenario", "محاكاه", "نمذجه"],
    "sc_trees": ["تشجير", "التشجير", "اشجار", "الاشجار", "شجر", "الشجر", "غطاء شجري", "تخضير",
                 "التخضير", "زراعه اشجار", "مساحات خضراء", "ndvi", "g1", "g2", "trees"],
    "sc_roofs": ["اسطح", "الاسطح", "سطوح", "السطوح", "اسطح عاكسه", "اسطح بيضاء", "اسطح بارده",
                 "طلاء الاسطح", "انعكاسيه الاسطح", "عكس الاسطح", "cool roof", "coolroof", "roofs"],
    "sc_pavement": ["ارصفه", "الارصفه", "رصف", "الرصف", "اسفلت", "الاسفلت", "شوارع عاكسه",
                    "طلاء الشوارع", "الطرق", "طرق عاكسه", "pavement"],
    "sc_all_treated": ["كل الاسطح", "جميع الاسطح", "كامل الاسطح", "كل الارصفه", "جميع الارصفه"],
    # "which cells deserve action first" is a PRIORITY (HPI) question, not a scenario one
    "priority": ["للتدخل", "بالتدخل", "اولويه التدخل", "اولويات التدخل", "تستاهل تدخل",
                 "بحاجه تدخل", "محتاجه تدخل", "نبلش فيها", "نبدا فيها", "اولى بالتدخل"],
    "sc_half": ["نص", "نصف", "النصف"],
    "sc_quarter": ["ربع", "الربع"],
}

# Every bank entry is passed through the SAME normalizer the input goes through. Without this
# a keyword written in its natural spelling ("مؤشر", "أعلى", "خريطة", "فضائية") can never match,
# because normalize() rewrites ؤ->و, ى->ي, ة->ه and ئ->ي on the input but not on the bank.
# Doing it here keeps the banks readable and makes every future entry reachable by construction.
# Subjects this project holds no data about at all. Checked before the descriptive
# branches, and only when nothing measurable is named in the same message.
KW["off_subject"] = ["نكته", "نكت", "اضحكني", "اغنيه", "شعر", "قصه قصيره", "joke",
                     "رطوبه", "رياح", "امطار", "ثلج", "غيوم", "humidity", "wind", "rain",
                     "كيف اوصل", "كيف بوصل", "شو الطريق", "مواصلات", "directions",
                     "كود", "برمجه", "python", "عاصمه", "مباراه", "كوره"]
KW["overview"] = ["احكيلي عن الخليه", "احكيلنا عن الخليه", "خبرني عن الخليه", "خبريني عن الخليه", "معلومات الخليه", "معلومات عن الخليه",
                  "tell me about cell", "about cell", "نظره عامه", "نظره شامله", "لمحه", "ملخص", "كل المعلومات",
                  "كل اللي عندك", "معلومات عامه", "overview", "summary", "tell me about"]
KW = {k: sorted({w for w in (normalize(x) for x in v) if w}) for k, v in KW.items()}


def unreachable_keywords():
    """Diagnostic: bank entries that normalization would make unmatchable (must stay empty)."""
    return [(b, w) for b, words in KW.items() for w in words if normalize(w) != w]


# compound terms whose own words would otherwise be read as a second, unasked-for metric
COMPOUND_TERMS = [normalize(x) for x in
                  ["الاولويه الحراريه", "اولويه حراريه", "الاولويات الحراريه",
                   "المؤشر الحراري", "مؤشر حراري", "الخريطه الحراريه", "خريطه حراريه"]]


def strip_compound_terms(tn):
    """Text with fixed multi-word terms removed, for single-metric detection."""
    for t in COMPOUND_TERMS:
        tn = tn.replace(t, " ")
    return tn


def _contains_any(tn, words):
    return any(w in tn for w in words)

def _extract_int(tn):
    """First standalone integer in the (normalized) text, or None. Also maps spelled numbers."""
    m = re.search(r"\b(\d{1,9})\b", tn)
    if m:
        return int(m.group(1))
    for w, v in _AR_ORDINALS.items():
        if w in tn:
            return v
    return None

def _find_area(tn):
    """Return (kind, surface) where kind in {gam, neighbourhood, None}."""
    for norm, surface in _GAM_NORM.items():
        if norm and norm in tn:
            return ("gam", surface)
    for norm, surface in _NBH_NORM.items():
        if norm and norm in tn:
            return ("neighbourhood", surface)
    return (None, None)

def _find_two_areas(tn):
    """For comparisons: detect two area tokens around 'بين ... و ...' or any two known names."""
    found = []
    for norm, surface in list(_NBH_NORM.items()) + list(_GAM_NORM.items()):
        if norm and norm in tn and surface not in [f[1] for f in found]:
            found.append((("gam" if surface in _GAM_NORM.values() else "neighbourhood"), surface, tn.find(norm)))
    found.sort(key=lambda x: x[2])
    return [(k, s) for k, s, _ in found][:2]

@dataclass
class ParsedQuery:
    raw: str
    normalized: str
    intent: str
    cell_id: object = None           # int if a cell id was given
    area_kind: str = None            # 'gam' | 'neighbourhood' | None
    area_surface: str = None
    n: int = None
    metric: str = None               # 'lst' | 'hpi'
    map_layer: str = None            # 'lst' | 'hpi' | 'images'
    want_image: bool = False         # Phase 7: caller also wants the satellite image shown
    want_description: bool = False   # Phase 7: caller also wants a grounded land-cover description
    scenario_type: str = None        # Phase 9: 'trees' | 'cool-roofs' | 'pavement' | 'custom'
    scenario_params: dict = None     # Phase 9: engine parameter dict, ONLY what the user actually said
    scenario_missing: list = None    # Phase 9: required parameters the user did NOT supply
    scenario_compare_pp: float = None  # Phase 9: a SECOND level to compare against (e.g. G1 vs G2)
    needs_clarification: bool = False
    notes: list = field(default_factory=list)
    # --- classifier metadata (set by intent_classifier; a future model backend fills these) ---
    intent_source: str = "rules"     # which backend decided the intent
    intent_confidence: float = 1.0   # rules are deterministic -> 1.0
    alternatives: list = field(default_factory=list)   # [(intent, score)] from a model backend

    def to_dict(self):
        d = self.__dict__.copy()
        return d

# --------------------------------------------------------------------------- Phase 9 scenarios
_PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|نقطه|نقاط|نقطة|pp|بالميه|بالمئه|بالمايه)?")
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(tn):
    """Every number in the text, in order, as floats (Arabic digits already normalized)."""
    out = []
    for m in _NUM_RE.finditer(tn):
        try:
            out.append((float(m.group(0).replace(",", ".")), m.start()))
        except ValueError:
            pass
    return out


def _treated_fraction(tn, nums, used_pos):
    """The share of roof/pavement area treated, ONLY if the user actually expressed it.
    Returns None when unstated - the engine requires this value and must not be given a default."""
    if _contains_any(tn, KW["sc_all_treated"]):
        return 100.0
    for v, pos in nums:
        if pos in used_pos:
            continue
        # a second number next to a roof/pavement word, or any explicit 'X% من الاسطح'
        tail = tn[pos:pos + 40]
        if "من الاسطح" in tail or "من الارصفه" in tail or "من السطوح" in tail:
            return v if 0 <= v <= 100 else None
    if _contains_any(tn, KW["sc_half"]):
        return 50.0
    if _contains_any(tn, KW["sc_quarter"]):
        return 25.0
    return None


def _parse_scenario(tn):
    """Map an Arabic request to an engine intervention + parameters.

    Returns (scenario_type, params, missing). Nothing is defaulted: a level the user did not state
    is reported in `missing` so the caller can ask, never silently assumed.
    """
    trees = _contains_any(tn, KW["sc_trees"])
    roofs = _contains_any(tn, KW["sc_roofs"])
    pave = _contains_any(tn, KW["sc_pavement"])
    if not (trees or roofs or pave):
        return None, {}, ["intervention"], None

    nums = _numbers(tn)
    used_pos = set()
    params, missing = {}, []

    # the G1/G2 reference scenarios are named, pre-tested increments (+3 pp / +6 pp)
    has_g1, has_g2 = bool(re.search(r"\bg1\b", tn)), bool(re.search(r"\bg2\b", tn))
    g_ref = 3.0 if has_g1 else (6.0 if has_g2 else None)
    # BOTH named, or an explicit "compare": the user wants level-vs-level, not one of them picked
    # silently. The second level is carried separately and evaluated by the SAME engine run.
    compare_pp = 6.0 if (has_g1 and has_g2) else None

    def first_increment():
        for v, pos in nums:
            if pos in used_pos:
                continue
            used_pos.add(pos)
            return v
        return None

    if trees and (roofs or pave) and not (roofs and pave):
        stype = "custom"
    elif pave and not trees and not roofs:
        stype = "pavement"
    elif roofs and not trees:
        stype = "cool-roofs"
    elif trees:
        stype = "trees"
    else:
        stype = "pavement" if pave else "cool-roofs"

    if stype == "trees":
        inc = g_ref if g_ref is not None else first_increment()
        if inc is None:
            missing.append("tree_increase_pp")
        else:
            params["tree_increase_pp"] = inc
    elif stype == "cool-roofs":
        inc = first_increment()
        if inc is None:
            missing.append("roof_reflectance_pp")
        else:
            params["roof_reflectance_pp"] = inc
        tf = _treated_fraction(tn, nums, used_pos)
        if tf is None:
            missing.append("treated_fraction_pct")
        else:
            params["treated_fraction_pct"] = tf
    elif stype == "pavement":
        inc = first_increment()
        if inc is None:
            missing.append("pavement_reflectance_pp")
        else:
            params["pavement_reflectance_pp"] = inc
        tf = _treated_fraction(tn, nums, used_pos)
        if tf is None:
            missing.append("treated_fraction_pct")
        else:
            params["treated_fraction_pct"] = tf
    else:  # custom = trees + cool roofs in one model call
        inc_t = g_ref if g_ref is not None else first_increment()
        inc_r = first_increment()
        if inc_t is None:
            missing.append("tree_increase_pp")
        else:
            params["tree_increase_pp"] = inc_t
        if inc_r is None:
            missing.append("roof_reflectance_pp")
        else:
            params["roof_reflectance_pp"] = inc_r
            tf = _treated_fraction(tn, nums, used_pos)
            if tf is None:
                missing.append("treated_fraction_pct")
            else:
                params["treated_fraction_pct"] = tf
    return stype, params, missing, compare_pp


def parse(text: str) -> ParsedQuery:
    tn = normalize(text)
    cell = None
    has_cell_kw = _contains_any(tn, KW["cell"])
    is_plural_cells = _contains_any(tn, ["خلايا", "الخلايا"])
    num = _extract_int(tn)
    # a cell id is a number tied to a cell keyword (singular) OR a big id-looking number
    # "أسخن 50 خلية" / "خليتين": a small number BEFORE the word counts cells, it does not name one
    m_count = re.search(r"(?:^| )(\d{1,3}) خليه(?! *\d)", tn)
    if m_count:
        is_plural_cells, num = True, int(m_count.group(1))
    elif re.search(r"(?:^| )(?:و|ب|ل|ال)*خليتين(?: |$)", tn) and num is None:
        is_plural_cells, num = True, 2
    if has_cell_kw and not is_plural_cells and num is not None:
        cell = num
    area_kind, area_surface = _find_area(tn)
    # "الأولوية الحرارية" / "المؤشر الحراري" name the HPI, not a temperature. Remove those fixed
    # terms before looking for heat words, so their adjective does not add a heat intent.
    heat = _contains_any(strip_compound_terms(tn), KW["heat"])
    hpi = _contains_any(tn, KW["hpi"])
    top = _contains_any(tn, KW["top"])
    image = _contains_any(tn, KW["image"])
    is_map = _contains_any(tn, KW["map"])
    mean = _contains_any(tn, KW["mean"])
    compare = _contains_any(tn, KW["compare"]) or (" بين " in f" {tn} ")
    current = _contains_any(tn, KW["current"])
    other_metric = _contains_any(tn, KW["other_metric"])
    landcover = _contains_any(tn, KW["landcover"])
    describe = _contains_any(tn, KW["describe"]) or landcover
    want_desc = describe or landcover
    # a sort verb is a ranking request just as much as a superlative is
    rank = top or _contains_any(tn, KW["sort"])
    # "which cells should we act on first" is a priority (HPI) question - and when it is not
    # about one specific cell, it is asking for a ranked list, not a single value.
    is_priority = _contains_any(tn, KW["priority"])
    if is_priority:
        hpi = True
    # an explicitly named metric wins over a generic descriptive opener ("ماذا", "شو في"),
    # so "ماذا عن حرارة الخلية 5؟" stays a temperature question
    desc_only = want_desc and not (heat or hpi)
    # area words: the project has no verified neighbourhood polygons, so an area-level ranking
    # is answered at CELL level with that limitation stated - never refused outright
    area_word = _contains_any(tn, ["مناطق", "منطقه", "احياء", "حي", "مدن"])
    # a priority question that is not about one named cell is a ranking request
    if is_priority and cell is None:
        rank = True

    # a message that is nothing but a number is a cell reference ("اكتب رقمها" in the greeting)
    bare_cell = None
    m_bare = re.fullmatch(r"(?:رقم|الرقم|خليه|الخليه)?\s*(\d{3,9})", tn)
    if m_bare:
        bare_cell = int(m_bare.group(1))

    P = lambda intent, **kw: ParsedQuery(raw=text, normalized=tn, intent=intent, **kw)

    # 0) a standalone number: the user is naming a cell. We do NOT pick a metric for them -
    #    the router validates the id against the grid and answers with a short overview, or
    #    says the number is not a cell. (Promised by the greeting: "اكتب رقمها".)
    if bare_cell is not None:
        return P("CELL_OVERVIEW", cell_id=bare_cell, metric=None,
                 notes=["bare cell id; router validates it against the grid"])

    # 0b) Phase 12B TASK 5. "اعطيني نظرة عامة عن الخلية 58039" asks for the cell's whole
    #     picture and was being answered with its temperature alone, because only a BARE
    #     number reached CELL_OVERVIEW. An overview word plus a cell id is the same ask
    #     with a sentence around it - unless the sentence also names one metric, in which
    #     case the named metric wins.
    if cell is not None and _contains_any(tn, KW["overview"]) and not (heat or hpi or landcover):
        return P("CELL_OVERVIEW", cell_id=cell, metric=None,
                 notes=["overview requested for a named cell"])

    # 0c) Phase 12B TASK 5. A descriptive opener ("احكيلي…", "شو في…") made
    #     "احكيلي نكتة" a land-cover description. A question whose SUBJECT is plainly
    #     outside this project is refused here, before any descriptive branch, and only
    #     when the message names nothing this project measures.
    if _contains_any(tn, KW["off_subject"]) and not (heat or hpi or landcover or image
                                                     or cell is not None):
        return P("OUT_OF_SCOPE", metric="off_subject",
                 notes=["subject is outside this project's data"])

    # 1) current weather has top priority (must not be answered with historical LST)
    if current and (heat or "طقس" in tn):
        return P("OUT_OF_SCOPE", metric="current_weather",
                 area_kind=area_kind, area_surface=area_surface,
                 notes=["current/real-time weather is not in this historical-LST dataset"])

    # 1a) Phase 9: a heat-intervention scenario ("what if we increase tree cover by 3 pp?").
    #     Checked before the generic heat/metric branches so a what-if is never answered with a
    #     static observed-LST lookup. An intervention named WITHOUT a level reaches the router with
    #     `scenario_missing` set, so the user is asked instead of a level being assumed.
    sc_kw = _contains_any(tn, KW["scenario"])
    sc_any = _contains_any(tn, KW["sc_trees"] + KW["sc_roofs"] + KW["sc_pavement"])
    sc_verb = _contains_any(tn, ["زياده", "زيد", "زدنا", "نزيد", "رفع", "نرفع", "رفعنا", "خفض",
                                 "تبريد", "نبرد", "طلينا", "طلاء", "ندهن", "دهنا", "زرعنا", "نزرع",
                                 "زراعه", "عملنا", "غطينا", "لو", "اذا", "فرضا"])
    sc_level = bool(re.search(r"\d+\s*(?:%|نقطه|نقاط)", tn)) or bool(re.search(r"\bg[12]\b", tn))
    if sc_any and (sc_kw or sc_verb or sc_level):
        stype, sparams, smissing, scmp = _parse_scenario(tn)
        if stype is not None:
            # two trees levels named together -> compare them instead of choosing one
            if scmp is not None and stype == "trees" and "tree_increase_pp" in sparams:
                smissing = [m for m in smissing if m != "tree_increase_pp"]
            return P("SCENARIO_RUN", scenario_type=stype, scenario_params=sparams,
                     scenario_missing=smissing, scenario_compare_pp=scmp, metric="lst",
                     needs_clarification=bool(smissing),
                     notes=([f"missing: {', '.join(smissing)}"] if smissing else []))

    # 1b) a non-heat metric (population, area, elevation, humidity…) is out of this system's scope
    if other_metric and not (heat or hpi or image or is_map):
        return P("OUT_OF_SCOPE", metric="unsupported_metric",
                 notes=["requested a non-heat/HPI attribute not served by this dataset"])

    # 2) map request
    if is_map:
        layer = "hpi" if hpi else ("images" if image else "lst")
        return P("MAP_REQUEST", map_layer=layer, metric=("hpi" if hpi else "lst"))

    # 2b) "where is the hottest area — show its image / describe it" (no explicit cell id):
    #     resolve to the single hottest CELL and attach its image + grounded description.
    if top and not hpi and (image or want_desc) and cell is None:
        return P("TOP_HOT_CELLS", n=(num if num is not None else 1), metric="lst",
                 want_image=(image or want_desc), want_description=want_desc)

    # 3) satellite image lookup (optionally also describe what is in the image)
    if image:
        if cell is None and num is not None:
            cell = num
        return P("SATELLITE_IMAGE_LOOKUP", cell_id=cell, want_image=True, want_description=want_desc,
                 notes=([] if cell is not None else ["image lookup needs a cell_id"]))

    # 3b) land-cover description of a specific cell (no image explicitly requested).
    #     Any descriptive ask counts ("وصفلي…", "شو في…", "مبنية ولا خضرا؟"), not only the words
    #     "غطاء أرضي" - but a question that names heat or HPI stays a metric question.
    if landcover or desc_only:
        return P("LANDCOVER_DESCRIBE", cell_id=cell, want_description=True,
                 notes=([] if cell is not None else ["land-cover description needs a cell_id"]))

    # 4) comparison
    if compare:
        two = _find_two_areas(tn)
        if len(two) >= 1:
            k0, s0 = two[0]; k1, s1 = (two[1] if len(two) > 1 else (None, None))
            return P("AREA_COMPARISON", area_kind=k0, area_surface=s0, metric="lst",
                     notes=[f"areas={[s for _, s in two]}"])
        return P("CLARIFICATION_REQUIRED", notes=["comparison requested but areas not identified"])

    # 5) rankings - asked by superlative OR by a sort verb ("رتبلي الخلايا حسب الحرارة").
    #    A question that names ONE cell is about that cell ("شو ترتيب الخلية 71198 بالأولوية؟"),
    #    so it must not be answered with a city-wide top-N list.
    if rank and cell is None:
        n = num if num is not None else 10
        # an area-level ranking is answered at cell level, with the limitation stated in the
        # answer, instead of being refused: the ranking itself is real, only the unit differs.
        area_note = (["requested at AREA level; answered at CELL level - the project has no "
                      "verified neighbourhood polygons"] if (area_word and not is_plural_cells) else [])
        if hpi:
            return P("TOP_HPI_CELLS", n=n, metric="hpi", notes=area_note)
        if heat or is_plural_cells or area_word:
            return P("TOP_HOT_CELLS", n=n, metric="lst", notes=area_note)

    # 6) area average
    if mean and area_kind is not None:
        if area_kind == "gam":
            return P("AREA_LST", area_kind="gam", area_surface=area_surface, metric="lst")
        return P("UNSUPPORTED_NEIGHBORHOOD", area_kind="neighbourhood", area_surface=area_surface, metric="lst")

    # 7) single-cell metrics
    if cell is not None:
        if hpi:
            return P("CELL_HPI", cell_id=cell, metric="hpi")
        if heat or True:   # a bare "cell 71198?" defaults to its temperature
            return P("CELL_LST", cell_id=cell, metric="lst")

    # 8) a bare neighbourhood mention with a heat/metric ask -> unsupported
    if area_kind == "neighbourhood" and (heat or hpi or mean):
        return P("UNSUPPORTED_NEIGHBORHOOD", area_kind="neighbourhood", area_surface=area_surface,
                 metric=("hpi" if hpi else "lst"))

    # 9) fallback
    if heat or hpi or has_cell_kw:
        return P("CLARIFICATION_REQUIRED", metric=("hpi" if hpi else "lst"),
                 notes=["recognised a heat/HPI topic but no cell_id, verified area, or ranking was clear"])
    return P("OUT_OF_SCOPE", notes=["no supported heat/HPI/image/map intent detected"])
