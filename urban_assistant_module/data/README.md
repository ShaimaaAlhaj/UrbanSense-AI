# Data

Everything here is read-only for the site. `DATA_MANIFEST.json` holds the size and SHA-256 of each file, and `.venv\Scripts\python scripts\check_setup.py` compares them.

| Folder | What it is |
|---|---|
| `heat/` | 41,524 cells of 100 m: observed and predicted surface temperature, priority index, land shares. `heat_retrieval.py` reads them. |
| `geo/` | Boundaries of the verified places, the cell-to-place table and the list of place names |
| `imagery/` | Sentinel-2 pictures: 500 research cells (zip), 185 operational cells, 10 pilot cells |
| `large/` | Two rasters that are too big for normal Git. **Not in the repository.** |

The scenario engine keeps its own inputs in `heat_engine/`, because its code expects them there.

## The two large rasters

| File | Size | What stops without it |
|---|---|---|
| `Amman_Sentinel2_6Bands_2025_v2.tif` | 97 MB | Pictures of cells outside the 685 stored ones, and the image model for cells whose six bands are not stored |
| `DynamicWorld_Amman_CityWide.tif` | 514 MB | Land-cover description of any cell except the 10 pilot cells |

Without them the site starts normally and says that the picture or the description is not available. Temperatures, priority, rankings, comparisons, scenarios, drawings and the whole language part do not use them.

**To share them:** GitHub blocks files above 100 MiB in normal Git and warns above 50 MiB. Attach both files to a release of the private repository (a release file may be up to 2 GiB), or send them by a private Drive link.

**To install them:** put both files in `data/large/`, then run `.venv\Scripts\python scripts\check_setup.py`. If they are in another folder, set `URBANSENSE_LARGE_DATA_DIR` to it.

## Sources and attribution

| Data | Source | Note |
|---|---|---|
| Boundaries, place names, street map | © OpenStreetMap contributors | ODbL: attribution required, and a changed database must stay under the same licence |
| Pictures, six-band raster | Contains modified Copernicus Sentinel data 2025 | Free with this notice |
| Land-cover raster | Dynamic World V1, Google and World Resources Institute | CC BY 4.0 |
| Temperature, NDVI, NDBI, albedo | Landsat 8/9, U.S. Geological Survey | Public domain |
| Tree, bare and built shares | ESA WorldCover 2021, JRC GHSL | CC BY 4.0 |
| Roof share | Microsoft Global ML Building Footprints | CDLA Permissive 2.0, attribute Microsoft |
| 186 neighbourhood names in the place list | Greater Amman Municipality map service | **All rights reserved, no open licence.** Names only, no geometry |
| Population | WorldPop | CC BY 4.0 |

The details and access dates are in `geo/SOURCES.json` and `heat_engine/DATA_SOURCES.md`. The municipality's names are the main reason to keep the repository private: its written permission is needed before publishing them.
