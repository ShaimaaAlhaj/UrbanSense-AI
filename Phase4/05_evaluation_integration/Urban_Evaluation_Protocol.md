# Urban NLP Evaluation Protocol
### Amman Urban Digital Twin · Phase 4 · Task 12

The evaluation methodology for every component and for the end-to-end assistant. Defines
metrics, splits, baselines, agreement, and the **honesty checks** that are specific to this
project. **No model is evaluated here** (nothing is trained yet) — this is the protocol the
training/serving stage follows.

---

## 1. Data splits (leakage-safe, frozen)

- Split by **paraphrase_group_id** AND **conversation_id** (no group/conversation crosses a
  split). Pilot: 300 rows, 151 paraphrase groups, 10 conversations.
- Stratify by `domain` and `dialect_label`.
- Target 70/15/15 (train/val/test) at scale; **test is frozen** — never used to tune
  preprocessing, taxonomy, thresholds, or prompts (mirrors the Phase-3A JODA benchmark rule).
- Report all metrics as **mean ± std over ≥5 seeds** (small data → real variance, shown not
  hidden).

## 2. Per-task metrics

| Component | Primary | Secondary |
|---|---|---|
| **Intent classification** | macro-F1 | accuracy, weighted-F1, per-intent & per-dialect F1, routing precision, clarification/abstention rate |
| **NER / slot (BIO)** | entity-level F1 (`seqeval`, strict) | per-type F1, **named-entity vs slot** split, slot value-normalisation accuracy, invalid-sequence rate |
| **Dialect identification** | macro-F1 | per-dialect F1, confusion JO↔PS↔shared |
| **Geographic linking** | linking accuracy (cell/GAM) | refusal correctness, clarification rate |
| **Response generation** | human adequacy + dialect naturalness | groundedness (auto), refusal correctness |
| **Image attributes/caption** | per-attribute F1 | BLEU/ROUGE/CIDEr + human adequacy/fluency/dialect |

## 3. Baselines (the ladder)

- Intent/NER **floor:** majority class / TF-IDF+SVM / feature-CRF.
- **Mid:** BiLSTM, BiLSTM-CRF.
- **Ceiling:** MARBERTv2 (AraBERTv2, CAMeLBERT-DA).
- Also compare against the **current rule-based backend** (`arabic_nlp.parse`) — any ML
  model must beat the existing rules to justify deployment.

## 4. Capability-aware reporting (project-specific)

- Report **supported-intent** metrics separately from **planned-intent** metrics. The
  deployable headline number is the **supported** set (pilot: 134 supported, 14 partial,
  152 planned rows). Planned-intent accuracy measures *understanding*, not a deployable
  answer.

## 5. Honesty / grounding checks (must pass)

1. **No fabricated numbers:** 100% of numeric content in generated answers traces to a
   backend value (automatic bare-number check, same as `Dataset_Validation.py`).
2. **Refusal integrity:** NO_DATA / NOT_SUPPORTED / OUT_OF_SCOPE never become fabricated
   answers.
3. **Capability honesty:** planned modules are never scored as if deployed.
4. **Offset integrity:** predicted spans map to valid `user_query` offsets.

## 6. Inter-annotator agreement (gate before scale-up)

- Two native annotators (one JO, one PS) + adjudicator (workbook, Task 11).
- Targets: intent & domain Cohen's κ ≥ 0.75; dialect κ ≥ 0.70 (shared core lowers ceiling);
  entity spans token-level F1 ≥ 0.85.
- Log κ/α per batch; **do not scale the dataset until the pilot clears these.**

## 7. Error analysis (required deliverable when run)

- Confusion matrices (intent near-pairs; NER type confusions STREET↔LANDMARK,
  CELL_ID↔TOP_K).
- Per-dialect error breakdown (does the model fail more on PS or code-switch?).
- Qualitative dialect-naturalness review by native speakers.

## 8. Scope guard

No metrics are produced in this phase. Results tables (`*_Results.csv`) are created later on
Kaggle/Colab and are **never pre-filled**; fabricating evaluation metrics is forbidden.
