# -*- coding: utf-8 -*-
"""
Phase 4 · Task 11 — Build Urban_Annotation_Workbook.xlsx
========================================================
A two-reviewer + adjudicator annotation workbook seeded from the validated pilot
(300 rows). Dropdown data-validation, auto-filters, frozen headers, reference
sheets. openpyxl only (already installed). Memory-lean: streams the pilot CSV.

NOTE: the seeded labels are the SYNTHETIC suggestions (source_type=
synthetic_illustrative). Reviewers VERIFY them; nothing is pre-marked agreed.
"""
import os, csv, json
from openpyxl import Workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

PH4 = r"D:\Dialect_Analysis\Phase4"
PILOT = os.path.join(PH4, "02_pilot_annotation")
VERIF = os.path.join(PH4, "01_verification_docs")
OUT = os.path.join(PILOT, "Urban_Annotation_Workbook.xlsx")

# ---- load reference data
with open(os.path.join(PILOT, "Urban_Pilot_Dataset.csv"), encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
intent_map = json.load(open(os.path.join(PILOT, "Intent_Label_Map.json"), encoding="utf-8"))
entity_map = json.load(open(os.path.join(PILOT, "Entity_Label_Map.json"), encoding="utf-8"))
tax = json.load(open(os.path.join(VERIF, "Urban_Intent_Taxonomy.json"), encoding="utf-8"))

intents = sorted(intent_map["intent_to_id"].keys())
dialects = ["jordanian", "palestinian", "shared_levantine", "msa", "code_switch", "arabizi", "other"]
domains = sorted({r["domain"] for r in rows})
caps = ["supported", "partial", "planned"]
ner_types = entity_map["ner_types"]
agree = ["", "agree", "disagree", "unsure"]
adj = ["pending", "agreed", "resolved_by_adjudicator", "rejected"]
yn = ["True", "False"]

# ---- styling
HEAD = Font(bold=True, color="FFFFFF", size=11)
HEADFILL = PatternFill("solid", fgColor="2E7D32")       # green
SUBFILL = PatternFill("solid", fgColor="A5D6A7")
NOTEFILL = PatternFill("solid", fgColor="FFF9C4")
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center")
THIN = Border(*(Side(style="thin", color="CCCCCC"),) * 4)


def style_header(ws, ncols, row=1, fill=HEADFILL):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = HEAD
        cell.fill = fill
        cell.alignment = CENTER
        cell.border = THIN


def widths(ws, mapping):
    for col, w in mapping.items():
        ws.column_dimensions[col].width = w


wb = Workbook()

# ================================================================= 00 README
ws = wb.active
ws.title = "00_README"
readme = [
    ["UrbanSense-AI — Urban NLP Annotation Workbook (Phase 4 · pilot)", ""],
    ["", ""],
    ["Purpose", "Human verification of the 300-row synthetic pilot: intent, dialect, entities, capability."],
    ["Status of seed labels", "SYNTHETIC & UNVERIFIED (source_type=synthetic_illustrative). Nothing is pre-agreed."],
    ["Workflow", "1) Reviewer 1 verifies on 05_Reviewer1  2) Reviewer 2 independently on 06_Reviewer2"],
    ["", "3) Disagreements adjudicated on 07_Adjudication  4) Track agreement on 10_IAA_Tracking"],
    ["Reviewers", "Reviewer 1 = native Jordanian speaker; Reviewer 2 = native Palestinian speaker (dialect set by native speaker)."],
    ["Golden rules", "Never fabricate numbers/locations/results. Templates keep {placeholders}. Capability = what backend does TODAY."],
    ["Dialect rule", "jordanian/palestinian ONLY on a genuine marker; else shared_levantine / msa. Record confidence."],
    ["Entity rule", "Char offsets over RAW user_query. Keep clitics in the token. Implicit slots: start=-1 (no span)."],
    ["Do NOT", "train/fine-tune models, generate large synthetic data, modify raw data / heat model / website."],
    ["Reference sheets", "01_Intent_Taxonomy, 02_Entity_Schema, 03_Dialect_Guide, 04_BIO_Guidelines, 11_Capability_Legend"],
    ["Validation", "Dataset built & validated 2026-12-05: 300 rows, 0 errors (see Dataset_Validation_Report.json)."],
    ["IAA targets", "intent/domain κ≥0.75 · dialect κ≥0.70 · entity spans token-F1≥0.85. Do not scale up until met."],
]
for r in readme:
    ws.append(r)
ws["A1"].font = Font(bold=True, size=14, color="1B5E20")
for i in range(3, len(readme) + 1):
    ws.cell(row=i, column=1).font = Font(bold=True)
    ws.cell(row=i, column=2).alignment = WRAP
widths(ws, {"A": 22, "B": 110})

# ================================================================= 01 Intent taxonomy
ws = wb.create_sheet("01_Intent_Taxonomy")
ws.append(["intent", "canonical_uppercase_id", "domain", "label_ar", "capability_status",
           "required_entities", "map_action"])
style_header(ws, 7)
alias = intent_map["canonical_uppercase_alias"]
for dom in tax["domains"]:
    for it in dom["intents"]:
        ws.append([it["intent"], alias.get(it["intent"], ""), dom["domain"], it.get("label_ar", ""),
                   it.get("capability_status", ""), ", ".join(it.get("required_entities", [])),
                   it.get("map_action") or ""])
ws.auto_filter.ref = f"A1:G{ws.max_row}"
ws.freeze_panes = "A2"
widths(ws, {"A": 26, "B": 26, "C": 24, "D": 26, "E": 16, "F": 34, "G": 20})

# ================================================================= 02 Entity schema
ws = wb.create_sheet("02_Entity_Schema")
ws.append(["ner_label", "entity_type", "named_entity_or_slot", "value_type", "label_ar", "notes"])
style_header(ws, 6)
nevs = entity_map["named_entity_vs_slot"]
etype_for_label = {}
for et, lab in entity_map["entity_type_to_ner_label"].items():
    etype_for_label.setdefault(lab, []).append(et)
# definitions from schema
edefs = {e["type"]: e for e in json.load(open(os.path.join(VERIF, "Urban_Entity_Schema.json"), encoding="utf-8"))["entity_types"]}
for lab in ner_types:
    ets = etype_for_label.get(lab, [])
    la = "; ".join(edefs[e]["label_ar"] for e in ets if e in edefs)
    vt = "; ".join(sorted({edefs[e].get("value_type", "") for e in ets if e in edefs}))
    ws.append([lab, ", ".join(ets), nevs.get(lab, ""), vt, la,
               "allowed: " + "; ".join(sorted({v for e in ets if e in edefs for v in edefs[e].get("allowed_values", [])}))])
ws.auto_filter.ref = f"A1:F{ws.max_row}"
ws.freeze_panes = "A2"
widths(ws, {"A": 24, "B": 34, "C": 18, "D": 20, "E": 26, "F": 46})

# ================================================================= 03 Dialect guide
ws = wb.create_sheet("03_Dialect_Guide")
ws.append(["dialect_label", "markers / rule", "example"])
style_header(ws, 3)
for r in [
    ["jordanian", "قديش، هسا، لهجة إربدية، مميّزات أردنية واضحة", "قديش حرارة الخلية 71198؟"],
    ["palestinian", "اديش، هلأ، مميّزات فلسطينية (نابلسي/فلاحي)", "اديش سخونة الخلية 71198؟"],
    ["shared_levantine", "شو، بدي، مش — مشترك بلا حسم لأحدهما (افتراضي عند الشك)", "شو الـ HPI للخلية؟"],
    ["msa", "فصحى كاملة: ماذا، كيف، الآن", "ما درجة حرارة سطح الأرض للخلية؟"],
    ["code_switch", "عربي + لاتيني (LST, cell, map)", "شو الـ LST تبع cell 71198؟"],
    ["arabizi", "عربي بأحرف لاتينية/أرقام (2ديش)", "2ديش 7araret el khaliyeh?"],
    ["other", "غير ذلك", ""],
]:
    ws.append(r)
ws["A1"].comment = None
ws.append([])
ws.append(["Note", "Jaccard≈0.37 JO/PS shared vocab (Phase-2). On shared markers → shared_levantine + lower confidence (≤0.6).", ""])
ws.freeze_panes = "A2"
widths(ws, {"A": 18, "B": 70, "C": 40})

# ================================================================= 04 BIO guidelines (condensed)
ws = wb.create_sheet("04_BIO_Guidelines")
for r in [
    ["BIO / Slot quick rules (full: BIO_Annotation_Guidelines.md)"],
    ["Tokenization", "whitespace+punct word tokens; digit run = 1 token; one tag per token."],
    ["IOB2", "B- first token, I- continuation (same type only), O outside. No O→I-*."],
    ["Clitics", "tag the WHOLE token incl. ال/بـ/لـ/و + enclitics. Do not split clitics."],
    ["Numbers", "cell# w/ خلية→B-CELL_ID; ranking#→B-TOP_K; %→B-PERCENTAGE."],
    ["NE vs slot", "NE: LOCATION/NEIGHBORHOOD/STREET/LANDMARK/TIME_REFERENCE. Slot: the rest."],
    ["Implicit slot", "concept present, no surface → entities start=-1, excluded from BIO/offsets."],
    ["Value", "text=surface, value=canonical (٧١١٩٨→71198, تشجير→vegetation)."],
]:
    ws.append(r)
ws["A1"].font = Font(bold=True, size=12, color="1B5E20")
for i in range(2, 9):
    ws.cell(row=i, column=1).font = Font(bold=True)
    ws.cell(row=i, column=2).alignment = WRAP
widths(ws, {"A": 16, "B": 90})

# ================================================================= Lists (hidden) for dropdowns
wl = wb.create_sheet("Lists")
cols = {"A": intents, "B": dialects, "C": domains, "D": caps, "E": agree, "F": adj, "G": yn, "H": ner_types}
for col, vals in cols.items():
    wl[f"{col}1"] = {"A": "intents", "B": "dialects", "C": "domains", "D": "caps",
                     "E": "agree", "F": "adj", "G": "bool", "H": "ner_types"}[col]
    for i, v in enumerate(vals, start=2):
        wl[f"{col}{i}"] = v
wl.sheet_state = "hidden"


def rng(col, n):
    return f"Lists!${col}$2:${col}${n+1}"


# ================================================================= reviewer sheet factory
REV_COLS = ["record_id", "user_query", "seed_dialect", "seed_intent_primary", "seed_domain",
            "seed_capability", "seed_entities",
            "REV_dialect", "REV_intent_primary", "REV_capability",
            "REV_entities_ok", "REV_dialect_conf", "REV_decision", "REV_notes"]


def build_reviewer(title, fill):
    ws = wb.create_sheet(title)
    ws.append(REV_COLS)
    style_header(ws, len(REV_COLS), fill=fill)
    for r in rows:
        ents = r.get("entities", "")
        try:
            el = json.loads(ents) if ents else []
            ents_disp = "; ".join(f"{e.get('type')}={e.get('text')}" for e in el) if el else ""
        except Exception:
            ents_disp = ents[:80]
        ws.append([r["record_id"], r["user_query"], r["dialect_label"], r["intent_primary"],
                   r["domain"], r["capability_status"], ents_disp,
                   "", "", "", "", "", "", ""])
    n = ws.max_row
    # data validations
    dvs = [
        (rng("B", len(dialects)), ["H"]),            # REV_dialect  -> col H
        (rng("A", len(intents)), ["I"]),             # REV_intent   -> col I
        (rng("D", len(caps)), ["J"]),                # REV_capability -> col J
        (rng("G", len(yn)), ["K"]),                  # entities_ok  -> col K
        (rng("E", len(agree)), ["M"]),               # decision     -> col M
    ]
    for formula, colletters in dvs:
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        ws.add_data_validation(dv)
        for cl in colletters:
            dv.add(f"{cl}2:{cl}{n}")
    # conf numeric 0-1
    dvc = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=True)
    ws.add_data_validation(dvc)
    dvc.add(f"L2:L{n}")
    ws.auto_filter.ref = f"A1:{get_column_letter(len(REV_COLS))}{n}"
    ws.freeze_panes = "C2"
    widths(ws, {"A": 11, "B": 40, "C": 15, "D": 24, "E": 20, "F": 13, "G": 34,
                "H": 15, "I": 24, "J": 13, "K": 14, "L": 13, "M": 13, "N": 30})
    for rr in range(2, n + 1):
        ws.cell(row=rr, column=2).alignment = WRAP
        ws.cell(row=rr, column=7).alignment = WRAP
    return title


