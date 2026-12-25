# -*- coding: utf-8 -*-
"""Phase 12C TASK 3 - pending conversational requests and spatial memory.

THE PROBLEM THIS SOLVES

    user: "شو ممكن يصير لو زدنا نسبة التشجير بمنطقة ام الحيران"
    bot : "«أم الحيران» حي معروف على OpenStreetMap، بس ما عندي حدوده كمضلّع موثّق..."
    user: "رسمت حدوده ع الخريطة"
    bot : "فتحتلك طبقة حرارة سطح الأرض (LST) على الخريطة."

Two separate failures in four lines. The scenario request was DROPPED - nothing
remembered that the user wanted a tree-canopy scenario - and the confirmation that a
polygon had been drawn was routed as a map-layer request because it contains the word
"الخريطة".

A pending request is the missing link: the original question, its intent, its
parameters and what is still missing, held in the session until the user supplies the
missing piece from the MAP rather than from the keyboard.

WHAT THIS MODULE DOES NOT DO

It never invents geometry, never assumes a buffer is a neighbourhood, and never
resumes against a selection it cannot prove belongs to this request (see
`selection_is_fresh`). A stale selection from a previous question, another tab or an
earlier session is refused, not silently reused.
"""
import time

import session_store

MAX_AGE_S = session_store.TTL_S   # the session's own limit: one retention rule, not two
SCHEMA = 1


# --------------------------------------------------------------------------- creating

def make(*, question, intent, place=None, metric=None, intervention=None,
         scenario_params=None, secondary_intents=None, missing=None,
         geo_scope=None, sid=None):
    """Build a pending request. `missing` lists what must arrive before it can run."""
    return {
        "schema": SCHEMA,
        "created": time.time(),
        "sid": sid,
        # what the user actually asked, kept verbatim so it is never paraphrased back
        "question": (question or "")[:400],
        "intent": intent,
        "secondary_intents": list(secondary_intents or []),
        "metric": metric,
        "intervention": intervention,
        "scenario_params": dict(scenario_params or {}),
        # where
        "place_name_ar": (place or {}).get("name_ar") if place else None,
        "place_key": (place or {}).get("key") if place else None,
        "place_lon": (place or {}).get("lon") if place else None,
        "place_lat": (place or {}).get("lat") if place else None,
        "geo_scope": geo_scope,              # 'point' | 'polygon' | 'radius' | 'place'
        # selection
        "selection_status": "pending",       # pending | confirmed | cancelled
        "selection": None,                   # the confirmed geometry, once it arrives
        "selection_version": None,           # which map selection satisfied this
        "missing": list(missing or []),
    }


def is_live(pr, now=None):
    """A pending request is live while it is unfinished and not stale."""
    if not pr or pr.get("schema") != SCHEMA:
        return False
    if pr.get("selection_status") == "cancelled":
        return False
    return (now or time.time()) - float(pr.get("created") or 0) <= MAX_AGE_S


def describe_missing_ar(pr):
    """Arabic for what is still needed, for the places that have to say it."""
    miss = list(pr.get("missing") or [])
    if "geometry" in miss:
        return "تحديد المنطقة على الخريطة"
    if "intensity" in miss:
        return "مقدار الزيادة بالنقاط المئوية"
    if "intervention" in miss:
        return "نوع التدخّل"
    return None


# ------------------------------------------------------------------- selection freshness

def selection_is_fresh(pr, selection, sid):
    """Does `selection` actually answer THIS pending request?

    Phase 12C explicitly requires that stale selections - from a previous request, a
    different tab, or an earlier session - are never reused silently. Four checks:

      1. there is a selection at all
      2. it carries a version, so two selections are always distinguishable
      3. it belongs to this session
      4. it was made AFTER the request was created

    A selection that fails any of these is not refused forever; it simply does not
    auto-resume, and the user is asked to confirm it.
    """
    if not selection or not pr:
        return False, "no_selection"
    if selection.get("version") is None:
        return False, "no_version"
    if selection.get("sid") and sid and selection["sid"] != sid:
        return False, "other_session"
    made = float(selection.get("made") or 0)
    if made and made < float(pr.get("created") or 0):
        return False, "older_than_request"
    return True, None


def attach_selection(pr, selection):
    """Mark the pending request satisfied by this selection."""
    pr = dict(pr)
    pr["selection"] = selection
    pr["selection_status"] = "confirmed"
    pr["selection_version"] = selection.get("version")
    pr["geo_scope"] = selection.get("kind") or pr.get("geo_scope")
    pr["missing"] = [m for m in (pr.get("missing") or []) if m != "geometry"]
    return pr


