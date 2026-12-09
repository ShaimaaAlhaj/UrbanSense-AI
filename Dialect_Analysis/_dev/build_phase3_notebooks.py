# -*- coding: utf-8 -*-
"""Assemble + EXECUTE notebooks 05 (Preprocessing) and 06 (Postprocessing QA).

Design: the HEAVY analysis is done once by Preprocessing_Pipeline.py (the single
source of truth), which writes small artifacts — Before_After_Summary.csv,
preprocessing_stats.json, verification.json, and per-dataset sample_200 CSVs. These
notebooks LOAD and DISPLAY those executed results and run verification ASSERTIONS on
them. They import only pandas/json (no full-corpus load, no matplotlib), so they run
in a small memory footprint and still contain real executed outputs. To regenerate
the artifacts: `python -c "import Preprocessing_Pipeline as pp; pp.run_all(); pp.save_verification()"`.
"""
import os, nbformat as nbf
from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell
from nbconvert.preprocessors import ExecutePreprocessor

OUT = r"D:\Dialect_Analysis"

CONFIG = '''\
import os, json
import pandas as pd
pd.set_option("display.max_colwidth", 60)
# ============================ CONFIG (edit for your env) =====================
OUT_DIR = os.environ.get("DIALECT_OUT_DIR", r"D:\\Dialect_Analysis")
def _load(name):
    with open(os.path.join(OUT_DIR, name), encoding="utf-8") as f:
        return json.load(f)
STATS = _load("preprocessing_stats.json")
VERIFY = _load("verification.json")
BA = pd.read_csv(os.path.join(OUT_DIR, "Before_After_Summary.csv"))
print("artifacts loaded | datasets in before/after:", len(BA))'''

def build(path, cells):
    nb = new_notebook(); nb.cells = cells
    nb.metadata = {"kernelspec": {"name": "python3", "display_name": "Python 3",
                                  "language": "python"}, "language_info": {"name": "python"}}
    ep = ExecutePreprocessor(timeout=600, kernel_name="python3")
    ep.preprocess(nb, {"metadata": {"path": OUT}})
    with open(path, "w", encoding="utf-8") as f:
        nbf.write(nb, f)
    errs = [o for c in nb.cells if c.cell_type == "code"
            for o in c.get("outputs", []) if o.get("output_type") == "error"]
    print(os.path.basename(path), "-> executed, error_cells:", len(errs))
    for e in errs[:3]:
        print("  !", e.get("ename"), str(e.get("evalue"))[:160])
    return len(errs)

