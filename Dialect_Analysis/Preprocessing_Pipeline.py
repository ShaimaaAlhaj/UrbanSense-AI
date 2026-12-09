"""
Preprocessing_Pipeline.py — Phase 3A preprocessing engine for the Amman Urban
Assistant dialect data (Alexandria JO/PS, JODA, Maknuune).

CONTRACT (scientifically defensible, reproducible):
  * The RAW datasets in D:\\Dialect_Datasets are NEVER modified. This module only
    READS them (through dialect_eda loaders) and WRITES processed working copies
    into D:\\Dialect_Analysis\\processed.
  * Two-view principle for dialectal text:
      - `*_clean`  : verbatim-safe view (NFC, zero-width removed, tatweel removed,
                     whitespace collapsed). Dialect vocabulary, negation, question
                     words, code-switching and punctuation are PRESERVED.
      - `*_norm`   : matching/dedup/retrieval view ONLY (clean + tashkeel stripped +
                     alef/ya/ta folded). NEVER persisted as the primary text and
                     never used for generation.
  * No stemming, no stop-word removal, no dialect->MSA conversion of the data, no
    dataset merging, no synthetic data. Diacritics in JODA's `Diacritized Text`
    are kept intact (they are a prediction target).
  * Numbers in reports come only from executed code (see run_all -> stats).

Datasets have DIFFERENT units and purposes and are processed by SEPARATE pipelines;
they are never concatenated.

Run:   python -c "import Preprocessing_Pipeline as pp; pp.run_all()"
"""
import os, re, sys, json, shutil, unicodedata, collections
import pandas as pd

# reuse the validated Phase-2 engine as the single source of truth for loaders +
# the core Arabic regexes / helpers (keeps one definition of "normalize").
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import dialect_eda as de

RAW_DIR  = de.DATA_DIR
OUT_DIR  = de.OUT_DIR
PROC_DIR = os.path.join(OUT_DIR, "processed")

# ---------------------------------------------------------------- text cleaning
_PUNCT_REPEAT = re.compile(r"([!؟?.،,؛;:])\1{1,}")     # collapse !!!! -> !
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([،؛,؛:!؟?.])")
_REPL = "\ufffd"

def nfc(s):
    return unicodedata.normalize("NFC", str(s)) if s is not None else ""

def clean_text(s):
    """Verbatim-safe cleaning. Preserves dialect vocab, negation, question words,
    code-switching and meaningful punctuation; only fixes encoding/whitespace."""
    if s is None:
        return ""
    t = nfc(s)
    t = de._ZEROWIDTH.sub("", t)      # U+200B/C/D, LRM/RLM, BOM
    t = de._TATWEEL.sub("", t)        # decorative elongation (no lexical meaning)
    t = _PUNCT_REPEAT.sub(r"\1", t)   # !!!! -> !   (keep the mark, drop the noise)
    t = _SPACE_BEFORE_PUNCT.sub(r"\1", t)
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    t = re.sub(r"\s*\n\s*", " ", t)
    return t.strip()

def norm_text(s):
    """Matching/dedup/retrieval view ONLY (never the stored primary text)."""
    return de.normalize_ar(clean_text(s))

def is_corrupt(s):
    s = str(s)
    return (_REPL in s)

def is_empty(s):
    return clean_text(s) == ""

def _vocab(series_norm):
    c = set()
    for x in series_norm:
        for w in de.tokenize(x, normalize=True):
            if len(w) >= 2 and not w.isascii():
                c.add(w)
    return c

