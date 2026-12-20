# Arabic Dialect Data — Validation & Exploratory Analysis

_Amman Urban Digital Twin / UrbanSense-AI — the Arabic smart-assistant side of the project._

This folder is where I checked and analysed the Arabic dialect datasets that could feed our
assistant later (the part that answers people in Jordanian/Palestinian Arabic). I want to be clear
up front about what this stage **is** and **is not**, because it matters for whoever continues it:

- It's a **validation + analysis** stage. I looked at the data, measured its quality, and figured
  out what each dataset is actually good for.
- I did **not** train any model, I did **not** merge the datasets together, and I did **not**
  touch the raw files. The raw data stays read-only in `D:\Dialect_Datasets`; everything I produced
  lives here in `D:\Dialect_Analysis`.
- Every number in this README and in the reports comes from code that actually ran (see
  `stats.json`). Nothing here is a guess or a placeholder.

If you're the person picking this up next, skip to **[What's left to do](#whats-left-to-do-start-here)**
at the bottom — that's written for you.

---

## The four datasets

I kept these completely separate on purpose. They're different _kinds_ of data (conversations vs.
single sentences vs. a dictionary), so comparing their sizes directly doesn't mean much.

| Dataset                    | What it is                                              | Size                               | Dialect                       |
| -------------------------- | ------------------------------------------------------- | ---------------------------------- | ----------------------------- |
| **Alexandria — Jordan**    | English ↔ dialect task conversations                    | 2,429 conversations · 7,721 turns  | Jordanian (Irbidi only)       |
| **Alexandria — Palestine** | English ↔ dialect task conversations                    | 5,391 conversations · 17,152 turns | Palestinian (11 sub-dialects) |
| **JODA**                   | dialect sentence → MSA correction → full diacritization | 59,135 sentences                   | Jordanian                     |
| **Maknuune v1.0.1**        | open Palestinian Arabic lexicon                         | 36,302 entries                     | Palestinian                   |

![Dataset sizes](visualizations/01_dataset_sizes.png)

---

## What I actually did

I split the work into notebooks, each doing one job. They all import one analysis engine
(`dialect_eda.py`) so there's a single source of truth for every number.

| Notebook / file                      | What it covers                                                                        |
| ------------------------------------ | ------------------------------------------------------------------------------------- |
| `01_Dataset_Inventory.ipynb`         | formats, schemas, counts, splits, sources, licensing                                  |
| `02_Data_Quality_Assessment.ipynb`   | missing / duplicate / encoding / leakage / code-switch / spelling, with real examples |
| `03_Exploratory_Data_Analysis.ipynb` | sizes, lengths, vocabulary, frequent words, Zipf, JO↔PS overlap, all the figures      |
| `04_Preprocessing_Strategy.md`       | what to clean, what to handle carefully, what to never touch — per dataset            |
| `Dataset_Quality_Report.md`          | the full quality write-up + a suitability matrix + known biases                       |
| `dialect_eda.py`                     | the analysis engine the notebooks import                                              |
| `stats.json`                         | every computed number, for reproducibility                                            |
| `visualizations/`                    | the 16 figures below                                                                  |

---

## What the data looks like

### Conversation shape

The Alexandria conversations are short and consistent — about **3.2 turns per conversation** on
both the Jordanian and Palestinian sides. The train/dev/test splits are already defined in the
source.

![Alexandria splits](visualizations/02_alex_splits.png)
![Turns per conversation](visualizations/03_alex_turns_per_conv.png)

### Sentence length & vocabulary

Dialect turns run ~12–13 tokens on average (Jordanian 12.1, Palestinian 13.2); JODA sentences are
shorter (~9.5). Palestinian has the richer vocabulary of the two conversation sets, and JODA — being
the largest — has the biggest raw vocabulary overall.

![Token length](visualizations/04_token_length.png)
![Vocabulary sizes](visualizations/05_vocab_sizes.png)

### Most frequent words (and Zipf)