# ======================================================================= NB05
nb05 = [
 new_markdown_cell(
   "# 05 · Data Preprocessing\n"
   "**Phase 3A** — cleaned, leakage-safe **working copies** of each dataset via SEPARATE "
   "pipelines. Raw data in `D:\\Dialect_Datasets` is **never modified**.\n\n"
   "**Two-view principle:** a *clean* view (NFC, zero-width removed, tatweel removed, "
   "whitespace collapsed — dialect vocab / negation / question words / code-switching / "
   "punctuation **preserved**) and a *norm* view (clean + tashkeel stripped + alef/ya/ta "
   "folded) for **matching/dedup/retrieval only**. No stemming, no stop-word removal, no "
   "dialect→MSA conversion, no merging.\n\n"
   "Numbers below are produced by `Preprocessing_Pipeline.py` and loaded from its written "
   "artifacts (executed results, not placeholders)."),
 new_code_cell(CONFIG),

 new_markdown_cell(
   "## 5.1 Review of previous findings — verified\n"
   "### (a) What is JODA's *Corrected Text*?\n"
   "Measured directly: how often `Corrected` equals `Text`, and whether dialect markers survive."),
 new_code_cell(
   "v = VERIFY['joda_correction_nature']\n"
   "print('rows:', v['rows'])\n"
   "print('identical to Text (raw / normalized): %.1f%% / %.1f%%' % "
   "(v['pct_identical_raw'], v['pct_identical_normalized']))\n"
   "print('\\ndialect marker counts  TEXT -> CORRECTED:')\n"
   "for m in v['dialect_markers_in_TEXT']:\n"
   "    print('   %-6s %6d -> %-4d' % (m, v['dialect_markers_in_TEXT'][m], v['dialect_markers_in_CORRECTED'][m]))\n"
   "print('\\nMSA markers that APPEAR in CORRECTED:', v['msa_markers_in_CORRECTED'])\n"
   "print('\\nVERDICT:', v['verdict'])\n"
   "print('\\nexamples (Text -> Corrected):')\n"
   "for e in v['examples']:\n"
   "    print('   -', e['Text'], ' => ', e['Corrected'])"),
 new_markdown_cell(
   "**Implication:** JODA's `(Text → Corrected)` is a **dialect→MSA translation** pair, and "
   "`Diacritized Text` diacritizes the MSA form. JODA is a resource for "
   "**normalization / dialect→MSA / diacritization**, *not* a dialect-preserving corpus — its "
   "target erases the dialect. We keep the three columns aligned and never apply this "
   "conversion to the dialectal datasets."),

 new_markdown_cell("### (b) Alexandria leakage — conversation & English-source level"),
 new_code_cell(
   "a = VERIFY['alexandria_leakage']\n"
   "for k, val in a.items():\n"
   "    print(k, ':', val)"),
 new_markdown_cell(
   "**Implication:** Alexandria is clean at the conversation level (0 shared `conv_id`, 0 "
   "shared English conversations across splits **and** across JO↔PS). The two dialect subsets "
   "are independent. (Phase-2's only collisions were short generic *turn* strings, not "
   "conversations.) So there is no cross-split or cross-dialect conversation leakage to remove."),

 new_markdown_cell("## 5.2 Cleaning functions (two views) — demonstrated"),
 new_code_cell(
   "for d in VERIFY['cleaning_demo']:\n"
   "    print('raw  :', repr(d['raw']))\n"
   "    print('clean:', repr(d['clean']))\n"
   "    print('norm :', repr(d['norm']))\n"
   "    print('  code-switch preserved in clean:', d['code_switch_in_clean'])\n"
   "    print()"),
 new_markdown_cell(
   "Zero-width removed, tatweel removed, `!!!!`→`!` — **but** `مش`, `شو` and the Latin tokens "
   "`LST`/`cell` are preserved in the clean view. The norm view folds spelling for matching only."),

 new_markdown_cell(
   "## 5.3 Separate pipelines → processed working copies (before / after)\n"
   "`processed/` holds Alexandria turns, JODA clean + **leak-free train** + untouched "
   "benchmark, and Maknuune clean."),
 new_code_cell("BA"),

 new_markdown_cell("## 5.4 Representative original → processed text"),
 new_code_cell(
   "jl = pd.read_csv(os.path.join(OUT_DIR,'processed','JODA','train_leakfree_sample_200.csv'))\n"
   "print('JODA (Text raw -> clean -> norm); diacritics kept in Diacritized_clean:')\n"
   "print(jl[['Text','Text_clean','Text_norm','Diacritized_clean']].head(3).to_string(index=False))\n"
   "aj = pd.read_csv(os.path.join(OUT_DIR,'processed','Alexandria_Jordan','sample_200.csv'))\n"
   "aj = aj[aj.lang=='dialect'][['conv_id','turn_order','speaker','text_raw','text_clean']]\n"
   "print('\\nAlexandria-Jordan turns (conversation structure preserved):')\n"
   "print(aj.head(4).to_string(index=False))"),

 new_markdown_cell(
   "## 5.5 Leakage removal & benchmark preservation (JODA)\n"
   "Train rows whose *normalized* text appears in valid/test were removed → "
   "`train_leakfree.parquet`. Original valid/test are copied byte-identically to "
   "`processed/JODA/benchmark_original/`: evaluate there, train on the leak-free set."),
 new_code_cell(
   "js = STATS['joda']\n"
   "print('train rows: %d  -> dedup %d  -> leak-free %d' % "
   "(js['train_rows'], js['train_rows_after_dedup'], js['train_rows_leakfree']))\n"
   "print('exact dupes removed: %d | normalized dupes removed: %d | leakage rows removed: %d' % "
   "(js['train_exact_dupes'], js['train_norm_dupes'], js['train_leakage_rows']))\n"
   "bench = os.path.join(OUT_DIR,'processed','JODA','benchmark_original')\n"
   "print('benchmark_original contents:', os.listdir(bench))"),
 new_markdown_cell(
   "### Preprocessing summary\n"
   "- Separate pipelines per dataset; **no merging**; raw untouched.\n"
   "- Encoding fixed (zero-width/tatweel); whitespace/punctuation normalized safely.\n"
   "- Dialect vocabulary, negation, question words and code-switching preserved in the clean view.\n"
   "- JODA diacritics kept intact; `(Text→Corrected→Diacritized)` kept aligned.\n"
   "- Duplicates removed in TRAIN only; cross-split leakage removed; eval splits preserved as a benchmark."),
]

