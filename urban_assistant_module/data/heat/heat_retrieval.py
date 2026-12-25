"""
UrbanSense-AI — Workstream A4: heat/HPI/image retrieval functions.
All values are COMPUTED FROM STORED DATA (the integrated CSV). No LLM generates numbers.
Every function returns a dict whose "status" is one of:
    OK | NO_DATA | NOT_SUPPORTED | INVALID_INPUT
so the future NLP layer can refuse gracefully. Run `python heat_retrieval.py` to execute the
assertion-based self-tests (exits non-zero on any failure).

Scientific labelling (verified against the authoritative HPI source, 2026-11):
  * hpi_corrected            = corrected baseline HPI (point value).
  * hpi_scenario_lower/upper = MISSING-POPULATION exposure scenario. For NO_DATA cells the
      exposure term (weight 0.30) is unknown so HPI is bounded by exposure=0 (lower) and
      exposure=1 (upper) -> a 30-point HYPOTHETICAL range. For eligible cells both equal the
      point HPI. This is NOT a statistical confidence interval and NOT a robustness/certainty
      claim.  Source: HPI_Validation_2026/scripts/step4_hpi_sensitivity.py lines 283-304
      ("missing-population sensitivity (scenario, not CI)") and New_Columns_Data_Dictionary.csv.
  * hpi_std_alts             = SD of HPI across alternative methodological configurations
      (weights/LST/facility/combined) = methodological SENSITIVITY, not validation.
"""
import os, json, math
import numpy as np, pandas as pd

OUT = os.path.dirname(os.path.abspath(__file__))
INTEG = os.path.join(OUT, "Integrated_Heat_HPI_Image_Dataset_2026.csv")
ALLOWED_STATUSES = {"OK", "NO_DATA", "NOT_SUPPORTED", "INVALID_INPUT"}
_DF = None

def _load():
    global _DF
    if _DF is None:
        _DF = pd.read_csv(INTEG)
    return _DF

def _nd(reason, **extra):
    d = {"status": "NO_DATA", "reason": reason}; d.update(extra); return d

def _invalid(reason, **extra):
    d = {"status": "INVALID_INPUT", "reason": reason}; d.update(extra); return d

# ---- A2: one shared, safe cell-id normalizer (no silent rounding) ----
def _normalize_cell_id(cell_id):
    """Return (True, int) for a valid integer id, else (False, reason).
    Accepts int or a pure-digit string (surrounding whitespace allowed). Rejects None/NaN,
    empty/whitespace strings, non-digit text, floats/decimal strings, bools, and other types."""
    if cell_id is None:
        return (False, "cell_id is None/missing")
    if isinstance(cell_id, bool):
        return (False, "bool is not a valid cell_id")
    if isinstance(cell_id, (int, np.integer)):
        return (True, int(cell_id))
    if isinstance(cell_id, (float, np.floating)):
        if math.isnan(float(cell_id)):
            return (False, "cell_id is NaN/missing")
        return (False, f"decimal/float cell_id not accepted (no silent rounding): {cell_id!r}")
    if isinstance(cell_id, str):
        s = cell_id.strip()
        if s == "":
            return (False, "empty cell_id string")
        if s.isdigit():                       # pure digits only; '71198.0', '-5', 'abc' rejected
            return (True, int(s))
        return (False, f"non-integer cell_id string: {cell_id!r}")
    return (False, f"unsupported cell_id type: {type(cell_id).__name__}")

# ---- scientific guardrails attached to every heat/HPI answer ----
LST_CAVEAT = ("observed_lst_c is LAND-SURFACE temperature (Landsat JJA 2021-2025 median), "
              "NOT air temperature and NOT a real-time or 2025 value.")
HPI_CAVEAT = ("HPI is EXPERIMENTAL and NOT independently validated. Scenario bounds are a "
              "missing-population scenario, NOT a confidence interval. Missing HPI (585 cells) "
              "means population/HPI unavailable, NOT low priority.")
