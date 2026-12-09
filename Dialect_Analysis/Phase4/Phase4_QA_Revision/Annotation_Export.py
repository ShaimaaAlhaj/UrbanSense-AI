# -*- coding: utf-8 -*-
"""
UrbanSense-AI — Phase 4.1 · Annotation merge & export (reproducible)
====================================================================
Merges the two INDEPENDENT reviewer workbooks + the adjudication workbook, computes
inter-annotator agreement ONLY over rows both reviewers actually filled (never
fabricated), and exports ADJUDICATED-APPROVED records to BIO / CoNLL / CSV / JSONL
using the same Unicode-aware tokenizer + whole-token clitic policy as the dataset.

Honest by design: with no human annotation yet, it reports 0 reviewed / 0 approved
and writes empty approved exports — it does NOT invent agreement or labels.

Run:  set PYTHONIOENCODING=utf-8 && python Annotation_Export.py
"""
import os, json, re, unicodedata, collections, sys
try:
    from openpyxl import load_workbook
except Exception as e:
    print("openpyxl required:", e); sys.exit(2)

HERE = os.path.dirname(os.path.abspath(__file__))
R1 = os.path.join(HERE, "Reviewer1_Independent.xlsx")
R2 = os.path.join(HERE, "Reviewer2_Independent.xlsx")
ADJ = os.path.join(HERE, "Adjudication_Workbook.xlsx")

TOK = re.compile(r"[ء-ٰٟ-ۓ]+|[٠-٩]+|[A-Za-z0-9']+|[^\s]")
def tokenize(q): return [(m.group(0), m.start(), m.end()) for m in TOK.finditer(q)]
NER_TYPE = {"cell_id":"CELL_ID","count":"TOP_K","area":"LOCATION","neighborhood":"NEIGHBORHOOD",
 "street":"STREET","landmark":"LANDMARK","intervention_type":"INTERVENTION_TYPE",
 "complaint_category":"COMPLAINT_CATEGORY","traffic_indicator":"TRAFFIC_INDICATOR",
 "time_reference":"TIME_REFERENCE","image_reference":"IMAGE_REFERENCE","map_layer":"METRIC",
 "temperature_metric":"METRIC","heat_priority_indicator":"METRIC","percentage_change":"PERCENTAGE",
 "percentage_point_change":"PERCENTAGE_POINT_CHANGE","scenario_id":"SCENARIO_ID"}

def read_ws(path, sheet="annotation"):
    wb = load_workbook(path, data_only=True)
    ws = wb[sheet] if sheet in wb.sheetnames else wb[wb.sheetnames[0]]
    hdr = [c.value for c in ws[1]]
    out = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        rec = dict(zip(hdr, row))
        if rec.get("record_id"): out.append(rec)
    return out

def col(rec, *names):
    for n in names:
        for k in rec:
            if k and str(k).strip().startswith(n): return (rec[k] or "")
    return ""

def filled(rec):
    return bool(str(col(rec, "intent")).strip() or str(col(rec, "dialect_identity")).strip())

def parse_entities(s):
    """'cell_id:71198 | area:أمانة عمان' -> [(type,surface)]"""
    out = []
    for part in str(s or "").split("|"):
        part = part.strip()
        if not part or ":" not in part: continue
        t, surf = part.split(":", 1)
        t = t.strip(); surf = surf.strip()
        if t and surf: out.append((t, surf))
    return out

def locate_and_tag(q, pairs):
    toks = tokenize(q); tags = ["O"] * len(toks); offs = []; cursor = 0
    for (t, surf) in pairs:
        idx = q.find(surf, cursor)
        if idx < 0: idx = q.find(surf)
        if idx < 0: continue
        s, e = idx, idx + len(surf); cursor = e
        lab = NER_TYPE.get(t, "METRIC")
        if lab == "PERCENTAGE" and ("نقط" in surf or "point" in surf.lower()): lab = "PERCENTAGE_POINT_CHANGE"
        hit = [(i, ts, te) for i, (_, ts, te) in enumerate(toks) if ts < e and te > s]
        if not hit: continue
        a2 = min(h[1] for h in hit); b2 = max(h[2] for h in hit)
        for k, (i, _, _) in enumerate(hit): tags[i] = ("B-" if k == 0 else "I-") + lab
        offs.append({"type": t, "ner_label": lab, "text": q[a2:b2], "start": a2, "end": b2})
    return [t for t, _, _ in toks], [[ts, te] for _, ts, te in toks], tags, offs

