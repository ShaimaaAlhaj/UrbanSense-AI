# -*- coding: utf-8 -*-
"""Phase 13 TASK 8 - what is being asked, read as PARTS rather than as whole sentences.

The six confident wrong answers of Phase 12D shared one cause: a keyword matched, and the rest
of the sentence was ignored. "ليش ماركا أسخن من صويلح؟" matched أسخن and became a ranking;
"أحر منطقة بشمال عمان" matched the same word and lost شمال; "بدي أزيد التشجير 50" lost the
request because only "لو زدنا" was listed.

A frame therefore records every part it recognised - the verb, the intervention, the amount
and its unit, "why", the direction, the administrative level, the superlative, the container
("inside it") - and geo_router.frame_answer() must account for all of them.

No sentence is listed anywhere in this file. Words are matched as TOKENS, after Arabic
clitics (و ف ب ل ك ال ... ها هم) are removed.
"""
import re

import arabic_nlp as anlp

def _n(t):
    """The project normaliser, plus the Arabic punctuation it leaves attached to words
    ("الأسخن؟" was one token, so nothing at the end of a question ever matched)."""
    return re.sub(r"\s+", " ", re.sub(r"[؟،؛٪]", " ", anlp.normalize(t))).strip()


_PRE = ("وبال", "وال", "فال", "بال", "كال", "عال", "ولل", "لل", "هال", "ال", "وب", "ول", "و", "ف", "ب", "ل", "ك", "ع")
_SUF = ("هما", "ها", "هم", "هن", "نا", "ه")


# "الرصيفة" is a verified district; without this its stem was "رصيف" and a question about trees
# there ran a pavement scenario.
_NAME_STEMS = ("الرصيفه", "رصيفه")


def stems(w):
    """A token and its forms with leading / trailing clitics removed."""
    if w.endswith(_NAME_STEMS):
        return {w, "الرصيفه"}
    out = {w}
    for p in _PRE:
        if w.startswith(p) and len(w) - len(p) >= 2:
            out.add(w[len(p):])
    for s in list(out):
        for x in _SUF:
            if s.endswith(x) and len(s) - len(x) >= 3:
                out.add(s[:-len(x)])
                if s[:-len(x)].endswith("ت"):          # "حرارتها" -> "حراره", "اولويتها" -> "اولويه"
                    out.add(s[:-len(x) - 1] + "ه")
    return out


def _bank(s):
    return {_n(x) for x in s.split()}


HEAT = _bank("درجة درجات degree degrees temp temps thermal حر الحر حراري حرارية نار مولعة جهنم أشوب شوبة حرارة حراره حار حارة سخن سخنة ساخن ساخنة سخونة سخونه أحر أسخن مشوبة شوب lst hot heat hottest temperature hotter "
             "harara 7arara a7ar a7arr askhan as5an s5na skhna أبرد برودة بارد باردة أدفى دافي")
MAXW = _bank("أشوب a7ar a7arr a7ar askhan as5an a3la akthar أحر أسخن أعلى أكثر أكتر أشد أكبر hottest highest most warmest أدفى")
MINW = _bank("أبرد أقل أدنى أوطى أخف أصغر coolest coldest lowest least")
HOT_SUPER = _bank("a7ar a7arr askhan as5an أشوب أحر أسخن أبرد hottest coolest coldest warmest أدفى")
HPIW = _bank("أولوية أولويات الأولوية hpi priority مؤشر أولى")
WHYW = _bank("ليش لماذا ليه لويش علاش وليش سبب السبب أسباب why sabab leish lesh فسري فسر فسرلي فسريلي تفسير")
CELLW = _bank("خلية خلايا خليتين cell cells")
SPOTW = _bank("مكان موقع نقطة بقعة اماكن مواقع نقاط بقع مكانين موقعين spot spots location")
HIGHW = _bank("عالية عالي مرتفعة مرتفع حرجة high critical")
LANDW = _bank("غطاء تغطية أرضي نباتي cover vegetation")
IMAGEW = _bank("imagery satellite aerial picture pictures جوية صورة صور صورتها صورهم فضائية لقطة image images photo")
CITYW = _bank("كل كامل كلها مستوى عموم جميع مدينة المدينة عمان عمّان أنحاء whole city entire all amman")
_RAISE = re.compile(r"^(بت|بن|بي|ا|ن|ت|ي)?(زيد|زود|كبر|كثر|رفع|ضيف|ضف|وسع|ضاعف)(تي|نا|ت|وا|و|ي|لي)?(ها|هم|ه)?$")
_DECR_V = re.compile(r"^(بت|بن|بي|ا|ن|ت|ي)?(نقص|قلل|خفض|شيل|شال|شلنا|قطع|قلع|زيل|ازل)(تي|نا|ت|وا|و|ي|لي)?(ها|هم|ه)?$")
DECR = _bank("نقص نقصنا ننقص نقصت قلل قللنا نقلل بنقلل خفض خفضنا نخفض شلنا نشيل شيل قطع قطعنا نقطع ازالة أزلنا نزيل شلع "
             "reduce reducing remove removing cut decrease")