SENS_NOTE = ("hpi_std_alts = SD of HPI across alternative methodological configurations "
             "(weights/LST/facility/combined); higher = less stable. Methodological SENSITIVITY "
             "only, NOT independent scientific validation.")

def get_lst_by_cell(cell_id):
    ok, norm = _normalize_cell_id(cell_id)
    if not ok: return _invalid(norm)
    df = _load(); r = df[df.cell_id == norm]
    if r.empty: return _nd(f"cell_id {norm} not in grid")
    v = r.observed_lst_c.iloc[0]
    if pd.isna(v): return _nd(f"no observed LST for cell {norm}")
    return {"status":"OK","cell_id":norm,"observed_lst_c":round(float(v),3),"caveat":LST_CAVEAT}

def get_hpi_by_cell(cell_id):
    ok, norm = _normalize_cell_id(cell_id)
    if not ok: return _invalid(norm)
    df = _load(); r = df[df.cell_id == norm]
    if r.empty: return _nd(f"cell_id {norm} not in grid")
    row = r.iloc[0]
    lo = None if pd.isna(row.hpi_scenario_lower) else round(float(row.hpi_scenario_lower),3)
    hi = None if pd.isna(row.hpi_scenario_upper) else round(float(row.hpi_scenario_upper),3)
    if pd.isna(row.hpi_corrected):
        # population NO_DATA: main score stays NO_DATA; scenario range is explicitly hypothetical
        return _nd(f"HPI unavailable for cell {norm} (population data unavailable)",
                   cell_id=norm, hpi_tier=row.hpi_tier,
                   hypothetical_population_scenario={
                       "lower": lo, "upper": hi,
                       "width": None if (lo is None or hi is None) else round(hi-lo,3),
                       "note":"HYPOTHETICAL HPI range if the unknown population-exposure term were "
                              "0 (lower) to 1 (upper). This is NOT an observed priority score; do "
                              "not rank cells on it."},
                   caveat=HPI_CAVEAT)
    # eligible cell: point HPI. Scenario bounds collapse to the point value (population is known).
    pop_scenario_applies = not bool(np.isclose(lo, hi)) if (lo is not None and hi is not None) else False
    sens = {
        "hpi_std_alts": None if pd.isna(row.hpi_std_alts) else round(float(row.hpi_std_alts),3),
        "hpi_rank_std_alts": None if pd.isna(row.hpi_rank_std_alts) else round(float(row.hpi_rank_std_alts),1),
        "always_critical_all_methods": bool(row.always_critical_all_methods),
        "always_top10pct_all_methods": bool(row.always_top10pct_all_methods),
        "note": SENS_NOTE}
    return {"status":"OK","cell_id":norm,
            "hpi_corrected":round(float(row.hpi_corrected),3),
            "hpi_tier":row.hpi_tier,"hpi_eligible":bool(row.hpi_eligible),
            "population_scenario":{
                "applies": pop_scenario_applies,          # False for eligible cells
                "lower": lo, "upper": hi,
                "note":"Missing-population exposure scenario. For this eligible cell it collapses "
                       "to the point HPI because population is KNOWN. NOT a confidence interval, "
                       "NOT a certainty or robustness claim."},
            "methodological_sensitivity": sens,
            "caveat":HPI_CAVEAT}

def get_image_by_cell(cell_id):
    ok, norm = _normalize_cell_id(cell_id)
    if not ok: return _invalid(norm)
    df = _load(); r = df[df.cell_id == norm]
    if r.empty: return _nd(f"cell_id {norm} not in grid")
    if not bool(r.image_available.iloc[0]):
        return _nd(f"no satellite image for cell {norm} (image absence != heat-data absence)",
                   cell_id=norm)
    row = r.iloc[0]
    return {"status":"OK","cell_id":norm,"source":row.image_source,
            "rgb_archive":row.rgb_archive,"rgb_internal_path":row.rgb_internal_path,
            "multispectral_source_zip":row.multispectral_source_zip,
            "multispectral_internal_npz_path":row.multispectral_internal_npz_path,
            "image_quality_status":row.image_quality_status,
            "composite_period":row.satellite_composite_period}