build_reviewer("05_Reviewer1", PatternFill("solid", fgColor="1565C0"))   # blue
build_reviewer("06_Reviewer2", PatternFill("solid", fgColor="6A1B9A"))   # purple

# ================================================================= 07 Adjudication
ws = wb.create_sheet("07_Adjudication")
ADJ_COLS = ["record_id", "user_query", "R1_intent", "R2_intent", "R1_dialect", "R2_dialect",
            "FINAL_intent", "FINAL_dialect", "FINAL_capability", "adjudication_status", "adjudicator_notes"]
ws.append(ADJ_COLS)
style_header(ws, len(ADJ_COLS), fill=PatternFill("solid", fgColor="C62828"))  # red
for r in rows:
    # formulas pull reviewer values; left blank for manual where needed
    rid = r["record_id"]
    ws.append([rid, r["user_query"],
               f"=IFERROR(INDEX('05_Reviewer1'!$I:$I,MATCH($A{ws.max_row+1},'05_Reviewer1'!$A:$A,0)),\"\")",
               f"=IFERROR(INDEX('06_Reviewer2'!$I:$I,MATCH($A{ws.max_row+1},'06_Reviewer2'!$A:$A,0)),\"\")",
               f"=IFERROR(INDEX('05_Reviewer1'!$H:$H,MATCH($A{ws.max_row+1},'05_Reviewer1'!$A:$A,0)),\"\")",
               f"=IFERROR(INDEX('06_Reviewer2'!$H:$H,MATCH($A{ws.max_row+1},'06_Reviewer2'!$A:$A,0)),\"\")",
               "", "", "", "pending", ""])
