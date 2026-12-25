# -*- coding: utf-8 -*-
"""Reference values for the Phase 13 evaluation. Imports nothing from the application.

Own projection and own exact cell/shape areas (the code of validation/v2, sections before its
first check), the source CSV, the OSM boundaries, and the per-cell scenario output exported from
the research engine with the read-only baseline subtracted here.
"""
import csv, io, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(HERE, "..", "validation")
src = io.open(os.path.join(V, "v2_independent_check.py"), encoding="utf-8").read().split("# ------------------------------------------------------------------ A. geometry")[0]
ns = {"__file__": os.path.join(os.path.abspath(V), "v2_independent_check.py"), "__name__": "v2"}; exec(compile(src, "v2", "exec"), ns)
grid, OBS, expected, BND = ns["grid"], ns["OBS"], ns["expected"], ns["BND"]
CELL = {int(r["cell_id"]): r for r in csv.DictReader(io.open(ns["P"], encoding="utf-8-sig"))}
F = lambda c, k: float(CELL[c][k]) if CELL[c][k] not in ("", None) else None
ENG = {k: {int(r["cell_id"]): r for r in csv.DictReader(io.open(os.path.join(V, "engine_%s.csv" % k), encoding="utf-8"))} for k in ("trees3", "trees6", "roofs20", "pave20")}
SHAPES = json.load(io.open(os.path.join(HERE, "shapes.json"), encoding="utf-8"))
_w = {}


def names():
    out = []
    for f in json.load(io.open(BND, encoding="utf-8"))["features"]:
        p = f["properties"]; out.append((str(p.get("admin_level")), p.get("name_ar") or p.get("name")))
    return out


def weights(area):
    """{cell: m2}. area = "liwa|name" | "qada|name" | "muni|name" | "city" | "shape:id" """
    if area in _w: return _w[area]
    if area == "city": w = {c: 1e4 for c in CELL}
    else:
        if area.startswith("shape:"): s = SHAPES[area[6:]]
        else:
            lvl, nm = area.split("|"); g = None
            for f in json.load(io.open(BND, encoding="utf-8"))["features"]:
                p = f["properties"]
                if (p.get("name_ar") or p.get("name")) == nm and str(p.get("admin_level")) == {"liwa": "5", "qada": "6", "muni": "8"}[lvl]: g = f["geometry"]; break
            if g is None: raise KeyError(area)
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            rings = [(ns["ring_xy"](r, step=9), 1 if k == 0 else -1) for poly in polys for k, r in enumerate(poly)]
            w = {grid[k]: v for k, v in ns["poly_cells"](rings).items() if k in grid and v > 1.0}; _w[area] = w; return w
        w = {grid[k]: v for k, v in expected(s)[1].items() if k in grid and v > 1.0}
    _w[area] = w; return w


def mean(w, k, scale=1.0):
    p = [(F(c, k), x) for c, x in w.items() if F(c, k) is not None]
    return scale * sum(a * x for a, x in p) / sum(x for _, x in p) if p else None


def value(key):
    """key = "what:area" with what in lst hpi share tree ndvi km2 modkm2/treated/whole@scenario, or cell_lst:ID, cell_hpi:ID"""
    what, area = key.split(":", 1)
    if what == "cell_lst": return F(int(area), "observed_lst_c")
    if what == "cell_hpi": return F(int(area), "hpi_corrected")
    w = weights(area)
    if what == "lst": return mean(w, "observed_lst_c")
    if what == "ndvi": return mean(w, "ndvi")
    if what == "tree": return mean(w, "tree_fraction", 100)
    if what in ("hpi", "share"):
        e = {c: x for c, x in w.items() if CELL[c]["hpi_eligible"] == "True" and CELL[c]["hpi_corrected"] != ""}
        if not e: return None
        if what == "hpi": return mean(e, "hpi_corrected")
        return 100 * sum(x for c, x in e.items() if CELL[c]["hpi_tier"] in ("High", "Critical")) / sum(e.values())
    if what == "km2": return sum(w.values()) / 1e6
    what, sc = what.split("@"); E = ENG[sc]
    v = {c: x for c, x in w.items() if E.get(c) and E[c]["lst_after"] != ""}; m = {c: x for c, x in v.items() if E[c]["modified"] == "1"}
    d = sum((float(E[c]["lst_after"]) - F(c, "baseline_corrected_lst_c")) * x for c, x in m.items())
    if what == "modkm2": return sum(m.values()) / 1e6
    if not m: return None
    return d / sum(m.values()) if what == "treated" else d / sum(v.values())


def top(area, metric, n, low=False):
    w = weights(area)
    ids = [c for c in w if (OBS[c] is not None if metric == "lst" else CELL[c]["hpi_eligible"] == "True" and CELL[c]["hpi_corrected"])]
    k = "observed_lst_c" if metric == "lst" else "hpi_corrected"
    return sorted(ids, key=lambda c: (F(c, k) if low else -F(c, k), c))[:n]


def ranked(level, what, low=False):
    adm = {"liwa": "5", "qada": "6", "muni": "8"}[level]; r = []
    for a, nm in names():
        if a == adm and nm:
            try: v = value("%s:%s|%s" % (what, level, nm))
            except Exception: v = None
            if v is not None: r.append((v, nm))
    return [x[1] for x in sorted(r, reverse=not low)]


if __name__ == "__main__":
    for a in ("liwa|لواء ماركا", "liwa|لواء القويسمة", "liwa|لواء سحاب", "muni|صويلح", "city"):
        print(a, {k: round(value(k + ":" + a), 4) for k in ("lst", "hpi", "share", "tree", "ndvi", "km2")})
    for s in SHAPES: print(s, len(weights("shape:" + s)), "km2 %.4f" % (value("km2:shape:" + s)), "drawn %.4f" % (expected(SHAPES[s])[0] / 1e6), {k: value(k + ":shape:" + s) for k in ("lst", "share", "modkm2@trees3", "treated@trees3", "modkm2@roofs20")} if weights("shape:" + s) else "-")
    for l in ("liwa", "qada", "muni"): print(l, "lst", ranked(l, "lst")[:12], "| low", ranked(l, "lst", True)[:2], "| hpi", ranked(l, "hpi")[:2], "| tree", ranked(l, "tree")[:2], "| share", ranked(l, "share")[:2])
    print("treated marka", value("treated@trees3:liwa|لواء ماركا"), value("whole@trees3:liwa|لواء ماركا"), top("city", "lst", 3), top("city", "hpi", 3), top("city", "lst", 3, True), top("liwa|لواء ماركا", "lst", 3))
