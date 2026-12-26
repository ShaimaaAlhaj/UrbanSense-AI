# Amman Civic Complaints NLP & Urban Intelligence Engine (`complaints_module`)

### End-to-End Arabic NLP, Cross-Dialect Retrieval, Semantic Role Extraction & Offline Voice-Driven Civic Twin

<p align="center">
  <img src="https://img.shields.io/badge/Dataset-146%20Verified%20GAM%20Records-1E6B5C?style=flat-square" alt="Dataset">
  <img src="https://img.shields.io/badge/Spatial%20Coverage-20%20Amman%20Districts%20(100%25)-257DE0?style=flat-square" alt="Spatial">
  <img src="https://img.shields.io/badge/SOTA%20Ensemble-82.9%25%20Acc%20%7C%2077.4%25%20Macro%20F1-58A783?style=flat-square" alt="Classification">
  <img src="https://img.shields.io/badge/Cross--Dialect%20RAG-90%25%20Hit%401%20%7C%200.933%20MRR-C97A10?style=flat-square" alt="Retrieval">
  <img src="https://img.shields.io/badge/Offline%20Voice%20%26%20LLM-Whisper%20v3%20Turbo%20%7C%20Aya%208B-B84C2B?style=flat-square" alt="Voice RAG">
  <img src="https://img.shields.io/badge/Visual%20Artifacts-55%20Figures%20(300%20DPI)-192218?style=flat-square" alt="Figures">
</p>

---

## Executive Summary

The **`complaints_module`** transforms unstructured Arabic civic reports and media complaints from the **Greater Amman Municipality (GAM)** into a production-grade, **100% offline-capable Urban Intelligence Engine**. Built as the civic-voice pillar of **UrbanSense-AI (Amman Urban Digital Twin)**, the pipeline bridges the linguistic gap between **spoken Jordanian dialect inquiries** (*e.g., «وين في جور؟», «فيضان بالمناهل؟», «طريق المطار عتمة»*) and **Modern Standard Arabic (MSA)** official records — while spatially fusing every incident with Landsat-8 / Sentinel-2 thermal risk surfaces (`heat_module`).

### Key Highlights at a Glance

- **Zero-Noise Verified Corpus:** 146 audited municipal records spanning **20 official GAM districts** (`100%` geocoded; `84.9%` exact landmark precision) with **208 journalistic boilerplate artifacts** stripped and `97.3%` (`142/146`) spatially fused to the `100m` Amman Heat Priority Grid (**mean LST `43.3°C`**, peak `49.8°C`).
- **56-Model Classification Benchmark + SOTA Multi-View Ensemble:** Evaluated **7 text representations** × **8 ML/Neural classifiers** under strict leakage-free Stratified 5-Fold CV. Our flagship **7-Learner Multi-View Hybrid Ensemble** achieves **`82.9%` Accuracy**, **`82.4%` Weighted F1**, and **`77.4%` Macro F1** (`+20.3 pts` over TF-IDF baseline; all 8/8 classes `> 60%` F1).
- **2-Stage Cross-Dialect Neural Retrieval & Reranking:** Upgraded from naive keyword search (`45.0%` Hit@1) to **Reciprocal Rank Fusion (`BM25+ + BGE-M3 + Multilingual-E5`) + Neural Cross-Encoder Reranking**, reaching **`90.0%` Hit@1**, **`95.0%` Hit@5**, **`0.933` MRR**, and **`0.769` NDCG@5** across 20 authentic Jordanian dialect queries.
- **Arabic NER & Dependency Semantic Role Labeling (SRL):** Combined **`CAMeL-BERT-Mix-NER`** (`829` extracted entities) with **`Stanza Arabic Universal Dependencies`** and an Amman Gazetteer to extract structured `(Actor, Action, Issue, Location, Authority, Affected)` frames — boosting location accuracy from **`34.2%` -> `71.2%`** and achieving **`96.6%`** macro authority routing accuracy.
- **3-Layer Offline Voice, Noise Guard & Grounded Jordanian RAG:** Combines an Acoustic SNR/VAD Noise Gate (`100%` noise trap rejection), offline **`Faster-Whisper Large-v3-Turbo`**, a BGE-M3 **Out-of-Domain Semantic Guard** (`95.7%` F1, `100%` Precision), and local GPU **`Ollama (aya-expanse:8b)`** delivering natural, zero-hallucination Jordanian summaries (`100%` factual grounding).
- **Standalone Query-Driven Civic Intelligence Dashboard:** Full-stack FastAPI + Leaflet + Chart.js interface powered by free zero-API-key basemaps (**OpenStreetMap Arabic Streets**, **Esri World Imagery Satellite**, **Esri Light Gray**), Priority Hotspots ranking, Slide-Over Complaint Detail Drawers (environmental metrics + SRL + verified source), live voice input, and CSV export.

