# Preprocessing Experiment Plan (E1–E5 Ablations)
### Amman Urban Digital Twin · Phase 4 · Task 5

A controlled ablation grid to **measure** (not assume) how much Arabic normalisation helps
or hurts each task and each model family. Designed to run later on Kaggle/Colab; **no runs
happen in this phase.** The point is to answer: *how far can we normalise before we erase
the dialect signal?*

---

## 1. The five preprocessing configurations

| ID | Name | NFC + ZW/tatweel | Digit→Western | Tashkeel strip | Alef/ya/ta fold | Latin lowercase | Notes |
|---|---|:--:|:--:|:--:|:--:|:--:|---|
| **E1** | Raw-min (control) | ✅ | ❌ | ❌ | ❌ | ❌ | closest to `user_query`; max dialect signal |
| **E2** | Clean | ✅ | ✅ | ❌ | ❌ | ✅ | = `normalized_text` |
| **E3** | Clean + de-diacritize | ✅ | ✅ | ✅ | ❌ | ✅ | strips tashkeel only |
| **E4** | MSA-style fold | ✅ | ✅ | ✅ | ✅ | ✅ | aggressive; the "classic Arabic NLP" baseline |
| **E5** | E4 + light stem | ✅ | ✅ | ✅ | ✅ | ✅ | + ISRI/Farasa stemming (TF-IDF/LSTM only) |

E5 is skipped for transformers (sub-word tokenizer makes stemming counter-productive).

## 2. The experiment grid

Models × tasks × configs:

- **Models:** TF-IDF+SVM, BiLSTM, MARBERTv2 (+ AraBERTv2, CAMeLBERT-DA as secondary).
- **Tasks:** intent classification; NER/slot (BIO).
- **Configs:** E1–E5 (E5 linear/LSTM only).

Primary hypotheses:
1. **H1** — For **transformers**, E1/E2 ≥ E4 (folding hurts or is neutral): dialect cues matter.
2. **H2** — For **TF-IDF+SVM**, E3/E4 > E1 (folding reduces sparsity on small data).
3. **H3** — Folding **hurts dialect identification** (JO vs PS) more than intent.
4. **H4** — Keeping code-switch tokens > deleting them for all models.

## 3. Protocol (leakage-safe)

- Fit every preprocessing + vectoriser on **train only**; freeze; apply to val/test.
- Split by paraphrase group + conversation id (never break a group across splits).
- Fixed seeds; report mean ± std over 5 seeds (small data → high variance, so variance is
  reported, not hidden).
- Same splits across all configs so differences are attributable to preprocessing.
- Metrics from `../05_evaluation_integration/Urban_Evaluation_Protocol.md`:
  intent = macro-F1 + accuracy; NER = entity-level F1 (seqeval) + slot accuracy;
  dialect = macro-F1.

## 4. Reporting template (per cell)

```
model=MARBERTv2 task=intent config=E2
  macro_F1 = __.__ ± __.__   accuracy = __.__ ± __.__
  per-dialect F1: jo=__  ps=__  shared=__  msa=__  cs=__
  Δ vs E1 = +/- __.__
```

A results table is emitted as `Preprocessing_Ablation_Results.csv` **later** (empty until
real runs — never pre-filled; fabricating metrics is forbidden).

## 5. Decision rule

Choose, **per model family**, the lightest config whose macro-F1 is within 1 std of the
best — favouring dialect preservation on ties (so the assistant keeps understanding JO/PS,
not just MSA). Record the chosen config in the model card.

## 6. Scope guard

This file plans the experiments. It does **not** run them, does **not** fine-tune, and
emits **no** metrics until real training on an external GPU environment.
