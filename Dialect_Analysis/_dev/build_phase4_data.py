# -*- coding: utf-8 -*-
"""Phase-4 data engine. Reads the 300-record pilot, enriches it to the extended
schema (Task 10), derives word-level BIO + char spans (Task 4, clitic-aware), and
writes all model-ready exports. Memory-light: csv/json stdlib, 300 short rows.

Outputs (into Phase4/02_pilot_annotation/):
  Urban_Pilot_Dataset.csv (extended)  · Urban_Pilot_Dataset.jsonl
  Urban_NER_BIO.jsonl · Urban_NER_CoNLL.txt
  Urban_Intent_Classification.csv · Entity_Label_Map.json · Intent_Label_Map.json
"""
import os, csv, json, re, unicodedata, hashlib, collections

BASE = r"D:\Dialect_Analysis\Phase4\02_pilot_annotation"
PILOT = os.path.join(BASE, "Urban_Pilot_Dataset.csv")

# ---- light normalization (clean view; keeps dialect) ----
ZW = re.compile(r"[\u200b\u200c\u200d\u200e\u200f\ufeff]"); TAT = re.compile("\u0640")
ARDIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
def normalize_text(s):
    s = unicodedata.normalize("NFC", s or ""); s = ZW.sub("", s); s = TAT.sub("", s)
    return re.sub(r"\s+", " ", s.translate(ARDIG)).strip()

TOK = re.compile(r"[\u0621-\u064A\u0671-\u06D3]+|[\u0660-\u0669]+|[A-Za-z0-9']+|[^\s]")
def tokenize(q):
    return [(m.group(0), m.start(), m.end()) for m in TOK.finditer(q)]

# ---- entity type -> NER label (Task 4) ----
NER_TYPE = {
 "cell_id": "CELL_ID", "count": "TOP_K", "area": "LOCATION", "neighborhood": "NEIGHBORHOOD",
 "street": "STREET", "landmark": "LANDMARK", "intervention_type": "INTERVENTION_TYPE",
 "complaint_category": "COMPLAINT_CATEGORY", "traffic_indicator": "TRAFFIC_INDICATOR",
 "time_reference": "TIME_REFERENCE", "image_reference": "IMAGE_REFERENCE",
 "map_layer": "METRIC", "temperature_metric": "METRIC", "heat_priority_indicator": "METRIC",
 "percentage_change": "PERCENTAGE", "scenario_id": "SCENARIO_ID",
}
NER_TYPES = ["LOCATION","NEIGHBORHOOD","STREET","LANDMARK","CELL_ID","METRIC","TOP_K",
             "SCENARIO_ID","INTERVENTION_TYPE","PERCENTAGE","PERCENTAGE_POINT_CHANGE",
             "COMPLAINT_CATEGORY","TRAFFIC_INDICATOR","TIME_REFERENCE","IMAGE_REFERENCE"]
NE_VS_SLOT = {  # traditional named entities vs domain slots
 "LOCATION":"named_entity","NEIGHBORHOOD":"named_entity","STREET":"named_entity",
 "LANDMARK":"named_entity","TIME_REFERENCE":"named_entity",
 "CELL_ID":"slot","METRIC":"slot","TOP_K":"slot","SCENARIO_ID":"slot",
 "INTERVENTION_TYPE":"slot","PERCENTAGE":"slot","PERCENTAGE_POINT_CHANGE":"slot",
 "COMPLAINT_CATEGORY":"slot","TRAFFIC_INDICATOR":"slot","IMAGE_REFERENCE":"slot",
}

def ner_label(etype, text):
    lab = NER_TYPE.get(etype, "METRIC")
    if lab == "PERCENTAGE" and ("نقط" in str(text) or "point" in str(text).lower()):
        return "PERCENTAGE_POINT_CHANGE"
    return lab

