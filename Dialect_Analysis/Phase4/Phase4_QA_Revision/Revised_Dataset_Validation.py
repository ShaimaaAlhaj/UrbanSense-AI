# -*- coding: utf-8 -*-
"""
UrbanSense-AI — Phase 4.1 · Revised Dataset Validation (independent)
====================================================================
A from-scratch validator written for the audit response. It does NOT import or
trust the previous validator. It independently:

  * reconstructs entity spans FROM the BIO tags + token_spans and asserts they
    equal the stored character_offsets (exact boundaries + type);
  * reconstructs tokens from token_spans over the raw text (q[a:b]==token);
  * checks non-overlapping spans, valid IOB2 transitions, complete annotation;
  * asserts NO token is only combining marks (Unicode tokenizer check);
  * cross-checks consistency across CSV, JSONL, BIO-JSONL and CoNLL exports;
  * checks intent/runtime separation (handle_unavailable_data is not an intent;
    planned intents never advertise a real OK tool) and no fabricated numbers;
  * checks leakage-group integrity (identical normalized text never spans two
    leakage groups).

Writes Revised_Dataset_Validation_Report.json. Exit 0 = PASS. Memory-lean.
"""
import os, csv, json, re, unicodedata, collections, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CSVF = os.path.join(HERE, "Revised_Urban_Pilot_Dataset.csv")
JSONL = os.path.join(HERE, "Revised_Urban_Pilot_Dataset.jsonl")
BIOF = os.path.join(HERE, "Revised_Urban_NER_BIO.jsonl")
CONLL = os.path.join(HERE, "Revised_Urban_NER_CoNLL.txt")
csv.field_size_limit(10_000_000)

errors, warnings = [], []
def err(m): errors.append(m)
def warn(m): warnings.append(m)

def loadjsonl(p): return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
def loadcsv(p):
    with open(p, encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))

csv_rows = loadcsv(CSVF)
rows = loadjsonl(JSONL)
bio = {b["record_id"]: b for b in loadjsonl(BIOF)}

ZW = re.compile(r"[​-‏﻿]"); TAT = re.compile("ـ")
ARDIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
def norm(s):
    s = unicodedata.normalize("NFC", s or ""); s = ZW.sub("", s); s = TAT.sub("", s)
    return re.sub(r"\s+", " ", s.translate(ARDIG)).strip()
BARE = re.compile(r"(?<![\w{])\d+(?:[.,]\d+)?(?![\w}])")
SCALE = re.compile(r"(?:من|/|على)\s*(?:100|١٠٠)")
PP = re.compile(r"[+\-]?\s*\d+\s*(?:pp|نق|نقاط|نقطة)")  # +3pp / نقاط

# ---- counts parity
n = len(rows)
if len(csv_rows) != n: err(f"CSV rows {len(csv_rows)} != JSONL {n}")
if len(bio) != n: err(f"BIO rows {len(bio)} != JSONL {n}")

# ---- CoNLL token/sentence parity
ctok = csent = 0; insent = False
for line in open(CONLL, encoding="utf-8"):
    line = line.rstrip("\n")
    if line.strip() == "":
        if insent: csent += 1; insent = False
    elif not line.startswith("#"):
        ctok += 1; insent = True
if insent: csent += 1
jtok = sum(len(r["tokens"]) for r in rows)
if ctok != jtok: err(f"CoNLL tokens {ctok} != JSONL tokens {jtok}")
if csent != n: err(f"CoNLL sentences {csent} != records {n}")

# ---- per-record independent checks
def is_mark(c): return unicodedata.category(c) == "Mn"
def recon_from_bio(tokens, tags, spans):
    out = []; i = 0
    while i < len(tags):
        if tags[i].startswith("B-"):
            typ = tags[i][2:]; a = spans[i][0]; e = spans[i][1]; j = i + 1
            while j < len(tags) and tags[j] == f"I-{typ}": e = spans[j][1]; j += 1
            out.append((typ, a, e)); i = j
        elif tags[i].startswith("I-"):
            err(f"I- opens entity at idx {i}"); i += 1
        else: i += 1
    return out

