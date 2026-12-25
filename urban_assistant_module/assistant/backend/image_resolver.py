"""UrbanSense-AI — Phase 4 Unified Image Resolver.

Resolves an RGB satellite patch by cell_id across three tiers:
  (1) the 500 research images  — via the validated heat_retrieval + read-only RGB zip (UNCHANGED path);
  (2) the 185 operational targeted images — standardized PNGs on disk (operational_patches/);
  (3) on-demand extraction from the source GeoTIFF — behind a SEPARATE feature flag, default OFF.

Guarantees
  * The research path and its outputs are never modified; tier (1) is always tried first, so existing
    behaviour is byte-for-byte preserved.
  * Feature flags + rollback:  RESOLVER_ENABLED=0  -> legacy-only (tiers 2/3 skipped).
                               ONDEMAND_ENABLED=0  -> tier 3 never runs (default).
  * Every operational / on-demand image is operational_only and is NEVER added to a research split.
  * Spatial independence of an on-demand patch is reported as ACTUAL 320 m footprint overlap with a
    research footprint, never a center-distance rule.
  * No numbers/metadata are fabricated; a cell with no image returns the honest NO_DATA passthrough.
"""
import os, csv, functools, threading, time, shutil
import config

ACQ = "2025-06-01/2025-08-31 median composite (summer 2025)"
_PATCH, _HALF, _RGB_MAX, _DISPLAY, _NODATA = 32, 16, 0.6, 224, -9999.0
_BANDS = ["B2", "B3", "B4", "B8", "B11", "B12"]

# --------------------------------------------------------------------------- index + coords (lazy)
@functools.lru_cache(maxsize=1)
def _index():
    """cell_id -> unified-index row (operational rows are what we serve from disk)."""
    idx, p = {}, config.UNIFIED_INDEX_CSV
    if p and os.path.exists(p):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    idx[int(r["cell_id"])] = r
                except Exception:
                    pass
    return idx

@functools.lru_cache(maxsize=1)
def _coords():
    """Authoritative cell_id -> (x_utm, y_utm) from the Integrated dataset (read-only)."""
    out, p = {}, config.INTEGRATED_CSV
    if p and os.path.exists(p):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    out[int(r["cell_id"])] = (float(r["x_utm"]), float(r["y_utm"]))
                except Exception:
                    pass
    return out

@functools.lru_cache(maxsize=1)
def _research_centers():
    """500 research-split centers (x,y) for ACTUAL footprint-overlap checks (not center-distance)."""
    pts = []
    for cid, row in _index().items():
        if row.get("dataset") == "research_500":
            try:
                pts.append((float(row["center_x_utm"]), float(row["center_y_utm"])))
            except Exception:
                pass
    return pts

def _hr():
    import query_router  # lazy: avoids an import cycle (query_router imports this module)
    return query_router.hr()

# --------------------------------------------------------------------------- tiers
def _research(cell_id):
    r = _hr().get_image_by_cell(cell_id)
    if r.get("status") == "OK":
        return {"status": "OK", "cell_id": int(r["cell_id"]), "_media": "zip",
                "rgb_internal_path": r["rgb_internal_path"], "rgb_archive": r.get("rgb_archive"),
                "source": r.get("source", "Sentinel-2"),
                "composite_period": r.get("composite_period", ACQ),
                "dataset": "research_500", "dataset_role": "research_split",
                "leakage_risk": "n/a", "image_quality_status": r.get("image_quality_status")}
    return r  # NO_DATA / INVALID_INPUT passthrough (unchanged wording upstream)

def _operational(cell_id):
    row = _index().get(int(cell_id))
    if not row or not str(row.get("dataset", "")).startswith("operational"):
        return None
    ip = row.get("image_path", "")
    disk = ip if os.path.isabs(ip) else os.path.join(config.RGB_ROOT, ip)
    if not os.path.exists(disk):
        return None
    return {"status": "OK", "cell_id": int(cell_id), "_media": "disk", "rgb_disk_path": disk,
            "source": "Sentinel-2 (targeted operational)",
            "composite_period": row.get("acquisition_period", ACQ),
            "dataset": row["dataset"], "dataset_role": row.get("dataset_role", "operational_only"),
            "leakage_risk": row.get("leakage_risk_flag", "unknown"),
            "priority": row.get("priority_category"),
            "quality_validation_status": row.get("quality_validation_status")}

