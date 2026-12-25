# -*- coding: utf-8 -*-
"""Phase 11B - render the heat / HPI / tier grids as transparent PNG overlays for Leaflet.

The rasters are drawn in EPSG:3857 (Web Mercator) pixel space, which is exactly how Leaflet
places an ImageOverlay, so a cell lands on the street map where it really is - no re-sampling
of the science data, and no change to any value: the colour ramps are the SAME ones the
existing canvas map uses, so the two views cannot disagree.

Run:  python make_overlays.py            (writes ..\\overlays\\*.png + overlays.json)
"""
import csv
import io
import json
import math
import os
import sys

from PIL import Image, ImageDraw

sys.dont_write_bytecode = True
import config

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "overlays")
PX_PER_CELL = 4                      # 100 m cell -> 4 px: smooth on screen, still exact
R = 6378137.0

RAMPS = {
    # lst: the same stops as scenario_overlays.TEMP_STOPS and the dashboard map
    "lst": {"domain": (35.7, 53.8), "field": "observed_lst_c",
            "stops": [(255, 241, 184), (253, 190, 94), (232, 96, 52), (138, 16, 48)]},
    "hpi": {"domain": (6.73, 83.7), "field": "hpi_corrected",
            "stops": [(102, 159, 208), (110, 204, 173), (244, 194, 100), (203, 69, 68)]},
}
TIER_COLORS = {"Critical": (203, 69, 68), "High": (234, 121, 70), "Moderate": (244, 194, 100),
               "Low": (110, 204, 173), "Very_Low": (102, 159, 208)}


def merc(lon, lat):
    x = R * math.radians(lon)
    y = R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    return x, y


def ramp(cfg, v):
    lo, hi = cfg["domain"]
    f = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    j = min(2, int(f * 3))
    a = f * 3 - j
    s0, s1 = cfg["stops"][j], cfg["stops"][j + 1]
    return tuple(int(round(s0[i] * (1 - a) + s1[i] * a)) for i in range(3))


def main():
    """Draw the grid in Web Mercator pixel space.

    The lattice is regular in EPSG:32636, NOT in longitude/latitude (a UTM column maps to a
    different longitude at every row), so the raster is built from x_utm/y_utm and each cell is
    projected to EPSG:3857 - which is the space a Leaflet ImageOverlay is stretched in.
    """
    from pyproj import Transformer
    to3857 = Transformer.from_crs("EPSG:32636", "EPSG:3857", always_xy=True)
    to4326 = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
    rows = []
    with io.open(config.INTEGRATED_CSV, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                rows.append((float(r["x_utm"]), float(r["y_utm"]),
                             float(r["observed_lst_c"]) if r.get("observed_lst_c") else None,
                             float(r["hpi_corrected"]) if r.get("hpi_corrected") else None,
                             (r.get("hpi_tier") or "").strip(),
                             str(r.get("hpi_eligible", "")).strip().lower() == "true"))
            except Exception:
                continue
    if not rows:
        raise SystemExit("no cells")
    half = 50.0                                    # 100 m cells, x_utm/y_utm are the centres
    xs = [r[0] for r in rows]; ys = [r[1] for r in rows]
    ncols = int(round((max(xs) - min(xs)) / 100.0)) + 1
    nrows = int(round((max(ys) - min(ys)) / 100.0)) + 1
    cx = [min(xs) - half, max(xs) + half]
    cy = [min(ys) - half, max(ys) + half]
    corners = [to3857.transform(x, y) for x in cx for y in cy]
    x0 = min(c[0] for c in corners); x1 = max(c[0] for c in corners)
    y0 = min(c[1] for c in corners); y1 = max(c[1] for c in corners)
    width = ncols * PX_PER_CELL
    height = int(round(width * (y1 - y0) / (x1 - x0)))
    sx = width / (x1 - x0); sy = height / (y1 - y0)
    west, south = to4326.transform(x0, y0)
    east, north = to4326.transform(x1, y1)
    print("grid %dx%d cells | image %dx%d px | lon %.5f..%.5f lat %.5f..%.5f"
          % (ncols, nrows, width, height, west, east, south, north))

    os.makedirs(OUT_DIR, exist_ok=True)
    imgs = {k: Image.new("RGBA", (width, height), (0, 0, 0, 0)) for k in ("lst", "hpi", "tier")}
    dr = {k: ImageDraw.Draw(v) for k, v in imgs.items()}
    for x, y, lst, hpi, tier, elig in rows:
        ax, ay = to3857.transform(x - half, y + half)
        bx, by = to3857.transform(x + half, y - half)
        box = [int(math.floor((ax - x0) * sx)), int(math.floor((y1 - ay) * sy)),
               int(math.ceil((bx - x0) * sx)) - 1, int(math.ceil((y1 - by) * sy)) - 1]
        if box[2] < box[0]:
            box[2] = box[0]
        if box[3] < box[1]:
            box[3] = box[1]
        if lst is not None:
            dr["lst"].rectangle(box, fill=ramp(RAMPS["lst"], lst) + (215,))
        # HPI respects its eligibility rule: an ineligible cell is "no value", never 0
        if hpi is not None and elig:
            dr["hpi"].rectangle(box, fill=ramp(RAMPS["hpi"], hpi) + (215,))
        if tier in TIER_COLORS and elig:
            dr["tier"].rectangle(box, fill=TIER_COLORS[tier] + (215,))
    meta = {"bounds": [[south, west], [north, east]], "width": width, "height": height,
            "px_per_cell": PX_PER_CELL, "grid": [ncols, nrows],
            "crs": "rendered in EPSG:3857 from EPSG:32636 cell corners (Leaflet ImageOverlay)",
            "cells": len(rows), "layers": {}}
    for k, im in imgs.items():
        p = os.path.join(OUT_DIR, "overlay_%s.png" % k)
        im.save(p, optimize=True)
        meta["layers"][k] = {"file": "overlay_%s.png" % k, "bytes": os.path.getsize(p),
                             "domain": RAMPS[k]["domain"] if k in RAMPS else None,
                             "stops": RAMPS[k]["stops"] if k in RAMPS
                                      else [list(v) for v in TIER_COLORS.values()]}
        print(" %-5s %7.1f KB" % (k, os.path.getsize(p) / 1024.0))
    with io.open(os.path.join(OUT_DIR, "overlays.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print("wrote", OUT_DIR)


if __name__ == "__main__":
    main()