lone = recon_mismatch = overlap = offset_bad = iob2_bad = incomplete = export_mismatch = 0
bare_num = planned_real = handle_intent = 0
cap_axis_bad = scenario_axis_bad = runtime_consistency_bad = 0
ner_count = collections.Counter(); intent_count = collections.Counter()
VALID_CAP = {"supported", "partial", "planned"}
# three-axis capability model (added for the HTTP-API integration phase)
VALID_RESEARCH = {"implemented", "not_implemented", "not_applicable"}
VALID_INTEG = {"integrated", "pending", "planned"}
VALID_RUNTIME_CAP = {"available", "currently_unavailable"}
SCENARIO_INTENTS = {"run_vegetation_scenario", "compare_scenarios"}

for r in rows:
    rid = r["record_id"]; q = r["user_query"]
    toks, tags, co = r["tokens"], r["bio_tags"], r["character_offsets"]
    b = bio.get(rid)
    intent_count[r["intent_primary"]] += 1
    if r["intent_primary"] == "handle_unavailable_data":
        handle_intent += 1; err(f"{rid}: handle_unavailable_data used as an INTENT (should be runtime_status)")
    if b is None:
        err(f"{rid}: missing in BIO export"); continue
    # token/tag length
    if len(toks) != len(tags): err(f"{rid}: tokens!=tags")
    if b["tokens"] != toks or b["bio_tags"] != tags: export_mismatch += 1; err(f"{rid}: BIO export tokens/tags differ from main")
    # token_spans reconstruct tokens
    sp = b["token_spans"]
    for tk, (a, c) in zip(b["tokens"], sp):
        if q[a:c] != tk: offset_bad += 1; err(f"{rid}: token span {a}:{c} != {tk!r}")
    # no lone combining-mark tokens
    for tk in toks:
        if tk and all(is_mark(ch) for ch in tk): lone += 1; err(f"{rid}: lone combining-mark token"); break
    # IOB2 validity
    prev = "O"
    for t in tags:
        if t.startswith("I-") and (prev == "O" or prev.split("-", 1)[1] != t.split("-", 1)[1]):
            iob2_bad += 1; err(f"{rid}: invalid IOB2 {prev}->{t}")
        prev = t
    # BIO -> char reconstruction MUST equal stored character_offsets
    rec = sorted(recon_from_bio(b["tokens"], tags, sp))
    stored = sorted((e["ner_label"], e["start"], e["end"]) for e in co)
    if rec != stored:
        recon_mismatch += 1; err(f"{rid}: BIO-recon {rec} != stored {stored}")
    # char offset text matches + type map + count
    for e in co:
        ner_count[e["ner_label"]] += 1
        if q[e["start"]:e["end"]] != e["text"]:
            offset_bad += 1; err(f"{rid}: offset text mismatch {e}")
    # non-overlapping spans
    spans = sorted((e["start"], e["end"]) for e in co)
    for (a1, b1), (a2, b2) in zip(spans, spans[1:]):
        if a2 < b1: overlap += 1; err(f"{rid}: overlapping spans {(a1,b1)},{(a2,b2)}")
    # completeness: every explicit (non-implicit) entity must have a span in char_offsets;
    # implicit slots live in implicit_slots only
    expl = [e for e in r.get("entities", []) if not e.get("implicit")]
    if len(expl) != len(co):
        incomplete += 1; warn(f"{rid}: explicit entities {len(expl)} != char_offsets {len(co)}")
    # capability sanity
    if r["backend_capability"] not in VALID_CAP:
        err(f"{rid}: bad backend_capability {r['backend_capability']}")
    # three-axis capability model: valid vocab + invariants
    rms = r.get("research_model_status"); ais = r.get("assistant_integration_status")
    arc = r.get("assistant_runtime_capability")
    if rms not in VALID_RESEARCH or ais not in VALID_INTEG or arc not in VALID_RUNTIME_CAP:
        cap_axis_bad += 1; err(f"{rid}: bad capability axis values ({rms}/{ais}/{arc})")
    # scenario intents MUST reflect research-implemented-but-assistant-pending (the core correction)
    if r["intent_primary"] in SCENARIO_INTENTS:
        if not (rms == "implemented" and ais == "pending" and arc == "currently_unavailable"):
            scenario_axis_bad += 1
            err(f"{rid}: scenario intent must be implemented/pending/currently_unavailable, got {rms}/{ais}/{arc}")
    # runtime availability must be consistent with integration state
    if (arc == "available") != (ais == "integrated"):
        runtime_consistency_bad += 1
        err(f"{rid}: runtime_capability={arc} inconsistent with integration_status={ais}")
    # planned intent must not point to a real executable backend tool with OK runtime
    if r["backend_capability"] == "planned":
        act = str(r.get("backend_action", ""))
        if r.get("runtime_status") == "OK" or (act and not act.startswith("planned") and "none" not in act):
            planned_real += 1; err(f"{rid}: planned record advertises real tool/OK runtime ({act}/{r.get('runtime_status')})")
    # no fabricated numbers in response template (allow HPI /100 scale + pp magnitudes)
    tmpl = r.get("expected_response_template", "")
    stripped = PP.sub(" ", SCALE.sub(" ", tmpl))
    if BARE.findall(stripped):
        bare_num += 1; warn(f"{rid}: response template bare number: {tmpl}")

