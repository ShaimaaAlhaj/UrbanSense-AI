# -*- coding: utf-8 -*-
"""Step 2 of 2. INDEPENDENT check. Imports nothing from the application, nor shapely/pyproj.
Own Transverse Mercator (Krueger series), own exact polygon/cell areas (edge accumulation,
the method anti-aliasing rasterisers use), own closed-form circle/rectangle area.
Grid, observed LST and predicted baseline are read from the read-only source files.
Exit code 1 if any comparison exceeds its stated tolerance.
"""
import csv, io, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(REPO, "data", "heat")
BND = os.path.join(REPO, "data", "geo", "osm_boundaries_amman_v1.geojson")
BASE = os.path.join(REPO, "heat_engine")
TOL_CELL_M2, TOL_AREA_REL, TOL_C = 1.0, 5e-5, 5e-4
fails = []
def check(name, a, b, tol):
    ok = (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= tol)
    if not ok: fails.append((name, a, b, tol))
    return ok
# ------------------------------------------------------------------ projection
A_, F_ = 6378137.0, 1 / 298.257223563; n = F_ / (2 - F_); K0, LON0 = 0.9996, math.radians(33.0)
AA = A_ / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
al = [n/2 - 2*n**2/3 + 5*n**3/16 + 41*n**4/180, 13*n**2/48 - 3*n**3/5 + 557*n**4/1440, 61*n**3/240 - 103*n**4/140, 49561*n**4/161280]
e = math.sqrt(F_ * (2 - F_))
def tm(lon, lat):
    p, l = math.radians(lat), math.radians(lon) - LON0
    t = math.sinh(math.atanh(math.sin(p)) - e * math.atanh(e * math.sin(p)))
    xi, et = math.atan2(t, math.cos(l)), math.atanh(math.sin(l) / math.sqrt(1 + t*t))
    X = xi + sum(a * math.sin(2*(j+1)*xi) * math.cosh(2*(j+1)*et) for j, a in enumerate(al))
    Y = et + sum(a * math.cos(2*(j+1)*xi) * math.sinh(2*(j+1)*et) for j, a in enumerate(al))
    return 500000 + K0 * AA * Y, K0 * AA * X
def ring_xy(ring, step=0.00025):
    pts = [tuple(p[:2]) for p in ring]
    if pts[0] == pts[-1]: pts = pts[:-1]
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        m = max(1, int(math.ceil(math.hypot(x1-x0, y1-y0) / step)))
        out += [tm(x0 + (x1-x0)*k/m, y0 + (y1-y0)*k/m) for k in range(m)]
    return out
def sarea(r): return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(r, r[1:] + r[:1]))
# ------------------------------------------------------------------ grid (cells are 100 m, edges at multiples of 100)
grid, OBS = {}, {}
def src_csv():
    for root, _, fs in os.walk(SRC):
        for f in fs:
            if f.endswith(".csv"):
                h = io.open(os.path.join(root, f), encoding="utf-8-sig").readline()
                if "x_utm" in h and "observed_lst_c" in h and "hpi_corrected" in h: return os.path.join(root, f)
P = src_csv()
for r in csv.DictReader(io.open(P, encoding="utf-8-sig")):
    c = int(r["cell_id"]); grid[(int(round((float(r["x_utm"])-50)/100)), int(round((float(r["y_utm"])-50)/100)))] = c
    OBS[c] = float(r["observed_lst_c"]) if r["observed_lst_c"] else None
