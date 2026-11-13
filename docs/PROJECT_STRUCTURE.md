# Project Structure

This document describes how the UrbanSense-AI repository is organized. UrbanSense-AI is an AI-powered urban digital twin and decision-support platform for Amman, Jordan, built around two AI modules (Urban Heat Intelligence and Citizen Complaints Intelligence) that will be integrated into a web-based interactive dashboard.

The structure is kept simple on purpose: five main folders, with subfolders added only when real files need them. Empty folders contain a `.gitkeep` file so Git can track them. Delete it once the folder holds real content.

## Overview

```
UrbanSense-AI/
├── heat_module/         Urban Heat Intelligence module
├── complaints_module/   Citizen Complaints Intelligence module
├── frontend/            Web dashboard (user interface)
├── backend/             API and server-side logic
├── docs/                Project documentation
├── .gitignore
└── README.md
```

## heat_module/

Urban Heat Intelligence: GIS-based urban heat analysis, XGBoost land surface temperature (LST) prediction, population exposure, schools, healthcare facilities, road networks, and heat intervention prioritization. Holds this module's data, scripts, notebooks, models and outputs.

## complaints_module/

Citizen Complaints Intelligence: Arabic NLP analysis of citizen complaints, including classification, geographic insights and urban issue detection. Holds this module's data, scripts, notebooks, models and outputs.

## frontend/

The web-based interactive urban dashboard that brings both modules together (pages, map views, charts and styling).

## backend/

The API and server-side logic that serve the results of both modules to the dashboard.

## docs/

Project documentation, including this file, the system architecture, methodology and data descriptions.

## Notes

- Large datasets, rasters and trained model files may be too big for Git (GitHub rejects files over 100 MB). Consider Git LFS or external storage, and note where they are kept in `docs/`.
- Do not commit secrets such as API keys; keep them in local files listed in `.gitignore`.
