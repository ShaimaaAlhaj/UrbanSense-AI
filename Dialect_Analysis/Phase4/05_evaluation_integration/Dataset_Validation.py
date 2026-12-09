# -*- coding: utf-8 -*-
"""
UrbanSense-AI — Phase 4 · Dataset Validation
============================================
Validates the pilot urban NLP dataset and all its derived export views against
the Phase-4 schema, taxonomy and label maps. Memory-lean by design (stdlib csv +
json only, no pandas) so it runs inside the 8 GB budget.

It DOES NOT modify any file. It reads the Phase-4 artifacts, runs a battery of
integrity checks, prints a human-readable report, and writes a machine-readable
Dataset_Validation_Report.json next to this script.

Run:
    set PYTHONIOENCODING=utf-8 && python Dataset_Validation.py
"""
import os, csv, json, re, collections, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PH4 = os.path.dirname(HERE)                       # .../Phase4
VERIF = os.path.join(PH4, "01_verification_docs")
PILOT = os.path.join(PH4, "02_pilot_annotation")

CSV_MAIN   = os.path.join(PILOT, "Urban_Pilot_Dataset.csv")
JSONL_MAIN = os.path.join(PILOT, "Urban_Pilot_Dataset.jsonl")
BIO_JSONL  = os.path.join(PILOT, "Urban_NER_BIO.jsonl")
CONLL      = os.path.join(PILOT, "Urban_NER_CoNLL.txt")
INTENT_CSV = os.path.join(PILOT, "Urban_Intent_Classification.csv")
INTENT_MAP = os.path.join(PILOT, "Intent_Label_Map.json")
ENTITY_MAP = os.path.join(PILOT, "Entity_Label_Map.json")
TAXONOMY   = os.path.join(VERIF, "Urban_Intent_Taxonomy.json")

csv.field_size_limit(10_000_000)

errors, warnings, info = [], [], {}


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                err(f"{os.path.basename(path)} line {i}: invalid JSON ({e})")
    return rows


def load_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- load
csv_rows    = load_csv(CSV_MAIN)
jsonl_rows  = load_jsonl(JSONL_MAIN)
bio_rows    = load_jsonl(BIO_JSONL)
intent_rows = load_csv(INTENT_CSV)
intent_map  = json.load(open(INTENT_MAP, encoding="utf-8"))
entity_map  = json.load(open(ENTITY_MAP, encoding="utf-8"))
taxonomy    = json.load(open(TAXONOMY, encoding="utf-8"))

info["counts"] = {
    "pilot_csv": len(csv_rows),
    "pilot_jsonl": len(jsonl_rows),
    "ner_bio_jsonl": len(bio_rows),
    "intent_csv": len(intent_rows),
}

# ---------------------------------------------------------------- 1. row-count parity
n = len(csv_rows)
for name, k in (("pilot_jsonl", len(jsonl_rows)), ("ner_bio_jsonl", len(bio_rows)),
                ("intent_csv", len(intent_rows))):
    if k != n:
        err(f"Row-count mismatch: pilot_csv={n} but {name}={k}")

# ---------------------------------------------------------------- 2. required columns
REQUIRED = ["record_id", "user_query", "normalized_text", "dialect_label", "domain",
            "intent_primary", "tokens", "bio_tags", "entities", "character_offsets",
            "expected_tool", "expected_response_template", "capability_status",
            "requires_clarification", "paraphrase_group_id", "source_type",
            "annotation_status", "adjudication_status"]
if csv_rows:
    missing = [c for c in REQUIRED if c not in csv_rows[0]]
    if missing:
        err(f"CSV missing required columns: {missing}")

# ---------------------------------------------------------------- build intent/label sets
taxonomy_intents = set()
planned_intents = set()
for dom in taxonomy["domains"]:
    for it in dom["intents"]:
        taxonomy_intents.add(it["intent"])
        if it.get("capability_status") == "planned":
            planned_intents.add(it["intent"])
map_intents = set(intent_map["intent_to_id"].keys())
bio_labels = set(entity_map["bio_label_to_id"].keys())

info["taxonomy_intents"] = len(taxonomy_intents)
info["map_intents"] = len(map_intents)
info["bio_labels"] = len(bio_labels)

# intent map vs taxonomy
if map_intents != taxonomy_intents:
    only_map = sorted(map_intents - taxonomy_intents)
    only_tax = sorted(taxonomy_intents - map_intents)
    if only_map:
        err(f"Intents in label map but NOT in taxonomy: {only_map}")
    if only_tax:
        err(f"Intents in taxonomy but NOT in label map: {only_tax}")