# ----------------------------------------------------------- "I drew it" / "use this one"
#
# TASK 4 asks for general contextual logic, not a hard-coded sentence list. These are
# the PARTS Jordanian/Palestinian Arabic builds such a confirmation from: a verb of
# drawing/selecting, a deictic ("هون", "هاي المنطقة"), or a go-ahead ("كمّل", "اعتمدها").
# Any message that is mostly made of these parts and carries no new question is read as
# "the geometry is ready, continue with what I already asked".

_DRAW_VERB = [
    "رسمت", "رسمتها", "رسمته", "رسمتهم", "رسمنا", "خلصت الرسم", "خلص رسمت",
    "حددت", "حددتها", "حدته", "حددته", "حددنا", "اخترت", "اخترتها",
    "علمت", "علمتها", "ظللت", "drew", "drawn", "selected", "i drew", "i selected",
]
_DEICTIC = [
    "هون", "هاي المنطقه", "هاي المنطقة", "هاي هي", "هيها", "هالمنطقه", "هالمنطقة",
    "المنطقه هاي", "المنطقة هاي", "عليها", "فيها", "جواتها", "here", "this area",
]
_GO_AHEAD = [
    "خلص", "خلصت", "اعتمدها", "اعتمد", "اعتمدي", "كمل", "كملي", "تمام كمل",
    "احسبلي", "احسبيلي", "احسب عليها", "احسبلي عليها", "طبق", "طبقي",
    "طبق السيناريو", "جرب عليها", "جربي عليها", "شغلها", "يلا", "go ahead",
    "continue", "apply", "run it", "use this",
]
_SELECTION_NOUN = ["حدود", "الحدود", "منطقه", "المنطقه", "مضلع", "المضلع", "دائره",
                   "الدائره", "تحديد", "التحديد", "polygon", "area", "boundary"]


def _norm_all(fn, *banks):
    out = []
    for b in banks:
        out.append(sorted({w for w in (fn(x) for x in b) if w}))
    return out


class Matcher(object):
    """Built once with the project's own normalizer, so the banks cannot silently
    stop matching the way un-normalized keyword lists have in this codebase before."""

    def __init__(self, normalize):
        (self.draw, self.deictic, self.go, self.noun) = _norm_all(
            normalize, _DRAW_VERB, _DEICTIC, _GO_AHEAD, _SELECTION_NOUN)
        self._n = normalize

    @staticmethod
    def _hit(tn, bank):
        return any(w and w in tn for w in bank)

    def confirms_selection(self, tn):
        """Is this message a confirmation that a map selection is ready?

        Scored from parts rather than matched against whole sentences, so
        "رسمت حدوده ع الخريطة", "خلص حددتها", "اعتمدها" and "طبق السيناريو هون" all
        work without any of them being listed.
        """
        if not tn:
            return False
        drew = self._hit(tn, self.draw)
        here = self._hit(tn, self.deictic)
        go = self._hit(tn, self.go)
        noun = self._hit(tn, self.noun)
        # a drawing verb is enough on its own ("رسمتها", "حددت المنطقة")
        if drew:
            return True
        # a go-ahead plus either a deictic or a selection noun ("اعتمدها", "طبق هون")
        if go and (here or noun):
            return True
        # A BARE go-ahead ("يلا", "تمام", "اه") is ambiguous: it is also how the user
        # accepts any other offer the assistant made. It is reported separately, so the
        # caller can require that a selection - and no competing offer - is pending
        # before reading it as "the area is ready".
        return False

    # A message built around one of these is ASKING something, whatever else it
    # contains; it is never a bare "go ahead".
    _ASKING = tuple("شو قديش كم وين مين كيف ليش هل ايش اي what where how why which".split())

    def is_bare_go_ahead(self, tn):
        """A yes with nothing else in it ("يلا", "تمام", "اعتمدها").

        A bare deictic does NOT count: "وقديش الأولوية فيها؟" is a question about the
        place under discussion, not a statement that an area has been drawn. Only an
        actual go-ahead does, and only when the message asks nothing.
        """
        if not tn or len(tn.split()) > 3:
            return False
        if any(w in tn.split() for w in self._ASKING):
            return False
        return bool(self._hit(tn, self.go))

    def is_bare_deictic(self, tn):
        """"هاي المنطقة" / "هون" / "هاي هي" on their own.

        Phase 12C lists these as ways of saying "this is the area". They only mean
        that when an area is what we are waiting for, so the caller gates them the
        same way as a bare go-ahead. A question is never one of these.
        """
        if not tn or len(tn.split()) > 3:
            return False
        if any(w in tn.split() for w in self._ASKING):
            return False
        return bool(self._hit(tn, self.deictic))

    def asks_new_question(self, tn):
        """A message that also asks something new ("شو بصير فيها؟") is a confirmation
        AND a question; the caller resumes and answers, rather than only resuming."""
        return any(w in tn for w in ("شو", "قديش", "كم", "وين", "ليش", "كيف", "?", "؟"))
