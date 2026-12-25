# -*- coding: utf-8 -*-
"""Phase 10 - Arabic contextual references ("ورجيني صورهم", "قارن بينهم", "شو صار بعد التدخل؟").

Rule-based, like the rest of the NLP layer. It resolves a referring expression against
what THIS session was actually shown (session_store), and refuses when there is nothing
to refer to. It never invents a cell, a place or a scenario parameter: an unresolvable
pronoun becomes a clarification request naming what is missing.
"""
import re

import arabic_nlp as anlp

# ---- referring expressions -------------------------------------------------
# plural "them": attached pronoun هم/هن, standalone, or after a preposition
# Only expressions that actually REFER are listed. Bare prepositional pronouns ("فيها",
# "لهم", "عنها") were removed on purpose: they occur inside ordinary sentences
# ("شو الخلايا اللي لازم نبلش فيها؟") and would turn a complete question into a false
# back-reference. A referring expression here is a pronoun carried by a noun or a verb.
PLURAL_REF = [
    "صورهم", "صورهن", "صورتهم", "حرارتهم", "حرارتهن", "درجه حرارتهم", "اولويتهم", "اولويتهن",
    "بينهم", "بينهن", "اعرضهم", "عرضهم", "وريهم", "وريني صورهم", "ورجيهم", "ورجيني صورهم",
    "كلهم", "جميعهم", "هدول", "هذول", "هؤلاء", "اياهم", "مقارنتهم",
    "نفس الخلايا", "الخلايا السابقه", "الخلايا هاي", "هاي الخلايا",
    "وصفهم", "غطاءهم", "غطائهم", "تصنيفهم",
    # colloquial Jordanian "for them / of them": "صورة الهم؟", "الحرارة تبعهم"
    "الهم", "الهن", "إلهم", "إلهن", "تبعهم", "تبعهن", "تبعتهم", "حقهم", "عندهم",
]
# singular "it/that one"
SINGULAR_REF = [
    "نفس الخليه", "هاي الخليه", "هالخليه", "الخليه السابقه", "الخليه هاي", "اياها",
    "صورتها", "حرارتها", "اولويتها", "وصفها", "غطاءها", "غطائها", "تصنيفها",
    # Phase 11C: a location answered in the masculine ("أحر مكان" -> "ورجيني صورته"),
    # and the place adverbs people actually use for "there".
    "صورته", "حرارته", "اولويته", "وصفه", "غطاءه", "غطائه", "تصنيفه", "اياه",
    "نفس المكان", "هاد المكان", "هالمكان", "المكان هاد", "نفس الموقع", "هالموقع",
    "هناك", "هنيك", "هونيك", "بهداك المكان",
]
# "what happened after the intervention" - refers to the last executed scenario
SCENARIO_REF = [
    "بعد التدخل", "بعد السيناريو", "بعد التشجير", "بعد الزياده", "شو صار بعد", "نتيجه السيناريو",
    "نتيجه التدخل", "السيناريو السابق", "نفس السيناريو", "بعدها", "بعد ما زدنا", "بعد ما رفعنا",
]
# explicit "start over"
RESET_REF = [
    "ابدا من جديد", "ابدي من جديد", "انسى", "انسي", "نسيت", "محادثه جديده", "من الاول",
    "صفر", "امسح", "امسحي", "امسحها", "امسحيها", "امسحلي", "reset", "ابدا جديد", "خلينا نبدا من جديد",
    # Phase 12B. "ابدأي من جديد" normalizes to "ابداي من جديد", which no entry
    # matched, so the commonest way to say it was answered as an off-topic question
    # instead of clearing the session. Found by asking, not by reading the bank.
    "ابداي من جديد", "ابداي جديد", "نبلش من جديد", "خلينا نبلش من جديد",
    "من جديد", "محادثه جديد", "start over", "start again", "clear context",
]
# A bare confirmation / refusal answering an offer the assistant made on the previous turn
# ("بتحبي أعطيكي أعلى الخلايا بدل المناطق؟" -> "اعطيني" / "اه" / "تمام" / "يلا").
# These are matched ONLY when the whole message is made of them (see is_confirmation), so an
# ordinary question that happens to contain "تمام" is never swallowed.
CONFIRM_WORDS = [
    "اعطيني", "اعطني", "عطيني", "عطني", "اعطيها", "هات", "هاتهم", "هاتها", "وريني", "ورجيني",
    "اه", "ايه", "ايوه", "ايوا", "اي", "نعم", "اكيد", "طبعا", "تمام", "يلا", "يالla",
    "اوك", "اوكي", "ok", "okay", "yes", "ماشي", "زبط", "منيح", "كويس", "بدي", "بديها", "بديهم",
    "كمل", "كملي", "اكمل", "اكملي", "موافق", "موافقه", "عنجد", "عال", "ريت", "ياريت",
]
DECLINE_WORDS = ["لا", "لأ", "لاء", "no", "مش هيك", "بلاش", "ما بدي", "مابدي", "خلص", "لا شكرا"]
# words that may ride along with a confirmation without changing it
CONFIRM_FILLER = ["يا", "لو", "سمحت", "بليز", "please", "شكرا", "من", "فضلك", "ايا", "هي", "هو"]

