# -*- coding: utf-8 -*-
"""Phase 13 - where an external Arabic dialect model connects to the assistant.

The model says what was asked. It never answers. Three parts, matching the annotation guide:

  A  primary intent      one label from the dialect team's own taxonomy (19 labels, v1.1.0)
  B  geographic detail   operation / metric / level, needed for questions the 19 labels cannot
                         tell apart ("average" against "which district is highest")
  C  dialogue act        new question, follow-up, area drawn, value supplied, yes / no, reset

Modes (URBANSENSE_NLP_MODE):
  off      default. The model is not called.
  shadow   the model is called and its label is compared with what the assistant did. The answer
           the user sees does not change. Meant for measuring a model on real use.
  assist   when the assistant's own rules could not read the message, and only then, the model's
           reading is turned into a plain question and sent through the same rules, the same data
           and the same refusals as any typed question.

What the model can never do:
  * supply a number, a cell or a place that is not written in the message or already in the
    conversation - every entity is read back from the message by its character offsets;
  * supply a measurement, a unit, a boundary or a scenario result;
  * turn a refusal into an answer - a refused subject stays refused;
  * stop the assistant - any error, delay or unknown label leaves the rule answer in place.
"""
import hashlib
import json
import os
import threading
import time
import urllib.request
from urllib.parse import urlsplit

CONTRACT_VERSION = "1.0.0"
TAXONOMY_VERSION = "1.1.0-phase4.1"
MIN_CONFIDENCE = 0.60
MIN_MARGIN = 0.10
TIMEOUT_S = 2.0
MODES = ("off", "shadow", "assist")

LABELS = ("analyze_uploaded_image", "classify_complaint_category", "compare_locations",
          "compare_scenarios", "explain_hpi", "follow_up_question", "get_area_average_temperature",
          "get_cell_hpi", "get_cell_temperature", "get_complaints_by_location",
          "get_traffic_status", "lookup_satellite_image", "out_of_scope", "rank_hottest_cells",
          "rank_hpi_cells", "request_clarification", "run_vegetation_scenario",
          "show_layer_on_map", "show_locations_on_map")
OPERATIONS = ("value", "share", "rank_places", "rank_cells", "compare", "why", "where_to_start",
              "locate", "describe")
METRICS = {"lst": "حرارة سطح الأرض", "hpi": "الأولوية الحرارية", "high_priority_share":
           "نسبة المساحة عالية الأولوية", "tree": "الغطاء الشجري", "built": "المساحة المبنية",
           "bare": "الأرض المكشوفة", "ndvi": "مؤشر الغطاء النباتي NDVI"}
LEVELS = {"liwa": "الألوية", "qada": "الأقضية", "municipality": "البلديات",
          "neighbourhood": "الأحياء"}
ACTS = ("new_question", "follow_up", "confirm_area", "supply_value", "accept_offer",
        "decline_offer", "cancel", "reset")
ENTITY_TYPES = ("LOCATION", "NEIGHBORHOOD", "STREET", "LANDMARK", "CELL_ID", "METRIC", "TOP_K",
                "SCENARIO_ID", "INTERVENTION_TYPE", "PERCENTAGE", "PERCENTAGE_POINT_CHANGE",
                "COMPLAINT_CATEGORY", "TRAFFIC_INDICATOR", "TIME_REFERENCE", "IMAGE_REFERENCE")
PLACES = ("LOCATION", "NEIGHBORHOOD", "STREET", "LANDMARK")

