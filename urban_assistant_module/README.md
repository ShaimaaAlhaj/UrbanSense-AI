# UrbanSense-AI: Amman Urban Assistant

A website and an Arabic assistant that answer questions about summer land surface temperature, heat priority, land cover and greening scenarios in Amman, with maps. This repository is the Phase 13 release, prepared so that the Arabic dialect model (MARBERTv2) can be developed and connected.

Everything runs on one computer. One Python server on `http://localhost:8715` serves the website, the assistant and the calculations.

- **Connecting the dialect model:** [nlp/MARBERTv2_INTEGRATION.md](nlp/MARBERTv2_INTEGRATION.md)
- **Using the site (Arabic):** [docs/USER_GUIDE_AR.md](docs/USER_GUIDE_AR.md)
- **Known limits:** [docs/LIMITATIONS.md](docs/LIMITATIONS.md)

## Setup

You need **Python 3.13** (3.12 also has all the packages; 3.11 and 3.14 do not), **Node.js 22 or newer**, and about 3 GB of free disk space. The server itself uses 0.6 to 0.7 GB of memory.

**Windows**

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File start_platform.ps1
```

**macOS or Linux** (written for this package, tried only in Git Bash on Windows). A Mac needs an Apple chip and macOS 15 or newer: some of the pinned packages have no version for older ones.

```sh
sh setup.sh
sh start_platform.sh
```

The site opens at **http://localhost:8715/platform/#assistant**. The first start calculates one table for the "why" questions, which takes a minute or two in the background. It is stored for later starts. The street map and one font come from the internet.

`.venv\Scripts\python scripts\check_setup.py` says at any time what is ready and what is missing. On macOS and Linux write `.venv/bin/python` wherever this repository says `.venv\Scripts\python`.

### Two large files are not in Git

`Amman_Sentinel2_6Bands_2025_v2.tif` (97 MB) and `DynamicWorld_Amman_CityWide.tif` (514 MB) are shared separately. Put them in `data/large/`. The site runs without them, but it cannot show pictures or land-cover descriptions for most cells. See [data/README.md](data/README.md).

## Esri (ArcGIS) imagery

Optional. Without a key the site shows the project's Sentinel-2 pictures.

1. Create your own API key in your ArcGIS Location Platform account. Give it the **basemaps** privilege only, restrict the referrer to `http://localhost:8715/`, and set an expiry date. Do not turn on billing.
2. Start the platform with the launcher. It asks for the key in a hidden prompt.
3. Paste the key and press Enter. Press Enter alone to continue without it.

The key goes only to the server process and disappears when the server stops. It is never written to a file, and a key placed in `.env` is ignored on purpose. The browser never receives it: the pictures pass through the server.

- Use port 8715, because the referrer restriction names it.
- Never send the key in a chat, an issue or a commit. If that happens, revoke it.
- Detailed imagery worked with a real key in Phase 12C. The proxy was changed in Phase 13 and has since been tested only against a stand-in, so check it once with your own key.

## Folders

| Folder | Content |
|---|---|
| `assistant/` | The server (`api.py`), the assistant (`backend/`), the map and dashboard page |
| `web_app/frontend/` | The React website |
| `web_app/backend/` | Optional sign-in service on port 8000. The site works without it |
| `heat_engine/` | The scenario engine, the trained XGBoost model and its inputs |
| `models/cnn/` | The trained land-cover image model |
| `data/` | Temperature and priority table, boundaries, satellite pictures |
| `traffic_model/` | Saved results of the traffic simulations |
| `nlp/` | Integration guide, contract, taxonomy, annotation guide, model service |
| `tests/` | Frozen question sets with their Phase 13 results, live and browser checks |

## Tests

```
.venv\Scripts\python scripts\run_tests.py quick
.venv\Scripts\python scripts\run_tests.py live
```

`quick` needs the server to be stopped. `live` starts its own server and compares every frozen question with the stored Phase 13 result. `engine` repeats the heat engine's own checks, including the reproduction of the published scenario results.

With the platform running, the browser checks drive a hidden Chrome window for about 6 minutes:

```
.venv\Scripts\python tests\browser\run_all.py
```

## Rules for changes

- **Do not change the science.** `heat_engine/`, `models/` and `data/` are exact copies of the research files. `check_setup.py` compares their SHA-256.
- **Keep `.gitattributes`.** Git must not convert line endings: the engine identifies its inputs by their exact bytes.
- **Do not edit the frozen questions** in `tests/evaluation`. They refuse to run when changed.
- **Never commit** keys, `.env`, model weights or the large rasters.

## Working with Git

Keep the repository **private**: part of the place list comes from a municipal service without an open licence.

| Branch | Use |
|---|---|
| `main` | The Phase 13 release. Protected: changes only through a pull request |
| `dialect-integration` | All work on MARBERTv2 |

```
git clone <private repository address>
cd <folder>
git switch dialect-integration
```

Merge into `main` after `quick` and `live` pass and the shadow log has been read. Share model weights through a release or a private model store, not through Git.

## What is not included

- **SUMO simulation scripts and network.** The site only reads the saved results. The scripts hold paths of other computers and stay with the traffic team.
- **Training notebooks, raw data and the dialect corpus.** They are not needed to run or test the site.
- **The scripts and reports that built the heat engine's inputs.** `heat_engine/DATA_SOURCES.md` names them. They stay in the original heat project.
- **Docker files of the earlier version.** They did not include the assistant and held a fixed signing key.
