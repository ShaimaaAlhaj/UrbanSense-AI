# BERT + CRF Architecture (NER / Slot Filling)
### Amman Urban Digital Twin · Phase 4 · Task 6

Architecture spec for the token-labelling model: an Arabic BERT encoder with a linear-chain
CRF decoding head over the 31-label BIO set. **Design only — not trained in this phase.**

---

## 1. Model stack

```
user_query (raw, dialect-preserving)
   │  sub-word tokenizer (offsets)           ← Token_Alignment_Strategy.md
   ▼
Arabic BERT encoder  (MARBERTv2 primary; AraBERTv2 / CAMeLBERT-DA as alternates)
   │  contextual embeddings  h_1..h_n  (768-d)
   ▼
Dropout (0.1–0.3)
   ▼
Linear  768 → 31   (emission scores per token)
   ▼
Linear-chain CRF   (learns B/I/O transition constraints)
   ▼
Viterbi decode → per-token BIO → collapse to word level → char spans
```

## 2. Why CRF on top of BERT

- BERT labels tokens fairly independently; a **CRF** models **label transitions**, so it
  learns hard IOB2 constraints (no `I-STREET` after `O`; no `I-CELL_ID` after `B-STREET`).
- On **small data** (pilot→few-k) the CRF's structural prior reduces invalid sequences and
  usually lifts entity-level F1 over a softmax head — this is exactly the ablation (§6).
- Transition matrix can be **hard-masked** to forbid impossible transitions (e.g. any
  `O→I-*`), encoding the IOB2 rules the validator already enforces on gold.

## 3. Label space

- 31 BIO labels from `Entity_Label_Map.json` (15 entity types × B/I + O).
- CRF transition matrix: 31×31 (+ start/end). Impossible transitions initialised to −∞.

## 4. Training configuration (for the external GPU notebook)

| Hyperparameter | Default | Ablate |
|---|---|---|
| encoder | MARBERTv2 | AraBERTv2, CAMeLBERT-DA |
| max length | 64 tokens | 96 |
| batch size | 16 | 8/32 |
| LR (encoder) | 2e-5 | 1e-5, 3e-5 |
| LR (CRF head) | 1e-3 | — |
| epochs | 10–20 + early stop on val entity-F1 | — |
| dropout | 0.1 | 0.3 |
| subword label scheme | first-subword (−100 on rest) | propagate-I |
| seeds | 5 (report mean ± std) | — |

- Freeze preprocessing/vectoriser fit on **train only**.
- Class imbalance: `O` dominates (1 411 / 1 864 tokens ≈ 76%); use CRF (handles it) and
  report **per-type** F1, not just micro.

## 5. Outputs & evaluation

- Entity-level precision/recall/F1 via `seqeval` (strict span match).
- Per-type F1 (named-entity types and slot types reported separately — see
  `Urban_Evaluation_Protocol.md`).
- Slot value-normalisation accuracy (does `٧١١٩٨` resolve to `71198`).
- Report a confusion-prone pair matrix (STREET↔LANDMARK, CELL_ID↔TOP_K).

## 6. Ablations

1. **CRF vs no-CRF** (softmax head) — the headline comparison.
2. Encoder: MARBERTv2 vs AraBERTv2 vs CAMeLBERT-DA.
3. Preprocessing E1/E2 (per `Preprocessing_Experiment_Plan.md`) — raw vs clean.
4. Subword label scheme: first-subword vs propagate-I.

## 7. Serving note (later)

At inference the model proposes spans; **values are still resolved by the backend**
(cell against the 41 524-cell grid, area → GAM, neighbourhood → NOT_SUPPORTED). The NER
model never invents a backend result. See `Geographic_Entity_Linking_Strategy.md`.

## 8. Scope guard

No fine-tuning, no weights, no metrics are produced in this phase. Training runs on
Kaggle/Colab against the frozen Phase-4 splits.