# follow-up markers ("طيب", "وكمان", "و بعدين")
FOLLOWUP_MARK = ["طيب", "وكمان", "كمان", "وبعدين", "بعدين", "وشو عن", "شو عن", "واذا", "ولو"]

# The shared banks in arabic_nlp carry the base words; a follow-up attaches a pronoun
# ("أولويتهم", "صورهن"), so the aspect matcher adds those attached forms here only.
_EXTRA = {
    "image": ["صورهم", "صورهن", "صورتهم", "صورتها", "صورته"],
    "heat": ["حرارتهم", "حرارتهن", "حرارتها", "حرارته", "سخونتهم"],
    "hpi": ["اولويتهم", "اولويتهن", "اولويتها", "اولويته", "اولويات", "الاولويات"],
    "landcover": ["غطاءهم", "غطائهم", "غطاءها", "غطائها", "تصنيفهم", "وصفهم", "وصفها"],
    "map": [],
    "compare": ["مقارنتهم", "بينهم", "بينهن", "بينهما"],
}
_EXTRA = {k: [anlp.normalize(w) for w in v] for k, v in _EXTRA.items()}
_ASPECT_KW = {
    "image": anlp.KW["image"] + _EXTRA["image"],
    "heat": anlp.KW["heat"] + _EXTRA["heat"],
    "hpi": anlp.KW["hpi"] + _EXTRA["hpi"],
    "landcover": anlp.KW["landcover"] + anlp.KW["describe"] + _EXTRA["landcover"],
    "map": anlp.KW["map"],
    "compare": anlp.KW["compare"] + _EXTRA["compare"],
}

# NOTE: in Arabic text a conjunction "و" sits directly against the number ("و71198"),
# and "و" is a word character, so \b would not match there. Use digit lookarounds.
# same rule as the keyword banks in arabic_nlp: normalize the reference banks so an entry
# written naturally ("هؤلاء", "ابدأ من جديد") is reachable after the input is normalized
PLURAL_REF = sorted({anlp.normalize(w) for w in PLURAL_REF})
SINGULAR_REF = sorted({anlp.normalize(w) for w in SINGULAR_REF})
SCENARIO_REF = sorted({anlp.normalize(w) for w in SCENARIO_REF})
RESET_REF = sorted({anlp.normalize(w) for w in RESET_REF})
FOLLOWUP_MARK = sorted({anlp.normalize(w) for w in FOLLOWUP_MARK})
CONFIRM_WORDS = sorted({anlp.normalize(w) for w in CONFIRM_WORDS if anlp.normalize(w)})
DECLINE_WORDS = sorted({anlp.normalize(w) for w in DECLINE_WORDS if anlp.normalize(w)})
CONFIRM_FILLER = sorted({anlp.normalize(w) for w in CONFIRM_FILLER if anlp.normalize(w)})

_PUNCT_RE = re.compile(r"[^\w\u0600-\u06FF]+", re.UNICODE)


def is_confirmation(text):
    """"yes" / "no" / None.

    True only when the message is NOTHING BUT agreement (or refusal): every token belongs to
    the bank, and the message carries no cell id and no content word. That is what makes it
    safe to resolve against a pending offer - a real question is never treated as a "yes".
    """
    tn = anlp.normalize(text or "")
    if not tn or _CELL_ID_RE.search(tn):
        return None
    toks = [t for t in _PUNCT_RE.split(tn) if t]
    if not toks or len(toks) > 4:
        return None
    yes = no = False
    for t in toks:
        if t in CONFIRM_WORDS:
            yes = True
        elif t in DECLINE_WORDS:
            no = True
        elif t in CONFIRM_FILLER:
            continue
        else:
            return None                      # a content word: this is a question, not an answer
    if no:
        return "no"
    return "yes" if yes else None

_CELL_ID_RE = re.compile(r"(?<!\d)(\d{4,9})(?!\d)")


def _has(tn, words):
    return any(w in tn for w in words)


_RESET_RE = re.compile(r"(?:^| )و?(?:%s)(?= |$)" % "|".join(sorted(map(re.escape, RESET_REF), key=len, reverse=True)))


def wants_reset(tn):
    """Phase 13: only a message that asks for nothing else. The words used to count anywhere, so
    "ليش صفر؟" after a scenario, or "انسى صويلح، شو حرارة ماركا؟", wiped the conversation."""
    if not _RESET_RE.search(tn):
        return False
    import query_frame as QF
    f = QF.Frame(tn)
    return not (f.why or f.heat or f.hpi or f.share or f.tree_share or f.image or f.landcover or f.type
                or f.compare or f.sup or f.cell_id or f.amounts or f.all & QF.WHEREW)


