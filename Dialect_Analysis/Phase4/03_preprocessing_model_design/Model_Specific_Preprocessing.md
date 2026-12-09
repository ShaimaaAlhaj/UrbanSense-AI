# Model-Specific Arabic NLP Preprocessing
### Amman Urban Digital Twin · Phase 4 · Task 5

Preprocessing is **not one pipeline**. Each model family needs a different amount of
normalisation, and over-normalising destroys exactly the dialect signal this project is
about. This document specifies the preprocessing per family and the **two-view principle**
inherited from Phase 3A.

> **No training happens in this phase.** This is the specification the training notebooks
> (Kaggle/Colab) will implement later.

---

## 1. Two-view principle (inherited, enforced)

Every record already carries both views:

- **`user_query` (verbatim / `*_clean`)** — NFC + zero-width (U+200B) + tatweel removal +
  whitespace only. **Dialect-preserving.** All gold annotations (BIO offsets, entity text)
  index this view.
- **`normalized_text`** — the clean view **plus** Arabic-Indic→Western digit mapping. Still
  **not** an MSA rewrite and **not** alef/ya/ta folded.

A third, **matching-only** view (`*_norm`: alef `أإآ→ا`, ya `ى→ي`, ta marbuta `ة→ه`,
tashkeel strip) is computed **on the fly** for retrieval/dedup/lexicon matching — it is
**never** the model input for dialect-sensitive tasks and is never stored as gold.

## 2. Per-family preprocessing

| Step | TF-IDF + SVM | LSTM / BiLSTM | Arabic BERT (MARBERTv2 / AraBERTv2 / CAMeLBERT-DA) | BERT + CRF (NER) |
|---|---|---|---|---|
| Unicode NFC | ✅ | ✅ | ✅ | ✅ |
| Zero-width / tatweel removal | ✅ | ✅ | ✅ | ✅ |
| Digit → Western | ✅ | ✅ | optional (model saw both) | keep surface for offsets |
| Tashkeel strip | ✅ (helps sparsity) | optional | ❌ let model see it | ❌ |
| Alef/ya/ta folding | ✅ (matching) | ❌ (keeps dialect) | ❌ | ❌ |
| Tokenization | word + char n-grams (1–2 word, 3–5 char) | whitespace tokens → emb | model WordPiece/SentencePiece | model sub-word + CRF on token tags |
| Lowercase Latin (code-switch) | ✅ | ✅ | per-model default | per-model default |
| Stopwords | light, dialect-aware (optional) | ❌ | ❌ | ❌ |
| Stemming/lemmatization | optional (ISRI/Farasa) — **ablate** | ❌ | ❌ | ❌ |

**Rationale:**
- Linear models benefit from aggressive normalisation (reduces sparsity on 300→few-k rows).
- Neural/transformer models **lose dialect cues** if over-normalised; MARBERTv2 was
  pre-trained on dialectal Arabic *with* orthographic variety, so feeding it folded text
  discards what it learned.
- NER must keep the **raw surface** so predicted spans map back to `user_query` offsets.

## 3. Code-switching & arabizi

- **Never** delete or transliterate Latin tokens (`LST`, `cell`, `map`) — they are real
  features (pilot: 38 code_switch + 3 arabizi rows).
- For TF-IDF, keep Latin tokens as-is (lowercased) so `LST`/`lst` collapse.
- For transformers, rely on the sub-word vocab; MARBERTv2/CAMeLBERT handle Latin runs.
- Arabizi (Latin-script Arabic, e.g. "2ديش") is labelled `arabizi`; a future
  transliteration step is **optional** and must be ablated, never assumed.

## 4. What is forbidden (project rules)

- No MSA rewriting of the input (JODA-style) for dialect tasks — that is a *target*
  resource, not an input transform.
- No fabricated expansion of the corpus during preprocessing.
- No normalisation that changes stored gold offsets.
- Preprocessing is fit on **train only**; val/test are transformed with the frozen fit
  (no leakage), consistent with the Phase-3A benchmark rule.

## 5. Artifacts the training stage will consume

- Intent models: `Urban_Intent_Classification.csv` + `Intent_Label_Map.json`.
- Sequence models (CRF/LSTM): `Urban_NER_CoNLL.txt`.
- Transformer NER: `Urban_NER_BIO.jsonl` (tokens + `token_spans` + `bio_tags`) for
  sub-word re-alignment.
- Experiment matrix: `Preprocessing_Experiment_Plan.md` (E1–E5).
