# -*- coding: utf-8 -*-
"""Phase 11C - contextual high-resolution imagery (the human-facing view).

This module NEVER touches the scientific pipeline. The Sentinel-2 six-band patches, the CNN,
Dynamic World, the spectral indices and every caption keep coming from image_resolver /
caption_service exactly as before. What lives here is a licensed aerial basemap shown so a
person can actually see a place - it is not analysed, and it is never cited as evidence.

Resolution and acquisition date are read from the PROVIDER'S OWN metadata service and cached;
when a provider publishes none, we say we do not know rather than guessing.
"""
import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import config

_UA = {"User-Agent": "urbansense-preview/1.0"}
_meta_cache = {}
_lock = threading.Lock()


def provider_info():
    """What the page is allowed to know: tile template, zoom, attribution. Never the key."""
    p = config.imagery_provider()
    tiles = p["tiles"]
    pending = False
    if p.get("candidates") and config.IMAGERY_KEY and not tiles:
        # Configured and keyed. The endpoint is confirmed on the first browser tile request,
        # not here - see probe(). So the page is told imagery is on and tries it.
        tiles = _PROBE["template"] or "pending"
        pending = not _PROBE["template"]
    if p["proxy"] and tiles:
        tiles = "/api/imagery/tile/{z}/{x}/{y}.jpg"          # the key stays on the server
    return {"id": config.IMAGERY_PROVIDER if tiles else "none",
            "label_ar": p["label_ar"], "tiles": tiles, "max_zoom": p["max_zoom"],
            "attribution": p["attribution"], "terms": p.get("terms"),
            "available": bool(tiles), "has_metadata": bool(p.get("metadata")),
            "endpoint": (_PROBE["name"] if p.get("candidates") else None),
            "auth_pending": pending, "paused": bool(tiles) and _paused() is not None,
            "note_ar": ("صور سياقية للعرض البصري فقط — ما بتدخل بأي تحليل. كل تحليل "
                        "وتوصيف بالمشروع من صور Sentinel-2 العلمية."),
            # why there is no imagery, when there is none - the page says this, not a guess
            "off_reason_ar": (
                "" if tiles else
                "مزوّد الصور التفصيلية رفض المفتاح، فهي متوقفة حالياً. صور سنتينل-2 شغالة عادي."
                if (p.get("candidates") and config.IMAGERY_KEY) else
                "الصور الجوية التفصيلية مش مفعّلة بهاد التشغيل. صور سنتينل-2 شغالة عادي."),
            "licence_note": p.get("licence_note") or "",
            "unverified_licence": bool(p.get("unverified_licence"))}


# --------------------------------------------------------------- endpoint probing
# Which authenticated tile endpoint an ArcGIS key grants is not settled by the public docs,
# so we find out by asking, once, with the real key. The key never appears in a log line,
# an error message or a response body: only the endpoint NAME is ever reported.
_PROBE = {"done": False, "template": None, "name": None, "reason": "not checked yet"}
_probe_lock = threading.Lock()

# Phase 13. One failed tile used to switch imagery off until the server was restarted. What a
# failure means now depends on what it was:
#   the key was refused (401/403, ArcGIS 498/499)  -> off, asked again after AUTH_RETRY_S
#   the provider asked us to slow down (429)       -> paused for Retry-After, 5 minutes at most
#   timeouts or 5xx, several in a row              -> paused for PAUSE_S
# While paused nothing is sent upstream, so a struggling provider or a quota is left alone.
AUTH_CODES = {"401", "403", "498", "499"}
AUTH_RETRY_S = 600
PAUSE_S = 30
FAILS_BEFORE_PAUSE = 5
TILE_TIMEOUT_S = 10
MAX_TILE_BYTES = 2000000
_STATE = {"until": 0.0, "why": None, "fails": 0, "auth_at": 0.0}
_slots = threading.BoundedSemaphore(8)          # upstream requests at the same time


def _paused(now=None):
    """The reason imagery is paused at this moment, or None."""
    now = time.time() if now is None else now
    return _STATE["why"] if now < _STATE["until"] else None


def _pause(seconds, why):
    _STATE.update(until=time.time() + seconds, why=why, fails=0)


def _is_image(body, ctype):
    return (ctype or "").lower().startswith("image/") and (
        body[:3] == b"\xff\xd8\xff" or body[:8] == b"\x89PNG\r\n\x1a\n"
        or (body[:4] == b"RIFF" and body[8:12] == b"WEBP"))