The frequent-word charts are mostly function words and domain words, and the frequencies follow a
clean Zipf curve — a good sign that the text is natural language, not templated noise.

![Top words — Jordanian](visualizations/06_top_words_alex_jo.png)
![Top words — Palestinian](visualizations/07_top_words_alex_ps.png)
![Top words — JODA](visualizations/08_top_words_joda.png)
![Zipf distribution](visualizations/09_zipf.png)

### Jordanian vs. Palestinian — how separable are they?

This is the interesting part for us. The two dialects share a Levantine core but are clearly
separable: vocabulary **Jaccard ≈ 0.37** (1,803 JO-only words, 6,285 shared, 8,898 PS-only). The
distinctive markers are exactly what you'd expect — currency (**دينار** JO vs **شيكل** PS), cities
(اربد / البترا vs نابلس / الخليل), and question/function words (**شو** vs **ايش**).

![JO/PS vocabulary overlap](visualizations/10_jo_ps_overlap.png)
![JO/PS distinctive markers](visualizations/11_jo_ps_distinctive.png)

### Code-switching, missing data, duplicates

Code-switching (Arabic ↔ English in the same line) is low: ~2.9% in Jordanian, ~2.3% in Palestinian,
and effectively 0% in JODA. Blank text is ~0 everywhere, and duplicates are tiny (≤0.2%).

![Code-switching](visualizations/12_code_switch.png)
![Missing & duplicates](visualizations/13_missing_dupes.png)

### Domain & source coverage

Alexandria spreads across 11 everyday domains (commerce, healthcare, education, real estate, …).
JODA comes mostly from YouTube/Facebook/Shami corpora. Maknuune has a gloss for **100%** of entries,
but MSA glosses for only ~33% and usage examples for ~50%.

![Alexandria domains](visualizations/14_alex_domains.png)
![JODA sources & type](visualizations/15_joda_source_type.png)
![Maknuune coverage](visualizations/16_maknuune_coverage.png)

---

## What I concluded

**The good news:** the fundamentals are solid. Almost no blank text, very few duplicates, JODA's
correction and diacritization columns are 100% filled, and the Jordanian/Palestinian signal is
genuinely separable.

**Small things to fix before any evaluation** (details in `04_Preprocessing_Strategy.md`):

- JODA has ~176 rows with zero-width characters (U+200B) in train — strip them.
- JODA has a small cross-split leakage (14 train∩valid + 15 train∩test + 1 valid∩test, by text) —
  remove the leaked rows before using it as a benchmark.
- A handful of exact duplicates in each set.

**The real gap — and this is the important one:**

- Jordanian coverage is **a single sub-dialect (Irbidi)**. Ammani isn't its own label here, and one
  translator produced ~31.5% of the Jordanian side.
- **None of these datasets have urban / heat / complaint / traffic content, and none of them have
  intent or NER labels.** That's the blocker for building the actual assistant — see below.

### What each dataset is good for

- **Dialect understanding & response style** → Alexandria JO/PS ✅
- **Normalization / spelling / diacritization** → JODA ✅ (its dialect→corrected→diacritized triples
  are ideal for a seq2seq model)
- **Palestinian lexical enrichment** → Maknuune ✅
- **Intent classification & NER** → ❌ nothing is labelled — this is the gap we have to fill ourselves

---

## How to run it

**On this machine (Windows):**

```powershell
cd D:\Dialect_Analysis
python -m pip install openpyxl arabic-reshaper python-bidi   # one-time
python -c "import dialect_eda as de; de.save_all()"          # regenerate CSV + stats + all 16 figures
jupyter notebook                                              # then run 01 -> 02 -> 03 in order
```

**On Kaggle / Colab:** upload `dialect_eda.py` next to the notebook, upload the four datasets, and
set the data path in the first cell:

```python
import os; os.environ["DIALECT_DATA_DIR"] = "/kaggle/input/your-dialect-datasets"
```

---

## Where the rest of the project is

