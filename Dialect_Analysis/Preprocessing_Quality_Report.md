# Preprocessing & Post-processing Quality Report (Phase 3A)
### Amman Urban Digital Twin — Arabic Dialect Data

**Scope:** build cleaned, leakage-safe **working copies** of the four datasets and prove,
with executed before/after numbers, that cleaning preserved the dialect and resolved the
real issues found in Phase 2. Covers **3A Tasks 1–5**. Every number is produced by
`Preprocessing_Pipeline.py` (→ `preprocessing_stats.json`, `verification.json`,
`Before_After_Summary.csv`) and surfaced in notebooks `05`/`06`. **The raw datasets in
`D:\Dialect_Datasets` were never modified**; all outputs live in `D:\Dialect_Analysis\processed`.

> Units are not comparable: Alexandria = conversation *turns*, JODA = *sentences*,
> Maknuune = *lexicon entries*. Datasets are processed by **separate** pipelines and never merged.

---

## 1. Review of previous findings — verified (Task 1)

### 1.1 What JODA's *Corrected Text* actually is
Measured on all 54,135 train rows:

- `Corrected Text` is **identical** to `Text` in only **2.1%** of rows (7.9% after light
  normalization) → ~92% are genuinely rewritten.
- **Dialect markers collapse** from `Text` → `Corrected`: `شو` 3,082 → 3; `مش` 2,471 → 0;
  `هاد` 609 → 0; `بدي` 559 → 0; `وين` 489 → 0; `كتير` 365 → 0.
- **MSA forms appear** in `Corrected`: `هذا` 3,300; `هذه` 2,197; `ليس` 1,471; `ماذا` 1,435;
  `لماذا` 693; `أين` 631; `أريد` 549.
- Examples: `مش عارفة!` → `لا أعرف!` · `لانو الحياة مش بس اكل وشرب` → `لأن الحياة ليست فقط أكلا وشربا`
  · `شو بكون التعليم؟` → `ماذا يكون التعليم؟`

**Conclusion:** JODA's `(Text → Corrected)` is a **rewrite toward Modern Standard Arabic**
(dialect→MSA) plus orthographic/punctuation fixes — **not** a dialect-preserving spelling
correction. The `Diacritized Text` diacritizes the **MSA** form. JODA is therefore a resource
for **normalization / dialect→MSA translation / diacritization**, and its target *erases* the
dialect. This refines the Phase-2 label and means JODA must **not** be used as a dialect corpus,
nor its conversion ever applied to the dialectal datasets.

### 1.2 Alexandria dialect coverage & leakage levels
- **Jordan** = a **single sub-dialect**: all 7,721 dialect turns are labelled
  *Jordanian Irbidi Dialect*. Amman is not represented as its own label.
- **Palestine** = **10 sub-dialect labels** after we trimmed one trailing-space duplicate
  (Phase-2 counted 11 because `"…Nabulsi (Urban) dialect "` and `"…Nabulsi (Urban) dialect"`
  were distinct). Largest: Nabulsi Urban (3,786), then Surif/Kobar/Noba *Falahi*.