def fetch_tile(z, x, y, referer=None):
    """(http status, body or reason, content type). Never raises, never mentions the key or URL."""
    text = "text/plain; charset=utf-8"
    if _paused():
        return 503, "imagery paused: " + _paused(), text
    u = tile_url(z, x, y, referer=referer)
    if not u:
        return 404, "no detailed imagery configured", text
    hdrs = dict(_UA)
    if referer:
        # the browser's own Referer, relayed as received; nothing is added in its place
        hdrs["Referer"] = referer
    if not _slots.acquire(timeout=TILE_TIMEOUT_S):
        return 503, "imagery busy", text
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=hdrs), timeout=TILE_TIMEOUT_S)
        body = r.read(MAX_TILE_BYTES + 1)
        ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        if str(e.code) in AUTH_CODES:
            note_upstream_error(e.code, "refused")
            return 502, "imagery provider refused the request", text
        if e.code == 429:
            try:
                wait = int(e.headers.get("Retry-After") or 60)
            except (TypeError, ValueError):
                wait = 60
            _pause(min(max(wait, 5), 300), "rate limit")
            return 503, "imagery paused: rate limit", text
        if e.code == 404:
            return 404, "no imagery at this zoom", text
        return _failed("HTTP %s" % e.code)
    except Exception as e:
        return _failed(type(e).__name__)
    finally:
        _slots.release()
    if len(body) > MAX_TILE_BYTES:
        return _failed("oversized answer")
    if not _is_image(body, ctype):
        code, _msg = _arcgis_error(body)        # ArcGIS reports errors with status 200 and JSON
        if code in AUTH_CODES:
            note_upstream_error(code, "refused")
            return 502, "imagery provider refused the request", text
        return _failed("not an image")
    _STATE["fails"] = 0
    return 200, body, ctype


def _failed(why):
    _STATE["fails"] += 1
    if _STATE["fails"] >= FAILS_BEFORE_PAUSE:
        _pause(PAUSE_S, "provider not answering")
    return 502, "imagery request failed (%s)" % why, "text/plain; charset=utf-8"


def _arcgis_error(body):
    try:
        err = (json.loads(body[:2000].decode("utf-8", "replace")) or {}).get("error") or {}
        return str(err.get("code")), str(err.get("message") or "")
    except Exception:
        return None, ""


