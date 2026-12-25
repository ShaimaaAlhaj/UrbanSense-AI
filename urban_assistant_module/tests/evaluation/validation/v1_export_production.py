# -*- coding: utf-8 -*-
"""Step 1 of 2. Runs the PRODUCTION code and writes what it returned. No checking here.
   production_selections.json   weights + coverage for the 11 saved geometries + edge cases
   production_scenarios.json    the 44 scenario summaries
   engine_<scenario>.csv        the ENGINE's own per-cell output, called directly (raw features)
"""
import sys, json, csv, io, os, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "assistant", "backend"))
import selection_geometry as SG, geo_service as G, scenario_spatial as SP, scenario_service as SS
sels = json.load(io.open(os.path.join(HERE, "t1_saved_polygons.json"), encoding="utf-8"))["selections"]
# ---------------- edge cases, built in metres on the grid then expressed in lon/lat
import pyproj
inv = pyproj.Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True).transform
g = SG._grid(); i = int(len(g["id"]) // 2)
ids = set(zip(g["x"].tolist(), g["y"].tolist()))
# an interior cell: all 8 neighbours exist
for i in range(len(g["id"]) // 2, len(g["id"])):
    x, y = float(g["x"][i]), float(g["y"][i])
    if all((x + a * 100, y + b * 100) in ids for a in (-3, 0, 3) for b in (-3, 0, 3)): break
L = lambda pts: [list(inv(x + a, y + b)) for a, b in pts]
edge = [
 dict(id="E01", label="exactly one whole cell", kind="polygon", ring=L([(-50,-50),(50,-50),(50,50),(-50,50)]), expect_m2=10000),
 dict(id="E02", label="smaller than a cell (20 x 20 m), contains no centre", kind="polygon", ring=L([(20,20),(40,20),(40,40),(20,40)]), expect_m2=400),
 dict(id="E03", label="touches 4 cells around a corner, contains no centre", kind="polygon", ring=L([(30,30),(70,30),(70,70),(30,70)]), expect_m2=1600),
 dict(id="E04", label="half a cell", kind="polygon", ring=L([(-50,-50),(0,-50),(0,50),(-50,50)]), expect_m2=5000),
 dict(id="E05", label="irregular concave (L shape)", kind="polygon", ring=L([(-150,-150),(150,-150),(150,-50),(-50,-50),(-50,150),(-150,150)]), expect_m2=50000),
 dict(id="E06", label="300 x 300 m with a 100 x 100 m hole", kind="polygon", ring=L([(-150,-150),(150,-150),(150,150),(-150,150)]), holes=[L([(-50,-50),(50,-50),(50,50),(-50,50)])], expect_m2=80000),
 dict(id="E07", label="self-crossing bow-tie (repaired, two triangles)", kind="polygon", ring=L([(-100,-100),(100,100),(100,-100),(-100,100)]), expect_m2=20000, parts=[L([(-100,-100),(0,0),(-100,100)]), L([(100,-100),(100,100),(0,0)])]),
 dict(id="E08", label="duplicate closing point and repeated vertices", kind="polygon", ring=L([(-50,-50),(50,-50),(50,-50),(50,50),(-50,50),(-50,-50)]), expect_m2=10000),
 dict(id="E09", label="circle, 60 m, inside the grid", kind="radius", radius_m=60, lon=inv(x+10,y+5)[0], lat=inv(x+10,y+5)[1], expect_m2=3.141592653589793*3600),
 dict(id="E10", label="polygon wholly outside the study grid", kind="polygon", ring=[[35.0,31.0],[35.1,31.0],[35.1,31.1]], expect_status="OUTSIDE_STUDY_COVERAGE"),
 dict(id="E11", label="collinear points, no area", kind="polygon", ring=[[35.9,31.9],[35.91,31.9],[35.92,31.9]], expect_status="INVALID_GEOMETRY"),
 dict(id="E12", label="two points only", kind="polygon", ring=[[35.9,31.9],[35.91,31.9]], expect_status="INVALID_GEOMETRY"),
 dict(id="E13", label="unknown place key", kind="place", place_key="liwa|ماركا", expect_status="UNKNOWN_LOCATION"),
 dict(id="E14", label="NaN coordinate", kind="polygon", ring=[[35.9,31.9],[float("nan"),31.9],[35.92,31.95]], expect_status="INVALID_GEOMETRY"),
 dict(id="E15", label="circle straddling the grid edge", kind="radius", lon=36.0, lat=31.86, radius_m=1500),
]
out = []
for s in sels + edge:
    rec = dict(s)
    t = time.perf_counter()
    try:
        r = SG.select(s["kind"], ring=s.get("ring"), holes=s.get("holes"), lon=s.get("lon"), lat=s.get("lat"), radius_m=s.get("radius_m"), place_key=s.get("place_key"))
        rec.update(prod_status="OK", weights=[[c, w] for c, w in r["pairs"]], coverage=r["coverage"], repaired=r.get("repaired"))
    except SG.SelectionError as e:
        rec.update(prod_status=e.status, weights=[], coverage=getattr(e, "coverage", None))
    rec["ms"] = round(1000 * (time.perf_counter() - t), 2); out.append(rec)
json.dump(out, io.open(os.path.join(HERE, "production_selections.json"), "w", encoding="utf-8"), ensure_ascii=False)
SPECS = {"trees3": {"type":"trees","parameters":{"tree_increase_pp":3.0}}, "trees6": {"type":"trees","parameters":{"tree_increase_pp":6.0}},
 "roofs20": {"type":"cool-roofs","parameters":{"roof_reflectance_pp":20.0,"treated_fraction_pct":100.0,"data_mode":"standard","prioritize_hottest_20pct":False}},
 "pave20": {"type":"pavement","parameters":{"pavement_reflectance_pp":20.0,"treated_fraction_pct":100.0,"prioritize_hottest_20pct":False}}}
eng, _ = SS._engine(); st = eng.load_state()
RAW = {"trees3": lambda: eng.run_scenario_with_suggestions(3.0, None), "trees6": lambda: eng.run_scenario_with_suggestions(6.0, None),
 "roofs20": lambda: eng.run_coolroof_scenario_with_suggestions(20.0, None, 100.0, "standard", False),
 "pave20": lambda: eng.run_pavement_scenario_with_suggestions(20.0, None, 100.0, False)}
res = []
for k, spec in SPECS.items():
    raw = RAW[k]()
    with io.open(os.path.join(HERE, "engine_%s.csv" % k), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["cell_id","lst_after","eligible","modified","applied_pp","support_class"])
        for ft in raw["features"]:
            p = ft["properties"]; w.writerow([p["cell_id"], p["lst_after"], int(bool(p["eligible"])), int(bool(p["modified"])), p.get("delta_tree_pp_actual", p.get("applied_increment_pp")), p["support_class"]])
    for s, r in zip(sels, out):
        if s["kind"] == "place": o = SP.run_for_place(s["place_key"], spec, s["label"])
        else: o = SP.run_for_cells({c: w for c, w in r["weights"]}, spec, s["label"], coverage=r["coverage"])
        res.append({"id": s["id"], "label": s["label"], "scenario": k, **{a: b for a, b in o.items() if isinstance(b, (int, float, str)) or b is None}, "spec": spec})
json.dump(res, io.open(os.path.join(HERE, "production_scenarios.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("exported", len(out), "selections,", len(res), "scenario summaries")
