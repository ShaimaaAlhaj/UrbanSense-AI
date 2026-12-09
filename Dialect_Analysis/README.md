<div align="center">

# Arabic Dialect Data — Validation & Exploratory Analysis

**Quality assessment and EDA of four Jordanian & Palestinian Arabic corpora**
*Part of the Amman Urban Digital Twin — the Arabic smart-assistant track*

![Status](https://img.shields.io/badge/Status-Validation%20%26%20EDA-brightgreen)
![Project](https://img.shields.io/badge/Project-Amman%20Urban%20Digital%20Twin-blue)
![Corpora](https://img.shields.io/badge/Corpora-4%20Arabic%20Datasets-orange)
![Dialects](https://img.shields.io/badge/Dialects-Jordanian%20%C2%B7%20Palestinian-8A2BE2)
![Figures](https://img.shields.io/badge/Figures-16-008080)
![Code License](https://img.shields.io/badge/Code%20License-MIT-lightgrey)

</div>

---

## Overview

This repository holds the **validation and exploratory analysis** of four Arabic dialect datasets.
The goal of this stage was to answer three questions before anyone builds anything on top of the
data: *Is it clean? Is Jordanian actually separable from Palestinian? And what is each dataset good
for?*

A few things to be clear about up front:

- This is an **analysis stage only** — no models are trained, the datasets are never merged, and the
  raw files are never modified. Raw data stays read-only in `D:\Dialect_Datasets`; everything here is
  output.
- Every number in this README comes from code that actually ran. All computed values are saved in
  `stats.json` for reproducibility.

## Contents

- [The datasets](#the-datasets)
- [What's in the repo](#whats-in-the-repo)
- [What the data looks like](#what-the-data-looks-like)
- [Findings](#findings)
- [How to run it](#how-to-run-it)
- [What's left to do](#whats-left-to-do)
- [License](#license)

---

## The datasets

The four sources are deliberately kept separate — they're different *kinds* of data (conversations
vs. single sentences vs. a dictionary), so their sizes are not directly comparable.

| Dataset | What it is | Size | Dialect | License |
|---|---|---|---|---|
| **Alexandria — Jordan** | English ↔ dialect task conversations | 2,429 conversations · 7,721 turns | Jordanian (Irbidi) | per source |
| **Alexandria — Palestine** | English ↔ dialect task conversations | 5,391 conversations · 17,152 turns | Palestinian (11 sub-dialects) | per source |
| **JODA** | dialect → MSA correction → full diacritization | 59,135 sentences | Jordanian | CC BY 4.0 |
| **Maknuune v1.0.1** | open Palestinian Arabic lexicon | 36,302 entries | Palestinian | CC BY-SA 4.0 |

![Dataset sizes](visualizations/01_dataset_sizes.png)

---

## What's in the repo

Each notebook does one job, and they all import a single analysis engine (`dialect_eda.py`) so every
number has one source of truth.

| File | What it covers |
|---|---|
| `01_Dataset_Inventory.ipynb` | formats, schemas, counts, splits, sources, licensing |
| `02_Data_Quality_Assessment.ipynb` | missing / duplicate / encoding / leakage / code-switch / spelling, with examples |
| `03_Exploratory_Data_Analysis.ipynb` | sizes, lengths, vocabulary, frequent words, Zipf, JO↔PS overlap |
| `04_Preprocessing_Strategy.md` | what to clean, what to handle carefully, what to never touch — per dataset |
| `Dataset_Quality_Report.md` | full quality write-up + suitability matrix + known biases |
| `dialect_eda.py` | the analysis engine the notebooks import |
| `stats.json` | every computed number |
| `visualizations/` | the 16 figures below |

---

## What the data looks like

### Conversation shape

The Alexandria conversations are short and consistent — about **3.2 turns per conversation** on both
the Jordanian and Palestinian sides — and the train/dev/test splits come predefined from the source.

![Alexandria splits](visualizations/02_alex_splits.png)
![Turns per conversation](visualizations/03_alex_turns_per_conv.png)

### Length & vocabulary

Dialect turns average ~12–13 tokens (Jordanian 12.1, Palestinian 13.2); JODA sentences are shorter
(~9.5). Palestinian has the richer vocabulary of the two conversation sets, and JODA — being the
largest corpus — has the biggest raw vocabulary overall.

![Token length](visualizations/04_token_length.png)
![Vocabulary sizes](visualizations/05_vocab_sizes.png)

### Frequent words & Zipf

The most-frequent words are mostly function and domain words, and the frequencies follow a clean Zipf
curve — a good sign the text is natural language rather than templated noise.

![Top words — Jordanian](visualizations/06_top_words_alex_jo.png)
![Top words — Palestinian](visualizations/07_top_words_alex_ps.png)
![Top words — JODA](visualizations/08_top_words_joda.png)
![Zipf distribution](visualizations/09_zipf.png)

### Jordanian vs. Palestinian — how separable are they?

This is the key result for the project. The two dialects share a Levantine core but are clearly
separable: vocabulary **Jaccard ≈ 0.37** (1,803 Jordanian-only words, 6,285 shared, 8,898
Palestinian-only). The distinctive markers are exactly what you'd expect — currency (**دينار** JO vs
**شيكل** PS), cities (اربد / البترا vs نابلس / الخليل), and function words (**شو** vs **ايش**).

![JO/PS vocabulary overlap](visualizations/10_jo_ps_overlap.png)
![JO/PS distinctive markers](visualizations/11_jo_ps_distinctive.png)

### Code-switching, missing data, duplicates

Arabic↔English code-switching is low (~2.9% Jordanian, ~2.3% Palestinian, ~0% JODA). Blank text is
≈0 everywhere, and duplicates are tiny (≤0.2%).

![Code-switching](visualizations/12_code_switch.png)
![Missing & duplicates](visualizations/13_missing_dupes.png)

### Domain & source coverage

Alexandria spreads across 11 everyday domains (commerce, healthcare, education, real estate, …). JODA
comes mostly from YouTube / Facebook / Shami corpora. Maknuune has a gloss for **100%** of entries,
but MSA glosses for only ~33% and usage examples for ~50%.

![Alexandria domains](visualizations/14_alex_domains.png)
![JODA sources & type](visualizations/15_joda_source_type.png)
![Maknuune coverage](visualizations/16_maknuune_coverage.png)

---

## Findings

**The fundamentals are solid.** Almost no blank text, very few duplicates, JODA's correction and
diacritization columns are 100% filled, and the Jordanian/Palestinian signal is genuinely separable.

**Small issues to fix before any evaluation** (details in `04_Preprocessing_Strategy.md`):

- JODA has ~176 train rows with zero-width characters (U+200B) — strip them.
- JODA has a small cross-split text leakage (14 train∩valid + 15 train∩test + 1 valid∩test) — remove
  the leaked rows before using it as a benchmark.
- A handful of exact duplicates in each set.

**Coverage limits to be aware of:**

- Jordanian coverage is a **single sub-dialect (Irbidi)** — Ammani is not its own label, and one
  translator produced ~31.5% of the Jordanian side.
- These are **general-domain** corpora: they carry no task/intent or entity labels.

### What each dataset is good for

| Use | Dataset | Notes |
|---|---|---|
| Dialect understanding & response style | Alexandria JO/PS | parallel, domain-grounded conversations |
| Normalization / spelling / diacritization | JODA | dialect → corrected → diacritized triples |
| Palestinian lexical enrichment | Maknuune | roots / lemmas / forms / glosses |

---

## How to run it

**On Windows:**
```powershell
cd D:\Dialect_Analysis
python -m pip install openpyxl arabic-reshaper python-bidi   # one-time
python -c "import dialect_eda as de; de.save_all()"          # regenerate CSV + stats + all 16 figures
jupyter notebook                                              # then run 01 -> 02 -> 03 in order
```

**On Kaggle / Colab:** upload `dialect_eda.py` next to the notebook, upload the four datasets, and set
the data path in the first cell:
```python
import os; os.environ["DIALECT_DATA_DIR"] = "/kaggle/input/your-dialect-datasets"
```

---

## What's left to do

This is the full roadmap for the dialect / Arabic-NLP side of the assistant. The data foundation and
the model designs are ready — but **nothing below is trained or finished yet** unless it says so.
I've grouped it so it's clear what blocks what.

### 1. Clean the data & close coverage gaps

- **Apply the cleaning on working copies.** Strip JODA's zero-width characters (U+200B), remove the
  duplicates, and remove the cross-split leaked rows — all on copies, never on the raw files in
  `D:\Dialect_Datasets`.
- **Fill the Jordanian coverage gap.** The current Jordanian data is Irbidi-only. To support Ammani
  Arabic properly, collect native **Ammani** dialect data, and reduce the single-translator bias
  (one translator ≈ 31.5% of the Jordanian side) by broadening the contributor pool.
- **Keep the datasets separate**, each in its fitted role (Alexandria → style, JODA →
  normalization/diacritization, Maknuune → Palestinian lexicon). Do not merge them.
- **Re-run the validation after cleaning** — confirm 0 leakage, 0 zero-width, 0 duplicates, and that
  dialect markers and sentence structure are preserved.

### 2. Build the assistant's lexicon (قاموس)

- **Dialect lexicon** — a table of *dialect term → MSA / normalized form → gloss*, assembled from
  **Maknuune** (Palestinian), **JODA** (dialect→MSA pairs), and the **distinctive JO/PS word lists**
  this EDA already produced. Built entirely from existing data — nothing invented.
- **Place gazetteer** — Amman locations and landmarks for entity linking, built **only from real
  geographic sources** (OSM / official GAM data). Never fabricate place names or coordinates.

### 3. Create a labelled Ammani urban dataset *(the real blocker)*

- None of the four corpora carry intent or entity labels, so we have to build a purpose-made set.
- Collect real native Jordanian/Palestinian urban queries and label them for **intent + entities
  (NER)**. The intent taxonomy (19 intents) and the entity schema (15 entity types / 31 BIO tags) are
  already designed and ready to annotate against.
- The current pilot is small and **synthetic / illustrative only** — a schema & QA harness, *not*
  training data. It does not replace a real labelled set.

### 4. Human annotation & inter-annotator agreement

- Run the **blind double review + adjudication**. The two reviewer workbooks and the adjudication
  workbook are ready; so far **0 rows reviewed / 0 approved** — no agreement has been fabricated.
- Clear the **IAA gates** before scaling up: intent/domain **κ ≥ 0.75**, dialect **κ ≥ 0.70**, entity
  **token-F1 ≥ 0.85**.

### 5. Close the QA items before freezing any split

- **Paraphrase leakage:** 53 paraphrase groups still span more than one leakage group. Fold
  `paraphrase_group_id` into the leakage grouping so paraphrases can never cross train/test.
- **Run the MARBERTv2 subword-alignment test** — it has never been executed (the `transformers`
  library isn't installed), so subword alignment for the BERT models is not yet verified.
- **Freeze leakage-safe train / val / test splits** on the merged leakage key.

### 6. Build & evaluate the models *(designed, not trained yet)*

- **Intent classification:** baseline TF-IDF + SVM → BiLSTM → **Arabic BERT**
  (MARBERTv2 / AraBERTv2 / CAMeLBERT-DA).
- **NER:** **CRF** baseline → BiLSTM-CRF → **BERT + CRF** (word-level CRF; subwords pooled to word
  level before the CRF).
- **Normalization / diacritization:** a seq2seq model trained on JODA's
  dialect → corrected → diacritized triples.
- **Dialect response style:** a JO/PS response bank, with style exemplars drawn from Alexandria.
- Run the preprocessing **ablations (E1–E5)** on the frozen splits.
- Train only on **Kaggle / Colab** against the frozen, leakage-safe splits.

### 7. Evaluation

- A fixed evaluation protocol on the frozen splits: report per-intent and per-entity metrics plus
  IAA, and never evaluate on leaked or duplicated rows.

---

## License

The analysis **code** in this repository is released under the **MIT License**. The **datasets** are
*not* re-distributed here and remain under their own terms — JODA (CC BY 4.0), Maknuune v1.0.1
(CC BY-SA 4.0), and Alexandria (per its source dataset card). Check each dataset's own license before
reuse.

---

*Ground rules kept throughout: raw datasets untouched and read-only, datasets never merged, no
training, and every reported statistic produced by executed code.*
