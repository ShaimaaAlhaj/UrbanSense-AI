# -*- coding: utf-8 -*-
"""Phase 12B TASK 4 - render a scenario's layers as Leaflet ImageOverlay PNGs.

Seven layers, each from the verified services and nothing else:

  observed    observed_lst_c              Landsat JJA 2021-2025 median
  baseline    predicted_baseline_lst_c    the engine's BC - what the model says
                                          the cell is WITHOUT the intervention
  simulated   lst_after                   the engine's scenario output
  difference  simulated - baseline        the only correct subtraction, on a
                                          DIVERGING palette centred on zero
  eligible    the engine's own ELIG mask over the selection
  capacity    cells whose achieved change fell short of what was requested
  support     the k-NN support class, where the engine reports one

observed / baseline / simulated share ONE sequential temperature scale so the
three are comparable by eye; difference gets its own diverging scale. No layer
is interpolated, smoothed or upsampled: a cell is a rectangle of flat colour in
the same EPSG:3857 pixel space make_overlays.py uses, so a scenario layer lands
exactly on top of the heat layer.

Nothing here generates imagery of a future state. These are data rasters.
"""
import io
import json
import math
import os
import sys
import threading

sys.dont_write_bytecode = True
import config

try:
    from PIL import Image, ImageDraw
    _PIL = True
except Exception:                                    # pragma: no cover
    _PIL = False
try:
    from pyproj import Transformer
    _PROJ = True
except Exception:                                    # pragma: no cover
    _PROJ = False

PX_PER_CELL = 4
_LOCK = threading.Lock()
_GEOM = {"ready": False}
_CACHE = {}
_CACHE_MAX = 12

# One sequential scale for all three absolute-temperature layers, taken from the
# existing heat overlay so the scenario view cannot disagree with the heat view.
# Phase 13: light yellow to dark red, each step darker than the last, so "hotter" also reads
# without colour vision and in greyscale. (The old ramp went green-yellow-orange-red: its two
# ends were the pair that red-green colour blindness confuses.) Same numeric domain as before.
TEMP_STOPS = [(255, 241, 184), (253, 190, 94), (232, 96, 52), (138, 16, 48)]
TEMP_DOMAIN = (35.7, 53.8)
# Diverging, centred on exactly 0.0: blue cooler, grey no change, red warmer.
DIFF_STOPS_NEG = [(33, 102, 172), (103, 169, 207), (209, 229, 240)]
DIFF_STOPS_POS = [(253, 219, 199), (239, 138, 98), (178, 24, 43)]
DIFF_MAX_C = 2.0

MASK_COLORS = {
    "eligible_yes":      (46, 139, 87, 190),
    "eligible_no":       (190, 190, 190, 70),
    "capacity_limited":  (218, 165, 32, 210),
    "capacity_full":     (46, 139, 87, 150),
    "support_well":      (46, 139, 87, 180),
    "support_low":       (244, 194, 100, 200),
    "support_very_low":  (203, 69, 68, 210),
}


def _seq(stops, domain, v):
    lo, hi = domain
    f = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    j = min(len(stops) - 2, int(f * (len(stops) - 1)))
    a = f * (len(stops) - 1) - j
    s0, s1 = stops[j], stops[j + 1]
    return tuple(int(round(s0[i] * (1 - a) + s1[i] * a)) for i in range(3))


def _diverging(v, vmax=DIFF_MAX_C):
    """Zero is always the midpoint. A cooling of 0.0 never looks like cooling."""
    if v is None:
        return None
    if abs(v) < 1e-9:
        return (235, 235, 235)
    f = min(1.0, abs(v) / float(vmax))
    stops = DIFF_STOPS_NEG[::-1] if v < 0 else DIFF_STOPS_POS
    j = min(len(stops) - 2, int(f * (len(stops) - 1)))
    a = f * (len(stops) - 1) - j
    s0, s1 = stops[j], stops[j + 1]
    return tuple(int(round(s0[i] * (1 - a) + s1[i] * a)) for i in range(3))