# ---------------------------------------------------------------- 3. per-record checks (JSONL = canonical)
TEMPLATE_PLACEHOLDER = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}")
BARE_NUMBER = re.compile(r"(?<![\w{])\d+(?:[.,]\d+)?(?![\w}])")
# Documented fixed scale constants (NOT retrieved answers): the HPI index is
# defined on a 0-100 scale, so "من 100" / "/100" is the scale ceiling, not a value.
SCALE_CONSTANTS = re.compile(r"(?:من|/|على)\s*(?:100|١٠٠)")

dialect_dist = collections.Counter()
domain_dist = collections.Counter()
intent_dist = collections.Counter()
capability_dist = collections.Counter()
source_dist = collections.Counter()
entity_type_dist = collections.Counter()
ner_label_dist = collections.Counter()
paraphrase_groups = collections.defaultdict(list)
conv_groups = collections.defaultdict(list)

offset_mismatches = 0
bio_len_mismatches = 0
invalid_bio_transitions = 0
unknown_bio_labels = 0
unlocated_entities = 0
templates_with_bare_numbers = 0
planned_with_real_tool = 0
record_ids = set()
dup_ids = 0

for r in jsonl_rows:
    rid = r.get("record_id", "")
    if rid in record_ids:
        dup_ids += 1
    record_ids.add(rid)

    q = r.get("user_query", "")
    toks = r.get("tokens", [])
    tags = r.get("bio_tags", [])
    ents = r.get("entities", [])
    spans = r.get("character_offsets", [])

    dialect_dist[r.get("dialect_label", "")] += 1
    domain_dist[r.get("domain", "")] += 1
    intent_dist[r.get("intent_primary", "")] += 1
    capability_dist[r.get("capability_status", "")] += 1
    source_dist[r.get("source_type", "")] += 1

    # intent validity
    if r.get("intent_primary") not in taxonomy_intents:
        err(f"{rid}: intent_primary '{r.get('intent_primary')}' not in taxonomy")
    sec = r.get("intent_secondary", "")
    if sec and sec not in taxonomy_intents:
        err(f"{rid}: intent_secondary '{sec}' not in taxonomy")

    # bio length
    if len(toks) != len(tags):
        bio_len_mismatches += 1
        err(f"{rid}: tokens({len(toks)}) != bio_tags({len(tags)})")

    # bio labels known + IOB2 validity
    prev = "O"
    for t in tags:
        if t not in bio_labels:
            unknown_bio_labels += 1
            err(f"{rid}: unknown BIO label '{t}'")
        if t.startswith("I-"):
            typ = t[2:]
            if prev not in (f"B-{typ}", f"I-{typ}"):
                invalid_bio_transitions += 1
                err(f"{rid}: invalid IOB2 transition {prev} -> {t}")
        prev = t
        if t != "O":
            ner_label_dist[t[2:]] += 1

    # character offsets consistency
    for e in spans:
        st, en, txt = e.get("start"), e.get("end"), e.get("text", "")
        if st is None or en is None or st < 0:
            unlocated_entities += 1
            continue
        if q[st:en] != txt:
            offset_mismatches += 1
            err(f"{rid}: offset [{st}:{en}] '{q[st:en]}' != entity text '{txt}'")

    # entity type distribution + unlocated detection (entities with start==-1 or missing)
    for e in ents:
        entity_type_dist[e.get("type", "")] += 1
        if e.get("start", -1) is None or e.get("start", -1) < 0:
            unlocated_entities += 1

    # response template: placeholders present, no bare numeric *answers*.
    # Strip documented fixed scale constants (HPI "من 100") first — they are the
    # scale ceiling baked into the HPI definition, not a retrieved value.
    tmpl = r.get("expected_response_template", "")
    bare = BARE_NUMBER.findall(SCALE_CONSTANTS.sub(" ", tmpl))
    if bare:
        templates_with_bare_numbers += 1
        warn(f"{rid}: response template contains bare number(s) {bare}: {tmpl}")

    # planned capability must not point at a real executable tool
    if r.get("intent_primary") in planned_intents:
        tool = r.get("expected_tool", "")
        if tool and tool != "none" and not tool.lower().startswith("planned") and "PLANNED" not in tool:
            planned_with_real_tool += 1
            err(f"{rid}: planned intent '{r.get('intent_primary')}' has real tool '{tool}'")

    paraphrase_groups[r.get("paraphrase_group_id", "")].append(rid)
    cid = r.get("conversation_id", "")
    if cid:
        conv_groups[cid].append(rid)

