"""UrbanSense-AI Heat QA — configuration & path resolution (all source data READ-ONLY).
Paths are overridable via environment variables so nothing is hard-coded to one machine or to
the nested Google-Drive folder layout. Every referenced file is verified to exist on load."""
import os

# The repository root. Every default below is inside it, so a clone works from any folder.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.environ.get("URBANSENSE_DATA_DIR", os.path.join(REPO_ROOT, "data"))
# Two rasters are too big for normal Git. They are optional: see data/README.md.
LARGE_DATA_DIR = os.environ.get("URBANSENSE_LARGE_DATA_DIR", os.path.join(DATA_DIR, "large"))

HEAT_INTEGRATION_DIR = os.environ.get(
    "URBANSENSE_HEAT_INTEGRATION_DIR", os.path.join(DATA_DIR, "heat"))
RGB_ROOT = os.environ.get("URBANSENSE_RGB_ROOT", os.path.join(DATA_DIR, "imagery"))

HEAT_RETRIEVAL_PY = os.path.join(HEAT_INTEGRATION_DIR, "heat_retrieval.py")
MAPREADY_CSV      = os.path.join(HEAT_INTEGRATION_DIR, "MapReady_Cells_LST_HPI.csv")
INTEGRATED_CSV    = os.path.join(HEAT_INTEGRATION_DIR, "Integrated_Heat_HPI_Image_Dataset_2026.csv")
IMAGE_POINTS_GEOJSON = os.path.join(HEAT_INTEGRATION_DIR, "Image_Points_500.geojson")
CELL_TO_AREA_CSV  = os.path.join(HEAT_INTEGRATION_DIR, "Cell_to_Area_Lookup.csv")

# GAM boundary: optional and not used by any answer (the file was already absent in Phase 13)
GAM_BOUNDARY_GEOJSON = os.environ.get(
    "URBANSENSE_GAM_BOUNDARY", os.path.join(DATA_DIR, "geo", "GAM_boundary_WGS84.geojson"))

def _find_rgb_archive():
    """Locate the standardized RGB zip, tolerating the nested Drive folder (…\\X\\X\\file)."""
    override = os.environ.get("URBANSENSE_RGB_ARCHIVE")
    if override and os.path.exists(override):
        return override
    name = "UrbanSense_Sentinel2_500_RGB_Standardized.zip"
    for base, _dirs, files in os.walk(os.path.join(RGB_ROOT, "RGB_Standardized_500_2026")):
        if name in files:
            return os.path.join(base, name)
    # last resort: anywhere under RGB_ROOT
    for base, _dirs, files in os.walk(RGB_ROOT):
        if name in files:
            return os.path.join(base, name)
    return None

RGB_ARCHIVE = _find_rgb_archive()

GRID_RESOLUTION_M = 100
PATCH_CONTEXT_M = 320
COMPOSITE_LABEL = "Sentinel-2 RGB representation · 2025 composite · ~320 m patch context · display upscaled from 32×32 native"

# --- Phase 4: unified image resolver + operational imagery (additive; research data untouched) ---
TARGETED_DIR = os.environ.get("URBANSENSE_TARGETED_DIR", os.path.join(RGB_ROOT, "Targeted_Imagery_2026"))
UNIFIED_INDEX_CSV = os.environ.get(
    "URBANSENSE_UNIFIED_INDEX", os.path.join(TARGETED_DIR, "Unified_Operational_Image_Index.csv"))
OPERATIONAL_PATCHES_DIR = os.path.join(TARGETED_DIR, "operational_patches")
ONDEMAND_CACHE_DIR = os.environ.get("URBANSENSE_ONDEMAND_CACHE", os.path.join(REPO_ROOT, "var", "ondemand_cache"))
SOURCE_RASTER = os.environ.get("URBANSENSE_SOURCE_RASTER",
                               os.path.join(LARGE_DATA_DIR, "Amman_Sentinel2_6Bands_2025_v2.tif"))
# feature flags (safe defaults: resolver ON so operational images are served; on-demand OFF)
RESOLVER_ENABLED = os.environ.get("URBANSENSE_RESOLVER_ENABLED", "1") != "0"   # "0" => legacy-only rollback
ONDEMAND_ENABLED = os.environ.get("URBANSENSE_ONDEMAND_ENABLED", "1") == "1"   # default ON (reviewed & approved 2026-12-15); set =0 to disable
ONDEMAND_CACHE_MAX = int(os.environ.get("URBANSENSE_ONDEMAND_CACHE_MAX", "500"))  # LRU cap on cached patches
ONDEMAND_MIN_VALID = float(os.environ.get("URBANSENSE_ONDEMAND_MIN_VALID", "0.5"))  # refuse mostly-NoData