def top_lst_cells(n=10):
    df = _load().dropna(subset=["observed_lst_c"])
    t = df.nlargest(n, "observed_lst_c")[["cell_id","observed_lst_c","hpi_tier","image_available"]]
    return {"status":"OK","n":int(len(t)),"caveat":LST_CAVEAT,
            "cells":[{"cell_id":int(c),"observed_lst_c":round(float(l),3),"hpi_tier":tt,
                      "image_available":bool(im)} for c,l,tt,im in t.itertuples(index=False)]}

def hpi_ranking(n=10, eligible_only=True):
    df = _load()
    if eligible_only: df = df[df.hpi_eligible == True]
    df = df.dropna(subset=["hpi_corrected"])
    t = df.nlargest(n, "hpi_corrected")[["cell_id","hpi_corrected","hpi_tier","observed_lst_c"]]
    return {"status":"OK","n":int(len(t)),"eligible_only":eligible_only,"caveat":HPI_CAVEAT,
            "cells":[{"cell_id":int(c),"hpi_corrected":round(float(h),3),"hpi_tier":tt,
                      "observed_lst_c":round(float(l),3)} for c,h,tt,l in t.itertuples(index=False)]}

# ---- A3: geographic aggregation over VERIFIED administrative areas only ----
# Only area_names backed by a real polygon are administrative areas. 'OUTSIDE_GAM_BOUNDARY' is a
# spatial-membership category (cells outside the municipal polygon), NOT an administrative unit.
_LOOKUP = None
MEMBERSHIP_CATEGORIES = {"OUTSIDE_GAM_BOUNDARY"}
def _lookup():
    global _LOOKUP
    if _LOOKUP is None:
        _LOOKUP = pd.read_csv(os.path.join(OUT,"Cell_to_Area_Lookup.csv"))
    return _LOOKUP

def verified_admin_areas():
    """Area names supported by an actual boundary polygon (inside the municipality)."""
    lk = _lookup()
    inside = lk[lk.in_gam_boundary == True].area_name.unique().tolist()
    return sorted(set(inside) - MEMBERSHIP_CATEGORIES)

def lst_by_area(area_name):
    verified = verified_admin_areas()
    if area_name in MEMBERSHIP_CATEGORIES:
        return {"status":"NOT_SUPPORTED",
                "reason":f"'{area_name}' is a spatial-membership category (cells outside the "
                         f"municipal polygon), NOT a verified administrative area.",
                "verified_admin_areas":verified}
    if area_name not in verified:
        return {"status":"NOT_SUPPORTED",
                "reason":f"'{area_name}' is not a verified administrative area. No neighbourhood/"
                         f"district boundaries exist; only municipal-level is available.",
                "verified_admin_areas":verified}
    lk = _lookup(); df = _load()
    ids = lk[lk.area_name == area_name].cell_id
    sub = df[df.cell_id.isin(ids)].dropna(subset=["observed_lst_c"])
    return {"status":"OK","area_name":area_name,"area_level":"municipality","n_cells":int(len(sub)),
            "mean_observed_lst_c":round(float(sub.observed_lst_c.mean()),3),
            "max_observed_lst_c":round(float(sub.observed_lst_c.max()),3),
            "min_observed_lst_c":round(float(sub.observed_lst_c.min()),3),"caveat":LST_CAVEAT}

