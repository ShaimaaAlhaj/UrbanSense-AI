# -*- coding: utf-8 -*-
"""Phase 13 TASK 10 - the numbers behind the Urban Heat Analytics Dashboard.

Every figure is an area-weighted aggregation of the same per-cell values the assistant answers
from. The headline numbers come from geo_service.aggregate itself - the function behind the
chat answers and the map cards - so the dashboard cannot disagree with them. What is added
here is only the shape of the distribution: histogram, categories, land cover, scatter.

Sources (documented in Scientific_Source_of_Truth.md):
  observed LST   Landsat 8/9, median of June-August 2021-2025, 100 m
  HPI            HPI_Rank_Stability.csv, unchanged
  NDVI           Landsat 8/9, June-August 2021-2025
  land cover     ESA WorldCover 2021 (tree, built-up, bare shares of each 100 m cell)
  scenario       the existing engine, simulated minus predicted baseline
"""
import functools
from once import once
import math

import numpy as np

import area_registry
import cell_predictors
import geo_service as G
import scenario_service
import scenario_spatial
import selection_geometry as SG

TIERS = ("Very_Low", "Low", "Moderate", "High", "Critical")
HIST_EDGES = list(range(35, 55))                 # 1 degree bins, 35..54 C; all cells fall inside
SCATTER_MAX = 900
SOURCES = {
    "lst": {"ar": "لاندسات 8 و9 — وسيط صيف 2021–2025، دقة 100 م",
            "en": "Landsat 8/9 — June–August median, 2021–2025, 100 m"},
    "hpi": {"ar": "مؤشر الأولوية الحرارية (HPI) من بيانات الدراسة، سكان WorldPop 2025",
            "en": "Heat Priority Index from the study data, WorldPop 2025 population"},
    "ndvi": {"ar": "لاندسات 8 و9 — صيف 2021–2025",
             "en": "Landsat 8/9 — June–August 2021–2025"},
    "landcover": {"ar": "ESA WorldCover لعام 2021", "en": "ESA WorldCover 2021"},
    "scenario": {"ar": "نموذج السيناريوهات: محاكاة ناقص الأساس المتوقَّع",
                 "en": "Scenario model: simulated minus predicted baseline"},
}


@once(maxsize=1)
def _arrays():
    """The per-cell columns the charts need, in one fixed order."""
    C = G._cells()
    _, st, _, _ = cell_predictors._state()
    X = st["X0"]
    pos = {int(c): i for i, c in enumerate(st["cell_id"])}
    ids = np.array(sorted(C), dtype=int)
    ix = np.array([pos[c] for c in ids])
    nan = float("nan")
    return {
        "id": ids, "at": {int(c): i for i, c in enumerate(ids)},
        "lst": np.array([C[c]["lst"] if C[c]["lst"] is not None else nan for c in ids], float),
        "tier": np.array([(C[c].get("tier") or "") for c in ids]),
        "elig": np.array([bool(C[c].get("eligible")) for c in ids]),
        "hpi": np.array([C[c]["hpi"] if C[c].get("hpi") is not None else nan for c in ids], float),
        "ndvi": X["ndvi"].to_numpy(float)[ix],
        "tree": X["tree_fraction"].to_numpy(float)[ix],
        "built": X["built_up_wc2021"].to_numpy(float)[ix],
        "bare": X["bare_fraction"].to_numpy(float)[ix]}


class ScopeError(ValueError):
    def __init__(self, status, reason_ar=None, coverage=None):
        super().__init__(status)
        self.status, self.reason_ar, self.coverage = status, reason_ar, coverage


