# -*- coding: utf-8 -*-
"""UrbanSense-AI Phase 6E — evidence-grounded caption validator v4 (allowlist + structural checks).

A caption (Arabic + English) is accepted only if ALL hold:
  1. LANGUAGE/SCRIPT: Arabic field is Arabic script, English field is Latin; no CJK / mixed script.
  2. NOT a placeholder / schema echo / OCR-or-meta response (e.g. "no Arabic text in the image").
  3. SCENE COMPLETENESS: each field actually describes land cover (>=1 recognised land-cover concept).
  4. CLAIM ALLOWLIST: the only permitted claim types are the four land-cover classes
     (vegetation | built-up | bare soil | water), their level, the dominant land cover, water presence,
     and uncertainty. Anything else — building HEIGHT or SIZE, vegetation HEIGHT or TYPE (forest),
     unsupported MATERIAL, GEOLOGY, LAND-USE, WEATHER/MOISTURE, or OBJECTS — is rejected with an
     explicit category reason. (Category-based, NOT per-cell / keyword-by-keyword patching.)
  5. EVIDENCE CONSISTENCY (conservative): the ONLY hard contradiction is a caption asserting a class
     ABSENT while the evidence shows it strongly present (observed area fraction 'high'). We never treat
     "not detected" or "uncertain" evidence as proof of absence, and we never treat Dynamic World /
     spectral agreement as independent ground truth.
  6. BILINGUAL CONSISTENCY: Arabic and English must not assert opposite polarity for the same class.

Negation is scoped per clause AND propagates across a COORDINATED list ("no A, B, or C"). Legitimate
uncertainty ("uncertain", "غير مؤكد", "undetermined water", "little to no") is allowed, not a placeholder.
Returns (ok, reasons, extracted); never raises.
"""
import re, unicodedata

# ---------- allowed land-cover concepts (DW-aligned surface forms, EN + AR) ----------
LEXICON = {
    "vegetation": [r"vegetation", r"vegetated", r"\bgreen(ery)?\b", r"\bplants?\b", r"\bgrass\b",
                   r"\btrees?\b", r"\bcrops?\b", r"shrub\w*", r"cultivat\w*",
                   r"نبات\w*", r"أخضر", r"خضرة", r"مزروع\w*", r"عشب", r"أشجار", r"محاصيل", r"شجيرات"],
    "builtup":    [r"built[- ]?up", r"\bbuilt\b", r"buildings?", r"\burban\b", r"\bstructures?\b",
                   r"construction", r"عمران\w*", r"مبان\w*", r"مبنى", r"بناء\w*", r"بنايات", r"بناءات",
                   r"حضري", r"منشآت", r"مزدحمة بالمباني", r"مكتظ\w* بالمباني"],
    "bare_soil":  [r"bare soil", r"bare ground", r"bare land", r"open land", r"barren", r"bare\b",
                   r"تربة مكشوفة", r"أرض مكشوفة", r"تربة عارية", r"أرض جرداء", r"تربة خالية",
                   r"أرض خالية", r"\bمكشوفة\b", r"جرداء", r"عارية"],
    "water":      [r"\bwater\b", r"\briver\b", r"\blake\b", r"\bpond\b", r"\bcanal\b", r"reservoir",
                   r"\bsea\b", r"stream", r"water bodies", r"water body", r"مياه", r"\bماء\b", r"نهر",
                   r"بحيرة", r"بركة", r"قناة", r"خزان", r"\bبحر\b", r"جدول", r"مائي"],
}
CONCEPTS = ("vegetation", "builtup", "bare_soil", "water")

# ---------- polarity markers ----------
NEG = (r"\bno\b|\bnot\b|\bwithout\b|\babsent\b|\blacks?\b|\bnone\b|free of|devoid|\bnor\b|"
       r"no visible|no indication|لا\b|بدون|\bدون\b|ليست|ليس|\bغير\b|خال\w*|غياب|تخلو|لا توجد|"
       r"لا يوجد|معدوم\w*|منعدم\w*|ولا\b|وليست|\bلم\b|\bلن\b")
NEG_RE = re.compile(NEG, re.I)
# NB: 'كثافة' (the noun "density") is NOT strong — the qualifier (مرتفعة/منخفضة) carries polarity.
STRONG = (r"\bdense(ly)?\b|\bhigh\b|extensive|\bheavy\b|packed|كثيف\w*|مكثف\w*|مرتفع\w*|عالي\w*|"
          r"واسع\w*|مزدحم\w*|شاسع\w*")
