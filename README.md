# UrbanSense-AI
### An AI-Powered Urban Digital Twin Platform for the Metropolitan Municipality of Amman

<p align="center">
  <a href="#"><img src="https://img.shields.io/badge/Platform-Production%20Ready-059669?style=flat-square&logo=opsgenie&logoColor=white" alt="Platform Status"></a>
  <a href="#"><img src="https://img.shields.io/badge/Domain-Urban%20Digital%20Twin-2563EB?style=flat-square&logo=google-maps&logoColor=white" alt="Domain"></a>
  <a href="#"><img src="https://img.shields.io/badge/Microclimate-Landsat%208%20%7C%20Sentinel--2-D97706?style=flat-square" alt="Satellite"></a>
  <a href="#"><img src="https://img.shields.io/badge/NLP%20Engine-Pure%20Arabic%20Vector%20Space-7C3AED?style=flat-square" alt="NLP Engine"></a>
  <a href="#"><img src="https://img.shields.io/badge/Spatial%20Grid-100m%20Resolution-0D9488?style=flat-square" alt="Spatial Grid"></a>
  <a href="#"><img src="https://img.shields.io/badge/License-MIT-475569?style=flat-square" alt="License"></a>
</p>

---

## Executive Overview

**UrbanSense-AI** is a multi-layered **Urban Digital Twin Platform** engineered specifically for the topography, microclimate, and civic dynamics of **Amman, Jordan**. 

Traditional municipal management often operates in disconnected silos: physical satellite telemetry is rarely linked to street-level infrastructure, while citizen complaints frequently lack spatial and environmental context. **UrbanSense-AI unifies these dimensions** into an integrated spatial intelligence system through two core modules:

1. **Environmental Physics & Microclimate Modeling (`heat_module`):** High-resolution physical modeling combining satellite remote sensing (Landsat 8 TIRS, Sentinel-2), WorldPop residential density grids, and vulnerable social infrastructure (schools and healthcare facilities).
2. **Civic Voice & Infrastructure Intelligence (`complaints_module`):** A pure academic Arabic Natural Language Processing (NLP) framework founded on the "Citizen-as-a-Sensor" paradigm, transforming unstructured citizen and media reports into geocoded, categorized, and prioritized municipal action items.

```mermaid
flowchart TB
    subgraph DataLayer ["Dual-Stream Multi-Source Ingestion"]
        Sat["Satellite Remote Sensing<br/>(Landsat 8 LST & Sentinel-2 Land Cover)"]
        Pop["Demographic Grids<br/>(WorldPop 2025 Residential Density)"]
        Infra["Social Infrastructure<br/>(OpenStreetMap Schools & Hospitals)"]
        Civic["Civic & Investigative Media<br/>(Authentic Arabic Civic Incident Reports)"]
    end

    subgraph IntelligenceLayer ["Core Analytical & AI Engines"]
        direction TB
        HeatEngine["Urban Heat Island & Microclimate Engine<br/>• Multi-Criteria Heat Priority Index (HPI)<br/>• Physical Environmental Drivers (LST, Albedo, Canopy)<br/>• Planned: Multi-Modal Vision-Language Image Captioning"]
        NLPEngine["Civic NLP & Spatial Intelligence Engine<br/>• Arabic Text Normalization & Dual-Vector Space IR<br/>• Semantic Category Centroid Classification<br/>• FHWA & GAM Safety-Driven Risk Triage"]
    end

    subgraph ConvergenceLayer ["The Amman Urban Digital Twin"]
        Twin["Unified Spatial Intelligence & Decision Platform<br/>• Dynamic Heat & Infrastructure Risk Overlay<br/>• Priority Work-Order Scheduling<br/>• Targeted Climate Resilience Interventions"]
    end

    Sat --> HeatEngine
    Pop --> HeatEngine
    Infra --> HeatEngine
    Civic --> NLPEngine

    HeatEngine --> ConvergenceLayer
    NLPEngine --> ConvergenceLayer
```

