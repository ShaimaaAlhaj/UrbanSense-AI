# Assistant ↔ Heat API — Integration Specification (design only)
### UrbanSense-AI · Amman Urban Digital Twin · Phase 4.1 · 2026-12-05

**Scope.** How the future Arabic NLU stack (BERT intent classifier + BERT+CRF entity extractor) will
route scenario/retrieval requests to the **existing** heat API over HTTP, and how **verified** API
results become natural Jordanian/Palestinian Arabic **without altering any numeric value**.

> **Design only — NOT implemented in this phase.** No bridge is built, no model is trained, no heat
> code/website/assistant is modified, the dataset is not expanded. This specifies the target so the
> Phase 4.1 dataset, taxonomy and [`Capability_Registry.json`](Capability_Registry.json) are
> coherent with it. Architecture is **HTTP (user-chosen)**: the assistant calls the heat service; it
> does **not** import `engine.py` or duplicate the model/results. Contract reference:
> [`Heat_Scenario_API_Contract.md`](Heat_Scenario_API_Contract.md).

---

## 1. Request pipeline (end to end)

```
Arabic query
  │
  ├─▶ [1] Preprocess (Unicode-aware normalize+tokenize; tashkeel kept in-word)   ← Revised_Entity_Schema.json
  │
  ├─▶ [2] Intent classifier  → intent_primary (+ confidence)                     ← Revised_Intent_Taxonomy.json
  │        (TF-IDF+SVM / BiLSTM / Arabic-BERT / BERT+CRF-joint)
  │
  ├─▶ [3] Entity extractor (BERT+CRF, word-level) → BIO tags → spans → slots     ← Revised_Urban_NER_BIO.jsonl
  │        pool subwords→word BEFORE CRF; clitics kept in span, value canonicalized
  │
  ├─▶ [4] Capability gate (Capability_Registry.json)
  │        research_model_status / assistant_integration_status / assistant_runtime_capability
  │        ├── integrated+available  → call assistant backend (heat_retrieval.*) as today
  │        ├── pending (scenarios)   → call HEAT API over HTTP  (this spec)
  │        └── planned (complaints/traffic/vision) → honest "not available yet" Arabic reply
  │
  ├─▶ [5] Argument mapper: entities/slots → API request body (type/scope/bounds/parameters)
  │
  ├─▶ [6] HTTP call to heat API (POST /api/eligibility pre-check → POST /api/scenario)
  │
  └─▶ [7] Response → Arabic realizer (numbers passed through verbatim)           ← §4
```

Steps [2]/[3] can be two models or one joint BERT+CRF (intent head + token-CRF head); the contract
with downstream code is identical — see [`Revised_BERT_CRF_Architecture.md`](Revised_BERT_CRF_Architecture.md).

---

## 2. Capability gate (the whole point of this phase)

The gate reads `Capability_Registry.json` by `intent_primary`:

| intent group | research | integration | runtime | action |
|---|---|---|---|---|
| LST/HPI/image/area/map retrieval (12) | implemented | integrated | available | existing assistant backend |
| `run_vegetation_scenario`, `compare_scenarios` | **implemented** | **pending** | **currently_unavailable** | **HTTP → heat API (future)**; until the bridge ships, reply honestly that scenarios aren't runnable in the assistant yet |
| complaints / traffic / image-analysis / follow-up (5) | not_implemented | planned | currently_unavailable | honest "planned, not built" Arabic reply |
| `out_of_scope`, `request_clarification` | n/a | integrated | available | dialog control |

The gate guarantees the assistant **never fabricates a scenario result** while integration is pending.

---

## 3. Argument mapping: NLU → heat API body

Entity/slot → request field. Slots use the canonical `value` (clitics stripped), never the raw surface.

| NLU slot (entity type) | → heat API | notes |
|---|---|---|
| `scenario_id` = `G1` | `type:"trees"`, `parameters.tree_increase_pp = 3` | G1 ≡ +3pp (preserved definition) |
| `scenario_id` = `G2` | `type:"trees"`, `parameters.tree_increase_pp = 6` | G2 ≡ +6pp |
| `percentage_point_change` `+Npp` | `parameters.tree_increase_pp = N` | pp, **not** `%`; distinct from PERCENTAGE |
| `intervention_type` = vegetation | `type:"trees"` | cool_roofs→`cool-roofs`; shading/water_features → unsupported (honest refusal) |
| `cell_id` | `scope:"area"`, tight `bounds` around that cell | no per-cell-id route (see contract §1) |
| `area`/`neighborhood` | `scope:"area"` + resolved `bounds`, **or** `scope:"all"` | neighborhood polygon resolution is itself `NOT_SUPPORTED` today → honest reply |
| none / whole city | `scope:"all"` | |