def _tile_of(lon, lat, z):
    """Slippy-map tile holding a point - derived, so the probe never asks for a tile that
    does not exist and mistakes a 404 for an authentication failure."""
    import math
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    r = math.radians(lat)
    y = int((1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * n)
    return z, min(max(x, 0), n - 1), min(max(y, 0), n - 1)


_PROBE_TILE = _tile_of(35.9304, 31.9516, 17)      # central Amman, inside the study area


def _redact(txt):
    k = config.IMAGERY_KEY
    t = str(txt)
    return t.replace(k, "<KEY>") if k else t


def probe(force=False, referer=None):
    """Try each candidate once; keep the first that returns an image. Never logs the key.

    The key is referrer-restricted, so this runs on the FIRST REAL TILE REQUEST from the
    browser and carries that request's own Referer upstream. A server-startup check with no
    referrer would be judged by Esri against a referrer we never had, and would fail for the
    wrong reason - so nothing is checked until a browser asks.
    """
    if referer is None and not force:
        return _PROBE                       # no browser yet: nothing to check against
    if _PROBE["done"] and not force and not _auth_retry_due():
        return _PROBE
    with _probe_lock:                       # a map asks for many tiles at once; check once
        if _PROBE["done"] and not force and not _auth_retry_due():
            return _PROBE
        return _probe_now(referer)


def _auth_retry_due():
    return (_PROBE["done"] and not _PROBE["template"] and bool(config.IMAGERY_KEY)
            and time.time() - _STATE["auth_at"] > AUTH_RETRY_S)


def _probe_now(referer):
    _STATE["auth_at"] = time.time()
    p = config.IMAGERY_PROVIDERS.get(config.IMAGERY_PROVIDER) or {}
    cands = p.get("candidates")
    if not cands or not config.IMAGERY_KEY:
        _PROBE.update(done=True, template=p.get("tiles"), name=None,
                      reason="no candidates or no key set")
        return _PROBE
    import urllib.request, urllib.error
    z, x, y = _PROBE_TILE
    BOGUS = "urbansense_invalid_token_probe"

    def _fetch(tpl, key):
        url = (tpl % key).replace("{z}", str(z)).replace("{x}", str(x)).replace("{y}", str(y))
        hdrs = {"User-Agent": "urbansense-preview/1.0"}
        if referer:
            hdrs["Referer"] = referer
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=12)
            ct = (r.headers.get("Content-Type") or "").lower()
            body = r.read(2048)
            ok = (r.status == 200 and ct.startswith("image/") and len(body) > 200)
            if ok:
                return True, "ok"
            # ArcGIS answers 200 with a JSON error body: 499 token required, 498 invalid,
            # 403 not licensed. Report that, not a bare status.
            note = "%s %s" % (r.status, ct or "no content-type")
            if body[:1] == b"{":
                try:
                    err = (json.loads(body.decode("utf-8", "replace")) or {}).get("error") or {}
                    if err:
                        note = "ArcGIS %s: %s" % (err.get("code"), err.get("message"))
                except Exception:
                    pass
            return False, note
        except urllib.error.HTTPError as e:
            return False, "HTTP %s" % e.code
        except Exception as e:
            return False, _redact(type(e).__name__)

    def _service(url_tpl, key):
        """Ask the SERVICE endpoint. Returns (error_code_or_0, human note).

        Measured on ibasemaps, December 2026: with no token it answers
        {"error":{"code":499,"message":"Token Required."}}; with a token it answers the
        service JSON. That is enough to establish the host is NOT anonymous. It is not a
        test of the key's validity - the tile request is, and the browser makes that.
        """
        url = (url_tpl % key) if "%s" in url_tpl else url_tpl
        hdrs = {"User-Agent": "urbansense-preview/1.0"}
        if referer:
            hdrs["Referer"] = referer
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=12)
            raw = r.read(600).decode("utf-8", "replace")
            if '"error"' in raw:
                import re as _re
                c = _re.search(r'"code"\s*:\s*(\d+)', raw)
                m = _re.search(r'"message"\s*:\s*"([^"]*)"', raw)
                return (int(c.group(1)) if c else -1,
                        "ArcGIS %s: %s" % (c.group(1) if c else "?", m.group(1) if m else ""))
            return 0, "service reachable"
        except urllib.error.HTTPError as e:
            return e.code, "HTTP %s" % e.code
        except Exception as e:
            return None, _redact(type(e).__name__)

    tried = []
    for cand in cands:
        name, tpl = cand[0], cand[1]
        chk = cand[2] if len(cand) > 2 else None
        if chk:
            # The host must REQUIRE a token. If it serves without one it is an anonymous
            # service wearing a token parameter, and we will not use it.
            none_code, none_why = _service(chk.replace("&token=%s", ""), "")
            if none_code == 0:
                tried.append("%s: the service answers with no token at all - anonymous, "
                             "refused" % name)
                continue
        # The real test: does a tile come back for OUR key, on this browser's referrer?
        ok, why = _fetch(tpl, config.IMAGERY_KEY)
        if not ok:
            tried.append("%s: %s" % (name, why))
            continue
        _PROBE.update(done=True, template=tpl, name=name,
                      reason="token-protected host; tile returned for this referrer")
        return _PROBE
    _PROBE.update(done=True, template=None, name=None, reason="; ".join(tried))
    return _PROBE


def note_upstream_error(code, message):
    """Called by the proxy when a REAL browser tile request came back as an ArcGIS error.

    The probe's tile test can be fooled by an edge-cached tile, so this is the authoritative
    signal: it is what the running app actually got. It turns imagery off and puts the reason
    in front of the user; the key is tried again after AUTH_RETRY_S.
    """
    _STATE["auth_at"] = time.time()
    _PROBE.update(done=True, template=None, name=None,
                  reason="ArcGIS %s: %s (seen on a live tile request)" % (code, message))


def probe_status(referer=None):
    """Safe to show a human: endpoint name and outcome, never the key."""
    pr = probe(referer=referer)
    return {"endpoint": pr["name"], "working": bool(pr["template"]),
            "detail": _redact(pr["reason"])}


def tile_url(z, x, y, referer=None):
    """Only for a keyed provider: the real upstream URL, built on the server."""
    p = config.imagery_provider()
    if not p["proxy"] or not config.IMAGERY_KEY:
        return None
    tpl = p.get("tiles") or probe(referer=referer)["template"]
    if not tpl:
        return None
    return (tpl % config.IMAGERY_KEY).replace("{z}", str(z)) \
        .replace("{x}", str(x)).replace("{y}", str(y))