---

## System Architecture

The platform architecture is designed with modular microservices for scalability, academic rigor, and real-world deployment across municipal operations:

```mermaid
graph LR
    subgraph Client ["Client & Visualization Layer"]
        UI["Interactive 3D Geospatial Engine"]
        Dash["Municipal Operations Dashboard"]
        Thermal["Thermal Microclimate Layer"]
        CivicMap["Incident Clusters & Hotspots"]
    end

    subgraph Core ["High-Performance Core"]
        API["FastAPI Python Microservices"]
        Spatial["GeoJSON / Vector Tile Streamer"]
        Engines["Inference Engines (XGBoost & NLP)"]
    end

    subgraph Persistence ["Persistence & Analytics Store"]
        Parquet["Compressed Columnar Parquet Store"]
        PostGIS["PostGIS Spatial Database"]
        Models["Trained Weights & Gazetteers"]
    end

    Client <--> Core
    Core <--> Persistence
```

---

## Module 1: Urban Heat Island & Microclimate Risk Modeling (`heat_module`)

Urban heat in Amman is characterized by severe spatial heterogeneity driven by dramatic elevation changes ($650\text{m}$ to $1,050\text{m}$), dense limestone and concrete masonry, and sparse vegetative canopy. The `heat_module` provides an empirical, high-resolution ($100\text{m} \times 100\text{m}$ grid) diagnostic of thermal vulnerability across all **41,524 grid cells** of the metropolitan area.

### 1. Scientific Methodology & The Heat Priority Index (HPI)

Rather than evaluating surface temperature in isolation, the platform calculates a composite **Heat Priority Index (HPI)** grounded in the international disaster risk framework:

$$\text{HPI} = w_h \cdot \mathcal{H} + w_e \cdot \mathcal{E} + w_s \cdot \mathcal{S} + w_v \cdot \mathcal{V}$$

* **$\mathcal{H}$ (Hazard Component):** Land Surface Temperature (LST in $^\circ\text{C}$) derived from Landsat 8 TIRS thermal band, capturing direct thermal radiation.
* **$\mathcal{E}$ (Exposure Component):** Log-transformed WorldPop residential settlement density, avoiding downtown distortion while prioritizing heavily populated corridors.
* **$\mathcal{S}$ (Sensitivity Component):** Spatial density of vulnerable facilities (kindergartens, schools, healthcare centers, and geriatric clinics) extracted via OpenStreetMap.
* **$\mathcal{V}$ (Adaptive Capacity Deficit):** Inverted Sentinel-2 vegetative canopy fraction; areas lacking trees and green shading receive higher vulnerability scores.

| Priority Tier | HPI Range | Cell Count | Percentage | Municipal Intervention Policy |
| :--- | :---: | :---: | :---: | :--- |
| **Critical Priority** | $\text{HPI} \ge 75$ | 1,833 | 4.4% | Immediate emergency cool-roof coatings, shaded transit stops, and tree planting |
| **High Priority** | $65 \le \text{HPI} < 75$ | 8,941 | 21.5% | Targeted urban greening corridors, permeable pavements, and school zone shading |
| **Moderate Priority** | $55 \le \text{HPI} < 65$ | 17,822 | 42.9% | Long-term canopy expansion, reflective roofing mandates, and park enhancements |
| **Low Priority** | $45 \le \text{HPI} < 55$ | 8,740 | 21.0% | Routine canopy maintenance, building code compliance monitoring |
| **Very Low Priority** | $\text{HPI} < 45$ | 3,603 | 8.7% | Stable microclimate zones; baseline monitoring |
| **Uninhabited** | Open / Rural | 585 | 1.4% | Natural reserves, agricultural buffers, and unbuilt desert zones |

---

### 2. Publication-Grade Environmental Visual Analytics

The `heat_module` features 6 publication-grade visual analytics preserved at 300 DPI:

