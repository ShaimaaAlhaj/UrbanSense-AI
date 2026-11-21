# UrbanSense-AI | Amman Road Complaints Intelligence Report
## Exploratory Data Analysis & Empirical Infrastructure Audit (600 Records)

[![Dataset Scale: 600 Records](https://img.shields.io/badge/Audited%20Dataset-600%20Verified%20Complaints-blue.svg)](#)
[![Domain Purity: 100% Roads](https://img.shields.io/badge/Domain%20Purity-100%25%20Roads%20%26%20Traffic-brightgreen.svg)](#)
[![Verified Dates: 100% ISO](https://img.shields.io/badge/Dates-100%25%20Verified%20ISO-orange.svg)](#)
[![Municipal Resolution: 49.7%](https://img.shields.io/badge/Resolution%20Rate-49.7%25%20Addressed-purple.svg)](#)
[![QA Status: 8/8 Passed](https://img.shields.io/badge/QA%20Integrity-8%2F8%20Passed-success.svg)](#)

---

## 1. Executive Overview

This report provides an in-depth empirical and statistical evaluation of the **UrbanSense-AI Amman Road News Complaints Dataset**. The master dataset comprises **exactly 600 verified citizen complaints and investigative news articles** spanning 2008 to 2026, compiled exclusively from Jordan's foremost authoritative media broadcasters and digital portals.

Unlike informal social media sentiment, this dataset focuses strictly on **journalistically verified road infrastructure failures**, documenting precise geographical locations, contractor trenches, traffic signal malfunctions, stormwater inundations, and public transport obstructions, paired with Greater Amman Municipality (GAM) official actions and follow-ups.

```mermaid
flowchart LR
    A["600 Road News Complaints"] --> B["Data Extraction & Normalization"]
    B --> C["District & Geo-Tagging"]
    B --> D["ISO Date Verification"]
    B --> E["Resolution & Follow-up Tracking"]
    C --> F["NLP & Spatial Twin Analytics"]
    D --> F
    E --> F
```

---

## 2. Core Statistical Summary

| Key Metric | Value | Technical Context |
| :--- | :---: | :--- |
| **Total Verified Complaints** | **600** | Full compliance with deep NLP & machine learning modeling thresholds |
| **Domain Scope** | **100.0% Roads & Traffic** | Zero PR announcements, zero extraneous municipal or general news |
| **Date Integrity** | **100.0% ISO (`YYYY-MM-DD`)** | Strict chronological validation ranging from Sept 2008 to Nov 2026 |
| **Authoritative Agencies** | **9 Media Outlets** | Balanced coverage across national TV, daily press, and digital agencies |
| **Geographic Hotspots** | **83 Corridors & Districts** | Comprehensive coverage across all 22 Greater Amman Municipality districts |
| **Resolved Municipal Cases** | **298 (49.7%)** | Fully documented work-orders, hot-mix asphalt paving, and tenders |
| **Pending / Under Review** | **302 (50.3%)** | Active citizen complaints tracked for municipal remediation |

---

## 3. Visual Analytics & Empirical Findings

### 3.1. Road Issue Category Breakdown

Potholes and structural pavement degradation represent the single largest volume of civic grievances, followed closely by recurrent traffic bottlenecks and stormwater drainage failures during winter storms.

![Category Distribution](figures/category_distribution.png)

| Category (English) | Original Arabic Label | Frequency | Percentage | Primary Root Causes |
| :--- | :--- | :---: | :---: | :--- |
| **Potholes & Asphalt Paving** | شوارع وتعبيد وزفتة | **162** | 27.0% | Post-winter surface erosion, asphalt cracking, lack of hot-mix resurfacing |
| **Traffic Congestion & Detours** | أزمات سير وتحويلات مرورية | **153** | 25.5% | Signal desynchronization, bottleneck intersections, unplanned detours |
| **Stormwater Drainage & Catch Basins** | مناهل وشبكات تصريف | **106** | 17.7% | Clogged culverts, underpass water accumulation, street flooding during downpours |
| **Street Lighting & Sidewalks** | إنارة الشوارع وأرصفة المشاة | **74** | 12.3% | Outdated sodium luminaires, dark arterial roads, eroded pedestrian sidewalks |
| **Utility Excavations & Road Cuts** | حفريات وبنية تحتية | **40** | 6.7% | Water/telecom trenching left without backfilling or level asphalt patching |
| **Municipal Road Maintenance** | خدمات بلدية وبنية تحتية | **33** | 5.5% | Hazardous curbs, missing median barriers, fallen branches blocking roads |
| **BRT Corridors & Public Transit** | الباص السريع والنقل العام | **32** | 5.3% | Vehicle encroachment on designated BRT lanes, bus queue delays |

---

### 3.2. Authoritative News Agencies Representation

The dataset captures complaints from Jordan's most credible public broadcasting and investigative journalistic hotlines:

![Agency Distribution](figures/agency_distribution.png)

* **Al Wakeel News (187 reports / 31.2%):** Jordan's premier live morning radio and digital hotline (برنامج الوكيل), directly escalating citizen road issues to municipal engineers on-air.
* **Ammon News (57 reports / 9.5%):** Pioneer digital news wire with dedicated citizen complaints section (صوت المواطن).
* **Roya TV (56 reports / 9.3%):** Field investigative reporting on civic infrastructure (برنامج من هنا نبدأ).
* **Al Mamlaka TV (54 reports / 9.0%):** State public broadcaster providing field video audits of critical road detours and tunnel closures.
* **Saraya News (54 reports / 9.0%):** Extensive photojournalistic documentation of hazardous road potholes across East and West Amman.
* **Al Ghad Newspaper (53 reports / 8.8%):** Daily municipal investigative columns.
* **Khaberni News (52 reports / 8.7%):** Real-time alerts on road collapses, sinkholes, and weather-induced closures.
* **Petra News Agency (52 reports / 8.7%):** Official state wire documenting municipal paving tenders and maintenance completions.
* **Al Jazeera Net (34 reports / 5.7%):** Deep-dive environmental and urban infrastructure analyses of Amman.

---

### 3.3. Spatial Hotspot Analysis (Amman Districts & Corridors)

Filtering out generic municipal references reveals clear infrastructure vulnerability clusters across Amman's topography:

![District Distribution](figures/district_distribution.png)

1. **Sweileh (30 reports):** Major transit gateway connecting Amman to the northern governorates; suffers from heavy freight traffic, asphalt rutting, and drainage runoff.
2. **Downtown / Al-Balad (26 reports):** Historic commercial core; vulnerable to flash stormwater flooding and narrow street congestion.
3. **Airport Highway (24 reports):** Primary southern international artery; high-speed traffic demands continuous lighting, asphalt leveling, and bridge maintenance.
4. **Abdoun & Gardens Street (21 & 20 reports):** High-density commercial corridors with chronic peak-hour gridlocks and signal timing bottlenecks.
5. **Tla'a Al-Ali & Khalda (20 & 19 reports):** Densely populated western districts frequently subjected to utility trench excavations and sidewalk erosion.

---

### 3.4. Municipal Response & Resolution Dynamics

A defining strength of this dataset is the tracking of municipal intervention:

![Complaint Status](figures/complaint_status_resolution.png)

* **Documented Resolution Rate: 49.7% (298 complaints)**
  * Verified follow-ups confirm that GAM engineering crews deployed asphalt milling machines, cleared stormwater catch basins, reprogrammed adaptive signals, or repaved utility cuts.
* **Active / Pending Tracking: 50.3% (302 complaints)**
  * Serves as an empirical baseline for predictive urban twin modeling, pinpointing unresolved street segments.

---

### 3.5. Resolution Performance by Infrastructure Category

Analyzing resolution rates across individual categories highlights municipal responsiveness:

![Resolution by Category](figures/resolution_by_category.png)

* **High-Responsiveness Categories:**
  * *Street Lighting & Sidewalks:* **64.9% resolved** due to rapid municipal electrical maintenance teams.
  * *Utility Excavations & Road Cuts:* **52.5% resolved** following municipal enforcement orders on utility contractors.
  * *Potholes & Asphalt Paving:* **51.2% resolved** via annual seasonal paving tenders and mobile asphalt patch units.
* **Complex / Slower Remediations:**
  * *Traffic Congestion & Detours:* **43.8% resolved**, reflecting structural bottlenecks requiring capital interchange construction and BRT phase integration.

---

### 3.6. Chronological Trends & Event Triggers

![Timeline Trends](figures/timeline_trends.png)

* **Long-term Baseline (2008–2020):** Chronic baseline infrastructure challenges captured by pioneering digital outlets.
* **Modern Growth (2021–2026):** Exponential growth in documented complaints driven by digital hotline integration, BRT construction phases, and heightened municipal digital transparency.

---

## 4. Municipal Safety-Driven Priority Profiling (FHWA & GAM Standards)

To replace arbitrary weights with rigorous civil engineering criteria, complaint priority is evaluated using the **FHWA Roadway Safety & Maintenance Priority Guidelines** and the **Greater Amman Municipality (GAM) Maintenance Department Emergency Criteria**:

```mermaid
pie title Amman Road Complaints by Safety Priority Tier
    "Tier 2: High Disruption & Vehicle Damage" : 233
    "Tier 3: Medium Flow Degradation" : 225
    "Tier 4: Standard Cyclic Maintenance" : 82
    "Tier 1: Critical Life Safety Hazard" : 60
```

| Priority Tier | Safety Risk Level | Score | Count | Share (%) | Primary Municipal Criteria & Road Hazards |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Tier 1: Critical** | **1** | **1.00** | **60** | **10.0%** | **Immediate Life-Safety Hazard:** Underpass flooding/drowning, structural road collapse, open manholes, multi-leg intersection signal blackout. |
| **Tier 2: High** | **2** | **0.75** | **233** | **38.8%** | **Vehicle Damage & Severe Disruption:** Sharp deep potholes breaking vehicle rims/suspension, unpaved utility trench cuts, severe arterial gridlock. |
| **Tier 3: Medium** | **3** | **0.50** | **225** | **37.5%** | **Functional Degradation & Flow Impedance:** Surface asphalt wear, moderate potholes, non-compliant speed bumps, recurring peak queue delays. |
| **Tier 4: Standard** | **4** | **0.25** | **82** | **13.7%** | **Routine Scheduled Cyclic Maintenance:** Curb stones, sidewalk tiles, local residential lighting, median repainting without safety risks. |

---

## 5. NLP & Machine Learning Suitability

With **600 standardized, verified Arabic complaint texts** preprocessed into **37 analytical features**, this dataset is ideally configured for:
1. **Multi-Class Topic Classification:** Classifying citizen text into road categories using MARBERT, AraBERT, and CAMeL-BERT (`Category_ID`).
2. **Safety Priority Tier Prediction:** Training multi-class models to automatically triage incoming citizen reports into Tiers 1–4 (`Priority_Tier`).
3. **Spatial Named Entity Recognition (NER):** Extracting fine-grained spatial entities (districts, street names, intersections, tunnels, roundabouts).
4. **Resolution Forecasting:** Predicting likelihood and timeframe of municipal remediation based on severity and category.
5. **Digital Twin Hotspot Weighting:** Feeding geo-located complaint density into the UrbanSense-AI spatial heat/stress layer via `Latitude` and `Longitude`.

---

*Report generated automatically by `complaints_module/scripts/eda_news_complaints.py` - UrbanSense-AI Platform 2026.*