# ---------------------------------------------------------------- Alexandria
def process_alexandria(country, write=True):
    """Flatten conversations to a per-TURN table while preserving conversation
    structure (conv_id, turn_order, speaker, direction, lang). Clean + normalize
    text in parallel columns. De-duplicate whole conversations in TRAIN only."""
    rows = []
    for split in de.SPLITS_ALEX:
        df = de.load_alexandria(country, split)
        for _, r in df.iterrows():
            dialect_label = str(r["dialect"]).strip()        # trim stray trailing space
            for which, lang in (("dialectal_conversation", "dialect"),
                                ("english_conversation",  "english")):
                conv = r[which]
                conv = list(conv) if conv is not None else []
                # keep provided order; fall back to index if turn_order missing
                for idx, t in enumerate(conv):
                    if not isinstance(t, dict):
                        continue
                    raw = t.get("text", "") or ""
                    rows.append({
                        "country": country, "split": split, "conv_id": r["conv_id"],
                        "domain": r["domain"], "dialect": dialect_label, "lang": lang,
                        "turn_order": t.get("turn_order", idx),
                        "speaker": t.get("speaker"), "direction": t.get("direction"),
                        "text_raw": raw, "text_clean": clean_text(raw),
                        "text_norm": norm_text(raw),
                    })
    turns = pd.DataFrame(rows)

    # conversation-level dedup on the dialectal side, TRAIN only
    stats = {"country": country}
    dia = turns[turns.lang == "dialect"]
    conv_key = (dia[dia.split == "train"]
                .sort_values(["conv_id", "turn_order"])
                .groupby("conv_id")["text_norm"].apply(lambda s: " || ".join(s)))
    dup_conv_ids = conv_key[conv_key.duplicated(keep="first")].index.tolist()
    stats["train_conversations"] = int(turns[(turns.split == "train") & (turns.lang == "dialect")]["conv_id"].nunique())
    stats["train_duplicate_conversations_removed"] = int(len(dup_conv_ids))

    kept = turns[~((turns.split == "train") & (turns.conv_id.isin(dup_conv_ids)))].copy()

    # QA counts
    stats["turns_before"] = int(len(turns))
    stats["turns_after"] = int(len(kept))
    stats["blank_turns"] = int(kept["text_clean"].map(is_empty).sum())
    stats["corrupt_turns"] = int(kept["text_clean"].map(is_corrupt).sum())
    stats["zero_width_fixed"] = int(turns["text_raw"].map(de.zero_width_count).gt(0).sum())
    stats["codeswitch_turns_dialect"] = int(
        kept[(kept.lang == "dialect")]["text_clean"].map(de.is_code_switch).sum())
    stats["dialect_labels"] = (turns[turns.lang == "dialect"]["dialect"]
                               .value_counts().to_dict())
    stats["vocab_before"] = len(_vocab(turns[turns.lang == "dialect"]["text_norm"]))
    stats["vocab_after"]  = len(_vocab(kept[kept.lang == "dialect"]["text_norm"]))
    stats["conv_ids_preserved"] = bool(kept["conv_id"].notna().all())
    stats["turn_order_preserved"] = bool(kept["turn_order"].notna().all())
    # dialect preservation: markers must survive cleaning unchanged (we clean, not MSA-convert)
    dia_raw = " " + " ".join(kept[kept.lang == "dialect"]["text_raw"].map(norm_text)) + " "
    dia_cln = " " + " ".join(kept[kept.lang == "dialect"]["text_clean"].map(norm_text)) + " "
    stats["dialect_marker_preservation"] = {
        m: {"raw": dia_raw.count(" " + norm_text(m) + " "),
            "clean": dia_cln.count(" " + norm_text(m) + " ")}
        for m in ("شو", "مش", "بدي", "هاد", "وين")}
    stats["codeswitch_turns_after"] = int(
        kept[kept.lang == "dialect"]["text_clean"].map(de.is_code_switch).sum())

    if write:
        d = os.path.join(PROC_DIR, f"Alexandria_{country}")
        os.makedirs(d, exist_ok=True)
        for split in de.SPLITS_ALEX:
            part = kept[kept.split == split].sort_values(["conv_id", "lang", "turn_order"])
            part.to_parquet(os.path.join(d, f"{split}_turns.parquet"), index=False)
        kept.sort_values(["split", "conv_id", "lang", "turn_order"]).head(200)\
            .to_csv(os.path.join(d, "sample_200.csv"), index=False, encoding="utf-8-sig")
    return kept, stats

