# -*- coding: utf-8 -*-
"""Phase 10 - session-scoped conversational memory.

In-process only: one dict per browser tab, with a TTL and a cap, so a follow-up
("ورجيني صورهم") can be resolved against what the SAME session was just shown.

Deliberately NOT a knowledge store: it remembers only what the assistant actually
returned in this session (cell ids, ranking rows, the metric in play, the last
scenario spec + its result). Nothing is inferred, nothing is persisted to disk, and
no session can read another session's state.
"""
import threading
import time
import uuid

# ONE retention rule (Phase 13). The conversation, the drawn area and a request waiting for a
# drawing used to expire at different times (30 and 45 minutes), so a parked question could
# outlive the memory it depended on. All three now share this single limit, counted from the
# last activity in the session; the browser applies the same number to what it restores.
TTL_S = 45 * 60
MAX_SESSIONS = 200         # bound memory; oldest idle sessions are dropped first
TEST_PREFIX = "test-"      # automated runs keep their sessions in a separate pool, so a test
MAX_TEST_SESSIONS = 200    # run can never push a person's conversation out of memory
MAX_CELLS = 24             # the referent set a pronoun may stand for
MAX_TURNS = 40             # keep the recent turn trail bounded

_LOCK = threading.Lock()
_S = {}                    # sid -> state dict
_T = {}                    # the same, for automated runs


def _pool(sid):
    return _T if str(sid or "").startswith(TEST_PREFIX) else _S


def _blank(sid):
    now = time.time()
    return {
        "sid": sid,
        "created": now,
        "updated": now,
        "turn": 0,
        # --- the referent set: cells the user was last shown / asked about ---
        "cells": [],            # list[int], most recent first
        "cells_origin": None,   # 'explicit' | 'ranking' | 'scenario_top'
        "cells_label_ar": None,  # how to name them back to the user
        # --- the metric in play ---
        "metric": None,         # 'lst' | 'hpi'
        "ranked": [],           # the last ranking rows exactly as served
        "ranked_intent": None,
        # --- the last scenario actually executed by the engine ---
        "scenario": None,
        # an alternative the assistant offered on the previous turn, waiting for a yes/no.
        # {"query": <the Arabic question to run>, "label_ar": <what was offered>}
        "pending_offer": None,       # {"spec":..., "meta":..., "top_cells":[...], "scope":...}
        # --- Phase 11C: the geographic context of this conversation ---
        # The place the user is talking about, so "اعطيني صورة" after asking about صويلح does
        # not have to ask for a cell id, and "لصويلح" after a question answers THAT question.
        "geo_place": None,      # {"key","name_ar","level","has_polygon","lon","lat"}
        # Phase 12: the places a COMPARISON put on the table, so "بكل وحدة" in the next
        # message means those two and not a re-ask.
        "geo_compare_keys": None,
        # Phase 13: the last places talked about, newest last ("قارنهم" after two questions),
        # and the last ranking given ("والأبرد؟").
        "recent_places": [],
        "ranking": None,
        "geo_scope": None,      # 'place' | 'radius' | 'polygon' | 'citywide'
        "geo_selection": None,  # the drawn/selected geometry, when the scope is not a place
        # what the assistant is waiting for: {"need":"place","for":"image","asked_turn":n}
        "pending_need": None,
        # --- Phase 12C: the request that is waiting for a map selection -------------
        # The whole original request (question, intent, parameters, place, what is
        # missing), so that when the user finishes drawing, the assistant resumes it
        # instead of making them type the question again. See pending_intent.py.
        "pending_request": None,
        # Every confirmed map selection gets a monotonic version within the session,
        # so a pending request can prove WHICH selection satisfied it and a stale one
        # from another request or tab is never reused silently.
        "selection_version": 0,
        # --- trail ---
        "last_intent": None,
        "turns": [],            # [{"q":..., "intent":..., "cells":[...]}]
    }


def new_id():
    """128 random bits: a session id is the only key to its state, so it must not be guessable."""
    return uuid.uuid4().hex


def _evict_locked(pool=None, adding=0):
    """Drop expired sessions, then the oldest idle ones, leaving room for `adding` more.
    (It used to trim BEFORE inserting, so the store held 201 sessions with a cap of 200.)"""
    pool = _S if pool is None else pool
    cap = MAX_TEST_SESSIONS if pool is _T else MAX_SESSIONS
    now = time.time()
    for sid in [s for s, st in pool.items() if now - st["updated"] > TTL_S]:
        pool.pop(sid, None)
    over = len(pool) + adding - cap
    if over > 0:
        for sid, _ in sorted(pool.items(), key=lambda kv: kv[1]["updated"])[:over]:
            pool.pop(sid, None)


def peek(sid):
    """The state if this session is alive, else None. Never creates or refreshes one."""
    with _LOCK:
        st = _pool(sid).get(sid)
        if st is None or time.time() - st["updated"] > TTL_S:
            return None
        return dict(st)


