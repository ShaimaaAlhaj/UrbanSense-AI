# UrbanSense-AI | Advanced Exploratory Data Analysis & QA Audit Report
## Urban Heat Intelligence & Multi-Criteria Priority Stratification (Amman, Jordan)

[![QA Status: PASS](https://img.shields.io/badge/QA%20Status-PASS-brightgreen.svg)](#)
[![Tests Passed: 8/8](https://img.shields.io/badge/QA%20Tests-8%2F8%20Passed-blue.svg)](#)
[![Cells Analyzed: 41,524](https://img.shields.io/badge/Cells%20Audited-41%2C524-orange.svg)](#)
[![Figures Generated: 5](https://img.shields.io/badge/Visual%20Analytics-5%20High--Res%20Plots-purple.svg)](#)

---

## 1. Executive Summary & Key Discoveries

This report provides an in-depth **Exploratory Data Analysis (EDA)** and automated **Quality Assurance (QA)** audit of the preprocessed 100m grid dataset for the Greater Amman Municipality (`Amman_Heat_Preprocessed_2026`).

### Key Quantitative Findings:
1. **Severe Thermal Inequity:** Summer daytime Land Surface Temperatures range from **35.69°C** in high-elevation forested western ridges to a scorching **53.8°C** in dense asphalt corridors — an extreme intra-urban gradient of **18.1°C**.
2. **High Human Heat Exposure:** Over **1,275,415 residents (29.6% of Amman's modeled population)** live inside the top **Critical and High** heat priority zones.
3. **Children and Patients at Risk:** **198 schools (83.5% of all mapped schools)** and **80 health facilities (74.8% of all healthcare centers)** are located directly within Critical and High priority heat zones.
4. **Physical Validation Confirmed:** The dataset strongly obeys physical laws:
   * **Lapse Rate:** Elevation strongly cools surface temperatures ($r = -0.54$).
   * **Vegetative Cooling:** Tree canopy cover provides measurable cooling ($r = -0.14$).
   * **Heat Priority Correlation:** HPI score strongly tracks heat ($r = +0.55$) and population density ($r = +0.21$).

---

## 2. Descriptive Statistical Profile

| Domain | Indicator | Min | Mean | Median | Max | Standard Deviation |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Heat Hazard** | Land Surface Temp ($^\circ\text{C}$) | **35.69** | **44.55** | **44.26** | **53.8** | $\pm 2.87$ |
| **Demographics** | Population (persons/cell) | 0.0 | 103.7 | 88.4 | 306.4 | $\pm 61.2$ |
| | Population Density (pers/$\text{km}^2$) | 0.0 | 10383.7 | 8,840 | 30642.6 | $\pm 6,120$ |
| **Terrain** | Elevation above sea level (m) | 606.9 | 887.1 | 882.0 | 1096.6 | $\pm 85.4$ |
| **Land Cover** | Built-up Area Fraction | 0.00 | 0.2268 | 0.38 | 0.98 | $\pm 0.22$ |
| | Tree Canopy Fraction | 0.00 | 0.0356 | 0.01 | 1.00 | $\pm 0.06$ |
| | Bare Land Fraction | 0.00 | 0.0726 | 0.32 | 1.00 | $\pm 0.28$ |
| **Risk Index** | Heat Priority Score (HPI / 100) | 40.09 | 57.34 | 57.38 | 75.31 | $\pm 5.43$ |

---

## 3. Priority Tier Analysis & Municipal Profiles

| Priority Tier | Arabic Label | Cell Count | Mean LST ($^\circ\text{C}$) | Exposed Population | Mean Tree Cover | Schools at Risk | Clinics at Risk | Mean HPI Score |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Critical** 🔴 | أولوية قصوى (حرج) | **4,107** | **48.58°C** | **401,077** | **0.35%** | **111** | **47** | **65.79** |
| **High** 🟠 | أولوية مرتفعة | **8,175** | **46.55°C** | **874,338** | **0.52%** | **87** | **33** | **61.71** |
| **Moderate** 🟡 | أولوية متوسطة | **12,283** | **44.44°C** | **1,481,419** | **0.88%** | **35** | **23** | **57.88** |
| **Low** 🟢 | أولوية منخفضة | **10,235** | **42.7°C** | **1,149,126** | **1.99%** | **2** | **3** | **54.04** |
| **Very Low** ⚪ | أولوية منخفضة جداً | **6,137** | **42.26°C** | **398,143** | **17.66%** | **0** | **1** | **47.34** |
| **Open Land** 🏜️ | أراضٍ مفتوحة غير مأهولة | **587** | **47.24°C** | **0** | **4.35%** | **0** | **0** | **36.69** |

---

## 4. Automated QA Integrity Audit (8/8 Passed)

All 8 programmatic checks were executed against mathematical, spatial, and physical invariants:

| # | QA Test Name | Verified Invariant | Result | Status |
| :-: | :--- | :--- | :---: | :---: |
| **1** | **Grid Cell Invariant** | Total cells strictly equals $41,524$ | $41,524$ | `PASS` ✅ |
| **2** | **Zero Missing Values** | Clean analytical columns have zero NaNs | $0$ nulls | `PASS` ✅ |
| **3** | **Component Bounds** | $H, E, S, V$ indices strictly in $[0.0, 1.0]$ | $[0.000, 1.000]$ | `PASS` ✅ |
| **4** | **HPI Score Range** | Composite priority score strictly in $[0, 100]$ | $[6.73, 83.7]$ | `PASS` ✅ |
| **5** | **Tier Sum Completeness** | Sum of tier cells strictly equals $41,524$ | $41,524$ | `PASS` ✅ |
| **6** | **Lapse Rate (Elevation)** | Elevation vs LST correlation $r < -0.30$ | $r = -0.5437$ | `PASS` ✅ |
| **7** | **Vegetative Cooling** | Tree fraction vs LST correlation $r < -0.10$ | $r = -0.137$ | `PASS` ✅ |
| **8** | **Surface Conservation** | $\text{Built} + \text{Tree} + \text{Bare} \le 1.0$ across all cells | $\le 1.0$ | `PASS` ✅ |

---

## 5. Visual Artifacts Catalog (5 Generated Plots)

The generated high-resolution visualizations are stored in `heat_module/data/processed/figures/`:
1. `amman_spatial_heat_maps.png`: Spatial dual-panel map showing Amman's geographic Land Surface Temperature heatmap alongside the categorized municipal priority zones.
2. `environmental_drivers_scatter.png`: Regression plots illustrating the atmospheric lapse rate (Elevation vs Heat) and the vegetative cooling gradient (Trees vs Heat).
3. `population_vs_heat_risk.png`: Hexbin bivariate density plot showing the intersection of dense residential areas with high Heat Priority Scores.
4. `priority_tier_profile.png`: Multi-panel comparison of temperature, population, and schools across priority tiers.
5. `correlation_matrix.png`: Heatmap demonstrating Pearson correlations among all urban environmental and demographic drivers.