#### Spatial Heat Risk & Vulnerability Profiles
![Amman Spatial Heat Maps](heat_module/data/processed/figures/amman_spatial_heat_maps.png)
*Figure 1: High-resolution spatial overlays of Land Surface Temperature (LST), population density, tree canopy deficit, and composite Heat Priority Index (HPI).*

---

#### Thermal Distribution & Environmental Correlations
| Thermal Variance (LST) | Environmental Correlations |
| :---: | :---: |
| ![LST Distribution](heat_module/data/processed/figures/lst_distribution.png) | ![Correlation Matrix](heat_module/data/processed/figures/correlation_matrix.png) |
| *Figure 2: Distribution of summer daytime LST across Amman ($26.4^\circ\text{C}$ to $47.8^\circ\text{C}$, $\mu = 38.6^\circ\text{C}$).* | *Figure 3: Pearson correlation matrix showing vegetative cooling effects ($r = -0.34$) and elevation lapse rates.* |

---

#### Demographic Exposure & Priority Tier Profiling
| Population vs. Heat Risk | Comprehensive Tier Profiling |
| :---: | :---: |
| ![Population vs Heat Risk](heat_module/data/processed/figures/population_vs_heat_risk.png) | ![Priority Tier Profile](heat_module/data/processed/figures/priority_tier_profile.png) |
| *Figure 4: Bivariate distribution demonstrating high population clusters exposed to elevated thermal risk.* | *Figure 5: Multi-panel profiles showing exposed schools, health clinics, and tree deficit across priority tiers.* |

---

#### Physical Environmental Drivers
![Environmental Drivers Scatter](heat_module/data/processed/figures/environmental_drivers_scatter.png)
*Figure 6: Scatter relationships between Land Surface Temperature (LST) and key biophysical drivers (NDVI vegetation index, NDBI built-up index, and surface albedo).*

---

### 3. Future Roadmap: Multi-Modal Vision-Language Image Captioning for Heat Maps

> [!TIP]
> **Next-Phase AI Innovation: Automated Multimodal Heat Diagnostics**
> 
> As part of the upcoming engineering roadmap, UrbanSense-AI will introduce a **Vision-Language Image Captioning Engine** tailored for municipal decision-makers. Instead of requiring engineers to manually interpret multi-band GIS heatmaps, the model will ingest spatial thermal imagery and generate automated diagnostic summaries:
> 
> * **Model Architecture:** Vision-Encoder (Swin Transformer / CLIP-ViT) paired with an Arabic-English Language Decoder (Llama-3 / Gemma-2B fine-tuned with Low-Rank Adaptation - LoRA).
> * **Sample Output:** *"District Marka exhibits a severe localized thermal hotspot ($41.3^\circ\text{C}$) driven by $88\%$ bare industrial surface and zero tree canopy, directly exposing 2 vulnerable elementary schools within $150\text{m}$. Immediate cool-roof coating and linear tree planting along Street X are recommended."*

---

## Module 2: Civic Voice & Infrastructure Intelligence (`complaints_module`)

Cities are living organisms; their citizens are the most sensitive distributed sensors available. The `complaints_module` transforms citizen voices from reactive social venting into **structured, actionable urban intelligence**.

### 1. The Core Vision: Citizen as a Spatial Sensor

Unlike generic sentiment analysis, **UrbanSense-AI treats civic complaints as structural telemetry**:
* **Physical Defect Mapping:** Captures road degradation, asphalt subsidence, potholes, blocked stormwater culverts, and dangerous utility excavations.
* **Accountability & Lifecycle Tracking:** Follows the closed-loop journey of complaints from citizen report $\to$ municipal acknowledgment $\to$ field repair $\to$ resolution verification.
* **Municipal Safety Triage:** Ranks complaints using established civil engineering standards (FHWA & Greater Amman Municipality Roadway Safety Criteria).