# label -> runtime intents that count as the same reading (used for agreement in shadow mode)
RUNTIME = {
    "analyze_uploaded_image": ("UPLOADED_IMAGE_UNSUPPORTED",),
    "classify_complaint_category": ("COMPLAINTS_UNAVAILABLE",),
    "compare_locations": ("GEO_PLACE_COMPARE", "AREA_COMPARISON", "MULTI", "GEO_EAST_WEST_UNDEFINED"),
    "compare_scenarios": ("SCENARIO_COMPARE", "SCENARIO_FOLLOWUP"),
    "explain_hpi": ("GEO_WHY", "HPI_EXPLAIN", "CLARIFICATION_REQUIRED"),
    "follow_up_question": (),                       # a dialogue act; the topic comes from the state
    "get_area_average_temperature": ("GEO_PLACE_STATS", "GEO_AREA_METRIC", "AREA_LST",
                                     "GEO_SELECTION_STATS", "GEO_PLACE_NO_POLYGON", "GEO_NEED_PLACE",
                                     "GEO_PLACE_AMBIGUOUS", "UNSUPPORTED_NEIGHBORHOOD"),
    "get_cell_hpi": ("CELL_HPI", "CELL_OVERVIEW"),
    "get_cell_temperature": ("CELL_LST", "CELL_OVERVIEW"),
    "get_complaints_by_location": ("COMPLAINTS_UNAVAILABLE",),
    "get_traffic_status": ("TRAFFIC_CORRIDOR", "TRAFFIC_UNAVAILABLE"),
    "lookup_satellite_image": ("SATELLITE_IMAGE_LOOKUP", "GEO_PLACE_IMAGE_MENU"),
    "out_of_scope": ("OUT_OF_SCOPE", "GEO_METRIC_UNAVAILABLE"),
    "rank_hottest_cells": ("TOP_HOT_CELLS", "GEO_PLACE_CELLS"),
    "rank_hpi_cells": ("TOP_HPI_CELLS", "GEO_PLACE_CELLS"),
    "request_clarification": ("CLARIFICATION_REQUIRED", "GEO_NEED_PLACE", "GEO_METRIC_AMBIGUOUS",
                              "GEO_SCENARIO_NEEDS_AMOUNT", "GEO_SCENARIO_NEEDS_TYPE",
                              "GEO_SCENARIO_UNIT_AMBIGUOUS", "SCENARIO_NEEDS_INTENSITY",
                              "GEO_PLACE_AMBIGUOUS", "SELECTION_MISSING"),
    "run_vegetation_scenario": ("GEO_AREA_SCENARIO", "SCENARIO_RUN", "GEO_SCENARIO_NEEDS_AMOUNT",
                                "SCENARIO_NEEDS_INTENSITY", "GEO_SCENARIO_UNIT_AMBIGUOUS",
                                "GEO_SCENARIO_NEEDS_TYPE", "GEO_SCENARIO_INVALID_AMOUNT",
                                "GEO_PLACE_NO_POLYGON", "GEO_SCENARIO_UNAVAILABLE"),
    "show_layer_on_map": ("MAP_REQUEST",),
    "show_locations_on_map": ("MAP_REQUEST", "CELL_OVERVIEW", "GEO_PLACE_STATS"),
}
# labels that must never be turned into a question that could produce an answer
REFUSALS = {"analyze_uploaded_image", "classify_complaint_category", "get_complaints_by_location",
            "out_of_scope", "request_clarification"}
# the assistant's "I did not understand" outcomes: the only ones assist mode may improve on
UNREAD = {("CLARIFICATION_REQUIRED", "CLARIFICATION_REQUIRED"), ("OUT_OF_SCOPE", "OUT_OF_SCOPE")}

_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "nlp_events.jsonl")
_LOG_MAX = 2000000
_lock = threading.Lock()
_M = {"fn": None, "name": None, "version": None, "mode": "off", "taxonomy": TAXONOMY_VERSION}
_COUNT = {}


def register(fn, name, version, mode="shadow", taxonomy_version=TAXONOMY_VERSION):
    """Connect a model. fn(text, context) -> dict as in the contract. fn=None disconnects it."""
    if mode not in MODES:
        raise ValueError("mode must be one of %s" % (MODES,))
    if fn is not None and taxonomy_version.split(".")[0] != TAXONOMY_VERSION.split(".")[0]:
        raise ValueError("model was trained on taxonomy %s, this contract expects %s"
                         % (taxonomy_version, TAXONOMY_VERSION))
    _M.update(fn=fn, name=name if fn else None, version=version if fn else None,
              mode=mode if fn else "off", taxonomy=taxonomy_version)
    return status()


def status():
    return {"contract_version": CONTRACT_VERSION, "taxonomy_version": TAXONOMY_VERSION,
            "connected": _M["fn"] is not None, "mode": _M["mode"], "model": _M["name"],
            "model_version": _M["version"], "min_confidence": MIN_CONFIDENCE,
            "counts": dict(_COUNT)}