# ---- load pilot ----
with open(PILOT, encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

# ---- paraphrase groups: same intent + same set of entity (type,value) ----
def para_key(r, ents):
    sig = tuple(sorted((e["type"], str(e["value"])) for e in ents if str(e.get("text","")) != ""))
    return (r["intent_primary"], sig, r.get("conversation_id",""))
para_ids = {}
def para_id(key):
    if key not in para_ids:
        para_ids[key] = "PG-%04d" % (len(para_ids)+1)
    return para_ids[key]

bio_records = []
conll_lines = []
unlocated = 0
bio_invalid = 0
offset_bad = 0

for r in rows:
    q = r["user_query"]
    ents = json.loads(r["entities"])
    # re-verify / keep char offsets; skip empty-surface implicit slots for BIO
    span_ents = []
    for e in ents:
        t = e.get("text","")
        if t == "":
            e["span"] = False; continue
        s = q.find(t)
        if s < 0:
            unlocated += 1; e["span"] = False; continue
        e["start"], e["end"] = s, s+len(t); e["span"] = True
        if q[e["start"]:e["end"]] != t: offset_bad += 1
        span_ents.append(e)
    # tokenize + BIO
    toks = tokenize(q)
    tags = ["O"]*len(toks)
    for e in span_ents:
        lab = ner_label(e["type"], e["text"])
        first = True
        for i,(tok,ts,te) in enumerate(toks):
            if ts < e["end"] and te > e["start"]:   # overlap
                tags[i] = ("B-" if first else "I-") + lab
                first = False
    # validate BIO
    prev = "O"
    for tg in tags:
        if tg.startswith("I-"):
            if prev == "O" or prev.split("-",1)[1] != tg.split("-",1)[1]:
                bio_invalid += 1
        prev = tg
    # enrich row
    pk = para_id(para_key(r, ents))
    r["original_text"] = q
    r["normalized_text"] = normalize_text(q)
    r["tokens"] = json.dumps([t for t,_,_ in toks], ensure_ascii=False)
    r["bio_tags"] = json.dumps(tags, ensure_ascii=False)
    r["paraphrase_group_id"] = pk
    r["response_dialect"] = r["dialect_label"] if r["dialect_label"] in ("jordanian","palestinian") else "shared_levantine"
    r["reviewer_1"] = ""; r["reviewer_2"] = ""; r["adjudication_status"] = "pending"
    # char-level entity spans (span ents only)
    r["character_offsets"] = json.dumps(
        [{"type":e["type"],"ner_label":ner_label(e["type"],e["text"]),
          "text":e["text"],"value":e["value"],"start":e["start"],"end":e["end"]}
         for e in span_ents], ensure_ascii=False)
    bio_records.append({"record_id":r["record_id"],"text":q,
        "tokens":[t for t,_,_ in toks],"token_spans":[[ts,te] for _,ts,te in toks],
        "bio_tags":tags,"entities":json.loads(r["character_offsets"]),
        "domain":r["domain"],"intent":r["intent_primary"]})
    for (tok,_,_),tg in zip(toks,tags):
        conll_lines.append(f"{tok}\t{tg}")
    conll_lines.append("")

# ---- extended schema column order (Task 10) ----
COLS = ["record_id","user_query","original_text","normalized_text","dialect_label",
        "dialect_label_confidence","domain","intent_primary","intent_secondary","tokens",
        "bio_tags","entities","character_offsets","conversation_id","turn_index",
        "context_required","expected_tool","expected_tool_arguments","expected_response_template",
        "response_dialect","visualization_action","capability_status","requires_clarification",
        "paraphrase_group_id","source_type","annotation_status","reviewer_1","reviewer_2",
        "adjudication_status","reviewer_notes"]
for r in rows:
    for c in COLS:
        r.setdefault(c,"")

with open(PILOT,"w",newline="",encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore"); w.writeheader()
    for r in rows: w.writerow(r)

# ---- JSONL ----
with open(os.path.join(BASE,"Urban_Pilot_Dataset.jsonl"),"w",encoding="utf-8") as f:
    for r in rows:
        o = {k:r[k] for k in COLS}
        for k in ("tokens","bio_tags","entities","character_offsets","expected_tool_arguments"):
            try: o[k] = json.loads(r[k]) if r[k] else []
            except Exception: pass
        f.write(json.dumps(o, ensure_ascii=False)+"\n")

# ---- NER BIO jsonl + CoNLL ----
with open(os.path.join(BASE,"Urban_NER_BIO.jsonl"),"w",encoding="utf-8") as f:
    for b in bio_records:
        f.write(json.dumps(b, ensure_ascii=False)+"\n")
with open(os.path.join(BASE,"Urban_NER_CoNLL.txt"),"w",encoding="utf-8") as f:
    f.write("\n".join(conll_lines).rstrip("\n")+"\n")

# ---- Intent classification CSV ----
with open(os.path.join(BASE,"Urban_Intent_Classification.csv"),"w",newline="",encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["record_id","text","normalized_text","dialect_label","domain",
                "intent_primary","intent_secondary","capability_status","paraphrase_group_id",
                "conversation_id","source_type","annotation_status"])
    for r in rows:
        w.writerow([r["record_id"],r["user_query"],r["normalized_text"],r["dialect_label"],
                    r["domain"],r["intent_primary"],r["intent_secondary"],r["capability_status"],
                    r["paraphrase_group_id"],r["conversation_id"],r["source_type"],r["annotation_status"]])

# ---- label maps ----
intents = []
for r in rows:
    if r["intent_primary"] not in intents: intents.append(r["intent_primary"])
intents = sorted(intents)
UPPER = {  # lowercase intent id -> Task-3 canonical uppercase alias
 "get_cell_temperature":"GET_CELL_TEMPERATURE","rank_hottest_cells":"RANK_HOTTEST_CELLS",
 "get_area_average_temperature":"GET_AREA_TEMPERATURE","get_cell_hpi":"GET_HEAT_PRIORITY",
 "rank_hpi_cells":"RANK_HPI_CELLS","explain_hpi":"EXPLAIN_HEAT_PRIORITY",
 "run_vegetation_scenario":"RUN_INTERVENTION_SCENARIO","compare_scenarios":"COMPARE_SCENARIOS",
 "get_complaints_by_location":"GET_COMPLAINTS_BY_LOCATION","classify_complaint_category":"CLASSIFY_COMPLAINT",
 "get_traffic_status":"GET_TRAFFIC_INFORMATION","show_layer_on_map":"SELECT_MAP_LAYER",
 "show_locations_on_map":"SHOW_ON_MAP","lookup_satellite_image":"LOOKUP_SATELLITE_IMAGE",
 "analyze_uploaded_image":"ANALYZE_IMAGE","follow_up_question":"FOLLOW_UP_QUESTION",
 "request_clarification":"REQUEST_CLARIFICATION","handle_unavailable_data":"HANDLE_UNAVAILABLE_DATA",
 "out_of_scope":"UNSUPPORTED_REQUEST",
}
intent_map = {"intent_to_id":{v:i for i,v in enumerate(intents)},
              "id_to_intent":{i:v for i,v in enumerate(intents)},
              "canonical_uppercase_alias":{v:UPPER.get(v,v.upper()) for v in intents},
              "n_intents":len(intents)}
with open(os.path.join(BASE,"Intent_Label_Map.json"),"w",encoding="utf-8") as f:
    json.dump(intent_map, f, ensure_ascii=False, indent=2)

bio_labels = ["O"] + [f"{p}-{t}" for t in NER_TYPES for p in ("B","I")]
ent_map = {"bio_label_to_id":{l:i for i,l in enumerate(bio_labels)},
           "id_to_bio_label":{i:l for i,l in enumerate(bio_labels)},
           "ner_types":NER_TYPES,"entity_type_to_ner_label":NER_TYPE,
           "named_entity_vs_slot":NE_VS_SLOT,"n_labels":len(bio_labels),
           "scheme":"BIO (IOB2)"}
with open(os.path.join(BASE,"Entity_Label_Map.json"),"w",encoding="utf-8") as f:
    json.dump(ent_map, f, ensure_ascii=False, indent=2)

# ---- stats ----
tagc = collections.Counter(t for b in bio_records for t in b["bio_tags"])
ent_tok = sum(1 for t in tagc for _ in [0] if t!="O")
print("records:", len(rows), "| paraphrase groups:", len(para_ids))
print("intents:", len(intents), "| BIO labels:", len(bio_labels))
print("unlocated entities:", unlocated, "| offset mismatches:", offset_bad, "| invalid BIO transitions:", bio_invalid)
print("entity tokens (non-O):", sum(v for k,v in tagc.items() if k!="O"), "| O tokens:", tagc["O"])
print("top BIO tags:", dict(collections.Counter({k:v for k,v in tagc.items() if k!="O"}).most_common(8)))
print("DONE")
