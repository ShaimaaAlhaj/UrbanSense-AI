# -*- coding: utf-8 -*-
"""Phase 13 - a cache that computes each value ONCE even when several requests ask together.

functools.lru_cache is safe to call from many threads, but it does not stop them all computing
the same missing value at the same time. For a 415 km2 ranking or the 41,524-row table that
meant four copies of the work and of the memory. One re-entrant lock per function: callers of a
value that is being computed wait for it; the call graph between these functions has no cycles.
"""
import functools
import threading


def once(maxsize=1):
    def deco(fn):
        lock, cached = threading.RLock(), functools.lru_cache(maxsize=maxsize)(fn)

        @functools.wraps(fn)
        def call(*a, **k):
            with lock:
                return cached(*a, **k)
        call.cache_clear, call.cache_info = cached.cache_clear, cached.cache_info
        return call
    return deco
