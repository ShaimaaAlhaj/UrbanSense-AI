# -*- coding: utf-8 -*-
"""Assemble + execute the three deliverable notebooks from the validated engine."""
import os, nbformat as nbf
from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell
from nbconvert.preprocessors import ExecutePreprocessor

OUT = r"D:\Dialect_Analysis"

CONFIG = '''\
import os, sys
# ============================ CONFIG (edit for your env) =====================
# Local run: defaults below. On Kaggle/Colab: upload dialect_eda.py next to this
# notebook, set DATA_DIR to where you put the four datasets, then run all.
DATA_DIR = os.environ.get("DIALECT_DATA_DIR", r"D:\\Dialect_Datasets")
OUT_DIR  = os.environ.get("DIALECT_OUT_DIR",  r"D:\\Dialect_Analysis")
sys.path.insert(0, OUT_DIR)            # folder that contains dialect_eda.py
import dialect_eda as de
de.configure(DATA_DIR, OUT_DIR)
import pandas as pd
from IPython.display import Image, display
print("engine ready | data:", de.DATA_DIR)'''

def build(path, cells):
    nb = new_notebook()
    nb.cells = cells
    nb.metadata = {"kernelspec": {"name": "python3", "display_name": "Python 3",
                                  "language": "python"}, "language_info": {"name": "python"}}
    ep = ExecutePreprocessor(timeout=1200, kernel_name="python3")
    ep.preprocess(nb, {"metadata": {"path": OUT}})
    with open(path, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    # quick check: any error outputs?
    errs = [o for c in nb.cells if c.cell_type=="code" for o in c.get("outputs",[]) if o.get("output_type")=="error"]
    print(os.path.basename(path), "-> executed, error_cells:", len(errs))
    for e in errs[:2]:
        print("  !", e.get("ename"), str(e.get("evalue"))[:120])
    return len(errs)

def img(name, cap):
    return new_code_cell(f'display(Image(filename=os.path.join(de.VIZ_DIR,{name!r})))  # {cap}')

# ======================================================================= NB01
nb01 = [
 new_markdown_cell("# 01 · Dataset Inventory\n"
   "**Amman Urban Digital Twin — Dialect Data Validation Phase**\n\n"
   "Scope of this phase: *validate* four Arabic dialect resources before any modelling. "
   "This notebook covers **Task 1 — Inventory**: formats, schemas, record counts, splits, "
   "sources/citations/licensing, and the intended purpose of each dataset. "
   "Raw files are treated as **read-only**; nothing is written back to them.\n\n"
   "> Units differ and are **never** compared as equivalents: Alexandria = *conversations* "
   "(parallel EN↔dialect), JODA = *sentences* (diacritized), Maknuune = *lexicon entries*."),
 new_code_cell(CONFIG),
 new_markdown_cell("## 1.1 Inventory table\n"
   "`de.build_inventory()` loads every file once (cached) and returns a per-split summary "
   "plus a metadata dictionary. The summary is also written to `Dataset_Summary.csv`."),
 new_code_cell("summary, meta = de.build_inventory()\n"
   "summary.to_csv(os.path.join(de.OUT_DIR,'Dataset_Summary.csv'), index=False, encoding='utf-8-sig')\n"
   "summary"),
 new_markdown_cell("## 1.2 Schemas, purpose & provenance (per dataset)"),
 new_code_cell("for k,m in meta.items():\n"
   "    print('\\n==',k,'==')\n"
   "    for kk,vv in m.items():\n"
   "        print(f'  {kk}: {vv}')"),
 new_markdown_cell(
   "## 1.3 Sources, citations & licensing (from each dataset's own files)\n\n"
   "| Dataset | Unit | Source / citation | License |\n"
   "|---|---|---|---|\n"
   "| **Alexandria — Jordan** | conversations (EN↔JO dialect) | *Alexandria* multilingual dialectal conversation corpus, Jordanian subset (downloaded as parquet; no license file shipped locally — verify terms on the source hub before redistribution). | Verify at source |\n"
   "| **Alexandria — Palestine** | conversations (EN↔PS dialect) | *Alexandria* corpus, Palestinian subset. | Verify at source |\n"
   "| **JODA** | sentences (dialect → MSA correction → diacritized) | Abandah, Khaleel, Jafar, Abdel-Majeed, Hamdan, Suyyagh, Abdel-Karim, AlAwawdeh — *Jordanian Arabic to MSA Translation…*, JJCIT (accepted Jun 2025). Diacritized version: R. Otoum, MSc Thesis, University of Jordan, Jun 2025. Contact: abandah@ju.edu.jo. | **CC BY 4.0** |\n"
   "| **Maknuune** | lexicon entries | *Maknuune v1.0.1* — open Palestinian Arabic lexicon. | **CC BY-SA 4.0** |\n\n"
   "All four are kept in their original form; this phase only reads them."),
]

# ======================================================================= NB02
nb02 = [
 new_markdown_cell("# 02 · Data Quality Assessment\n"
   "**Task 2** — each dataset assessed independently for missing/empty text, exact & "
   "near-duplicate records, encoding artefacts (zero-width characters, replacement chars), "
   "dialect-label consistency, Arabic vs non-Arabic content, code-switching & Arabizi, "
   "orthographic (spelling) variation, cross-split **leakage**, Jordanian↔Palestinian "
   "differences, and bias/limitations — with representative examples. Figures are computed "
   "from the actual data (no fabricated numbers)."),
 new_code_cell(CONFIG),
 new_markdown_cell("## 2.1 Text-quality scorecard\n"
   "Per text field: rows, blank, exact duplicates, normalized near-duplicates, rows with "
   "zero-width chars, non-Arabic rows, code-switching rows, Arabizi rows, token stats."),
 new_code_cell("Q = de.assess_quality()\n"
   "txt = {k:v for k,v in Q.items() if isinstance(v,dict) and 'rows' in v and 'tok_mean' in v}\n"
   "cols=['rows','blank','exact_dupes','near_dupes_norm','zero_width_rows','nonarabic_rows','codeswitch_rows','arabizi_rows','tok_mean','tok_median','tok_max']\n"
   "pd.DataFrame({k:{c:v.get(c) for c in cols} for k,v in txt.items()}).T"),
 new_markdown_cell("## 2.2 Representative examples of detected issues"),
 new_code_cell(
   "def show(title, items):\n"
   "    print(title)\n"
   "    for x in (items or []): print('   •', x)\n"
   "show('JODA-train — zero-width-char rows (e.g. U+200B):', Q['JODA-train (Text)']['zero_width_ex'])\n"
   "show('JODA-train — exact duplicate sentences:', Q['JODA-train (Text)']['exact_dup_ex'])\n"
   "show('Alexandria-Jordan — code-switching turns (Arabic+Latin):', Q['Alexandria-Jordan (dialect turns)']['codeswitch_ex'])\n"
   "show('Alexandria-Palestine — non-Arabic / mostly-Latin turns:', Q['Alexandria-Palestine (dialect turns)']['nonarabic_ex'])"),
 new_markdown_cell("## 2.3 Cross-split leakage (normalized-text overlap)\n"
   "Train/dev/test must not share records. Alexandria is also checked by `conv_id`."),
 new_code_cell(
   "print('JODA (normalized Text overlap):', Q['JODA (leakage Text)'])\n"
   "for c in ['Alexandria-Jordan (dialect turns)','Alexandria-Palestine (dialect turns)']:\n"
   "    print(c)\n"
   "    print('   norm-text:', Q[c]['leakage_norm_text'])\n"
   "    print('   conv_id  :', Q[c]['leakage_conv_id'])"),
 new_markdown_cell("## 2.4 Dialect-label consistency & contributor concentration (bias)"),
 new_code_cell(
   "for c in ['Alexandria-Jordan (dialect turns)','Alexandria-Palestine (dialect turns)']:\n"
   "    q=Q[c]; print(c)\n"
   "    print('   dialect labels (%d):'%len(q['dialect_labels']), list(q['dialect_labels'].items())[:6])\n"
   "    print('   top-translator share: %.1f%%'%q['top_translator_share_pct'])\n"
   "print('\\nMaknuune — top-annotator share: %.1f%%'%Q['Maknuune (lexicon)']['top_annotator_share_pct'])\n"
   "print('JODA-train — Source dist:', list(Q['JODA-train (Text)']['source_dist'].items())[:6])\n"
   "print('JODA-train — Type dist :', Q['JODA-train (Text)']['type_dist'])"),
 new_markdown_cell("## 2.5 Orthographic (spelling) variation — analysis-only normalization evidence"),
 new_code_cell(
   "for c in ['Alexandria-Jordan (dialect turns)','Alexandria-Palestine (dialect turns)','JODA-train (Text)']:\n"
   "    print(c, Q[c]['spelling'])"),
 new_markdown_cell("## 2.6 Maknuune (lexicon-specific quality)"),
 new_code_cell("mk=Q['Maknuune (lexicon)']\n"
   "pd.Series({k:mk[k] for k in ['rows','unique_lemmas','unique_roots','unique_forms','missing_gloss','missing_gloss_msa','missing_example','dup_lemma_analysis']})"),
 new_markdown_cell("## 2.7 Quality figures"),
 img("12_code_switch.png","code-switching rate"),
 img("13_missing_dupes.png","blank & duplicate rates"),
 new_markdown_cell(
   "### Key quality findings\n"
   "- **Clean on the basics:** ~0 blank text; duplicates are tiny (<0.2%); JODA `Corrected`/`Diacritized` fully populated.\n"
   "- **Encoding:** JODA carries **zero-width spaces (U+200B)** in ~180 train rows → strip before tokenizing.\n"
   "- **Leakage:** Alexandria splits are clean by `conv_id`; JODA has a **small normalized-text overlap** across splits (~15 train/test) worth removing before evaluation.\n"
   "- **Label coverage/bias:** Alexandria-**Jordan is a single sub-dialect** (*Irbidi*) while Palestine spans **11** sub-dialects; one translator contributes ~1/3 of JO. Maknuune is attributed almost entirely to one annotator field.\n"
   "- **Script mix:** Arabic-script throughout; code-switching ~2–3% in Alexandria, ~0% in JODA; Arabizi effectively absent.\n"
   "- **Orthographic variation** (hamza-alef, ة/ه, ى/ي) is substantial → normalize for matching, **keep raw** for generation."),
]

# ======================================================================= NB03
nb03 = [
 new_markdown_cell("# 03 · Exploratory Data Analysis\n"
   "**Task 3** — sizes & distributions, conversation turns, length & vocabulary, frequent "
   "words & Zipf, dialect-specific expressions, Jordanian↔Palestinian vocabulary overlap, "
   "code-switching, and split distributions. All figures are generated from the real data by "
   "`de.run_eda()` and saved under `visualizations/`."),
 new_code_cell(CONFIG),
 new_code_cell("E = de.run_eda(save=True)\n"
   "print('records:', E['records_by_dataset'])\n"
   "print('vocab   :', E['vocab'])\n"
   "print('token_len:', E['token_len'], '| turns/conv:', E['turns_per_conv_mean'])\n"
   "print('JO↔PS Jaccard:', E['jo_ps_jaccard'], E['jo_ps_counts'])\n"
   "print('code-switch %:', E['code_switch_pct'])"),
 new_markdown_cell("## 3.1 Sizes, splits & conversation structure"),
 img("01_dataset_sizes.png","sizes"), img("02_alex_splits.png","splits"),
 img("03_alex_turns_per_conv.png","turns/conv"),
 new_markdown_cell("## 3.2 Length & vocabulary"),
 img("04_token_length.png","token length"), img("05_vocab_sizes.png","vocab size"),
 new_markdown_cell("## 3.3 Frequent words & Zipf"),
 img("06_top_words_alex_jo.png","top JO"), img("07_top_words_alex_ps.png","top PS"),
 img("08_top_words_joda.png","top JODA"), img("09_zipf.png","Zipf"),
 new_markdown_cell("## 3.4 Jordanian ↔ Palestinian: overlap & distinctive expressions\n"
   "Distinctive words below are strong dialect discriminators — e.g. currency **دينار** (JO) vs "
   "**شيكل** (PS), cities (اربد/البترا vs نابلس/الخليل), and function words (**ايش** PS vs **شو**)."),
 img("10_jo_ps_overlap.png","overlap"), img("11_jo_ps_distinctive.png","distinctive"),
 new_markdown_cell("## 3.5 Code-switching, data-quality rates & source composition"),
 img("12_code_switch.png","code-switch"), img("13_missing_dupes.png","missing/dupes"),
 img("14_alex_domains.png","domains"), img("15_joda_source_type.png","JODA source/type"),
 img("16_maknuune_coverage.png","Maknuune"),
 new_markdown_cell(
   "### EDA highlights\n"
   "- **Volume (different units):** JODA ≈ 59k sentences, Maknuune ≈ 36k lexicon entries, "
   "Alexandria ≈ 7.8k conversations (PS > JO ~2:1).\n"
   "- **Length:** short texts — Alexandria turns ~12–13 tokens, JODA sentences ~9; conversations average ~3 turns.\n"
   "- **Vocabulary:** JODA richest (~84k forms); Alexandria-PS (~35k) > Alexandria-JO (~20k); Maknuune ~27k forms.\n"
   "- **JO↔PS overlap** is moderate (**Jaccard ≈ 0.37**): a shared Levantine core plus clearly separable dialectal vocabulary.\n"
   "- Word frequencies follow a classic **Zipf** curve; domains are balanced across 11 topics."),
]

if __name__ == "__main__":
    total = 0
    total += build(os.path.join(OUT,"01_Dataset_Inventory.ipynb"), nb01)
    total += build(os.path.join(OUT,"02_Data_Quality_Assessment.ipynb"), nb02)
    total += build(os.path.join(OUT,"03_Exploratory_Data_Analysis.ipynb"), nb03)
    print("\nALL DONE — total error cells:", total)