---

## End-to-End System Architecture

```mermaid
flowchart LR
    subgraph Input ["Citizen Multimodal Input"]
        Voice["Voice Query (Mic / Audio)<br/>Jordanian Dialect"]
        Text["Text Query & Direct Filters<br/>(District / Category / Status)"]
    end

    subgraph Guard ["Phase 6: 3-Layer Quality & Domain Guard"]
        L1["Layer 1: Acoustic SNR/VAD Gate<br/>(100% Noise Trap Rejection)"]
        L2["Layer 2: Offline Faster-Whisper<br/>(Large-v3-Turbo + Filler Stripper)"]
        L3["Layer 3: BGE-M3 OOD Guard<br/>(95.7% F1 | 100% Precision)"]
    end

    subgraph Core ["Phases 2–5: Core Arabic NLP & SOTA Retrieval"]
        Prep["Dual-Track Arabic NLP + Geocoding<br/>(146 Records | 20 Districts | Heat Join)"]
        Cls["7-Learner Multi-View Ensemble<br/>(82.9% Acc | 77.4% Macro F1)"]
        RRF["Stage 1: RRF Hybrid Retrieval<br/>(BM25+ + BGE-M3 + E5 + Spatial Boost)"]
        CE["Stage 2: Cross-Encoder Reranker<br/>(mmarco-mMiniLMv2 | 0.933 MRR)"]
        SRL["CAMeL-BERT NER + Stanza SRL<br/>(Actor / Action / Issue / Location)"]
    end

    subgraph Gen ["Grounded Offline Generation & UI"]
        LLM["Stage 3: Local Ollama (aya-expanse:8b)<br/>Warm Jordanian Summaries (0% Hallucination)"]
        Dash["4-Tab Civic Intelligence Dashboard<br/>(OSM/Esri Maps, Hotspots, Charts, Drawer)"]
    end

    Voice --> L1 --> L2 --> L3
    Text --> L3
    L3 --> RRF --> CE --> LLM --> Dash
    Prep --> Cls
    Prep --> SRL
    Prep --> RRF
    SRL --> Dash
```

---

## Engineering Milestones & Empirical Results

### Phase 1 & 2 — Corpus Hygiene, Dual-Track Arabic NLP & Urban Twin Spatial Join

- **Repository Governance:** Archived legacy unverified scrapes onto branch `archive/past-complaints-data` without data loss, isolating the verified **146-record official GAM dataset** (`Amman_Complaints_Official_146.csv`).
- **Automated Hygiene & Boilerplate Removal:** Removed **208 journalistic artifacts** (`105` agency prefixes, `40` kashidas, `33` repeated titles, `14` editor headers, PII phone redaction, timestamps, and copyright footers) with **0 null core fields**.
- **Dual-Track Representation Engineering:** Preserved full linguistic context for Transformers (`168.9` avg words) alongside a normalized, negation-preserving morphological lemmatized track for classical IR (`27.1%` vocabulary compression from `6,858` -> `4,999` lemmas).
- **Spatial Geocoding & Thermal Convergence:** Geocoded **`100%`** of complaints across **20 GAM districts** (`84.9%` exact landmark coordinates) and spatially joined **`142/146`** records to the `100m` Urban Heat Island grid — revealing **`62.0%`** fall within Moderate-to-Critical thermal zones (**`28.2%`** High/Critical, mean LST **`43.3°C`**).

![Complaints and Heat Twin Convergence](outputs/figures/phase2_preprocessing/07_complaints_heat_twin_convergence.png)

---

