# -*- coding: utf-8 -*-
"""UrbanSense-AI — Phase 7 evidence retrieval for deterministic captioning.

For ANY of the 41,524 grid cells, return the land-cover EVIDENCE needed to caption it:

  * SPECTRAL indices (NDVI/NDBI/NDWI/MNDWI/BSI + brightness/validity) — always available city-wide,
    computed on demand from the EXISTING read-only Sentinel-2 GeoTIFF using the SAME 32 px / 320 m
    window methodology as the pilot. (Verified bit-exact against pilot_spectral_features.csv.)
  * DYNAMIC WORLD fractions + mean probabilities — from the 10-cell pilot CSV now; from a city-wide
    grid-aligned DW raster (config.DW_RASTER) once it is exported (Task 1). Local zonal aggregation
    over the same 320 m window reproduces the pilot's prob_<class>/frac_<class> definitions.

Nothing here fabricates evidence. Every cell gets an explicit `evidence_status`:
  * "full"          — DW + spectral available (complete land-cover evidence).
  * "spectral_only" — spectral available but NO Dynamic World for this cell (honest limitation).
  * "none"          — cell not in the grid, or window clips / too much NoData (no evidence).

Dynamic World, the spectral indices and the RGB all derive from the SAME Sentinel-2 source — their
agreement is consistency, never independent ground truth. Read-only throughout; no file is modified.
"""
import os, csv, functools, threading
import config

_BANDS = ["B2", "B3", "B4", "B8", "B11", "B12"]   # GeoTIFF band order (indices 0..5)
_PATCH, _HALF, _NODATA = 32, 16, -9999.0
_DW = config.DW_CLASSES                            # 9 classes, export band order
_VEG = ("trees", "grass", "shrub_and_scrub", "crops", "flooded_vegetation")


# --------------------------------------------------------------------------- authoritative coords
@functools.lru_cache(maxsize=1)
def _coords():
    """cell_id -> (x_utm, y_utm) from the Integrated dataset (read-only). All 41,524 cells present."""
    out, p = {}, config.INTEGRATED_CSV
    if p and os.path.exists(p):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    out[int(r["cell_id"])] = (float(r["x_utm"]), float(r["y_utm"]))
                except Exception:
                    pass
    return out


# --------------------------------------------------------------------------- Dynamic World (pilot CSV)
@functools.lru_cache(maxsize=1)
def _pilot_dw():
    """cell_id -> dict of the pilot DW row (prob_/frac_/coverage/lowconf/obs...). 10 cells."""
    out, p = {}, config.PILOT_DW_CSV
    if p and os.path.exists(p):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    cid = int(float(r["cell_id"]))
                except Exception:
                    continue
                row = {}
                for k, v in r.items():
                    try:
                        row[k] = float(v)
                    except (TypeError, ValueError):
                        row[k] = v
                out[cid] = row
    return out


# --------------------------------------------------------------------------- reflectance (shared)
def _reflectance(cell_id):
    """Return (reflectance[6,32,32] float32, valid_mask[32,32] bool) for a cell, or None.
    Prefers an already-extracted NPZ (pilot package or on-demand cache) so we reuse verified pixels;
    otherwise extracts a fresh window from the source GeoTIFF with the SAME methodology (read-only)."""
    cid = int(cell_id)
    try:
        import numpy as np
    except Exception:
        return None
    # 1) pilot package NPZ (bit-identical to the pilot features)
    pilot_npz = os.path.join(config.PILOT_PACKAGE_DIR, "multispectral_6band_32x32", f"cell_{cid}_6band.npz")
    # 2) on-demand cache NPZ (written by image_resolver when an image was served)
    cache_npz = os.path.join(config.ONDEMAND_CACHE_DIR, "multispectral_6band_32x32", f"cell_{cid}_6band.npz")
    for npz in (pilot_npz, cache_npz):
        if os.path.exists(npz):
            try:
                z = np.load(npz)
                arr = z["reflectance"].astype("float32")
                vm = z["valid_mask"].astype(bool) if "valid_mask" in z else \
                    (np.all(arr != _NODATA, axis=0) & np.all(np.isfinite(arr), axis=0))
                if arr.shape == (6, _PATCH, _PATCH):
                    return arr, vm
            except Exception:
                pass
    # 3) fresh extraction from the GeoTIFF
    xy = _coords().get(cid)
    if xy is None:
        return None
    try:
        import rasterio
        from rasterio.windows import Window
    except Exception:
        return None
    if not os.path.exists(config.SOURCE_RASTER):
        return None
    try:
        with rasterio.open(config.SOURCE_RASTER) as src:     # READ-ONLY
            irow, icol = src.index(xy[0], xy[1])
            H, Wd = src.height, src.width
            if not (_HALF <= irow <= H - _HALF and _HALF <= icol <= Wd - _HALF):
                return None                                    # window clips the raster
            arr = src.read(window=Window(icol - _HALF, irow - _HALF, _PATCH, _PATCH)).astype("float32")
    except Exception:
        return None
    vm = (np.all(arr != _NODATA, axis=0) & np.all(np.isfinite(arr), axis=0))
    return arr, vm


def _spectral(arr, vm):
    """Compute the land-cover spectral indices + quality stats over VALID pixels. Matches the pilot."""
    import numpy as np
    b = {n: arr[i] for i, n in enumerate(_BANDS)}
    m = vm if vm is not None and vm.any() else np.ones(arr.shape[1:], bool)

    def ndi(x, y):
        num = (b[x] - b[y]); den = (b[x] + b[y]) + 1e-12
        return float((num / den)[m].mean())
    bsi_num = (b["B11"] + b["B4"]) - (b["B8"] + b["B2"])
    bsi_den = (b["B11"] + b["B4"]) + (b["B8"] + b["B2"]) + 1e-12
    stack = np.stack([arr[i] for i in range(6)], 0)
    return dict(
        ndvi=ndi("B8", "B4"), ndbi=ndi("B11", "B8"), ndwi=ndi("B3", "B8"),
        mndwi=ndi("B3", "B11"),
        bsi=float((bsi_num / bsi_den)[m].mean()),
        brightness=float(stack[:, m].mean()) if m.any() else 0.0,
        near_saturation=float((stack.max(axis=0)[m] > 0.95).mean()) if m.any() else 0.0,
        valid_fraction=float(m.mean()),
    )