n = ws.max_row
dv = DataValidation(type="list", formula1=rng("A", len(intents)), allow_blank=True); ws.add_data_validation(dv); dv.add(f"G2:G{n}")
dv = DataValidation(type="list", formula1=rng("B", len(dialects)), allow_blank=True); ws.add_data_validation(dv); dv.add(f"H2:H{n}")
dv = DataValidation(type="list", formula1=rng("D", len(caps)), allow_blank=True); ws.add_data_validation(dv); dv.add(f"I2:I{n}")
dv = DataValidation(type="list", formula1=rng("F", len(adj)), allow_blank=True); ws.add_data_validation(dv); dv.add(f"J2:J{n}")
ws.auto_filter.ref = f"A1:{get_column_letter(len(ADJ_COLS))}{n}"
ws.freeze_panes = "C2"
widths(ws, {"A": 11, "B": 40, "C": 22, "D": 22, "E": 15, "F": 15, "G": 22, "H": 15, "I": 15, "J": 22, "K": 34})

# ================================================================= 08 Entity_Spans review
ws = wb.create_sheet("08_Entity_Spans")
ws.append(["record_id", "user_query", "entity_type", "ner_label", "surface_text", "start", "end",
           "value", "SPAN_ok", "notes"])
style_header(ws, 10, fill=PatternFill("solid", fgColor="00838F"))  # teal
cnt = 0
for r in rows:
    try:
        offs = json.loads(r.get("character_offsets", "") or "[]")
    except Exception:
        offs = []
    for e in offs:
        ws.append([r["record_id"], r["user_query"], e.get("type", ""), e.get("ner_label", ""),
                   e.get("text", ""), e.get("start", ""), e.get("end", ""), e.get("value", ""), "", ""])
        cnt += 1