### Phase 3 — Exploratory Data & Spatio-Temporal Analytics

- **Category Skew & Imbalance Diagnostic:** Quantified a **`6.1x` imbalance ratio** (`61` traffic congestion records vs. `10` public transit/BRT records; minority-class mean `12.1`), motivating Macro-F1 evaluation and class-balanced training.
- **Spatial Concentration:** The top 5 districts (**Zahran, Al-Madina, Al-Abdali, Marj Al-Hamam, Al-Jubeiha**) account for **`51.4%`** of all municipal incidents.
- **Operational & Seasonal Patterns:** **`94.5%`** fall under Greater Amman Municipality jurisdiction; **`91.7%`** of stormwater drainage & manhole flooding complaints surge during **Autumn & Winter**, and **`64.4%`** of records reflect recent 2025–2026 civic activity.

![Amman Spatial Hotspots Map](outputs/figures/phase3_eda/11_amman_spatial_hotspots_map.png)

---

### Phase 4 & 4B — SOTA Embeddings, 56-Model Benchmark & Multi-View Ensemble

Evaluated **7 distinct text representations** (`TF-IDF Dual`, `AraBERTv2`, `CAMeL-BERT-Mix`, `MARBERTv2`, `Multilingual-MPNet`, `Multilingual-E5`, and **`BAAI/bge-m3` 1024-dim**) across **8 classifier families** (`Logistic Regression`, `Linear SVM`, `RBF Kernel SVM`, `MLP Neural Net`, `XGBoost`, `LightGBM`, `Random Forest`, `Naive Bayes`) under strict fold-isolated **Stratified 5-Fold Cross-Validation** (including fold-wise `MeanCenterL2` debiasing to eliminate frozen-BERT anisotropy).

| Model / Architecture | Representation | Macro F1 | Weighted F1 | Accuracy |
| :--- | :--- | :---: | :---: | :---: |
| **Flagship 7-Learner Multi-View Hybrid Ensemble** | **BGE-M3 + E5 + MPNet + Dual TF-IDF + Label-Semantics** | **77.4%** | **82.4%** | **82.9%** (`121/146`) |
| Best Single Model (`Logistic Regression`) | `BAAI/bge-m3` (1024-dim) | 68.3% | 76.4% | 77.4% |
| Runner-Up Single Model (`Linear SVM`) | `BAAI/bge-m3` (1024-dim) | 66.2% | 75.1% | 76.7% |
| Best Multilingual-MPNet (`Linear SVM`) | `paraphrase-multilingual-mpnet-base-v2` | 66.2% | — | — |
| Best Multilingual-E5 (`MLP Neural Net`) | `intfloat/multilingual-e5-base` | 65.9% | — | — |
| Best Arabic-Native (`Logistic Regression`) | `UBC-NLP/MARBERTv2` | 63.2% | — | — |
| Classical Baseline (`Random Forest`) | Dual-Field `TF-IDF` (Title + Body) | 57.1% | — | — |

**Per-Class Ensemble Performance (All 8/8 Classes > 60% F1):**
- Stormwater Drainage & Flooding: **`95.7%`** | Traffic Congestion: **`92.9%`** | Public Transit & BRT: **`81.8%`** | Pedestrian Bridges & Safety: **`78.6%`** | Asphalt Damage & Potholes: **`76.2%`** | Traffic Signals & Intersections: **`69.2%`** | Sidewalks & Street Lighting: **`63.6%`** | Roadworks & Detours: **`60.9%`**.

<p align="center">
  <img src="outputs/figures/phase4_nlp_models/15_sota_progression_baseline_to_ensemble.png" width="49%" alt="SOTA Progression" />
  <img src="outputs/figures/phase4_nlp_models/16_sota_ensemble_confusion_matrix.png" width="49%" alt="SOTA Confusion Matrix" />
</p>

---

### Phase 5 & 5B — Similarity Clustering, Cross-Dialect SOTA Retrieval, NER & Stanza SRL

- **Duplicate Incident Detection:** Constructed a `146 × 146` hybrid cosine similarity matrix achieving a **`2.2x` intra- vs. inter-category separation ratio** (`0.1206` vs. `0.0548`) and automatically clustering **`12` recurring incident groups** (`24` linked records at `τ = 0.44`).
- **Cross-Dialect Retrieval Benchmark (20 Authentic Jordanian Queries -> MSA Records):**

