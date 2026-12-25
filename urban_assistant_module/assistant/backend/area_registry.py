# -*- coding: utf-8 -*-
"""Phase 13 - a short id for a drawn area, so map layers can be asked for by URL.

Scenario layers are PNG images fetched by the browser with a plain GET, and could only name a
stored PLACE. A scenario over a DRAWN area therefore showed the whole city's layers and the
whole city's figures. Here the drawn shape gets an id ("area:<hash of its geometry>") that the
same routes accept where they accept a place key.

In memory only, newest 64 shapes, no link to a session or a person: the id is a hash of the
coordinates, so asking for it requires already having the shape.
"""
import collections
import hashlib
import json
import threading

import selection_geometry as SG

MAX_AREAS = 64
_LOCK = threading.Lock()
_A = collections.OrderedDict()
PREFIX = "area:"


def put(sel, label_ar=None):
    """Register a confirmed selection dict {kind, ring|lon,lat,radius_m, holes}. -> id"""
    kind = sel.get("kind")
    if kind not in ("polygon", "radius"):
        return None
    geo = {"kind": kind, "ring": sel.get("ring"), "holes": sel.get("holes"),
           "lon": sel.get("lon"), "lat": sel.get("lat"), "radius_m": sel.get("radius_m")}
    aid = PREFIX + hashlib.sha256(json.dumps(geo, sort_keys=True).encode()).hexdigest()[:24]
    with _LOCK:
        if aid not in _A:
            _A[aid] = {"geometry": geo, "label_ar": label_ar or sel.get("label_ar"),
                       "resolved": None}
        _A.move_to_end(aid)
        while len(_A) > MAX_AREAS:
            _A.popitem(last=False)
    return aid


def get(aid):
    """-> {"label_ar", "geometry", "pairs", "coverage"} or None when it is no longer held."""
    with _LOCK:
        rec = _A.get(aid)
        if rec is None:
            return None
        _A.move_to_end(aid)
    if rec["resolved"] is None:
        g = rec["geometry"]
        s = SG.select(g["kind"], ring=g["ring"], holes=g["holes"], lon=g["lon"], lat=g["lat"],
                      radius_m=g["radius_m"])
        rec["resolved"] = {"pairs": s["pairs"], "coverage": s["coverage"]}
    return dict(rec["resolved"], label_ar=rec["label_ar"], geometry=rec["geometry"])