n = ws.max_row
dv = DataValidation(type="list", formula1=rng("G", len(yn)), allow_blank=True); ws.add_data_validation(dv); dv.add(f"I2:I{n}")
ws.auto_filter.ref = f"A1:J{n}"
ws.freeze_panes = "C2"
widths(ws, {"A": 11, "B": 40, "C": 20, "D": 18, "E": 18, "F": 8, "G": 8, "H": 16, "I": 10, "J": 30})

# ================================================================= 09 Image_Annotation
ws = wb.create_sheet("09_Image_Annotation")
img_tmpl = os.path.join(PH4, "04_image_captioning", "Urban_Image_Annotation_Template.csv")
if os.path.exists(img_tmpl):
    with open(img_tmpl, encoding="utf-8-sig", newline="") as f:
        ir = list(csv.reader(f))
    for row in ir:
        ws.append(row)
    if ir:
        style_header(ws, len(ir[0]), fill=PatternFill("solid", fgColor="4E342E"))  # brown
        ws.auto_filter.ref = f"A1:{get_column_letter(len(ir[0]))}{ws.max_row}"
        ws.freeze_panes = "A2"
else:
    ws.append(["(Urban_Image_Annotation_Template.csv not found)"])
for col in "ABCDEFGHIJ":
    ws.column_dimensions[col].width = 22

