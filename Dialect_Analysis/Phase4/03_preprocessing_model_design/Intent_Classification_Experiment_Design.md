# Intent Classification Experiment Design
### Amman Urban Digital Twin · Phase 4 · Task 6

Design for the intent classifier — the router that maps a Jordanian/Palestinian Arabic
query to one of **19 intents** across 9 domains, which then selects the backend tool.
**No training in this phase.**

---

## 1. Label space

- 19 intents (`Intent_Label_Map.json`), grouped in 9 domains
  (`Urban_Intent_Taxonomy.json`). Canonical UPPER aliases in the label map.
- Realised pilot distribution is **imbalanced** (supported heat/HPI/map intents are dense;
  planned intents thinner) — macro-F1 is the primary metric, not accuracy.
- `intent_secondary` exists for dual-ask queries (5 pilot rows) → **primary** label is the
  single-label target; multi-label is a planned extension (§6).

## 2. Model ladder

| Tier | Model | Role |
|---|---|---|
| Floor | **TF-IDF + Linear SVM** (word 1–2 + char 3–5 n-grams) | strong, cheap baseline |
| | Logistic Regression / linear SVM one-vs-rest | comparison |
| Mid | **BiLSTM** (+char) | see LSTM doc |
| Ceiling | **MARBERTv2** sequence classification (AraBERTv2, CAMeLBERT-DA alternates) | best expected |

## 3. Features / inputs

- TF-IDF: word (1–2) + char (3–5) n-grams; char n-grams matter for dialect spelling and
  code-switch. Preprocessing E2/E3/E4 ablated (linear models like folding).
- Transformers: raw `user_query` (E1/E2) — **do not** fold (keeps dialect signal).
- Optional hand feature for linear model: presence of cell keyword, ranking word, map word,
  weather/current word (the same cues `arabic_nlp.py` uses) — ablate.

## 4. Protocol

- Leakage-safe split by paraphrase group + conversation id; stratify by domain + dialect.
- Preprocessing fit on **train only**.
- 5 seeds, report mean ± std.
- Calibrated confidence: expose a **CLARIFICATION_REQUIRED fallback** when top-1 prob < τ
  (tuned on val) → routes to `request_clarification` instead of a wrong tool. This mirrors
  the backend's existing clarification path.

## 5. Experiments

1. Model ladder: SVM vs BiLSTM vs MARBERTv2 (+ alternates).
2. Preprocessing E1–E4 per family (`Preprocessing_Experiment_Plan.md`).
3. Char n-grams on/off (linear).
4. Per-dialect breakdown: does the transformer close the JO/PS vs MSA gap?
5. Confidence threshold τ sweep (precision of routing vs clarification rate).
6. Confusion analysis on near pairs: `get_cell_temperature`↔`get_cell_hpi`,
   `rank_hottest_cells`↔`rank_hpi_cells`, `out_of_scope`↔`handle_unavailable_data`.

## 6. Metrics

- **Macro-F1** (primary), accuracy, weighted-F1.
- Per-intent and per-dialect F1.
- Routing precision (did the predicted intent map to the right tool) and
  clarification/abstention rate.
- **Capability-aware reporting:** separate scores for `supported` vs `planned` intents —
  the deployable number is the supported-intent macro-F1.

## 7. Integration contract

Predicted intent → `expected_tool` (taxonomy) → backend function. The classifier **only
chooses the tool**; it never produces the numeric answer (that is retrieved). Low confidence
→ clarification, never a guess.

## 8. Scope guard

No fine-tuning or metrics here. Training runs later on Kaggle/Colab against the frozen
splits; results reported as `Intent_Results.csv` (never pre-filled).