```mermaid
sequenceDiagram
    autonumber
    actor Citizen as Citizen / Investigative Media
    participant NLP as Pure NLP Semantic Pipeline
    participant Twin as Urban Digital Twin
    participant GAM as Greater Amman Municipality (GAM)

    Citizen->>NLP: Submits formal Arabic complaint (Article / Voice / Text)
    Note over NLP: Normalization, Vector Space Filtering & NER Extraction
    NLP->>Twin: Geocoded defect, safety tier, and category centroid
    Twin->>GAM: Dispatches prioritized work-order (Tier 1 Emergency / Tier 2 Rapid)
    GAM->>Twin: Deploys hot-mix asphalt / maintenance crew
    Twin->>Citizen: Verifies resolution status & records lifecycle closure
```

---

### 2. Why This is Transformative for Natural Language Processing (NLP)

Arabic is morphologically complex, grammatically rich, and dialectally diverse. Applying NLP to urban municipal complaints introduces significant academic and practical challenges:

```mermaid
flowchart LR
    A["Raw Arabic Civic Report"] --> B["1. Orthographic Normalization<br/>(Alef, Taa Marbuta, Tashkeel, Tatweel)"]
    B --> C["2. Dual-Vector Contrastive Space<br/>(Positive Road Anchor vs Negative Suppression)"]
    C --> D["3. Spatial Entity Extraction<br/>(GAM District & Landmark Matching)"]
    D --> E["4. Centroid Category Classification<br/>(6 Urban Road Infrastructure Classes)"]
```

#### Key NLP Pillars in UrbanSense-AI:
1. **Classical Information Retrieval & Vector Space Models:**
   * Uses **TF-IDF with sublinear term frequency and n-gram representations** paired with Cosine Similarity against domain anchors.
   * Eliminates brittle keyword matching: mathematically rejects non-road articles (gold prices, economic news, obituaries) via negative suppression vectors.
2. **Fine-Grained Spatial Named Entity Recognition (NER):**
   * Recognizes non-standard Ammani landmarks, avenues, and neighborhood colloquialisms (e.g., *دوار صويلح، نزول عين غزال، شارع وصفي التل، نفق الحرمين*).
3. **Multi-Class Semantic Category Centroids:**
   * Maps reports into 6 standardized urban taxonomies:
     * *Potholes & Asphalt Paving (شوارع وتعبيد وزفتة)*
     * *Traffic Congestion & Detours (أزمات سير وتحويلات مرورية)*
     * *Stormwater Drainage & Catch Basins (مناهل وشبكات تصريف)*
     * *Street Lighting & Sidewalks (إنارة الشوارع وأرصفة المشاة)*
     * *Utility Excavations & Road Cuts (حفريات وبنية تحتية)*
     * *Bus Rapid Transit Corridors (الباص السريع والنقل العام)*
4. **Safety-Driven Priority Triaging (FHWA & GAM Standards):**
   * Classifies urgency into **4 rigorous tiers**:
     * **Tier 1 (Critical):** Immediate life-safety hazards (tunnel flooding, structural road collapse, open manholes).
     * **Tier 2 (High):** Vehicle rim/tire damage risk, unpaved utility trench cuts, severe corridor gridlock.
     * **Tier 3 (Medium):** Surface asphalt wear, moderate potholes, non-compliant speed bumps.
     * **Tier 4 (Standard):** Scheduled cyclic maintenance, sidewalk curb stones, residential lighting.

---

### 3. Publication-Grade Visual Analytics

The `complaints_module` features 6 publication-grade figures in clean English typography (300 DPI):

#### Infrastructure Categories & Media Representation
| Road Defect Categories | Authoritative Media Coverage |
| :---: | :---: |
| ![Category Distribution](complaints_module/data/processed/figures/category_distribution.png) | ![Agency Distribution](complaints_module/data/processed/figures/agency_distribution.png) |
| *Figure 7: Distribution across the 6 standardized road and municipal infrastructure categories.* | *Figure 8: Distribution across investigative broadcasting and civic portals (Al Wakeel, Roya, Ammon, Saraya, etc.).* |

