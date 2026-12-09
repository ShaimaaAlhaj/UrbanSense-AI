# System Architecture — Amman Urban Digital Twin
### UrbanSense-AI · Phase 4 · Task 13

How the Phase-4 NLP dataset and the planned models fit into the **existing** running
system, and where the future ML components plug in. Grounded in a read-only inspection of
the live backend and web layer; **nothing in the running system was modified.**

---

## 1. Current system (what runs today)

```
Browser  (approved index.html chat UI + Leaflet map)
   │  HTTP (JSON)
   ▼
D:\Amman_Urban_Assistant_Web\api.py        ← stdlib http.server bridge (gzip-safe)
   │
   ▼
backend\arabic_nlp.py   anlp.parse(text)    ← RULE-BASED NLU (stateless, per query)
   │   • INTENTS, GAM_ALIASES, KNOWN_NEIGHBOURHOODS
   │   • dialect-aware keyword/negation/question-word banks
   ▼
backend\query_router.py  handle(parsed)      ← routes intent → tool
   │
   ▼
backend\heat_retrieval.*                      ← reads Heat_Integration_2026 (READ-ONLY)
   │   get_lst_by_cell / top_lst_cells / get_hpi_by_cell / hpi_ranking /
   │   lst_by_area(GAM) / get_image_by_cell
   ▼
backend\answer_formatter.py  presentation()   ← Arabic templates + map_action
   │   (HPI_CAVEAT_AR, HPI_TIER_AR, per-reply map highlights)
   ▼
JSON reply  { text_ar, map_action, cells/layer }  → UI renders answer + map
```

- NLU today is **rule-based and stateless** (no conversation memory). Numbers come only from
  `heat_retrieval` over the read-only heat data. Refusals are grounded (NO_DATA /
  NOT_SUPPORTED / OUT_OF_SCOPE).

## 2. Where Phase-4 ML plugs in (planned, non-destructive)

```
                 ┌─────────────────────────── Phase-4 models (future, Kaggle/Colab-trained) ──────────────────────────┐
query ─▶ preprocessing ─▶ [Intent classifier] ─▶ intent ─▶ query_router (UNCHANGED contract)
                       └▶ [NER/slot (BERT-CRF)] ─▶ entities ─┘        │
                                                                      ▼
                                              heat_retrieval / planned modules (UNCHANGED)
                                                                      │
                                              backend values ─▶ [Dialect response generator] ─▶ Arabic reply
```

- The ML intent classifier and NER model **replace the rules incrementally**, emitting the
  **same** `intent` + `entities` the router already consumes — a drop-in behind the existing
  `query_router.handle()` contract. The router, retrieval, and data stay untouched.
- Low-confidence intent → `CLARIFICATION_REQUIRED` (existing path), never a wrong tool.
- Response generator is a template layer today (T1); dialect template bank (T2) and
  constrained LLM realisation (T3) are future, value-pinned.

## 3. Module status map

| Module | Today | Phase-4 role |
|---|---|---|
| Heat LST / HPI retrieval | ✅ supported | unchanged data source |
| Satellite patch by cell | ✅ supported | feeds image module |
| GIS map actions | ✅ supported | unchanged |
| Geographic linking | ✅ cell/GAM; neighbourhood = grounded refusal | NER → resolver contract (Task 7) |
| Intent / NER models | rule-based | ML models trained later on frozen splits |
| Mitigation scenarios | ❌ planned | dataset + NLU understanding only |
| Citizen complaints | ❌ planned | dataset + classification design |
| Traffic / transportation | ❌ planned | dataset + NLU design |
| Uploaded-image analysis / captioning | ❌ planned | CV design (Task 9) |
| Multi-turn context | ❌ planned (stateless now) | conversation-aware dataset present |

## 4. Data & artifact flow (this phase)

```
D:\Dialect_Datasets (RAW, read-only) ─▶ Preprocessing_Pipeline.py ─▶ D:\Dialect_Analysis\processed
                                                                           │
Phase4\02_pilot_annotation  ◀── build_pilot_dataset.py + build_phase4_data.py
   pilot CSV/JSONL · NER BIO/CoNLL · intent CSV · label maps
   │
   ├─ validated by Phase4\05_evaluation_integration\Dataset_Validation.py (PASS)
   ├─ reviewed in Urban_Annotation_Workbook.xlsx  (2 reviewers + adjudicator)
   └─ consumed later by Kaggle/Colab training notebooks (NOT in this phase)
```

## 5. Deployment & resource notes

- Local machine is **8 GB RAM** → all Phase-4 tooling is stdlib/memory-lean; **model
  training is offloaded** to Kaggle/Colab (GPU). Serving a transformer locally may need a
  distilled model or the CRF/feature-CRF fallback (fast, CPU).
- The web bridge (`api.py`) is stdlib `http.server` with a gzip fix for large Windows
  responses; the ML path must preserve this response contract.

## 6. Non-functional guarantees (unchanged)

- Read-only heat data; grounded answers; honest refusals; no fabricated locations/numbers;
  capability honesty surfaced to the user.

## 7. Scope guard

Architecture/design only. No code in the running backend, website, chatbot, heat model, or
raw datasets was modified in Phase 4.
