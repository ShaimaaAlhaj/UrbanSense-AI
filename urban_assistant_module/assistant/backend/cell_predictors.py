# -*- coding: utf-8 -*-
"""Phase 13 - read-only view of the heat model's own predictors, per cell and per area.

Source: the scenario engine's loaded state (Amman-Heat-Website/backend/engine.py). Nothing is
written, fitted or corrected here. Two things are offered:

  means(weights)            area-weighted mean of each predictor over a set of cells
  explain(a, b)             how two areas differ, and how the EXISTING model used those
                            differences (its own tree contributions, not a new model)

An explanation is an association read from the model. It is never a cause, and the answer says so.
"""
import functools
from once import once
import threading

import numpy as np

# name -> (Arabic label, unit, scale for display, decimals, source, year)
FEATURES = {
    "elevation_m": ("الارتفاع عن سطح البحر", "م", 1, 0, "NASADEM", "2000"),
    "ndvi": ("كثافة النبات (NDVI)", "", 1, 3, "Landsat 8/9", "2021–2025"),
    "tree_fraction": ("الغطاء الشجري", "٪", 100, 2, "ESA WorldCover", "2021"),
    "built_up_wc2021": ("المساحة المبنية", "٪", 100, 1, "ESA WorldCover", "2021"),
    "built_up_fraction": ("مساحة الأبنية (GHSL)", "٪", 100, 1, "GHSL GHS-BUILT-S", "2018"),
    "bare_fraction": ("الأرض الجرداء", "٪", 100, 1, "ESA WorldCover", "2021"),
    "albedo": ("انعكاسية السطح", "", 1, 3, "Landsat 8/9", "2021–2025"),
    "ndbi": ("مؤشر البناء (NDBI)", "", 1, 3, "Landsat 8/9", "2021–2025"),
    "slope_deg": ("انحدار الأرض", "°", 1, 1, "NASADEM", "2000"),
    "building_height_ghsl2018": ("ارتفاع المباني", "م", 1, 1, "GHSL", "2018"),
    "aspect_sin": ("اتجاه الميل (شرق–غرب)", "", 1, 2, "NASADEM", "2000"),
    "aspect_cos": ("اتجاه الميل (شمال–جنوب)", "", 1, 2, "NASADEM", "2000"),
}
_LOCK = threading.Lock()


@once(maxsize=1)
def _state():
    import scenario_service as SS
    eng, _ = SS._engine()
    st = eng.load_state()
    cid = np.asarray([int(c) for c in st["cell_id"]])
    return eng, st, cid, {int(c): i for i, c in enumerate(cid)}


@once(maxsize=1)
def _contribs():
    """Per-cell contributions of each predictor in the saved booster (last column = bias).

    Exact tree contributions take over a minute for the whole grid, so they are computed once
    per model version and kept in this app's own cache folder. A cached file is used only if
    it reproduces the model's baseline prediction for every cell; otherwise it is recomputed.
    """
    import os
    import scenario_service as SS
    _, st, _, _ = _state()
    ver = (SS.status() or {}).get("model_version") or "unversioned"
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "derived")
    f = os.path.join(d, "contribs_%s.npy" % ver)
    p0 = np.asarray(st["P0"], dtype=float)
    if os.path.exists(f):
        c = np.load(f, allow_pickle=False).astype(float)
        if c.shape == (len(p0), len(st["PRED"]) + 1) and np.abs(c.sum(1) - p0).max() < 0.01:
            return c
    import xgboost as xgb
    m = xgb.DMatrix(st["X0"][st["PRED"]], feature_names=st["PRED"])
    c = st["booster"].predict(m, pred_contribs=True)
    os.makedirs(d, exist_ok=True)
    np.save(f + ".tmp.npy", c.astype("float32"))
    os.replace(f + ".tmp.npy", f)
    return c.astype(float)


def _ix(weights):
    _, _, _, pos = _state()
    p = [(pos[int(c)], float(w)) for c, w in dict(weights).items() if int(c) in pos and w > 0]
    if not p:
        return None, None
    return np.array([i for i, _ in p]), np.array([w for _, w in p])


def available():
    try:
        _state()
        return True
    except Exception:
        return False


def values(cell_id):
    _, st, _, pos = _state()
    i = pos.get(int(cell_id))
    return None if i is None else {k: float(st["X0"][k].iloc[i]) for k in st["PRED"]}


def means(weights):
    """{predictor: area-weighted mean}, or None when no cell is in the model."""
    _, st, _, _ = _state()
    ix, w = _ix(weights)
    if ix is None:
        return None
    return {k: float(np.average(st["X0"][k].to_numpy()[ix], weights=w)) for k in st["PRED"]}


@functools.lru_cache(maxsize=1)
def city_weights():
    _, _, cid, _ = _state()
    return {int(c): 10000.0 for c in cid}


def explain(a, b, lst_a, lst_b):
    """Predictor differences a-b, ordered by how much the model attributes to each."""
    with _LOCK:
        C = _contribs()
    _, st, _, _ = _state()
    ia, wa = _ix(a)
    ib, wb = _ix(b)
    if ia is None or ib is None:
        return None
    ma, mb = means(a), means(b)
    ca, cb = np.average(C[ia], axis=0, weights=wa), np.average(C[ib], axis=0, weights=wb)
    diff = lst_a - lst_b
    rows = []
    for j, k in enumerate(st["PRED"]):
        lab, unit, sc, dec, src, yr = FEATURES[k]
        rows.append({"feature": k, "label_ar": lab, "unit": unit, "decimals": dec,
                     "a": round(ma[k] * sc, 4), "b": round(mb[k] * sc, 4),
                     "model_contribution_c": round(float(ca[j] - cb[j]), 3),
                     "source": src, "period": yr})
    rows.sort(key=lambda r: -abs(r["model_contribution_c"]))
    same = [r for r in rows if r["model_contribution_c"] * diff > 0
            and abs(r["model_contribution_c"]) >= 0.05]
    against = [r for r in rows if r["model_contribution_c"] * diff < 0
               and abs(r["model_contribution_c"]) >= 0.05]
    return {"observed_difference_c": round(diff, 3),
            "model_difference_c": round(float(ca.sum() - cb.sum()), 3),
            "drivers": same, "opposing": against, "all": rows,
            "method": "area-weighted tree contributions of the existing XGBoost booster"}