def explicit_cells(tn, limit=24):
    """Every cell id the user typed in THIS message, in order, de-duplicated.
    Only 4+ digit numbers count, so "3 نقاط" or "أعلى 5 خلايا" are never read as ids."""
    out = []
    for m in _CELL_ID_RE.finditer(tn):
        v = int(m.group(1))
        if v not in out:
            out.append(v)
    return out[:limit]


def aspects(tn):
    """Which things the user is asking for in this one message (may be several)."""
    # "الأولوية الحرارية" is the HPI's own name: its adjective must not add a heat aspect
    tn_metric = anlp.strip_compound_terms(tn)
    found = []
    for name, words in _ASPECT_KW.items():
        if _has(tn_metric if name in ("heat", "hpi") else tn, words):
            found.append(name)
    # "وريني صورهم" has no landcover word but an image word; a description is only
    # added when the user actually asked for one.
    return found


def reference(tn):
    """What kind of back-reference, if any, this message makes."""
    if _has(tn, SCENARIO_REF):
        return "scenario"
    if _has(tn, PLURAL_REF):
        return "plural"
    if _has(tn, SINGULAR_REF):
        return "singular"
    return None


def resolve(text, state):
    """Resolve a possibly-referential Arabic message against this session's memory.

    Returns:
      {"reset": True}                                        -> start over
      {"kind": None}                                         -> no back-reference; parse normally
      {"kind": "cells", "cells": [...], "origin":..., "label_ar":...}
      {"kind": "scenario", "scenario": {...}}
      {"kind": "ambiguous", "missing": "...", "ask_ar": "..."} -> must ask, never guess
    """
    tn = anlp.normalize(text)
    if wants_reset(tn):
        return {"reset": True, "kind": "reset"}

    # Phase 12. A back-reference word is only a back-reference when there is nothing in
    # THIS message to refer to. "شو أوضاع الحرارة هنيك بصويلح؟" names صويلح outright, so
    # "هنيك" is just how the sentence is phrased - treating it as a dangling reference
    # made the assistant ask which place was meant while the place was sitting in the
    # same sentence. A named place in the message wins over a reference word.
    try:
        import config as _cfg
        if getattr(_cfg, "GEO_ENABLED", False):
            import geo_service as _GS
            if _GS.find_distinct(text):
                return {"kind": None}
    except Exception:
        pass

    ref = reference(tn)
    said = explicit_cells(tn)

    # A scenario back-reference wins even when a cell id is present: "شو صار بالخلية X بعد
    # التدخل؟" asks for that cell's SCENARIO result, not its observed temperature. The cell
    # ids in the message only narrow it down.
    if ref == "scenario":
        sc = state.get("scenario")
        if not sc:
            return {"kind": "ambiguous", "missing": "scenario",
                    "ask_ar": ("ما شغّلنا سيناريو بهالمحادثة لحد هلق، فما بعرف شو «التدخّل» اللي "
                               "بتقصده. حدّدلي التدخّل ومستواه، مثلاً: «لو زدنا التشجير 3 نقاط مئوية».")}
        return {"kind": "scenario", "scenario": sc, "cells_in_message": said,
                "cells": state.get("cells") or [], "origin": state.get("cells_origin")}

    # Otherwise the user naming cells in this message wins over any pronoun.
    if said:
        return {"kind": "cells", "cells": said, "origin": "explicit",
                "label_ar": "الخلايا اللي سألت عنها", "explicit": True}

    if ref is None:
        return {"kind": None}

    cells = state.get("cells") or []
    if not cells:
        pair = state.get("geo_compare_keys") or []
        if ref == "singular" and len(pair) == 2:           # two places were just compared: "her" is one of them
            import geo_service as _G
            a, b = (_G.by_key(k) or {} for k in pair)
            if a.get("name_ar") and b.get("name_ar"):
                return {"kind": "ambiguous", "missing": "which_place",
                        "ask_ar": "أي وحدة بتقصد: «%s» ولا «%s»؟" % (a["name_ar"], b["name_ar"])}
        what = "الخلايا أو الأماكن اللي بتقصدها" if ref == "plural" else "المكان اللي بتقصده"
        return {"kind": "ambiguous", "missing": "cells",
                "ask_ar": (f"شو {what}؟ ما عندي بهالمحادثة نتيجة سابقة أرجعلها. "
                           "اكتبلي اسم المكان أو رقم الخلية، أو ارسم المنطقة على الخريطة.")}

    if ref == "singular":
        if len(cells) > 1:
            return {"kind": "ambiguous", "missing": "which_cell",
                    "ask_ar": ("قصدك أي خلية بالضبط؟ آخر نتيجة كانت لأكثر من خلية "
                               f"({', '.join(str(c) for c in cells[:5])}"
                               f"{'…' if len(cells) > 5 else ''}). اكتبلي رقم الخلية.")}
        return {"kind": "cells", "cells": cells[:1], "origin": state.get("cells_origin"),
                "label_ar": state.get("cells_label_ar") or "الخلية السابقة", "from_context": True}

    return {"kind": "cells", "cells": cells, "origin": state.get("cells_origin"),
            "label_ar": state.get("cells_label_ar") or "الخلايا السابقة", "from_context": True}