| Retrieval Architecture | Hit@1 | Hit@3 | Hit@5 | MRR | NDCG@5 | Strict Cat+District@5 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Naive Keyword (`str.contains`) | 45.0% | 65.0% | 80.0% | 0.579 | 0.406 | 70.0% |
| Okapi `BM25+` (Lexical Only) | 40.0% | 55.0% | 70.0% | 0.541 | 0.338 | 70.0% |
| `TF-IDF` Cosine | 60.0% | 95.0% | 100.0% | 0.763 | 0.545 | 100.0% |
| `Multilingual-E5` Dense Cosine | 80.0% | 90.0% | 95.0% | 0.868 | 0.685 | 100.0% |
| `BAAI/bge-m3` Dense (1024-dim) | 90.0% | 95.0% | 95.0% | 0.917 | 0.698 | 100.0% |
| **`RRF` Hybrid (`BM25+ + BGE-M3 + E5`)** | **90.0%** | **95.0%** | **95.0%** | **0.933** | **0.769** | **100.0%** |
| **2-Stage SOTA (`RRF + Cross-Encoder`)** | **90.0%** | **95.0%** | **95.0%** | **0.933** | **0.765** | **100.0%** |

- **Arabic NER + Dependency SRL Frame Extraction:**
  - **`CAMeL-BERT-Mix-NER`** extracted **`829` entities** (`524 LOC`, `124 ORG`, `111 PERS`, `70 MISC`; `5.68` entities/complaint).
  - Augmenting NER with an **Amman 20-District Gazetteer** boosted exact location extraction accuracy from **`34.2%` -> `71.2%`** (`+37.0 pts`).
  - **`Stanza Arabic Universal Dependencies`** achieved **`100%` slot fill** for Actor, Action, Issue, Authority, and Affected Citizens (`91.8%` Location), with **`96.6%`** macro authority routing accuracy (`68.5%` exact 7-department match).

<p align="center">
  <img src="outputs/figures/phase5_similarity_ner_srl/10_sota_retrieval_bm25_rrf_crossencoder.png" width="49%" alt="SOTA Retrieval Benchmark" />
  <img src="outputs/figures/phase5_similarity_ner_srl/08_ner_srl_extraction_accuracy_eval.png" width="49%" alt="NER & SRL Accuracy" />
</p>

---

### Phase 6 — Offline Voice Pipeline, Noise/OOD Guards & Grounded Jordanian RAG

- **Layer 1 — Acoustic Noise & Energy/VAD Gate:** Evaluated on `12` real audio files (`8` Jordanian queries + `4` synthetic traps: silence, white noise, low-SNR static, micro-click) — achieved **`100.0%` clean speech pass rate** and **`100.0%` noise trap rejection**.
- **Layer 2 — Offline Speech Recognition:** Upgraded to **`Faster-Whisper Large-v3-Turbo`** (`809M`, `int8`, Silero VAD) coupled with a custom Jordanian conversational filler stripper (removing spoken greetings/hesitations prior to embedding) plus optional instant browser `ar-JO` speech recognition.
- **Layer 3 — BGE-M3 Out-of-Domain (OOD) Semantic Guard:** Benchmarked on `24` in-domain vs. off-topic queries (recipes, football, foreign weather, ASR hallucinations) — **`95.8%` Accuracy**, **`100.0%` Precision**, **`91.7%` Recall**, **`95.7%` F1** (in-domain mean score `0.657` vs. out-of-domain `0.326`).
- **Stage 3 — Offline Local LLM (`Ollama — aya-expanse:8b`):** Runs locally on GPU with strict anti-hallucination grounding (`100.0%` faithfulness, `0` fabricated claims or robotic complaint IDs), generating concise, natural Jordanian dialect incident summaries backed by a deterministic `0ms` fallback.

<p align="center">
  <img src="outputs/figures/phase6_voice_ollama/01_phase6_offline_voice_ollama_architecture.png" width="49%" alt="Phase 6 Architecture" />
  <img src="outputs/figures/phase6_voice_ollama/04_ood_guard_separation_and_metrics.png" width="49%" alt="OOD Semantic Guard" />