def compare_areas(area_a, area_b):
    """Compare two VERIFIED administrative areas. Only one verified municipality exists and
    'OUTSIDE_GAM_BOUNDARY' is not an area, so comparing two distinct named areas is unsupported."""
    verified = verified_admin_areas()
    bad = [a for a in (area_a, area_b) if a not in verified]
    if bad:
        return {"status":"NOT_SUPPORTED",
                "reason":f"cannot compare: {bad} not verified administrative area(s). "
                         f"'OUTSIDE_GAM_BOUNDARY' is a membership category, not an area; no "
                         f"neighbourhood boundaries exist.",
                "verified_admin_areas":verified,
                "hint":"use compare_regions_bbox(...) for a coordinate-based geographic comparison"}
    if area_a == area_b:
        return {"status":"NOT_SUPPORTED","reason":"the two areas are identical"}
    # unreachable while only one verified area exists, but kept correct for future boundaries:
    a, b = lst_by_area(area_a), lst_by_area(area_b)
    return {"status":"OK","area_a":a,"area_b":b,
            "delta_mean_lst_c":round(a["mean_observed_lst_c"]-b["mean_observed_lst_c"],3)}

def compare_regions_bbox(box_a, box_b, label_a="region_A", label_b="region_B"):
    """COORDINATE bounding-box comparison (NOT an administrative-area comparison).
    box = (lon_min, lat_min, lon_max, lat_max)."""
    df = _load()
    def agg(box, label):
        lo1,la1,lo2,la2 = box
        s = df[(df.longitude.between(lo1,lo2)) & (df.latitude.between(la1,la2))]
        s_lst = s.dropna(subset=["observed_lst_c"]); s_hpi = s.dropna(subset=["hpi_corrected"])
        if s_lst.empty: return _nd(f"no cells in {label}")
        return {"status":"OK","label":label,"n_cells":int(len(s)),
                "mean_observed_lst_c":round(float(s_lst.observed_lst_c.mean()),3),
                "mean_hpi_corrected":None if s_hpi.empty else round(float(s_hpi.hpi_corrected.mean()),3)}
    A, B = agg(box_a,label_a), agg(box_b,label_b)
    if A["status"]!="OK" or B["status"]!="OK": return {"status":"NO_DATA","region_a":A,"region_b":B}
    return {"status":"OK","comparison_type":"coordinate_bbox_NOT_administrative_area",
            "region_a":A,"region_b":B,
            "delta_mean_lst_c":round(A["mean_observed_lst_c"]-B["mean_observed_lst_c"],3),"caveat":LST_CAVEAT}