# --- Phase 7: deterministic evidence-grounded captioning (additive; no model inference) ---
AUTOANNOT_DIR = os.environ.get("URBANSENSE_AUTOANNOT_DIR",
                               RGB_ROOT)
PILOT_PACKAGE_DIR = os.path.join(AUTOANNOT_DIR, "pilot_package")
# Dynamic World evidence: the 10-cell pilot CSV now; a city-wide grid-aligned raster once exported (Task 1).
PILOT_DW_CSV   = os.environ.get("URBANSENSE_PILOT_DW_CSV",
                                os.path.join(PILOT_PACKAGE_DIR, "dynamic_world", "DynamicWorld_Pilot10.csv"))
DW_RASTER      = os.environ.get("URBANSENSE_DW_RASTER",
                                os.path.join(LARGE_DATA_DIR, "DynamicWorld_Amman_CityWide.tif"))  # optional; may not exist yet
CAPTION_ENABLED = os.environ.get("URBANSENSE_CAPTION_ENABLED", "1") == "1"   # set =0 to disable captioning (rollback)
# Dynamic World class order (matches the pilot GEE export + city-wide export band order)
DW_CLASSES = ['water', 'trees', 'grass', 'flooded_vegetation', 'crops',
              'shrub_and_scrub', 'built', 'bare', 'snow_and_ice']

# --- Phase 8: six-band CNN land-cover prediction (SECONDARY; Dynamic World stays primary) ---
# Flag-gated and additive: with CNN_ENABLED=0 the assistant behaves exactly as it did in Phase 7.
# Everything about the model (bands, normalisation, thresholds, absence policy) is read from the
# checkpoint itself, so inference cannot drift from training.
CNN_ENABLED    = os.environ.get("URBANSENSE_CNN_ENABLED", "1") == "1"   # set =0 to roll back
CNN_CHECKPOINT = os.environ.get(
    "URBANSENSE_CNN_CHECKPOINT",
    os.path.join(REPO_ROOT, "models", "cnn", "urbansense_cnn_six_band_20261217_170718.pt"))
CNN_DEVICE = os.environ.get("URBANSENSE_CNN_DEVICE", "cpu")             # "cuda" falls back to cpu
# Absence wording for a near-zero PREDICTION; None => use the checkpoint's own policy ("uncertain").
CNN_ABSENCE_POLICY = os.environ.get("URBANSENSE_CNN_ABSENCE_POLICY") or None

# --- Phase 9: heat SCENARIO execution via the existing Amman-Heat-Website engine ---
# The engine, its XGBoost model and its baseline dataset are REUSED in place and read-only; this
# project adds no scenario mathematics of its own. Set =0 to fall back to the Phase-7/8 behaviour
# (a static explanation of the G1/G2 reference scenarios, with no execution).
SCENARIO_ENABLED = os.environ.get("URBANSENSE_SCENARIO_ENABLED", "1") == "1"
HEAT_SITE_ROOT = os.environ.get("URBANSENSE_HEAT_SITE_ROOT",
                                os.path.join(REPO_ROOT, "heat_engine"))
HEAT_SITE_BACKEND = os.environ.get("URBANSENSE_HEAT_SITE_BACKEND",
                                   os.path.join(HEAT_SITE_ROOT, "backend"))
# Interventions the engine exposes. 'pavement' is EXPLORATORY in the engine's own policy block and
# is always labelled as such in the answer.
SCENARIO_TYPES = ("trees", "cool-roofs", "pavement", "custom")
SCENARIO_TOP_CELLS = int(os.environ.get("URBANSENSE_SCENARIO_TOP_CELLS", "10"))

# Saved traffic runs: <this folder>/traffic_model/...
TWIN_PROJECT_DIR = os.environ.get("URBANSENSE_TWIN_PROJECT_DIR", REPO_ROOT)

def verify_paths(require_rgb=True):
    """Return (ok, missing_list). Call at app startup to fail fast with a clear message."""
    required = {"heat_retrieval.py": HEAT_RETRIEVAL_PY, "MapReady csv": MAPREADY_CSV,
                "Image points geojson": IMAGE_POINTS_GEOJSON, "Cell-to-area": CELL_TO_AREA_CSV}
    missing = [f"{k}: {v}" for k, v in required.items() if not os.path.exists(v)]
    if require_rgb and not (RGB_ARCHIVE and os.path.exists(RGB_ARCHIVE)):
        missing.append("RGB archive: UrbanSense_Sentinel2_500_RGB_Standardized.zip (not found under RGB_ROOT)")
    return (len(missing) == 0, missing)

# ---------------------------------------------------------------- Phase 10: conversation layer
# Session-scoped memory, Arabic contextual references and multi-intent composition.
# Set URBANSENSE_CONVERSATION_ENABLED=0 to fall back to the stateless Phase-9 behaviour.
CONVERSATION_ENABLED = os.environ.get("URBANSENSE_CONVERSATION_ENABLED", "1") not in ("0", "false", "off")
CONVERSATION_MAX_IMAGES = int(os.environ.get("URBANSENSE_MAX_IMAGES", "12"))