---

#### Spatial Vulnerability & Municipal Accountability
| Top Municipal Hotspots | Municipal Resolution Lifecycle |
| :---: | :---: |
| ![District Distribution](complaints_module/data/processed/figures/district_distribution.png) | ![Complaint Status](complaints_module/data/processed/figures/complaint_status_resolution.png) |
| *Figure 9: Spatial frequency across major Amman corridors (Sweileh, Airport Highway, Downtown, Gardens, Abdoun).* | *Figure 10: Closed-loop resolution tracking demonstrating documented municipal interventions vs pending items.* |

---

#### Category Resolution Performance & Historical Trend
| Resolution Rate by Category | Longitudinal Complaint Trends |
| :---: | :---: |
| ![Resolution by Category](complaints_module/data/processed/figures/resolution_by_category.png) | ![Timeline Trends](complaints_module/data/processed/figures/timeline_trends.png) |
| *Figure 11: Municipal response rate broken down by category (rapid street lighting fixes vs complex traffic detours).* | *Figure 12: Chronological trend showing heightened civic documentation coinciding with BRT construction phases.* |

---

## The Convergence: Building the Complete Urban Digital Twin

How do environmental microclimate and citizen complaints reinforce each other in a smart city?

```mermaid
graph TD
    subgraph Microclimate Physical Layer
        HPI["High Heat Vulnerability (Tier 1 / HPI >= 75)"]
        Tree["Zero Tree Canopy & High Surface Albedo"]
    end

    subgraph Civic Infrastructure Layer
        Road["Severe Asphalt Bleeding & Rutting Complaints"]
        Ped["Lack of Pedestrian Shading & Sidewalk Deterioration"]
    end

    subgraph Convergence Action
        Action["Priority Intervention Zone:<br/>• Cool Asphalt Resurfacing<br/>• Native Shading Tree Canopy Planting<br/>• Rapid Drainage Maintenance before Winter"]
    end

    HPI --> Action
    Tree --> Action
    Road --> Action
    Ped --> Action
```

* **Thermal Pavement Stress:** High summer temperatures accelerate asphalt bleeding, rutting, and premature cracking under heavy axle loads. Correlating thermal hotspots with citizen pothole complaints pinpoints where specialized heat-resistant polymer asphalt mix is required.
* **Winter Flood Resilience:** Areas identified with summer heat deficits often correlate with dense impervious concrete surfaces, which become flash-flood hotspots during winter downpours. Linking stormwater drain complaints directly with impervious land cover optimizes municipal pre-winter clearing schedules.

---

## Frequently Asked Questions (Q&A / FAQ)

<details>
<summary><b>1. Why combine Urban Heat Islands with Citizen Complaints in one Digital Twin?</b></summary>
<br>
Urban sustainability and urban maintenance are two sides of the same coin. High land surface temperatures degrade road infrastructure, while unshaded, degraded roads discourage active mobility and increase local thermal stress. By combining satellite environmental physics with human civic sensors, municipal authorities can transition from reactive emergency repairs to proactive, climate-resilient urban planning.
</details>

<details>
<summary><b>2. How does the NLP pipeline avoid brittle keyword matching?</b></summary>
<br>
Rather than checking for hardcoded words like "شارع" or "حفرة", the platform utilizes a <b>Dual-Vector Contrastive Vector Space Model (TF-IDF + Cosine Similarity)</b>. It computes the semantic distance of candidate texts against an authorized road infrastructure anchor while penalizing negative suppression concepts (e.g., gold prices, obituaries, sports, and international politics). An article is only accepted if its semantic similarity to road infrastructure strictly dominates the negative space.
</details>

<details>
<summary><b>3. Is this an LLM / Prompt Engineering pipeline or pure NLP?</b></summary>
<br>
The core intelligence engine uses <b>Pure Academic Natural Language Processing</b>. It relies on deterministic mathematical representations, tokenization, orthographic normalization, cosine distance metrics, and gazetteer spatial matching. This ensures complete transparency, zero hallucinations, fast local execution without external API dependencies, and full suitability for academic NLP research evaluation.
</details>

