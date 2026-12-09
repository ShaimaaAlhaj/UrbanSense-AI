# Phase 4 — Urban NLP Dataset Construction, Annotation & Experimental Design
### UrbanSense-AI · Amman Urban Digital Twin (Jordanian/Palestinian Arabic smart assistant)

Phase 4 builds the **urban-domain** NLP dataset (intent + NER/slot + tool grounding), the
annotation machinery, and the complete experimental design for intent classification, NER,
dialect response generation, and image captioning — **stopping before any model training**.

> **Hard constraints honored:** no change to the heat model / website / chatbot / raw
> datasets; no training or fine-tuning; no large-scale synthetic data beyond the 300-row
> pilot; no fabricated annotations, metrics, locations, or backend results; planned
> capabilities never shown as implemented; memory kept low for the 8 GB machine; future
> training targeted at Kaggle/Colab.

---

## What exists (validated 2026-12-05 — 300 rows, 0 errors)

| Axis | Value |
|---|---|
| Records | 300 (`synthetic_illustrative`, `unverified`) |
| Paraphrase groups / conversations | 151 / 10 |
| Intents / domains | 19 / 9 |
| BIO labels / entity types | 31 / 15 |
| Integrity | 0 offset mismatches · 0 invalid IOB2 · 0 unknown labels · 1 documented implicit slot |
| Dialect mix | jo 115 · shared 58 · ps 47 · msa 39 · code-switch 38 · arabizi 3 |
| Capability mix | supported 134 · partial 14 · planned 152 |

## Directory map

### 01_verification_docs/
- `Previous_Phase_Verification_Report.md` — Task 1: verified Phases 2/3A/3B (Alexandria EN/AR split, Maknuune dedup correction, JODA leakage, licenses, dialect coverage, limitations).
- `Urban_Intent_Taxonomy.json` — 19 intents × 9 domains, backend-grounded, capability-flagged (Task 3).
- `Urban_Entity_Schema.json` — 15 entity types, BIO/clitic conventions, NE-vs-slot (Task 4).
- `Urban_Dataset_Schema.json` — 30-field record schema + integrity rules (Task 10).
- `Urban_Annotation_Guidelines.md`, `Urban_Dataset_Collection_Protocol.md` — how to annotate & how to scale (Task 2).

### 02_pilot_annotation/
- `Urban_Pilot_Dataset.csv` / `.jsonl` — the 300-row pilot (Task 2).
- `Urban_NER_BIO.jsonl`, `Urban_NER_CoNLL.txt` — NER exports (Task 4).
- `Urban_Intent_Classification.csv` — intent training view (Task 3/6).
- `Intent_Label_Map.json`, `Entity_Label_Map.json` — label vocabularies (single source of truth).
- `BIO_Annotation_Guidelines.md` — token-level rules (Task 4).
- `Urban_Annotation_Workbook.xlsx` — **2-reviewer + adjudicator** workbook, 13 sheets, dropdowns/filters (Task 11).

### 03_preprocessing_model_design/  (Tasks 5 & 6)
`Model_Specific_Preprocessing.md` · `Preprocessing_Experiment_Plan.md` (E1–E5) ·
`Token_Alignment_Strategy.md` · `BERT_CRF_Architecture.md` · `CRF_Experiment_Design.md` ·
`LSTM_BiLSTM_Experiment_Design.md` · `Intent_Classification_Experiment_Design.md`.

### 04_image_captioning/  (Task 9)
`Urban_Image_Annotation_Template.csv` · `Urban_Image_Annotation_Guidelines.md` ·
`Image_Captioning_Architecture.md` (Sentinel-2; retrieval supported today, captioning planned).

### 05_evaluation_integration/  (Tasks 7, 8, 12, 13)
`Dialect_Response_Generation_Strategy.md` · `Urban_Evaluation_Protocol.md` ·
`Geographic_Entity_Linking_Strategy.md` · `System_Architecture.md` ·
`Dataset_Validation.py` (+ `Dataset_Validation_Report.json`) · `README.md`.

### Phase4_Final_Report.md
The 13-point final report.

## Reproduce / re-validate

```powershell
cd D:\Dialect_Analysis\Phase4\05_evaluation_integration
$env:PYTHONIOENCODING="utf-8"; python Dataset_Validation.py
```

Regenerate the dataset + exports (builders live in `D:\Dialect_Analysis\_dev\`):

```powershell
cd D:\Dialect_Analysis\_dev
$env:PYTHONIOENCODING="utf-8"; python build_pilot_dataset.py; python build_phase4_data.py; python build_workbook.py
```

## Next (NOT in this phase)
Human review in the Excel workbook → clear IAA gates (intent/domain κ≥0.75, dialect κ≥0.70,
entity token-F1≥0.85) → native-speaker data collection to scale up → model training on
Kaggle/Colab against the frozen, leakage-safe splits.