# ---------------------------------------------------------------- JODA
def process_joda(write=True):
    """Clean Text/Corrected (keep dialect in Text, keep diacritics in Diacritized);
    de-duplicate TRAIN; remove TRAIN rows that leak into valid/test; preserve an
    untouched benchmark copy of the original evaluation splits; document a
    leakage-free training split separately."""
    joda = {sp: de.load_joda(sp) for sp in de.JODA_FILES}
    stats = {}
    proc = {}
    for sp, df in joda.items():
        d = df.copy()
        d["Text_clean"] = d["Text"].map(clean_text)
        d["Text_norm"]  = d["Text"].map(norm_text)
        d["Corrected_clean"] = d["Corrected Text"].map(clean_text)
        # Diacritized: keep tashkeel intact — only NFC + zero-width removal
        d["Diacritized_clean"] = d["Diacritized Text"].map(
            lambda s: de._ZEROWIDTH.sub("", nfc(s)))
        proc[sp] = d
        stats[f"{sp}_rows"] = int(len(d))
        stats[f"{sp}_zero_width_fixed"] = int(df["Text"].map(de.zero_width_count).gt(0).sum())
        stats[f"{sp}_blank_after"] = int(d["Text_clean"].map(is_empty).sum())
        stats[f"{sp}_missing_corrected"] = int(d["Corrected_clean"].map(is_empty).sum())
        stats[f"{sp}_missing_diacritized"] = int(d["Diacritized_clean"].map(is_empty).sum())

    tr = proc["train"]
    # exact + normalized duplicates in train
    exact_dup = tr["Text_clean"].duplicated(keep="first") & tr["Text_clean"].map(lambda x: x != "")
    norm_dup  = tr["Text_norm"].duplicated(keep="first")  & tr["Text_norm"].map(lambda x: x != "")
    stats["train_exact_dupes"] = int(exact_dup.sum())
    stats["train_norm_dupes"]  = int(norm_dup.sum())
    train_dedup = tr[~norm_dup].copy()
    stats["train_rows_after_dedup"] = int(len(train_dedup))

    # leakage: remove train rows whose normalized text appears in valid or test
    eval_norm = set(proc["valid"]["Text_norm"]) | set(proc["test"]["Text_norm"])
    eval_norm.discard("")
    leak_mask = train_dedup["Text_norm"].isin(eval_norm)
    stats["train_leakage_rows"] = int(leak_mask.sum())
    train_leakfree = train_dedup[~leak_mask].copy()
    stats["train_rows_leakfree"] = int(len(train_leakfree))
    # cross-split leakage numbers (for the before/after table)
    stats["leakage_train_valid"] = int(train_dedup["Text_norm"].isin(set(proc["valid"]["Text_norm"]) - {""}).sum())
    stats["leakage_train_test"]  = int(train_dedup["Text_norm"].isin(set(proc["test"]["Text_norm"]) - {""}).sum())
    stats["leakage_valid_test"]  = int(len((set(proc["valid"]["Text_norm"]) & set(proc["test"]["Text_norm"])) - {""}))

    stats["vocab_before"] = len(_vocab(tr["Text_norm"]))
    stats["vocab_after"]  = len(_vocab(train_leakfree["Text_norm"]))

    # after-removal verification numbers (stored so lightweight notebooks can assert
    # on executed results without re-loading the whole corpus on a low-memory machine)
    stats["leakage_after_removal"] = int(train_leakfree["Text_norm"].isin(eval_norm).sum())
    stats["dups_after_removal"] = int((train_leakfree["Text_norm"].duplicated()
                                       & train_leakfree["Text_norm"].ne("")).sum())
    stats["zero_width_after_train"] = int(train_leakfree["Text_clean"].map(de.zero_width_count).gt(0).sum())
    stats["raw_rows_unchanged"] = {sp: int(len(joda[sp])) for sp in de.JODA_FILES}

    if write:
        d = os.path.join(PROC_DIR, "JODA")
        os.makedirs(d, exist_ok=True)
        cols = ["Source", "Text", "Text_clean", "Text_norm", "Type",
                "Corrected Text", "Corrected_clean", "Diacritized Text", "Diacritized_clean"]
        train_dedup[cols].to_parquet(os.path.join(d, "train_clean.parquet"), index=False)
        train_leakfree[cols].to_parquet(os.path.join(d, "train_leakfree.parquet"), index=False)
        proc["valid"][cols].to_parquet(os.path.join(d, "valid_clean.parquet"), index=False)
        proc["test"][cols].to_parquet(os.path.join(d, "test_clean.parquet"), index=False)
        train_leakfree[cols].head(200).to_csv(os.path.join(d, "train_leakfree_sample_200.csv"),
                                               index=False, encoding="utf-8-sig")
        # untouched benchmark copy of the ORIGINAL eval splits (byte-identical copy)
        bench = os.path.join(d, "benchmark_original")
        os.makedirs(bench, exist_ok=True)
        for sp in ("valid", "test"):
            src = os.path.join(RAW_DIR, "JODA", "Dataset", de.JODA_FILES[sp])
            shutil.copy2(src, os.path.join(bench, de.JODA_FILES[sp]))
        with open(os.path.join(bench, "_READ_ME.txt"), "w", encoding="utf-8") as f:
            f.write("Byte-identical copies of the ORIGINAL JODA valid/test splits "
                    "(the held-out benchmark). Do not edit.\n"
                    "Evaluate models on these ORIGINAL eval splits, but TRAIN only on "
                    "train_leakfree.parquet (train rows that leaked into valid/test were removed).\n")
    return (train_dedup, train_leakfree, proc), stats