TRYW = _bank("جرب جربي جربلي نجرب طبق طبقي نطبق اعمل اعملي شغل شغلي نعمل try run")
SCNW = _bank("تجربة تجارب سيناريو سيناريوهات محاكاة experiment scenario")
QUANT = _bank("كم قديش أديش اديش نسبة عدد كمية مستوى تكلفة كلفة how much many")
LEVEL = {"qada_nahiya": _bank("قضاء قضا أقضية اقضيه ناحية نواحي sub-district subdistrict"),
         "liwa": _bank("لواء لوا ألوية الويه district districts liwa"),
         "municipality": _bank("بلدية بلديات municipality municipalities"),
         "neighbourhood": _bank("حي أحياء احيا ضاحية ضواحي neighbourhood neighborhood neighbourhoods neighborhoods")}
AREAW = _bank("منطقة مناطق area areas region zone")
CMPW = _bank("قارن قارني قارنلي قارنيلي مقارنة نقارن الفرق فرق مقابل compare comparison versus vs difference")
PROPW = _bank("مقترح مقترحة المقترح المقترحة اقتراح توصية موصى مطلوبة لازمة proposed recommended suggested")
ELIGW = _bank("مؤهل مؤهلة مؤهله أهلية قابلة تنفع بتنفع بينفع ينفع تصلح بتصلح بيصلح صالحة مناسبة ملائمة eligible eligibility suitable")
PCTW = _bank("نسبة نسبه بالمية بالمئة percent percentage fraction حصة share")
COOLW = _bank("تبريد تبرد بتبرد بيبرد ببرد يبرد نبرد بتنزل تنزل بينزل بتخف cooling cool")
STARTW = _bank("نبلش أبلش بنبلش نبدا نبدأ أبدأ بنبدا start begin")
PRIORITY_ACT = _bank("تدخل بالتدخل التدخل intervention intervene")
WHEREW = _bank("وين أين فين where weyn wen")
WHOW = _bank("مين من أي ايهما أيهما which شو")
LIVEW = _bank("هلأ هلا هسا هسه الآن حاليا حالياً حالي اليوم الليلة بكرا بكره بكرة مباشر لحظي now today tomorrow live current")
_OPENER = re.compile(r"^(?:طيب |طب |و)?(?:هسا|هسه|هلا|هلق|الان) (?:بدي|بدنا|حابب|حابه|خلينا|احكيلي|قولي|قلي|ورجيني|عطيني|اعطيني|ممكن)")
AIRW = _bank("جو الجو طقس الطقس هوا هواء weather air")
ACCIDENT = _bank("حادث حوادث حادثة تصادم دعس accident accidents crash")
OPENING = _bank("تفتح بتفتح بفتح يفتح بيفتح تسكر بتسكر بيسكر دوام دوامها opening hours")
HYP = _bank("لو اذا إذا ازا سيناريو سيناريوهات محاكاة if")
WANT = _bank("بدي بدنا بدها بده حابة حاب حابين نفترض افترض افترضي خلينا خلي ممكن want")
TREEW = _bank("تشجير شجر أشجار شجرة اشجار شجري شجرية trees tree greening canopy زراعة tashjeer shajar")
ROOFW = _bank("أسطح سطوح اسطح سقف أسقف roof roofs cool-roof cool-roofs")
PAVEW = _bank("رصف الرصف أرصفة رصيف اسفلت أسفلت زفتة pavement pavements paving asphalt")
REFLW = _bank("عاكس عاكسة عواكس فاتح فاتحة أبيض بيضا بيضاء reflective cool")
DEICTIC = _bank("هون هناك هنيك هونيك هنا here there")
THEM = _bank("منهم منهن فيهم فيهن بينهم بينهن بينهما بيناتهم الثنتين التنتين الاثنين الاتنين كلاهما them both")

