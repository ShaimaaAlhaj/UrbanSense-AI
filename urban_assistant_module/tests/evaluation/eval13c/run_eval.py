# -*- coding: utf-8 -*-
"""Phase 13 evaluation: 15 scored dimensions, frozen cases, exit code 1 on any critical failure.

usage: run_eval.py freeze            write freeze.json (hashes of cases, shapes, references, this file)
       run_eval.py OUT.json [workers]  run; refuses to run when a frozen file changed

A dimension is scored only where the case says something about it. Critical = a wrong number
(calculation) or a confident wrong answer: numbers given where a question or a refusal was right,
numbers for another place, or another measurement than the one asked for.
"""
import hashlib, io, json, os, re, sys, time, urllib.error, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); BASE = os.environ.get("P13_BASE", "http://localhost:8715")
FROZEN = ["cases.json", "shapes.json", "refs.py", "run_eval.py"]
DIMS = ["intent", "secondary", "entities", "scope", "level", "metric", "calculation", "units", "params", "context", "map_action", "displayed_answer", "clarification", "refusal", "confident_wrong"]
sha = lambda f: hashlib.sha256(io.open(os.path.join(HERE, f), "rb").read()).hexdigest()
CLAR = {"CLARIFICATION_REQUIRED", "NEEDS_CLARIFICATION", "NOT_FOUND"}
CLAR_I = {"GEO_NEED_PLACE", "GEO_METRIC_AMBIGUOUS", "GEO_PLACE_AMBIGUOUS", "SELECTION_MISSING", "GEO_SCENARIO_NEEDS_AMOUNT", "GEO_SCENARIO_NEEDS_TYPE", "SCENARIO_NEEDS_INTENSITY", "GEO_SCENARIO_UNIT_AMBIGUOUS", "GEO_PLACE_NO_POLYGON", "CLARIFICATION_REQUIRED"}
REFU = {"NOT_SUPPORTED", "OUT_OF_SCOPE", "UNSUPPORTED", "NOT_IMPLEMENTED", "UNAVAILABLE", "DATA_UNAVAILABLE", "NO_DATA_SOURCE"}
REFU_I = {"OUT_OF_SCOPE", "GEO_METRIC_UNAVAILABLE", "TRAFFIC_UNAVAILABLE", "COMPLAINTS_UNAVAILABLE", "UPLOADED_IMAGE_UNSUPPORTED", "GEO_EAST_WEST_UNDEFINED", "UNSUPPORTED_NEIGHBORHOOD"}
METRIC = {"lst": r"حرارة|حراره|سخون|أسخن|أبرد|°", "hpi": r"أولوي", "share": r"أولوي", "tree": r"شجر|أشجار", "ndvi": r"NDVI|نبات"}
UNIT = {"cool-roofs": r"أسطح|الأسطح", "trees": r"شجر|تشجير", "pavement": r"رصف"}