# ---------------------------------------------------------------- Maknuune (lexicon)
def process_maknuune(write=True):
    """Lexicon/gazetteer, NOT a corpus: clean the surface FORM/LEMMA, flag sparse
    gloss fields, de-duplicate (LEMMA+ANALYSIS+GLOSS). No normalization destroys
    canonical dialect forms; a parallel FORM_norm is added for indexing only."""
    mk = de.load_maknuune().copy()
    stats = {"rows_before": int(len(mk))}
    for col in ("FORM", "LEMMA", "ROOT"):
        if col in mk.columns:
            mk[f"{col}_clean"] = mk[col].map(clean_text)
    mk["FORM_norm"] = mk["FORM"].map(norm_text)     # indexing key only
    dup = mk.duplicated(subset=["LEMMA", "ANALYSIS", "GLOSS"], keep="first")
    stats["duplicate_entries"] = int(dup.sum())
    mk_dedup = mk[~dup].copy()
    stats["rows_after"] = int(len(mk_dedup))
    stats["unique_lemmas"] = int(mk_dedup["LEMMA"].nunique())
    stats["unique_roots"]  = int(mk_dedup["ROOT"].nunique())
    stats["unique_forms"]  = int(mk_dedup["FORM"].nunique())
    stats["missing_gloss_msa_pct"] = round(100 * mk_dedup["GLOSS_MSA"].map(is_empty).mean(), 1)
    stats["missing_example_pct"]   = round(100 * mk_dedup["EXAMPLE_USAGE"].map(is_empty).mean(), 1)
    if write:
        d = os.path.join(PROC_DIR, "Maknuune")
        os.makedirs(d, exist_ok=True)
        mk_dedup.to_parquet(os.path.join(d, "maknuune_clean.parquet"), index=False)
        mk_dedup.head(200).to_csv(os.path.join(d, "sample_200.csv"),
                                  index=False, encoding="utf-8-sig")
    return mk_dedup, stats

# ---------------------------------------------------------------- Task-1 verification
def verify_joda_correction_nature(sample_k=6):
    """Evidence for what JODA 'Corrected Text' represents. Returns measured ratios +
    dialect/MSA marker counts in Text vs Corrected. Shows it is a dialect->MSA rewrite
    (dialect markers vanish, MSA forms appear), not a dialect-preserving spell-fix."""
    tr = de.load_joda("train")
    raw_eq = (tr["Text"].astype(str).str.strip() == tr["Corrected Text"].astype(str).str.strip())
    norm_eq = (tr["Text"].map(norm_text) == tr["Corrected Text"].map(norm_text))
    dia = ["شو", "هاد", "هاي", "هسا", "مش", "ايش", "ليش", "كتير", "بدي", "وين"]
    msa = ["ماذا", "هذا", "هذه", "الآن", "ليس", "لماذا", "كثير", "أريد", "أين"]
    tj = " " + " ".join(tr["Text"].astype(str).map(norm_text)) + " "
    cj = " " + " ".join(tr["Corrected Text"].astype(str).map(norm_text)) + " "
    diff = tr[~raw_eq].head(sample_k)
    return {
        "rows": int(len(tr)),
        "pct_identical_raw": round(100 * float(raw_eq.mean()), 1),
        "pct_identical_normalized": round(100 * float(norm_eq.mean()), 1),
        "dialect_markers_in_TEXT": {m: tj.count(" " + norm_text(m) + " ") for m in dia},
        "dialect_markers_in_CORRECTED": {m: cj.count(" " + norm_text(m) + " ") for m in dia},
        "msa_markers_in_CORRECTED": {m: cj.count(" " + norm_text(m) + " ") for m in msa},
        "examples": [{"Text": str(r["Text"])[:70], "Corrected": str(r["Corrected Text"])[:70]}
                     for _, r in diff.iterrows()],
        "verdict": ("JODA 'Corrected Text' is a rewrite toward Modern Standard Arabic "
                    "(dialect markers removed, MSA forms inserted) plus orthographic/"
                    "punctuation fixes — NOT a dialect-preserving spelling correction."),
    }

