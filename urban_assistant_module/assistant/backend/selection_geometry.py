# -*- coding: utf-8 -*-
"""Phase 13 TASK 2/3 - one exact implementation of "which ground did the user select?".

WHY THIS EXISTS
---------------
Until Phase 12D a drawn polygon or a circle selected every study cell whose CENTRE fell
inside it and gave each one a full 10,000 m2. Three things followed:
  * a cell the outline cut in half counted whole or not at all;
  * a selection smaller than a cell, or lying between centres, selected nothing;
  * ground outside the study grid vanished without a word, so a 15.7 km2 drawing in Sahab
    was reported as "7 km2" with no hint that more than half of it has no data.

WHAT IT DOES
------------
The study grid is regular: 41,524 squares of 100 x 100 m aligned to EPSG:32636, cell centres
at x mod 100 = y mod 100 = 50 (verified against the source dataset in Phase 13 TASK 1). So
every selection is turned into a polygon in EPSG:32636 and intersected with the actual cell
squares:

    intersection_area_m2 = area(cell_square INTERSECT selection_polygon)

Those areas are the ONLY spatial weights used downstream, for statistics, comparisons and
scenarios alike.

The eight areas every answer must keep apart (TASK 3):
    A selected_m2            the whole geometry the user drew / the place's whole boundary
    B grid_m2                the part of A lying on the study grid
    C valid_observation_m2   the part of B whose cells have an observed LST
    D valid_prediction_m2    the part of B whose cells have a predicted baseline (engine)
    E eligible_m2            (scenario) eligible for the requested intervention
    F modified_m2            (scenario) actually modified by it
    G unchanged_m2           (scenario) valid but not modified
    H missing_m2             A minus C (or minus D for a scenario): no data, never "zero"

TOLERANCES, all stated
  * SLIVER_M2 = 1.0: an intersection of 1 m2 or less is dropped. Upper bound on the effect:
    1 m2 per touched boundary cell, i.e. < 0.01 % of any realistic selection. Same rule the
    verified administrative polygons have used since Phase 11C, so the two stay consistent.
  * Circles are 2048-gons: their area is short of pi*r^2 by 0.00016 %, and no single cell
    is off by more than 1 m2 at the 5 km radius limit (checked against the closed form).
  * Long edges are densified every ~50 m before projection, so an edge that is straight on
    the map stays straight on the ground (GeoJSON lon/lat edge definition).
  * Areas are planar in EPSG:32636, like the grid itself. Amman is ~3 degrees east of the
    zone's central meridian, where the UTM scale makes planar area ~0.11 % larger than
    ellipsoidal area. Coverage RATIOS are unaffected (same projection on both sides); the
    ellipsoidal area is reported beside it as area_geodesic_km2.
"""
import functools
from once import once
import math

import config

CELL = 100.0
HALF = 50.0
SLIVER_M2 = 1.0
CIRCLE_QUAD_SEGS = 512                 # 2048-gon
DENSIFY_DEG = 0.0005                   # ~50 m at this latitude
MAX_VERTICES = 2000
MAX_EXTENT_KM = 60.0                   # larger than the whole study area

UTM = "EPSG:32636"
WGS = "EPSG:4326"

# Explicit location statuses (TASK 7). An empty list is never returned in their place.
UNKNOWN_LOCATION = "UNKNOWN_LOCATION"
NO_BOUNDARY = "KNOWN_WITHOUT_BOUNDARY"
OUTSIDE_COVERAGE = "OUTSIDE_STUDY_COVERAGE"
MISSING_DATA = "MISSING_DATA"
NO_ELIGIBLE = "NO_ELIGIBLE_CELLS"
INVALID_GEOMETRY = "INVALID_GEOMETRY"
TOO_LARGE = "GEOMETRY_TOO_LARGE"