def resolve(cell_id):
    """Resolve an image by cell_id. Returns a dict with status OK/NO_DATA/INVALID_INPUT and, when OK,
    the fields the formatter needs (cell_id, source, composite_period) plus internal _media."""
    try:
        cid = int(str(cell_id).strip())
    except Exception:
        return {"status": "INVALID_INPUT", "reason": "cell_id must be an integer"}
    base = _research(cid)                      # (1) research — always first; preserves legacy behaviour
    if base.get("status") == "OK":
        return base
    if not config.RESOLVER_ENABLED:
        return base                            # rollback: legacy-only
    op = _operational(cid)                     # (2) operational on disk
    if op:
        return op
    if config.ONDEMAND_ENABLED:                # (3) on-demand (separate flag, default OFF)
        od = _ondemand(cid)
        if od:
            return od
    return base                                # honest NO_DATA passthrough

def has_image(cell_id):
    """Cheap availability check (no byte load): research OR operational-on-disk. Used for ranking flags."""
    try:
        cid = int(cell_id)
    except Exception:
        return False
    row = _index().get(cid)
    if row and str(row.get("dataset", "")).startswith("operational"):
        ip = row.get("image_path", "")
        disk = ip if os.path.isabs(ip) else os.path.join(config.RGB_ROOT, ip)
        if os.path.exists(disk):
            return True
    if not config.RESOLVER_ENABLED:
        pass
    return _hr().get_image_by_cell(cid).get("status") == "OK"

def load_bytes(resolved):
    """Return PNG bytes for a resolved image (zip member or disk file)."""
    m = resolved.get("_media")
    if m == "zip":
        import image_loader
        return image_loader.load_png_bytes(resolved["rgb_internal_path"])
    if m in ("disk", "ondemand"):
        with open(resolved["rgb_disk_path"], "rb") as f:
            return f.read()
    raise KeyError("resolved image has no loadable media")

# --------------------------------------------------------------------------- (3) on-demand extraction
_cell_locks = {}
_locks_guard = threading.Lock()

def _lock_for(cid):
    with _locks_guard:
        lk = _cell_locks.get(cid)
        if lk is None:
            lk = _cell_locks[cid] = threading.Lock()
        return lk

def _footprint_overlaps_research(x, y):
    """ACTUAL 320 m patch-footprint overlap: two 320 m patches overlap iff |dx|<320 AND |dy|<320.
    Returns (overlaps: bool, n_overlapping). NOT a center-distance rule."""
    W = config.PATCH_CONTEXT_M
    n = sum(1 for (rx, ry) in _research_centers() if abs(x - rx) < W and abs(y - ry) < W)
    return (n > 0, n)

def _cache_paths(cid):
    rgb = os.path.join(config.ONDEMAND_CACHE_DIR, "rgb_224x224", f"cell_{cid}_RGB.png")
    npz = os.path.join(config.ONDEMAND_CACHE_DIR, "multispectral_6band_32x32", f"cell_{cid}_6band.npz")
    return rgb, npz

def _raster_mtime():
    try:
        return os.path.getmtime(config.SOURCE_RASTER)
    except OSError:
        return None

def _enforce_cache_cap():
    """LRU eviction by mtime once the cache exceeds ONDEMAND_CACHE_MAX patches."""
    rgb_dir = os.path.join(config.ONDEMAND_CACHE_DIR, "rgb_224x224")
    if not os.path.isdir(rgb_dir):
        return
    pngs = [os.path.join(rgb_dir, f) for f in os.listdir(rgb_dir) if f.endswith("_RGB.png")]
    if len(pngs) <= config.ONDEMAND_CACHE_MAX:
        return
    pngs.sort(key=lambda p: os.path.getmtime(p))        # oldest first
    for p in pngs[:len(pngs) - config.ONDEMAND_CACHE_MAX]:
        cid = os.path.basename(p).split("cell_")[1].split("_RGB")[0]
        try:
            os.remove(p)
            npz = os.path.join(config.ONDEMAND_CACHE_DIR, "multispectral_6band_32x32", f"cell_{cid}_6band.npz")
            if os.path.exists(npz):
                os.remove(npz)
        except OSError:
            pass