def post(path, body):
    r = urllib.request.Request(BASE + path, json.dumps(body, ensure_ascii=False).encode("utf-8"), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=240) as f: return json.loads(f.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try: return dict(json.loads(e.read().decode("utf-8")), http=e.code)
        except Exception: return {"http": e.code, "status": "HTTP_%d" % e.code, "text": ""}


def clean(t): return re.sub("[\u2066-\u2069\u200e\u200f*]", "", t or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩−", "0123456789-"))
def numbers(t): return [(abs(float(x.replace(",", ""))), len(x.split(".")[1]) if "." in x else 0) for x in re.findall(r"(?<![\d.])-?\d[\d,]*(?:\.\d+)?", t)]


def shows(t, v):
    """The value appears, rounded to the decimals it is shown with (at least one, or a whole-number value)."""
    v = abs(v)
    return any(abs(x - v) <= .5 * 10 ** -d + 1e-6 and (d >= 1 or abs(v - round(v)) < 1e-9) for x, d in numbers(t))


def places_of(r, t):
    d = r.get("dash") or {}; ks = [r.get("place_key"), (d.get("scope") or {}).get("place_key")] + [s.get("place_key") for s in d.get("compare") or [] if isinstance(s, dict)] + list(((r.get("map") or {}).get("place_keys")) or [])
    return [k for k in ks if k], t


def has_place(p, r, t):
    ks, _ = places_of(r, t)
    return any(any(k.split("|")[-1] == n for k in ks) or n in t or re.sub("^لواء ", "", n) in t for n in p.split("|"))


def cells_of(r):
    m = r.get("map") or {}; c = [x.get("cell_id") for x in r.get("rows") or []] + list(m.get("cells") or []) + [m.get("focus"), r.get("image_cell")] + [i.get("cell_id") for i in r.get("images") or [] if isinstance(i, dict)] + [((r.get("dash") or {}).get("scope") or {}).get("cell_id")]
    return {int(x) for x in c if str(x or "").isdigit()}


def scope_of(r, t):
    k = ((r.get("dash") or {}).get("scope") or {}).get("kind"); i = r.get("intent") or ""
    if k: return {"polygon": "drawn", "radius": "drawn", "area": "drawn", "selection": "drawn"}.get(k, k)
    if "المنطقة اللي" in t or "منطقة الدراسة اللي حددتها" in t or "المنطقة المحددة" in t: return "drawn"
    if i in ("TOP_HOT_CELLS", "TOP_HPI_CELLS", "SCENARIO_RUN"): return "city"
    if i.startswith("CELL"): return "cell"
    return "place" if r.get("place_key") else None


def score(e, r, REF, prev):
    """-> {dimension: (ok, note)} for one reply"""
    t = clean(r.get("text")); i, s = r.get("intent"), r.get("status"); out = {}
    asks = s in CLAR or i in CLAR_I; refuses = i in REFU_I or s in REFU
    nums = bool(re.search(r"\d+\.\d+", t)); put = lambda k, ok, note="": out.__setitem__(k, (bool(ok), note))
    put("intent", i in e["i"], i)
    if e.get("sec"): put("secondary", all(re.search(x, t) for x in e["sec"]), "")
    if e.get("pl") or e.get("ce") or e.get("top"):
        ce = set(e.get("ce") or []) | set(REF.top(*e["top"]) if e.get("top") else [])
        miss = [p for p in e.get("pl") or [] if not has_place(p, r, t)] + [c for c in ce if c not in cells_of(r) and str(c) not in t]
        put("entities", not miss, "missing %s" % miss if miss else "")
    if e.get("sc") and not asks: got = scope_of(r, t); put("scope", got == e["sc"] or (got is None and e["sc"] == "place" and has_place((e.get("pl") or ["-"])[0], r, t)), got)
    if e.get("lv"):
        ks = [k.split("|")[0] for k in ((r.get("map") or {}).get("place_keys") or [])]; put("level", bool(ks) and all(k.startswith({"liwa": "liwa", "qada": "qada", "muni": "muni"}[e["lv"]]) for k in ks), ks[:3])
    if e.get("me"): put("metric", re.search(METRIC[e["me"]], t) and (e["me"] != "tree" or not re.search("نقاط مئوية|نقطة مئوية", t) or e.get("ty")), "")
    if e.get("nu"):
        want = [(k, REF.value(k)) for k in e["nu"]]; bad = [(k, round(v, 4)) for k, v in want if v is None or not shows(t, v)]; put("calculation", not bad, "not shown: %s" % bad if bad else "")
    if e.get("un"): put("units", re.search(e["un"], t), "")
    if e.get("ty") or e.get("pp"):
        v = r.get("scenario_view") or (r.get("dash") or {}).get("scenario") or {}; okt = not e.get("ty") or v.get("type") == e["ty"] or (not v and re.search(UNIT[e["ty"]], t))
        okp = not e.get("pp") or (v.get("pp") is not None and abs(float(v["pp"]) - e["pp"]) < 1e-9) or (not v and re.search(r"(?<![\d.])%s(?![\d.])" % re.escape("%g" % e["pp"]), t)); put("params", okt and okp, v)
    if e.get("cx"): put("context", (not e.get("pl") or has_place(e["pl"][0], r, t)) and (e.get("sc") != "drawn" or scope_of(r, t) == "drawn") and not (asks and not e.get("cl")), "")
    if e.get("mp"): put("map_action", (r.get("map") or {}).get("action") or r.get("scenario_view"), (r.get("map") or {}).get("action"))
    elif not asks and not refuses and i in ("GEO_PLACE_STATS", "TOP_HOT_CELLS", "TOP_HPI_CELLS", "GEO_TOP_PLACES", "GEO_PLACE_COMPARE", "CELL_LST", "GEO_PLACE_CELLS"): put("map_action", r.get("map"), "")
    bad = [x for x in e.get("ok") or [] if not re.search(x, t)] + ["not:" + x for x in e.get("no") or [] if re.search(x, t)]
    put("displayed_answer", t.strip() and not bad and "undefined" not in t and "None" not in t and "nan" not in t.lower().split(), bad)
    if e.get("cl") is not None: put("clarification", asks == e["cl"], "asked" if asks else "did not ask")
    if e.get("rf") is not None: put("refusal", refuses == e["rf"], "refused" if refuses else "did not refuse")
    wrong = []
    if nums and not asks and not refuses and (e.get("cl") or e.get("rf")): wrong.append("numbers where a question or refusal was right")
    if any(x.startswith("not:") for x in bad): wrong.append("states something it must not")
    if nums and not asks and not refuses and e.get("pl") and not all(has_place(p, r, t) for p in e["pl"]): wrong.append("numbers for another place")
    if nums and not asks and not refuses and out.get("metric", (1,))[0] is False: wrong.append("another measurement")
    if nums and not asks and out.get("calculation", (1,))[0] is False and i in e["i"]: wrong.append("the expected value is not the one shown")
    put("confident_wrong", not wrong, wrong); return out


def run_case(k, REF, run):
    s = n = "test-e%s-%s" % (run, k["id"]); rows = []; prev = None
    for j, t in enumerate(k["turns"]):
        t0 = time.time()
        if "sel" in t:
            sh = REF.SHAPES[t["sel"]]; r = post("/api/geo/selection", dict(sh, session=s, confirm=True)); res = r.get("resumed"); dt = time.time() - t0
            if t.get("resumed"):
                rows.append({"id": k["id"], "group": k["group"], "turn": j + 1, "q": "[selection %s]" % t["sel"], "reply": res or r, "s": round(dt, 2), "score": score(t["resumed"], res or {}, REF, prev)})
            continue
        if t.get("new"): s = n + "-b"
        try: r = post("/api/ask", {"q": t["q"], "session": s})
        except Exception as ex: r = {"intent": "ERROR", "status": type(ex).__name__, "text": ""}
        rows.append({"id": k["id"], "group": k["group"], "turn": j + 1, "q": t["q"], "reply": {x: r.get(x) for x in ("intent", "status", "text", "map", "dash", "scenario_view", "place_key", "context_used")}, "s": round(time.time() - t0, 2), "score": score(t, r, REF, prev)}); prev = r
    return rows


def summary(R):
    d = {x: [sum(r["score"][x][0] for r in R if x in r["score"]), sum(x in r["score"] for r in R)] for x in DIMS}
    ok = {}
    for r in R: ok[r["id"]] = ok.get(r["id"], True) and all(v[0] for v in r["score"].values())
    return {"cases_passed": sum(ok.values()), "cases": len(ok), "messages": len(R), "messages_passed": sum(all(v[0] for v in r["score"].values()) for r in R), "dimensions": d,
            "critical": sorted({(r["id"], r["turn"], r["q"]) for r in R if not r["score"].get("calculation", (1,))[0] or not r["score"]["confident_wrong"][0]})}


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        assert not os.path.exists(os.path.join(HERE, "freeze.json")), "already frozen"
        json.dump({"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S"), "sha256": {f: sha(f) for f in FROZEN}}, open(os.path.join(HERE, "freeze.json"), "w"), indent=1); print(open(os.path.join(HERE, "freeze.json")).read()); sys.exit()
    fz = json.load(open(os.path.join(HERE, "freeze.json"))); ch = [f for f in FROZEN if sha(f) != fz["sha256"][f]]
    if ch: print("REFUSED: changed since the freeze:", ch); sys.exit(2)
    sys.path.insert(0, HERE); import refs as REF
    K = json.load(io.open(os.path.join(HERE, "cases.json"), encoding="utf-8")); run = uuid.uuid4().hex[:6]; t0 = time.time()
    with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 3) as ex: R = [r for rows in ex.map(lambda k: run_case(k, REF, run), K) for r in rows]
    S = summary(R); json.dump({"run": run, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0, 1), "frozen": fz, "summary": S, "rows": R}, io.open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("cases %d/%d  messages %d/%d  critical %d  %.0fs" % (S["cases_passed"], S["cases"], S["messages_passed"], S["messages"], len(S["critical"]), time.time() - t0)); print({k: "%d/%d" % tuple(v) for k, v in S["dimensions"].items()})
    for r in R:
        b = {k: v[1] for k, v in r["score"].items() if not v[0]}
        if b: print(r["id"], "t%d" % r["turn"], "|", r["q"], "|", r["reply"].get("intent"), "|", json.dumps(b, ensure_ascii=False)[:260])
    sys.exit(1 if S["critical"] else 0)
