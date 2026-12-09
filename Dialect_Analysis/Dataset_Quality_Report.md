# Dataset Quality & Suitability Report
### Amman Urban Digital Twin — Arabic Dialect Data Validation Phase

**Scope:** validate four downloaded Arabic dialect resources *before* any modelling.
Covers **Task 2 (Data Quality)**, **Task 4 (Suitability)**, and the bias/limitation notes.
All numbers are produced by the executed analysis (`dialect_eda.py` → `stats.json`,
notebooks 02–03); none are hand-estimated. Raw datasets were treated as **read-only**.

> **Units are not comparable.** Alexandria = *conversations* (parallel EN↔dialect),
> JODA = *sentences* (dialect → MSA correction → diacritized), Maknuune = *lexicon entries*.

---

## 1. Inventory at a glance

| Dataset | Format | Unit | Records (train/dev-valid/test) | Turns* | Cols | Size |
|---|---|---|---|---|---|---|
| Alexandria — Jordan | parquet | conversation | 1,730 / 352 / 347 = **2,429** | 7,721 | 9 | ~1.2 MB |
| Alexandria — Palestine | parquet | conversation | 4,669 / 352 / 370 = **5,391** | 17,152 | 9 | ~2.7 MB |
| JODA | xlsx | sentence | 54,135 / 2,500 / 2,500 = **59,135** | — | 5 | ~9.4 MB |
| Maknuune v1.0.1 | tsv | lexicon entry | **36,302** (single file) | — | 17 | ~7.4 MB |

\* dialectal turns after flattening Alexandria conversations.
Full per-split metrics: `Dataset_Summary.csv`.

**Licensing:** JODA = **CC BY 4.0** (cite Abandah et al., JJCIT 2025; diacritized version
R. Otoum, MSc Thesis, Univ. of Jordan 2025). Maknuune = **CC BY-SA 4.0** (ShareAlike —
derivatives must keep the same license). Alexandria subsets shipped **without** a local
license file → **verify terms at the source hub before any redistribution/commercial use.**

---

## 2. Data-quality findings (Task 2)

### 2.1 Text-quality scorecard

| Field | Rows | Blank | Exact dup | Near-dup (norm) | Zero-width | Non-Arabic | Code-switch | Arabizi | Tokens (mean/median/max) |
|---|---|---|---|---|---|---|---|---|---|
| Alexandria-JO (turns) | 7,721 | 0 | 9 | 9 | 0 | 5 | 226 (2.9%) | 0 | 12.1 / 12 / 42 |
| Alexandria-PS (turns) | 17,152 | 0 | 6 | 6 | 0 | 6 | 402 (2.3%) | 0 | 13.2 / 13 / 63 |
| JODA-train (Text) | 54,135 | 0 | 94 | 151 | 176 | 0 | 2 | 0 | 9.5 / 8 / 55 |
| JODA-valid (Text) | 2,500 | 0 | 1 | 1 | 7 | 0 | 0 | 0 | 9.5 / 8 / 44 |
| JODA-test (Text) | 2,500 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 9.3 / 8 / 54 |

**Reads well on the basics:** no blank text anywhere; duplicates are tiny (<0.2%); JODA's
`Corrected Text` and `Diacritized Text` are **100% populated** (0 missing).

### 2.2 Issues detected (with examples)

- **Encoding — zero-width characters (U+200B):** JODA carries them in **176 train / 7 valid /
  4 test** rows, e.g. `"​ ونصيب وفير ههه"` (an invisible ZWSP precedes the text). → must be
  stripped before tokenizing or they corrupt the first token.
- **Exact & near-duplicates:** JODA-train has **94 exact** and **151 normalized** duplicate
  sentences; Alexandria has single-digit duplicates. Low but should be de-duplicated.
- **Cross-split leakage:** Alexandria is **clean by `conv_id`** (0 shared) and nearly clean by
  text (JO train∩dev = 2). **JODA shows small normalized-text leakage: train∩valid = 14,
  train∩test = 15, valid∩test = 1** → remove these before reporting any held-out metric.
- **Code-switching (Arabic+Latin):** ~2–3% of Alexandria turns (e.g. English product/》brand
  terms inside dialect), ~0% in JODA. **Arabizi is effectively absent** (0 rows) — all datasets
  are Arabic-script.
- **Dialect-label hygiene:** one Palestinian label has a **trailing space**
  (`"Palestinian Nabulsi (Urban) dialect "`) → trivial but inconsistent.