_CITY = re.compile(r" (?:و|ب|ل|في |علي |عن )*(?:(?:كل|كامل|عموم|جميع) (?:ال)?(?:عمان|مدينه|منطقه الدراسه)|(?:مستوي|انحاء) (?:ال)?(?:مدينه|عمان)"
                   r"|(?:ال)?(?:مدينه|عمان) كلها|(?:ال)مدينه(?! (?:ال)?(?:رياضيه|طبيه|جامعيه|منوره))|whole city|entire city|all of amman|citywide) ")
_ORDER = re.compile(r"من (?:ال)?(اعلي|اكبر|اكثر|اكتر|اسخن|احر|اقل|ادني|ابرد|اصغر) (?:ل|الي |ل ?ال|لل)(?:ال)?(?:اعلي|اكبر|اكثر|اكتر|اسخن|احر|اقل|ادني|ابرد|اصغر)")
_THE_AREA = re.compile(r"(?:^| )و?(?:بال|بهال|هال|بهاي ال|هاي ال|جوا ال|جوات ال|داخل ال|ضمن ال|في ال)(?:منطقه|مساحه|دايره|دائره|مضلع)"
                       r"(?! (?:ال)?(?:شرق|غرب|شمال|جنوب|مدينه|عمان))(?: |$)")
_VERB = re.compile(r"^(بت|بن|بي|من|ا|ب|ن|ت|ي)?"
                   r"(زرع|زيد|زاد|زد|زود|ضيف|ضف|ضاف|طبق|شجر|خضر|دهن|غطي|حط|رفع|عمل|ركب)"
                   r"(تي|نا|ت|و|وا|ي|لي)?(ها|هم|ه)?$")
_PLANT = re.compile(r"^(بت|بن|بي|من|ا|ب|ن|ت|ي)?(زرع|شجر)(تي|نا|ت|و|وا|ي|لي)?(ها|هم|ه)?$")
_NOUNS = _bank("شجر شجري شجرية شجره الشجري الشجر عمل رفع خضر")   # same letters, not verbs
_EN_VERB = _bank("add plant increase apply raise adding planting increasing zid zidna zra3na")
_INSIDE = re.compile(r"^و?(جوات|جوا|داخل|ضمن|في|من|عند|ب|علي)(ها|هم|هن|ه)$")
_SAME_AREA = re.compile(r"(نفس|هاي|هذه|هذي|هال|بهاي|بهال) ?(ال)?(منطقه|مكان|حي|تحديد|مساحه)")
_DRAWN = re.compile(r"(منطقه|مساحه|مضلع|دايره|دائره|تحديد|الشكل|اللي|يلي) ?(اللي|يلي)? ?(انا )?"
                    r"(رسمت|حددت|اخترت|ظللت|علمت)")
_DIR = re.compile(r"(?:^| )(?:و|ب|في |ال|بال|لل)*(شمال|جنوب|شرق|غرب|وسط)(?:ي|يه)?"
                  r"(?: (?:مدينه|ال)?)? ?(?:ال)?(عمان|المدينه|العاصمه)(?: |$)")
