# UrbanSense-AI | Heat Intelligence Module
## Preprocessed & Urban Heat Priority Dataset (Amman, Jordan)

[![Status: Production Ready](https://img.shields.io/badge/Status-Production%20Ready-brightgreen.svg)](#)
[![CRS: EPSG-32636](https://img.shields.io/badge/CRS-EPSG%3A32636%20(UTM%2036N)-blue.svg)](#)
[![Resolution: 100m Grid](https://img.shields.io/badge/Resolution-100m%20x%20100m%20(1%20ha)-orange.svg)](#)
[![Cells: 41,524](https://img.shields.io/badge/Coverage-41%2C524%20Cells%20(~420%20km²)-purple.svg)](#)

---

## 1. Executive Overview

This directory contains the **curated, cleaned, and prioritized urban heat dataset** for the Greater Amman Municipality (GAM) urban core. 

While the raw data archive contained 41,524 disconnected grid observations across 47 disparate satellite and demographic columns, **this preprocessing pipeline bridges the gap between raw spatial tables and actionable decision-making**. It resolves data quality anomalies, balances multi-source sensor overlaps, and implements a mathematically grounded **Heat Priority Index (HPI)** that ranks every 100m tile in Amman based on urgent cooling and intervention needs.

---

## 2. Spatial Grid Architecture

The spatial framework models Amman as a high-resolution, discrete regular grid:
* **Cell Geometry:** $100\text{ m} \times 100\text{ m}$ uniform square polygons ($1\text{ hectare} = 10,000\text{ m}^2$ per cell).
* **Total Volume:** **41,524 analysis cells** covering the operational urban core (`Urban_GAM_SMOD_2020`, approximately $419.77\text{ km}^2$).
* **Spatial Reference System:** Projected in **EPSG:32636** (WGS 84 / UTM Zone 36N) with centroid WGS84 geographic coordinates (`latitude`, `longitude`) computed for real-time web map rendering.
* **Granularity:** Each individual row encapsulates the complete multi-criteria profile of a physical 1-hectare neighborhood block in Amman.

```
       100m
   ┌──────────┐
   │          │  Area = 10,000 m² (1 Hectare)
100m│  Cell i  │  Contains: LST, Population, Buildings,
   │          │            Trees, Schools, Clinics, Roads
   └──────────┘
Total Grid = 41,524 cells covering ~420 km² across Amman
```

---

## 3. Data Cleaning & Anomaly Resolution

The preprocessing pipeline systematically audited and resolved two primary data quality challenges present in the raw data:

### A. The 585 `NO_DATA` Population Cells
* **The Challenge:** WorldPop R2025A returned missing (`NaN`) values for 585 grid cells (1.4% of Amman). Arbitrarily filling them with 0 would lead to misinterpretation, while leaving them null breaks downstream numerical pipelines and web UI filters.
* **Spatial Audit & Findings:** Geospatial cross-examination revealed that **100% of these 585 cells have zero built-up surface** (`built_up_fraction = 0.0`), **zero schools**, and **zero healthcare facilities**. Geographically, they represent:
  1. *Wadis and steep valleys:* Between Tabarbour, Tariq, and Yajouz (`block_2km: 387_1772`, 91 cells, slopes up to $25^\circ$).
  2. *Desert fringes:* Eastern desert borders towards Madhouna, Sahab, and Muwaqqar (`blocks 394_1771 & 394_1772`, 89 cells).
  3. *Protected/Forested lands:* High-elevation ridges in Dabouq, Al-Hummar, and Marj Al-Hamam valleys (`blocks 385_1768 & 382_1772`, 65 cells).
  4. *Airport corridor:* Southern fringes towards Al-Jizah (`block 387_1763`, 26 cells).
* **Applied Resolution:**
  * Imputed numerical population and density safely as `0.0`.
  * Added binary boolean mask `is_residential_populated = False`.
  * Assigned explicit semantic label: `settlement_category = "Uninhabited_Open_Land"`.

### B. Proportional Normalization of Overlapping Land Surfaces
* **The Challenge:** In 109 cells, the sum of `built_up_fraction` (GHSL 2018), `tree_fraction` (ESA WorldCover 2021), and `bare_fraction` (ESA WorldCover 2021) slightly exceeded 1.0 (e.g., 1.01 to 1.04) due to varying satellite sensor resolutions and temporal baselines.
* **Applied Resolution:** Proportional scaling constraint applied across the 109 cells:
  $$f_{\text{norm}, k} = \frac{f_k}{\sum_{j} f_j} \quad \text{for } \sum_{j} f_j > 1.0$$
  Ensuring land cover fractions strictly adhere to the physical boundary $\le 1.0$.

---

## 4. Multi-Criteria Heat Priority Index (HPI)

The **Heat Priority Index (HPI)** ranks every cell in Amman on a scale of **0 to 100**, identifying where municipal cooling interventions (tree planting, cool roofs, shaded bus corridors) will save the most lives and produce the greatest thermal relief.

It implements the internationally recognized **IPCC Urban Climate Risk Framework**:
$$\text{Risk} = \text{Hazard} \times \text{Exposure} \times \text{Vulnerability}$$

```mermaid
flowchart TD
    subgraph Pillars ["The 4 Pillars of Urban Heat Risk"]
        H["1. Heat Hazard (H)<br/>LST Min-Max Scaling<br/><b>Weight: 35%</b>"]
        E["2. Human Exposure (E)<br/>Log10 Pop Density<br/><b>Weight: 30%</b>"]
        S["3. Sensitive Facilities (S)<br/>Schools & Clinics<br/><b>Weight: 20%</b>"]
        V["4. Adaptive Capacity Deficit (V)<br/>Lack of Tree Canopy (1 - Tree)<br/><b>Weight: 15%</b>"]
    end

    H & E & S & V --> HPI["Composite Heat Priority Score (HPI)<br/>Score = 100 x (0.35*H + 0.30*E + 0.20*S + 0.15*V)"]
    HPI --> Tiers["Spatial Stratification (Tiers)<br/>Critical | High | Moderate | Low | Very Low | Open Land"]
```

### Mathematical Formulation of Components

#### 1. Hazard Component ($H$ — Weight: 35%)
Normalized Land Surface Temperature (LST) derived from Landsat 8/9 summer medians (2021–2025):
$$H = \frac{\text{LST} - \text{LST}_{\min}}{\text{LST}_{\max} - \text{LST}_{\min}} = \frac{\text{LST} - 35.69}{53.80 - 35.69} \in [0, 1]$$

#### 2. Human Exposure Component ($E$ — Weight: 30%)
Because urban population density is heavily right-skewed, a decadic logarithmic transformation is applied to prevent dense urban cores (e.g., Downtown, Al-Weibdeh, Camp areas) from dominating while preserving relative exposure across neighborhoods:
$$E = \frac{\log_{10}(1 + \text{PopDensity})}{\log_{10}(1 + \text{PopDensity}_{\max})} \in [0, 1]$$
*(Cells with zero population yield $E = 0$).*

#### 3. Facility Sensitivity Component ($S$ — Weight: 20%)
Children and medical patients are disproportionately vulnerable to heat exhaustion and urban thermal stress. This pillar aggregates OpenStreetMap-verified education and healthcare facilities:
$$S_{\text{raw}} = 0.5 \cdot \text{Schools} + 0.5 \cdot \text{HealthFacilities}$$
$$S = \frac{S_{\text{raw}}}{S_{\text{raw},\max}} \in [0, 1]$$

#### 4. Adaptive Capacity Deficit ($V$ — Weight: 15%)
Quantifies the absence of natural vegetative shade and evapotranspirative cooling. Treeless asphalt canyons receive maximum vulnerability, while lush areas receive near-zero penalty:
$$V = 1.0 - \text{TreeFraction}_{\text{normalized}} \in [0, 1]$$

### The Master Composite Equation
$$\text{HPI} = 100 \times \Big( 0.35 \cdot H + 0.30 \cdot E + 0.20 \cdot S + 0.15 \cdot V \Big)$$

---

## 5. Priority Tier Stratification

To translate continuous scores into clear municipal action tiers, populated cells were stratified using empirical **percentile cutoffs** ($P_{15}, P_{40}, P_{70}, P_{90}$):

| Priority Tier | Score Range | Arabic Label | Cell Count | Share | Municipal Intervention Policy |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **Critical** 🔴 | $\ge 63.76$ | أولوية قصوى (حرج) | **4,107** | Top 10% | **Immediate Emergency Action:** Rapid urban afforestation, reflective cool pavements, shade structures around schools. |
| **High** 🟠 | $60.00 - 63.75$ | أولوية مرتفعة | **8,175** | Next 20% | **Short-term Capital Projects:** Street tree canopies, green roofs, pedestrian thermal corridors. |
| **Moderate** 🟡 | $55.87 - 59.99$ | أولوية متوسطة | **12,283** | 30% | **Zoning & Urban Policy:** Mandatory green space ratios, building insulation standards. |
| **Low** 🟢 | $51.92 - 55.86$ | أولوية منخفضة | **10,235** | 25% | **Monitoring & Maintenance:** Preservation of existing green cover, standard municipal upkeep. |
| **Very Low** ⚪ | $< 51.92$ | أولوية منخفضة جداً | **6,137** | 15% | Naturally cooler high-elevation zones and well-vegetated suburbs. |
| **Open Land** 🏜️ | Varies | أراضٍ مفتوحة غير مأهولة | **587** | 1.4% | Uninhabited valleys and desert buffers; opportunities for large-scale urban forest belts. |

---

## 6. Real-World Case Comparisons

The table below demonstrates how the multi-criteria index differentiates real 1-hectare tiles in Amman:

| Metric | Cell `295132` (Critical 🔴) | Cell `295129` (Low 🟢) | Practical Interpretation |
| :--- | :---: | :---: | :--- |
| **Observed LST** | **$50.45^\circ\text{C}$** | **$45.92^\circ\text{C}$** | Cell `295132` is $+4.53^\circ\text{C}$ hotter due to dense asphalt. |
| **Tree Canopy** | **$0.0\%$** (Zero Trees) | **$1.9\%$** | Complete lack of shade in Cell `295132`. |
| **Built-up Surface**| **$41.2\%$** | **$35.8\%$** | High thermal mass of concrete buildings. |
| **Hazard Score ($H$)** | **$0.81$** | **$0.56$** | Severe heat hazard vs moderate heat hazard. |
| **Composite HPI** | **$66.36 / 100$** | **$55.12 / 100$** | $+11.24$ points higher overall risk. |
| **Action Tier** | **Critical (أولوية قصوى)** | **Low (أولوية منخفضة)** | Prioritizes interventions precisely where suffering is concentrated. |

---

## 7. Output Datasets & Deliverables

All generated outputs are hosted within this folder:

```
heat_module/data/processed/
├── Amman_Heat_Priority_Summary.csv       (7.42 MB - Lightweight Dashboard Payload)
├── Amman_Heat_Preprocessed_2026.parquet   (11.33 MB - High-speed compressed DB format)
├── Amman_Heat_Preprocessed_2026.csv       (26.09 MB - Full master table with all 54 columns)
├── preprocessing_report.json             (Machine-readable QA and validation metadata)
└── README.md                             (This comprehensive technical documentation)
```

### Schema of `Amman_Heat_Priority_Summary.csv` (Web Dashboard Ready)

| Field Name | Type | Description |
| :--- | :---: | :--- |
| `cell_id` | `int` | Unique deterministic identifier for each 100m grid cell. |
| `latitude`, `longitude` | `float` | WGS84 coordinates for spatial mapping and pins. |
| `x_utm`, `y_utm` | `float` | Metric coordinates (EPSG:32636) for GIS distance queries. |
| `lst_c` | `float` | Baseline Land Surface Temperature ($^\circ\text{C}$). |
| `elevation_m` | `float` | Elevation above sea level (meters). |
| `population_count_clean` | `float` | Imputed, validated population count per cell. |
| `population_density_clean`| `float` | Population density (inhabitants per $\text{km}^2$). |
| `tree_fraction_normalized`| `float` | Proportional tree canopy coverage fraction ($0.0 - 1.0$). |
| `built_up_fraction_normalized`| `float` | Proportional built-up surface coverage fraction ($0.0 - 1.0$). |
| `osm_school_records_count_2026` | `int` | Count of OpenStreetMap school records. |
| `osm_health_facility_records_count_2026` | `int` | Count of OpenStreetMap hospital/clinic records. |
| `hazard_score` | `float` | Normalized heat hazard component ($0.0 - 1.0$). |
| `exposure_score` | `float` | Log-transformed population exposure component ($0.0 - 1.0$). |
| `sensitivity_score` | `float` | Vulnerable facility sensitivity component ($0.0 - 1.0$). |
| `tree_deficit_score` | `float` | Lack of adaptive tree canopy ($0.0 - 1.0$). |
| `heat_priority_score` | `float` | **Master composite HPI score ($0.0 - 100.0$).** |
| `priority_tier` | `string` | English tier: `Critical`, `High`, `Moderate`, `Low`, `Very_Low`, `Uninhabited_Open_Land`. |
| `priority_tier_ar` | `string` | **Arabic display label for dashboard UI cards.** |
| `settlement_category` | `string` | `Inhabited_Residential` vs `Uninhabited_Open_Land`. |

---

## 8. Pipeline Execution

The reproducible preprocessing pipeline can be re-run at any time using:

```bash
python heat_module/scripts/preprocess_heat_data.py
```

*Execution runtime is under 10 seconds for all 41,524 cells across parquet serialization, summary export, and QA auditing.*