- **Orthographic variation** (measured, analysis-only): hamza-alef vs plain alef is **17.8%**
  (JO) / 14.9% (PS) / 7.5% (JODA) of all alefs; taa-marbuta vs haa and yaa vs alef-maqsura also
  vary widely → expected for dialect, informs the normalization strategy (see
  `04_Preprocessing_Strategy.md`).

### 2.3 Maknuune (lexicon-specific)

36,302 entries → **16,821 unique lemmas**, **3,704 roots**, **34,618 forms**. `GLOSS` is 100%
present, but **`GLOSS_MSA` is missing in 67.2%** and **`EXAMPLE_USAGE` in 50%**; **626**
duplicate (lemma+analysis+gloss) rows. POS skews to **VERB (19,622) > NOUN (11,591) > ADJ
(3,027)**.

### 2.4 Bias & limitations

- **Dialect breadth is asymmetric:** Alexandria-**Jordan is a single sub-dialect** (*Jordanian
  Irbidi*), while Alexandria-**Palestine spans 11** sub-dialects (Surif/Kobar/Noba *Falahi*,
  Nabulsi urban, …). The assistant targets **Amman**, which is *not* represented as its own
  label in the JO subset.
- **Contributor concentration:** one translator produced **31.5%** of JO conversations (17% for
  PS); Maknuune is attributed almost entirely (**96.5%**) to a single `ANNOTATOR` value.
- **Source skew (JODA):** YouTube (17,121) + Facebook (15,718) dominate; `Type` is a provided
  binary flag (0: 36,886 / 1: 22,249) — treat its meaning as documented by JODA, not inferred.
- **Domain skew (Alexandria):** 11 balanced *generic* domains (agriculture, healthcare,
  commerce, …) — **none are urban-heat / complaints / traffic**, the assistant's real domain.

---

## 3. Suitability assessment (Task 4)

Legend: ✅ strong · ◻️ partial/indirect · ❌ not suitable as-is.

| Capability | Alexandria JO/PS | JODA | Maknuune |
|---|---|---|---|
| Dialect **understanding** | ✅ natural multi-turn dialogue, labeled JO & PS | ◻️ JO sentences (not conversational) | ◻️ lexical signal only |
| Text **normalization / spelling / diacritization** | ◻️ raw dialect only | ✅✅ **dialect → corrected → diacritized triples** (ideal) | ◻️ canonical forms/lemmas |
| **Intent** classification | ❌ no intent labels (domain+role only = weak proxy) | ❌ | ❌ |
| **NER** | ❌ entities unlabeled (places/roles present but not tagged) | ❌ | ◻️ gazetteer-style lexical support |
| Dialect **response generation** | ✅ parallel EN↔dialect, multi-turn | ❌ not conversational | ❌ |
| **Conversational context** | ✅ multi-turn (~3 turns, speaker/direction) | ❌ | ❌ |
| **Lexical enrichment** | ◻️ frequency lists | ◻️ corrected/diacritized JO forms | ✅✅ roots/lemmas/forms/glosses (PS) |

**Missing capabilities → require a purpose-built dataset.** None of the four contain
**urban-heat / complaint / traffic** content, and **none carry intent or NER labels**. To build
the assistant you will need a **domain-specific Jordanian (Ammani) dataset** with: urban
**intent** labels (e.g. *ask-heat-of-area*, *report-complaint*, *ask-HPI*), **entity**
annotations (neighborhoods, landmarks, metrics), and **grounded dialect responses** tied to the
heat/HPI backend. JO conversational coverage here is also comparatively small (2,429
conversations, single sub-dialect) → consider collecting more **Amman** data specifically.

---

## 4. Recommendations (what to do next)

1. **Clean, don't merge** (Task constraints): strip zero-width chars; drop exact/near duplicates;
   remove the ~30 JODA cross-split leaks before any evaluation. Keep datasets separate.
2. **Preserve raw + dialect labels**; apply normalization only on matching/retrieval copies
   (see `04_Preprocessing_Strategy.md`).
3. **Use each dataset for what it fits:** Alexandria → dialect understanding & response style
   (JO+PS); JODA → normalization/diacritization (JO); Maknuune → PS lexical enrichment/gazetteer.
4. **Fill the gap:** design and annotate a small **Ammani urban intent+NER** set — this is the
   blocking dependency for the assistant, not more generic dialect data.
5. **Do not** train/fine-tune, generate synthetic data, or convert dialect→MSA yet (per phase
   constraints). Model options are compared in `README.md` (Task 6).

*Generated from executed analysis — see `01–03` notebooks, `stats.json`, and `visualizations/`.*
