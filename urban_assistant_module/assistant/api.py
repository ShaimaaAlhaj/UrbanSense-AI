"""Amman Urban Assistant — thin HTTP API bridging the approved web frontend (index.html) to the
EXISTING, validated Heat QA backend.

No new packages: pure Python standard library (http.server). It imports the already-built backend
modules from the Heat QA app and reuses them unchanged:
    query_router.answer()      -> parse + route an Arabic question (rule-based NLP)
    answer_formatter.presentation() -> natural Arabic text + structured render hints
    heat_retrieval (via query_router.hr()) -> the numbers (read-only validated data)
    image_loader               -> one RGB patch from the read-only zip

Endpoints:
    GET  /                 -> serves index.html (the approved frontend)
    GET  /twin             -> assistant_twin.html: the same assistant restyled in the Amman Urban
                              Digital Twin design, for preview before it is embedded there
    POST /api/ask  {q}     -> {text, rows, rank_field, map, image_cell}  (NO raw internal JSON)
    GET  /api/image/<id>   -> the cell's RGB PNG bytes, or 404
    GET  /api/cnn/status   -> Phase 8 CNN availability (diagnostic)
    GET  /api/cnn/<id>     -> the cell's CNN prediction + disagreement vs Dynamic World
    GET  /api/scenario/status -> Phase 9 scenario-engine availability (diagnostic)
    GET  /api/image/available?cells=a,b -> THE authoritative image-availability answer, so the
                              map and the assistant can never disagree about the same cell
    GET  /api/geo/status   -> Phase 11B geographic layer availability (diagnostic)
    GET  /api/geo/boundaries?level=5 -> verified boundary polygons (OSM, ODbL) for the map
    GET  /api/geo/places?q= -> place-name search (Arabic/English) for the map search box
    GET  /api/geo/cells?place_key= -> the cells of one verified boundary
    POST /api/geo/selection {kind,...} -> statistics for a radius / drawn polygon
    POST /api/geo/compare {items:[...]} -> user-defined comparison (e.g. East vs West)
    GET  /api/map/config   -> basemap + attribution + whether a satellite layer is configured
    GET  /api/imagery/config -> Phase 11C contextual imagery provider (never its key)
    GET  /api/imagery/meta?lon=&lat= -> VERIFIED provider resolution / acquisition date
    GET  /api/imagery/cell/<id> -> one cell: footprint, place, both imagery sources
    GET  /api/imagery/tile/z/x/y.jpg -> proxy, only for a provider that needs a key
    POST /api/ask  {q, session} -> adds images[] (multi-cell) and echoes the session id
    POST /api/session/reset {session} -> forget this session's conversational context

Run:  python api.py   (then open http://localhost:8715/platform/)
Nothing is written to any source dataset; the backend stays read-only.
"""
import os
# Phase 13: OpenBLAS reserves memory for every CPU thread, once for numpy and once for scipy.
# Nothing here multiplies large matrices, so one thread is enough: 1,291 MB became 586 MB on
# this machine with the same results. It must be set before numpy is imported.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import sys, json, re, time, gzip, urllib.parse, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# --- locate the approved frontend + the existing backend ---------------------
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)