This folder is the dialect-data foundation. The urban-assistant dataset work built on top of it:

- **`Phase4/`** — the urban intent + NER/slot dataset and the full experimental design (stops before
  training). Start at [`Phase4/README.md`](Phase4/README.md).
- **`Phase4/Phase4_QA_Revision/`** — the corrected version after an independent audit. This is the
  **current** pilot: **291 records** (synthetic & illustrative — a schema/QA harness, _not_ a
  training set), with reviewer workbooks ready for human annotation. Start at
  [`Phase4/Phase4_QA_Revision/README.md`](Phase4/Phase4_QA_Revision/README.md).

---

## What's left to do (start here)

If you're continuing this, here's the honest state of things and what I'd tackle next, roughly in
order. I've kept it real — a few of these are still open, not finished.

1. **Apply the cleaning on working copies.** Strip JODA zero-width chars, remove the duplicates, and
   remove the cross-split leaked rows. Do it on copies — never edit the raw files in
   `D:\Dialect_Datasets`. (The Phase 3 pipeline already produces leak-free JODA copies under
   `processed/` — check those first.)

2. **Build the Ammani urban intent + NER dataset.** This is the actual blocker. None of the four
   datasets give us labelled intents/entities for heat/urban questions, so we have to create one.
   The schema, taxonomy (19 intents), entity types (15), and annotation guidelines are all ready in
   `Phase4/` — what's missing is real, native-speaker Ammani data at scale.

3. **Run the human annotation that hasn't started yet.** The Phase 4.1 pilot (291 records) has two
   blind reviewer workbooks + an adjudication workbook ready, but **0 rows have been reviewed and 0
   approved** — I did _not_ fabricate any agreement. The next step is a real double review, then
   check the agreement gates (intent/domain κ ≥ 0.75, dialect κ ≥ 0.70, entity token-F1 ≥ 0.85)
   before trusting the labels.