<details>
<summary><b>4. What standards govern the complaint priority levels?</b></summary>
<br>
Priorities are governed by the <b>Federal Highway Administration (FHWA) Roadway Safety & Maintenance Priority Guidelines</b> and the <b>Greater Amman Municipality (GAM) Department of Maintenance & Traffic Operations Criteria</b>:
<ul>
  <li><b>Tier 1 (Critical):</b> Direct threat to human life or catastrophic failure (underpass flooding, sinkholes, open manholes).</li>
  <li><b>Tier 2 (High):</b> Severe mechanical vehicle damage or arterial traffic paralysis.</li>
  <li><b>Tier 3 (Medium):</b> Functional road surface wear, moderate potholes, or non-compliant speed bumps.</li>
  <li><b>Tier 4 (Standard):</b> Scheduled routine maintenance (sidewalk curbs, local residential lighting).</li>
</ul>
</details>

<details>
<summary><b>5. How are the geographic coordinates determined for complaints?</b></summary>
<br>
The pipeline employs a specialized Amman Municipal Gazetteer covering all 22 official GAM districts and major transportation corridors (e.g., Airport Highway, Jordan Street, Queen Rania Corridor). Each identified location entity is matched to centroid coordinates (Latitude/Longitude in WGS84) and assigned to one of Amman's 5 urban sectors (Central, West, North, South, East).
</details>

<details>
<summary><b>6. How will the future Image Captioning model work for Heat Maps?</b></summary>
<br>
The planned multimodal model will utilize a Vision-Language architecture (such as CLIP or Swin-Transformer coupled with a compact language decoder). The vision encoder ingests multi-band raster heatmaps (LST, canopy, population), and the language decoder generates clear diagnostic prose summarizing localized heat risks and recommending concrete engineering interventions (e.g., cool roofs, reflective pavement, urban parks) for non-GIS experts.
</details>

<details>
<summary><b>7. What is the spatial resolution of the Urban Heat model?</b></summary>
<br>
The microclimate grid covers Greater Amman at a spatial resolution of <b>100 meters per cell</b> ($100\text{m} \times 100\text{m}$), comprising exactly <b>41,524 individual grid cells</b>. This fine scale allows neighborhood-level interventions, down to specific street blocks, school zones, and hospital perimeters.
</details>

<details>
<summary><b>8. What prevents duplicate citizen reports from skewing the analytics?</b></summary>
<br>
The pipeline enforces automatic URL-level and text-hash deduplication upon ingestion. When multiple citizens report the same ongoing issue over time, the system recognizes spatial and temporal co-occurrence, grouping them into a single ongoing incident while incrementing its urgency and citizen-impact weighting.
</details>

---

## Repository Directory Structure

