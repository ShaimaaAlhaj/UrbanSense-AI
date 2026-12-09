# LSTM / BiLSTM Experiment Design
### Amman Urban Digital Twin · Phase 4 · Task 6

Design for the recurrent-neural baselines that sit between the linear model (TF-IDF+SVM) and
the transformers — for **both** intent classification and NER/slot filling. **No training
in this phase.**

---

## 1. Models

| ID | Architecture | Task |
|---|---|---|
| **L1** | Embedding → BiLSTM → mean/max-pool → dense → softmax | intent |
| **L2** | Embedding → BiLSTM → per-token dense → softmax | NER (BIO) |
| **L3** | Embedding → BiLSTM → **CRF** | NER (BIO) — compares to BERT-CRF |

BiLSTM (bi-directional) preferred over plain LSTM: Arabic cues (negation, question words,
clitics) appear on both sides of the head word.

## 2. Embeddings

- **Primary:** AraVec / Mazajak dialectal word embeddings if license allows; else train from
  scratch on train split (small → expect noise).
- **Char-level** embedding channel (BiLSTM over characters) concatenated with word embedding
  — important for dialect spelling variants and OOV (misspellings, arabizi). **Ablate.**
- Keep code-switch Latin tokens; give them embeddings too (don't map to `<unk>`).
- OOV rate reported per split (small corpus ⇒ high OOV ⇒ char channel matters).

## 3. Configuration

| Hyperparameter | Default | Ablate |
|---|---|---|
| embedding dim | 200 (AraVec) / 100 (scratch) | — |
| hidden dim | 128 per direction | 64/256 |
| layers | 1 | 2 |
| dropout | 0.3 | 0.5 |
| char channel | on | off |
| optimiser | Adam 1e-3 | — |
| batch | 16 | 32 |
| epochs | ≤ 50 + early stop | — |
| seeds | 5 (mean ± std) | — |

## 4. Data & protocol

- Intent: `Urban_Intent_Classification.csv` + `Intent_Label_Map.json` (19 classes).
- NER: `Urban_NER_CoNLL.txt` (31 BIO).
- Leakage-safe split (paraphrase group + conversation id); preprocessing fit on train only.
- Preprocessing configs E1/E2/E3 from `Preprocessing_Experiment_Plan.md`.

## 5. Experiments

1. **BiLSTM vs LSTM** (bidirectionality worth it?).
2. **+char channel vs −char** (OOV/dialect robustness).
3. **L3 BiLSTM-CRF vs L2 BiLSTM-softmax** (CRF value without a transformer).
4. Pretrained (AraVec) vs scratch embeddings.
5. Position in the ladder: L1/L2/L3 vs TF-IDF+SVM (floor) vs BERT/BERT-CRF (ceiling).

## 6. Metrics

- Intent: macro-F1, accuracy, per-dialect F1 (does recurrence help JO/PS over MSA?).
- NER: entity-level F1 (`seqeval`), per-type F1, slot accuracy, invalid-sequence rate.
- Report **variance** explicitly — 300→few-k rows means seed variance is large and must be
  shown, not hidden.

## 7. Expected outcome (hypothesis, to be tested)

BiLSTM-CRF should beat TF-IDF+SVM on NER and approach BERT-CRF on intent while being far
cheaper to serve. This is a hypothesis; **no metrics are reported until real runs** on
Kaggle/Colab. Results later as `LSTM_Results.csv` (never pre-filled).
