# -*- coding: utf-8 -*-
"""
UrbanSense-AI — Phase 4.1 · Token-alignment unit tests (executable)
===================================================================
Runs real assertions on the corrected dataset's tokenization and BIO alignment,
and — ONLY IF a HuggingFace tokenizer is actually available locally — a true
word->subword->word round-trip. If transformers / the model are unavailable it
SKIPS that test and says so; it never claims a test ran when it did not.

Run:  set PYTHONIOENCODING=utf-8 && python Token_Alignment_Tests.py
Exit 0 only if all RUN tests pass (skips do not fail the suite).
"""
import os, json, re, unicodedata, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BIOF = os.path.join(HERE, "Revised_Urban_NER_BIO.jsonl")

TOK = re.compile(r"[ء-ٰٟ-ۓ]+|[٠-٩]+|[A-Za-z0-9']+|[^\s]")
def tokenize(q):
    return [(m.group(0), m.start(), m.end()) for m in TOK.finditer(q)]

rows = [json.loads(l) for l in open(BIOF, encoding="utf-8") if l.strip()]
passed, failed, skipped = [], [], []
def ok(name): passed.append(name); print(f"  PASS  {name}")
def bad(name, d): failed.append((name, d)); print(f"  FAIL  {name}: {d}")
def skip(name, why): skipped.append((name, why)); print(f"  SKIP  {name}: {why}")

# ---- T1: tokenizer is deterministic & matches stored tokens/spans
def t1():
    for r in rows:
        toks = tokenize(r["text"])
        if [t for t, _, _ in toks] != r["tokens"]:
            return bad("T1_tokenizer_matches_stored", f"{r['record_id']} retokenize differs")
        if [[s, e] for _, s, e in toks] != r["token_spans"]:
            return bad("T1_token_spans_match", f"{r['record_id']} spans differ")
    ok("T1_tokenizer_deterministic_and_matches_stored")

# ---- T2: no token is only combining marks (diacritics stay glued)
def t2():
    for r in rows:
        for tk in r["tokens"]:
            if tk and all(unicodedata.category(c) == "Mn" for c in tk):
                return bad("T2_no_lone_combining_marks", f"{r['record_id']} lone mark {tk!r}")
    ok("T2_no_lone_combining_marks")

# ---- T3: token spans reconstruct the surface exactly
def t3():
    for r in rows:
        q = r["text"]
        for tk, (a, b) in zip(r["tokens"], r["token_spans"]):
            if q[a:b] != tk:
                return bad("T3_span_reconstructs_token", f"{r['record_id']} {a}:{b}")
    ok("T3_span_reconstructs_token")

# ---- T4: BIO -> entity spans reconstruction == stored character_offsets
def recon(tokens, tags, spans):
    out = []; i = 0
    while i < len(tags):
        if tags[i].startswith("B-"):
            typ = tags[i][2:]; a = spans[i][0]; e = spans[i][1]; j = i + 1
            while j < len(tags) and tags[j] == f"I-{typ}": e = spans[j][1]; j += 1
            out.append((typ, a, e)); i = j
        else: i += 1
    return sorted(out)
def t4():
    for r in rows:
        rec = recon(r["tokens"], r["bio_tags"], r["token_spans"])
        st = sorted((e["ner_label"], e["start"], e["end"]) for e in r["entities"])
        if rec != st:
            return bad("T4_bio_to_char_reconstruction", f"{r['record_id']} {rec} != {st}")
    ok("T4_bio_to_char_reconstruction")

# ---- T5: IOB2 validity
def t5():
    for r in rows:
        prev = "O"
        for t in r["bio_tags"]:
            if t.startswith("I-") and (prev == "O" or prev.split("-", 1)[1] != t.split("-", 1)[1]):
                return bad("T5_iob2_valid", f"{r['record_id']} {prev}->{t}")
            prev = t
    ok("T5_iob2_valid")

# ---- T6 (conditional): word->subword->word round-trip with a REAL tokenizer
def t6():
    try:
        from transformers import AutoTokenizer  # noqa
    except Exception as e:
        return skip("T6_subword_roundtrip", f"transformers not installed ({type(e).__name__}); run on Kaggle/Colab")
    model = os.environ.get("URBANSENSE_BERT", "UBC-NLP/MARBERTv2")
    try:
        tok = AutoTokenizer.from_pretrained(model)
    except Exception as e:
        return skip("T6_subword_roundtrip", f"cannot load '{model}' offline ({type(e).__name__}); run where weights are cached")
    # first-subword label scheme; collapse back must equal word tags
    bad_cnt = 0
    for r in rows[:50]:
        enc = tok(r["tokens"], is_split_into_words=True, return_offsets_mapping=False)
        wids = enc.word_ids()
        # assign: first subword of a word gets its tag; collapse first-subword back
        collapsed = []
        seen = set()
        for wi in wids:
            if wi is None: continue
            if wi not in seen:
                seen.add(wi); collapsed.append(r["bio_tags"][wi])
        if collapsed != r["bio_tags"]:
            bad_cnt += 1
    if bad_cnt:
        return bad("T6_subword_roundtrip", f"{bad_cnt}/50 word-id collapses differ")
    ok(f"T6_subword_roundtrip (model={model}, first 50 rows)")

for t in (t1, t2, t3, t4, t5, t6):
    try: t()
    except Exception as e: bad(t.__name__, f"exception {e!r}")

print("-" * 60)
print(f"PASSED={len(passed)}  FAILED={len(failed)}  SKIPPED={len(skipped)}  (records={len(rows)})")
if skipped:
    print("Skipped (environment-gated, NOT claimed as run):")
    for n, w in skipped: print(f"  - {n}: {w}")
sys.exit(1 if failed else 0)