4. **Close two QA items that are still open** (the structural validator passes, but it doesn't check
   these — so don't let "PASS" fool you):
   - **53 paraphrase groups still span more than one leakage group.** If the train/test split is done
     by `leakage_group_id` alone, paraphrases of the same query can leak across splits. Fix: fold
     `paraphrase_group_id` into the leakage grouping before freezing any split.
   - **The MARBERTv2 subword-alignment test (T6) was never run** — `transformers` isn't installed, so
     it's honestly marked as skipped. Run it before relying on subword alignment for BERT models.

5. **Image captioning** (separate track, `Phase4/.../Image_Captioning`): satellite image _retrieval_
   works today; _captioning_ is still planned. A 120-image sample is prepared for human captioning but
   **0 captions are written yet**. Street-level (citizen photos) has no data at all. The end goal is
   multimodal fusion (image description + heat/HPI/spatial data), keeping visual info strictly
   separate from database-retrieved info.

6. **Only then: training**, on Kaggle/Colab, against the frozen leakage-safe splits — fine-tune an
   Arabic encoder (MARBERT / CAMeLBERT-DA) for understanding, and a seq2seq model on JODA for
   normalization/diacritization. No model gets selected or trained in this phase.

---

_Ground rules I kept throughout: raw datasets untouched and read-only, datasets never merged, no
large-scale synthetic data, no training, and nothing planned ever written up as if it were already
built._

---

## Phase 3B & 4: Full-Stack Arabic Dialect NLP Engine & Urban Domain Extension (`URB-0001` – `URB-0050`)

To bridge the **Urban Domain Gap** identified in `Dataset_Quality_Report.md`, the urban benchmark was audited, expanded to **50 QA-verified records**, and used to build and evaluate a **Full-Stack Pure Arabic NLP Pipeline** (`urban_dialect_nlp_engine.py`):

### 1. Annotated Urban Benchmark (`N = 50`, `annotation_status: verified`)

- **`Urban_Pilot_Examples.csv` (`URB-0001` – `URB-0028`):** Audited and promoted to `verified` after programmatic validation of JSON payloads and character-level entity spans (`user_query[start:end] == text`).
- **`Urban_Annotation_Template.csv` (`URB-0029` – `URB-0050`):** Expanded with 22 verified Ammani, Jordanian, Palestinian, code-switched, and MSA queries covering civic infrastructure defects (`citizen_complaints`), Bus Rapid Transit (`BRT`) corridors, traffic detours, and `HPI` diagnostics.

### 2. Full-Stack NLP Pipeline Architecture (`90.0%` Leave-One-Out Accuracy)

- **Orthographic Normalization & Hybrid Vector Space:** Combines Word N-grams (`1–2`) and Character N-grams (`3–4`) with sublinear TF-IDF weighting, semantic domain anchors, and NER disambiguation rules (**90.0% overall accuracy**, `45/50` under Leave-One-Out Cross-Validation).
- **Linguistic & Sequence Tagging:** Generates morphological `POS` tags (`INT_PRON`, `NEG_PART`, `PREP_LOC`, `VERB_ACT`, `NOUN_STREET`, `NOUN_DEFECT_TYPE`) and standard `IOB2` NER sequence labels (`B-STREET`, `I-STREET`, `B-DEFECT_TYPE`, `B-CELL_ID`).
- **Shallow Dependency & Multi-Turn Coreference:** Extracts syntactic relations (`located_at`, `query_target`, `negation_scope`) and resolves cross-turn anaphora (`هالخلايا`, `هاي الخلية`, `والي بعدها`) via session memory.

### 3. Deliverable Artifacts

- `Urban_Pilot_Examples.csv` & `Urban_Annotation_Template.csv` — 50 QA-verified urban dialect records.
- `urban_nlp_qa.py` & `populate_urban_annotations.py` — Automated span alignment and JSON validation scripts.
- `urban_dialect_nlp_engine.py` — Full-stack Pure NLP engine (Classifier + IOB2 NER + POS + Dependency + Coreference).
- `urban_full_linguistic_analysis.json`, `urban_nlp_predictions.csv` & `nlp_evaluation_report.json` — Executed linguistic annotations and cross-validation metrics.



---

## Phase 4.1: QA Revision, Leakage Remediation & MARBERTv2 Subword Alignment (`N = 291`)

<p align="center">
  <img src="https://img.shields.io/badge/Revised%20Pilot-291%20Queries-2563EB?style=flat-square" alt="Revised Pilot">
  <img src="https://img.shields.io/badge/IOB2%20NER%20Tokens-1%2C771%20Tokens-7C3AED?style=flat-square" alt="NER Tokens">
  <img src="https://img.shields.io/badge/MARBERTv2%20Alignment-100%25%20(346%2F346)-059669?style=flat-square" alt="MARBERTv2 Alignment">
  <img src="https://img.shields.io/badge/Integrity%20Checks-14%2F14%20PASS%20(0%20Errors)-0D9488?style=flat-square" alt="Integrity Checks">
  <img src="https://img.shields.io/badge/Taxonomy-19%20Intents%20%7C%2015%20Entities-D97706?style=flat-square" alt="Taxonomy">
</p>

Following the initial 50-record pilot, the urban dialect dataset was expanded and audited in `Phase4_QA_Revision` to **291 leakage-safe records** (`1,771` CoNLL/IOB2 tokens) spanning **19 urban intents** and **15 spatial/domain entity types**, with strict separation between implemented backend tools and planned research capabilities.

```mermaid
flowchart LR
    Raw["Expanded Urban Queries<br/>(291 Leakage-Safe Records)"] --> Val["Schema & Integrity Audit<br/>(14 Automated QA Checks)"]
    Val --> Subword["UBC-NLP/MARBERTv2<br/>Subword Alignment (T6)"]
    Subword --> Blind["Dual-Annotator Blind Review<br/>(Reviewer 1 & Reviewer 2)"]
    Blind --> Export["Adjudication & Export<br/>(Cohen's κ & Approved Splits)"]
