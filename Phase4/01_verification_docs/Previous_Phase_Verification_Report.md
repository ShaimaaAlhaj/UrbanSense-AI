# Previous-Phase Verification Report (Phase 4 · Task 1)
### Amman Urban Digital Twin — UrbanSense-AI

Verifies Phases 2/3A/3B before building the Phase-4 dataset. All numbers are from executed
checks (`preprocessing_stats.json`, `verification.json`, and a fresh read-only pass over the raw
Maknuune TSV). **No raw data was modified.**

---

## 1. Alexandria — English vs Arabic turn counts

The Phase-3A turn totals **include both English and Arabic sides** of each parallel conversation.
Reported separately:

| Subset | Conversations | Arabic (dialect) turns | English turns | Total turns (both) |
|---|---:|---:|---:|---:|
| Alexandria-Jordan | 2,429 | **7,721** | 7,721 | 15,442 |
| Alexandria-Palestine | 5,391 | **17,152** | 17,152 | 34,304 |

→ For dialect modelling, use the **Arabic-only** turn counts (7,721 JO / 17,152 PS). The English
turns are the parallel source side (useful for grounding/translation, not as dialect data).

## 2. Maknuune deduplication — ⚠️ correction required

The Phase-3A clean copy de-duplicated on the key `(LEMMA, ANALYSIS, GLOSS)` and dropped **626**
rows. A fresh full-column check shows:

- **0 rows are fully identical across all 17 columns** — i.e. there are **no true duplicate
  entries**. All 626 dropped rows are **legitimate lexical variants** that share lemma+analysis+gloss
  but differ in other columns (CAPHI++ pronunciation, `GLOSS_MSA`, `EXAMPLE_USAGE`).
- Distinct **meanings** are preserved: unique `(LEMMA, GLOSS)` = 28,252 before **and** after;
  unique `(LEMMA, POS)` = 17,369 before and after; no POS category disappeared.
- **But** the 3-column dedup *did* discard real variants (different pronunciations / example usages).

**Resolution (done):** the canonical Maknuune count is **36,302** (none are duplicates). A
full-fidelity cleaned copy that drops **no** rows was written to
`processed/Maknuune/maknuune_full.csv` (NFC + zero-width clean + `FORM_clean`/`LEMMA_clean`).
Use **this** for lexical enrichment. The Phase-3A `maknuune_clean.parquet` (35,676 rows) is kept
as a de-duplicated lemma/gloss **gazetteer** but should not be treated as the complete lexicon.

## 3. JODA preprocessing & leakage removal — verified

- Train 54,135 → dedup **53,961** (174 normalized duplicates removed, of which 113 exact) →
  **leak-free 53,926** (35 train rows that leaked into eval removed).
- Cross-split **normalized-text** overlap (measured on deduped train): train∩valid = 19,
  train∩test = 16, valid∩test = 3.
- **After removal:** train→eval leakage = **0**, normalized duplicates = **0**, zero-width = **0**
  (asserted in notebook 06).
- Zero-width (U+200B) fixed in 176 train / 7 valid / 4 test rows.
- `Diacritized Text` kept intact; `(Text → Corrected → Diacritized)` kept aligned.

## 4. Exact vs normalized vs semantic overlap — reported separately

| Level | JODA-train | Method | Status |
|---|---:|---|---|
| Exact duplicates | 113 | identical clean text | removed |
| Normalized duplicates | 174 | after alef/ya/ta fold + tashkeel strip | removed |
| Normalized cross-split leakage | 35 (19+16) | train∩(valid∪test) | removed |
| **Semantic overlap** | **not computed** | needs sentence embeddings | **unresolved limitation** |

> **Unresolved:** potential *semantic/paraphrase* overlap within and across splits was **not**
> measured (sentence-embedding clustering exceeds the 8 GB budget here). We therefore **do not**
> claim all leakage is eliminated — only exact + normalized leakage. Semantic/paraphrase grouping
> is designed for the **urban** dataset (see `Urban_Evaluation_Protocol.md`), not retrofitted to the
> source corpora.

## 5. Licenses, citations, intended use

| Dataset | License | Citation / note |
|---|---|---|
| JODA | **CC BY 4.0** | Abandah et al., JJCIT 2025; diacritized: R. Otoum, MSc, Univ. of Jordan 2025 |
| Maknuune v1.0.1 | **CC BY-SA 4.0** | ShareAlike — derivatives keep the license |
| Alexandria JO/PS | **verify at source** | no local license file shipped; confirm terms before redistribution/commercial use |
| Sentinel-2 imagery | Copernicus (verify) | for the image module |

Intended use here: **research/validation** only; no redistribution in this phase.

## 6. Raw datasets unchanged & benchmark preserved

- Raw JODA row counts re-read: 54,135 / 2,500 / 2,500 — **unchanged**. The pipeline only writes
  under `processed/`; it never opens a raw file for writing (benchmark eval splits are byte-identical
  copies in `processed/JODA/benchmark_original/`).
- Alexandria & Maknuune raw files untouched.

## 7. Actual dialect coverage (evidence-based)

- **Alexandria-Jordan:** a **single** sub-dialect label — *Jordanian Irbidi* (all 7,721 dialect
  turns). Amman is **not** represented as its own label.
- **Alexandria-Palestine:** **10** sub-dialect labels after trimming one trailing-space duplicate
  (Phase-2 counted 11): Nabulsi Urban (largest), Surif/Kobar/Noba/Ni'lin/Shuqba/Aboud/Silwad/Ramallah
  *Falahi*, Albira Urban.
- **JODA:** Jordanian; its `Corrected Text` is a **dialect→MSA rewrite** (not dialect-preserving).
- **Maknuune:** Palestinian lexicon.

> **Methodological caution (applied):** geographic names (اربد/نابلس), currencies (دينار/شيكل) and
> conversation topics are **not** treated as sufficient evidence of dialect-specific linguistic
> difference. Only genuine linguistic markers (function words, negation, question words, morphology)
> are used for dialect labelling; shared wording is labelled `shared_levantine`.

## 8. Unresolved limitations (carried into Phase 4)
1. Semantic/paraphrase leakage in the source corpora is **unmeasured** — not claimed eliminated.
2. Alexandria has trivial **turn-level** short-string collisions (generic turns like «نعم/اوكي»);
   conversation-level leakage is 0, but turn-level de-dup for any turn-based training is advisable.
3. Maknuune lexical variants were collapsed in the Phase-3A clean copy → use `maknuune_full.csv`.
4. JO dialect coverage is narrow (single sub-dialect, Amman absent) → the Phase-4 pilot adds
   **Ammani** phrasing explicitly, flagged synthetic until human-reviewed.
