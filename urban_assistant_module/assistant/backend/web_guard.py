# -*- coding: utf-8 -*-
"""Phase 13 - request checks for the one local server on port 8715.

The server listens on loopback only, but a web page opened from anywhere can still make this
computer's browser send requests to it. Three checks close that:

  * Host     must name this machine. A foreign name that resolves to 127.0.0.1 (DNS
             rebinding) is refused.
  * Origin   when the browser states one, it must be this machine too, so another site
             cannot post to the assistant or read a session.
  * Referer  the imagery proxy answers only this app's own pages. It is not a tile server
             for anyone else, and it only serves the study area and its surroundings.

Plus a small per-minute budget on the expensive routes, so one runaway page cannot occupy the
machine or spend the user's imagery quota.
"""
import hashlib
import math
import re
import threading
import time
from urllib.parse import urlsplit

LOOPBACK = {"localhost", "127.0.0.1", "::1"}
SID_RE = re.compile(r"[A-Za-z0-9_\-]{1,64}\Z")

# requests per 60 s for the whole server; generous for one person, small for a loop
LIMITS = {"ask": 240, "selection": 240, "scenario": 120, "tiles": 2400, "meta": 240,
          "analytics": 600, "session": 600}

# lon/lat window the imagery proxy will serve: Amman and roughly 10 km around the grid
TILE_BOX = (35.62, 31.65, 36.25, 32.20)
TILE_MAX_ZOOM = 19
TILE_MIN_ZOOM = 9

_lock = threading.Lock()
_hits = {}


def _host_of(value):
    try:
        return (urlsplit("//" + str(value)).hostname or "").lower()
    except ValueError:
        return ""


def host_ok(host_header):
    return _host_of(host_header) in LOOPBACK


def origin_ok(origin_header):
    """No Origin is a same-origin GET or a local tool. "null" (a sandboxed frame) is refused."""
    if not origin_header:
        return True
    try:
        u = urlsplit(origin_header)
    except ValueError:
        return False
    return u.scheme in ("http", "https") and (u.hostname or "").lower() in LOOPBACK


def referer_ok(referer_header, port):
    """The imagery proxy: the request must come from a page of THIS server."""
    try:
        u = urlsplit(referer_header or "")
        return (u.hostname or "").lower() in LOOPBACK and (u.port or 80) == int(port)
    except ValueError:
        return False


def allow(bucket, now=None):
    """True while the bucket has budget left in the current minute."""
    now = time.time() if now is None else now
    slot = int(now // 60)
    with _lock:
        s, n = _hits.get(bucket, (slot, 0))
        if s != slot:
            s, n = slot, 0
        if n >= LIMITS.get(bucket, 600):
            _hits[bucket] = (s, n)
            return False
        _hits[bucket] = (s, n + 1)
        return True


def sid(value):
    """A session id that is safe to store, or None. Raw text never reaches the store."""
    v = str(value or "")
    if SID_RE.match(v):
        return v
    # An id in another format keeps its own conversation under a safe name. Refusing it, or
    # giving each message a new session, would look to the user like lost memory.
    return ("h" + hashlib.sha256(v.encode("utf-8", "replace")).hexdigest()[:40]
            if 0 < len(v) <= 200 else None)


def tile_ok(z, x, y):
    """Is this tile inside the zoom range and the area this application is about?"""
    z, x, y = int(z), int(x), int(y)
    if not (TILE_MIN_ZOOM <= z <= TILE_MAX_ZOOM):
        return False
    n = 2 ** z
    if not (0 <= x < n and 0 <= y < n):
        return False

    def lat(row):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * row / n))))
    w, e = x / n * 360 - 180, (x + 1) / n * 360 - 180
    s, t = lat(y + 1), lat(y)
    return not (e < TILE_BOX[0] or w > TILE_BOX[2] or t < TILE_BOX[1] or s > TILE_BOX[3])
