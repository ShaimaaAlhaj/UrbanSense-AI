# Dialect Response Generation Strategy
### Amman Urban Digital Twin · Phase 4 · Task 8

How the assistant turns a backend result into a **natural Jordanian/Palestinian Arabic**
reply — grounded, never fabricated. **Design + the existing template layer only; no
generative model is trained here.**

---

## 1. Principle: retrieve the number, generate the sentence

- The **value** (temperature, HPI, rank, count, image path) is **always** produced by the
  backend tool at inference time.
- The **sentence** is a dialect-aware wrapper around that value.
- The dataset stores **templates with placeholders** (`{observed_lst_c}`, `{cell_id}`,
  `{hpi_corrected}`, `{hpi_tier}`), never a memorised value — enforced by
  `Dataset_Validation.py` (0 templates with bare numeric answers; the fixed HPI "من 100"
  scale ceiling is the only allowed constant).

## 2. Three generation tiers (increasing capability)

| Tier | Method | Status | Risk |
|---|---|---|---|
| **T1 — Template fill** | fill the stored Arabic template with backend values | **supported today** (answer_formatter) | none (fully grounded) |
| **T2 — Template bank + dialect selection** | choose JO/PS/shared phrasing per `response_dialect` | design (this phase) | low |
| **T3 — Constrained LLM surface realisation** | small LLM rewrites a grounded T1 string into natural dialect, values pinned | planned | hallucination → mitigated by constraint (§4) |

The deployable path is **T1→T2**. T3 is future work with guardrails.

## 3. Dialect control

- `response_dialect ∈ {jordanian, palestinian, shared_levantine}` per record selects the
  phrasing register. Default = match the user's detected dialect; fall back to
  `shared_levantine` (the safe common core, Jaccard≈0.37 shared vocab from Phase-2).
- Template bank holds parallel phrasings, e.g.:
  - JO: «درجة حرارة الخلية {cell_id} حوالي {observed_lst_c} درجة.»
  - PS: «سخونة الخلية {cell_id} تقريبًا {observed_lst_c} درجة.»
  - shared: «حرارة سطح الخلية {cell_id}: {observed_lst_c}°م.»
- Never **force** JO/PS when the user wrote shared/MSA; mirror or stay neutral.

## 4. T3 guardrails (if/when a generative model is used)

1. **Value pinning:** numbers/ids/tiers are inserted post-generation from backend output;
   the model sees placeholders, not values, and the final string is checked to contain
   exactly the pinned values.
2. **Grounded-only:** the model may rephrase, not add facts. A post-check rejects any number
   not in the backend result (same bare-number check as the validator).
3. **Capability honesty:** planned-capability answers keep the "(مُخطَّط) …" framing.
4. **Refusal preservation:** NO_DATA / NOT_SUPPORTED / OUT_OF_SCOPE templates stay refusals;
   the model cannot upgrade a refusal into a fabricated answer.

## 5. Status & refusal templates (grounded)

Every intent carries status templates for OK / NO_DATA / NOT_SUPPORTED / OUT_OF_SCOPE /
CLARIFICATION_REQUIRED. Refusals state *why* (cell outside the 41 524-cell grid;
neighbourhood has no verified polygon; weather is out of scope for a historical-LST system)
— never an invented value.

## 6. Evaluation

- **Dialect naturalness & adequacy:** native JO/PS raters (automatic BLEU/ROUGE are weak for
  dialect — see `Urban_Evaluation_Protocol.md`).
- **Groundedness:** 100% of numeric content must trace to a backend value (automatic check).
- **Refusal correctness:** refusals must not leak fabricated data.

## 7. Scope guard

No generative model is trained or run in this phase. T1 already exists in the backend; T2 is
a template-bank design; T3 is planned with the guardrails above.