def _ondemand(cell_id, _timings=None):
    """Extract one patch on demand from the source GeoTIFF using the validated methodology.
    operational_only; cached with concurrency protection, mtime-based invalidation, and an LRU cap.
    Returns a resolved dict or None (cell not in grid / insufficient valid pixels / deps missing)."""
    cid = int(cell_id)
    xy = _coords().get(cid)
    if xy is None:
        return None                                      # not in the authoritative grid
    rgb_path, npz_path = _cache_paths(cid)
    mtime = _raster_mtime()

    def _meta(from_cache):
        overlaps, n = _footprint_overlaps_research(*xy)
        return {"status": "OK", "cell_id": cid, "_media": "ondemand", "rgb_disk_path": rgb_path,
                "source": "Sentinel-2 (on-demand extraction)", "composite_period": ACQ,
                "dataset": "ondemand", "dataset_role": "operational_only",
                "leakage_risk": "FOOTPRINT_OVERLAP" if overlaps else "clear_no_footprint_overlap",
                "research_footprint_overlaps": n, "center_x_utm": xy[0], "center_y_utm": xy[1],
                "cache_hit": from_cache, "quality_validation_status": "PASS_ondemand"}

    # cache hit (valid + same raster version)
    if os.path.exists(rgb_path) and os.path.exists(npz_path):
        sidecar = rgb_path + ".src"
        if mtime is None or (os.path.exists(sidecar) and _read_f(sidecar) == str(mtime)):
            if _timings is not None:
                _timings["cache"] = True
            return _meta(True)

    lock = _lock_for(cid)
    with lock:                                           # concurrency protection (per cell)
        if os.path.exists(rgb_path) and os.path.exists(npz_path):   # double-check after acquiring
            return _meta(True)
        try:
            import numpy as np
            import rasterio
            from rasterio.windows import Window
            from PIL import Image
        except Exception:
            return None                                  # deps missing -> no on-demand
        if not os.path.exists(config.SOURCE_RASTER):
            return None
        t0 = time.perf_counter()
        with rasterio.open(config.SOURCE_RASTER) as src:  # READ-ONLY
            irow, icol = src.index(xy[0], xy[1])
            H, Wd = src.height, src.width
            if not (_HALF <= irow <= H - _HALF and _HALF <= icol <= Wd - _HALF):
                return None                               # window would clip the raster
            arr = src.read(window=Window(icol - _HALF, irow - _HALF, _PATCH, _PATCH)).astype("float32")
        valid = np.all(arr != _NODATA, axis=0) & np.all(np.isfinite(arr), axis=0)
        if float(valid.mean()) < config.ONDEMAND_MIN_VALID:
            return None                                   # too much NoData -> refuse (no bad image)
        # standardize EXACTLY as the validated methodology: clip[0,0.6]/0.6 *255 FLOOR, bilinear 224
        rgb = np.clip(np.stack([arr[2], arr[1], arr[0]], -1), 0.0, _RGB_MAX) / _RGB_MAX
        rgb[~valid] = 0.0
        rgb8 = (rgb * 255.0).astype("uint8")
        os.makedirs(os.path.dirname(rgb_path), exist_ok=True)
        os.makedirs(os.path.dirname(npz_path), exist_ok=True)
        def _save_npz(tmp):               # file handle so numpy does NOT append '.npz' to the temp name
            with open(tmp, "wb") as fh:
                np.savez_compressed(fh, reflectance=arr, valid_mask=valid,
                                    band_names=np.array(_BANDS), cell_id=cid, pixel_size_m=10)
        _atomic(npz_path, _save_npz)
        _atomic(rgb_path, lambda tmp: Image.fromarray(rgb8).resize((_DISPLAY, _DISPLAY), Image.BILINEAR).save(tmp, "PNG"))
        if mtime is not None:
            _write_f(rgb_path + ".src", str(mtime))       # cache-invalidation sidecar
        _enforce_cache_cap()
        if _timings is not None:
            _timings["extract_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            _timings["cache"] = False
        return _meta(False)

def _atomic(path, write_fn):
    """Write via a temp file in the same dir then os.replace (atomic)."""
    tmp = path + f".tmp.{os.getpid()}.{threading.get_ident()}"
    write_fn(tmp)
    os.replace(tmp, path)

def _read_f(p):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return None

def _write_f(p, s):
    try:
        with open(p, "w") as f:
            f.write(s)
    except OSError:
        pass