def _geometry():
    """Pixel geometry shared by every layer - computed once, identical to make_overlays."""
    if _GEOM["ready"]:
        return _GEOM
    with _LOCK:
        if _GEOM["ready"]:
            return _GEOM
        import csv
        to3857 = Transformer.from_crs("EPSG:32636", "EPSG:3857", always_xy=True)
        to4326 = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
        xy = {}
        with io.open(config.INTEGRATED_CSV, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                try:
                    xy[int(r["cell_id"])] = (float(r["x_utm"]), float(r["y_utm"]))
                except Exception:
                    continue
        if not xy:
            raise RuntimeError("no cells with UTM coordinates")
        half = 50.0
        xs = [v[0] for v in xy.values()]
        ys = [v[1] for v in xy.values()]
        ncols = int(round((max(xs) - min(xs)) / 100.0)) + 1
        nrows = int(round((max(ys) - min(ys)) / 100.0)) + 1
        corners = [to3857.transform(x, y)
                   for x in (min(xs) - half, max(xs) + half)
                   for y in (min(ys) - half, max(ys) + half)]
        x0 = min(c[0] for c in corners); x1 = max(c[0] for c in corners)
        y0 = min(c[1] for c in corners); y1 = max(c[1] for c in corners)
        width = ncols * PX_PER_CELL
        height = int(round(width * (y1 - y0) / (x1 - x0)))
        sx = width / (x1 - x0); sy = height / (y1 - y0)
        west, south = to4326.transform(x0, y0)
        east, north = to4326.transform(x1, y1)
        boxes = {}
        for cid, (x, y) in xy.items():
            ax, ay = to3857.transform(x - half, y + half)
            bx, by = to3857.transform(x + half, y - half)
            b = [int(math.floor((ax - x0) * sx)), int(math.floor((y1 - ay) * sy)),
                 int(math.ceil((bx - x0) * sx)) - 1, int(math.ceil((y1 - by) * sy)) - 1]
            if b[2] < b[0]:
                b[2] = b[0]
            if b[3] < b[1]:
                b[3] = b[1]
            boxes[cid] = b
        _GEOM.update({"ready": True, "boxes": boxes, "width": width, "height": height,
                      "bounds": [[south, west], [north, east]], "grid": [ncols, nrows]})
        return _GEOM


def available():
    return bool(_PIL and _PROJ)


LAYERS = ("observed", "baseline", "simulated", "difference",
          "eligible", "capacity", "support")

LAYER_AR = {
    "observed":   "الحرارة المرصودة (لاندسات)",
    "baseline":   "الأساس المتوقَّع من النموذج",
    "simulated":  "بعد المحاكاة",
    "difference": "الفرق (محاكاة − أساس متوقَّع)",
    "eligible":   "المساحة المؤهّلة للتدخّل",
    "capacity":   "محدودية القدرة الفيزيائية",
    "support":    "درجة إسناد النموذج",
}


def render(layer, cells, only=None):
    """PNG bytes for one layer.

    cells: {cell_id: {...}} as scenario_service.cell_map_full returns, carrying
           observed_lst_c, predicted_baseline_lst_c, simulated_scenario_lst_c,
           delta_lst_c, eligible, modified, capacity_limited, support_class.
    only:  optional iterable of cell ids - everything else is left transparent,
           so an area scenario does not paint the whole city.
    """
    if not available():
        raise RuntimeError("Pillow/pyproj unavailable: scenario overlays cannot be rendered")
    if layer not in LAYERS:
        raise ValueError("unknown layer %r" % (layer,))
    g = _geometry()
    im = Image.new("RGBA", (g["width"], g["height"]), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    keep = set(int(c) for c in only) if only is not None else None
    boxes = g["boxes"]
    for cid, rec in cells.items():
        cid = int(cid)
        if keep is not None and cid not in keep:
            continue
        b = boxes.get(cid)
        if b is None:
            continue
        col = None
        if layer == "observed":
            v = rec.get("observed_lst_c")
            if v is not None:
                col = _seq(TEMP_STOPS, TEMP_DOMAIN, float(v)) + (215,)
        elif layer == "baseline":
            v = rec.get("predicted_baseline_lst_c")
            if v is not None:
                col = _seq(TEMP_STOPS, TEMP_DOMAIN, float(v)) + (215,)
        elif layer == "simulated":
            v = rec.get("simulated_scenario_lst_c")
            if v is not None:
                col = _seq(TEMP_STOPS, TEMP_DOMAIN, float(v)) + (215,)
        elif layer == "difference":
            # Only cells the engine actually modified carry a meaningful change.
            # An untreated cell is transparent, not "zero cooling".
            if rec.get("modified"):
                v = rec.get("delta_lst_c")
                if v is not None:
                    c = _diverging(float(v))
                    col = c + (225,) if c else None
        elif layer == "eligible":
            col = MASK_COLORS["eligible_yes" if rec.get("eligible") else "eligible_no"]
        elif layer == "capacity":
            if rec.get("modified"):
                col = MASK_COLORS["capacity_limited" if rec.get("capacity_limited")
                                  else "capacity_full"]
        elif layer == "support":
            if rec.get("modified"):
                s = (rec.get("support_class") or "").lower()
                col = (MASK_COLORS["support_very_low"] if "very" in s
                       else MASK_COLORS["support_low"] if "low" in s
                       else MASK_COLORS["support_well"])
        if col:
            dr.rectangle(b, fill=col)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def legend(layer):
    """What the colours mean, in Arabic, with real units - never a bare ramp."""
    if layer in ("observed", "baseline", "simulated"):
        lo, hi = TEMP_DOMAIN
        return {"kind": "sequential", "unit": "°م", "min": lo, "max": hi,
                "title_ar": LAYER_AR[layer],
                "note_ar": "نفس تدرّج الألوان للطبقات الحرارية التلاتة، عشان تنقارن بالعين.",
                "stops": [{"at": round(lo + (hi - lo) * t, 1),
                           "rgb": _seq(TEMP_STOPS, TEMP_DOMAIN, lo + (hi - lo) * t)}
                          for t in (0.0, 0.33, 0.66, 1.0)]}
    if layer == "difference":
        return {"kind": "diverging", "unit": "°م", "center": 0.0,
                "min": -DIFF_MAX_C, "max": DIFF_MAX_C, "title_ar": LAYER_AR[layer],
                "note_ar": ("الصفر بالنص دايماً. أزرق = برّد، رمادي = ما تغيّر، أحمر = سخن. "
                            "الفرق = محاكاة ناقص الأساس المتوقَّع، مش ناقص المرصود."),
                "stops": [{"at": v, "rgb": _diverging(v)}
                          for v in (-DIFF_MAX_C, -DIFF_MAX_C/2, 0.0, DIFF_MAX_C/2, DIFF_MAX_C)]}
    if layer == "eligible":
        return {"kind": "categorical", "title_ar": LAYER_AR[layer],
                "items": [{"label_ar": "مؤهّلة", "rgba": MASK_COLORS["eligible_yes"]},
                          {"label_ar": "غير مؤهّلة", "rgba": MASK_COLORS["eligible_no"]}]}
    if layer == "capacity":
        return {"kind": "categorical", "title_ar": LAYER_AR[layer],
                "note_ar": "بتظهر بس على الخلايا اللي فعلاً تعالجت.",
                "items": [{"label_ar": "وصلت المطلوب", "rgba": MASK_COLORS["capacity_full"]},
                          {"label_ar": "محدودة بالقدرة الفيزيائية",
                           "rgba": MASK_COLORS["capacity_limited"]}]}
    return {"kind": "categorical", "title_ar": LAYER_AR["support"],
            "note_ar": "تشخيص إسناد، مش دقّة. بيقول قدّيش الخلية قريبة من مجال التدريب.",
            "items": [{"label_ar": "إسناد جيّد", "rgba": MASK_COLORS["support_well"]},
                      {"label_ar": "إسناد منخفض", "rgba": MASK_COLORS["support_low"]},
                      {"label_ar": "إسناد منخفض جداً", "rgba": MASK_COLORS["support_very_low"]}]}


def bounds():
    return _geometry()["bounds"]


def cached(key, layer, builder, only_key=""):
    """Small LRU so flipping between layers does not re-render each time."""
    ck = "%s|%s|%s" % (key, layer, only_key)
    with _LOCK:
        if ck in _CACHE:
            return _CACHE[ck]
    png = builder()
    with _LOCK:
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[ck] = png
    return png