REASON_AR = {
    UNKNOWN_LOCATION: "ما لقيت هاد المكان بقائمة الأماكن الموثّقة عندي.",
    NO_BOUNDARY: "بعرف موقع هاد المكان بس كنقطة؛ حدوده مش متوفرة عندي، فلازم تحددها عالخريطة.",
    OUTSIDE_COVERAGE: ("المنطقة اللي حددتها برّا شبكة الدراسة بالكامل، فما عندي أي قياس إلها. "
                       "هاد مش معناه إنها باردة أو قليلة الأولوية — ببساطة ما في بيانات."),
    MISSING_DATA: "المنطقة جوّا الشبكة، بس البيانات اللازمة لهاد السؤال ناقصة بكل خلاياها.",
    NO_ELIGIBLE: "المنطقة مغطّاة بالبيانات، بس ما فيها خلايا بتستوفي قواعد هاد التدخّل.",
    INVALID_GEOMETRY: ("الشكل المرسوم مش صالح للحساب (نقاطه قليلة، أو على خط واحد، أو بدون "
                       "مساحة). ارسم الحدود مرّة تانية."),
    TOO_LARGE: "الشكل المرسوم أكبر أو أعقد من الحد المسموح. ارسم منطقة أصغر أو بنقاط أقل.",
}


class SelectionError(ValueError):
    """A selection that cannot be computed, carrying an explicit status."""

    def __init__(self, status, detail=""):
        super().__init__("%s: %s" % (status, detail) if detail else status)
        self.status = status
        self.detail = detail
        self.reason_ar = REASON_AR.get(status, "")


# --------------------------------------------------------------------------- projections
@functools.lru_cache(maxsize=1)
def _tf():
    import pyproj
    return (pyproj.Transformer.from_crs(WGS, UTM, always_xy=True),
            pyproj.Transformer.from_crs(UTM, WGS, always_xy=True))


def _project(geom):
    from shapely.ops import transform
    return transform(_tf()[0].transform, geom)


def _geodesic_km2(geom_wgs):
    import pyproj
    a, _ = pyproj.Geod(ellps="WGS84").geometry_area_perimeter(geom_wgs)
    return abs(a) / 1e6


# --------------------------------------------------------------------------- the grid
@once(maxsize=1)
def _grid():
    """Arrays of cell id and centre in EPSG:32636, plus a (col,row) index. Read-only."""
    import numpy as np
    import geo_service as G
    ids, xs, ys, lst_ok = [], [], [], []
    for cid, c in G._cells().items():
        if c.get("x") is None or c.get("y") is None:
            continue
        ids.append(cid); xs.append(c["x"]); ys.append(c["y"])
        lst_ok.append(c.get("lst") is not None)
    ids = np.asarray(ids, dtype=np.int64)
    xs = np.asarray(xs, float); ys = np.asarray(ys, float)
    return {"id": ids, "x": xs, "y": ys, "lst_ok": np.asarray(lst_ok, bool)}


def grid_extent_utm():
    g = _grid()
    return (g["x"].min() - HALF, g["y"].min() - HALF, g["x"].max() + HALF, g["y"].max() + HALF)


# --------------------------------------------------------------------------- building shapes
def _clean_ring(ring):
    pts = []
    for p in ring or []:
        try:
            lon, lat = float(p[0]), float(p[1])
        except Exception:
            raise SelectionError(INVALID_GEOMETRY, "non-numeric vertex")
        if not (math.isfinite(lon) and math.isfinite(lat)) or abs(lon) > 180 or abs(lat) > 90:
            raise SelectionError(INVALID_GEOMETRY, "coordinate out of range")
        if not pts or pts[-1] != (lon, lat):
            pts.append((lon, lat))
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(set(pts)) < 3:
        raise SelectionError(INVALID_GEOMETRY, "fewer than 3 distinct vertices")
    return pts


def polygon_wgs84(ring, holes=None):
    """A shapely polygon in lon/lat from an outer ring and optional holes.

    A self-crossing outline is repaired with make_valid (even-odd rule) rather than refused
    or silently mis-measured, and the result says so."""
    import shapely
    from shapely.geometry import Polygon, MultiPolygon
    outer = _clean_ring(ring)
    inner = [_clean_ring(h) for h in (holes or [])]
    if len(outer) + sum(len(h) for h in inner) > MAX_VERTICES:
        raise SelectionError(TOO_LARGE, "more than %d vertices" % MAX_VERTICES)
    g = Polygon(outer, inner)
    repaired = not g.is_valid
    if repaired:
        g = shapely.make_valid(g)
        parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type in ("Polygon", "MultiPolygon")]
        flat = [q for p in parts for q in (p.geoms if p.geom_type == "MultiPolygon" else [p])]
        g = flat[0] if len(flat) == 1 else MultiPolygon(flat)
    if g.is_empty or g.area <= 0:
        raise SelectionError(INVALID_GEOMETRY, "the outline has no area")
    return g, repaired