# ---- leakage-group integrity: identical normalized text -> one leakage group
norm2lg = collections.defaultdict(set)
for r in rows: norm2lg[norm(q := r["user_query"])].add(r["leakage_group_id"])
leak_split = {t: lgs for t, lgs in norm2lg.items() if len(lgs) > 1}
if leak_split:
    for t, lgs in list(leak_split.items())[:5]:
        err(f"identical text in multiple leakage groups: {sorted(lgs)} :: {t[:40]!r}")

report = {
    "validator": "Revised_Dataset_Validation.py (independent)",
    "status": "PASS" if not errors else "FAIL",
    "n_records": n, "n_errors": len(errors), "n_warnings": len(warnings),
    "counts": {"csv": len(csv_rows), "jsonl": n, "bio": len(bio),
               "conll_tokens": ctok, "conll_sentences": csent, "jsonl_tokens": jtok},
    "integrity": {
        "bio_to_char_reconstruction_mismatches": recon_mismatch,
        "token_span_offset_mismatches": offset_bad,
        "invalid_iob2_transitions": iob2_bad,
        "overlapping_span_records": overlap,
        "lone_combining_mark_tokens": lone,
        "bio_export_mismatches": export_mismatch,
        "incomplete_entity_records": incomplete,
        "handle_unavailable_data_as_intent": handle_intent,
        "planned_with_real_tool": planned_real,
        "templates_with_bare_numbers": bare_num,
        "identical_text_across_leakage_groups": len(leak_split),
        "bad_capability_axis_values": cap_axis_bad,
        "scenario_axis_violations": scenario_axis_bad,
        "runtime_integration_inconsistencies": runtime_consistency_bad,
    },
    "capability_axes": {
        "research_model_status": dict(sorted(collections.Counter(r.get("research_model_status") for r in rows).items())),
        "assistant_integration_status": dict(sorted(collections.Counter(r.get("assistant_integration_status") for r in rows).items())),
        "assistant_runtime_capability": dict(sorted(collections.Counter(r.get("assistant_runtime_capability") for r in rows).items())),
    },
    "entity_coverage": dict(sorted(ner_count.items())),
    "intent_distribution": dict(sorted(intent_count.items())),
    "errors": errors[:200], "warnings": warnings[:100],
}
with open(os.path.join(HERE, "Revised_Dataset_Validation_Report.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print("=" * 66)
print(f"  Revised Dataset Validation : {report['status']}   records={n}")
print("=" * 66)
for k, v in report["integrity"].items():
    print(f"  {k:42s}= {v}")
print(f"  entity types covered: {sum(1 for v in ner_count.values() if v)}/15  -> {dict(sorted(ner_count.items()))}")
print(f"ERRORS={len(errors)}  WARNINGS={len(warnings)}")
for e in errors[:15]: print("  ERR ", e)
for w in warnings[:8]: print("  WARN", w)
sys.exit(0 if not errors else 1)
