# Capability & Future-Compatibility Matrix
### UrbanSense-AI · Amman Urban Digital Twin · Phase 4.1 · 2026-12-05

Two tables: (A) the **three capability axes** per intent group — the correction this phase applied;
(B) the **future compatibility** the revised dataset/taxonomy/registry preserve (audit item 7 + the
user's integration brief). Generated to match [`Capability_Registry.json`](Capability_Registry.json);
if the dataset changes, regenerate (`emit_taxonomy_schema.py`) and reconcile this file.

---

## A. Three-axis capability model (per intent group)

- **research_model_status** — built & validated in the original Amman heat-modeling project?
- **assistant_integration_status** — wired into the Arabic assistant backend yet?
- **assistant_runtime_capability** — can the assistant answer it *today*?

| Intent group (count) | research_model_status | assistant_integration_status | assistant_runtime_capability |
|---|---|---|---|
| LST/HPI/area/image/map retrieval — `get_cell_temperature`, `get_cell_hpi`, `rank_hottest_cells`, `rank_hpi_cells`, `get_area_average_temperature`, `explain_hpi`, `compare_locations`, `lookup_satellite_image`, `show_layer_on_map`, `show_locations_on_map` (10) | implemented | integrated | available |
| **Scenarios — `run_vegetation_scenario`, `compare_scenarios` (2)** | **implemented** (G1/G2 + cool-roof/pavement/custom in `engine.py`; 83,048 results; reproduced) | **pending** (HTTP bridge not built) | **currently_unavailable** |
| Future modules — `get_complaints_by_location`, `classify_complaint_category`, `get_traffic_status`, `analyze_uploaded_image`, `follow_up_question` (5) | not_implemented | planned | currently_unavailable |
| Dialog control — `out_of_scope`, `request_clarification` (2) | not_applicable | integrated | available |

**Totals (19 intents):** research implemented **12** / not_implemented 5 / not_applicable 2 ·
integration integrated **12** / pending **2** / planned **5** · runtime available **12** /
currently_unavailable **7**.

**Key correction:** scenarios are no longer labelled merely "planned". They are now explicitly
*research-implemented but assistant-integration-pending* — the per-record `backend_capability` stays
`planned` (correct from the assistant's current viewpoint), while the three new axes record that the
research model exists and reproduces. The per-record `runtime_status` (OK / NO_DATA / NOT_SUPPORTED /
PARTIAL_CLIENT_SIDE / NOT_IMPLEMENTED / UNSUPPORTED_INTERVENTION / OUT_OF_SCOPE) is unchanged and
separate — it is the data-level outcome of one query, not an integration state.

---

## B. Future-compatibility matrix (what the revised artifacts keep open)

### B.1 NLU model families (all consume the SAME frozen labels/splits)
| Family | How the dataset supports it | Design doc |
|---|---|---|
| Traditional CRF | token features + BIO tags; `Revised_Urban_NER_CoNLL.txt` | `Revised_Preprocessing_Experiment_Plan.md` |
| LSTM / BiLSTM | intent labels + token sequences; sequence-preserving preprocessing (P0–P4) | `Revised_Preprocessing_Experiment_Plan.md` |
| BiLSTM-CRF | BIO tags + `token_spans`; whole-token policy | `Revised_BERT_CRF_Architecture.md` |
| Arabic BERT (MARBERTv2 / AraBERTv2 / CAMeLBERT-DA) | intent classification; tashkeel kept in-word for WordPiece | `Revised_BERT_CRF_Architecture.md` |
| **BERT + CRF** | word-level CRF: subwords pooled to word level **before** CRF (no `-100` inside CRF); `T6` subword round-trip gated on `transformers` | `Revised_BERT_CRF_Architecture.md` |

All share leakage-safe splits by `leakage_group_id` (244 families) + `paraphrase_group_id`; IAA gates
(intent/domain κ≥0.75, dialect κ≥0.70, entity token-F1≥0.85) before scale-up.

### B.2 Domain modules (taxonomy/entity slots already reserved)
| Module | Status (axes) | Reserved in dataset |
|---|---|---|
| Citizen complaints | not_implemented / planned / currently_unavailable | intents `get_complaints_by_location`, `classify_complaint_category`; entity `COMPLAINT_CATEGORY`; `LANDMARK` examples |
| Traffic analysis | not_implemented / planned / currently_unavailable | intent `get_traffic_status`; entity `TRAFFIC_INDICATOR`; `TIME_REFERENCE`, `LANDMARK` |
| Image captioning | partial (Sentinel-2 retrieval) → planned (captioning) | intent `analyze_uploaded_image`; `IMAGE_REFERENCE`; two-modality plan in `Revised_Image_Captioning_Plan.md` |

### B.3 Delivery / visualization
| Target | Compatibility | Basis |
|---|---|---|
| Streamlit | preserved; **not migrated this phase** | realizer + HTTP client are UI-agnostic (`Assistant_Heat_Integration_Spec.md` §5) |
| PyDeck interactive GIS maps | preserved | `POST /api/scenario` already returns per-cell **GeoJSON FeatureCollection** with `cell_id`, `lst_after`, `eligible`, `modified` — ready for a PyDeck `GeoJsonLayer`/`PolygonLayer`; `visualization_action` slot in the dataset drives map focus/highlight |

---

## C. Constraints honored
No heat model/website/assistant/raw data modified; no bridge implemented; no models trained; no dataset
expansion; no Streamlit migration. The matrix is generated from the revised pilot so it cannot drift
from the data. Next: independent dataset review + blind human annotation.