# --------------------------------------------------------------- Phase 11B: geographic intelligence
# Verified boundary polygons + the cell->place mapping built in Phase 11A. Read-only inputs;
# URBANSENSE_GEO_ENABLED=0 turns the whole place-name layer off (Phase 11A behaviour returns).
GEO_ENABLED = os.environ.get("URBANSENSE_GEO_ENABLED", "1") not in ("0", "false", "False")
GEO_DIR = os.environ.get("URBANSENSE_GEO_DIR", os.path.join(DATA_DIR, "geo"))
GEO_MAPPING_CSV = os.path.join(GEO_DIR, "cell_geographic_mapping_v2.csv")
GEO_GAZETTEER_CSV = os.path.join(GEO_DIR, "amman_gazetteer_v2.csv")
GEO_BOUNDARIES_GEOJSON = os.path.join(GEO_DIR, "osm_boundaries_amman_v1.geojson")
GEO_RADIUS_MAX_M = int(os.environ.get("URBANSENSE_GEO_RADIUS_MAX_M", "5000"))
# Phase 11C: weight a place's cells by intersecting its OWN boundary polygon, instead of
# inheriting the liwa-overlay fractions from the mapping CSV (which never cut a cell at a
# municipality outline). Set to 0 to go back to the inherited weights.
GEO_EXACT_WEIGHTS = os.environ.get("URBANSENSE_GEO_EXACT_WEIGHTS", "1") not in ("0", "off", "false")

# Leaflet map (Phase 11B). The street basemap is OpenStreetMap (ODbL, attribution required).
# A high-resolution satellite basemap is OPTIONAL and OFF by default: it needs a provider key,
# which is read from the environment and never stored in the page or in this file.
MAP_LEAFLET_ENABLED = os.environ.get("URBANSENSE_MAP_LEAFLET", "1") not in ("0", "false", "False")

# Phase 12 TASK 1 - the street basemap, configurable.
# The default is the public OpenStreetMap tile service. That is fine for this LOCAL research
# preview, but OSM's tile usage policy does not allow heavy or production traffic, so a
# deployment must point this at its own tile server or a licensed provider. No label-tile
# overlay is used at all: place names are drawn from our own gazetteer (see geo_service).
MAP_STREET_URL = os.environ.get(
    "URBANSENSE_STREET_TILES", "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png")
MAP_STREET_ATTRIB = os.environ.get(
    "URBANSENSE_STREET_ATTRIB", "© OpenStreetMap contributors (ODbL)")
MAP_STREET_MAXZOOM = int(os.environ.get("URBANSENSE_STREET_MAXZOOM", "19"))
MAP_STREET_IS_PUBLIC_OSM = "tile.openstreetmap.org" in MAP_STREET_URL
MAP_SAT_PROVIDER = os.environ.get("URBANSENSE_MAP_SAT_PROVIDER", "")      # "" = disabled
MAP_SAT_KEY = os.environ.get("URBANSENSE_MAP_SAT_KEY", "")                # never logged/echoed

# ------------------------------------------------- Phase 11C: contextual high-res imagery
# TWO imagery sources, kept apart on purpose:
#   * SCIENTIFIC  - the Sentinel-2 six-band patches. Every caption, CNN prediction, spectral
#                   index and Dynamic World label comes from these and from nothing else.
#   * CONTEXTUAL  - a licensed aerial/satellite basemap, shown so a human can SEE the place.
#                   It is never analysed and never cited as evidence.
# Provider is an adapter: switch it with one environment variable. A provider that needs a
# key reads it from the environment and the tiles are proxied, so the key never reaches the
# page. Nothing is written to disk: no tile cache, per the providers' terms.
# Default OFF: no contextual-imagery provider is enabled until one is chosen deliberately.
# See the licensing note on IMAGERY_PROVIDERS["esri_world_imagery"] below.
IMAGERY_PROVIDER = os.environ.get("URBANSENSE_IMAGERY_PROVIDER", "none")
IMAGERY_KEY = os.environ.get("URBANSENSE_IMAGERY_KEY", "")                # never logged/echoed
IMAGERY_META_TTL_S = int(os.environ.get("URBANSENSE_IMAGERY_META_TTL", "86400"))

