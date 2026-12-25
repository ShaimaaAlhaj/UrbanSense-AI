# -*- coding: utf-8 -*-
"""T17: live checks of the running server plus a secret scan. Prints counts, never a secret."""
import http.client, io, json, os, re, sys, time
R = []
def req(method, path, body=None, headers=None, host="localhost:8715", raw=None):
    c = http.client.HTTPConnection("127.0.0.1", 8715, timeout=60); h = {"Host": host, "Content-Type": "application/json"}; h.update(headers or {})
    b = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    if b is not None: h["Content-Length"] = str(len(b))
    for k, v in h.items(): c.putheader(k, v)
    c.endheaders()
    try:
        if b: c.send(b)
    except OSError: pass
    try: r = c.getresponse(); d = r.read(); return r.status, d, dict(r.getheaders())
    except (OSError, http.client.HTTPException) as e: return type(e).__name__, b"", {}
    finally: c.close()
def check(name, ok, seen): R.append({"check": name, "ok": bool(ok), "seen": str(seen)[:160]}); print("PASS" if ok else "FAIL", name, "|", str(seen)[:110])
J = lambda b: json.loads(b.decode("utf-8")) if b[:1] in b"{[" else {}
s = req("GET", "/platform/"); check("the site answers on localhost", s[0] == 200, s[0])
check("another host name is refused", req("GET", "/platform/", host="evil.example")[0] == 403, "403 expected")
check("another site's origin is refused", req("POST", "/api/ask", {"q": "x", "session": "sec1"}, {"Origin": "https://evil.example"})[0] == 403, "403 expected")
check("a sandboxed page (origin null) is refused", req("POST", "/api/ask", {"q": "x", "session": "sec1"}, {"Origin": "null"})[0] == 403, "403 expected")
cors = {k.lower(): v for k, v in req("POST", "/api/ask", {"q": "شو حرارة صويلح؟", "session": "sec1"}, {"Origin": "http://localhost:8715"})[2].items()}
check("no wildcard cross-origin permission", cors.get("access-control-allow-origin", "") != "*", cors.get("access-control-allow-origin", "not sent"))
for p in ("/..%2f..%2fapi.py", "/platform/..%2f..%2f..%2fapi.py", "/../backend/config.py", "/platform/%2e%2e/%2e%2e/web_guard.py", "/api.py", "/backend/config.py", "/start_platform.ps1"):
    st, b, _ = req("GET", p); check("file outside the site is not served: " + p, b"import " not in b and b"param(" not in b, st)
check("picture proxy refuses requests from elsewhere", req("GET", "/api/imagery/tile/15/13332/19653.jpg")[0] in (403, 404), req("GET", "/api/imagery/tile/15/13332/19653.jpg")[0])
b = req("GET", "/api/imagery/config", headers={"Referer": "http://localhost:8715/platform/"})[1]; check("settings sent to the page hold no key and no provider address", not re.search(rb"AAPT|AAPK|token=|arcgisonline|arcgis\.com", b), len(b))
big = [[35.9 + (i % 200) * 1e-4, 31.9 + (i // 200) * 1e-4] for i in range(60000)]
st, b, _ = req("POST", "/api/geo/selection", {"kind": "polygon", "ring": big, "session": "sec2", "confirm": True}); check("a drawing with 60,000 corners is refused", st in (400, 413, "ConnectionAbortedError", "ConnectionResetError") or J(b).get("status") not in ("OK", None), (st, b[:60]))
t = time.time(); st, b, _ = req("POST", "/api/geo/selection", {"kind": "polygon", "ring": [[30, 25], [45, 25], [45, 38], [30, 38]], "session": "sec2", "confirm": True}); check("a drawing the size of the region is refused or answered quickly", time.time() - t < 5, (st, J(b).get("status"), round(time.time() - t, 2)))
st, b, _ = req("POST", "/api/geo/selection", {"kind": "polygon", "ring": [[35.90, 31.95], [35.95, 31.99], [35.95, 31.95], [35.90, 31.99]], "session": "sec2", "confirm": True}); two = 2 * .5 * (.04 * 110885) * (.025 * 94540) / 1e6; check("a self-crossing drawing is measured as its two parts, within 0.5 %%, not as nonsense (%.2f km2)" % two, abs((J(b).get("area_km2") or 0) - two) / two < .005, (st, J(b).get("area_km2")))
for n, ring in (("two corners", [[35.9, 31.9], [35.95, 31.95]]), ("text instead of numbers", [["a", "b"], [1, 2], [3, 4]]), ("not-a-number", [[float("nan"), 31.9], [35.95, 31.95], [35.9, 31.99]])):
    st, b, _ = req("POST", "/api/geo/selection", {"kind": "polygon", "ring": ring, "session": "sec2", "confirm": True}); check("invalid drawing is refused in words: " + n, st != 500 and J(b).get("status") != "OK", (st, J(b).get("status")))
st, b, _ = req("POST", "/api/analytics/scenario", {"scope": {"kind": "city"}, "type": "trees", "pp": 500}); check("an impossible amount is refused", st == 400 or J(b).get("status") != "OK", (st, b[:80]))
st, b, _ = req("POST", "/api/ask", raw=b"{broken"); check("broken request text does not crash the server", st in (200, 400), st)
st, b, _ = req("POST", "/api/ask", {"q": "ا" * 200000, "session": "sec3"}); check("a very long message is refused or cut", st in (200, 400, 413, "ConnectionAbortedError", "ConnectionResetError"), st)
st, b, _ = req("POST", "/api/ask", {"q": "<img src=x onerror=alert(1)>", "session": "sec3"}); check("markup in a message is not echoed as markup", b"<img src=x" not in b, st)
st, b, _ = req("POST", "/api/ask", {"q": "وأولويتها؟", "session": "../../etc"}); check("an odd session number is not accepted as a path", st in (200, 400), st)
b = req("GET", "/api/session/stats")[1]; check("the list of sessions is not public", b"sec1" not in b, len(b))
b = b"".join(req("POST", "/api/ask", {"q": q, "session": "sec4"})[1] for q in ("شو حرارة صويلح؟", "لو زدنا التشجير 3 نقاط مئوية بماركا")); check("answers hold no local file paths or error traces", not re.search(rb"Traceback|[A-Z]:\\\\\\\\|site-packages", b), len(b))
# secret scan: this release, the project code and the built site
KEY = re.compile(rb"AAP[TK][A-Za-z0-9_\-\.]{40,}|AIza[0-9A-Za-z_\-]{35}|sk-[A-Za-z0-9]{32,}|ghp_[A-Za-z0-9]{36}")
hits, n = [], 0; roots = [os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))]
for root in roots:
    for d, ds, fs in os.walk(root):
        ds[:] = [x for x in ds if x not in ("node_modules", ".git", ".venv")]
        for f in fs:
            p = os.path.join(d, f)
            if os.path.getsize(p) > 60e6: continue
            n += 1
            # charts stored inside notebooks are base64 text, where any four letters can appear by chance
            if KEY.search(re.sub(rb'"image/(?:png|jpeg)": ?"[^"]*"', b"", open(p, "rb").read())): hits.append(p)
check("no provider key in %d files of the project and the site" % n, not hits, hits or "none")
json.dump(R, io.open("security.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(sum(r["ok"] for r in R), "/", len(R)); sys.exit(any(not r["ok"] for r in R))