def circle_utm(lon, lat, radius_m):
    """A true metric circle around the point, built in EPSG:32636 before any intersection."""
    from shapely.geometry import Point
    try:
        lon, lat, r = float(lon), float(lat), float(radius_m)
    except Exception:
        raise SelectionError(INVALID_GEOMETRY, "missing or non-numeric circle parameters")
    if not all(map(math.isfinite, (lon, lat, r))) or r <= 0:
        raise SelectionError(INVALID_GEOMETRY, "bad circle parameters")
    x, y = _tf()[0].transform(lon, lat)
    return Point(x, y).buffer(r, quad_segs=CIRCLE_QUAD_SEGS), r


# --------------------------------------------------------------------------- intersection
def intersect_grid(geom_utm):
    """[(cell_id, intersection_m2)] for every study cell the polygon actually overlaps.
    Each cell appears once: the grid has no duplicate squares, and each is tested once."""
    import numpy as np
    import shapely
    g = _grid()
    x0, y0, x1, y1 = geom_utm.bounds
    m = ((g["x"] + HALF > x0) & (g["x"] - HALF < x1)
         & (g["y"] + HALF > y0) & (g["y"] - HALF < y1))
    idx = np.nonzero(m)[0]
    if not len(idx):
        return []
    x, y = g["x"][idx], g["y"][idx]
    sq = shapely.box(x - HALF, y - HALF, x + HALF, y + HALF)
    # A private copy before preparing it. The boundary shapes are cached and shared between
    # requests, and GEOS allows only one thread at a time to prepare or use a prepared shape:
    # two visitors asking together crashed the whole server (access violation, reproduced 3/3).
    geom_utm = shapely.from_wkb(shapely.to_wkb(geom_utm))
    shapely.prepare(geom_utm)
    inside = shapely.contains_properly(geom_utm, sq)
    a = np.where(inside, CELL * CELL, 0.0)
    rest = np.nonzero(~inside)[0]
    if len(rest):
        hit = rest[shapely.intersects(geom_utm, sq[rest])]
        if len(hit):
            a[hit] = shapely.area(shapely.intersection(geom_utm, sq[hit]))
    keep = a > SLIVER_M2
    return list(zip(g["id"][idx][keep].tolist(), a[keep].tolist()))


def coverage_of(geom_utm, pairs, geom_wgs=None):
    """The A/B/C/H accounting for one geometry (D-G are filled in by the scenario layer)."""
    import geo_service as G
    cells = G._cells()
    a = float(geom_utm.area)
    b = float(sum(w for _, w in pairs))
    c = float(sum(w for cid, w in pairs if (cells.get(cid) or {}).get("lst") is not None))
    pct = lambda v: round(100.0 * v / a, 2) if a else None
    out = {
        "selected_m2": round(a, 1), "grid_m2": round(b, 1), "valid_observation_m2": round(c, 1),
        "missing_m2": round(max(a - c, 0.0), 1), "outside_grid_m2": round(max(a - b, 0.0), 1),
        "selected_km2": round(a / 1e6, 4), "grid_km2": round(b / 1e6, 4),
        "valid_observation_km2": round(c / 1e6, 4),
        "missing_km2": round(max(a - c, 0.0) / 1e6, 4),
        "grid_coverage_pct": pct(b), "data_coverage_pct": pct(c),
        "missing_pct": pct(max(a - c, 0.0)),
        "n_cells_touched": len(pairs),
        "denominator_ar": "كل النسب هون من مساحة الشكل اللي حددته كاملة",
        "method": "exact polygon-cell intersection, EPSG:32636",
        "sliver_tolerance_m2": SLIVER_M2,
    }
    if geom_wgs is not None:
        out["area_geodesic_km2"] = round(_geodesic_km2(geom_wgs), 4)
    cov = out["data_coverage_pct"]
    out["coverage_class"] = ("none" if not c else "full" if cov >= 99.5 else
                             "minor_gap" if cov >= 90 else "partial" if cov >= 50 else "low")
    return out