- **Leakage (conversation level):** conv_id overlap and **exact English-conversation** overlap
  are **0** across train/dev/test **and** across the JO↔PS subsets. The two dialect subsets are
  **not** translations of the same English prompts → no cross-dialect or cross-conversation
  leakage. (Phase-2's small turn-text collisions were short generic *turns*, not conversations.)

### 1.3 Licenses (unchanged, re-stated)
JODA **CC BY 4.0** (cite Abandah et al., JJCIT 2025; diacritized: R. Otoum, MSc, Univ. of Jordan
2025). Maknuune **CC BY-SA 4.0** (ShareAlike). Alexandria subsets shipped **without** a local
license file → **verify at source before redistribution/commercial use.**

### 1.4 Distinctive vocabulary — genuine dialect vs topical/geographic bias
The Jaccard ≈ 0.37 and distinctive words from Phase 2 mix **true dialect markers** (function
words `شو`/`ايش`, negation `مش`, `بدي`) with **topical/geographic** tokens (currency دينار/شيكل,
cities اربد/نابلس). The function-word contrasts are genuine dialect signal; the city/currency
contrasts are partly **domain/geography bias** and should not alone be treated as dialect features.

### 1.5 Duplicate & leakage levels checked
Sentence-level (JODA exact + normalized), conversation-level (Alexandria conv_id + full English
string), and cross-subset (JO↔PS). Semantic/paraphrase-level dedup is **deferred** to the urban
dataset (see `Urban_Annotation_Guidelines.md` §8) — the four source datasets are not re-embedded here.

---

## 2. Processing applied (Tasks 2–4) — two-view principle

- **clean view** (`*_clean`): NFC · zero-width removal (U+200B/C/D, LRM/RLM, BOM) · tatweel
  removal · collapse repeated punctuation (`!!!!`→`!`) · whitespace normalization. **Preserves**
  dialect vocabulary, negation, question words, code-switching, and punctuation.
- **norm view** (`*_norm`): clean + tashkeel stripped + alef/ya/ta folded — **matching / dedup /
  retrieval ONLY**, never the stored primary text, never generation.
- **Not done** (by design): stemming, stop-word removal, dialect→MSA conversion, dataset merging,
  synthetic data. JODA `Diacritized Text` keeps its diacritics (prediction target).

---

## 3. Before / After comparison (Task 5) — executed

| Dataset | Unit | Records before | Records after | Dupes removed | Leakage removed | Zero-width fixed | Vocab before→after |
|---|---|---|---|---|---|---|---|
| Alexandria-Jordan | turns | 15,442 | 15,442 | 0 conv | 0 | 0 | 19,848 → 19,848 |
| Alexandria-Palestine | turns | 34,304 | 34,304 | 0 conv | 0 | 0 | 34,754 → 34,754 |
| **JODA-train** | sentences | 54,135 | **53,926** | 174 norm (113 exact) | **35** | 176 | 80,111 → 80,095 |
| JODA-valid | sentences | 2,500 | 2,500 (benchmark) | 0 | held-out | 7 | — |
| JODA-test | sentences | 2,500 | 2,500 (benchmark) | 0 | held-out | 4 | — |
| Maknuune | lexicon | 36,302 | 35,676 | 626 | n/a | — | 34,039 forms |

*Alexandria turn counts include both dialect and English sides (7,721 + 7,721 = 15,442 JO; 17,152 ×2 = 34,304 PS).*

### 3.1 JODA leakage detail (normalized-text overlap, measured on deduped train)
`train∩valid = 19`, `train∩test = 16`, `valid∩test = 3`. The 35 leaking **train** rows were
removed → `train_leakfree.parquet` (53,926 rows). **After removal: train→eval leakage = 0,
normalized duplicates = 0, zero-width = 0** (asserted in notebook 06). The **original** valid/test
are preserved byte-identically in `processed/JODA/benchmark_original/`.

### 3.2 Encoding, missing values, corruption
Zero-width characters removed from 176 train / 7 valid / 4 test rows. **No blank or
replacement-character rows** introduced. JODA `Corrected`/`Diacritized` remain 100% populated.

### 3.3 Dialect & structure preservation (the key safety check)
Dialect markers are **unchanged** between the raw and clean views (Alexandria-Jordan, normalized
counts): `شو` 348→348, `مش` 326→326, `بدي` 330→330, `هاد` 112→112, `وين` 96→96. Code-switching
turns are kept (226 JO dialect turns). Conversation structure — `conv_id`, `turn_order`,
`speaker`, `direction` — is fully preserved. Cleaning never became MSA conversion.

### 3.4 Maknuune (lexicon)
36,302 → 35,676 after removing 626 duplicate `(LEMMA, ANALYSIS, GLOSS)` rows. 16,821 lemmas,
3,702 roots, 34,039 forms. `GLOSS_MSA` missing **67.1%**, `EXAMPLE_USAGE` missing **49.7%** —
treat as a gazetteer, not a corpus.

---

## 4. Verification checks (notebook 06, all PASS)
1. JODA raw row counts unchanged (54,135 / 2,500 / 2,500).
2. JODA train→eval leakage after removal **== 0**.
3. Leak-free train has **no** normalized duplicates.
4. Leak-free train has **no** zero-width characters.
5. Untouched benchmark eval splits preserved.
6. Alexandria turns keep `conv_id` + `turn_order` + `speaker` + `direction`.

---

## 5. Outputs & how to reproduce
- `processed/` — Alexandria `{train,dev,test}_turns.parquet`; JODA `train_clean` /
  **`train_leakfree`** / `valid_clean` / `test_clean` + `benchmark_original/`; Maknuune
  `maknuune_clean.parquet`; per-dataset `sample_200.csv`.
- `Before_After_Summary.csv`, `preprocessing_stats.json`, `verification.json`.
- Reproduce: `python -c "import Preprocessing_Pipeline as pp; pp.run_all(); pp.save_verification()"`
  then run notebooks `05` → `06`.

> **Note (reproducibility environment):** notebooks `05`/`06` are intentionally lightweight —
> they load the artifacts above and run assertions — so they execute in a small memory footprint.
> The heavy analysis lives in `Preprocessing_Pipeline.py` (single source of truth). This was
> necessary because the build machine was under severe RAM pressure during this phase.

*Constraints honored: heat model, website and chatbot untouched; no Streamlit migration; raw
datasets unmodified; no merging; no synthetic data; no training/fine-tuning; no fabricated numbers.*