# --------------------------------------------------------------------------- Dynamic World (city raster)
_raster_lock = threading.Lock()
_raster_handle = {"src": None, "mtime": None}


def _dw_from_raster(cell_id):
    """Zonal-aggregate the city-wide DW raster over the cell's 320 m window, reproducing the pilot's
    prob_<class> (mean of per-class mean-probability band over valid pixels) and frac_<class>
    (share of valid pixels whose mode-label band == class). Returns a DW-row dict or None.

    Expected raster band layout (see DynamicWorld_Amman_CityWide.js):
        bands 1..9  = mean probability for DW_CLASSES (in order)
        band  10    = label_mode  (per-pixel temporal argmax label, 0..8)
        band  11    = obs         (observation count; 0 => no clear DW observation)
    Grid-aligned to the Sentinel-2 GeoTIFF, so src.index(center) + 32 px window matches extraction."""
    p = config.DW_RASTER
    if not (p and os.path.exists(p)):
        return None
    cid = int(cell_id)
    xy = _coords().get(cid)
    if xy is None:
        return None
    try:
        import numpy as np
        import rasterio
        from rasterio.windows import Window
    except Exception:
        return None
    try:
        with rasterio.open(p) as src:                          # READ-ONLY
            if src.count < len(_DW) + 2:
                return None
            irow, icol = src.index(xy[0], xy[1])
            H, Wd = src.height, src.width
            if not (_HALF <= irow <= H - _HALF and _HALF <= icol <= Wd - _HALF):
                return None
            win = Window(icol - _HALF, irow - _HALF, _PATCH, _PATCH)
            data = src.read(window=win).astype("float32")      # (bands, 32, 32)
            nod = src.nodata
    except Exception:
        return None
    probs = data[0:len(_DW)]
    label_mode = data[len(_DW)]
    obs = data[len(_DW) + 1]
    valid = obs > 0
    if nod is not None:
        valid &= (label_mode != nod)
    nvalid = int(valid.sum())
    total = _PATCH * _PATCH
    if nvalid == 0:
        return None
    row = {"cell_id": cid, "source": "GOOGLE/DYNAMICWORLD/V1 (city-wide raster)",
           "coverage_fraction": nvalid / total}
    top = probs.max(axis=0)
    row["topprob_mean"] = float(top[valid].mean())
    row["lowconf_fraction"] = float((top[valid] < 0.5).mean())
    row["obs_mean"] = float(obs[valid].mean())
    for k, cls in enumerate(_DW):
        row["prob_" + cls] = float(probs[k][valid].mean())
        row["frac_" + cls] = float((label_mode[valid] == k).mean())
    return row


def _dynamic_world(cell_id):
    """Return (dw_row, dw_source) or (None, None). City-wide raster first; else the pilot CSV."""
    r = _dw_from_raster(cell_id)
    if r is not None:
        return r, "citywide_raster"
    pr = _pilot_dw().get(int(cell_id))
    if pr is not None:
        return pr, "pilot_csv"
    return None, None


# --------------------------------------------------------------------------- public API
def get_evidence(cell_id):
    """Return the evidence bundle for a cell with an explicit status. Never raises; never fabricates."""
    try:
        cid = int(str(cell_id).strip())
    except Exception:
        return {"cell_id": None, "evidence_status": "none", "reason": "cell_id must be an integer"}
    if cid not in _coords():
        return {"cell_id": cid, "evidence_status": "none",
                "reason": "cell is not in the authoritative 41,524-cell grid"}
    refl = _reflectance(cid)
    if refl is None:
        return {"cell_id": cid, "evidence_status": "none",
                "reason": "window clips the raster or imagery dependencies unavailable"}
    arr, vm = refl
    if float(vm.mean()) < config.ONDEMAND_MIN_VALID:
        return {"cell_id": cid, "evidence_status": "none",
                "reason": "insufficient valid (non-NoData) pixels in the 320 m window",
                "valid_fraction": float(vm.mean())}
    spec = _spectral(arr, vm)
    dw_row, dw_src = _dynamic_world(cid)
    status = "full" if dw_row is not None else "spectral_only"
    out = {"cell_id": cid, "evidence_status": status, "spectral": spec,
           "dynamic_world": dw_row, "dw_source": dw_src,
           "acquisition_period": "2025-06-01/2025-08-31 (summer 2025 composite)",
           "source_raster": os.path.basename(config.SOURCE_RASTER),
           "evidence_sources": (["dynamic_world_v1", "sentinel2_spectral_indices"] if dw_row
                                else ["sentinel2_spectral_indices"]),
           "not_independent_note": "Dynamic World, spectral indices and the RGB all derive from the SAME "
                                   "Sentinel-2 source; agreement is consistency, not independent validation."}
    return out


def dw_coverage():
    """How many cells currently have Dynamic World evidence (diagnostic for prototype-vs-coverage)."""
    if config.DW_RASTER and os.path.exists(config.DW_RASTER):
        return {"mode": "citywide_raster", "raster": config.DW_RASTER, "cells": "all in-raster cells"}
    return {"mode": "pilot_csv", "cells": sorted(_pilot_dw().keys())}