def resolve(scope):
    """{"kind": city|place|polygon|radius|area|cell, ...} -> (pairs, label, coverage, extra)"""
    scope = scope or {}
    kind = scope.get("kind") or "city"
    if kind == "city":
        return ([(int(c), 10000.0) for c in _arrays()["id"]], "منطقة الدراسة في عمّان", None,
                {"kind": "city"})
    if kind == "place" and str(scope.get("place_key") or "").startswith(area_registry.PREFIX):
        kind, scope = "area", {"kind": "area", "area_id": scope["place_key"]}
    try:
        if kind == "place":
            key = scope.get("place_key")
            st = SG.place_status(key)
            if st["status"] != "OK":
                raise ScopeError(st["status"], st.get("reason_ar"))
            s = SG.select("place", place_key=key)
            return s["pairs"], st["name_ar"], s["coverage"], {"kind": "place", "place_key": key}
        if kind == "area":
            a = area_registry.get(str(scope.get("area_id") or ""))
            if a is None:
                raise ScopeError("AREA_NOT_HELD", "ما عاد عندي حدود هاي المنطقة. ارسمها مرة تانية.")
            return (a["pairs"], a["label_ar"] or "المنطقة المحددة", a["coverage"],
                    {"kind": "area", "area_id": scope.get("area_id")})
        if kind in ("polygon", "radius"):
            s = SG.select(kind, ring=scope.get("ring"), holes=scope.get("holes"),
                          lon=scope.get("lon"), lat=scope.get("lat"),
                          radius_m=scope.get("radius_m"))
            aid = area_registry.put(scope, scope.get("label_ar"))
            return (s["pairs"], str(scope.get("label_ar") or "المنطقة المحددة")[:120],
                    s["coverage"], {"kind": "area", "area_id": aid})
        if kind == "cell":
            cid = int(scope.get("cell_id"))
            if cid not in _arrays()["at"]:
                raise ScopeError(SG.OUTSIDE_COVERAGE, SG.REASON_AR[SG.OUTSIDE_COVERAGE])
            return [(cid, 10000.0)], "الخلية %d" % cid, None, {"kind": "cell", "cell_id": cid}
    except ScopeError:
        raise
    except SG.SelectionError as e:
        raise ScopeError(e.status, e.reason_ar, getattr(e, "coverage", None))
    except (TypeError, ValueError):
        raise ScopeError("BAD_REQUEST", "طلب غير صالح.")
    raise ScopeError("BAD_REQUEST", "طلب غير صالح.")


def _r(v, nd=3):
    return None if v is None or not math.isfinite(v) else round(float(v), nd)


def _wmean(v, w):
    ok = np.isfinite(v) & (w > 0)
    return float((v[ok] * w[ok]).sum() / w[ok].sum()) if ok.any() else float("nan")


def _distribution(pairs):
    A = _arrays()
    ix = np.array([A["at"][int(c)] for c, w in pairs if w > 0 and int(c) in A["at"]], int)
    w = np.array([float(w) for c, w in pairs if w > 0 and int(c) in A["at"]], float)
    lst = A["lst"][ix]
    ok = np.isfinite(lst)
    h, _ = np.histogram(lst[ok], bins=HIST_EDGES, weights=w[ok])
    tot = float(w[ok].sum())
    out = {"histogram": {"edges_c": HIST_EDGES, "area_km2": [round(x / 1e6, 5) for x in h],
                         "share_pct": [round(100 * x / tot, 3) if tot else 0 for x in h],
                         "denominator_km2": round(tot / 1e6, 5)}}
    land = {}
    for k in ("tree", "built", "bare"):
        land[k + "_pct"] = _r(100 * _wmean(A[k][ix], w), 2)
    out["landcover"] = land
    out["ndvi_mean"] = _r(_wmean(A["ndvi"][ix], w), 3)
    if ok.any():
        i, j = np.flatnonzero(ok)[int(np.argmax(lst[ok]))], np.flatnonzero(ok)[int(np.argmin(lst[ok]))]
        out["hottest_cell"], out["coolest_cell"] = int(A["id"][ix[i]]), int(A["id"][ix[j]])
    # scatter: every cell when they fit, else an even, repeatable sample across the id order
    n = len(ix)
    pick = np.arange(n) if n <= SCATTER_MAX else np.unique(np.linspace(0, n - 1, SCATTER_MAX).astype(int))
    nd = A["ndvi"][ix]
    r = None
    if n >= 10 and np.nanstd(nd) > 0 and np.nanstd(lst) > 0:
        r = float(np.corrcoef(nd[ok], lst[ok])[0, 1])
    out["scatter"] = {"points": [[round(float(nd[p]), 3), round(float(lst[p]), 2), int(A["id"][ix[p]])]
                                 for p in pick if ok[p]],
                      "n_cells": int(ok.sum()), "sampled": bool(n > SCATTER_MAX),
                      "pearson_r": _r(r, 3) if r is not None else None}
    return out


def city():
    return _city()                     # once(): the warm-up and a first visitor share one run


@once(maxsize=1)
def _city():
    return _build(*resolve({"kind": "city"}))


