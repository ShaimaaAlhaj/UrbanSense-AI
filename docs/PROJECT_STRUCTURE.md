# Project Structure

This document describes how the UrbanSense-AI repository is organized. UrbanSense-AI is an AI-powered urban digital twin and decision-support platform for Amman, Jordan, built around two AI modules (Urban Heat Intelligence and Citizen Complaints Intelligence) that will be integrated into a web-based interactive dashboard.

Empty folders contain a `.gitkeep` file so Git can track them. These files can be deleted once a folder holds real content.

## Overview

```
UrbanSense-AI/
├── frontend/        Web dashboard (user interface)
├── backend/         API and server-side logic
├── heat_module/     Urban Heat Intelligence module
├── nlp_module/      Citizen Complaints Intelligence module
├── shared/          Code reused by both modules
├── docs/            Project documentation
├── tests/           Project-wide and integration tests
├── config/          Configuration files
└── .github/         GitHub automation (CI workflows)
```

## frontend/

The interactive urban dashboard that brings both modules together.

| Folder | Purpose |
|---|---|
| `public/` | Static assets served as-is (icons, images, index page) |
| `src/components/` | Reusable UI components (charts, panels, filters, cards) |
| `src/pages/` | Full dashboard views (e.g. heat overview, complaints overview) |
| `src/maps/` | Map layers and map logic (heat layers, facility layers, complaint locations) |
| `src/services/` | Functions that call the backend API |
| `src/styles/` | Stylesheets and theme settings |

## backend/

The server that exposes module results to the dashboard.

| Folder | Purpose |
|---|---|
| `api/` | API routes / endpoints |
| `services/` | Business logic connecting the API to the heat and NLP modules |
| `database/` | Database schemas, models, connection and migration scripts |
| `tests/` | Backend unit and API tests |

## heat_module/

Urban Heat Intelligence: GIS-based heat analysis, XGBoost land surface temperature (LST) prediction, population exposure, access to schools, healthcare facilities and road networks, and heat intervention prioritization.

| Folder | Purpose |
|---|---|
| `data/study_area/` | Study area boundaries and administrative units for Amman |
| `data/population/` | Population layers used for exposure analysis |
| `data/facilities/schools/` | School locations |
| `data/facilities/healthcare/` | Healthcare facility locations |
| `data/road_network/` | Road network data |
| `data/heat_analysis/` | Inputs for heat analysis (e.g. LST and predictor layers) |
| `data/baseline/` | Baseline conditions used for comparing scenarios |
| `models/` | Trained models (e.g. XGBoost) and model metadata |
| `scripts/` | Python scripts for processing, training, prediction and analysis |
| `notebooks/` | Jupyter / Colab notebooks for exploration and experiments |
| `scenarios/` | Heat intervention scenario definitions and settings |
| `outputs/` | Generated results: maps, tables, figures, priority rankings |

## nlp_module/

Citizen Complaints Intelligence: Arabic NLP analysis of citizen complaints, including classification, geographic insights and urban issue detection.

| Folder | Purpose |
|---|---|
| `data/raw/` | Original complaint data as received (not edited) |
| `data/processed/` | Cleaned, normalized and labelled data |
| `models/` | Trained NLP models, tokenizers and model metadata |
| `scripts/` | Python scripts for preprocessing, training and inference |
| `notebooks/` | Notebooks for exploration and experiments |
| `outputs/` | Generated results: classifications, issue summaries, figures |

## shared/

Code used by more than one module, to avoid duplication.

| Folder | Purpose |
|---|---|
| `geospatial/` | Common GIS helpers (projections, spatial joins, reading/writing layers) |
| `utilities/` | General helpers (logging, file paths, config loading) |

## docs/

| Folder | Purpose |
|---|---|
| `architecture/` | System architecture and how the components connect |
| `methodology/` | Methods for the heat and NLP analyses |
| `data_documentation/` | Data sources, descriptions, licences and processing notes |

## tests/

Project-wide and integration tests that span more than one component. Backend-specific tests live in `backend/tests/`.

## config/

Configuration files (e.g. paths, model parameters, environment settings). Secrets such as API keys should not be committed; keep them in local environment files listed in `.gitignore`.

## .github/workflows/

GitHub Actions workflows for automated checks (e.g. tests and linting) to be added later.

## Notes on data

- Large datasets, rasters and trained model files may be too big for Git. Consider Git LFS or external storage, and document where they are kept in `docs/data_documentation/`.
- Keep raw data unchanged; write cleaned versions to processed/output folders.