# --------------------------- A4: assertion-based self-tests ---------------------------
def _run_tests():
    df = _load()
    results = []       # (name, passed, detail)
    def check(name, cond, detail=""):
        results.append((name, bool(cond), detail))
    # independent reference values straight from the CSV
    n_master = len(df); n_elig = int((df.hpi_eligible==True).sum())
    n_unavail = int(df.hpi_corrected.isna().sum()); n_img = int(df.image_available.sum())
    n_pilot = int((df.image_source=="existing_pilot").sum()); n_b1 = int((df.image_source=="batch1_new").sum())
    hottest = int(df.loc[df.observed_lst_c.idxmax(),"cell_id"]); hot_val = float(df.observed_lst_c.max())
    unavail_cell = int(df[df.hpi_corrected.isna()].cell_id.iloc[0])
    img_cell = int(df[df.image_available].cell_id.iloc[0])
    noimg_cell = int(df[~df.image_available].cell_id.iloc[0])
    elig_cell = int(df[df.hpi_eligible==True].cell_id.iloc[0])

    # expected source counts (verify, not force)
    check("master cells = 41,524", n_master==41524, f"got {n_master}")
    check("HPI-eligible = 40,939", n_elig==40939, f"got {n_elig}")
    check("HPI-unavailable = 585", n_unavail==585, f"got {n_unavail}")
    check("image-linked = 500", n_img==500, f"got {n_img}")
    check("pilot = 200 / batch1 = 300", n_pilot==200 and n_b1==300, f"{n_pilot}/{n_b1}")

    # status codes + numeric correctness vs source
    r = get_lst_by_cell(hottest)
    check("get_lst_by_cell OK + value matches CSV max", r["status"]=="OK" and abs(r["observed_lst_c"]-round(hot_val,3))<1e-6, str(r))
    check("get_lst_by_cell carries LST caveat", "caveat" in r and "LAND-SURFACE" in r["caveat"])
    # int / string equivalence
    check("int/str cell-id equivalence (LST)", get_lst_by_cell(hottest)==get_lst_by_cell(str(hottest)))
    check("int/str cell-id equivalence (HPI)", get_hpi_by_cell(elig_cell)==get_hpi_by_cell(str(elig_cell)))
    check("int/str cell-id equivalence (image)", get_image_by_cell(img_cell)==get_image_by_cell(str(img_cell)))
    check("whitespace string id accepted", get_lst_by_cell(f"  {hottest} ")["status"]=="OK")

    # invalid ids fail gracefully (no crash), all INVALID_INPUT
    for bad in ["", "abc", "71198.0", 71198.5, 3.14, None, float("nan"), True, [1], {"a":1}]:
        rr = get_lst_by_cell(bad)
        check(f"invalid id {bad!r} -> INVALID_INPUT", rr["status"]=="INVALID_INPUT", str(rr))
    check("nonexistent numeric id -> NO_DATA", get_lst_by_cell(999999999)["status"]=="NO_DATA")

    # HPI semantics
    rh = get_hpi_by_cell(elig_cell)
    check("eligible HPI OK", rh["status"]=="OK")
    check("eligible: population_scenario.applies is False", rh["population_scenario"]["applies"]==False, str(rh["population_scenario"]))
    check("eligible: scenario explicitly disclaims CI/certainty",
          "NOT a confidence interval" in rh["population_scenario"]["note"]
          and "NOT a certainty or robustness claim" in rh["population_scenario"]["note"])
    check("eligible: methodological_sensitivity present", "methodological_sensitivity" in rh and "hpi_std_alts" in rh["methodological_sensitivity"])
    ru = get_hpi_by_cell(unavail_cell)
    check("population-unavailable HPI -> NO_DATA", ru["status"]=="NO_DATA")
    check("unavailable: scenario labelled hypothetical", "hypothetical_population_scenario" in ru and "HYPOTHETICAL" in ru["hypothetical_population_scenario"]["note"])
    check("unavailable: scenario width == 30", abs((ru["hypothetical_population_scenario"]["width"] or 0)-30.0)<1e-6, str(ru["hypothetical_population_scenario"]))

    # image availability
    check("cell with image -> OK + paths", get_image_by_cell(img_cell)["status"]=="OK" and get_image_by_cell(img_cell)["rgb_internal_path"].endswith(".png"))
    check("cell without image -> NO_DATA", get_image_by_cell(noimg_cell)["status"]=="NO_DATA")

    # rankings: ordering + top matches independent nlargest
    tl = top_lst_cells(5); vals = [c["observed_lst_c"] for c in tl["cells"]]
    check("top_lst ordering descending", vals==sorted(vals, reverse=True))
    check("top_lst[0] == CSV max cell", tl["cells"][0]["cell_id"]==hottest)
    hr = hpi_ranking(5); hv = [c["hpi_corrected"] for c in hr["cells"]]
    ref_top = int(df[df.hpi_eligible==True].dropna(subset=["hpi_corrected"]).nlargest(1,"hpi_corrected").cell_id.iloc[0])
    check("hpi_ranking ordering descending", hv==sorted(hv, reverse=True))
    check("hpi_ranking[0] == independent top eligible", hr["cells"][0]["cell_id"]==ref_top)

    # admin-area semantics
    gam = verified_admin_areas()
    check("exactly one verified admin area", len(gam)==1, str(gam))
    check("verified GAM area -> OK", lst_by_area(gam[0])["status"]=="OK")
    for fake in ["Sweileh","Jubeiha","Abdali District"]:
        rr = lst_by_area(fake)
        check(f"fictional area '{fake}' -> NOT_SUPPORTED, no numbers", rr["status"]=="NOT_SUPPORTED" and "mean_observed_lst_c" not in rr)
    check("OUTSIDE_GAM_BOUNDARY -> NOT_SUPPORTED (membership, not area)", lst_by_area("OUTSIDE_GAM_BOUNDARY")["status"]=="NOT_SUPPORTED")
    ca = compare_areas(gam[0], "OUTSIDE_GAM_BOUNDARY")
    check("compare_areas(GAM, OUTSIDE) -> NOT_SUPPORTED", ca["status"]=="NOT_SUPPORTED")
    check("compare two distinct named areas -> NOT_SUPPORTED", compare_areas("Sweileh","Jubeiha")["status"]=="NOT_SUPPORTED")
    cb = compare_regions_bbox((35.8,32.0,36.1,32.1),(35.8,31.8,36.1,31.95),"north","south")
    check("compare_regions_bbox OK + labelled non-administrative", cb["status"]=="OK" and cb["comparison_type"].startswith("coordinate_bbox"))

    # determinism
    check("determinism: top_lst_cells", json.dumps(top_lst_cells(5),default=str)==json.dumps(top_lst_cells(5),default=str))
    check("determinism: hpi_ranking", json.dumps(hpi_ranking(5),default=str)==json.dumps(hpi_ranking(5),default=str))

    # only allowed statuses ever returned
    sample_calls = [get_lst_by_cell(hottest), get_hpi_by_cell(unavail_cell), get_image_by_cell(noimg_cell),
                    lst_by_area("Sweileh"), compare_areas("a","b"), get_lst_by_cell("")]
    check("all statuses within ALLOWED_STATUSES", all(c["status"] in ALLOWED_STATUSES for c in sample_calls))
    return results, dict(hottest=hottest, elig_cell=elig_cell, unavail_cell=unavail_cell,
                         img_cell=img_cell, noimg_cell=noimg_cell, gam=gam[0])

