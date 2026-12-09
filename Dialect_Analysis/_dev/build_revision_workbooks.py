# -*- coding: utf-8 -*-
"""Phase 4.1 · Task 11 — independent reviewer workbooks + adjudication.
Two BLIND reviewer workbooks (NO synthetic seed labels, NO cross-reviewer view)
+ an adjudication workbook. openpyxl. Seeds only the user_query (+ a corrected_query
field) so reviewers annotate from scratch."""
import os, json
from openpyxl import Workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

OUT = r"D:\Dialect_Analysis\Phase4\Phase4_QA_Revision"
rows = [json.loads(l) for l in open(os.path.join(OUT, "Revised_Urban_Pilot_Dataset.jsonl"), encoding="utf-8") if l.strip()]
tax = json.load(open(os.path.join(OUT, "Revised_Intent_Taxonomy.json"), encoding="utf-8"))
sch = json.load(open(os.path.join(OUT, "Revised_Entity_Schema.json"), encoding="utf-8"))

intents = sorted(i["intent"] for i in tax["intents"])
ent_types = sorted(sch["entity_type_to_ner_label"].keys())
dialects = ["jordanian", "palestinian", "shared_levantine", "msa"]
scripts = ["arabic", "mixed", "arabizi"]
styles = ["colloquial", "formal", "terse", "verbose"]
rate = ["", "1", "2", "3", "4", "5"]
conf = ["", "0.2", "0.4", "0.6", "0.8", "1.0"]

HEAD = Font(bold=True, color="FFFFFF"); WRAP = Alignment(wrap_text=True, vertical="top")
COLS = ["record_id", "user_query", "corrected_query", "dialect_identity", "writing_style", "script",
        "intent", "secondary_intent", "entities (type:surface | type:surface)", "missing_entities",
        "backend_arguments", "dialect_naturalness_1_5", "corrected_dialect_response",
        "reviewer_confidence_0_1", "notes"]

def lists_sheet(wb):
    wl = wb.create_sheet("Lists"); wl.sheet_state = "hidden"
    data = {"A": intents, "B": dialects, "C": scripts, "D": styles, "E": rate, "F": conf, "G": ent_types}
    for col, vals in data.items():
        for i, v in enumerate(vals, 1): wl[f"{col}{i}"] = v
    return wl

def rng(col, vals): return f"Lists!${col}$1:${col}${len(vals)}"

def ref_sheet(wb, color):
    ws = wb.create_sheet("00_Guide")
    ws.append(["Independent annotation — BLIND. You do NOT see the synthetic seed labels or the other reviewer."])
    ws.append(["Annotate each query from scratch. Use the dropdowns. For entities, write 'type:surface' pairs separated by '|'."])
    ws.append(["Entity types:", ", ".join(ent_types)])
    ws.append(["Intents:", ", ".join(intents)])
    ws.append(["Dialect = IDENTITY (jo/ps/shared/msa). Script (arabic/mixed/arabizi) and style are SEPARATE — do not let script replace dialect."])
    ws.append(["Do NOT force a country label on shared Levantine wording. Numbers come from the backend; keep {placeholders} in responses."])
    ws.append(["dialect_naturalness: 1=unnatural .. 5=fully natural. confidence: your certainty 0..1."])
    ws["A1"].font = Font(bold=True, size=12)
    for i in range(1, 8): ws.cell(row=i, column=1).alignment = WRAP
    ws.column_dimensions["A"].width = 120
    return ws

def build(path, who, color):
    wb = Workbook(); wb.remove(wb.active)
    ref_sheet(wb, color)
    ws = wb.create_sheet("annotation")
    ws.append(COLS)
    fill = PatternFill("solid", fgColor=color)
    for c in range(1, len(COLS) + 1):
        ws.cell(row=1, column=c).font = HEAD; ws.cell(row=1, column=c).fill = fill
    for r in rows:
        ws.append([r["record_id"], r["user_query"], "", "", "", "", "", "", "", "", "", "", "", "", ""])
    n = ws.max_row
    lists_sheet(wb)
    dv_map = [("D", rng("B", dialects)), ("E", rng("D", styles)), ("F", rng("C", scripts)),
              ("G", rng("A", intents)), ("H", rng("A", intents)), ("L", rng("E", rate)), ("N", rng("F", conf))]
    for col, formula in dv_map:
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        ws.add_data_validation(dv); dv.add(f"{col}2:{col}{n}")
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLS))}{n}"
    ws.freeze_panes = "C2"
    widths = {"A": 11, "B": 42, "C": 42, "D": 15, "E": 13, "F": 10, "G": 22, "H": 20,
              "I": 34, "J": 24, "K": 24, "L": 12, "M": 40, "N": 14, "O": 26}
    for col, w in widths.items(): ws.column_dimensions[col].width = w
    for rr in range(2, n + 1):
        ws.cell(row=rr, column=2).alignment = WRAP
    wb.save(path)
    print("wrote", os.path.basename(path), "rows:", n)

build(os.path.join(OUT, "Reviewer1_Independent.xlsx"), "reviewer_1", "1565C0")
build(os.path.join(OUT, "Reviewer2_Independent.xlsx"), "reviewer_2", "6A1B9A")

# ---- adjudication workbook (populated by Annotation_Export.py merge; starts with ids+query)
wb = Workbook(); wb.remove(wb.active)
ws = wb.create_sheet("adjudication")
ACOLS = ["record_id", "user_query", "R1_intent", "R2_intent", "agree_intent",
         "R1_dialect", "R2_dialect", "agree_dialect", "R1_entities", "R2_entities", "agree_entities",
         "FINAL_intent", "FINAL_dialect", "FINAL_script", "FINAL_entities", "FINAL_response",
         "adjudication_status", "adjudicator_notes"]
ws.append(ACOLS)
fill = PatternFill("solid", fgColor="C62828")
for c in range(1, len(ACOLS) + 1):
    ws.cell(row=1, column=c).font = HEAD; ws.cell(row=1, column=c).fill = fill
for r in rows:
    ws.append([r["record_id"], r["user_query"]] + [""] * (len(ACOLS) - 2))
n = ws.max_row
wl = wb.create_sheet("Lists"); wl.sheet_state = "hidden"
for i, v in enumerate(intents, 1): wl[f"A{i}"] = v
for i, v in enumerate(dialects, 1): wl[f"B{i}"] = v
for i, v in enumerate(["pending", "agreed", "resolved_by_adjudicator", "rejected"], 1): wl[f"C{i}"] = v
for col, cl in [("L", "A"), ("M", "B")]:
    dv = DataValidation(type="list", formula1=f"Lists!${cl}$1:${cl}${len(intents) if cl=='A' else len(dialects)}", allow_blank=True)
    ws.add_data_validation(dv); dv.add(f"{col}2:{col}{n}")
dv = DataValidation(type="list", formula1="Lists!$C$1:$C$4", allow_blank=True)
ws.add_data_validation(dv); dv.add(f"Q2:Q{n}")
ws.auto_filter.ref = f"A1:{get_column_letter(len(ACOLS))}{n}"; ws.freeze_panes = "C2"
for col, w in {"A": 11, "B": 40}.items(): ws.column_dimensions[col].width = w
for c in range(3, len(ACOLS) + 1): ws.column_dimensions[get_column_letter(c)].width = 18
wb.save(os.path.join(OUT, "Adjudication_Workbook.xlsx"))
print("wrote Adjudication_Workbook.xlsx rows:", n)