STRONG_RE = re.compile(STRONG, re.I)
WEAK = (r"\blittle\b|\bfew\b|sparse|scant|minimal|negligible|\blow\b|قليل\w*|ضئيل\w*|متناثر\w*|"
        r"معدوم\w*|منعدم\w*|طفيف\w*|منخفض\w*|ندرة|نادر\w*|شحيح\w*|ضعيف\w*")
WEAK_RE = re.compile(WEAK, re.I)
# positive boundary: stops a coordinated-negation scope (a new positive assertion begins)
POSBOUND = (r"\bwith\b|\bhas\b|\bhave\b|\bhad\b|\bshows?\b|\bshowing\b|\bcontains?\b|\bcontaining\b|"
            r"featur\w*|includ\w*|\bpresent\b|\bpresence\b|covered|dominat\w*|"
            r"\bمع\b|\bبه\b|وجود|يوجد|تحتوي|يحتوي|يظهر|تظهر|موجود|مغطا\w*|يغلب")
POSBOUND_RE = re.compile(POSBOUND, re.I)

# ---------- unsupported claim categories (NOT observable at ~10 m Sentinel-2) ----------
FORBIDDEN = {
    "material": r"\bsand\w*\b|\bwood\w*\b|\brocks?\b|\brocky\b|\bstones?\b|\bclay\b|\bgravel\b|\bpebbl\w*|"
                r"basalt|limestone|asphalt|رمل\w*|رمال|خشب\w*|صخر\w*|صخور|طين|حصى|حجارة|أسفلت",
    "geology":  r"volcan\w*|\blava\b|magma|\bvalley\b|\bhill(s|y)?\b|mountain\w*|\bslopes?\b|terrain|"
                r"plateau|dune\w*|drainage|run[- ]?off|erosion|بركان\w*|حمم|واد\w*|تلال|\bتل\b|جبل\w*|"
                r"منحدر\w*|هضبة|تضاريس|كثبان|تصريف|جريان|انجراف",
    "height":   r"high[- ]?rise|low[- ]?rise|highrise|lowrise|skyscraper\w*|stor(e?y|ies)|storeys|"
                r"\bfloors?\b|\btall\b|\bshort\b|met(er|re)s? tall|multi[- ]?stor\w*|multi[- ]?use|"
                r"(high|elevated)\s+\w{0,4}\s*(buildings?|structures?|walls?|towers?)|"
                r"متعدد الطوابق|متعدد الأدوار|طابق|طوابق|ناطح\w*|ارتفاع|قصير\w*\s+(المبان|مبان|نبات|أشجار)|"
                r"(المبان\w*|مبان\w*|نبات\w*|أشجار|غابة)(\s+\S+){0,2}\s+(ال)?(عالي\w*|قصير\w*|طويل\w*|شاهق\w*)",
    "size":     r"(small|large|big|tiny|huge|massive|medium[- ]sized|wide)\s+\w{0,8}\s*"
                r"(building|buildings|structures?)|(building|buildings|structures?)\s+\w{0,8}\s*"
                r"(size|small|large)|"
                r"(small|large|big|tiny|huge|massive)\s+\w{0,4}\s*(trees?|shrubs?|bush(es)?|plants?)|"
                r"(المبان\w*|مبان\w*|مبنى|بناء\w*|بناية|بنايات)\s*(ال)?"
                r"(صغير\w*|كبير\w*|ضخم\w*)|(صغير\w*|كبير\w*|ضخم\w*)\s*(ال)?(مبان\w*|مبنى|بناء\w*|بناية|بنايات)|"
                r"(أشجار|شجر\w*|شجيرات|نبات\w*)\s*(ال)?(صغير\w*|كبير\w*|ضخم\w*)|"
                r"(صغير\w*|كبير\w*|ضخم\w*)\s*(ال)?(أشجار|شجر\w*|شجيرات|نبات\w*)",
    "vegtype":  r"\bforest\w*|woodland\w*|jungle\w*|rainforest\w*|orchard\w*|\bgarden\w*|غاب\w*|أحراج|"
                r"بستان|بساتين|حديقة|حدائق",
    "landuse":  r"residential|commercial|industrial|agricultur\w*|farmland|downtown|neighbou?rhood\w*|"
                r"سكني\w*|سكنية|تجاري\w*|صناعي\w*|زراعي\w*|أحياء",
    "weather":  r"\bhaz[ey]\w*|\bfog\w*|\bmist\w*|\bsmog\b|pollut\w*|\bdust\b|\bdry\b|\bwet\b|\bmoist\w*|"
                r"\bhumid\w*|\barid\b|ضباب\w*|تلوث|غبار|جاف\w*|رطب\w*|قاحل|رطوبة",
    "object":   r"\bcars?\b|\bvehicles?\b|\broads?\b|\bpeople\b|\bperson\b|\bpool\b|سيارة|سيارات|مركبة|"
                r"أشخاص|طريق|شوارع",
}
FORBIDDEN_RE = {k: re.compile(v, re.I) for k, v in FORBIDDEN.items()}