_DIR_ADJ = re.compile(r"(?:مناطق|منطقه|احياء|جهه|اجزاء|الجزء) (?:ال)(شمال|جنوب|شرق|غرب)(?:ي|يه)(?: |$)")
_DIR_EN = re.compile(r"\b(north|south|east|west)(?:ern)? (?:of )?amman\b")

_WORDNUM = {_n(k): v for k, v in {
    "نقطتين": 2, "ثنتين": 2, "تنتين": 2, "ثلاث": 3, "تلات": 3, "ثلاثة": 3, "تلاتة": 3, "أربع": 4,
    "أربعة": 4, "خمس": 5, "خمسة": 5, "ست": 6, "ستة": 6, "سبع": 7, "سبعة": 7, "ثمن": 8, "ثمان": 8,
    "ثمانية": 8, "تمن": 8, "تسع": 9, "تسعة": 9, "عشر": 10, "عشرة": 10, "عشرين": 20, "ثلاثين": 30,
    "تلاتين": 30, "أربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "ثمانين": 80, "تسعين": 90,
    "مية": 100}.items()}
_POINT = re.compile(r"^(نقطه|نقاط|نقط|نقطتين|pp|points?|percentage)$")
_PCTTOK = re.compile(r"^(%|بالميه|بالمييه|بالمايه|بالمه|percent|في|الميه)$")
# a number may carry an attached "و", "ب" or "ل" ("بين 3 و6"), but "كم2" is a unit, not 2
_NUM = re.compile(r"(?:(?<![\w.])|(?<=\s[وبل])|(?<=^[وبل]))([-−–]?\s?\d+(?:[.,٫]\d+)?)"
                  r"(?!\d|(?!pp|km|m\b)[A-Za-z])")
_CIRCLES = re.compile(r"(?:^| )(?:ب|ل|في |عند |علي |حوالين )*(?:ال)?(دوار) (?:ال)?"
                      r"(اول|تاني|ثاني|تالت|ثالث|رابع|خامس|سادس|سابع|ثامن|تامن)")


def amounts(raw):
    """Numbers as WRITTEN: "2.5" stays 2.5 and "-5" stays -5.

    arabic_nlp.normalize() drops punctuation, so "2.5 نقطة" reached the parser as "2 5" and
    ran a different scenario than the one asked for. Amounts are read from the raw text.
    """
    t = str(raw or "").translate(anlp._AR_DIGITS).replace("٪", "%").replace("٫", ".")
    t = re.sub(r"ـ+(?=\s*[\d+\-−.])", " ", t)            # "بـ20 نقطة": the joining stroke is not a letter
    out = []
    for m in _NUM.finditer(t):
        s = m.group(1).replace("−", "-").replace("–", "-").replace(" ", "").replace(",", ".")
        before = t[:m.start()].rstrip()
        if s.startswith("-") and before and re.search(r"\d$", before):
            s = s[1:]                               # "3-6" is a range, not a negative
        try:
            v = float(s)
        except ValueError:
            continue
        if re.search(r"(ناقص|سالب|minus)$", _n(before)):
            v = -abs(v)
        after = _n(t[m.end():])[:24]
        nxt = after.split()
        if nxt and nxt[0] in ("ونص", "ونصف") and v.is_integer():      # "3 ونص"
            v, nxt = v + 0.5, nxt[1:]
        glued = t[m.end():m.end() + 2]
        out.append({"value": v,
                    "points": bool(nxt and _POINT.match(nxt[0])) or glued.lower() == "pp",
                    "percent": (glued.strip().startswith("%")
                                or bool(nxt and _PCTTOK.match(nxt[0]))),
                    "is_cell_id": abs(v) >= 1000 and float(v).is_integer(),
                    "is_length": bool(nxt and re.match(r"^(متر|م|كم|كيلو|km|m)$", nxt[0]))})
    if not out:
        ws = _n(t).split()
        for i, w in enumerate(ws):
            v = _WORDNUM.get(w)
            if v is None:
                continue
            nx = ws[i + 1] if i + 1 < len(ws) else ""
            if nx in ("ونص", "ونصف"):
                v, nx = v + 0.5, (ws[i + 2] if i + 2 < len(ws) else "")
            if w == "نقطتين" or _POINT.match(nx) or _PCTTOK.match(nx):
                out.append({"value": float(v), "points": w == "نقطتين" or bool(_POINT.match(nx)),
                            "percent": bool(_PCTTOK.match(nx)), "is_cell_id": False,
                            "is_length": False})
    return out