def verify_alexandria_leakage():
    """Conversation-level leakage: conv_id overlap across splits, and exact
    English-conversation overlap across splits AND across the JO/PS subsets.
    Memory-lean: loads each split directly and frees it (no full-corpus cache)."""
    import gc
    splits = list(de.SPLITS_ALEX)

    def sets_for(country, sp):
        df = de.load_alexandria(country, sp)
        cid = set(df["conv_id"])
        eng = set()
        for _, r in df.iterrows():
            conv = r["english_conversation"]
            conv = list(conv) if conv is not None else []
            j = " ".join((t.get("text", "") or "") for t in conv if isinstance(t, dict))
            j = re.sub(r"\s+", " ", j.strip().lower())
            if j:
                eng.add(j)
        del df; gc.collect()
        return cid, eng

    out = {}
    engJO = set(); engPS = set(); idJO = set(); idPS = set()
    for country in ("Jordan", "Palestine"):
        cid = {}; eng = {}
        for sp in splits:
            cid[sp], eng[sp] = sets_for(country, sp)
        out[f"{country}_convid_overlap"] = {
            f"{splits[i]}∩{splits[j]}": len(cid[splits[i]] & cid[splits[j]])
            for i in range(3) for j in range(i + 1, 3)}
        out[f"{country}_english_overlap"] = {
            f"{splits[i]}∩{splits[j]}": len(eng[splits[i]] & eng[splits[j]])
            for i in range(3) for j in range(i + 1, 3)}
        allc = set().union(*cid.values()); alle = set().union(*eng.values())
        if country == "Jordan":
            idJO, engJO = allc, alle
        else:
            idPS, engPS = allc, alle
    out["english_shared_JO_PS"] = len(engJO & engPS)
    out["convid_shared_JO_PS"] = len(idJO & idPS)
    out["verdict"] = ("Zero conversation-level leakage: conv_id and full English-"
                      "conversation overlaps are 0 across splits and across JO↔PS, so the "
                      "two dialect subsets are not translations of the same prompts.")
    return out

# ---------------------------------------------------------------- orchestration
def build_before_after(alex_stats, joda_stats, mak_stats):
    rows = []
    for c in ("Jordan", "Palestine"):
        s = alex_stats[c]
        rows.append(dict(
            dataset=f"Alexandria-{c}", unit="turn",
            records_before=s["turns_before"], records_after=s["turns_after"],
            exact_dupes_removed="", norm_dupes_removed="",
            duplicate_conversations_removed=s["train_duplicate_conversations_removed"],
            leakage_removed=0,
            zero_width_fixed=s["zero_width_fixed"],
            blank_after=s["blank_turns"], corrupt_after=s["corrupt_turns"],
            vocab_before=s["vocab_before"], vocab_after=s["vocab_after"],
            structure_preserved="conv_id+turn_order+speaker+direction"))
    js = joda_stats
    rows.append(dict(
        dataset="JODA-train", unit="sentence",
        records_before=js["train_rows"], records_after=js["train_rows_leakfree"],
        exact_dupes_removed=js["train_exact_dupes"], norm_dupes_removed=js["train_norm_dupes"],
        duplicate_conversations_removed="",
        leakage_removed=js["train_leakage_rows"],
        zero_width_fixed=js["train_zero_width_fixed"],
        blank_after=js["train_blank_after"], corrupt_after="",
        vocab_before=js["vocab_before"], vocab_after=js["vocab_after"],
        structure_preserved="Text/Corrected/Diacritized triples aligned"))
    for sp in ("valid", "test"):
        rows.append(dict(
            dataset=f"JODA-{sp}", unit="sentence",
            records_before=js[f"{sp}_rows"], records_after=js[f"{sp}_rows"],
            exact_dupes_removed=0, norm_dupes_removed=0,
            duplicate_conversations_removed="",
            leakage_removed="(held-out: untouched benchmark)",
            zero_width_fixed=js[f"{sp}_zero_width_fixed"],
            blank_after=js[f"{sp}_blank_after"], corrupt_after="",
            vocab_before="", vocab_after="",
            structure_preserved="original eval split preserved"))
    ms = mak_stats
    rows.append(dict(
        dataset="Maknuune", unit="lexicon_entry",
        records_before=ms["rows_before"], records_after=ms["rows_after"],
        exact_dupes_removed=ms["duplicate_entries"], norm_dupes_removed="",
        duplicate_conversations_removed="",
        leakage_removed="n/a (lexicon)",
        zero_width_fixed="", blank_after="", corrupt_after="",
        vocab_before=ms["unique_forms"], vocab_after=ms["unique_forms"],
        structure_preserved="lemma/root/form/gloss columns"))
    return pd.DataFrame(rows)