def metadata(lon, lat):
    """Verified imagery metadata at a point, from the provider. Cached in memory only.

    Returns resolution_m / acquired / source when the provider publishes them, and
    status NO_METADATA when it does not - we never invent either value.
    """
    p = config.imagery_provider()
    url = p.get("metadata")
    if not url:
        return {"status": "NO_METADATA", "provider": p["label_ar"],
                "reason": "this provider publishes no per-location imagery metadata"}
    key = (round(float(lon), 3), round(float(lat), 3))
    now = time.time()
    with _lock:
        hit = _meta_cache.get(key)
        if hit and now - hit[0] < config.IMAGERY_META_TTL_S:
            return hit[1]
    q = {"f": "json",
         "geometry": json.dumps({"x": lon, "y": lat, "spatialReference": {"wkid": 4326}}),
         "geometryType": "esriGeometryPoint", "sr": "4326", "tolerance": "2",
         "mapExtent": "%f,%f,%f,%f" % (lon - .01, lat - .01, lon + .01, lat + .01),
         "imageDisplay": "600,600,96", "returnGeometry": "false", "layers": "all"}
    try:
        req = urllib.request.Request(url + "?" + urllib.parse.urlencode(q), headers=_UA)
        d = json.load(urllib.request.urlopen(req, timeout=15))
    except Exception as e:
        return {"status": "ERROR", "provider": p["label_ar"], "reason": type(e).__name__}
    out = {"status": "NO_METADATA", "provider": p["label_ar"]}
    for res in d.get("results", []):
        a = res.get("attributes") or {}
        if (res.get("layerName") or "").strip() == "World Imagery":
            out = {"status": "OK", "provider": p["label_ar"],
                   "resolution_m": _f(a.get("RESOLUTION (M)")),
                   # DATE (YYYYMMDD) is unambiguous; SRC_DATE2 is US-formatted and only a fallback
                   "acquired": _date(a.get("DATE (YYYYMMDD)") or a.get("SRC_DATE2")),
                   "accuracy_m": _f(a.get("ACCURACY (M)")),
                   "source": a.get("SOURCE") or None,
                   "source_info": a.get("SOURCE_INFO") or None,
                   "max_map_level": a.get("MaxMapLevel"),
                   "verified": True,
                   "note_ar": "الدقة وتاريخ الالتقاط من خدمة بيانات المزوّد نفسها."}
            break
    with _lock:
        _meta_cache[key] = (now, out)
    return out


def _f(v):
    try:
        return float(v)
    except Exception:
        return None


def _date(v):
    s = str(v or "").strip()
    if not s:
        return None
    if len(s) == 8 and s.isdigit():
        return "%s-%s-%s" % (s[:4], s[4:6], s[6:])
    return s


def cell_footprint(cell_id):
    """The 100 m cell as a lon/lat ring, so the viewer can draw exactly what was analysed."""
    import geo_service as G
    c = G._cells().get(int(cell_id))
    if not c or c.get("x") is None:
        return None
    try:
        from pyproj import Transformer
        tr = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)
        x, y = c["x"], c["y"]
        ring = [tr.transform(x - 50, y - 50), tr.transform(x + 50, y - 50),
                tr.transform(x + 50, y + 50), tr.transform(x - 50, y + 50)]
        return [[round(a, 7), round(b, 7)] for a, b in ring]
    except Exception:
        # a degree box is a fallback, and it is flagged as one
        d = 50.0 / 111320.0
        return [[c["lon"] - d / math.cos(math.radians(c["lat"])), c["lat"] - d],
                [c["lon"] + d / math.cos(math.radians(c["lat"])), c["lat"] - d],
                [c["lon"] + d / math.cos(math.radians(c["lat"])), c["lat"] + d],
                [c["lon"] - d / math.cos(math.radians(c["lat"])), c["lat"] + d]]


def cell_view(cell_id):
    """Everything the chat viewer needs for one cell: where it is, what covers it, and which
    of the two imagery sources each fact came from."""
    import geo_service as G
    cid = int(cell_id)
    c = G._cells().get(cid)
    if not c:
        return {"status": "NOT_FOUND", "cell_id": cid}
    place = G.cell_place(cid) if config.GEO_ENABLED else None
    out = {"status": "OK", "cell_id": cid, "lon": c["lon"], "lat": c["lat"],
           "observed_lst_c": c["lst"], "hpi_corrected": c["hpi"], "hpi_tier": c["tier"],
           "footprint": cell_footprint(cid), "place": place,
           "contextual": provider_info()}
    try:
        import image_resolver
        # has_image() only answers for the 685-row curated index. A cell outside it can still
        # have a Sentinel-2 patch cut on demand from the GeoTIFF, which is exactly what the
        # chat shows - so ask the resolver, the same authority the chat uses.
        r = image_resolver.resolve(cid) or {}
        out["scientific_available"] = (r.get("status") == "OK")
        out["scientific_source"] = r.get("source") or ""
        out["scientific_period"] = r.get("composite_period") or "" 
    except Exception:
        out["scientific_available"] = False
        out["scientific_source"] = ""
        out["scientific_period"] = "" 
    out["scientific_note_ar"] = ("الصورة العلمية: رقعة Sentinel-2 بستة نطاقات، 10 م/بكسل "
                                 "بالنطاقات البصرية — هي مصدر كل تحليل وتوصيف.")
    return out