class Frame(object):
    """Everything recognised in one message. Attributes are plain values, never answers."""

    def __init__(self, text):
        self.raw = text or ""
        self.tn = _n(self.raw)
        self.words = self.tn.split()
        self.stems = [stems(w) for w in self.words]
        self.all = set().union(*self.stems) if self.stems else set()
        h = self.has
        # ---- intervention -----------------------------------------------------------------
        vs = [[s for s in st if s not in _NOUNS] if not (st & _NOUNS) else [] for st in self.stems]
        verb = any(_VERB.match(s) for st in vs for s in st) or h(_EN_VERB)
        plant = any(_PLANT.match(s) for st in vs for s in st) or \
            bool(self.all & _bank("plant planting zra3na"))
        self.type = None
        if h(ROOFW):
            self.type = "cool-roofs"
        elif h(PAVEW) and (h(REFLW) or h(HYP) or verb):
            self.type = "pavement"
        elif h(TREEW) or plant or "غطاء شجري" in self.tn or "الغطاء الشجري" in self.tn:
            self.type = "trees"
        self.hypothetical = h(HYP) or "شو بصير" in self.tn or "شو بيصير" in self.tn \
            or "what if" in self.tn
        self.verb = verb or plant
        self.proposed = h(PROPW)
        self.cooling = h(COOLW)
        am = [a for a in amounts(self.raw) if not a["is_cell_id"] and not a["is_length"]]
        self.cell_id = next((int(a["value"]) for a in amounts(self.raw) if a["is_cell_id"]), None)
        stated = [a for a in am if a["points"]]
        if len(stated) == 1 and len(am) > 1 and any(a["percent"] and not a["points"] for a in am):
            am = stated                             # "من 1% إلى 4%، يعني 3 نقاط": the points are the amount
        if any(a["points"] for a in am) and not any(a["percent"] for a in am):
            for a in am:                            # "بين 3 و6 نقاط": the unit covers both
                a["points"] = True
        self.amounts = am
        self.amount = am[0] if am else None
        # "كبّروا التشجير 4%": an order (verb + intervention + amount), whichever verb was used.
        # A percent sign without "points" is still ambiguous and is asked about later.
        ordered = bool(self.type and self.amount and any(_RAISE.match(s) for st in self.stems for s in st))
        self.verb = self.verb or ordered
        self.scenario = bool(
            self.type and not self.proposed and (
                self.hypothetical or (self.verb and not h(ELIGW)) or self.cooling
                or (h(WANT) and (self.amount or h(COOLW)))
                # "تشجير 6 نقاط مئوية بماركا": an intervention with an amount in points IS a scenario
                or (self.amount and self.amount["points"] and not h(CMPW) and not h(WHYW))))
        self.decrease = self._decrease()
        # a bare verb + amount with no intervention named ("لو زدنا 3 نقاط بماركا")
        self.scenario_untyped = bool(not self.type and self.amount and self.amount["points"]
                                     and (self.hypothetical or self.verb or h(TRYW)))
        self.scenario_bare = bool(not self.type and not self.amount and h(SCNW) and h(TRYW))
        # ---- what about it ----------------------------------------------------------------
        self.why = h(WHYW)
        self.heat = h(HEAT) or h(HOT_SUPER)
        self.hpi = h(HPIW)
        self.eligible = h(ELIGW)
        self.pct = h(PCTW) or "%" in self.tn
        # shares: what is divided by what must be in the words, not guessed
        self.share = bool(self.hpi and h(HIGHW) and (self.pct or h(QUANT) or "المساحه" in self.all))
        self.tree_share = bool(self.type == "trees" and not self.scenario and not self.decrease and not self.proposed
                               and not self.eligible and not self.amount and (self.pct or h(QUANT) or h(LANDW)))
        self.image = h(IMAGEW)
        self.landcover = h(LANDW)
        self.city = bool(_CITY.search(" " + self.tn + " "))
        self.compare = h(CMPW)
        self.where = h(WHEREW)
        self.start = h(STARTW) or (bool(self.all & _bank("أولى")) and
                                   (h(PRIORITY_ACT) or self.type is not None)) or \
            ("اولويه" in self.all and h(PRIORITY_ACT) and h(_bank("مين أي وين")))
        # ---- superlatives ------------------------------------------------------------------
        self.sup = "min" if h(MINW) else ("max" if h(MAXW) else None)
        o = _ORDER.search(self.tn)                      # "من الأعلى للأقل" is an order, not a minimum
        if o:
            self.sup = "max" if o.group(1) in ("اعلي", "اكبر", "اكثر", "اكتر", "اسخن", "احر") else "min"
        self.hot_super = h(HOT_SUPER)
        self.cells = h(CELLW)
        self.spots = h(SPOTW) and not (self.amount and self.amount["points"])
        self.level = next((k for k in ("qada_nahiya", "municipality", "neighbourhood", "liwa")
                           if h(LEVEL[k])), None)
        self.area_word = h(AREAW)
        # ---- scope -------------------------------------------------------------------------
        m = _DIR.search(" " + self.tn + " ") or _DIR_ADJ.search(" " + self.tn + " ")
        e = _DIR_EN.search(self.tn)
        self.direction = (m.group(1) if m else
                          {"north": "شمال", "south": "جنوب", "east": "شرق", "west": "غرب"}[e.group(1)]
                          if e else None)
        self.drawn = bool(_DRAWN.search(self.tn))
        self.inside = (any(_INSIDE.match(w) for w in self.words) or h(DEICTIC)
                       or bool(_SAME_AREA.search(self.tn)) or bool(_THE_AREA.search(self.tn)) or self.drawn)
        self.them = h(THEM)
        c = _CIRCLES.search(" " + self.tn + " ")
        self.circle = ("الدوار ال" + c.group(2)) if c else None
        # ---- subjects with no data ----------------------------------------------------------
        # "هسا بدي أعرف...": here "now" opens the sentence, it does not ask about this moment
        self.live = h(LIVEW) and not (_OPENER.match(self.tn) and not self.all & _bank("اليوم الليلة بكرا مباشر لحظي live current"))
        self.air = h(AIRW)
        self.accident = h(ACCIDENT)
        self.opening = h(OPENING)

    def has(self, bank):
        return bool(self.all & bank)

    def _decrease(self):
        """"لو نقصنا التشجير": the word right before the intervention lowers it. "نخفض الحرارة
        بالتشجير" lowers the temperature, which is another request."""
        kinds = TREEW | ROOFW | PAVEW | REFLW | LANDW
        low = [bool(st & DECR or any(_DECR_V.match(s) for s in st)) for st in self.stems]
        for i, st in enumerate(self.stems):
            if low[i]:
                for s2 in self.stems[i + 1:i + 4]:
                    if s2 & (HEAT | COOLW):
                        break
                    if s2 & kinds:
                        return True
        return bool(self.amount and self.amount["points"] and any(low) and not self.all & HEAT)

    def to_dict(self):
        return {k: v for k, v in self.__dict__.items() if k not in ("stems", "all", "words")}


def collapse_elongation(text):
    """"صويلحح" -> "صويلح": a repeated final letter is lengthening, not another word."""
    return re.sub(r"([؀-ۿ])\1+(?=\W|$)", r"\1", text or "")


def edit1(a, b):
    """True when a and b differ by exactly one insertion, deletion, change or swap."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return s[i:] == l[i + 1:]