`compare_scenarios` (e.g. "قارن G1 وG2 للخلية 10432") → **two** `POST /api/scenario` calls (G1 then G2)
over the same `bounds`, differenced in the realizer. Pre-flight every scenario call with
`POST /api/eligibility` so an ineligible selection yields the **real** exclusion reason, not a fake number.

**Validation parity:** the mapper must respect the API's own limits (increment ranges, `treated_fraction_pct`
required, strict booleans, `scope:"area"`⇒`bounds`). Out-of-range or missing slots → ask the user
(`request_clarification`) rather than send a request the API will 400.

---

## 4. Verified API results → natural JO/PS Arabic (numbers never altered)

**Hard rule:** the realizer is a **template filler**, not a calculator. Every number
(`lst_after`, `delta_lst`, cooling, counts, areas, thresholds, `hpi`) is inserted **verbatim** as a
`{placeholder}` from the parsed JSON — never rounded, re-scaled, converted, summed, or "tidied" in the
realizer. Any arithmetic (e.g. cooling = `−delta_lst`, or a G1↔G2 difference) is read from a field the
**engine already computed** where one exists; where the realizer must subtract two engine values it does
so once, shows the operands, and labels it. Rounding/units are whatever the API returned.

Pipeline for a verified result:
1. Parse the JSON (contract §2.4). Extract only the fields the template needs.
2. Choose a **response bank** template keyed by `(intent, runtime outcome)` — success, `no_eligible_cells`,
   `NO_DATA`, `NOT_SUPPORTED`, experimental-caveat (pavement/custom).
3. Fill `{placeholders}` with the raw values. Dialect realized per `response_dialect`
   (jordanian / palestinian / shared_levantine), per
   [`Revised_Dialect_Response_Strategy.md`](Revised_Dialect_Response_Strategy.md).
4. Attach mandatory caveats: model disclaimer (`scenario_meta.disclaimer`); "exposure context, not a
   health claim" for population; "experimental / not validated" for `pavement`/`custom`; "(planned, not
   yet runnable in the assistant)" while integration is pending.

Illustrative templates (synthetic, unverified — placeholders only, no baked-in numbers):

```
# G1 success (jordanian)
سيناريو G1 (زيادة الغطاء الشجري +{tree_pp} نقاط) للخلية {cell_id}:
الحرارة المتوقعة {lst_after}°م مقابل {lst_baseline}°م، أي تبريد {cooling}°م.   (نموذج تنبؤي؛ {disclaimer})

# not eligible (palestinian)
الخلية {cell_id} مش ضمن خلايا التدخّل المؤهّلة ({exclusion_reason})؛ ما في نتيجة تبريد محسوبة إلها.

# scenarios pending integration (shared_levantine)
سيناريوهات التشجير (G1/G2) محسوبة في نموذج الحرارة بس لسا مش موصولة بالمساعد — بينفّذها الباحث على الخادم.
```

The last template is what the assistant returns **today** (integration pending); the first two are the
target once the HTTP bridge ships.

**Number-fidelity check (future test).** A realizer unit test asserts every numeric substring in the
Arabic reply appears identically in the source API JSON (set-equality of extracted number tokens),
blocking any silent transformation.

---

## 5. Compatibility & non-goals

- Works with any intent model (TF-IDF+SVM, LSTM/BiLSTM, BiLSTM-CRF, Arabic BERT, joint BERT+CRF) — the
  gate/mapper/realizer only consume `intent_primary` + typed slots. See
  [`Capability_Compatibility_Matrix.md`](Capability_Compatibility_Matrix.md).
- UI-agnostic: the same HTTP client serves a Streamlit front-end or PyDeck map layer (the API already
  returns per-cell GeoJSON + `cell_id`, ready for a PyDeck `GeoJsonLayer`/`PolygonLayer`).
- **Non-goals (this phase):** no bridge code, no trained models, no heat-model/website/assistant edits,
  no dataset expansion, no Streamlit migration. Stop after documentation for independent dataset review
  and human annotation.