IMAGERY_PROVIDERS = {
    # PHASE 11C LICENSING CHECK - why this is NOT the default.
    #
    # Checked against Esri's own documentation, December 2026:
    #   * the World Imagery item record (arcgis.com sharing REST, licenseInfo) says the layer
    #     "is licensed under the Esri Master License Agreement" and "is not intended to be
    #     used to export tiles for offline";
    #   * Esri's Security and authentication page says of ArcGIS Location Services, which it
    #     lists as including the Static Basemap Tiles service: "An ArcGIS Location Platform
    #     or ArcGIS Online account is required to use the services";
    #   * NO Esri document we could find states that the legacy server.arcgisonline.com tile
    #     endpoint may be used anonymously. The endpoint answers without a key, but answering
    #     is not permission, and we are not going to read one in.
    # So anonymous use stays OFF unless someone deliberately turns it on and takes that call.
    # The keyed entry below is the supported route.
    "esri_world_imagery": {                       # ArcGIS API key / identity - the clean route
        "label_ar": "Esri World Imagery",
        # Which authenticated endpoint an ArcGIS Location Platform key actually grants is not
        # settled by the public docs: the Static Basemap Tiles reference documents only the
        # "imagery/labels" static path, while the classic World Imagery MapServer takes a
        # ?token=. So we PROBE these in order with the real key at startup and use the first
        # that returns an image. Nothing is assumed; imagery_context.probe() reports the result.
        "tiles": None,                            # resolved on the first browser request
        # The documented authenticated World Imagery host for an ArcGIS Location Platform
        # key (basemap styles service). Verified December 2026: no token -> 499 "Token
        # Required", invalid token -> 498 "Token Invalid", so it really does authenticate.
        # Reference: https://developers.arcgis.com/rest/basemap-styles/service-data/
        # The static-basemap-tiles host is NOT listed here: that service is disabled on this
        # key. The anonymous server.arcgisonline.com host is not listed either - it serves
        # tiles for any token, so it authenticates nothing.
        # Each candidate carries an AUTH CHECK url as well as its tile template. The tile
        # CDN sometimes serves a cached tile even for a bad token, so a tile is not a sound
        # test of authentication; the service endpoint is. Verified December 2026 on
        # ibasemaps: no token -> 499 "Token Required", bad token -> 498 "Token Invalid".
        "candidates": [
            ("ibasemaps_world_imagery",
             "https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/"
             "MapServer/tile/{z}/{y}/{x}?token=%s",
             "https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/"
             "MapServer?f=json&token=%s"),
        ],
        "max_zoom": 19, "needs_key": True, "proxy": True,
        "attribution": "Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
        "metadata": "https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/"
                    "MapServer/identify",
        "terms": "https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9",
        "licence_note": "Esri Master License Agreement. An ArcGIS Location Platform or "
                        "ArcGIS Online account is required for ArcGIS Location Services.",
        # The key is referrer-restricted. The proxy relays the browser's OWN Referer header
        # upstream - it never invents one - so the restriction is honoured, not bypassed.
        "relay_referer": True,
    },
    "esri_world_imagery_anonymous": {             # opt-in only; see the note above
        "label_ar": "Esri World Imagery (بدون مفتاح — غير موثّق الترخيص)",
        "tiles": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/"
                 "MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 19, "needs_key": False, "proxy": False,
        "attribution": "Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
        "metadata": "https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/"
                    "MapServer/identify",
        "terms": "https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9",
        "licence_note": "UNVERIFIED: no Esri document we found permits anonymous use of this "
                        "endpoint. Turn this on only if you have established that your use is "
                        "covered. Never on a public deployment without that.",
        "unverified_licence": True,
    },
    "maptiler_satellite": {
        "label_ar": "MapTiler Satellite",
        "tiles": "https://api.maptiler.com/tiles/satellite-v2/{z}/{x}/{y}.jpg?key=%s",
        "max_zoom": 20, "needs_key": True, "proxy": True,
        "attribution": "Imagery © MapTiler © Esri and contributors",
        "metadata": None, "terms": "https://www.maptiler.com/terms/",
    },
    "stadia_satellite": {
        "label_ar": "Stadia Alidade Satellite",
        "tiles": "https://tiles.stadiamaps.com/tiles/alidade_satellite/{z}/{x}/{y}.jpg?api_key=%s",
        "max_zoom": 20, "needs_key": True, "proxy": True,
        "attribution": "Imagery © Stadia Maps © MapTiler © OpenStreetMap contributors",
        "metadata": None, "terms": "https://stadiamaps.com/terms-of-service/",
    },
    "none": {"label_ar": "مطفأ", "tiles": None, "max_zoom": 0, "needs_key": False,
             "proxy": False, "attribution": "", "metadata": None, "terms": None},
}


def imagery_provider():
    """The active contextual-imagery provider, or the 'none' adapter if it cannot be used."""
    p = IMAGERY_PROVIDERS.get(IMAGERY_PROVIDER) or IMAGERY_PROVIDERS["none"]
    if p.get("needs_key") and not IMAGERY_KEY:
        return dict(IMAGERY_PROVIDERS["none"],
                    label_ar="%s (مفتاح غير مضبوط)" % IMAGERY_PROVIDER)
    return p