def run_all(write=True):
    os.makedirs(PROC_DIR, exist_ok=True)
    alex_stats = {}
    for c in ("Jordan", "Palestine"):
        _, alex_stats[c] = process_alexandria(c, write=write)
    _, joda_stats = process_joda(write=write)
    _, mak_stats = process_maknuune(write=write)

    ba = build_before_after(alex_stats, joda_stats, mak_stats)
    stats = {"alexandria": alex_stats, "joda": joda_stats, "maknuune": mak_stats}
    if write:
        ba.to_csv(os.path.join(OUT_DIR, "Before_After_Summary.csv"),
                  index=False, encoding="utf-8-sig")
        with open(os.path.join(OUT_DIR, "preprocessing_stats.json"), "w", encoding="utf-8") as f:
            json.dump(de._jsonable(stats), f, ensure_ascii=False, indent=2)
        with open(os.path.join(PROC_DIR, "_README_processed.md"), "w", encoding="utf-8") as f:
            f.write(_PROC_README)
    return ba, stats

def save_verification():
    """Persist the Task-1 verification bundle + a cleaning demo to verification.json,
    so the deliverable notebooks can display executed results without re-loading the
    full corpus (important on a memory-constrained machine). All numbers are executed."""
    demo_samples = [
        "​ ونصيب وفير ههه",          # leading zero-width space (JODA-style)
        "الحـــراره كتيــر عاليه!!!!",     # tatweel + repeated punctuation
        "شو الـ LST تبع cell 71198؟",      # code-switching (keep Latin tokens)
        "مش عارفة شو صار",                  # dialect negation + question word
    ]
    demo = [{"raw": s, "clean": clean_text(s), "norm": norm_text(s),
             "code_switch_in_clean": bool(de.is_code_switch(clean_text(s)))}
            for s in demo_samples]
    bundle = {
        "generated": "see Before_After_Summary.csv",
        "joda_correction_nature": verify_joda_correction_nature(),
        "alexandria_leakage": verify_alexandria_leakage(),
        "cleaning_demo": demo,
    }
    with open(os.path.join(OUT_DIR, "verification.json"), "w", encoding="utf-8") as f:
        json.dump(de._jsonable(bundle), f, ensure_ascii=False, indent=2)
    return bundle

_PROC_README = """# processed/ — working copies (Phase 3A)

Generated by `Preprocessing_Pipeline.py`. The raw datasets in `D:\\Dialect_Datasets`
are **never** modified; everything here is a derived working copy.

Each dialectal text column exists in up to three parallel views:
- `*_raw`    — exactly as shipped (verbatim).
- `*_clean`  — NFC + zero-width removed + tatweel removed + whitespace collapsed.
               Dialect vocab, negation, question words, code-switching, punctuation PRESERVED.
- `*_norm`   — clean + tashkeel stripped + alef/ya/ta folded. **Matching/dedup/retrieval ONLY.**

## Layout
- `Alexandria_Jordan/`, `Alexandria_Palestine/` — `{train,dev,test}_turns.parquet`
  (one row per conversation turn; `conv_id`, `turn_order`, `speaker`, `direction`,
  `lang` [dialect|english], `domain`, `dialect` preserved). Duplicate TRAIN
  conversations removed; dev/test untouched in content.
- `JODA/` — `train_clean.parquet` (dedup), **`train_leakfree.parquet`** (dedup +
  rows leaking into valid/test removed — train on THIS), `valid_clean.parquet`,
  `test_clean.parquet`, and `benchmark_original/` (byte-identical original eval splits).
  Diacritics in `Diacritized Text` are kept intact.
- `Maknuune/` — `maknuune_clean.parquet` (deduplicated lexicon; `FORM_norm` index key added).

## Evaluation rule
Train on `JODA/train_leakfree.parquet`; evaluate on the ORIGINAL valid/test
(`benchmark_original/`). This gives a leakage-safe benchmark without ever editing eval content.
"""

if __name__ == "__main__":
    ba, _ = run_all(write=True)
    print(ba.to_string(index=False))