def local_service(url):
    """A model served by a separate process on this computer: POST {text, context} -> prediction."""
    if (urlsplit(url).hostname or "") not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("the dialect model must run on this computer")

    def fn(text, context):
        req = urllib.request.Request(url, json.dumps({"text": text, "context": context},
                                                     ensure_ascii=False).encode("utf-8"),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return json.loads(r.read(200000).decode("utf-8"))
    return fn


def _event(kind, text, **kw):
    """Counts and a size-capped log. The message itself is never written, only a short digest."""
    with _lock:
        _COUNT[kind] = _COUNT.get(kind, 0) + 1
        try:
            os.makedirs(os.path.dirname(_LOG), exist_ok=True)
            if os.path.exists(_LOG) and os.path.getsize(_LOG) > _LOG_MAX:
                os.replace(_LOG, _LOG + ".1")
            row = {"t": int(time.time()), "event": kind, "model": _M["name"],
                   "version": _M["version"], "len": len(text),
                   "digest": hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]}
            row.update({k: (v[:64] if isinstance(v, str) else v) for k, v in kw.items()})
            with open(_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass


def _conf(d):
    try:
        c = float((d or {}).get("confidence"))
    except (TypeError, ValueError, AttributeError):
        return 0.0
    return c if 0.0 <= c <= 1.0 else 0.0


def validate(pred, text):
    """Raw model output -> a clean reading, or (None, reason). Nothing is repaired or guessed."""
    if not isinstance(pred, dict) or not isinstance(pred.get("primary"), dict):
        return None, "malformed"
    p = pred["primary"]
    label = p.get("label")
    if label not in LABELS:
        _event("unknown_label", text, label=str(label), confidence=_conf(p))
        return None, "unknown_label"
    ents, dropped = [], 0
    for e in pred.get("entities") or []:
        try:
            a, b = int(e["start"]), int(e["end"])
            ok = (e.get("type") in ENTITY_TYPES and 0 <= a < b <= len(text)
                  and (e.get("text") is None or e["text"] == text[a:b]))
        except (KeyError, TypeError, ValueError, AttributeError):
            ok = False
        if ok:                            # the words come from the message, never from the model
            ents.append({"type": e["type"], "text": text[a:b], "start": a, "end": b})
        else:
            dropped += 1
    if dropped:
        _event("entity_dropped", text, n=dropped)
    g = pred.get("geo") if isinstance(pred.get("geo"), dict) else {}
    geo = {"operation": g.get("operation") if g.get("operation") in OPERATIONS else None,
           "metric": g.get("metric") if g.get("metric") in METRICS else None,
           "level": g.get("level") if g.get("level") in LEVELS else None}
    for k in ("operation", "metric", "level"):
        if g.get(k) is not None and geo[k] is None:
            _event("unknown_" + k, text, label=str(g.get(k)))
    act = (pred.get("dialogue") or {}).get("act") if isinstance(pred.get("dialogue"), dict) else None
    if act is not None and act not in ACTS:
        _event("unknown_act", text, label=str(act))
        act = None
    alt = [_conf(x) for x in p.get("alternatives") or [] if isinstance(x, dict)
           and x.get("label") != label]
    sec = [x["label"] for x in pred.get("secondary") or [] if isinstance(x, dict)
           and x.get("label") in LABELS and x["label"] != label and _conf(x) >= MIN_CONFIDENCE]
    conf = _conf(p)
    return {"label": label, "confidence": conf, "secondary": sec, "geo": geo, "act": act,
            "entities": ents, "certain": conf >= MIN_CONFIDENCE
            and conf - max(alt or [0.0]) >= MIN_MARGIN}, None


def question(reading, state):
    """A plain question the assistant already understands, or (None, reason)."""
    import query_frame as QF
    lab, ents, geo = reading["label"], reading["entities"], reading["geo"]
    if lab in REFUSALS:
        return None, "refusal_kept"
    cells = [e["text"] for e in ents if e["type"] == "CELL_ID"]
    places = [e["text"] for e in ents if e["type"] in PLACES]
    top = next((e["text"] for e in ents if e["type"] == "TOP_K"), "5")
    st = state or {}
    sel = bool((st.get("geo_selection") or {}).get("version"))
    where = (" بمنطقة " + places[0]) if places else (" بالمنطقة اللي رسمتها" if sel else "")
    metric = METRICS.get(geo["metric"] or "lst")
    if lab == "follow_up_question":
        return None, "handled_by_state"
    if geo["operation"] == "rank_places" and geo["level"]:
        return "رتبلي %s حسب %s" % (LEVELS[geo["level"]], metric), None
    if geo["operation"] == "share":
        return "شو نسبة المساحة عالية الأولوية%s؟" % (where or " بعمّان"), None
    if geo["operation"] == "why" and places:
        return "ليش %s مرتفعة%s؟" % (metric, where), None
    if geo["operation"] == "where_to_start":
        return "وين نبلش بالتشجير%s؟" % where, None
    if lab in ("get_cell_temperature", "get_cell_hpi", "show_locations_on_map",
               "lookup_satellite_image") and cells:
        return {"get_cell_temperature": "شو حرارة الخلية %s؟",
                "get_cell_hpi": "شو الأولوية الحرارية للخلية %s؟",
                "show_locations_on_map": "ورجيني الخلية %s على الخريطة",
                "lookup_satellite_image": "اعرضلي صورة الخلية %s"}[lab] % cells[0], None
    if lab == "lookup_satellite_image":
        return ("اعرضلي صورة%s" % where, None) if where else (None, "missing:place_or_cell")
    if lab in ("get_cell_temperature", "get_cell_hpi"):
        return None, "missing:cell"
    if lab == "get_area_average_temperature":
        return ("شو معدل %s%s؟" % (metric, where), None) if where else (None, "missing:place")
    if lab in ("rank_hottest_cells", "rank_hpi_cells"):
        return "وين أعلى %s خلايا %s%s؟" % (top, "حرارة" if lab == "rank_hottest_cells"
                                              else "أولوية", where), None
    if lab == "compare_locations":
        if len(places) >= 2:
            return "قارن بين %s و%s" % (places[0], places[1]), None
        if len(cells) >= 2:
            return "قارن بين الخلية %s والخلية %s" % (cells[0], cells[1]), None
        return None, "missing:second_place"
    if lab in ("run_vegetation_scenario", "compare_scenarios"):
        kind = next((e["text"] for e in ents if e["type"] == "INTERVENTION_TYPE"), None)
        typ = (QF.Frame(kind).type if kind else None) or None
        word = {"trees": "التشجير", "cool-roofs": "انعكاسية الأسطح",
                "pavement": "انعكاسية الرصف"}.get(typ)
        amounts = [e["text"] for e in ents if e["type"] in ("PERCENTAGE_POINT_CHANGE", "PERCENTAGE")]
        if lab == "compare_scenarios":
            if len(amounts) >= 2 and word:
                return "قارنلي بين زيادة %s %s و%s%s" % (word, amounts[0], amounts[1], where), None
            return ("قارنلي بينهم", None) if len(st.get("scenario_runs") or []) >= 2 \
                else (None, "missing:second_scenario")
        if not word:
            return None, "missing:intervention"
        return ("لو زدنا %s %s%s" % (word, amounts[0] if amounts else "", where)).replace("  ", " "), None
    if lab == "get_traffic_status":
        st_ = next((e["text"] for e in ents if e["type"] in ("STREET", "LANDMARK", "LOCATION")), None)
        return "شو وضع السير%s؟" % ((" ب" + st_) if st_ else " بعمّان"), None
    if lab == "explain_hpi":
        return "شو يعني مؤشر الأولوية الحرارية HPI؟", None
    if lab == "show_layer_on_map":
        return "ورجيني خريطة %s" % METRICS["hpi" if geo["metric"] in ("hpi", "high_priority_share")
                                            else "lst"], None
    return None, "no_route"


def _context(state):
    """What the model may know about the conversation: kinds only, no text and no geometry."""
    st = state or {}
    return {"last_intent": st.get("intent") or st.get("last_intent"),
            "waiting_for": (st.get("pending_request") or {}).get("missing") or [],
            "offer_open": bool(st.get("pending_offer")),
            "area_drawn": bool((st.get("geo_selection") or {}).get("version")),
            "scenario_runs": len(st.get("scenario_runs") or [])}


def after(text, state, out, ask_again):
    """Called once per message with the finished rule answer. Returns the answer to show."""
    fn, mode = _M["fn"], _M["mode"]
    if fn is None or mode == "off" or not text:
        return out
    t0 = time.time()
    try:
        reading, why = validate(fn(text, _context(state)), text)
    except Exception as e:                              # a broken model never stops the assistant
        _event("model_error", text, error=type(e).__name__)
        return out
    if reading is None:
        if why == "malformed":
            _event("malformed", text)
        return out
    got = out.get("intent")
    agree = got in RUNTIME.get(reading["label"], ())
    _event("agree" if agree else "disagree", text, label=reading["label"], runtime=got,
           confidence=reading["confidence"], ms=int((time.time() - t0) * 1000))
    if mode != "assist" or agree or not reading["certain"] or (got, out.get("status")) not in UNREAD:
        return out
    q, why = question(reading, state)
    if q is None or why:
        _event("not_used", text, label=reading["label"], reason=why)
        return out
    new = ask_again(q)
    if (new.get("intent"), new.get("status")) in UNREAD:
        _event("not_used", text, label=reading["label"], reason="still_unread")
        return out
    _event("used", text, label=reading["label"], runtime=new.get("intent"))
    new["text"] = "فهمت سؤالك هيك: «%s»\n\n%s" % (q, new.get("text") or "")
    new["nlp"] = {"read_as_ar": q, "label": reading["label"], "model": _M["name"]}
    return new


_url, _mode = os.environ.get("URBANSENSE_NLP_URL"), os.environ.get("URBANSENSE_NLP_MODE", "off")
if _url and _mode in ("shadow", "assist"):
    register(local_service(_url), "local-service", os.environ.get("URBANSENSE_NLP_VERSION", "?"), _mode)