def poly_cells(rings):
    """rings: [(xy, +1 outer / -1 hole)] -> {(col,row): m2}. Exact, by edge accumulation."""
    xs = [p[0] for r, _ in rings for p in r]; ys = [p[1] for r, _ in rings for p in r]
    c0, r0 = int(min(xs)//100) - 1, int(min(ys)//100) - 1; nc, nr = int(max(xs)//100) - c0 + 2, int(max(ys)//100) - r0 + 2
    ar, cov = np.zeros((nr, nc)), np.zeros((nr, nc))
    for ring, sgn in rings:
        o = sgn * (1 if sarea(ring) > 0 else -1)
        for (xa, ya), (xb, yb) in zip(ring, ring[1:] + ring[:1]):
            ts = {0.0, 1.0}
            for a, b in ((xa, xb), (ya, yb)):
                if a != b:
                    lo, hi = sorted((a, b))
                    for g in range(int(lo//100)+1, int(math.ceil(hi/100))): ts.add((g*100 - a)/(b - a))
            ts = sorted(ts)
            for t0, t1 in zip(ts, ts[1:]):
                x0, y0, x1, y1 = xa+(xb-xa)*t0, ya+(yb-ya)*t0, xa+(xb-xa)*t1, ya+(yb-ya)*t1
                mx, my = (x0+x1)/2, (y0+y1)/2; c, r = int(mx//100), int(my//100); dy = (y1-y0)*o
                # each upward edge covers everything to its LEFT for a CCW ring
                ar[r-r0, c-c0] += dy * (mx - c*100); cov[r-r0, c-c0] += dy * 100
    left = np.cumsum(cov[:, ::-1], axis=1)[:, ::-1] - cov
    tot = ar + left
    return {(int(c)+c0, int(r)+r0): float(tot[r, c]) for r, c in zip(*np.nonzero(tot > 1e-6))}
def circ_cell(cx, cy, R, c, r):
    X0, X1, Y0, Y1 = c*100-cx, c*100+100-cx, r*100-cy, r*100+100-cy
    a, b = max(X0, -R), min(X1, R)
    if a >= b: return 0.0
    bp = {a, b}
    for y in (Y0, Y1):
        if abs(y) < R:
            for q in (-math.sqrt(R*R-y*y), math.sqrt(R*R-y*y)):
                if a < q < b: bp.add(q)
    S = lambda x: 0.5*(x*math.sqrt(max(R*R-x*x, 0)) + R*R*math.asin(max(-1, min(1, x/R))))
    bp = sorted(bp); tot = 0.0
    for p, q in zip(bp, bp[1:]):
        s = math.sqrt(max(R*R-((p+q)/2)**2, 0)); up, lo = min(Y1, s), max(Y0, -s)
        if up <= lo: continue
        I = S(q)-S(p); tot += (I if s < Y1 else Y1*(q-p)) - (-I if -s > Y0 else Y0*(q-p))
    return tot
def expected(s):
    if s["kind"] == "radius":
        cx, cy = tm(s["lon"], s["lat"]); R = float(s["radius_m"])
        d = {(c, r): circ_cell(cx, cy, R, c, r) for c in range(int((cx-R)//100), int((cx+R)//100)+1) for r in range(int((cy-R)//100), int((cy+R)//100)+1)}
        return math.pi*R*R, d
    if s["kind"] == "place":
        lvl, nm = s["place_key"].split("|"); want = {"liwa": "5", "municipality": "8"}[lvl]
        for f in json.load(io.open(BND, encoding="utf-8"))["features"]:
            p = f["properties"]
            if (p.get("name_ar") or p.get("name")) == nm and str(p.get("admin_level")) == want: g = f["geometry"]; break
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings = [(ring_xy(r, step=9), 1 if k == 0 else -1) for poly in polys for k, r in enumerate(poly)]
    elif s.get("parts"): rings = [(ring_xy(p), 1) for p in s["parts"]]
    else: rings = [(ring_xy(s["ring"]), 1)] + [(ring_xy(h), -1) for h in s.get("holes") or []]
    return sum(k*abs(sarea(r)) for r, k in rings), poly_cells(rings)
# ------------------------------------------------------------------ A. geometry
sel = json.load(io.open(HERE + r"\production_selections.json", encoding="utf-8")); W, rows = {}, []
for s in sel:
    if s.get("expect_status"):
        ok = s["prod_status"] == s["expect_status"] and not s["weights"]
        if not ok: fails.append((s["id"], s["prod_status"], s["expect_status"], "status"))
        rows.append({"id": s["id"], "label": s["label"], "status": s["prod_status"], "expected_status": s["expect_status"], "pass": ok}); continue
    A, d = expected(s); w = {grid[k]: v for k, v in d.items() if k in grid and v > 1.0}; W[s["id"]] = w
    pw = {int(c): v for c, v in s["weights"]}
    if len(pw) != len(s["weights"]): fails.append((s["id"], "duplicate cells", len(s["weights"]), len(pw)))
    diffs = [abs(w.get(c, 0) - pw.get(c, 0)) for c in set(w) | set(pw)]; mx = max(diffs)
    B, pB = sum(w.values()), sum(pw.values()); pA = s["coverage"]["selected_m2"]
    ok = check(s["id"]+" max cell diff m2", mx, 0, TOL_CELL_M2) & check(s["id"]+" grid area", pB, B, max(1.0, TOL_AREA_REL*B)) & check(s["id"]+" total area", pA, A, max(1.0, TOL_AREA_REL*A))
    if s.get("expect_m2"): ok &= check(s["id"]+" constructed area", pB, s["expect_m2"], max(0.5, 1e-4*s["expect_m2"]))
    rows.append({"id": s["id"], "label": s["label"], "status": "OK", "independent_selected_m2": A, "production_selected_m2": pA, "independent_grid_m2": B, "production_grid_m2": pB, "grid_diff_m2": pB-B, "max_single_cell_diff_m2": mx, "n_cells_independent": len(w), "n_cells_production": len(pw), "constructed_expected_m2": s.get("expect_m2"), "pass": bool(ok), "ms": s["ms"]})
json.dump(rows, io.open(HERE + r"\geometry_check.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# ------------------------------------------------------------------ B. scenarios
def base_csv():
    for root, _, fs in os.walk(BASE):
        if "node_modules" in root: continue
        for f in fs:
            if f == "Final_Baseline_LST_Predictions.csv": return os.path.join(root, f)
bp = base_csv(); rd = csv.DictReader(io.open(bp, encoding="utf-8-sig")); col = next(c for c in rd.fieldnames if "baseline_corrected" in c)
BC = {int(float(r["cell_id"])): float(r[col]) for r in rd}
ENG = {k: {int(r["cell_id"]): r for r in csv.DictReader(io.open(HERE + "\\engine_%s.csv" % k, encoding="utf-8"))} for k in ("trees3", "trees6", "roofs20", "pave20")}
REQ = {"trees3": 3.0, "trees6": 6.0, "roofs20": 20.0, "pave20": 20.0}; sc_rows = []
for p in json.load(io.open(HERE + r"\production_scenarios.json", encoding="utf-8")):
    w, E = W[p["id"]], ENG[p["scenario"]]; A = next(r["independent_selected_m2"] for r in rows if r["id"] == p["id"])
    v = {c: x for c, x in w.items() if c in BC and c in E and E[c]["lst_after"] != ""}
    m = {c: x for c, x in v.items() if E[c]["modified"] == "1"}; D = {c: float(E[c]["lst_after"]) - BC[c] for c in m}
    WV, WM = sum(v.values()), sum(m.values()); km = 1e-6; num = sum(D[c]*x for c, x in m.items())
    warm = {c: x for c, x in m.items() if D[c] > 1e-6}; cool = {c: x for c, x in m.items() if D[c] < -1e-6}
    ob = [(OBS[c], x) for c, x in w.items() if OBS[c] is not None]
    ind = {"area_selected_km2": A*km, "area_grid_km2": sum(w.values())*km, "area_valid_km2": WV*km, "area_eligible_km2": sum(x for c, x in v.items() if E[c]["eligible"] == "1")*km,
        "area_modified_km2": WM*km, "area_unchanged_km2": (WV-WM)*km, "area_missing_km2": max(A-WV, 0)*km, "area_cooling_km2": sum(cool.values())*km, "area_warming_km2": sum(warm.values())*km,
        "mean_simulated_change_over_treated_c": num/WM if WM else None, "mean_simulated_change_over_area_c": num/WV if WV else None,
        "max_cooling_c": min(D.values()) if cool else None, "max_warming_c": max(D.values()) if warm else None, "mean_warming_c": sum(D[c]*x for c, x in warm.items())/sum(warm.values()) if warm else None,
        "achieved_intensity_pp": sum(float(E[c]["applied_pp"])*x for c, x in m.items())/WM if WM else None, "requested_intensity_pp": REQ[p["scenario"]] if WM else p.get("requested_intensity_pp"),
        "mean_observed_lst_c": sum(a*x for a, x in ob)/sum(x for _, x in ob), "n_cells_modified": len(m), "n_cells_warming": len(warm), "n_cells_valid": len(v),
        "area_capacity_limited_km2": sum(x for c, x in m.items() if float(E[c]["applied_pp"]) < REQ[p["scenario"]]-1e-6)*km}
    ok = True
    for k, x in ind.items():
        tol = 0 if k.startswith("n_cells") else (max(6e-5, TOL_AREA_REL*(x or 0)) if k.endswith("km2") else 6e-5 if k.endswith("pp") else TOL_C if not k.endswith("area_c") else 2e-6)
        ok &= check("%s/%s %s" % (p["id"], p["scenario"], k), p.get(k), x, tol)
    sc_rows.append({"id": p["id"], "scenario": p["scenario"], "pass": bool(ok), **{"ind_"+k: x for k, x in ind.items()}})
json.dump(sc_rows, io.open(HERE + r"\scenario_check.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
x, y = tm(35.93, 31.95); print("own TM(35.93,31.95) = %.4f, %.4f" % (x, y)); print("sources:", P, "|", bp, col)
print("geometry: %d/%d pass | largest single-cell difference %.4f m2 | largest area difference %.3f m2" % (sum(r["pass"] for r in rows), len(rows), max(r.get("max_single_cell_diff_m2", 0) for r in rows), max(abs(r.get("grid_diff_m2", 0)) for r in rows)))
print("scenarios: %d/%d pass, %d values compared" % (sum(r["pass"] for r in sc_rows), len(sc_rows), len(sc_rows)*len(ind)))
for f in fails[:30]: print("FAIL", f)
sys.exit(1 if fails else 0)
