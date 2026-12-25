# -*- coding: utf-8 -*-
"""UrbanSense-AI - Phase 11B Geographic Intelligence.

Turns verified boundary polygons into answers about real places, so a user can ask about
"لواء ماركا" or "صويلح" instead of a cell id.

Honesty rules this module enforces (they are the whole point of it):
  * Only places with a VERIFIED polygon get an area statistic. A name we merely know the
    location of (an OSM point) can never produce a "neighbourhood average".
  * Every statistic is area-weighted by the real intersection of the cell polygon with the
    boundary (overlap_fraction x cell_area_m2), never a plain mean of whatever cells touched it.
  * HPI keeps its existing eligibility rule: only hpi_eligible cells enter an HPI average, and
    the excluded count is reported rather than hidden.
  * A radius or a drawn polygon is labelled as exactly that - never as a neighbourhood.
  * An ambiguous name returns candidates; it never silently picks one.
  * cell_id stays the internal key everywhere; names are a display layer on top of it.

Feature flag: URBANSENSE_GEO_ENABLED=0 disables the whole layer (the assistant then behaves
exactly as it did in Phase 11A).
"""
import csv
import functools
from once import once
import io
import json
import math
import os
import re

import config

try:
    import arabic_nlp as anlp
    _norm = anlp.normalize
except Exception:                                   # keep the module importable on its own
    def _norm(s):
        return (s or "").strip().lower()

EARTH_R = 6371008.8

