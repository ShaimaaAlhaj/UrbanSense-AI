# Revised Preprocessing Experiment Plan
### UrbanSense-AI · Phase 4.1 · audit item 9

The original E1–E5 grid bundled several transforms per cell, so it could not **isolate**
the effect of stop-word removal vs lemmatization. This revision defines **controlled,
single-variable** comparisons for traditional intent classification, keeps stemming as a
**separate** optional axis (distinct from lemmatization), and forbids token-removing
transforms for NER/BERT. **No training here.**

---

## 1. Controlled ladder for traditional intent classification (TF-IDF+SVM, LSTM)

Each step adds exactly ONE transform over the previous, so the marginal effect is isolated:

| ID | Config | Added variable |
|---|---|---|
| **P0** | Minimal cleaning (NFC + zero-width/tatweel removal + whitespace) | baseline |
| **P1** | P0 + normalization (digit→Western; optional alef/ya/ta fold) | orthographic normalization |
| **P2** | P1 + **controlled stop-word removal** (curated JO/PS/MSA list) | stop-words ONLY |
| **P3** | P1 + **genuine lemmatization** (dictionary/morphological lemma) | lemmatization ONLY |
| **P4** | P1 + stop-word removal + lemmatization | combined |

- P2 vs P1 isolates stop-words; P3 vs P1 isolates lemmatization; P4 shows interaction.
- The alef/ya/ta fold inside P1 is itself ablated as a sub-switch (P1 vs P1-nofold), since
  folding can erase dialect cues.

## 2. Stemming — separate optional axis (NOT lemmatization)

| ID | Config | Note |
|---|---|---|
| **S1** | P1 + light stemmer (ISRI/Tashaphyne) | **stem ≠ lemma**: stemming chops affixes heuristically and can produce non-words; lemmatization maps to a real dictionary lemma. Reported separately, never merged into P3. |

**Dialect-compatibility check (required):** MSA stemmers/lemmatizers mishandle dialectal JO/PS
forms (negation مش/ما, future رح/ح, قديش/اديش). Each run logs an **OOV/garbling rate** on a
held-out dialect sample; if a tool garbles dialect tokens above a threshold it is reported as
**dialect-incompatible** and not recommended for the colloquial subset.

## 3. NER / BERT preprocessing (sequence-preserving — hard rule)

For NER (CRF, BiLSTM-CRF, BERT+CRF) and any sequence model:

- **No token removal.** Stop-word removal, lemmatization and stemming are **forbidden** —
  they change token count and would corrupt BIO alignment and character offsets.
- Only: NFC, zero-width/tatweel removal, whitespace. Digit→Western is done on a **copy for
  matching**, not on the gold-offset text.
- Character offsets and `token_spans` are preserved exactly (validator enforces).
- This is the two-view principle: aggressive normalisation is a *matching/feature* view for
  bag-of-words models only; the sequence view stays verbatim.

## 4. Experiment grid & protocol

- Models × configs: {TF-IDF+SVM, BiLSTM} × {P0,P1,P2,P3,P4,S1}; transformers use only
  P0/P1 (sub-word tokenizer, no folding/stemming).
- Leakage-safe splits by **leakage_group_id** AND conversation (the corrected dataset
  provides `leakage_group_id`; 244 families). Fit every transform on **train only**.
- 5 seeds; report mean ± std (small data → variance shown).
- Metrics: intent macro-F1 (+ per-dialect F1); NER entity-F1 (seqeval) + slot accuracy.

## 5. Hypotheses

1. Stop-word removal (P2) helps linear models modestly, hurts nothing semantic.
2. Lemmatization (P3) helps MSA/formal, may **hurt** dialect intents if the lemmatizer is
   MSA-only (tested via the dialect-compatibility check).
3. Folding erases JO/PS cues → P1-fold worse than P1-nofold on **dialect ID**, ~neutral on intent.
4. For transformers, P0 ≈ P1 ≥ heavier configs.

## 6. Deliverable when run (later)

`Preprocessing_Ablation_Results.csv` — empty until real runs; **never pre-filled**.
No metrics are produced in this phase.