def status(sid):
    """What the browser needs to restore a page safely: is the memory still there?"""
    st = peek(sid)
    base = {"status": "OK", "ttl_s": TTL_S}
    if st is None:
        return dict(base, alive=False)
    pr = st.get("pending_request")
    return dict(base, alive=True, turn=st["turn"],
                expires_in_s=int(max(0, TTL_S - (time.time() - st["updated"]))),
                has_selection=bool(st.get("geo_selection")), has_pending=bool(pr))


def get(sid):
    """The session's state (created on first use). Returns a COPY: callers cannot
    mutate another turn's memory by accident."""
    if not sid:
        sid = new_id()
    pool = _pool(sid)
    with _LOCK:
        _evict_locked(pool, adding=0 if sid in pool else 1)
        st = pool.get(sid)
        if st is None:
            st = pool[sid] = _blank(sid)
        st["updated"] = time.time()
        return dict(st)


def reset(sid):
    """Forget everything for this session (the user asked to start over)."""
    pool = _pool(sid)
    with _LOCK:
        if sid in pool:
            pool[sid] = _blank(sid)
        return dict(pool.get(sid) or _blank(sid or new_id()))


def drop(sid):
    with _LOCK:
        _pool(sid).pop(sid, None)


def remember(sid, *, question=None, intent=None, cells=None, cells_origin=None,
             cells_label_ar=None, metric=None, ranked=None, ranked_intent=None,
             scenario=None, pending_offer=None, geo_place=None, geo_scope=None,
             geo_compare_keys=None, ranking=None,
             geo_selection=None, pending_need=None, pending_request=None,
             bump_selection_version=False, same_turn=False):
    """Write back what this turn actually produced. Only non-None fields are updated,
    so a follow-up that mentions no cells keeps the previous referent set."""
    sid = sid or new_id()
    pool = _pool(sid)
    with _LOCK:
        st = pool.get(sid)
        if st is None:
            _evict_locked(pool, adding=1)
            st = pool[sid] = _blank(sid)
        st["updated"] = time.time()
        st["turn"] += 0 if same_turn else 1
        if intent is not None:
            st["last_intent"] = intent
        if cells:
            st["cells"] = [int(c) for c in cells][:MAX_CELLS]
            st["cells_origin"] = cells_origin
            st["cells_label_ar"] = cells_label_ar
        if metric is not None:
            st["metric"] = metric
        if ranked is not None:
            st["ranked"] = list(ranked)
            st["ranked_intent"] = ranked_intent
        if scenario is not None:
            st["scenario"] = scenario
        # An offer lives exactly one turn: every answered turn either sets a new one or
        # clears it, so a "yes" can never resolve an offer the user has moved on from.
        # Pass False (not None) to clear; None means "this call does not touch it".
        if pending_offer is not None:
            st["pending_offer"] = (pending_offer or None)
        # Geographic context PERSISTS across turns - that is the whole point of it. Pass
        # False to clear it explicitly; None means "this turn does not change it".
        if ranking is not None:
            st["ranking"] = (ranking or None)
        if geo_place is not None:
            st["geo_place"] = (geo_place or None)
            k = (geo_place or {}).get("key") if isinstance(geo_place, dict) else None
            if k and geo_place.get("has_polygon"):
                st["recent_places"] = ([x for x in (st.get("recent_places") or []) if x != k] + [k])[-3:]
        if geo_compare_keys is not None:
            st["geo_compare_keys"] = (list(geo_compare_keys) or None)
        if geo_scope is not None:
            st["geo_scope"] = (geo_scope or None)
        if geo_selection is not None:
            st["geo_selection"] = (geo_selection or None)
        # A pending need lives until it is answered or replaced, like an offer.
        if pending_need is not None:
            st["pending_need"] = (pending_need or None)
        # Phase 12C. Like the geographic context, a pending request PERSISTS until it
        # is resumed, cancelled or replaced. Pass False to clear it explicitly.
        if pending_request is not None:
            st["pending_request"] = (pending_request or None)
        if bump_selection_version:
            st["selection_version"] = int(st.get("selection_version") or 0) + 1
        if question is not None:
            st["turns"].append({"q": question[:200], "intent": intent,
                                "cells": list(st["cells"])})
            st["turns"] = st["turns"][-MAX_TURNS:]
        return dict(st)


def push_run(sid, item, keep=4):
    """Scenario runs of this conversation, newest last (see scenario_compare)."""
    with _LOCK:
        st = _pool(sid).get(sid)
        if st is None:
            return
        same = lambda x: (x["type"], x["pp"], x["scope"]) == (item["type"], item["pp"], item["scope"])
        st["scenario_runs"] = ([x for x in (st.get("scenario_runs") or []) if not same(x)] + [item])[-keep:]


def stats():
    with _LOCK:
        return {"sessions": len(_S), "test_sessions": len(_T), "ttl_s": TTL_S,
                "max_sessions": MAX_SESSIONS}