# ---------------------------------------------------------------- 4. BIO JSONL token-span consistency
bio_span_mismatches = 0
for r in bio_rows:
    q = r.get("text", "")
    toks = r.get("tokens", [])
    sp = r.get("token_spans", [])
    if len(toks) != len(sp):
        err(f"{r.get('record_id')}: BIO tokens({len(toks)}) != token_spans({len(sp)})")
        continue
    for tk, (a, b) in zip(toks, sp):
        if q[a:b] != tk:
            bio_span_mismatches += 1

# ---------------------------------------------------------------- 5. CoNLL token parity
conll_tokens = 0
conll_sentences = 0
with open(CONLL, encoding="utf-8") as f:
    in_sent = False
    for line in f:
        line = line.rstrip("\n")
        if line.strip() == "":
            if in_sent:
                conll_sentences += 1
                in_sent = False
        elif not line.startswith("#"):
            conll_tokens += 1
            in_sent = True
    if in_sent:
        conll_sentences += 1
jsonl_tokens = sum(len(r.get("tokens", [])) for r in jsonl_rows)
if conll_tokens != jsonl_tokens:
    warn(f"CoNLL token count ({conll_tokens}) != JSONL token count ({jsonl_tokens})")

# ---------------------------------------------------------------- 6. annotation-status hygiene
unverified = sum(1 for r in jsonl_rows if r.get("annotation_status") == "unverified")
leaked_status = sum(1 for r in jsonl_rows
                    if r.get("source_type") == "synthetic_illustrative"
                    and r.get("annotation_status") in ("annotated", "adjudicated")
                    and r.get("adjudication_status") in ("agreed", "resolved_by_adjudicator"))
if leaked_status:
    err(f"{leaked_status} synthetic rows prematurely marked annotated/adjudicated before human review")

# ---------------------------------------------------------------- summary
info["distributions"] = {
    "dialect": dict(dialect_dist),
    "domain": dict(domain_dist),
    "capability_status": dict(capability_dist),
    "source_type": dict(source_dist),
    "intent_primary": dict(sorted(intent_dist.items())),
    "entity_type": dict(sorted(entity_type_dist.items())),
    "ner_label": dict(sorted(ner_label_dist.items())),
}
info["integrity"] = {
    "duplicate_record_ids": dup_ids,
    "offset_mismatches": offset_mismatches,
    "bio_len_mismatches": bio_len_mismatches,
    "invalid_iob2_transitions": invalid_bio_transitions,
    "unknown_bio_labels": unknown_bio_labels,
    "bio_token_span_mismatches": bio_span_mismatches,
    "unlocated_entities": unlocated_entities,
    "templates_with_bare_numbers": templates_with_bare_numbers,
    "planned_intents_with_real_tool": planned_with_real_tool,
}
info["paraphrase_groups"] = len(paraphrase_groups)
info["conversations"] = len(conv_groups)
info["conll"] = {"tokens": conll_tokens, "sentences": conll_sentences,
                 "jsonl_tokens": jsonl_tokens}
info["annotation_status"] = {"unverified": unverified, "total": n}

report = {
    "validator": "Phase4 Dataset_Validation.py",
    "status": "PASS" if not errors else "FAIL",
    "n_errors": len(errors),
    "n_warnings": len(warnings),
    "info": info,
    "errors": errors[:200],
    "warnings": warnings[:200],
}
out_path = os.path.join(HERE, "Dataset_Validation_Report.json")
with open(out_path, "w", encoding="utf-8") as fo:
    json.dump(report, fo, ensure_ascii=False, indent=2)

# ---------------------------------------------------------------- print
print("=" * 64)
print(f"  UrbanSense-AI Phase 4 — Dataset Validation : {report['status']}")
print("=" * 64)
print(f"records: csv={len(csv_rows)} jsonl={len(jsonl_rows)} bio={len(bio_rows)} intent={len(intent_rows)}")
print(f"intents(taxonomy/map)={len(taxonomy_intents)}/{len(map_intents)}  bio_labels={len(bio_labels)}")
print(f"paraphrase_groups={len(paraphrase_groups)}  conversations={len(conv_groups)}")
print(f"dialect={dict(dialect_dist)}")
print(f"domain={dict(domain_dist)}")
print(f"capability={dict(capability_dist)}")
print(f"entity_types={dict(sorted(entity_type_dist.items()))}")
print("-" * 64)
print("INTEGRITY:")
for k, v in info["integrity"].items():
    print(f"  {k:32s}= {v}")
print(f"CoNLL tokens={conll_tokens} sentences={conll_sentences} (jsonl tokens={jsonl_tokens})")
print("-" * 64)
print(f"ERRORS={len(errors)}  WARNINGS={len(warnings)}")
for e in errors[:20]:
    print("  ERR ", e)
for w in warnings[:10]:
    print("  WARN", w)
print("=" * 64)
print(f"report written -> {out_path}")
sys.exit(0 if not errors else 1)
