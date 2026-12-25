# -*- coding: utf-8 -*-
"""The intent-classification seam.

Everything that routes a question goes through `classify()` instead of calling the rule
engine directly. Today the only backend is the deterministic rule engine in arabic_nlp;
a fine-tuned transformer (e.g. MARBERTv2) can be registered later with `register_backend()`
and the router, the conversation layer and the formatter stay unchanged.

Contract a model backend must satisfy
------------------------------------
    backend(text: str, rule_parse: ParsedQuery) -> ParsedQuery

* It receives the text AND the rule engine's own ParsedQuery, already slot-filled.
* It may override `.intent` and set `.intent_confidence`, `.intent_source`, `.alternatives`.
* Slots (cell_id, n, scenario_params, …) stay deterministic unless the backend fills them:
  entity extraction is not guessed from a classifier score.
* Below MIN_CONFIDENCE the rule engine's intent is kept, so a weak model never silently
  overrides a confident rule match. The chosen intent must be one of arabic_nlp.INTENTS.

This keeps the honesty guarantees of the project: a model may change WHICH supported
question we think was asked, never the numbers, and never whether we have the data.
"""
import arabic_nlp as anlp

MIN_CONFIDENCE = 0.60

_BACKEND = {"fn": None, "name": "rules", "version": None}


def register_backend(fn, name, version=None, min_confidence=None):
    """Install a model backend (e.g. MARBERTv2). Pass fn=None to go back to rules only."""
    global MIN_CONFIDENCE
    _BACKEND["fn"] = fn
    _BACKEND["name"] = name if fn is not None else "rules"
    _BACKEND["version"] = version
    if min_confidence is not None:
        MIN_CONFIDENCE = float(min_confidence)
    return status()


def status():
    return {"backend": _BACKEND["name"], "version": _BACKEND["version"],
            "min_confidence": MIN_CONFIDENCE, "intents": list(anlp.INTENTS)}


def classify(text):
    """Text -> ParsedQuery (intent + slots + classifier metadata)."""
    parsed = anlp.parse(text)              # rules: intent + deterministic slot filling
    parsed.intent_source = "rules"
    parsed.intent_confidence = 1.0
    fn = _BACKEND["fn"]
    if fn is None:
        return parsed
    try:
        out = fn(text, parsed)
    except Exception as e:                 # a broken model must never take the assistant down
        parsed.notes = list(parsed.notes or []) + [f"intent backend failed: {type(e).__name__}"]
        return parsed
    if out is None:
        return parsed
    if out.intent not in anlp.INTENTS:     # unknown label -> keep the rule decision
        parsed.notes = list(parsed.notes or []) + [f"backend returned unknown intent {out.intent!r}"]
        return parsed
    if float(getattr(out, "intent_confidence", 0.0)) < MIN_CONFIDENCE:
        parsed.notes = list(parsed.notes or []) + [
            f"backend intent {out.intent!r} below confidence floor; kept the rule intent"]
        return parsed
    out.intent_source = _BACKEND["name"]
    return out