if __name__ == "__main__":
    import sys
    df = _load()
    results, ctx = _run_tests()
    npass = sum(1 for _,p,_ in results if p); nfail = len(results)-npass
    print("# Retrieval Function Tests (assertion-based)\n")
    print(f"Integrated dataset: {df.shape} | image_available: {int(df.image_available.sum())}\n")
    print(f"**{npass}/{len(results)} checks passed, {nfail} failed.**\n")
    for name, passed, detail in results:
        print(f"- [{'PASS' if passed else 'FAIL'}] {name}" + (f"  ({detail})" if (detail and not passed) else ""))
    # a few representative machine-readable responses (caveats visible)
    print("\n## Representative responses\n")
    examples = [
        ("get_hpi_by_cell(eligible)", get_hpi_by_cell(ctx["elig_cell"])),
        ("get_hpi_by_cell(population-unavailable)", get_hpi_by_cell(ctx["unavail_cell"])),
        ("get_lst_by_cell(string id)", get_lst_by_cell(str(ctx["hottest"]))),
        ("get_lst_by_cell(invalid '71198.0')", get_lst_by_cell("71198.0")),
        ("lst_by_area('Sweileh')", lst_by_area("Sweileh")),
        ("lst_by_area('OUTSIDE_GAM_BOUNDARY')", lst_by_area("OUTSIDE_GAM_BOUNDARY")),
        ("compare_areas(GAM, OUTSIDE_GAM_BOUNDARY)", compare_areas(ctx["gam"], "OUTSIDE_GAM_BOUNDARY")),
    ]
    for name, res in examples:
        print(f"\n### {name}\n```json\n{json.dumps(res, indent=1, ensure_ascii=False, default=str)}\n```")
    if nfail:
        print(f"\n{nfail} CHECK(S) FAILED", file=sys.stderr); sys.exit(1)
    print("\nAll checks passed; repeated calls are deterministic.")