# --------------------------------------------------------------------------- loading
@once(maxsize=1)
def _mapping():
    """cell_id -> rows, and place key -> [(cell_id, weight_m2)] for every verified polygon."""
    by_cell, by_place, meta = {}, {}, {}
    p = config.GEO_MAPPING_CSV
    if not (p and os.path.exists(p)):
        return by_cell, by_place, meta
    with io.open(p, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            cid = int(r["cell_id"])
            frac = float(r["overlap_fraction"] or 0)
            area = float(r["cell_area_m2"] or 0)
            by_cell.setdefault(cid, []).append(r)
            if frac <= 0:
                continue
            w = frac * area
            for lvl, ar, en in (("liwa", r["district_ar"], r["district_en"]),
                                ("qada_nahiya", r["subdistrict_ar"], r["subdistrict_en"]),
                                (r.get("neighbourhood_kind") or "place",
                                 r["neighbourhood_ar"], r["neighbourhood_en"])):
                if not ar:
                    continue
                key = lvl + "|" + ar
                by_place.setdefault(key, []).append((cid, w))
                meta.setdefault(key, {"level": lvl, "name_ar": ar, "name_en": en,
                                      "source": r["boundary_source"],
                                      "method": r["assignment_method"]})
    return by_cell, by_place, meta


@once(maxsize=1)
def _cells():
    """cell_id -> the heat/HPI facts we aggregate. Read-only; no value is recomputed here."""
    out = {}
    with io.open(config.INTEGRATED_CSV, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                cid = int(r["cell_id"])
            except Exception:
                continue
            def num(k):
                v = r.get(k, "")
                try:
                    return float(v)
                except Exception:
                    return None
            out[cid] = {"lst": num("observed_lst_c"), "hpi": num("hpi_corrected"),
                        "hpi_eligible": str(r.get("hpi_eligible", "")).strip().lower() == "true",
                        "tier": r.get("hpi_tier") or None,
                        "lon": num("longitude"), "lat": num("latitude"),
                        "x": num("x_utm"), "y": num("y_utm"),
                        "in_gam": str(r.get("in_gam_boundary", "")).strip().lower() == "true"}
    return out


# Phase 13 TASK 7. Arabic names that OpenStreetMap leaves out of the object itself but points
# to through that object's own `wikidata` tag (labels read from wikidata.org, 2026-12-24, CC0).
# "place_polygon|Jabal Al Naser" was already in use under its Latin name. The two objects with
# no name at all are labelled in the registry ONLY: an outline whose name and level are absent
# in the source is not promoted to a verified neighbourhood boundary here.
_AR_FROM_WIKIDATA = {
    "place_polygon|Jabal Al Naser": {"name_ar": "جبل النصر", "wikidata": "Q12204784"},
    # sub-districts OSM names in English only: the Arabic of the SAME name on the liwa that
    # the boundary file gives in both languages ("Sahab District" = لواء سحاب)
    "qada_nahiya|Sahab Sub-District": {"name_ar": "قضاء سحاب"},
    "qada_nahiya|Na'oor Sub-District": {"name_ar": "قضاء ناعور"},
    "qada_nahiya|Mahes and Fuhais Sub-District": {"name_ar": "قضاء ماحص والفحيص"},
    "qada_nahiya|Al-Salt Sub-District": {"name_ar": "قضاء السلط"},
    "unnamed_polygon|osm:way/1548190879": {"name_ar": "القويسمة", "wikidata": "Q3505801"},
    "unnamed_polygon|osm:way/1548190880": {"name_ar": "أم الحيران", "wikidata": "Q16122053"},
}
_HAS_OUTLINE = {_norm("جبل النصر")}       # the point entry of the outline above


@once(maxsize=1)
def _gazetteer():
    """Every name we can recognise, with what we can actually DO with it."""
    _, by_place, meta = _mapping()
    rows = []
    seen = set()
    for key, m in meta.items():
        ar = _AR_FROM_WIKIDATA.get(key, {}).get("name_ar")
        rows.append({"key": key, "name_ar": ar or m["name_ar"],
                     "name_en": m["name_en"] or (m["name_ar"] if ar else ""),
                     "kind": m["level"], "has_polygon": True,
                     "n_cells": len({c for c, _ in by_place.get(key, [])}),
                     "lon": None, "lat": None, "source": m["source"]})
        seen.add(_norm(m["name_ar"]))
    p = config.GEO_GAZETTEER_CSV
    if p and os.path.exists(p):
        with io.open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r.get("has_polygon") == "yes":
                    continue                        # already covered by the mapping above
                nm = (r.get("name_ar") or "").strip()
                if not nm or _norm(nm) in _HAS_OUTLINE:
                    continue
                lon = r.get("longitude") or ""
                lat = r.get("latitude") or ""
                rows.append({"key": (r.get("kind") or "name") + "|" + nm, "name_ar": nm,
                             "name_en": (r.get("name_en") or "").strip(),
                             "kind": r.get("kind") or "name", "has_polygon": False, "n_cells": 0,
                             "lon": float(lon) if lon else None,
                             "lat": float(lat) if lat else None,
                             "source": r.get("source") or "", "license": r.get("license") or ""})
    for r in rows:
        r["norm_ar"] = _norm(r["name_ar"])
        r["norm_en"] = (r["name_en"] or "").strip().lower()
    return rows


# --------------------------------------------------------------------------- name search
_STRIP = re.compile(r"^(لواء|قضاء|ناحيه|ناحية|منطقه|منطقة|حي|بلديه|بلدية|ال)\s*")
_STRIP_EN = re.compile(r"\s*(sub-?district|district|governorate|municipality|qasabah)\s*$", re.I)
# the level each verified polygon sits at, biggest first: a bare name like "ماركا" means the
# liwa, not the qada inside it - but the answer always SAYS which one it used.
_LEVEL_RANK = {"liwa": 0, "municipality": 1, "qada_nahiya": 2, "place_polygon": 3}


# "بعمان" means the whole study area, not the OSM nahiya that happens to be called عمان.
# A city-wide name must fall through to the existing citywide answers.
_CITY_WIDE = {_norm(x) for x in ("عمان", "عمّان", "امانة عمان", "أمانة عمان",
                                 "امانة عمان الكبرى", "عمان الكبرى", "amman",
                                 "greater amman", "greater amman municipality")}


def _variants(n):
    out = {n}
    s = _STRIP.sub("", n).strip()
    if s:
        out.add(s)
    return {v for v in out if len(v) >= 3 and v not in _CITY_WIDE}



# Phase 12 TASK 4/2. A place name has to match as a WORD, not as any run of letters.
# "العالية" in "الأولوية العالية" was matching the village "العال", which then took one of
# the two comparison slots and quietly dropped the place the user actually named. A match
# is accepted when what precedes it is a word boundary or one of Arabic's attached
# particles (و ب ل ف ك + ال), and what follows is a boundary or a suffix particle.
_AR_LETTER = "\u0621-\u063a\u0641-\u064a"
_WORD_CH = re.compile("[%sA-Za-z0-9]" % _AR_LETTER)
_LEAD_OK = ("", "و", "ب", "ل", "ف", "ك", "وب", "ول", "وف", "بال", "لل", "وال", "فال", "كال", "ال")


def _word_match(hay, needle):
    """Index of a word-bounded occurrence of `needle` in `hay`, or -1."""
    if not needle:
        return -1
    start = 0
    n = len(needle)
    while True:
        i = hay.find(needle, start)
        if i < 0:
            return -1
        start = i + 1
        # right edge: end of string, or a non-word character
        j = i + n
        if j < len(hay) and _WORD_CH.match(hay[j]):
            continue
        # left edge: start of string, a non-word character, or an attached particle that
        # itself begins a word
        if i == 0 or not _WORD_CH.match(hay[i - 1]):
            return i
        k = i
        while k > 0 and _WORD_CH.match(hay[k - 1]):
            k -= 1
        if hay[k:i] in _LEAD_OK:
            return i
    return -1


def find(text, limit=8):
    """Candidate places mentioned in `text`. Longest match wins; ties are returned as
    candidates so the caller can ASK instead of guessing."""
    if not config.GEO_ENABLED:
        return []
    t_ar = _norm(text or "")
    t_en = (text or "").strip().lower()
    hits = []
    for g in _gazetteer():
        best = 0
        for v in _variants(g["norm_ar"]):
            if v and _word_match(t_ar, v) >= 0:
                best = max(best, len(v))
        for ven in {g["norm_en"], _STRIP_EN.sub("", g["norm_en"]).strip()}:
            if ven and len(ven) >= 4 and _word_match(t_en, ven) >= 0:
                best = max(best, len(ven))
        if best:
            hits.append((best, g))
    if not hits:
        return []
    hits.sort(key=lambda h: (-h[0], not h[1]["has_polygon"],
                             h[1].get("lon") is None and not h[1]["has_polygon"],
                             _LEVEL_RANK.get(h[1]["kind"], 9), -h[1]["n_cells"]))
    top = hits[0][0]
    # keep every match at the longest length (that is the real ambiguity), then fill
    out = [g for ln, g in hits if ln == top]
    for ln, g in hits:
        if g not in out and len(out) < limit:
            out.append(g)
    return out[:limit]


def _base(name_ar):
    return _STRIP.sub("", _norm(name_ar)).strip()


# Places whose whole name is an ordinary word of this subject. They are recognised by their full
# name ("منطقة المدينة", "حي البلدية") and never by the bare word.
_COMMON_NOUN = {"احد", "المدينه", "مدينه", "البلديه", "بلديه", "الشجره", "شجره", "الاسكان", "اسكان", "الاخضر", "اخضر", "بيضاء", "البيضاء"}


def find_distinct(text, limit=4):
    """One best candidate per distinct place NAME, in the order the names appear in the text.

    This is what a comparison needs ("قارن بين ماركا وخلدا"): two different places, not two
    spellings of one. Each entry carries `alternatives`, so an ambiguous name can be put back
    to the user instead of being resolved silently.
    """
    if not config.GEO_ENABLED:
        return []
    t_ar = _norm(text or "")
    t_en = (text or "").strip().lower()
    groups = {}
    for g in _gazetteer():
        matched, pos = 0, None
        for v in _variants(g["norm_ar"]):
            if v in _COMMON_NOUN:
                continue                 # "كل المدينة", "أي بلدية": the word, not the place of that name
            i = _word_match(t_ar, v)
            if v and i >= 0 and len(v) > matched:
                matched, pos = len(v), i
        for ven in {g["norm_en"], _STRIP_EN.sub("", g["norm_en"]).strip()}:
            i = _word_match(t_en, ven) if ven and len(ven) >= 4 else -1
            if i >= 0 and len(ven) > matched:
                matched, pos = len(ven), i
        if not matched:
            continue
        b = _base(g["name_ar"])
        cur = groups.get(b)
        rank = (not g["has_polygon"], g.get("lon") is None and not g["has_polygon"],
                _LEVEL_RANK.get(g["kind"], 9), -g["n_cells"])
        if cur is None or rank < cur["rank"]:
            groups[b] = {"best": g, "rank": rank, "pos": pos, "matched": matched, "alts": []}
        if cur is not None:
            groups[b]["pos"] = min(groups[b]["pos"], pos)
    # a longer name swallows a shorter one that is part of it ("لواء ماركا" vs "ماركا")
    bases = sorted(groups, key=lambda b: -len(b))
    drop = set()
    for i, b in enumerate(bases):
        for b2 in bases[i + 1:]:
            if b2 != b and b2 in b:
                drop.add(b2)
    keep = [groups[b] for b in groups if b not in drop]
    for k in keep:
        nm = _base(k["best"]["name_ar"])
        k["alternatives"] = [g for g in _gazetteer()
                             if _base(g["name_ar"]) == nm and g["key"] != k["best"]["key"]]
    keep.sort(key=lambda k: k["pos"])
    return [{"place": k["best"], "alternatives": k["alternatives"]} for k in keep[:limit]]


def by_key(key):
    for g in _gazetteer():
        if g["key"] == key:
            return g
    return None


# --------------------------------------------------------------------------- selections
# ------------------------------------------------- true weights against a place's polygon
#
# PHASE 11C VERIFICATION FINDING (confirmed by independent re-derivation).
# cell_geographic_mapping_v2.csv is an overlay of (liwa x qada x municipality). Its
# overlap_fraction is the share of a cell that falls in a given LIWA piece; the municipality
# name is then attached to that whole piece. So for a municipality the fractions of its cells
# always sum to 1.0, as if no cell were ever cut by the municipality's own outline. Checking
# Sweileh against the OSM admin_level 8 polygon directly shows 260 of its cells ARE cut by
# that outline, and the inherited weights overstate the area by 1.13 km2 (19.06 vs 17.94).
#
# The fix is to weight by the place's OWN polygon, with the same method the mapping claims
# for itself: intersect each 100 m cell square with the polygon in EPSG:32636. Which cells
# are eligible for HPI, and how HPI is computed, are untouched - only the spatial weights.
_GEOM_OK = None


def _geom():
    """shapely + pyproj, or None. Without them the inherited weights are used, and said so."""
    global _GEOM_OK
    if _GEOM_OK is None:
        try:
            from shapely.geometry import shape, box          # noqa: F401
            from shapely.prepared import prep                # noqa: F401
            import pyproj                                    # noqa: F401
            _GEOM_OK = True
        except Exception:
            _GEOM_OK = False
    return _GEOM_OK


@once(maxsize=1)
def _boundary_polys():
    """{place_key: shapely polygon in EPSG:32636} from the verified OSM boundary file."""
    if not _geom():
        return {}
    from shapely.geometry import shape
    from shapely.ops import transform as _tf
    import pyproj
    to_utm = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True).transform
    out = {}
    try:
        with io.open(config.GEO_BOUNDARIES_GEOJSON, encoding="utf-8") as f:
            gj = json.load(f)
    except Exception:
        return {}
    for ft in gj.get("features", []):
        pr = ft.get("properties") or {}
        k = pr.get("place_key") or _key_for(pr)
        if not k:
            continue
        try:
            g = shape(ft["geometry"])
            if not g.is_valid:
                g = g.buffer(0)
            out[k] = _tf(to_utm, g)
        except Exception:
            continue
    return out


_LEVEL_KIND = {"5": "liwa", "6": "qada_nahiya", "8": "municipality"}


def _key_for(pr):
    nm = pr.get("name_ar") or pr.get("name")
    if not nm:
        return None
    kind = _LEVEL_KIND.get(str(pr.get("admin_level") or ""), "place_polygon")
    return "%s|%s" % (kind, nm)


@functools.lru_cache(maxsize=1)
def boundary_ids():
    """{place_key: {place_id, osm_type, osm_id, admin_level, level_status, name_status}}.

    Phase 13 TASK 7. Every verified boundary carries the OSM object it came from, so
    لواء ماركا and قضاء ماركا are two ids, not one name. Two boundaries in the source have
    no name at all and seven have no administrative level. Those gaps are in OpenStreetMap;
    they are LABELLED here, never filled in with a guess.
    """
    out = {}
    try:
        with io.open(config.GEO_BOUNDARIES_GEOJSON, encoding="utf-8") as f:
            gj = json.load(f)
    except Exception:
        return out
    for ft in gj.get("features", []):
        pr = ft.get("properties") or {}
        pid = "osm:%s/%s" % (pr.get("osm_type") or "?", pr.get("osm_id"))
        lvl = pr.get("admin_level")
        named = bool(pr.get("name_ar") or pr.get("name"))
        k = pr.get("place_key") or _key_for(pr) or ("unnamed_polygon|" + pid)
        rec = {"place_id": pid, "osm_type": pr.get("osm_type"), "osm_id": pr.get("osm_id"),
               "admin_level": lvl, "place_tag": pr.get("place"),
               "name_ar": pr.get("name_ar") or pr.get("name"),
               "name_status": "named" if named else "unnamed_in_source",
               "level_status": "official_level" if lvl else "no_admin_level_in_source",
               "display_ar": (pr.get("name_ar") or pr.get("name")
                              or "حدود بدون اسم بالمصدر (%s)" % pid)}
        wd = _AR_FROM_WIKIDATA.get(k)
        if wd and not wd.get("wikidata"):
            rec["display_ar"], rec["name_status"] = wd["name_ar"], "arabic_from_parent_liwa_name"
        elif wd:
            rec["wikidata"] = wd["wikidata"]
            rec["name_ar_wikidata"] = wd["name_ar"]
            rec["display_ar"] = (wd["name_ar"] if named else
                                 "%s (حدود بدون اسم على OpenStreetMap؛ الاسم من وسم Wikidata %s)"
                                 % (wd["name_ar"], wd["wikidata"]))
            rec["name_status"] = ("arabic_name_from_wikidata_tag" if named
                                  else "unnamed_in_source_wikidata_label")
        out.setdefault(k, rec)
    return out


@once(maxsize=256)
def _true_weights(key):
    """[(cell_id, intersected_m2)] against the place's own polygon, or None if not possible."""
    poly = _boundary_polys().get(key)
    if poly is None:
        return None
    import selection_geometry as SG           # Phase 13: the one shared intersection
    return SG.intersect_grid(poly) or None


def cells_for_place(key, exact=True):
    """[(cell_id, weight_m2)] for a verified polygon, else None.

    exact=True weights by the place's own outline (see the note above). It falls back to the
    mapping's inherited weights when the geometry libraries or the polygon are unavailable,
    and place_stats() reports which of the two was used.

    Phase 13 TASK 7: a key no gazetteer entry matches RAISES. It used to return nothing,
    which a caller could not tell apart from "this place has no eligible cells" - and one
    did exactly that in the Phase 12D audit. A known place without a boundary still
    returns None; use selection_geometry.place_status() to name the case.
    """
    if by_key(key) is None:
        import selection_geometry as SG
        raise SG.SelectionError(SG.UNKNOWN_LOCATION, str(key))
    if exact and config.GEO_EXACT_WEIGHTS:
        tw = _true_weights(key)
        if tw:
            return tw
    _, by_place, _ = _mapping()
    return by_place.get(key)


def weighting_method(key):
    """Which weighting cells_for_place() would use for this place - for honest reporting."""
    if config.GEO_EXACT_WEIGHTS and _true_weights(key):
        return "exact_polygon_intersection_epsg32636"
    return "inherited_liwa_overlay_fraction"


def cells_in_radius(lon, lat, radius_m):
    """[(cell_id, intersected_m2)], radius_used for a metric circle. Phase 13 TASK 2: a
    real buffer in EPSG:32636 intersected with each cell square. It used to take whole
    cells by their centre. A circle off the study grid gives []; use
    selection_geometry.select() to get the reason and the coverage accounting."""
    import selection_geometry as SG
    try:
        r = SG.select("radius", lon=lon, lat=lat, radius_m=radius_m)
        return r["pairs"], r["radius_m"]
    except SG.SelectionError:
        return [], 0.0


def cells_in_polygon(ring_lonlat, holes=None):
    """[(cell_id, intersected_m2)] for a drawn ring, exact. [] when nothing usable; use
    selection_geometry.select() to get the reason and the coverage accounting."""
    import selection_geometry as SG
    try:
        return SG.select("polygon", ring=ring_lonlat, holes=holes)["pairs"]
    except SG.SelectionError:
        return []


# --------------------------------------------------------------------------- aggregation
STUDY_AREA_KM2 = 415.24          # 41,524 cells x 0.01 km2


def aggregate(cells_w, label_ar, selection_kind, source=None, method=None,
              weight_basis=None, place_area_km2=None, coverage=None):
    """Area-weighted statistics over a selection.

    cells_w holds one ROW PER INTERSECTION, so a cell that straddles the boundary appears
    twice with two partial weights. The weighted means are right either way - each row only
    contributes its own share - but a COUNT of rows is not a count of cells. Phase 11B
    counted rows, which is how Sweileh came out with 1,970 "cells with LST" and 1,926
    "eligible" against 1,906 unique cells. Every counter below now counts unique cells, and
    the area-based quantities are reported separately and named for what they are.
    """
    C = _cells()
    per_cell = {}
    for cid, w in cells_w:
        if w > 0 and cid in C:
            per_cell[cid] = per_cell.get(cid, 0.0) + w
    if not per_cell:
        return {"status": "NO_DATA", "label_ar": label_ar, "selection": selection_kind,
                "reason": "no cell in this selection"}
    w_sum = lst_w = hpi_w = 0.0
    lst_sum = hpi_sum = 0.0
    n_lst = n_hpi = n_excl = 0
    vals = []
    tiers, tier_w = {}, {}
    split = 0
    for cid, w in per_cell.items():
        c = C[cid]
        w_sum += w
        # A cell counts as split only against the right full-cell reference: 10,000 m2 for an
        # exact intersection, the mapping's own cell_area_m2 for the inherited weights.
        full = (10000.0 if weight_basis in ("exact_polygon", "exact_selection")
                else c_area(c, cid))
        if w < full * 0.999:
            split += 1                       # only partly inside the boundary
        if c["lst"] is not None:
            lst_sum += c["lst"] * w
            lst_w += w
            n_lst += 1
            vals.append(c["lst"])
        # HPI keeps its own eligibility rule - unchanged from the research pipeline
        if c["hpi"] is not None and c["hpi_eligible"]:
            hpi_sum += c["hpi"] * w
            hpi_w += w
            n_hpi += 1
            if c["tier"]:
                tiers[c["tier"]] = tiers.get(c["tier"], 0) + 1
                # Phase 12 TASK 4. Area, not cell count: a boundary cell contributes only
                # the square metres that fall inside this place. "percentage of
                # high-priority AREA" has to be weighted the same way the means are.
                tier_w[c["tier"]] = tier_w.get(c["tier"], 0.0) + w
        else:
            n_excl += 1
    if not n_lst:
        return {"status": "NO_DATA", "label_ar": label_ar, "selection": selection_kind,
                "reason": "no cell with an observed LST in this selection"}
    return {
        "status": "OK",
        "label_ar": label_ar,
        "selection": selection_kind,
        # --- counts: every one of these is a count of UNIQUE cells
        "n_cells": len(per_cell),                       # unique intersecting cells
        "n_cells_unique": len(per_cell),
        "n_cells_boundary_split": split,                # unique cells only partly inside
        "n_cells_with_lst": n_lst,
        "n_cells_hpi_eligible": n_hpi,
        "n_cells_hpi_excluded": n_excl,
        # --- area: what the means are actually divided by
        "area_km2": round(w_sum / 1e6, 4),
        "area_equivalent_cells": round(w_sum / 10000.0, 2),
        "lst_denominator_m2": round(lst_w, 1),
        "hpi_denominator_m2": round(hpi_w, 1),
        # Two different things, each named for itself. The first is how much of the 415.24 km2
        # study area this selection is; the second is how much of the PLACE the study grid
        # actually reaches, which is the one that says whether the answer covers the place.
        "share_of_study_area_pct": round(100.0 * w_sum / 1e6 / STUDY_AREA_KM2, 3),
        "grid_coverage_of_place_pct": (round(100.0 * (w_sum / 1e6) / place_area_km2, 2)
                                       if place_area_km2 else None),
        "place_polygon_area_km2": (round(place_area_km2, 4) if place_area_km2 else None),
        # --- values
        "mean_observed_lst_c": round(lst_sum / lst_w, 3),
        "min_observed_lst_c": round(min(vals), 3),
        "max_observed_lst_c": round(max(vals), 3),
        "mean_hpi_corrected": (round(hpi_sum / hpi_w, 3) if n_hpi else None),
        "hpi_tier_counts": tiers or None,
        # Share of the HPI-ELIGIBLE area in each tier. The denominator is stated on purpose:
        # cells excluded from HPI are not in it, because they have no tier to count.
        "hpi_tier_area_pct": ({k: round(100.0 * v / hpi_w, 2) for k, v in tier_w.items()}
                              if tier_w and hpi_w else None),
        "hpi_tier_area_km2": ({k: round(v / 1e6, 4) for k, v in tier_w.items()}
                              if tier_w else None),
        "high_priority_area_pct": (round(100.0 * sum(tier_w.get(t, 0.0)
                                                     for t in ("High", "Critical")) / hpi_w, 2)
                                   if tier_w and hpi_w else None),
        "hpi_tier_denominator_ar": "نسبة من المساحة المؤهلة لحساب HPI داخل الحدود",
        "weighting": (
            "area-weighted: each cell square intersected with this place's own polygon (EPSG:32636)"
            if weight_basis == "exact_polygon" else
            "area-weighted: each cell square intersected with the drawn shape itself (EPSG:32636)"
            if weight_basis == "exact_selection" else
            "area-weighted: liwa-overlay fractions inherited from the mapping (a municipality "
            "outline never cuts a cell here)"
            if selection_kind == "verified_polygon" else "equal weight per cell"),
        "weight_basis": weight_basis or ("mapping" if selection_kind == "verified_polygon"
                                         else "equal"),
        "boundary_source": source,
        "assignment_method": method,
        # Phase 13 TASK 3: how much of what the user selected these numbers speak for
        "coverage": coverage,
        "missing_observation_km2": round(max(w_sum - lst_w, 0.0) / 1e6, 4),
        "hpi_eligible_area_km2": round(hpi_w / 1e6, 4),
        "hpi_excluded_area_km2": round(max(w_sum - hpi_w, 0.0) / 1e6, 4),
    }


def c_area(c, cid):
    """The cell's own area in m2 (the grid is 100 m, but the real polygons vary 9911-10090)."""
    return _cell_area_m2().get(cid, 10000.0)


@functools.lru_cache(maxsize=1)
def _cell_area_m2():
    by_cell, _, _ = _mapping()
    return {cid: float(rs[0]["cell_area_m2"] or 10000.0) for cid, rs in by_cell.items()}


def place_stats(key):
    import selection_geometry as SG
    g = by_key(key)
    if not g:
        return {"status": "NOT_FOUND", "reason": "unknown place key",
                "location_status": SG.UNKNOWN_LOCATION,
                "reason_ar": SG.REASON_AR[SG.UNKNOWN_LOCATION]}
    if not g["has_polygon"]:
        return {"status": "NO_POLYGON", "label_ar": g["name_ar"], "kind": g["kind"],
                "lon": g.get("lon"), "lat": g.get("lat"),
                "location_status": SG.NO_BOUNDARY, "reason_ar": SG.REASON_AR[SG.NO_BOUNDARY],
                "reason": "this name has a location but no verified boundary polygon"}
    cw = cells_for_place(key) or []
    _, _, meta = _mapping()
    m = meta.get(key, {})
    basis = ("exact_polygon" if weighting_method(key) == "exact_polygon_intersection_epsg32636"
             else "mapping")
    poly = _boundary_polys().get(key)
    out = aggregate(cw, g["name_ar"], "verified_polygon",
                    source=m.get("source"), method=m.get("method"),
                    weight_basis=basis,
                    place_area_km2=(poly.area / 1e6 if poly is not None else None),
                    coverage=(SG.coverage_of(poly, cw) if poly is not None else None))
    if out.get("status") != "OK":
        out["location_status"] = SG.OUTSIDE_COVERAGE if not cw else SG.MISSING_DATA
        out["reason_ar"] = SG.REASON_AR[out["location_status"]]
    out["place_id"] = SG.place_id(key)
    out["assignment_method"] = (
        "actual_cell_polygon_intersection_area_weighted_epsg32636 (against this place's own "
        "boundary)" if basis == "exact_polygon" else m.get("method"))
    out["level"] = g["kind"]
    out["name_en"] = g["name_en"]
    out["key"] = key
    return out


# ------------------------------------------------------------------- map labels
# Phase 12 TASK 1. The CARTO label overlay used in 11C now answers every tile with an
# "API KEY REQUIRED" picture (HTTP 200, image/png), which tiled that text across the map.
# Labels are drawn instead from OUR OWN verified gazetteer - the same OSM-derived, ODbL
# source the rest of the geography uses - so nothing depends on an unlicensed service.
# Anchors: a polygon's representative point, or the gazetteer's own coordinate.
_LABEL_MINZOOM = {"liwa": 10, "qada_nahiya": 11, "municipality": 11, "place_polygon": 11,
                  "gam_district": 12, "osm_place_town": 11, "osm_place_suburb": 12,
                  "osm_place_village": 12, "gam_neighbourhood": 13,
                  "osm_place_neighbourhood": 13}
_LABEL_RANK = {"liwa": 0, "qada_nahiya": 1, "municipality": 1, "place_polygon": 2,
               "gam_district": 2, "osm_place_town": 2, "osm_place_suburb": 3,
               "osm_place_village": 3, "gam_neighbourhood": 4,
               "osm_place_neighbourhood": 4}


@once(maxsize=1)
def map_labels():
    """[{name_ar, name_en, kind, lon, lat, min_zoom, rank, key}] for the label layer."""
    out = []
    polys = _boundary_polys()
    inv = None
    if polys:
        try:
            import pyproj
            inv = pyproj.Transformer.from_crs("EPSG:32636", "EPSG:4326",
                                              always_xy=True).transform
        except Exception:
            inv = None
    for g in _gazetteer():
        lon, lat = g.get("lon"), g.get("lat")
        if lon is None and inv is not None and g["key"] in polys:
            try:
                pt = polys[g["key"]].representative_point()
                lon, lat = inv(pt.x, pt.y)
            except Exception:
                lon = None
        if lon is None or lat is None:
            continue
        k = g["kind"]
        out.append({"name_ar": g["name_ar"], "name_en": g.get("name_en") or "",
                    "kind": k, "key": g["key"],
                    "lon": round(float(lon), 6), "lat": round(float(lat), 6),
                    "min_zoom": _LABEL_MINZOOM.get(k, 14),
                    "rank": _LABEL_RANK.get(k, 5),
                    "has_polygon": bool(g.get("has_polygon"))})
    out.sort(key=lambda r: (r["rank"], r["name_ar"]))
    return out


MIN_RANK_AREA_KM2 = 2.0


LEVELS = ("liwa", "qada_nahiya", "municipality", "place_polygon")
LEVEL_AR = {"liwa": "لواء", "qada_nahiya": "قضاء/ناحية", "municipality": "بلدية/منطقة",
            "place_polygon": "حي بحدود موثّقة"}


@functools.lru_cache(maxsize=1)
def _level_keys():
    _, _, meta = _mapping()
    out = {}
    for k, m in meta.items():
        out.setdefault(m["level"], []).append(k)
    return out


@once(maxsize=8)
def _ranked_all(level):
    """Every verified unit at one level with its exact-weight statistics (cached)."""
    rows = []
    for key in _level_keys().get(level, []):
        s = place_stats(key)
        if s.get("status") == "OK":
            rows.append(s)
    return rows


_RANK_FIELD = {"lst": "mean_observed_lst_c", "hpi": "mean_hpi_corrected",
               "high_priority_pct": "high_priority_area_pct", "tree": "tree_fraction_pct"}


@functools.lru_cache(maxsize=256)
def tree_pct(key):
    """Area-weighted share of tree cover inside a verified unit, in percent."""
    import cell_predictors as CP
    m = CP.means({int(c): float(w) for c, w in (cells_for_place(key) or [])})
    return None if m is None else round(100 * m["tree_fraction"], 4)


def rank_places(level="liwa", metric="lst", n=5, descending=True, within=None):
    """Hottest / highest-priority VERIFIED units. Only units with a polygon take part.

    Phase 13: weights are the exact polygon intersections used everywhere else (they were
    the mapping's inherited ones, so a ranking could disagree with the same place's own
    card). `within` limits the ranking to a set of place keys, e.g. the qadas of a liwa.
    """
    field = _RANK_FIELD.get(metric, "mean_observed_lst_c")
    rows = []
    for s in _ranked_all(level):
        if within is not None and s["key"] not in within:
            continue
        v = tree_pct(s["key"]) if metric == "tree" else s.get(field)
        if v is None:
            continue
        rows.append({"key": s["key"], "place_id": s.get("place_id"),
                     "name_ar": s["label_ar"], "name_en": s.get("name_en"), "value": v,
                     "n_cells": s["n_cells"], "area_km2": s["area_km2"],
                     "coverage_pct": (s.get("coverage") or {}).get("data_coverage_pct")})
    # A unit that only clips the study area is not comparable with a whole district: it is
    # held out of the ranking and reported, instead of topping the list on a few cells.
    small = [r for r in rows if r["area_km2"] < MIN_RANK_AREA_KM2]
    rows = [r for r in rows if r["area_km2"] >= MIN_RANK_AREA_KM2]
    rows.sort(key=lambda r: -r["value"] if descending else r["value"])
    return {"ranked": rows[:n], "excluded_small": sorted(small, key=lambda r: -r["area_km2"]),
            "min_area_km2": MIN_RANK_AREA_KM2, "level": level, "metric": metric,
            "level_ar": LEVEL_AR.get(level, level), "n_units": len(rows),
            "weighting": "exact polygon intersection, EPSG:32636"}


@functools.lru_cache(maxsize=1)
def city_reference():
    """Mean and 80th percentile of observed LST over every study cell - "is it hot?" needs one."""
    v = sorted(c["lst"] for c in _cells().values() if c["lst"] is not None)
    return {"mean_lst_c": round(sum(v) / len(v), 3), "p80_lst_c": round(v[int(0.8 * len(v))], 3),
            "n_cells": len(v)}


def compare(groups):
    """groups: [{"label_ar":..,"cells":[(cid,w)..],"selection":..}] -> side-by-side + delta."""
    out = [dict(aggregate(g["cells"] or [], g["label_ar"], g.get("selection", "user_defined"),
                          weight_basis=("exact_polygon" if g.get("selection") == "verified_polygon"
                                        and _geom() else "exact_selection" if _geom() else None),
                          coverage=g.get("coverage")),
                label_ar=g["label_ar"]) for g in groups]
    ok = [o for o in out if o["status"] == "OK"]
    delta = None
    if len(ok) == 2:
        delta = {"lst_difference_c": round(ok[0]["mean_observed_lst_c"]
                                           - ok[1]["mean_observed_lst_c"], 3),
                 "hotter_label_ar": (ok[0] if ok[0]["mean_observed_lst_c"]
                                     >= ok[1]["mean_observed_lst_c"] else ok[1])["label_ar"]}
    return {"status": "OK" if ok else "NO_DATA", "groups": out, "delta": delta,
            "methodology_ar": "المقارنة محسوبة على مجموعات حدّدها المستخدم، مش على تقسيم رسمي."}


# --------------------------------------------------------------------------- diagnostics
def status():
    by_cell, by_place, meta = (_mapping() if config.GEO_ENABLED else ({}, {}, {}))
    lv = {}
    for k, m in meta.items():
        lv[m["level"]] = lv.get(m["level"], 0) + 1
    return {"enabled": bool(config.GEO_ENABLED),
            "mapping_csv": config.GEO_MAPPING_CSV,
            "mapping_exists": os.path.exists(config.GEO_MAPPING_CSV or ""),
            "cells_mapped": len(by_cell),
            "verified_units": lv,
            "gazetteer_names": len(_gazetteer()) if config.GEO_ENABLED else 0,
            "radius_max_m": config.GEO_RADIUS_MAX_M}


def cell_place(cell_id):
    """The human-readable location of a cell: what the assistant shows next to its id."""
    by_cell, _, _ = _mapping()
    rows = sorted(by_cell.get(int(cell_id), []),
                  key=lambda r: -float(r["overlap_fraction"] or 0))
    if not rows:
        return None
    r = rows[0]
    return {"cell_id": int(cell_id), "district_ar": r["district_ar"],
            "district_en": r["district_en"], "subdistrict_ar": r["subdistrict_ar"],
            "neighbourhood_ar": r["neighbourhood_ar"] or None,
            "neighbourhood_kind": r.get("neighbourhood_kind") or None,
            "overlap_fraction": float(r["overlap_fraction"] or 0),
            "split": len(rows) > 1}