def _build(pairs, label, coverage, extra):
    s = G.aggregate(pairs, label, extra["kind"], weight_basis="exact_selection", coverage=coverage)
    if s.get("status") != "OK":
        raise ScopeError(s.get("status") or "NO_DATA")
    d = _distribution(pairs)
    ta, tk = s.get("hpi_tier_area_pct") or {}, s.get("hpi_tier_area_km2") or {}
    out = {"status": "OK", "scope": dict(extra, label_ar=label),
           "cards": {"mean_lst_c": s["mean_observed_lst_c"], "min_lst_c": s["min_observed_lst_c"],
                     "max_lst_c": s["max_observed_lst_c"],
                     "hottest_cell": d.pop("hottest_cell", None),
                     "coolest_cell": d.pop("coolest_cell", None),
                     "valid_area_km2": s["area_km2"], "n_cells": s["n_cells_with_lst"],
                     "high_priority_pct": s.get("high_priority_area_pct"),
                     "hpi_area_km2": s.get("hpi_eligible_area_km2"),
                     "mean_hpi": s.get("mean_hpi_corrected"),
                     "ndvi_mean": d.pop("ndvi_mean"), "tree_pct": d["landcover"]["tree_pct"]},
           "tiers": [{"tier": t, "share_pct": ta.get(t, 0.0) or 0.0, "area_km2": tk.get(t, 0.0) or 0.0}
                     for t in TIERS],
           "coverage": coverage, "sources": SOURCES}
    out.update(d)
    return out


def summary(scope):
    if (scope or {}).get("kind", "city") == "city":
        return city()
    return _build(*resolve(scope))


def compare(scopes):
    """Two to four areas side by side: the same card fields for each."""
    if not (2 <= len(scopes or []) <= 4):
        raise ScopeError("BAD_REQUEST", "المقارنة بدها منطقتين لأربع مناطق.")
    items = []
    for s in scopes:
        b = _build(*resolve(s))
        items.append({"scope": b["scope"], "cards": b["cards"], "tiers": b["tiers"],
                      "coverage": b["coverage"], "histogram": b["histogram"]})
    return {"status": "OK", "items": items, "sources": SOURCES}


SPEC_KEY = {"trees": "tree_increase_pp", "cool-roofs": "roof_reflectance_pp",
            "pavement": "pavement_reflectance_pp"}


def spec_of(stype, pp):
    if stype not in SPEC_KEY:
        raise ScopeError("BAD_REQUEST", "نوع التدخّل غير مدعوم.")
    try:
        pp = float(pp)
    except (TypeError, ValueError):
        raise ScopeError("BAD_REQUEST", "قيمة التدخّل غير صالحة.")
    import frame_router
    if not (0 < pp <= frame_router.LIMITS_PP[stype]):
        raise ScopeError("INVALID_AMOUNT", "قيمة التدخّل لازم تكون أكبر من صفر ولحد %g نقطة مئوية."
                         % frame_router.LIMITS_PP[stype])
    p = {SPEC_KEY[stype]: pp}
    if stype != "trees":
        p.update(treated_fraction_pct=100.0, prioritize_hottest_20pct=False)
    if stype == "cool-roofs":
        p["data_mode"] = "standard"
    return {"type": stype, "parameters": p, "scope": "all"}


def scenario(scope, stype, pp):
    """Before and after over the scope: the same summary the assistant and the map panel show."""
    spec = spec_of(stype, pp)
    pairs, label, cov, extra = resolve(scope)
    r = scenario_spatial.run_for_cells(dict(pairs), spec, label,
                                       selection_kind=("verified_polygon" if extra["kind"] == "place"
                                                       else "user_defined"), coverage=cov)
    return {"status": r.get("status"), "scope": dict(extra, label_ar=label), "type": stype,
            "pp": float(pp), "result": r, "reason_ar": r.get("reason_ar"), "sources": SOURCES}


def ranking(level="liwa", metric="lst"):
    if level not in G.LEVELS or metric not in ("lst", "hpi", "high_priority_pct"):
        raise ScopeError("BAD_REQUEST", "طلب غير صالح.")
    r = G.rank_places(level, metric, n=200, descending=True)
    return dict(r, status="OK")


def grid():
    return _grid()


@once(maxsize=1)
def _grid():
    """Per-cell columns for the dashboard map, in the page's own cell order (by id)."""
    A = _arrays()

    def q(v, s):
        return [None if not math.isfinite(x) else int(round(x * s)) for x in v]
    return {"status": "OK", "id": [int(i) for i in A["id"]], "tree_pm": q(A["tree"], 1000),
            "built_pm": q(A["built"], 1000), "ndvi_pm": q(A["ndvi"], 1000), "sources": SOURCES,
            "tier": [TIERS.index(t) if t in TIERS else None for t in A["tier"]]}


def scenario_cells(stype, pp):
    """{cell_id: delta} for the modified cells only - the dashboard's scenario layer."""
    m = scenario_service.cell_map_full(spec_of(stype, pp))
    if not m:
        raise ScopeError("ENGINE_UNAVAILABLE", "محرّك السيناريوهات مش متاح حالياً.")
    return {"status": "OK", "type": stype, "pp": float(pp),
            "cells": {str(c): round(float(v["delta_lst_c"]), 3) for c, v in m.items()
                      if v.get("modified") and v.get("delta_lst_c") is not None}}