# ---------- OCR / meta-response (model answered "transcribe the text" instead of describing) ----------
OCR_META = re.compile(
    r"لا يوجد نص|نص\s*(عربي|مكتوب|إنجليزي|انجليزي)|النص (في|المكتوب)|اللغة العربية في الصورة|"
    r"قراءة النص|\bno (arabic|english)? ?text\b|\btext (in|on) the image\b|\bOCR\b|written text",
    re.I)

# ---------- hard placeholders (schema echoes / stubs) — NOT legitimate uncertainty ----------
PLACEHOLDERS = [
    "no visual information to translate", "one factual arabic sentence",
    "one factual english sentence", "arabic sentence", "english sentence", "insert caption",
    "<", ">",
]

def _is_arabic_char(ch): return "؀" <= ch <= "ۿ" or "ݐ" <= ch <= "ݿ"
def _is_latin_letter(ch): return ("A" <= ch <= "Z") or ("a" <= ch <= "z")
def _is_cjk(ch): return "　" <= ch <= "鿿" or "가" <= ch <= "힣"

def _script_ok(text, want):
    if any(_is_cjk(c) for c in text): return False, "mixed_script_cjk"
    has_ar = any(_is_arabic_char(c) for c in text)
    has_lat = any(_is_latin_letter(c) for c in text)
    if want == "ar":
        if has_lat: return False, "latin_in_arabic"
        if not has_ar: return False, "no_arabic_script"
    else:
        if has_ar: return False, "arabic_in_english"
        if not has_lat: return False, "no_latin_script"
    return True, ""

def _placeholder(text):
    t = text.strip().lower()
    return any(p in t for p in PLACEHOLDERS)

# ---------- concept polarity (nearest marker in clause, else coordinated-negation scope) ----------
_DELIMS = (",", "،", "؛", ";", ".", "\n", "!", "?")
_CONJ = (" and ", " or ", " nor ", " و", " أو", "ولا", "أو")
_SENT = (".", "؛", ";", "!", "?", "\n")
def _clause_bounds(text, s, e):
    left = text[:s]
    lb = max([left.rfind(d) for d in _DELIMS] + [-1])
    for w in _CONJ:
        p = left.rfind(w)
        if p > lb: lb = p + len(w) - 1
    right = text[e:]
    cand = [right.find(d) for d in _DELIMS if right.find(d) != -1]
    for w in _CONJ:
        p = right.find(w)
        if p != -1: cand.append(p)
    rb = e + (min(cand) if cand else len(right))
    return lb + 1, rb
def _nearest_marker(text, cs, ce, s, e):
    """Nearest polarity marker in the clause. Negation is proclitic ("no X", "بدون X", "لا X"), so a
    NEG only counts when it begins before the concept; STRONG/WEAK qualifiers may be on either side
    (Arabic adjectives can follow: "غطاء نباتي كثيف")."""
    clause = text[cs:ce]
    best, best_d = None, 10 ** 9
    for typ, rgx in (("absent", NEG_RE), ("present", STRONG_RE), ("weak", WEAK_RE)):
        for m in rgx.finditer(clause):
            ms, me = cs + m.start(), cs + m.end()
            if typ == "absent" and ms >= s:   # negator must precede the concept it negates
                continue
            d = 0 if (ms < e and me > s) else min(abs(s - me), abs(ms - e))
            if d < best_d: best_d, best = d, typ
    return best
def _sentence_start(text, s):
    return max([text.rfind(d, 0, s) for d in _SENT] + [-1]) + 1