```
UrbanSense-AI/
├── heat_module/                                # Urban Heat Island & Microclimate Intelligence
│   ├── data/
│   │   ├── Amman_Heat_Master_Dataset_2026.csv   # Raw environmental & satellite telemetry
│   │   └── processed/
│   │       ├── Amman_Heat_Preprocessed_2026.csv # 41,524 cells with HPI & priority tiers
│   │       ├── Amman_Heat_Preprocessed_2026.parquet # High-speed compressed columnar format
│   │       ├── Amman_Heat_Priority_Summary.csv  # Municipal tier summary statistics
│   │       ├── eda_qa_report.json               # 8/8 automated QA integrity checks
│   │       ├── EDA_REPORT.md                    # Technical heat analysis documentation
│   │       └── figures/                         # 300 DPI publication figures
│   │           ├── amman_spatial_heat_maps.png
│   │           ├── lst_distribution.png
│   │           ├── correlation_matrix.png
│   │           ├── population_vs_heat_risk.png
│   │           ├── priority_tier_profile.png
│   │           └── environmental_drivers_scatter.png
│   ├── models/                                 # Trained XGBoost microclimate models
│   └── scripts/
│       ├── preprocess_heat_data.py             # Feature normalization & HPI calculation
│       └── eda_heat_analysis.py                # Visual analytics & QA audit harness
│
├── complaints_module/                          # Arabic Civic Voice & Infrastructure Intelligence
│   ├── data/
│   │   ├── nlp_extracted_road_complaints.csv   # Real complaints extracted via pure NLP
│   │   └── processed/
│   │       ├── Amman_Road_Complaints_News_Master_2026.csv # Verified master complaints dataset
│   │       ├── Amman_Road_Complaints_Preprocessed_2026.csv # Preprocessed 37-column dataset
│   │       ├── Amman_Complaints_Priority_Summary.csv # Priority tier summary table
│   │       ├── complaints_preprocessing_report.json # Preprocessing audit report
│   │       ├── complaints_qa_report.json        # 8-test QA audit results
│   │       ├── COMPLAINTS_EDA_REPORT.md         # Full visual EDA intelligence report
│   │       ├── README.md                        # Technical complaints data dictionary
│   │       └── figures/                         # 300 DPI publication figures
│   │           ├── category_distribution.png
│   │           ├── agency_distribution.png
│   │           ├── district_distribution.png
│   │           ├── complaint_status_resolution.png
│   │           ├── timeline_trends.png
│   │           └── resolution_by_category.png
│   ├── amman_urban_twin/
│   │   ├── news_complaints_formal_arabic.csv   # Baseline authentic news records
│   │   ├── real_twitter_complaints_600.csv     # 600 verified citizen tweets
│   │   ├── facebook_complaints.csv             # Authentic citizen Facebook posts
│   │   └── scrape_news_complaints.py           # Multi-agency web scraper
│   └── scripts/
│       ├── nlp_news_complaints_scraper.py      # Pure NLP semantic scraper & classifier
│       ├── preprocess_complaints_data.py       # Arabic NLP normalization & FHWA priority
│       ├── eda_news_complaints.py              # English 300 DPI figure generation
│       └── qa_news_complaints.py               # Automated data integrity suite
│
├── frontend/                                   # Interactive Web Digital Twin UI
├── backend/                                    # FastAPI application & geospatial endpoints
├── docs/                                       # Academic & technical documentation
├── README.md                                   # Main Project Documentation (This File)
└── .gitignore                                  # Git ignore configuration
```

---

## Getting Started & Installation

### 1. Prerequisites
* Python 3.10+
* Git
* Recommended: Virtual environment (`venv` or `conda`)

### 2. Clone & Environment Setup
```bash
# Clone the repository
git clone https://github.com/ShaimaaAlhaj/UrbanSense-AI.git
cd UrbanSense-AI

# Create and activate virtual environment
python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r backend/requirements.txt
```

### 3. Running Module Pipelines

```bash
# Run Heat Module Preprocessing & Visual Analytics
python heat_module/scripts/preprocess_heat_data.py
python heat_module/scripts/eda_heat_analysis.py

# Run Complaints NLP Preprocessing & Semantic Analytics
python complaints_module/scripts/preprocess_complaints_data.py
python complaints_module/scripts/eda_news_complaints.py

# Run Pure NLP Semantic Extraction & Classification
python complaints_module/scripts/nlp_news_complaints_scraper.py
```

---

## Contributors & Academic Context

* **Project:** UrbanSense-AI — An AI-Powered Urban Digital Twin Platform
* **Target Municipality:** Greater Amman Municipality (GAM - أمانة عمّان الكبرى), Jordan
* **Academic Discipline:** Artificial Intelligence, Urban Informatics, Geospatial Analytics & Arabic Natural Language Processing

---

<p align="center">
  <i>Empowering Amman's Sustainable, Climate-Resilient, and Citizen-Centric Future Through Data Intelligence.</i>
</p>
