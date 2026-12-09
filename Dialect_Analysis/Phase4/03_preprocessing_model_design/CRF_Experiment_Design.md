# CRF Experiment Design (standalone + BERT-CRF)
### Amman Urban Digital Twin · Phase 4 · Task 6

Experimental design for the Conditional Random Field sequence labeller — both a
**classic feature-CRF baseline** (CPU-friendly, fits the 8 GB machine's successor runs on
Kaggle) and the **BERT-CRF** head from `BERT_CRF_Architecture.md`. **No training here.**

---

## 1. Two CRF variants

| Variant | Features | Why |
|---|---|---|
| **C1 — Feature CRF** (`sklearn-crfsuite`) | hand-crafted token features (below) | strong, cheap NER baseline; no GPU; interpretable transitions |
| **C2 — BERT-CRF** | BERT embeddings + CRF | main model (see architecture doc) |

C1 is the baseline C2 must beat to justify a transformer.

## 2. Feature template (C1)

Per token *t* (window ±2):

- surface form, lowercased Latin form;
- is_digit (Western/Arabic-Indic), is_punct, is_latin, word length;
- prefixes/suffixes (1–3 chars) — captures clitics (`ال`, `بـ`) and morphology;
- shape (digit-run / arabic-word / latin-word / other);
- gazetteer flags: in KNOWN_NEIGHBOURHOODS, in GAM aliases, in intervention lexicon,
  in map-layer lexicon (from `Urban_Entity_Schema.json` controlled values);
- bias + BOS/EOS markers.

Transitions: default L-BFGS; c1/c2 regularisation tuned on val.

## 3. Data & splits

- `Urban_NER_CoNLL.txt` (300 sentences, 1 864 tokens) → leakage-safe split by paraphrase
  group + conversation id.
- Label set: 31 BIO (`Entity_Label_Map.json`).
- 5 seeds; report mean ± std (small data).

## 4. Experiments

1. **C1 vs C2** — feature-CRF vs BERT-CRF (headline).
2. C1 feature ablation: −gazetteer, −affix, −shape (which features carry it).
3. C2 CRF vs softmax (from architecture doc).
4. Regularisation sweep for C1 (c1 ∈ {0, 0.1, 1}, c2 ∈ {0.1, 1}).
5. Preprocessing E1/E2 for both.

## 5. Metrics

- Entity-level P/R/F1 (`seqeval`), per-type F1, slot-value accuracy.
- Invalid-sequence rate (should be ~0 with CRF; compare to softmax).
- Named-entity vs slot breakdown (two consumer families).

## 6. Expected role in the system

The CRF baseline doubles as a **fast fallback** NER for the live assistant if the
transformer is too heavy to serve; both feed the same backend resolver. Nothing is trained
or served in this phase — this is the design the GPU notebook implements.

## 7. Deliverable when run (later)

`CRF_Results.csv` (empty until real runs; never pre-populated). Model card records chosen
variant, features, preprocessing config, and per-type F1 with variance.