def cohen_kappa(a, b):
    labels = sorted(set(a) | set(b)); n = len(a)
    if n == 0: return None
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca = collections.Counter(a); cb = collections.Counter(b)
    pe = sum((ca[l] / n) * (cb[l] / n) for l in labels)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)

r1 = {x["record_id"]: x for x in read_ws(R1)}
r2 = {x["record_id"]: x for x in read_ws(R2)}
adj = {x["record_id"]: x for x in read_ws(ADJ, "adjudication")}
ids = sorted(set(r1) & set(r2))

both = [i for i in ids if filled(r1[i]) and filled(r2[i])]
report = {"n_records": len(ids), "n_both_reviewed": len(both)}
if both:
    ia = [str(col(r1[i], "intent")).strip() for i in both]
    ib = [str(col(r2[i], "intent")).strip() for i in both]
    da = [str(col(r1[i], "dialect_identity")).strip() for i in both]
    db = [str(col(r2[i], "dialect_identity")).strip() for i in both]
    report["intent_cohen_kappa"] = round(cohen_kappa(ia, ib), 4)
    report["dialect_cohen_kappa"] = round(cohen_kappa(da, db), 4)
    report["intent_raw_agreement"] = round(sum(1 for x, y in zip(ia, ib) if x == y) / len(both), 4)
else:
    report["note"] = "No rows reviewed by BOTH reviewers yet — agreement NOT computed (not fabricated)."

# export adjudicated-approved
approved = []
for i in ids:
    a = adj.get(i, {})
    status = str(col(a, "adjudication_status")).strip()
    if status not in ("agreed", "resolved_by_adjudicator"): continue
    q = str(r1[i]["user_query"])
    fin_int = str(col(a, "FINAL_intent")).strip() or str(col(r1[i], "intent")).strip()
    fin_dia = str(col(a, "FINAL_dialect")).strip() or str(col(r1[i], "dialect_identity")).strip()
    ents = parse_entities(col(a, "FINAL_entities") or col(r1[i], "entities"))
    toks, spans, tags, offs = locate_and_tag(q, ents)
    approved.append({"record_id": i, "user_query": q, "intent_primary": fin_int, "dialect_label": fin_dia,
                     "tokens": toks, "token_spans": spans, "bio_tags": tags, "character_offsets": offs,
                     "annotation_status": "adjudicated", "source_type": "human_reviewed"})
report["n_approved_exported"] = len(approved)

# write approved exports (empty until humans review — honest)
with open(os.path.join(HERE, "Approved_Urban_Pilot_Dataset.jsonl"), "w", encoding="utf-8") as f:
    for r in approved: f.write(json.dumps(r, ensure_ascii=False) + "\n")
with open(os.path.join(HERE, "Approved_Urban_NER_BIO.jsonl"), "w", encoding="utf-8") as f:
    for r in approved:
        f.write(json.dumps({k: r[k] for k in ("record_id","user_query","tokens","token_spans","bio_tags","character_offsets")}, ensure_ascii=False) + "\n")
with open(os.path.join(HERE, "Approved_Urban_NER_CoNLL.txt"), "w", encoding="utf-8") as f:
    for r in approved:
        for tk, tg in zip(r["tokens"], r["bio_tags"]): f.write(f"{tk}\t{tg}\n")
        f.write("\n")
import csv as _csv
with open(os.path.join(HERE, "Approved_Urban_Pilot_Dataset.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = _csv.writer(f); w.writerow(["record_id","user_query","intent_primary","dialect_label","bio_tags","character_offsets","annotation_status","source_type"])
    for r in approved:
        w.writerow([r["record_id"], r["user_query"], r["intent_primary"], r["dialect_label"],
                    json.dumps(r["bio_tags"], ensure_ascii=False), json.dumps(r["character_offsets"], ensure_ascii=False),
                    r["annotation_status"], r["source_type"]])
json.dump(report, open(os.path.join(HERE, "Annotation_Merge_Report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(report, ensure_ascii=False, indent=2))
print(f"approved exports written: {len(approved)} records (CSV/JSONL/BIO/CoNLL).")