def _polarity(text, s, e):
    cs, ce = _clause_bounds(text, s, e)
    near = _nearest_marker(text, cs, ce, s, e)
    if near: return near
    # coordinated negation: a negator earlier in the sentence with no positive boundary / strong
    # marker between it and this concept governs this (unmarked) list item -> absent.
    span = text[_sentence_start(text, s):s]
    last = None
    for m in NEG_RE.finditer(span): last = m
    if last:
        tail = span[last.end():]
        if not POSBOUND_RE.search(tail) and not STRONG_RE.search(tail):
            return "absent"
    return "present"
_RANK = {"present": 2, "weak": 1, "absent": 0}
def extract_concepts(text):
    out = {}
    for concept, pats in LEXICON.items():
        for pat in pats:
            for m in re.finditer(pat, text, re.I):
                pol = _polarity(text, m.start(), m.end())
                if concept not in out or _RANK[pol] > _RANK[out[concept]]:
                    out[concept] = pol
    return out

# ---------- reference polarity from fused evidence (honest, conservative) ----------
def _ref_polarity(ref_attrs):
    """{concept: present|absent|neutral} + set of 'high' concepts.
    high/medium/low -> present; negligible -> present(soft); uncertain/not_detected/'' -> neutral.
    Only 'high' enables the (cap=absent vs ref=high) contradiction; we never assert absence from DW."""
    present = ("high", "medium", "low")
    neutral = ("uncertain", "not_detected", "possible", "parse_error", "missing", "")
    r, high = {}, set()
    for concept, key in (("vegetation","vegetation_level"),("builtup","builtup_density"),("bare_soil","bare_soil_level")):
        v = str(ref_attrs.get(key, "")).lower()
        if v in neutral or v.startswith("out_of_schema"): r[concept] = "neutral"
        elif v == "negligible": r[concept] = "present"
        elif v in present:
            r[concept] = "present"
            if v == "high": high.add(concept)
        else: r[concept] = "neutral"
    wp = str(ref_attrs.get("water_presence", "")).lower()
    if wp == "present": r["water"] = "present"; high.add("water")
    else: r["water"] = "neutral"   # 'absent'/'not_detected'/uncertain -> we do not assert confirmed absence
    return r, high

def validate_caption(cap_ar, cap_en, ref_attrs):
    reasons = []
    cap_ar = (cap_ar or "").strip(); cap_en = (cap_en or "").strip()
    # 1 empty / placeholder
    if not cap_ar or not cap_en: reasons.append("empty_caption")
    if _placeholder(cap_ar) or _placeholder(cap_en): reasons.append("placeholder_or_schema_echo")
    # 2 OCR / meta response (model transcribed text instead of describing the scene)
    if OCR_META.search(cap_ar) or OCR_META.search(cap_en): reasons.append("ocr_or_meta_response")
    # 3 language / script
    for text, want, tag in ((cap_ar, "ar", "ar"), (cap_en, "en", "en")):
        ok, why = _script_ok(text, want)
        if not ok: reasons.append(f"{tag}_{why}")
    # 4 unsupported claim categories
    blob = cap_ar + "\n" + cap_en
    for cat, rgx in FORBIDDEN_RE.items():
        if rgx.search(blob): reasons.append(f"unsupported_{cat}")
    # 5 scene completeness: each language must describe >=1 land-cover concept
    ca, ce = extract_concepts(cap_ar), extract_concepts(cap_en)
    if cap_ar and not ca: reasons.append("no_landcover_content:ar")
    if cap_en and not ce: reasons.append("no_landcover_content:en")
    # 6 evidence consistency (conservative): only cap=absent vs ref=high is a hard contradiction
    ref, high = _ref_polarity(ref_attrs)
    for concept in CONCEPTS:
        for lang, cc in (("ar", ca), ("en", ce)):
            if cc.get(concept) == "absent" and concept in high:
                reasons.append(f"contradiction_{concept}:{lang}(cap=absent,ref=high)")
    # 7 bilingual agreement: opposite polarity (one present, other absent) for the same class
    for concept in CONCEPTS:
        a, b = ca.get(concept), ce.get(concept)
        if {a, b} == {"present", "absent"}:
            reasons.append(f"ar_en_mismatch_{concept}")
    ok = len(reasons) == 0
    return ok, reasons, {"ar": ca, "en": ce, "ref": ref}