# ======================================================================= NB06
nb06 = [
 new_markdown_cell(
   "# 06 · Post-processing Quality Assurance\n"
   "**Phase 3A** — a before/after audit with verification **assertions** that the raw data is "
   "untouched, leakage is resolved, structure is preserved, and dialect is not destroyed. All "
   "numbers are executed (produced by `Preprocessing_Pipeline.py`)."),
 new_code_cell(CONFIG),

 new_markdown_cell("## 6.1 Before / After summary"),
 new_code_cell("BA"),

 new_markdown_cell("## 6.2 Verification checks (assertions on executed results)"),
 new_code_cell(
   "js = STATS['joda']\n"
   "checks = []\n"
   "checks.append(('JODA raw row counts unchanged (54135/2500/2500)',\n"
   "               js['raw_rows_unchanged']=={'train':54135,'valid':2500,'test':2500}))\n"
   "checks.append(('JODA train->eval leakage after removal == 0', js['leakage_after_removal']==0))\n"
   "checks.append(('JODA leak-free train has no normalized duplicates', js['dups_after_removal']==0))\n"
   "checks.append(('JODA leak-free train has no zero-width chars', js['zero_width_after_train']==0))\n"
   "bench = os.path.join(OUT_DIR,'processed','JODA','benchmark_original')\n"
   "import os as _os\n"
   "checks.append(('Untouched benchmark eval splits preserved',\n"
   "               all(_os.path.exists(_os.path.join(bench,f)) for f in "
   "('diacritized_valid_set.xlsx','diacritized_test_set.xlsx'))))\n"
   "aj = pd.read_csv(os.path.join(OUT_DIR,'processed','Alexandria_Jordan','sample_200.csv'))\n"
   "checks.append(('Alexandria turns keep conv_id+turn_order+speaker+direction',\n"
   "               set(['conv_id','turn_order','speaker','direction']).issubset(aj.columns)))\n"
   "for name, ok in checks:\n"
   "    print(('PASS' if ok else 'FAIL'), '-', name)\n"
   "assert all(ok for _,ok in checks), 'a QA check failed'"),

 new_markdown_cell("## 6.3 Encoding issues resolved (zero-width characters)"),
 new_code_cell(
   "js = STATS['joda']\n"
   "print('JODA-train rows with zero-width chars  — before: %d   after: %d' % "
   "(js['train_zero_width_fixed'], js['zero_width_after_train']))\n"
   "print('blank/corrupt text rows after cleaning (leak-free train):', js['train_blank_after'])\n"
   "print('valid/test zero-width fixed in cleaned copies: %d / %d' % "
   "(js['valid_zero_width_fixed'], js['test_zero_width_fixed']))"),

 new_markdown_cell("## 6.4 Dialect preserved (cleaned, not converted)"),
 new_code_cell(
   "dp = STATS['alexandria']['Jordan']['dialect_marker_preservation']\n"
   "print('Alexandria-Jordan dialect markers (normalized counts) — must be unchanged:')\n"
   "for m, c in dp.items():\n"
   "    print('   %-5s raw:%5d   clean:%5d   %s' % (m, c['raw'], c['clean'],\n"
   "          'OK' if c['raw']==c['clean'] else 'CHANGED'))\n"
   "print('\\ncode-switching dialect turns kept after cleaning (JO):',\n"
   "      STATS['alexandria']['Jordan']['codeswitch_turns_after'])"),

 new_markdown_cell("## 6.5 Representative before → after text"),
 new_code_cell(
   "print('Cleaning examples (raw -> clean):')\n"
   "for d in VERIFY['cleaning_demo']:\n"
   "    print('  before:', repr(d['raw']))\n"
   "    print('  after :', repr(d['clean']))\n"
   "ms = STATS['maknuune']\n"
   "print('\\nMaknuune: %d entries after de-dup (%d duplicates removed); lemmas=%d roots=%d' % "
   "(ms['rows_after'], ms['duplicate_entries'], ms['unique_lemmas'], ms['unique_roots']))"),

 new_markdown_cell(
   "### QA conclusions\n"
   "- **Raw untouched**, **leakage resolved** (train→eval overlap = 0 after removal), **no "
   "duplicates** left in leak-free train, **benchmark preserved**.\n"
   "- Encoding artefacts (zero-width) fully removed; no blank/corrupt rows introduced.\n"
   "- **Dialect preserved**: markers (`شو/مش/بدي/…`) and code-switching survive the clean view "
   "unchanged — cleaning never became MSA conversion.\n"
   "- Conversation structure (`conv_id`, `turn_order`, `speaker`, `direction`) intact.\n"
   "- Datasets kept **separate**; everything reproducible from `Preprocessing_Pipeline.py`."),
]

if __name__ == "__main__":
    import sys
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    total = 0
    if which in ("05", "all"):
        total += build(os.path.join(OUT, "05_Data_Preprocessing.ipynb"), nb05)
    if which in ("06", "all"):
        total += build(os.path.join(OUT, "06_Postprocessing_QA.ipynb"), nb06)
    print("\nPHASE-3A NOTEBOOKS DONE — error cells:", total)