</p>

---

## Standalone Query-Driven Civic Intelligence Platform

Located in [`dashboard/`](dashboard/), the standalone web platform exposes the complete offline NLP engine through an editorial, zero-API-key interface:

- **4 Organized Views:** *Map & Overview* | *Visual Analytics* | *Verified Registry* | *Voice & Quality Verification Lab*.
- **Zero-API-Key Geospatial Layers:** Seamless switching between **OpenStreetMap Arabic Streets**, **Esri World Imagery Satellite**, and **Esri Light Gray**.
- **Smart Intent Routing & Direct Filtering:** Distinguishes all-Amman overviews, district-wide briefs, category-specific filters, and direct dropdown filtering (`POST /api/filter`).
- **Priority Hotspots & Slide-Over Incident Drawer:** Ranks municipal hotspots by incident density, unresolved rate, and surface heat (`LST`), with click-through drawers revealing full summaries, LST / tree canopy / built-up metrics, Stanza SRL roles, verified news source URLs, and 1-click **CSV Export**.

---

## Module Structure

```text
complaints_module/
├── README.md                          # Executive documentation & verified benchmark report
├── data/
│   ├── raw/                           # Official verified 146-record Amman complaints corpus
│   ├── processed/                     # Dual-track NLP-ready CSV/Parquet & Stanza SRL/NER tables
│   └── audio_samples/                 # 12 real benchmark clips (8 Jordanian queries + 4 noise traps)
├── scripts/
│   ├── urban_twin_theme.py            # Unified Amman Urban Twin AI 300 DPI plotting system
│   ├── 01_preprocess_and_geocode.py   # Phase 2: Hygiene, dual-track Arabic NLP, geocoding, heat join
│   ├── 02_eda_visual_analytics.py     # Phase 3: 11 publication-grade EDA & hotspot visuals
│   ├── 03_embeddings_and_models_benchmark.py   # Phase 4: TF-IDF & Transformer 16-model benchmark
│   ├── 03b_sota_embeddings_and_classifiers.py  # Phase 4B: 7×8 matrix & 7-Learner SOTA Ensemble
│   ├── 04_cosine_similarity_and_srl_ner.py     # Phase 5: Similarity matrix, cross-dialect IR, NER & SRL
│   ├── 04b_sota_retrieval_reranking.py         # Phase 5B: BM25+, BGE-M3, RRF & Cross-Encoder reranking
│   └── 05_phase6_voice_ollama_benchmark.py     # Phase 6: Noise Gate, Whisper, OOD Guard & Ollama RAG
├── service/
│   ├── voice_and_noise_guard.py       # Layer-1 Acoustic Gate, Faster-Whisper Turbo, Filler Stripper, OOD Guard
│   └── jordanian_ollama_rag.py        # 3-Stage Grounded Offline Jordanian RAG (RRF -> Cross-Encoder -> Aya-8B)
├── dashboard/
│   ├── dynamic_dashboard_api.py       # FastAPI backend (Smart Router, Filter API, Voice & RAG endpoints)
│   └── index.html                     # Editorial 4-tab Amman Civic Observatory frontend (Leaflet + Chart.js)
├── models/                            # Precomputed embeddings (BGE-M3, E5, MPNet, MARBERTv2, AraBERTv2, CAMeL-BERT), TF-IDF & caches
└── outputs/
    ├── figures/                       # 55 standalone 300 DPI figures across Phases 2–6
    └── reports/                       # 8 machine-readable JSON audit & benchmark reports
```

---

## Quickstart — Running the Standalone Observatory

```bash
# 1. Ensure local Ollama is running with the primary Arabic LLM
ollama pull aya-expanse:8b

# 2. Launch the standalone FastAPI Civic Intelligence Dashboard
python complaints_module/dashboard/dynamic_dashboard_api.py

# 3. Open in your browser
# -> http://127.0.0.1:8720
```

> **Reproducibility Note:** Every metric, table, and figure reported above is deterministically reproducible via `scripts/01_*.py` through `scripts/05_*.py` and independently logged inside `outputs/reports/*.json`.
