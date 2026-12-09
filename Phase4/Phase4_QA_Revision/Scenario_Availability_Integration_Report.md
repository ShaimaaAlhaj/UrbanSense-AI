# G1/G2 Scenario — Availability & Integration Report
### UrbanSense-AI · Amman Urban Digital Twin · 2026-12-05

**Purpose:** locate the previously-developed greening-scenario work (Phase 8B v2), verify it,
and classify it into (1) implemented in the research model, (2) accessible through the smart
assistant, (3) still requiring integration. **Read-only inspection — no engine rebuilt, no
heat model/website/dataset modified. All Phase 4.1 deliverables preserved.**

> **Correction to the Phase 4.1 finding.** Phase 4.1 reported "the accessible heat project
> does not implement a G1/G2 canopy engine." That was **scope-limited and wrong**: I searched
> the *assistant* backend (`D:\Amman_Urban_Assistant_Web`), the integration project
> (`D:\UrbanSense_Imagery\Heat_Integration_2026`) and `…\nlp project`, but **not** the heat
> **website** project at `C:\Users\Dell\Desktop\Amman-Heat-Website`. The G1/G2 engine, model
> and results **do exist** there, fully, and reproduce. Corrected below.

---

## 0. Files requested — ALL FOUND (nothing missing)

All under `C:\Users\Dell\Desktop\Amman-Heat-Website\` (the original heat website/modeling project):

| Requested file | Location | Status |
|---|---|---|
| `Refined_Greening_Scenario_Results.csv` | `backend_inputs/scenario_reference/` | ✅ 83,048 rows × 25 cols |
| `Urban_Greening_Eligibility.csv` | `backend_inputs/scenario_reference/` | ✅ 41,524 rows × 16 cols |
| `Refined_Greening_Summary.csv` | `backend_inputs/scenario_reference/` | ✅ 3 rows (G1, G2, C3_phase8) |
| `Refined_Scenario_Config.json` | `backend_inputs/scenario_reference/` | ✅ Phase "8B v2" config |
| `final_xgboost_model.json` | `backend_inputs/model/` | ✅ md5 `65fcc5a4…32ff` |
| `Final_Predictor_Order.txt` | `backend_inputs/model/` | ✅ 12 predictors |
| `Phase4_Extended_Dataset.csv` | `backend_inputs/data/` (also `raw_data/phase4a_outputs/`) | ✅ |
| `Final_Baseline_LST_Predictions.csv` | `backend_inputs/data/` (also `data/`) | ✅ 41,524 cells |
| `backend/engine.py` | `backend/` | ✅ has `_make_scenario`, `_compute_core`, `_compute_core_custom` |
| `backend/reproduce_check_report.txt` | `backend/` | ✅ **RESULT: ALL CHECKS PASSED** |
| `backend_inputs/scenario_reference/` | — | ✅ present (+ `Corrected_Multivariate_Support.csv`, `Nonmonotonic_Response_Diagnostics.csv`) |

Also present: `backend_inputs/notebooks/08B_refined_urban_greening_scenario_v2.ipynb` (the Phase
8B v2 source), `Final_Model_Card.txt`, `Final_Model_Metadata.json`,
`Final_Residual_Trend_Coefficients.csv`, and the FastAPI service `backend/app.py`.

---

## 1. Implemented & evaluated in the ORIGINAL research model ✅

Location: `C:\Users\Dell\Desktop\Amman-Heat-Website` (NOT the assistant).

- **Grid & model:** 41,524 cells (100 m). Trained **XGBoost** LST predictor
  (`final_xgboost_model.json`, 12 predictors: ndvi, ndbi, elevation, slope, built_up_fraction,
  tree_fraction, bare_fraction, aspect_sin/cos, albedo, built_up_wc2021, building_height_ghsl2018).
  **Reproducible:** `reproduce_check_report.txt` → ALL CHECKS PASSED; fresh predict vs saved
  `predictor_model_lst_c` matches to **1.9×10⁻⁶ °C**.
- **Scenarios (config-defined, Phase 8B v2):**
  - **G1** = tree canopy **+3 percentage points**; **G2** = **+6pp**.
  - NDVI coupling: `ΔNDVI = 0.31165 × Δtree`; constraint `tree ≤ 1 − built_up_wc2021`, never
    decrease; residual trend fixed (baseline-only). Only ndvi + tree_fraction change.
- **Eligibility** (`Urban_Greening_Eligibility.csv`, all 41,524 cells): **2,289 eligible**
  greening-candidate cells; exclusions — not_hot20 33,219 · urban-context(B) 5,343 ·
  not-fully-sealed(C1) 416 · bare-dominated(C2) 138 · slope(C3) 31 · already-tree-covered(D) 88.
  Rules: hot20 threshold ≈47.15 °C, urban built ≥0.25, max built 0.9, max bare 0.5, max slope
  15°, max existing tree 0.1.
- **Results** (`Refined_Greening_Scenario_Results.csv`, **83,048 = 41,524 × {G1,G2}**):
  per-cell `baseline_corrected_lst_c`, `scenario_corrected_lst_c`, **`delta_lst_c`**,
  **`cooling_c`**, support class, kNN distance, and a `warning_nonmonotonic_G2_lt_G1` diagnostic.
- **Evaluated effect** (`Refined_Greening_Summary.csv`, actual stored values — not fabricated):
  on the 2,289 modified cells, mean cooling **G1 ≈ 0.37 °C**, **G2 ≈ 0.57 °C**
  (hotspot-10 mean Δ: G1 −0.07 °C, G2 −0.11 °C). A third row `C3_phase8` (a combined/pavement
  variant, 8,224 cells, ~1.79 °C) also exists.
- **Engine** (`backend/engine.py`): `_make_scenario()`, `_compute_core()`,
  `_compute_core_custom()` (combined tree + cool-roof), `run_custom_scenario()`,
  `run_scenario_with_suggestions()`, `run_custom_combined_scenario_with_suggestions()`,
  `eligibility_breakdown()`, non-monotonic diagnostics, recommendations. Supports **dynamic
  increments** (any pp, capacity-capped) and additional **cool-roof / pavement** scenarios —
  i.e. more than just G1/G2.
- **Served** by the heat website's FastAPI (`backend/app.py`): `POST /api/scenario`,
  `POST /api/eligibility`, `POST /api/population`, `GET /api/policy`, `GET /api/health`.

**→ G1/G2 are real, implemented, evaluated, reproducible, and live in the heat website.**

## 2. Accessible through the SMART ASSISTANT backend ❌ (none yet)

Location: `D:\Amman_Urban_Assistant_Web\backend` — files: `arabic_nlp.py`, `query_router.py`,
`answer_formatter.py`, `config.py`, `image_loader.py`. **No `engine.py`, no scenario route, no
greening code** (grep: 0 hits beyond the unrelated HPI *population*-exposure text). The Arabic
assistant can currently answer only **LST / HPI / satellite-image / area (GAM)** retrieval. It
**cannot run G1/G2** today. This is exactly why the Phase 4.1 pilot marks scenario intents
`planned` — which is **correct from the assistant's viewpoint**.

## 3. Still requiring INTEGRATION 🔧 (not built here)

To make the assistant answer "شغّلي G1 للخلية ١٠٤٣٢" / "قارن G1 وG2":

1. **Bridge** the assistant's `query_router` to the research engine — either in-process
   `import engine; engine.run_scenario_with_suggestions(increment_pp, bounds)` or an HTTP call
   to the heat website's `POST /api/scenario`. (No new engine; reuse the existing one.)
2. **Map** Phase 4.1 NLU → engine params: intent `run_vegetation_scenario`/`compare_scenarios`;
   entities `scenario_id`(G1/G2), `intervention_type`(vegetation), `percentage_point_change`
   (+3pp/+6pp), `cell_id` → `increment_pp` + cell selection/bounds.
3. **Eligibility handling:** if the cell is not in the 2,289 eligible set, return the real
   exclusion reason (not_hot20 / urban-context / sealed / bare / slope / already-treed) — not a
   fabricated cooling number.
4. **Arabic response templates** for scenario results: baseline vs scenario LST, `delta_lst_c`,
   `cooling_c`, eligibility — with `{placeholders}` filled from the engine (numbers never stored).
5. **Capability re-labeling** (data): once bridged, the pilot's scenario records move from
   `planned` (assistant) to `supported` with `runtime_status=OK`, backed by the research engine.

**Nothing in this step is done yet**; it is the integration gap between two existing projects.

---

## Summary table

| Aspect | Research model (heat website) | Smart assistant backend |
|---|:--:|:--:|
| XGBoost LST model | ✅ reproduced | ❌ |
| G1 (+3pp) / G2 (+6pp) | ✅ 83,048 results | ❌ |
| Eligibility (2,289 cells) | ✅ | ❌ |
| Scenario engine (`engine.py`) | ✅ `_make_scenario`/`_compute_core`/`_compute_core_custom` | ❌ |
| API endpoint | ✅ `/api/scenario` | ❌ none |
| Cool-roof / pavement / custom pp | ✅ | ❌ |

## What you need to provide (if anything)
**Nothing is missing** — all requested files are present and verified. The only open item is a
**decision**: whether (and how — in-process import vs HTTP) to integrate the existing research
engine into the Arabic assistant. If you want the pilot's scenario records re-labeled from
`planned` to `supported` to reflect the research model (while keeping them `planned` until the
assistant bridge exists), say so and I will update the Phase 4.1 dataset accordingly.

## Update (2026-12-05) — capability correction applied
The decision in step 5 was made: **HTTP API-based integration**. The Phase 4.1 records now carry three
capability axes (`research_model_status` / `assistant_integration_status` / `assistant_runtime_capability`)
so G1/G2 read as **research-implemented but assistant-integration pending → currently_unavailable**,
rather than a flat "planned". The heat API contract and the integration design are now documented in
[`Heat_Scenario_API_Contract.md`](Heat_Scenario_API_Contract.md),
[`Assistant_Heat_Integration_Spec.md`](Assistant_Heat_Integration_Spec.md),
[`Capability_Registry.json`](Capability_Registry.json) and
[`Capability_Compatibility_Matrix.md`](Capability_Compatibility_Matrix.md). The G1/G2 definitions,
eligibility rules, model config and 83,048 results remain **untouched** in the heat website project.

## Constraints honored
No engine rebuilt; no heat model/website/assistant/raw data modified; no training, no dataset
expansion, no Streamlit; Phase 4.1 deliverables untouched. Stored summary values are read from
the existing result files, never fabricated.
