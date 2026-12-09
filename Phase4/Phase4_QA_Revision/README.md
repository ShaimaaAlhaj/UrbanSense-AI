# Phase 4.1 — Independent Audit Corrections
### UrbanSense-AI · Amman Urban Digital Twin

Corrective-QA revision of the Phase-4 pilot in response to an independent audit. **Does not
restart the project**; preserves all original Phase-4 files and raw datasets. No model
training; no large-scale synthetic generation. All records remain `synthetic_illustrative` +
`unverified`.

**Start here:** [`Phase4_Independent_Audit_Response.md`](Phase4_Independent_Audit_Response.md)
— all 12 findings with before→after numbers and unresolved problems.

## Status (verified 2026-12-05)
- `Revised_Dataset_Validation.py` → **PASS, 0 errors / 0 warnings**, 291 records (now also checks the
  three capability axes: bad-axis=0, scenario-axis-violations=0, runtime/integration-inconsistencies=0).
- `Token_Alignment_Tests.py` → 5/5 data tests PASS; subword round-trip SKIPPED (transformers
  not installed — not claimed as run).
- `Annotation_Export.py` → 291 records, 0 reviewed / 0 approved (no fabricated agreement).
- BIO↔char mismatches 43→0 · diacritic-split tokens 37→0 · entity types 12/15→**15/15** ·
  `handle_unavailable_data`-as-intent 6→0 · leakage families/intent min 1→**4** · 244 leakage
  groups.

## Capability correction + HTTP-API integration spec (2026-12-05)
Every record now carries **three capability axes** separating research-model provenance from assistant
availability — `research_model_status` / `assistant_integration_status` / `assistant_runtime_capability`.
G1/G2 (and the engine's cool-roof/pavement/custom pathways) are **research-implemented** but
**assistant-integration pending** over the chosen **HTTP API** → **currently_unavailable** at runtime.
See `Capability_Registry.json`, `Heat_Scenario_API_Contract.md`, `Assistant_Heat_Integration_Spec.md`,
`Capability_Compatibility_Matrix.md`. No heat model/website/assistant/raw data modified.

## Contents
| File | Purpose |
|---|---|
| `Phase4_Independent_Audit_Response.md` | 12-point before/after + unresolved problems |
| `Revised_Urban_Pilot_Dataset.csv/.jsonl` | corrected 291-record dataset (extended schema) |
| `Revised_Urban_NER_BIO.jsonl` / `_CoNLL.txt` | corrected NER exports (whole-token, Unicode-aware) |
| `Revised_Intent_Taxonomy.json` | intents + separated backend action/capability/runtime + three capability axes (no `handle_unavailable_data`; new `compare_locations`) |
| `Capability_Registry.json` | single source of truth: per-intent research/integration/runtime axes + heat-API mapping (generated from the dataset) |
| `Heat_Scenario_API_Contract.md` | as-built HTTP contract of the heat scenario API (endpoints, params, response schema, errors, eligibility, validated vs experimental) |
| `Assistant_Heat_Integration_Spec.md` | design: BERT intent + BERT+CRF NER → heat API routing; verified API results → JO/PS Arabic with numbers unchanged |
| `Capability_Compatibility_Matrix.md` | three-axis summary + future compatibility (CRF/LSTM/BiLSTM-CRF/Arabic BERT/BERT+CRF, complaints/traffic/image, Streamlit, PyDeck) |
| `Revised_Entity_Schema.json` | Unicode tokenizer, whole-token clitic policy, explicit vs implicit, % vs pp |
| `Revised_Intent_Label_Map.json` | id/alias map |
| `Dataset_Coverage_Report.csv` | per-intent unique queries + independent leakage families; per-entity counts |
| `Revised_Dataset_Validation.py` (+ `_Report.json`) | independent validator (BIO→char reconstruction, cross-export, leakage integrity) |
| `Token_Alignment_Tests.py` | executable tokenizer/alignment tests (T6 gated on `transformers`) |
| `Revised_BERT_CRF_Architecture.md` | word-level CRF (fixes the `-100`-in-CRF issue) |
| `Revised_Preprocessing_Experiment_Plan.md` | P0–P4 controlled + S1 stemming; NER sequence-preserving |
| `Revised_Dialect_Response_Strategy.md` | response banks; Alexandria style, Maknuune lexicon, no JODA-MSA |
| `Revised_Image_Captioning_Plan.md` | Sentinel-2 vs street-level separated; real VLM+CNN experiment |
| `Reviewer1_Independent.xlsx`, `Reviewer2_Independent.xlsx` | blind, seed-free, independent annotation |
| `Adjudication_Workbook.xlsx` | disagreement resolution |
| `Annotation_Export.py` (+ `Annotation_Merge_Report.json`, `Approved_*`) | reproducible merge → BIO/CoNLL/CSV/JSONL (0 approved until humans review) |
| `Native_Speaker_Collection_Protocol.md` | Ammani JO + Palestinian collection, IAA gates |

## Reproduce
```powershell
cd D:\Dialect_Analysis\_dev
$env:PYTHONIOENCODING="utf-8"; python build_revision.py; python emit_taxonomy_schema.py; python build_revision_workbooks.py
cd D:\Dialect_Analysis\Phase4\Phase4_QA_Revision
$env:PYTHONIOENCODING="utf-8"; python Revised_Dataset_Validation.py; python Token_Alignment_Tests.py; python Annotation_Export.py
```

## Next (not in this phase)
Blind human review → clear IAA gates · native-speaker collection → scale up → train on Kaggle/Colab
against `leakage_group_id`-safe splits · then build the HTTP bridge per `Assistant_Heat_Integration_Spec.md`
(assistant → heat API; scenarios flip pending→integrated only once wired). G1/G2 scenario model is
confirmed and documented; **no integration, training, dataset expansion, Streamlit migration, or
heat-model/website change is done here.**
