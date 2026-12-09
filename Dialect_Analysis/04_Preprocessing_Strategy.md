# Preprocessing Strategy (Task 5)
### Amman Urban Digital Twin — Arabic Dialect Data

This strategy is derived from the **actual** dataset characteristics measured in this phase
(see `Dataset_Quality_Report.md`, `stats.json`, notebooks 02–03), not from generic Arabic-NLP
defaults. The guiding principle for **dialectal** data:

> **Keep two views.** A *raw* view (verbatim, for generation, diacritization labels, and dialect
> fidelity) and a *normalized* view (only for matching, dedup, retrieval, and frequency stats).
> Normalization is **never** written back onto the raw datasets.

---

## 1. Apply (safe, evidence-backed)

| Step | Why (evidence from this data) | Scope |
|---|---|---|
| **Unicode NFC** normalization | mixed composed/decomposed forms are common in social text | both views |
| **Strip zero-width chars** (U+200B/200C/200D/FEFF, LRM/RLM) | JODA has U+200B in 176+ rows; they corrupt the first token | both views |
| **Remove tatweel (ـ U+0640)** | decorative elongation carries no lexical meaning | both views |
| **Whitespace / punctuation cleanup** | collapse repeated spaces; isolate punctuation for tokenizing | both views |
| **De-duplicate** (exact + normalized) | 94 exact / 151 norm dupes in JODA-train, a few in Alexandria | training copy |
| **Remove cross-split leakage** | JODA train∩valid=14, train∩test=15 (normalized text) | before evaluation |
| **Normalize for *matching only*:** alef `أإآ→ا`, `ى→ي`, `ة→ه`, strip tashkeel | 7–18% alef variance measured; needed for vocab overlap / retrieval keys | **normalized view only** |
| **Preserve dialect & split labels** | JO=Irbidi only, PS=11 sub-dialects — labels are signal, not noise | both views |

## 2. Handle carefully

- **Diacritics (tashkeel):** in JODA they are the **prediction target** of the `Diacritized
  Text` column — **keep them intact** there. Strip them only in the normalized/matching view of
  other datasets.
- **Code-switching (Arabic+Latin, ~2–3% of Alexandria):** **keep Latin tokens**; tag spans as
  `lang=ar/lat` rather than deleting. Deleting English brand/product terms would destroy real
  conversational content.
- **Arabizi:** effectively **absent** (0 rows) → no transliteration step needed now; revisit only
  if future user-generated input introduces it.
- **Tokenization:** start with a **dialect-safe regex/whitespace tokenizer** (Arabic word runs +
  Latin runs + digits). Morphological segmentation (e.g. CAMeL Tools) is **optional** and should
  be evaluated against dialect — it is MSA-biased and can mis-segment dialectal clitics.

## 3. Do **NOT** do (would destroy linguistic information)

- ❌ **No stop-word removal** — dialect function words (`شو`, `هاد`, `عشان`, `مش`, `ايش`) are the
  strongest dialect discriminators (see distinctive-words figure).
- ❌ **No stemming / lemmatization on the raw view** — collapses dialectal morphology.
- ❌ **No dialect → MSA conversion** of the data — that is a *modelling task* (JODA supports it),
  not a cleaning step; converting would erase the dialect we are trying to model.
- ❌ **No aggressive alef/hamza "correction" on the raw view** — spelling variation is a genuine
  dialect feature; fold it only in the matching view.
- ❌ **No merging of datasets** and **no synthetic data** in this phase (per constraints).

## 4. Per-dataset notes

- **Alexandria (JO/PS):** parse `dialectal_conversation` / `english_conversation` arrays into
  turns (`speaker`, `direction`, `turn_order`, `text`); keep the EN↔dialect pairing (valuable for
  grounded generation/translation). Trim the stray trailing space in one PS dialect label.
- **JODA:** strip U+200B first; keep the `(Text, Corrected Text, Diacritized Text)` triples
  aligned — they are ready-made supervision for normalization & diacritization. Respect splits
  after removing the measured leakage.
- **Maknuune:** treat as a **lexicon/gazetteer**, not a corpus. Index by `LEMMA`/`ROOT`/`FORM`;
  note `GLOSS_MSA` (67% missing) and `EXAMPLE_USAGE` (50% missing) are sparse.

## 5. Suggested pipeline (pseudocode)

```python
raw   = load(dataset)                 # verbatim, never mutated on disk
clean = (raw
         .pipe(nfc)
         .pipe(strip_zero_width)
         .pipe(strip_tatweel)
         .pipe(collapse_ws))          # safe for all uses
norm  = (clean
         .pipe(strip_tashkeel)        # NOT for JODA diacritized target
         .pipe(normalize_alef_ya_ta)) # matching / retrieval / dedup / stats ONLY
train = dedup(clean); train = drop_leakage(train, dev, test)
# keep: dialect label, split, speaker/turn metadata, EN↔dialect alignment
```

The reference implementation of the safe/normalized functions already lives in
`dialect_eda.py` (`strip_tashkeel`, `normalize_ar`, `tokenize`, zero-width regex) and was used to
produce every number in this phase.