# ================================================================= 10 IAA_Tracking
ws = wb.create_sheet("10_IAA_Tracking")
ws.append(["batch", "n_items", "intent_kappa", "domain_kappa", "dialect_kappa",
           "entity_token_F1", "target_met?", "date", "notes"])
style_header(ws, 9, fill=PatternFill("solid", fgColor="2E7D32"))
ws.append(["pilot-300", len(rows), "", "", "", "", "", "", "fill after reviews; targets: int/dom≥0.75, dia≥0.70, ent-F1≥0.85"])
ws.append(["targets", "", "0.75", "0.75", "0.70", "0.85", "", "", "gate before scale-up"])
ws.freeze_panes = "A2"
widths(ws, {"A": 14, "B": 10, "C": 13, "D": 13, "E": 13, "F": 15, "G": 12, "H": 12, "I": 60})

# ================================================================= 11 Capability_Legend
ws = wb.create_sheet("11_Capability_Legend")
ws.append(["capability_status", "meaning"])
style_header(ws, 2)
for k, v in tax["capability_legend"].items():
    ws.append([k, v])
ws.append([])
ws.append(["number_policy", tax["number_policy"]])
ws.append(["dialect_policy", tax["dialect_policy"]])
for rr in range(2, ws.max_row + 1):
    ws.cell(row=rr, column=2).alignment = WRAP
widths(ws, {"A": 20, "B": 100})

# ================================================================= 12 Change_Log
ws = wb.create_sheet("12_Change_Log")
ws.append(["date", "who", "change"])
style_header(ws, 3)
ws.append(["2026-12-05", "pipeline", "Workbook generated from validated 300-row pilot (0 errors)."])
ws.append(["", "reviewer1", ""])
ws.append(["", "reviewer2", ""])
ws.append(["", "adjudicator", ""])
widths(ws, {"A": 14, "B": 16, "C": 90})

# order: move Lists to end already; ensure README first (it is active/0)
wb.save(OUT)
print("WROTE", OUT)
print("sheets:", wb.sheetnames)
print("reviewer rows:", len(rows), "| entity-span rows:", cnt)