def _load_env_file(path):
    """Optional settings from <repository>/.env (see .env.example). A variable that is already set
    wins. The imagery key is refused here on purpose: it is typed into the launcher and never
    kept in a file."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            k, eq, v = line.strip().partition("=")
            k, v = k.strip(), v.strip().strip('"')
            if not eq or k.startswith("#") or not v:
                continue
            if k in ("URBANSENSE_IMAGERY_KEY", "URBANSENSE_MAP_SAT_KEY"):
                print("  .env: %s was ignored. Type the key into the launcher instead." % k, flush=True)
                continue
            os.environ.setdefault(k, v)


_load_env_file(os.path.join(REPO_ROOT, ".env"))
INDEX_HTML = os.path.join(HERE, "index.html")
# The validated rule-based backend (query_router / answer_formatter / image_loader
# + config / arabic_nlp) now lives self-contained in ./backend. It still reads the
# heat data, HPI and RGB imagery read-only, from the folders named in config.py
# (inside this repository unless an environment variable says otherwise).
BACKEND_DIR = os.environ.get("URBANSENSE_BACKEND_DIR", os.path.join(HERE, "backend"))
sys.path.insert(0, BACKEND_DIR)

import query_router as qr          # noqa: E402  (existing backend — unchanged)
import answer_formatter as af      # noqa: E402
import image_loader                # noqa: E402
import image_resolver              # noqa: E402  (Phase 4 unified resolver; research path unchanged)
import caption_service             # noqa: E402  (Phase 7 evidence-grounded captions)
import cnn_service                 # noqa: E402  (Phase 8 secondary CNN prediction)
import scenario_service            # noqa: E402  (Phase 9 heat-scenario engine bridge)
import conversation                # noqa: E402  (Phase 10 session memory + multi-intent)
import session_store               # noqa: E402
import web_guard                   # noqa: E402  (Phase 13 host/origin/referrer/budget checks)
import heat_api                    # noqa: E402  (Phase 13 the heat website's API, read-only)
import config as _cfg              # noqa: E402

PORT = int(os.environ.get("URBAN_ASSISTANT_PORT", "8715"))

# The approved frontend is ~2.3 MB (fonts + 41k-cell data embedded inline). Read
# it once and keep a gzip copy so every page load serves the small compressed
# body instead of re-reading/re-compressing on each request.
_INDEX = {"raw": None, "gz": None}

def _load_index():
    if _INDEX["raw"] is None:
        with open(INDEX_HTML, "rb") as f:
            _INDEX["raw"] = f.read()
        _INDEX["gz"] = gzip.compress(_INDEX["raw"], 6)
    return _INDEX

# --- preserved qualitative scenario answer (G1/G2) --------------------------
# The Heat QA retrieval backend does not model greening scenarios; this approved qualitative
# explanation is preserved verbatim from the frontend so scenario questions keep working. No
# per-cell numbers are fabricated.
_SCENARIO_RE = re.compile(r"(سيناريو|تدخل|g1|g2|ndvi|تشجير|اشجار|اشجر)", re.I)
_SCENARIO_TEXT = ("سيناريو G1 يدرس زيادة الغطاء الشجري بمقدار 3 نقاط مئوية، وG2 بمقدار 6 نقاط مئوية "
                  "ضمن شروط الأهلية. مقدار التبريد المتوقع يعتمد على خصائص كل خلية، وهو تقدير دراسي "
                  "وليس قياسًا مرصودًا.")

def _norm(s):
    return (s or "").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").strip().lower()

def _map_from_presentation(mb):
    """Translate the internal map-button spec into a safe client map action (no raw JSON leaks)."""
    if not mb:
        return None
    cells = [int(c) for c in mb.get("cell_ids", [])]
    focus = mb.get("focus_cell")
    layer = mb.get("layer", "lst")
    if focus is not None:
        action = "focus"
    elif len(cells) >= 1:
        action = "highlight"
    else:
        action = "layer"
    return {"action": action, "layer": layer, "cells": cells,
            "focus": (int(focus) if focus is not None else None)}

def _rows_for(res):
    """Ranking rows (<=10) for TOP_* intents, else []. Values come straight from the backend."""
    I, S = res["intent"], res["status"]
    d = res.get("data") or {}
    if S == "OK" and I == "SCENARIO_RUN":
        # top cooled cells: the simulated value and its delta from the PREDICTED baseline
        rows = [{"cell_id": int(c["cell_id"]), "lst": c["simulated_scenario_lst_c"],
                 "delta": c["delta_lst_c"], "hpi": None, "tier": None}
                for c in (d.get("top_cooling_cells") or [])]
        return rows, ("scenario" if rows else None)
    if S != "OK" or I not in ("TOP_HOT_CELLS", "TOP_HPI_CELLS"):
        return [], None
    rows = []
    for c in d.get("cells", []):
        rows.append({"cell_id": int(c["cell_id"]),
                     "lst": c.get("observed_lst_c"),
                     "hpi": c.get("hpi_corrected"),
                     "tier": af.hpi_tier_ar(c.get("hpi_tier"))})
    return rows, ("hpi" if I == "TOP_HPI_CELLS" else "lst")

def answer_payload(q, session=None):
    q = (q or "").strip()
    if not q and not getattr(_cfg, "CONVERSATION_ENABLED", True):
        return {"text": "اكتب سؤالك عن حرارة خلية أو أولويتها أو أعلى الخلايا.",
                "rows": [], "rank_field": None, "map": None, "image_cell": None,
                "images": [], "images_more": 0, "session": session}
    # Phase 9: scenarios are now EXECUTED by the existing heat-website engine through the router.
    # The old static G1/G2 explanation is kept only as the rollback answer when execution is
    # switched off (URBANSENSE_SCENARIO_ENABLED=0), so disabling the flag restores Phase-7/8 text.
    if not getattr(_cfg, "SCENARIO_ENABLED", False) and _SCENARIO_RE.search(_norm(q)):
        return {"text": _SCENARIO_TEXT, "rows": [], "rank_field": None, "map": None,
                "image_cell": None, "images": [], "images_more": 0, "session": session}
    # Phase 10: the conversation layer adds session memory, contextual references and
    # multi-intent composition. A plain single-intent question still goes straight through
    # query_router.answer() inside it, so Phase <=9 answers are unchanged.
    if getattr(_cfg, "CONVERSATION_ENABLED", True):
        return conversation.ask(q, session)
    res = qr.answer(q)              # rollback path: stateless, exactly as in Phase 9
    pres = af.presentation(res)
    rows, rank_field = _rows_for(res)
    return {"text": pres["text"], "rows": rows, "rank_field": rank_field,
            "map": _map_from_presentation(pres.get("map_button")),
            "image_cell": pres.get("image_cell"), "images": [], "images_more": 0,
            "session": session}

class Handler(BaseHTTPRequestHandler):
    # HTTP/1.1 so the browser ends the body at Content-Length (not at connection
    # close); we still close each connection ourselves (Connection: close).
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):      # quiet console
        pass

    def _accepts_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def _send(self, code, body, ctype="application/json; charset=utf-8", gz=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        encoding = None
        if gz is not None and self._accepts_gzip():   # serve the small, pre-gzipped copy
            body, encoding = gz, "gzip"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        # the imagery key is restricted by referrer, so the page's origin must still be sent
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        if ctype.startswith("application/json"):
            self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(body)
            self.wfile.flush()
        except OSError:
            return
        # Let the kernel finish transmitting and collect the final ACKs before
        # socketserver's shutdown()/close() runs. On Windows, closing a socket
        # whose last segment is still unacknowledged aborts the connection with a
        # TCP RST and drops the tail — which truncated the page (lost </script> +
        # init draw()) and showed as ERR_CONNECTION_RESET. gzip keeps the body
        # small (~0.5 MB) so this window is tiny; a short size-scaled settle
        # covers the last round-trip without a fragile manual half-close.
        time.sleep(min(0.4, 0.04 + len(body) / 8_000_000))

    # ---- Phase 12B TASK 6: serving under a path prefix -------------------------------
    # Embedded in the React twin, the assistant is reached at /assistant/... so that the
    # iframe stays SAME-ORIGIN with the host page (no CORS, and the imagery proxy's
    # referrer check keeps working). Its HTML links assets absolutely - "/twin_map.js",
    # "/api/ask" - which under a prefix would resolve to the HOST's root and 404. So the
    # prefix is stripped from the request here, and added back to the absolute paths in
    # any HTML served, which is the only place they appear.
    BASE_PREFIXES = ("/assistant",)

    PLATFORM_DIR = os.environ.get("URBANSENSE_PLATFORM_DIR") or os.path.join(
        REPO_ROOT, "web_app", "frontend", "dist")
    _PLATFORM_TYPES = {
        ".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".webp": "image/webp", ".ico": "image/x-icon",
        ".woff": "font/woff", ".woff2": "font/woff2", ".geojson": "application/json",
        ".txt": "text/plain; charset=utf-8", ".map": "application/json",
    }

    def _serve_platform(self, path):
        """Serve the built React twin. Returns True when it answered the request."""
        root = os.path.abspath(self.PLATFORM_DIR)
        if not os.path.isdir(root):
            self._send(503, "the platform build is not present - run: npm run build",
                       "text/plain; charset=utf-8")
            return True
        rel = path[len("/platform"):].lstrip("/") or "index.html"
        rel = urllib.parse.unquote(rel)
        target = os.path.abspath(os.path.join(root, rel.replace("/", os.sep)))
        # never serve outside the build directory, whatever the request says
        if target != root and not target.startswith(root + os.sep):
            self._send(403, "forbidden", "text/plain; charset=utf-8")
            return True
        if os.path.isdir(target):
            target = os.path.join(target, "index.html")
        if not os.path.isfile(target):
            # a single-page app: unknown paths are routes, not missing files
            target = os.path.join(root, "index.html")
            if not os.path.isfile(target):
                self._send(404, "not built", "text/plain; charset=utf-8")
                return True
        try:
            with open(target, "rb") as f:
                body = f.read()
        except Exception:
            self._send(500, "read failed", "text/plain; charset=utf-8")
            return True
        ct = self._PLATFORM_TYPES.get(os.path.splitext(target)[1].lower(),
                                      "application/octet-stream")
        gz = gzip.compress(body, 6) if len(body) > 1024 and (
            "text" in ct or "javascript" in ct or "json" in ct or "svg" in ct) else None
        self._send(200, body, ct, gz=gz)
        return True

    @staticmethod
    def _record_selection(sid, b, out):
        """Store a CONFIRMED map selection on the session and resume what was parked.

        The version stamp is what lets a pending request prove which selection
        answered it, so a geometry drawn for an earlier question - or in another tab -
        is never silently reused. See backend/pending_intent.py.
        """
        import time as _t
        import session_store as _ss
        import conversation as _conv
        import pending_intent as _pi
        st = _ss.remember(sid, bump_selection_version=True)
        sel = {"kind": str(b.get("kind") or ""), "lon": b.get("lon"), "lat": b.get("lat"),
               "radius_m": b.get("radius_m"), "ring": b.get("ring"),
               "holes": b.get("holes"), "label_ar": b.get("label_ar"), "place_key": b.get("place_key"),
               "version": int(st.get("selection_version") or 0),
               "sid": sid, "made": _t.time()}
        _ss.remember(sid, geo_selection=sel,
                     geo_scope=("polygon" if sel["kind"] == "polygon" else sel["kind"]))
        st = _ss.get(sid)
        pr = st.get("pending_request")
        extra = {"selection_version": sel["version"], "session": sid}
        if _pi.is_live(pr):
            try:
                resumed = _conv.resume_after_selection(sid, st)
                if resumed is not None:
                    extra["resumed"] = resumed
            except Exception:
                import traceback
                sys.stderr.write("RESUME ERROR:\n" + traceback.format_exc())
                sys.stderr.flush()
        return extra

    def _strip_prefix(self, path):
        for pre in self.BASE_PREFIXES:
            if path == pre:
                return "/", pre
            if path.startswith(pre + "/"):
                return path[len(pre):] or "/", pre
        return path, ""

    @staticmethod
    def _rebase_js(body, prefix):
        """Prefix the root-relative API and asset URLs inside our own scripts."""
        try:
            t = body.decode("utf-8")
        except Exception:
            return body
        for lit in ("'", '"', "`"):
            for root in ("/api/", "/overlays/"):
                t = t.replace(lit + root, lit + prefix + root)
        return t.encode("utf-8")

    @staticmethod
    def _rebase_html(body, prefix):
        """Prepend the prefix to the page's own absolute URLs. Only root-relative
        paths are touched: http(s):// and // and already-prefixed stay as they are."""
        if not prefix:
            return body
        try:
            t = body.decode("utf-8")
        except Exception:
            return body
        for attr in ("src", "href"):
            t = re.sub(r'(?<=\b%s=")/(?!/)' % attr, prefix + "/", t)
        # fetch('/api/...') and the template literals the page builds its URLs with
        t = re.sub(r"(?<=fetch\(')/(?!/)", prefix + "/", t)
        t = re.sub(r"(?<=fetch\(`)/(?!/)", prefix + "/", t)
        t = re.sub(r"(?<=')/api/", prefix + "/api/", t)
        t = re.sub(r"(?<=`)/api/", prefix + "/api/", t)
        return t.encode("utf-8")

    def _refused(self, bucket=None):
        """True when the request was answered with a refusal. See backend/web_guard.py."""
        if not web_guard.host_ok(self.headers.get("Host")) \
                or not web_guard.origin_ok(self.headers.get("Origin")):
            self.close_connection = True
            self._send(403, {"status": "FORBIDDEN", "reason_ar": "الطلب مش من هاد الموقع."})
            return True
        if bucket and not web_guard.allow(bucket):
            self.close_connection = True
            self._send(429, {"status": "TOO_MANY_REQUESTS",
                             "reason_ar": "في طلبات كتير بنفس اللحظة. استنّى شوي وجرّب مرة تانية."})
            return True
        return False

    # the Heat and Traffic tabs are pages of the platform build that use root-absolute URLs
    PLATFORM_FOLDERS = ("/heat", "/traffic", "/static", "/assets")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if self._refused():
            return
        if any(path == f or path.startswith(f + "/") for f in self.PLATFORM_FOLDERS):
            fp = os.path.abspath(os.path.join(os.path.abspath(self.PLATFORM_DIR),
                                              urllib.parse.unquote(path).lstrip("/").replace("/", os.sep)))
            if fp.startswith(os.path.abspath(self.PLATFORM_DIR) + os.sep) and (
                    os.path.isfile(fp) or os.path.isfile(os.path.join(fp, "index.html"))):
                self._serve_platform("/platform" + path)
            else:
                self._send(404, "not found", "text/plain; charset=utf-8")
            return
        # Phase 12B TASK 7. The integrated React platform is served from THIS origin
        # under /platform/, because the ArcGIS key's referrer allowlist contains
        # http://localhost:8715 and http://127.0.0.1:8715 and nothing else. Run the
        # twin on its own dev port instead and the browser sends a Referer the key
        # does not allow, so authenticated imagery fails - serving both from one
        # origin is what makes the key work in the integrated site without asking
        # anyone to widen the allowlist.
        if path == "/platform" or path.startswith("/platform/"):
            if self._serve_platform(path):
                return
        # The React source references a few public assets with root-absolute URLs
        # ("/logo.webp"), which Vite's `base` does not rewrite because they are runtime
        # strings, not imports. Served under /platform/ they would resolve at this
        # server's root. Rather than edit the twin's source, serve such a file from the
        # build's own public root when it exists there and nothing else claims the path.
        if "/" not in path[1:] and "." in path and not path.startswith("/api"):
            _pf = os.path.join(os.path.abspath(self.PLATFORM_DIR), path.lstrip("/"))
            if os.path.isfile(_pf) and self._serve_platform("/platform" + path):
                return
        path, _prefix = self._strip_prefix(path)
        if path in ("/twin", "/twin/", "/assistant_twin.html"):
            # preview of the twin-styled page (same backend, same data, different skin)
            try:
                with open(os.path.join(HERE, "assistant_twin.html"), "rb") as f:
                    body = f.read()
                body = self._rebase_html(body, _prefix)
                self._send(200, body, "text/html; charset=utf-8", gz=gzip.compress(body, 6))
            except Exception:
                self._send(404, "assistant_twin.html not found", "text/plain; charset=utf-8")
            return
        if path == "/":                           # one front door: the integrated site
            self.send_response(302)
            self.send_header("Location", "/platform/")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            return
        if path == "/index.html":
            try:
                idx = _load_index()
                self._send(200, idx["raw"], "text/html; charset=utf-8", gz=idx["gz"])
            except Exception:
                self._send(500, "index.html not found", "text/plain; charset=utf-8")
            return
        m = re.fullmatch(r"/overlays/(overlay_[a-z]+\.png|overlays\.json)", path)
        if m:
            # the pre-rendered grid rasters the Leaflet map stretches over the street basemap
            fp = os.path.join(HERE, "overlays", m.group(1))
            try:
                with open(fp, "rb") as f:
                    body = f.read()
                ct = "image/png" if fp.endswith(".png") else "application/json; charset=utf-8"
                self._send(200, body, ct)
            except Exception:
                self._send(404, "overlay not found", "text/plain; charset=utf-8")
            return
        m = re.fullmatch(r"/api/map/sat/(\d{1,2})/(\d{1,7})/(\d{1,7})\.png", path)
        if m:
            # OPTIONAL high-resolution basemap. The provider key lives only in the server's
            # environment: the page asks this route, the route asks the provider. Nothing is
            # cached to disk, and with no provider configured the route simply does not work.
            prov, key = _cfg.MAP_SAT_PROVIDER, _cfg.MAP_SAT_KEY
            if not web_guard.referer_ok(self.headers.get("Referer"), PORT) \
                    or not web_guard.tile_ok(*m.groups()):
                self._send(403, "not available", "text/plain; charset=utf-8")
                return
            if self._refused("tiles"):
                return
            if not (prov and key):
                self._send(404, "no satellite provider configured",
                           "text/plain; charset=utf-8")
                return
            z, x, y = m.group(1), m.group(2), m.group(3)
            tpl = {"maptiler": "https://api.maptiler.com/tiles/satellite-v2/%s/%s/%s.jpg?key=%s",
                   "stadia": "https://tiles.stadiamaps.com/tiles/alidade_satellite/%s/%s/%s.jpg?api_key=%s",
                   }.get(prov.lower())
            if not tpl:
                self._send(404, "unsupported provider", "text/plain; charset=utf-8")
                return
            try:
                req = urllib.request.Request(tpl % (z, x, y, key),
                                             headers={"User-Agent": "urbansense-preview/1.0"})
                with urllib.request.urlopen(req, timeout=12) as r:
                    self._send(200, r.read(), r.headers.get("Content-Type", "image/jpeg"))
            except Exception:
                self._send(502, "tile fetch failed", "text/plain; charset=utf-8")
            return
        if path in ("/leaflet.js", "/leaflet.css", "/twin_map.js", "/twin_map.css",
                    "/twin_imagery.js", "/twin_imagery.css",
                    "/twin_chat.js", "/twin_chat.css", "/twin_session.js",
                    "/twin_dash.js", "/twin_dash.css"):
            # Leaflet is served from disk, never from a CDN: the preview must work offline and
            # must not call out to a third party.
            for cand in (os.path.join(HERE, "vendor", path.lstrip("/")),):
                try:
                    with open(cand, "rb") as f:
                        body = f.read()
                    ct = ("application/javascript; charset=utf-8" if path.endswith(".js")
                          else "text/css; charset=utf-8")
                    # Phase 12B TASK 6. Under a prefix the page's own scripts must call
                    # /assistant/api/... too - otherwise "/api/..." resolves at the HOST
                    # root, where the twin's proxy forwards it to a different backend and
                    # the map silently loads nothing.
                    if _prefix and path.endswith(".js"):
                        body = self._rebase_js(body, _prefix)
                    self._send(200, body, ct, gz=gzip.compress(body, 6))
                    return
                except Exception:
                    continue
            self._send(404, "leaflet not vendored", "text/plain; charset=utf-8")
            return
        m = re.fullmatch(r"/api/image/(\d+)", path)
        if m:
            cid = int(m.group(1))
            try:
                r = image_resolver.resolve(cid)        # (1) research zip, (2) operational disk, (3) on-demand*
                if r.get("status") == "OK":
                    png = image_resolver.load_bytes(r)
                    self._send(200, png, "image/png")
                    return
            except Exception:
                pass
            self._send(404, "no image", "text/plain; charset=utf-8")
            return
        if heat_api.handles("GET", path):
            code, body, ct = heat_api.call("GET", path)
            self._send(code, body, ct or "application/json; charset=utf-8")
            return
        if path == "/api/image/available":
            # Single source of truth for "does this cell have a satellite image?".
            # The map used to answer from a static research-500 flag embedded in the page,
            # while the assistant asked image_resolver (research 500 + targeted operational).
            # Both now ask this, so 71198 / 86248 cannot be "unavailable" on the map and
            # available in the chat. No image bytes are read: this is the cheap check.
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            raw = (q.get("cells") or [""])[0]
            ids, out = [], {}
            for part in raw.split(","):
                part = part.strip()
                if part.isdigit():
                    ids.append(int(part))
            for cid in ids[:64]:
                try:
                    avail = bool(image_resolver.has_image(cid))
                    ds = None
                    if avail:
                        row = image_resolver._index().get(cid) or {}
                        ds = row.get("dataset") or "research_500"
                    out[str(cid)] = {"available": avail, "dataset": ds}
                except Exception:
                    out[str(cid)] = {"available": False, "dataset": None, "status": "ERROR"}
            self._send(200, json.dumps({"resolver": "image_resolver.has_image",
                                        "cells": out}, ensure_ascii=False))
            return
        m = re.fullmatch(r"/api/imagery/tile/(\d{1,2})/(\d{1,7})/(\d{1,7})\.jpg", path)
        if m:
            import imagery_context
            if not web_guard.referer_ok(self.headers.get("Referer"), PORT):
                self._send(403, "imagery is served to this application's own pages only",
                           "text/plain; charset=utf-8")
                return
            if not web_guard.tile_ok(*m.groups()):
                self._send(404, "outside the study area or zoom range",
                           "text/plain; charset=utf-8")
                return
            if self._refused("tiles"):
                return
            # the browser's own Referer decides the auth check and is relayed upstream
            code, body, ct = imagery_context.fetch_tile(*m.groups(),
                                                        referer=self.headers.get("Referer"))
            self._send(code, body, ct)
            return
        m = re.fullmatch(r"/api/imagery/cell/(\d+)", path)
        if m:
            import imagery_context
            self._send(200, json.dumps(imagery_context.cell_view(int(m.group(1))),
                                       ensure_ascii=False, default=str))
            return
        if path.startswith("/api/imagery/"):
            from urllib.parse import parse_qs, urlparse
            import imagery_context
            q = parse_qs(urlparse(self.path).query)
            if path == "/api/imagery/probe":
                self._send(200, json.dumps(
                    imagery_context.probe_status(referer=self.headers.get("Referer")),
                    ensure_ascii=False))
                return
            if path == "/api/imagery/config":
                self._send(200, json.dumps(imagery_context.provider_info(),
                                           ensure_ascii=False))
                return
            if path == "/api/imagery/meta":
                try:
                    lon = float((q.get("lon") or ["0"])[0])
                    lat = float((q.get("lat") or ["0"])[0])
                except Exception:
                    self._send(400, "bad coordinates", "text/plain; charset=utf-8")
                    return
                self._send(200, json.dumps(imagery_context.metadata(lon, lat),
                                           ensure_ascii=False, default=str))
                return
            self._send(404, "not found", "text/plain; charset=utf-8")
            return
        if path.startswith("/api/analytics/"):
            self._analytics_get(path)
            return
        if path == "/api/traffic/runs":
            import transport_adapter
            body = json.dumps(transport_adapter.runs(), ensure_ascii=False).encode("utf-8")
            self._send(200, body, gz=gzip.compress(body, 5))
            return
        if (path.startswith("/api/geo/") or path == "/api/map/config"
                or path == "/api/cell/identify"):
            self._geo_get(path)
            return
        if path in ("/api/scenario/layers", "/api/scenario/overlay",
                    "/api/scenario/compare"):
            self._scenario_view(path)
            return
        if path == "/api/scenario/status":
            # diagnostic: is the existing scenario engine reachable, and if not WHICH component
            # is missing (this endpoint never runs a scenario)
            self._send(200, json.dumps(scenario_service.status(), ensure_ascii=False, default=str))
            return
        if path == "/api/cnn/status":
            # diagnostic only: is the secondary CNN loaded, and from which checkpoint
            self._send(200, json.dumps(cnn_service.status(), ensure_ascii=False, default=str))
            return
        m = re.fullmatch(r"/api/cnn/(\d+)", path)
        if m:
            # the CNN prediction exactly as the chat sees it: a secondary block beside the
            # Dynamic World evidence, with provenance and disagreement. Never authoritative.
            try:
                cap = caption_service.caption_for_cell(int(m.group(1)))
                body = {"cell_id": int(m.group(1)),
                        "evidence_status": cap.get("status"),
                        "evidence_struct": cap.get("struct"),
                        "cnn": cap.get("cnn") or {"status": "DISABLED"},
                        "authoritative": "dynamic_world_evidence"}
                self._send(200, json.dumps(body, ensure_ascii=False, default=str))
            except Exception as e:
                self._send(500, json.dumps({"status": "ERROR", "reason": str(e)}, ensure_ascii=False))
            return
        self._send(404, "not found", "text/plain; charset=utf-8")

    # ------------------------------------------------------------------ Phase 11B geography
    # ---------------- Phase 12B TASK 4: before/after scenario visualization -------------
    def _scenario_view(self, path):
        """Scenario layers, their PNGs and a two-scenario comparison.

        /api/scenario/layers?type=trees&pp=3[&place=<key>]
            runs the supported analysis and describes the layers it can draw.
        /api/scenario/overlay?type=&pp=&layer=&place=
            one layer as a transparent PNG, in the same pixel space as the heat
            overlays, so it lands exactly on top of them.
        /api/scenario/compare?type=&pp=<a>&pp2=<b>[&place=]
            the same area under two intensities, side by side.

        Every number is read from scenario_service / scenario_spatial. Nothing
        is recomputed here and no imagery of a future state is generated: these
        are data rasters.
        """
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(self.path).query)
        one = lambda k, d=None: (q.get(k) or [d])[0]
        try:
            import scenario_service as _ss, scenario_overlays as _so
        except Exception as e:
            self._send(500, json.dumps({"status": "ERROR", "reason": str(e)},
                                       ensure_ascii=False))
            return

        stype = (one("type", "trees") or "trees").strip()
        # Phase 13: the engine's own ids and parameter names. "coolroof" and
        # "albedo_increase_pp" never existed there, so both non-greening layers always
        # failed. The old spelling is accepted as an alias.
        stype = {"coolroof": "cool-roofs", "cool_roofs": "cool-roofs"}.get(stype, stype)
        PKEY = {"trees": "tree_increase_pp", "cool-roofs": "roof_reflectance_pp",
                "pavement": "pavement_reflectance_pp"}
        if stype not in PKEY:
            self._send(400, json.dumps({"status": "ERROR",
                                        "reason": "unsupported scenario type %r" % stype},
                                       ensure_ascii=False))
            return

        def spec_for(pp):
            try:
                v = float(pp)
            except Exception:
                return None
            if not (v == v and 0 < v <= 100):
                return None
            p = {PKEY[stype]: v}
            if stype != "trees":
                try:
                    tf = one("treated")
                    p["treated_fraction_pct"] = 100.0 if tf is None else float(tf)
                except Exception:
                    return None
                p["prioritize_hottest_20pct"] = False
            if stype == "cool-roofs":
                p["data_mode"] = "standard"
            return {"type": stype, "parameters": p, "scope": "all"}

        place = one("place")
        only = None
        place_label = None
        area = None
        if place and place.startswith("area:"):
            import area_registry
            area = area_registry.get(place)
            if area is None:
                self._send(404, {"status": "AREA_NOT_HELD", "place": place, "reason_ar":
                                 "ما عاد عندي حدود هاي المنطقة. ارسمها مرة تانية."})
                return
            only = [int(c) for c, w in area["pairs"] if w > 0]
            place_label = area["label_ar"]
        elif place:
            # Phase 13 TASK 7: a place that cannot be resolved is an error with a named
            # status. It used to fall back to the whole city without saying so.
            import selection_geometry as _sg
            pst = _sg.place_status(place)
            if pst["status"] != "OK":
                self._send(404, {"status": pst["status"], "place": place,
                                 "reason_ar": pst.get("reason_ar")})
                return
            import geo_service as _gs
            only = [int(c) for c, _ in _gs.cells_for_place(place)]
            place_label = pst["name_ar"]

        if path == "/api/scenario/overlay":
            layer = one("layer", "difference")
            spec = spec_for(one("pp", 3.0))
            if spec is None or layer not in _so.LAYERS:
                self._send(400, json.dumps({"status": "ERROR", "reason": "bad layer or pp"},
                                           ensure_ascii=False))
                return
            if not _so.available():
                self._send(503, json.dumps(
                    {"status": "UNAVAILABLE",
                     "reason_ar": "ما بقدر أرسم طبقات السيناريو: مكتبات الرسم مش متوفّرة عالخادم."},
                    ensure_ascii=False))
                return
            cells = _ss.cell_map_full(spec)
            if not cells:
                self._send(503, json.dumps({"status": "UNAVAILABLE",
                                            "reason": _ss.status().get("reason")},
                                           ensure_ascii=False))
                return
            ck = "%s|%s|%s" % (stype, one("pp"), one("treated", ""))
            png = _so.cached(ck, layer, lambda: _so.render(layer, cells, only),
                             only_key=(place or ""))
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(png)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(png)
            return

        def summarise(pp):
            spec = spec_for(pp)
            if spec is None:
                return None
            if area is not None:
                import scenario_spatial as _sp
                return _sp.run_for_cells(dict(area["pairs"]), spec, place_label,
                                         coverage=area["coverage"])
            if place and only:
                try:
                    import scenario_spatial as _sp
                    return _sp.run_for_place(place, spec, place_label)
                except Exception as e:
                    return {"status": "ERROR", "reason": str(e)}
            r = _ss.run(spec)
            return r

        if path == "/api/scenario/compare":
            a, b = one("pp", 3.0), one("pp2", 6.0)
            sa, sb = summarise(a), summarise(b)
            body = {"status": "OK", "type": stype, "place": place,
                    "place_name_ar": place_label,
                    "a": {"pp": a, "result": sa}, "b": {"pp": b, "result": sb},
                    "rule_ar": ("كل سيناريو بينقاس لحاله مقابل نفس الأساس المتوقَّع، "
                                "فالفرق بينهم فرق تأثير، مش فرق نقطة بداية."),
                    "unit_ar": "التغيّر بالدرجات المئوية؛ شدّة التدخّل بالنقاط المئوية."}
            self._send(200, json.dumps(body, ensure_ascii=False, default=str))
            return

        # /api/scenario/layers
        pp = one("pp", 3.0)
        res = summarise(pp)
        if res is None or res.get("status") != "OK":
            self._send(400 if res is None or res.get("status") == "INVALID_INPUT" else 503,
                       {"status": (res or {}).get("status") or "BAD_REQUEST", "type": stype,
                        "pp": pp, "reason": (res or {}).get("reason") or "bad pp value"})
            return
        body = {
            "status": "OK",
            "type": stype, "pp": pp, "place": place, "place_name_ar": place_label,
            "bounds": _so.bounds() if _so.available() else None,
            "renderable": bool(_so.available()),
            "layers": [{"id": L, "title_ar": _so.LAYER_AR[L],
                        "url": "/api/scenario/overlay?type=%s&pp=%s&layer=%s%s"
                               % (stype, urllib.parse.quote(str(pp)), L,
                                  ("&place=" + urllib.parse.quote(place)) if place else ""),
                        "legend": _so.legend(L)} for L in _so.LAYERS] if _so.available() else [],
            "summary": res,
            "change_rule_ar": "التغيّر المحاكى = المحاكاة ناقص الأساس المتوقَّع من النموذج — مش ناقص الحرارة المرصودة.",
            "not_imagery_ar": "هاي طبقات بيانات، مش صور أقمار صناعية لمستقبل متخيَّل.",
        }
        self._send(200, json.dumps(body, ensure_ascii=False, default=str))
        return

    _GRID_GZ = {}

    def _analytics_get(self, path):
        """The dashboard's read-only data: grid columns, ranking, a scenario's changed cells."""
        from urllib.parse import parse_qs, urlparse
        if self._refused("analytics"):
            return
        import analytics
        q = parse_qs(urlparse(self.path).query)
        one = lambda k, d=None: (q.get(k) or [d])[0]
        try:
            if path == "/api/analytics/grid":
                if "raw" not in self._GRID_GZ:
                    raw = json.dumps(analytics.grid(), separators=(",", ":")).encode("utf-8")
                    self._GRID_GZ.update(gz=gzip.compress(raw, 6), raw=raw)
                self._send(200, self._GRID_GZ["raw"], gz=self._GRID_GZ["gz"])
            elif path == "/api/analytics/ranking":
                self._send(200, analytics.ranking(one("level", "liwa"), one("metric", "lst")))
            elif path == "/api/analytics/scenario_cells":
                b = json.dumps(analytics.scenario_cells(one("type"), one("pp"))).encode("utf-8")
                self._send(200, b, gz=gzip.compress(b, 5))
            else:
                self._send(404, "not found", "text/plain; charset=utf-8")
        except analytics.ScopeError as e:
            self._send(400, {"status": e.status, "reason_ar": e.reason_ar})

    def _analytics_post(self, path):
        import analytics
        b = self._body()
        try:
            if path == "/api/analytics/summary":
                out = analytics.summary(b.get("scope") if isinstance(b.get("scope"), dict) else {})
            elif path == "/api/analytics/compare":
                sc = b.get("scopes")
                out = analytics.compare([s for s in sc if isinstance(s, dict)]
                                        if isinstance(sc, list) else [])
            elif path == "/api/analytics/scenario":
                out = analytics.scenario(b.get("scope") if isinstance(b.get("scope"), dict) else {},
                                         str(b.get("type") or ""), b.get("pp"))
            else:
                self._send(404, "not found", "text/plain; charset=utf-8")
                return
        except analytics.ScopeError as e:
            # 200 with a named status: the area is a legitimate question with no result
            self._send(200 if e.status not in ("BAD_REQUEST", "INVALID_AMOUNT") else 400,
                       {"status": e.status, "reason_ar": e.reason_ar, "coverage": e.coverage})
            return
        body = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
        self._send(200, body, gz=gzip.compress(body, 5))

    def _geo_get(self, path):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(self.path).query)
        one = lambda k, d=None: (q.get(k) or [d])[0]
        try:
            import geo_service, config as _cfg
        except Exception as e:
            self._send(500, json.dumps({"status": "ERROR", "reason": str(e)}, ensure_ascii=False))
            return
        if path == "/api/map/config":
            # The key itself NEVER leaves the server: the page only learns whether a
            # high-resolution basemap is configured, and tiles are proxied through /api/map/sat.
            self._send(200, json.dumps({
                "leaflet_enabled": bool(_cfg.MAP_LEAFLET_ENABLED),
                "street_basemap": {"url": _cfg.MAP_STREET_URL,
                                   "attribution": _cfg.MAP_STREET_ATTRIB,
                                   "max_zoom": _cfg.MAP_STREET_MAXZOOM,
                                   "is_public_osm": _cfg.MAP_STREET_IS_PUBLIC_OSM,
                                   "note_ar": ("خدمة OpenStreetMap العامة — مناسبة "
                                               "للمعاينة المحلية، وسياسة استخدامها ما "
                                               "بتسمح بحركة إنتاجية كثيفة.")
                                   if _cfg.MAP_STREET_IS_PUBLIC_OSM else ""},
                "satellite_configured": bool(_cfg.MAP_SAT_PROVIDER and _cfg.MAP_SAT_KEY),
                "satellite_provider": _cfg.MAP_SAT_PROVIDER or None,
                "satellite_note": ("يُشغَّل فقط بمزوّد مرخّص ومفتاح من البيئة؛ البلاطات "
                                   "ما بتتخزّن محلياً."),
                "boundaries_attribution": "حدود إدارية: OpenStreetMap (ODbL)",
                "heat_attribution": "حرارة السطح: لاندسات 2021–2025 (معالجة UrbanSense)",
                "geo_enabled": bool(_cfg.GEO_ENABLED)}, ensure_ascii=False))
            return
        if path == "/api/geo/status":
            self._send(200, json.dumps(geo_service.status(), ensure_ascii=False, default=str))
            return
        if path == "/api/cell/identify":
            import cell_identify
            from urllib.parse import parse_qs as _pq, urlparse as _up
            _q = _pq(_up(self.path).query)
            try:
                cid = int((_q.get("cell_id") or ["0"])[0])
            except Exception:
                self._send(400, json.dumps({"status": "BAD_REQUEST"}), "application/json")
                return
            self._send(200, json.dumps(cell_identify.identify(cid), ensure_ascii=False))
            return
        if path == "/api/geo/labels":
            import geo_service
            self._send(200, json.dumps({"labels": geo_service.map_labels(),
                                        "attribution": "أسماء الأماكن: OpenStreetMap (ODbL) "
                                                       "+ أمانة عمّان"},
                                       ensure_ascii=False))
            return
        if path == "/api/geo/boundaries":
            lvl = one("level", "5")
            try:
                with open(_cfg.GEO_BOUNDARIES_GEOJSON, encoding="utf-8") as f:
                    gj = json.load(f)
            except Exception as e:
                self._send(404, json.dumps({"status": "NO_DATA", "reason": str(e)},
                                           ensure_ascii=False))
                return
            want = {"5": ("5",), "6": ("6",), "8": ("8",), "all": ("4", "5", "6", "8")}.get(lvl, ("5",))
            feats = []
            for f in gj.get("features", []):
                p = f.get("properties") or {}
                if p.get("admin_level") in want or (lvl == "place" and p.get("place")):
                    lv = p.get("admin_level")
                    key = ({"5": "liwa", "6": "qada_nahiya", "8": "municipality"}.get(lv)
                           or "place_polygon") + "|" + (p.get("name_ar") or p.get("name") or "")
                    f = dict(f, properties=dict(p, place_key=key))
                    feats.append(f)
            self._send(200, json.dumps({"type": "FeatureCollection", "features": feats,
                                        "attribution": "© OpenStreetMap contributors (ODbL)"},
                                       ensure_ascii=False))
            return
        if path == "/api/geo/places":
            term = one("q", "") or ""
            if len(term.strip()) < 2:
                self._send(200, json.dumps({"results": []}, ensure_ascii=False))
                return
            res = geo_service.find(term, limit=12)
            self._send(200, json.dumps({"results": [
                {"key": g["key"], "name_ar": g["name_ar"], "name_en": g["name_en"],
                 "kind": g["kind"], "has_polygon": g["has_polygon"], "n_cells": g["n_cells"],
                 "lon": g.get("lon"), "lat": g.get("lat")} for g in res]}, ensure_ascii=False))
            return
        if path == "/api/geo/place":
            # One verified boundary -> the same statistics and the same Arabic wording the
            # assistant would give for it, so clicking a polygon and asking in words agree.
            import geo_router, answer_formatter as _af
            st = geo_service.place_stats(one("key", "") or "")
            if st.get("status") == "OK":
                st["text_ar"] = _af.format_arabic({"intent": "GEO_PLACE_STATS",
                                                   "status": "OK", "data": st}) or ""
            self._send(200, json.dumps(st, ensure_ascii=False, default=str))
            return
        if path == "/api/geo/cells":
            key = one("place_key", "") or ""
            import selection_geometry as _sg
            pst = _sg.place_status(key)
            if pst["status"] != "OK":
                self._send(404, pst)
                return
            cw = geo_service.cells_for_place(key)
            self._send(200, json.dumps({"place_key": key,
                                        "cells": [[int(c), round(w, 1)] for c, w in cw]},
                                       ensure_ascii=False))
            return
        self._send(404, "not found", "text/plain; charset=utf-8")

    MAX_BODY = 256 * 1024            # a 2,000-vertex outline is ~90 KB

    class _BadRequest(Exception):
        def __init__(self, code, status, reason_ar):
            super().__init__(status)
            self.code, self.status, self.reason_ar = code, status, reason_ar

    def _body(self):
        """The JSON object posted, complete. Phase 13: this used to read the first 4,000
        bytes and stop, so any outline of more than ~100 points arrived as broken JSON."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise self._BadRequest(400, "BAD_REQUEST", "طلب غير صالح.")
        if n < 0 or n > self.MAX_BODY:
            self.close_connection = True
            raise self._BadRequest(413, "GEOMETRY_TOO_LARGE",
                                   "الطلب أكبر من الحد المسموح. ارسم شكلاً بنقاط أقل.")
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            d = json.loads(raw.decode("utf-8"))
        except Exception:
            raise self._BadRequest(400, "BAD_JSON", "ما قدرت أقرأ الطلب.")
        if not isinstance(d, dict):
            raise self._BadRequest(400, "BAD_JSON", "ما قدرت أقرأ الطلب.")
        return d

    def do_POST(self):
        try:
            self._do_post()
        except self._BadRequest as e:
            self._send(e.code, {"status": e.status, "reason_ar": e.reason_ar,
                                "text": e.reason_ar})

    def _do_post(self):
        # the same prefix handling, so /assistant/api/ask reaches the chat
        _p0 = self.path.split("?", 1)[0]
        for _pre in self.BASE_PREFIXES:
            if _p0 == _pre or _p0.startswith(_pre + "/"):
                self.path = (self.path[len(_pre):] or "/")
                break
        path = self.path.split("?", 1)[0]
        bucket = {"/api/ask": "ask", "/api/geo/selection": "selection",
                  "/api/geo/compare": "selection", "/api/scenario": "scenario"}.get(path)
        if path.startswith("/api/session/"):
            bucket = "session"
        elif path.startswith("/api/analytics/"):
            bucket = "analytics"
        if self._refused(bucket):
            return
        if heat_api.handles("POST", path):
            code, body, ct = heat_api.call("POST", path, self._body())
            gz = gzip.compress(body, 4) if isinstance(body, bytes) and len(body) > 4096 else None
            self._send(code, body, ct or "application/json; charset=utf-8", gz=gz)
            return
        if path.startswith("/api/analytics/"):
            self._analytics_post(path)
            return
        if path in ("/api/session/reset", "/api/session/status", "/api/session/new"):
            # Each of these acts on ONE session, named by its own unguessable id. There is no
            # route that lists, counts or reads other sessions.
            sid = web_guard.sid(self._body().get("session"))
            if path == "/api/session/new":
                if sid:
                    session_store.drop(sid)
                self._send(200, {"status": "OK", "session": session_store.new_id(),
                                 "ttl_s": session_store.TTL_S})
            elif not sid:
                self._send(400, {"status": "BAD_REQUEST", "reason_ar": "طلب غير صالح."})
            elif path == "/api/session/reset":
                session_store.reset(sid)
                self._send(200, {"status": "OK", "session": sid})
            else:
                self._send(200, session_store.status(sid))
            return
        if path == "/api/session/selection_cancel":
            # Phase 12C TASK 3: the user pressed إلغاء. Drop the parked request and the
            # selection, so neither is resumed by a later message.
            try:
                import session_store as _ss
                b = self._body()
                sid = web_guard.sid(b.get("session"))
                if sid and _ss.peek(sid) is not None:
                    _ss.remember(sid, pending_request=False, geo_selection=False,
                                 geo_scope=False)
                self._send(200, {"status": "OK"})
            except Exception:
                self._send(200, {"status": "ERROR"})
            return
        if path in ("/api/geo/selection", "/api/geo/compare"):
            # Statistics for something the user drew or picked on the map. Everything here is
            # labelled by its selection kind, so a circle can never be read as a neighbourhood.
            try:
                import geo_router
                b = self._body()
                if path == "/api/geo/selection":
                    out = geo_router.selection_stats(
                        str(b.get("kind") or ""), b.get("label_ar"),
                        lon=b.get("lon"), lat=b.get("lat"),
                        radius_m=b.get("radius_m"), ring=b.get("ring"),
                        holes=b.get("holes"))
                else:
                    out = geo_router.compare_selections(list(b.get("items") or []))
                if out.get("status") == "OK":
                    import answer_formatter as _af
                    kind = "GEO_SELECTION_STATS" if path == "/api/geo/selection" \
                        else "GEO_PLACE_COMPARE"
                    out["text_ar"] = _af.format_arabic({"intent": kind, "status": "OK",
                                                        "data": out}) or ""
                # Phase 12C TASK 3. The map and the conversation must share ONE active
                # selection. When the page sends its session id, the confirmed geometry
                # is recorded there with a version stamp, and a request parked earlier
                # ("...بمنطقة ام الحيران") resumes by itself - the user does not retype
                # the question. Without a session id this behaves exactly as before.
                if path == "/api/geo/selection" and out.get("status") == "OK":
                    sid = web_guard.sid(b.get("session"))
                    if sid and bool(b.get("confirm")):
                        out.update(self._record_selection(sid, b, out))
                self._send(200, out)
            except self._BadRequest:
                raise
            except Exception:
                import traceback
                sys.stderr.write("GEO ERROR:\n" + traceback.format_exc()); sys.stderr.flush()
                self._send(200, {"status": "ERROR", "reason": "selection failed"})
            return
        if path != "/api/ask":
            self._send(404, "not found", "text/plain; charset=utf-8")
            return
        try:
            b = self._body()
            q = b.get("q", "")
            sid = web_guard.sid(b.get("session"))
            self._send(200, answer_payload(str(q)[:500], sid))
        except self._BadRequest:
            raise
        except Exception:
            # log server-side for diagnosis, but never leak a stack trace to the UI
            import traceback
            sys.stderr.write("ASK ERROR:\n" + traceback.format_exc())
            sys.stderr.flush()
            self._send(200, {"text": "صار خطأ بسيط بمعالجة السؤال. جرّب تعيد صياغته.",
                             "rows": [], "rank_field": None, "map": None, "image_cell": None,
                             "images": [], "images_more": 0})

if __name__ == "__main__":
    qr.hr()       # warm the backend (loads the validated CSV once) before serving
    _load_index()  # read + gzip the frontend once up front
    class _Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address):
            # a browser that closes the page mid-reply is not a fault of this server
            if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
                super().handle_error(request, client_address)

    srv = _Server(("127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    # Phase 13: "localhost" resolves to ::1 first on Windows. With only an IPv4 listener every
    # new connection waited about two seconds for that attempt to fail. Loopback only, as before.
    try:
        import socket
        import threading

        class _V6(_Server):
            address_family = socket.AF_INET6
            daemon_threads = True
        threading.Thread(target=_V6(("::1", PORT), Handler).serve_forever, daemon=True).start()
    except OSError:
        pass                                   # no IPv6 loopback on this machine
    def _warm():
        # Load what the first visitor would otherwise wait for, one thing at a time and off the
        # request path. Failing here changes nothing: the same work runs on the first request.
        for job in ("analytics.city", "analytics.grid", "analytics.ranking", "conversation.why"):
            try:
                import analytics
                if job == "analytics.city":
                    analytics.city()
                elif job == "analytics.grid":
                    analytics.grid()
                elif job == "analytics.ranking":
                    analytics.ranking("liwa", "lst")
                else:
                    import cell_predictors
                    cell_predictors._contribs()
            except Exception as e:
                sys.stderr.write("WARM-UP %s: %s\n" % (job, type(e).__name__))
    if os.environ.get("URBAN_ASSISTANT_WARM", "1") == "1":
        threading.Thread(target=_warm, daemon=True).start()
    print(f"Amman Urban Assistant API on http://localhost:{PORT}/  (backend: {BACKEND_DIR})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()