# --------------------------------------------------------------------------- one entry point
def select(kind, ring=None, holes=None, lon=None, lat=None, radius_m=None, place_key=None):
    """Resolve ANY selection to exact weights + coverage.

    Returns {status:"OK", kind, pairs, coverage, repaired, radius_m, radius_requested_m, ...}
    or raises SelectionError with an explicit status. Never returns an empty selection
    as if it were a result.
    """
    import geo_service as G
    if kind == "polygon":
        import shapely
        g, repaired = polygon_wgs84(ring, holes)
        u = _project(shapely.segmentize(g, DENSIFY_DEG))
        meta = {"repaired": repaired}
        gw = g
    elif kind == "radius":
        req = radius_m if radius_m is not None else 1000
        u, r = circle_utm(lon, lat, req)
        lim = float(config.GEO_RADIUS_MAX_M)
        meta = {"repaired": False, "radius_requested_m": r, "radius_clamped": False}
        if r > lim or r < 25:                      # refuse to pretend: say what was used
            r2 = min(max(r, 25.0), lim)
            u, r = circle_utm(lon, lat, r2)
            meta["radius_clamped"] = True
        meta["radius_m"] = r
        gw = None
    elif kind == "place":
        st = place_status(place_key)
        if st["status"] != "OK":
            raise SelectionError(st["status"], str(place_key))
        pairs = G.cells_for_place(place_key)
        poly = G._boundary_polys().get(place_key)
        cov = coverage_of(poly, pairs) if poly is not None else None
        return {"status": "OK", "kind": "place", "pairs": pairs, "coverage": cov,
                "place_key": place_key, "repaired": False}
    else:
        raise SelectionError(INVALID_GEOMETRY, "unknown selection kind %r" % (kind,))

    x0, y0, x1, y1 = u.bounds
    if max(x1 - x0, y1 - y0) / 1000.0 > MAX_EXTENT_KM:
        raise SelectionError(TOO_LARGE, "extent above %g km" % MAX_EXTENT_KM)
    if u.area <= SLIVER_M2:
        raise SelectionError(INVALID_GEOMETRY, "the outline has no area")
    pairs = intersect_grid(u)
    cov = coverage_of(u, pairs, gw)
    if not pairs:
        e = SelectionError(OUTSIDE_COVERAGE, "no study cell intersects the selection")
        e.coverage = cov
        raise e
    out = {"status": "OK", "kind": kind, "pairs": pairs, "coverage": cov}
    out.update(meta)
    return out


# --------------------------------------------------------------------------- places
def place_status(key):
    """Explicit status of a gazetteer key. Distinguishes an unknown name from a known place
    with no boundary, and from one whose boundary lies off the study grid."""
    import geo_service as G
    g = G.by_key(key) if key else None
    if not g:
        return {"status": UNKNOWN_LOCATION, "key": key, "reason_ar": REASON_AR[UNKNOWN_LOCATION]}
    base = {"key": key, "name_ar": g["name_ar"], "kind": g["kind"], "place_id": place_id(key)}
    if not g["has_polygon"]:
        return dict(base, status=NO_BOUNDARY, reason_ar=REASON_AR[NO_BOUNDARY],
                    lon=g.get("lon"), lat=g.get("lat"))
    if not G.cells_for_place(key):
        return dict(base, status=OUTSIDE_COVERAGE, reason_ar=REASON_AR[OUTSIDE_COVERAGE])
    return dict(base, status="OK")


def place_id(key):
    """A stable identifier: the OSM object behind a verified boundary when there is one
    ('osm:relation/1234'), else the gazetteer key itself. Two places that share a name -
    لواء ماركا and قضاء ماركا - therefore never share an id."""
    import geo_service as G
    return (G.boundary_ids().get(key) or {}).get("place_id") or ("key:" + str(key))
