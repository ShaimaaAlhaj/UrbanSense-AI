# -*- coding: utf-8 -*-
"""
UrbanSense-AI — Phase 4.1 revision engine
=========================================
Reads the existing 300-record pilot and produces the CORRECTED dataset into
Phase4/Phase4_QA_Revision/, fixing the independent-audit findings:

  * Unicode-aware Arabic tokenizer (combining marks stay in the word).
  * Char offsets DERIVED from token boundaries -> BIO<->offset consistent by
    construction (whole-token clitic policy, documented).
  * Exact-duplicate collapse (conversation turns preserved).
  * Connected LEAKAGE groups (union-find over norm-text, conversation, template,
    numeric-variant family) in addition to semantic paraphrase groups.
  * Intent vs runtime status separated: handle_unavailable_data is NOT an intent;
    the real intent is kept + runtime_status (NO_DATA / NOT_SUPPORTED). New
    compare_locations intent. Backend action/capability verified read-only.
  * Scenario records marked PLANNED; cool_roofs/shading/fountains flagged as not
    in the model's canopy design; G1/G2 canopy (+3pp/+6pp) added as named planned
    scenarios. No fabricated scenario results.
  * Coverage additions for LANDMARK, SCENARIO_ID, PERCENTAGE_POINT_CHANGE, PERCENTAGE
    and more Palestinian/MSA examples. Bounded (~40), all synthetic & unverified.
  * dialect identity separated from writing_style and script.

NO model training. Memory-lean (stdlib). Writes only under Phase4_QA_Revision.
"""
import os, csv, json, re, unicodedata, collections

SRC = r"D:\Dialect_Analysis\Phase4\02_pilot_annotation\Urban_Pilot_Dataset.jsonl"
OUT = r"D:\Dialect_Analysis\Phase4\Phase4_QA_Revision"
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- normalization + tokenizer
ZW = re.compile(r"[\u200b\u200c\u200d\u200e\u200f\ufeff]")
TAT = re.compile("\u0640")
ARDIG = str.maketrans("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669", "0123456789")
def normalize_text(s):
    s = unicodedata.normalize("NFC", s or ""); s = ZW.sub("", s); s = TAT.sub("", s)
    return re.sub(r"\s+", " ", s.translate(ARDIG)).strip()

# Unicode-aware: an Arabic word is letters + ATTACHED combining marks (tashkeel,
# shadda, superscript alef). \u0621-\u065F covers letters+marks; \u0660-\u0669 are
# Arabic-Indic DIGITS (excluded -> own token); \u0670-\u06D3 more letters.
TOK = re.compile(r"[\u0621-\u065F\u0670-\u06D3]+|[\u0660-\u0669]+|[A-Za-z0-9']+|[^\s]")
def tokenize(q):
    return [(m.group(0), m.start(), m.end()) for m in TOK.finditer(q)]

def assert_no_lone_marks(toks):
    for tok, _, _ in toks:
        if tok and all(unicodedata.category(c) == "Mn" for c in tok):
            return False
    return True

# ---------------------------------------------------------------- entity -> NER label
NER_TYPE = {
 "cell_id": "CELL_ID", "count": "TOP_K", "area": "LOCATION", "neighborhood": "NEIGHBORHOOD",
 "street": "STREET", "landmark": "LANDMARK", "intervention_type": "INTERVENTION_TYPE",
 "complaint_category": "COMPLAINT_CATEGORY", "traffic_indicator": "TRAFFIC_INDICATOR",
 "time_reference": "TIME_REFERENCE", "image_reference": "IMAGE_REFERENCE",
 "map_layer": "METRIC", "temperature_metric": "METRIC", "heat_priority_indicator": "METRIC",
 "percentage_change": "PERCENTAGE", "percentage_point_change": "PERCENTAGE_POINT_CHANGE",
 "scenario_id": "SCENARIO_ID",
}
NER_TYPES = ["LOCATION","NEIGHBORHOOD","STREET","LANDMARK","CELL_ID","METRIC","TOP_K",
             "SCENARIO_ID","INTERVENTION_TYPE","PERCENTAGE","PERCENTAGE_POINT_CHANGE",
             "COMPLAINT_CATEGORY","TRAFFIC_INDICATOR","TIME_REFERENCE","IMAGE_REFERENCE"]
NE_VS_SLOT = {
 "LOCATION":"named_entity","NEIGHBORHOOD":"named_entity","STREET":"named_entity",
 "LANDMARK":"named_entity","TIME_REFERENCE":"named_entity",
 "CELL_ID":"slot","METRIC":"slot","TOP_K":"slot","SCENARIO_ID":"slot",
 "INTERVENTION_TYPE":"slot","PERCENTAGE":"slot","PERCENTAGE_POINT_CHANGE":"slot",
 "COMPLAINT_CATEGORY":"slot","TRAFFIC_INDICATOR":"slot","IMAGE_REFERENCE":"slot"}
def ner_label(etype, text):
    lab = NER_TYPE.get(etype, "METRIC")
    if lab == "PERCENTAGE" and ("\u0646\u0642\u0637" in str(text) or "point" in str(text).lower()):
        return "PERCENTAGE_POINT_CHANGE"
    return lab

# ---------------------------------------------------------------- load source
rows = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]

# ---------------------------------------------------------------- 1) exact-duplicate collapse
def dkey(r):
    ents = tuple(sorted((e.get("type"), str(e.get("value"))) for e in r.get("entities", [])))
    return (r["user_query"], r["intent_primary"], ents, r.get("conversation_id", ""))
seen = {}; deduped = []; collapsed = 0
for r in rows:
    k = dkey(r)
    if k in seen:
        collapsed += 1; continue
    seen[k] = True; deduped.append(r)
rows = deduped

# ---------------------------------------------------------------- 2) intent/runtime corrections
# handle_unavailable_data is NOT a user intent -> restore real intent + runtime_status.
# (verified against heat_retrieval.py signatures, read-only)
CORR = {
 "URB-0291": dict(intent="get_area_average_temperature", action="heat_retrieval.lst_by_area",
                  cap="partial", runtime="NOT_SUPPORTED", args={"area_name": "\u0639\u0628\u062f\u0648\u0646"}),
 "URB-0292": dict(intent="get_area_average_temperature", action="heat_retrieval.lst_by_area",
                  cap="partial", runtime="NOT_SUPPORTED", args={"area_name": "\u062e\u0644\u062f\u0627"}),
 "URB-0293": dict(intent="get_area_average_temperature", action="heat_retrieval.lst_by_area",
                  cap="partial", runtime="NOT_SUPPORTED", args={"area_name": "\u0627\u0644\u0635\u0648\u064a\u0641\u064a\u0629"}),
 "URB-0294": dict(intent="compare_locations", action="heat_retrieval.compare_areas",
                  cap="partial", runtime="NOT_SUPPORTED",
                  args={"area_a": "\u062e\u0644\u062f\u0627", "area_b": "\u0639\u0628\u062f\u0648\u0646"}),
 "URB-0295": dict(intent="get_cell_temperature", action="heat_retrieval.get_lst_by_cell",
                  cap="supported", runtime="NO_DATA", args={"cell_id": 999999}),
 "URB-0296": dict(intent="get_cell_hpi", action="heat_retrieval.get_hpi_by_cell",
                  cap="supported", runtime="NO_DATA", args={"cell_id": 888888}),
 # two-cell comparison: backend has NO compare-cells fn -> partial (two get_lst_by_cell calls)
 "URB-0272": dict(intent="compare_locations", action="heat_retrieval.get_lst_by_cell(x2)",
                  cap="partial", runtime="PARTIAL_CLIENT_SIDE",
                  args={"cell_ids": [10432, 58210]}),
}

# ---------------------------------------------------------------- helpers for runtime/action defaults
SUPPORTED_ACTION = {
 "get_cell_temperature": "heat_retrieval.get_lst_by_cell",
 "get_cell_hpi": "heat_retrieval.get_hpi_by_cell",
 "rank_hottest_cells": "heat_retrieval.top_lst_cells",
 "rank_hpi_cells": "heat_retrieval.hpi_ranking",
 "get_area_average_temperature": "heat_retrieval.lst_by_area",
 "lookup_satellite_image": "heat_retrieval.get_image_by_cell",
 "show_layer_on_map": "query_router:map_action=show_layer",
 "show_locations_on_map": "query_router:map_action=show_cells",
 "request_clarification": "query_router:CLARIFICATION_REQUIRED",
 "out_of_scope": "none",
 "explain_hpi": "answer_formatter:HPI_CAVEAT_AR",
 "compare_locations": "heat_retrieval.compare_areas",
}
PLANNED_INTENTS = {"run_vegetation_scenario","compare_scenarios","get_complaints_by_location",
                   "classify_complaint_category","get_traffic_status","analyze_uploaded_image",
                   "follow_up_question"}
# interventions the smart assistant cannot run YET (bridge not built). NOTE: cool_roofs IS
# implemented in the research engine (POST /api/scenario type="cool-roofs"); it is listed here only
# because, like shading/water_features, it is not reachable from the assistant today. "Unsupported
# in the assistant" is NOT the same as "absent from the research model" — see capability_status().
UNSUPPORTED_INTERVENTIONS = {"cool_roofs","shading","water_features"}

# ---------------------------------------------------------------- 3b) three-axis capability model
# Requested 2026-12-05 (HTTP-API integration phase): every record carries THREE orthogonal status
# fields so "implemented in the original research model" is never conflated with "available in the
# Arabic smart assistant". The G1/G2 greening engine, XGBoost LST model and 83,048 scenario results
# are IMPLEMENTED in the heat website project (C:\Users\Dell\Desktop\Amman-Heat-Website: engine.py +
# FastAPI app.py), reproduced to 1.9e-6 C — but the assistant bridge to them is PENDING, so at
# runtime the assistant cannot answer them yet.
#
#   research_model_status       implemented      -- built & validated in the heat research project
#                               not_implemented  -- no research artifact exists (complaints/traffic/vision)
#                               not_applicable   -- pure dialog control, not a research capability
#   assistant_integration_status integrated      -- wired into the assistant backend and callable now
#                               pending          -- research model exists; HTTP bridge not built yet
#                               planned           -- roadmap module, no research model and no bridge
#   assistant_runtime_capability available       -- the assistant can answer this today
#                               currently_unavailable -- it cannot (pending or planned)
#
# These are SEPARATE from the per-record runtime_status (OK / NO_DATA / NOT_SUPPORTED /
# PARTIAL_CLIENT_SIDE / NOT_IMPLEMENTED / UNSUPPORTED_INTERVENTION / OUT_OF_SCOPE), which is the
# data-level outcome of ONE query inside an already-integrated intent (e.g. an out-of-grid cell_id
# is runtime_status=NO_DATA but the intent is still integrated & available).
SCENARIO_INTENTS = {"run_vegetation_scenario", "compare_scenarios"}
FUTURE_MODULE_INTENTS = {"get_complaints_by_location", "classify_complaint_category",
                         "get_traffic_status", "analyze_uploaded_image", "follow_up_question"}
DIALOG_CONTROL_INTENTS = {"out_of_scope", "request_clarification"}

def capability_status(intent):
    """Returns (research_model_status, assistant_integration_status, assistant_runtime_capability)."""
    if intent in SCENARIO_INTENTS:
        return "implemented", "pending", "currently_unavailable"
    if intent in FUTURE_MODULE_INTENTS:
        return "not_implemented", "planned", "currently_unavailable"
    if intent in DIALOG_CONTROL_INTENTS:
        return "not_applicable", "integrated", "available"
    # LST / HPI / satellite-image / area / map retrieval: answered from research artifacts and
    # already wired into the assistant backend.
    return "implemented", "integrated", "available"

def intervention_values(r):
    return [e.get("value") for e in r.get("entities", []) if e.get("type") == "intervention_type"]

# ---------------------------------------------------------------- 3) apply corrections / defaults
for r in rows:
    rid = r["record_id"]
    r["writing_style"] = ""  # filled below
    r.setdefault("secondary_intent", r.get("intent_secondary", ""))
    if rid in CORR:
        c = CORR[rid]
        r["intent_primary"] = c["intent"]; r["backend_action"] = c["action"]
        r["backend_capability"] = c["cap"]; r["runtime_status"] = c["runtime"]
        r["expected_tool_arguments"] = c["args"]
        # keep entities, but drop dropped-arg mismatch by trusting entities already present
        continue
    it = r["intent_primary"]
    # genuine out_of_scope stays
    if it == "out_of_scope":
        r["backend_action"] = "none"; r["backend_capability"] = "supported"
        r["runtime_status"] = "OUT_OF_SCOPE"; continue
    # scenario records -> PLANNED, fix target arg, flag unsupported interventions
    if it in ("run_vegetation_scenario", "compare_scenarios"):
        ivs = intervention_values(r)
        unsup = [v for v in ivs if v in UNSUPPORTED_INTERVENTIONS]
        r["backend_capability"] = "planned"
        r["runtime_status"] = "UNSUPPORTED_INTERVENTION" if unsup else "NOT_IMPLEMENTED"
        if it == "run_vegetation_scenario":
            r["backend_action"] = "planned:mitigation.run_scenario"
            cell = next((e.get("value") for e in r.get("entities", []) if e.get("type") == "cell_id"), None)
            tgt = {"cell_id": cell} if cell is not None else {"area": "<unresolved_area>"}
            iv = ivs[0] if ivs else "vegetation"
            r["expected_tool_arguments"] = {"intervention_type": iv, "target": tgt}
        else:
            r["backend_action"] = "planned:mitigation.compare_scenarios"
            r["expected_tool_arguments"] = {"intervention_types": ivs}
        continue
    # other planned intents
    if it in PLANNED_INTENTS:
        r["backend_capability"] = "planned"
        r["runtime_status"] = "NOT_IMPLEMENTED"
        r.setdefault("backend_action", r.get("expected_tool", "none"))
        if not r.get("backend_action"):
            r["backend_action"] = r.get("expected_tool", "none")
        continue
    # supported / partial
    r["backend_action"] = SUPPORTED_ACTION.get(it, r.get("expected_tool", "none"))
    r["backend_capability"] = r.get("capability_status", "supported")
    r["runtime_status"] = "OK"

# ---------------------------------------------------------------- 4) dialect identity vs style vs script
JO = ("\u0642\u062f\u064a\u0634", "\u0647\u0633\u0627")          # قديش هسا
PS = ("\u0627\u062f\u064a\u0634", "\u0647\u0644\u0623", "\u0647\u0644\u0642")  # اديش هلأ هلق
def latin_frac(q):
    letters = [c for c in q if c.isalpha()]
    if not letters: return 0.0
    lat = sum(1 for c in letters if c.isascii())
    return lat / len(letters)
def set_dialect_style_script(r):
    q = r["user_query"]; lab = r.get("dialect_label", "")
    lf = latin_frac(q)
    # script
    if lab == "arabizi" or (lf > 0.6 and not any('\u0600' <= c <= '\u06FF' for c in q)):
        script = "arabizi"
    elif lf > 0.05:
        script = "mixed"
    else:
        script = "arabic"
    # recover underlying dialect identity (do NOT let script replace it)
    if lab in ("code_switch", "arabizi"):
        if any(m in q for m in JO): ident = "jordanian"
        elif any(m in q for m in PS): ident = "palestinian"
        else: ident = "shared_levantine"
    else:
        ident = lab or "shared_levantine"
    r["dialect_label"] = ident
    r["script"] = script
    r["writing_style"] = "formal" if ident == "msa" else "colloquial"
for r in rows:
    set_dialect_style_script(r)

# ================================================================ CURATED ADDITIONS (bounded, synthetic+unverified)
# each: (query, dialect, script, domain, intent, entities[(type,surface,value)], action, cap, runtime, viz, template_id, resp)
ADD = []
def A(q, dia, scr, dom, intent, ents, action, cap, runtime, viz="none", tid="", resp="", sec="", req=False, conv="", ti=""):
    ADD.append(dict(user_query=q, dialect_label=dia, script=scr, domain=dom, intent_primary=intent,
                    _ents=ents, backend_action=action, backend_capability=cap, runtime_status=runtime,
                    visualization_action=viz, template_id=tid, expected_response_template=resp,
                    secondary_intent=sec, requires_clarification=req, conversation_id=conv, turn_index=ti))

AR = lambda s: s  # readability
# --- compare_locations (cells = partial; areas verified only) ---
A("\u0642\u0627\u0631\u0646\u0644\u064a \u0628\u064a\u0646 \u0627\u0644\u062e\u0644\u064a\u0629 10432 \u0648\u0627\u0644\u062e\u0644\u064a\u0629 58210 \u0628\u0627\u0644\u062d\u0631\u0627\u0631\u0629",
  "shared_levantine","arabic","urban_heat_lst","compare_locations",
  [("cell_id","10432",10432),("cell_id","58210",58210)],
  "heat_retrieval.get_lst_by_cell(x2)","partial","PARTIAL_CLIENT_SIDE","show_cells","cmp_cells",
  "\u0645\u0642\u0627\u0631\u0646\u0629 \u062d\u0631\u0627\u0631\u0629 \u0627\u0644\u062e\u0644\u064a\u0629 {cell_a} \u0645\u0642\u0627\u0628\u0644 {cell_b}: {lst_a}\u00b0\u0645 \u0648{lst_b}\u00b0\u0645.")
A("\u0623\u064a \u062e\u0644\u064a\u0629 \u0623\u0633\u062e\u0646 10432 \u0648\u0644\u0627 33871\u061f",
  "jordanian","arabic","urban_heat_lst","compare_locations",
  [("cell_id","10432",10432),("cell_id","33871",33871)],
  "heat_retrieval.get_lst_by_cell(x2)","partial","PARTIAL_CLIENT_SIDE","show_cells","cmp_cells",
  "\u0645\u0642\u0627\u0631\u0646\u0629 {cell_a} \u0645\u0642\u0627\u0628\u0644 {cell_b}.")
A("\u0642\u0627\u0631\u0646 \u0645\u062a\u0648\u0633\u0637 \u062d\u0631\u0627\u0631\u0629 \u0623\u0645\u0627\u0646\u0629 \u0639\u0645\u0651\u0627\u0646 \u0627\u0644\u0643\u0628\u0631\u0649 \u0645\u0639 \u0646\u0641\u0633\u0647\u0627 \u0633\u0646\u0629 \u0633\u0627\u0628\u0642\u0629",
  "msa","arabic","urban_heat_lst","compare_locations",
  [("area","\u0623\u0645\u0627\u0646\u0629 \u0639\u0645\u0651\u0627\u0646 \u0627\u0644\u0643\u0628\u0631\u0649","GAM"),("time_reference","\u0633\u0646\u0629 \u0633\u0627\u0628\u0642\u0629","past")],
  "heat_retrieval.compare_areas","partial","NOT_SUPPORTED","none","cmp_area",
  "\u0645\u0642\u0627\u0631\u0646\u0629 \u0632\u0645\u0646\u064a\u0629 \u063a\u064a\u0631 \u0645\u062f\u0639\u0648\u0645\u0629 \u062d\u0627\u0644\u064a\u0627\u064b (\u0628\u064a\u0627\u0646\u0627\u062a LST \u062a\u0627\u0631\u064a\u062e\u064a\u0629 \u0645\u062c\u0645\u0651\u0639\u0629).")
# --- explain_hpi extra families ---
A("\u0639\u0644\u0649 \u0634\u0648 \u0628\u064a\u0639\u062a\u0645\u062f \u0645\u0624\u0634\u0631 \u0627\u0644\u0623\u0648\u0644\u0648\u064a\u0629 \u0627\u0644\u062d\u0631\u0627\u0631\u064a\u0629\u061f",
  "shared_levantine","arabic","heat_priority_index","explain_hpi",
  [("heat_priority_indicator","\u0645\u0624\u0634\u0631 \u0627\u0644\u0623\u0648\u0644\u0648\u064a\u0629 \u0627\u0644\u062d\u0631\u0627\u0631\u064a\u0629","hpi_value")],
  "answer_formatter:HPI_CAVEAT_AR","partial","OK","none","expl_hpi",
  "\u0645\u0624\u0634\u0631 \u0627\u0644\u0623\u0648\u0644\u0648\u064a\u0629 \u064a\u062c\u0645\u0639 \u0627\u0644\u062d\u0631\u0627\u0631\u0629 \u0648\u0627\u0644\u062a\u0639\u0631\u0651\u0636 \u0627\u0644\u0633\u0643\u0627\u0646\u064a \u0648\u0639\u0648\u0627\u0645\u0644 \u0627\u0644\u0633\u0637\u062d.")
A("\u0634\u0648 \u0627\u0644\u0641\u0631\u0642 \u0628\u064a\u0646 HPI \u0648\u062f\u0631\u062c\u0629 \u0627\u0644\u062d\u0631\u0627\u0631\u0629\u061f",
  "palestinian","arabic","heat_priority_index","explain_hpi",
  [("heat_priority_indicator","HPI","hpi_value"),("temperature_metric","\u062f\u0631\u062c\u0629 \u0627\u0644\u062d\u0631\u0627\u0631\u0629","lst")],
  "answer_formatter:HPI_CAVEAT_AR","partial","OK","none","expl_hpi2",
  "\u0627\u0644\u062d\u0631\u0627\u0631\u0629 \u0642\u064a\u0627\u0633 \u0641\u064a\u0632\u064a\u0627\u0626\u064a\u061b HPI \u0645\u0624\u0634\u0631 \u0623\u0648\u0644\u0648\u064a\u0629 \u0645\u0631\u0643\u0651\u0628.")
# --- show_layer extra families ---
A("\u0641\u062a\u062d\u0644\u064a \u0637\u0628\u0642\u0629 \u0627\u0644\u0635\u0648\u0631 \u0627\u0644\u0641\u0636\u0627\u0626\u064a\u0629","palestinian","arabic","gis_map_interaction","show_layer_on_map",
  [("map_layer","\u0627\u0644\u0635\u0648\u0631 \u0627\u0644\u0641\u0636\u0627\u0626\u064a\u0629","images")],
  "query_router:map_action=show_layer","supported","OK","show_layer","lyr_img","")
# --- LANDMARK coverage (planned resolution) ---
A("\u0643\u064a\u0641 \u0627\u0644\u0632\u062d\u0645\u0629 \u062d\u0648\u0627\u0644\u064a\u0646 \u0627\u0644\u062c\u0627\u0645\u0639\u0629 \u0627\u0644\u0623\u0631\u062f\u0646\u064a\u0629\u061f",
  "jordanian","arabic","traffic_transportation","get_traffic_status",
  [("landmark","\u0627\u0644\u062c\u0627\u0645\u0639\u0629 \u0627\u0644\u0623\u0631\u062f\u0646\u064a\u0629","university_of_jordan"),("traffic_indicator","\u0627\u0644\u0632\u062d\u0645\u0629","congestion")],
  "planned:traffic.status","planned","NOT_IMPLEMENTED","none","lm_traffic","")
A("\u0641\u064a \u0632\u062d\u0645\u0629 \u0639\u0646\u062f \u0633\u064a\u062a\u064a \u0645\u0648\u0644 \u0647\u0644\u0642\u061f",
  "palestinian","arabic","traffic_transportation","get_traffic_status",
  [("landmark","\u0633\u064a\u062a\u064a \u0645\u0648\u0644","city_mall"),("time_reference","\u0647\u0644\u0642","now")],
  "planned:traffic.status","planned","NOT_IMPLEMENTED","none","lm_traffic","")
A("\u0648\u0631\u062c\u064a\u0646\u064a \u0635\u0648\u0631\u0629 \u0627\u0644\u0645\u0646\u0637\u0642\u0629 \u062d\u0648\u0644 \u0627\u0644\u0645\u062f\u0631\u062c \u0627\u0644\u0631\u0648\u0645\u0627\u0646\u064a",
  "jordanian","arabic","image_captioning_visual","analyze_uploaded_image",
  [("landmark","\u0627\u0644\u0645\u062f\u0631\u062c \u0627\u0644\u0631\u0648\u0645\u0627\u0646\u064a","roman_theater"),("image_reference","\u0635\u0648\u0631\u0629","area_image")],
  "planned:vision.caption","planned","NOT_IMPLEMENTED","none","lm_img","")
A("\u0634\u0648 \u0627\u0644\u0634\u0643\u0627\u0648\u064a \u062d\u0648\u0627\u0644\u064a\u0646 \u0627\u0644\u062f\u0648\u0627\u0631 \u0627\u0644\u0633\u0627\u0628\u0639\u061f",
  "shared_levantine","arabic","citizen_complaints","get_complaints_by_location",
  [("landmark","\u0627\u0644\u062f\u0648\u0627\u0631 \u0627\u0644\u0633\u0627\u0628\u0639","seventh_circle")],
  "planned:complaints.by_location","planned","NOT_IMPLEMENTED","none","lm_cmpl","")
# --- SCENARIO_ID + PERCENTAGE_POINT_CHANGE (G1/G2 canopy; PLANNED, no fabricated result) ---
A("\u0634\u063a\u0651\u0644\u064a \u0633\u064a\u0646\u0627\u0631\u064a\u0648 G1 \u0644\u0632\u064a\u0627\u062f\u0629 \u0627\u0644\u063a\u0637\u0627\u0621 \u0627\u0644\u0634\u062c\u0631\u064a 3 \u0646\u0642\u0627\u0637 \u0644\u0644\u062e\u0644\u064a\u0629 71198",
  "jordanian","arabic","heat_mitigation_scenarios","run_vegetation_scenario",
  [("scenario_id","G1","G1"),("intervention_type","\u0627\u0644\u063a\u0637\u0627\u0621 \u0627\u0644\u0634\u062c\u0631\u064a","vegetation"),
   ("percentage_point_change","3 \u0646\u0642\u0627\u0637","+3pp"),("cell_id","71198",71198)],
  "planned:mitigation.run_scenario","planned","NOT_IMPLEMENTED","none","scn_g1",
  "(\u0645\u064f\u062e\u0637\u0637) \u0633\u064a\u0646\u0627\u0631\u064a\u0648 G1 (\u063a\u0637\u0627\u0621 \u0634\u062c\u0631\u064a +3 \u0646\u0642\u0627\u0637) \u063a\u064a\u0631 \u0645\u0646\u0641\u0651\u0630 \u0628\u0639\u062f\u061b \u0644\u0627 \u062a\u0648\u062c\u062f \u0646\u062a\u064a\u062c\u0629 \u062d\u0631\u0627\u0631\u0629 \u0645\u062d\u0633\u0648\u0628\u0629.")
A("\u0627\u0630\u0627 \u0637\u0628\u0651\u0642\u0646\u0627 \u0633\u064a\u0646\u0627\u0631\u064a\u0648 G2 \u0628\u0632\u064a\u0627\u062f\u0629 \u0627\u0644\u063a\u0637\u0627\u0621 \u0627\u0644\u0634\u062c\u0631\u064a 6 \u0646\u0642\u0627\u0637 \u0634\u0648 \u0628\u0635\u064a\u0631\u061f",
  "shared_levantine","arabic","heat_mitigation_scenarios","run_vegetation_scenario",
  [("scenario_id","G2","G2"),("intervention_type","\u0627\u0644\u063a\u0637\u0627\u0621 \u0627\u0644\u0634\u062c\u0631\u064a","vegetation"),
   ("percentage_point_change","6 \u0646\u0642\u0627\u0637","+6pp")],
  "planned:mitigation.run_scenario","planned","NOT_IMPLEMENTED","none","scn_g2",
  "(\u0645\u064f\u062e\u0637\u0637) \u0633\u064a\u0646\u0627\u0631\u064a\u0648 G2 (\u063a\u0637\u0627\u0621 \u0634\u062c\u0631\u064a +6 \u0646\u0642\u0627\u0637) \u063a\u064a\u0631 \u0645\u0646\u0641\u0651\u0630 \u0628\u0639\u062f.")
A("\u0642\u0627\u0631\u0646\u0644\u064a \u0628\u064a\u0646 G1 \u0648 G2 \u0644\u0644\u062e\u0644\u064a\u0629 10432",
  "shared_levantine","arabic","heat_mitigation_scenarios","compare_scenarios",
  [("scenario_id","G1","G1"),("scenario_id","G2","G2"),("cell_id","10432",10432)],
  "planned:mitigation.compare_scenarios","planned","NOT_IMPLEMENTED","none","scn_cmp",
  "(\u0645\u064f\u062e\u0637\u0637) \u0645\u0642\u0627\u0631\u0646\u0629 G1 \u0645\u0642\u0627\u0628\u0644 G2 \u063a\u064a\u0631 \u0645\u062a\u0627\u062d\u0629 \u0628\u0639\u062f.")
A("\u0645\u0627 \u0627\u0644\u0641\u0631\u0642 \u0628\u064a\u0646 \u0633\u064a\u0646\u0627\u0631\u064a\u0648 \u0627\u0644\u063a\u0637\u0627\u0621 \u0627\u0644\u0634\u062c\u0631\u064a 3 \u0646\u0642\u0627\u0637 \u0645\u0626\u0648\u064a\u0629 \u0648 6 \u0646\u0642\u0627\u0637 \u0645\u0626\u0648\u064a\u0629\u061f",
  "msa","arabic","heat_mitigation_scenarios","compare_scenarios",
  [("percentage_point_change","3 \u0646\u0642\u0627\u0637 \u0645\u0626\u0648\u064a\u0629","+3pp"),("percentage_point_change","6 \u0646\u0642\u0627\u0637 \u0645\u0626\u0648\u064a\u0629","+6pp")],
  "planned:mitigation.compare_scenarios","planned","NOT_IMPLEMENTED","none","scn_pp",
  "(\u0645\u064f\u062e\u0637\u0637) \u063a\u064a\u0631 \u0645\u062a\u0627\u062d.")
# --- PERCENTAGE (true percent, not pp) extra ---
A("\u0644\u0648 \u0632\u062f\u0646\u0627 \u0627\u0644\u0645\u0633\u0627\u062d\u0627\u062a \u0627\u0644\u062e\u0636\u0631\u0627\u0621 \u0628\u0646\u0633\u0628\u0629 10% \u0634\u0648 \u0628\u0635\u064a\u0631\u061f",
  "shared_levantine","arabic","heat_mitigation_scenarios","run_vegetation_scenario",
  [("intervention_type","\u0627\u0644\u0645\u0633\u0627\u062d\u0627\u062a \u0627\u0644\u062e\u0636\u0631\u0627\u0621","vegetation"),("percentage_change","10%","10%")],
  "planned:mitigation.run_scenario","planned","NOT_IMPLEMENTED","none","pct10","(\u0645\u064f\u062e\u0637\u0637) \u063a\u064a\u0631 \u0645\u062a\u0627\u062d.")
A("\u0632\u064a\u0627\u062f\u0629 \u0627\u0644\u062a\u0634\u062c\u064a\u0631 25% \u0645\u0645\u0643\u0646\u061f",
  "palestinian","arabic","heat_mitigation_scenarios","run_vegetation_scenario",
  [("intervention_type","\u0627\u0644\u062a\u0634\u062c\u064a\u0631","vegetation"),("percentage_change","25%","25%")],
  "planned:mitigation.run_scenario","planned","NOT_IMPLEMENTED","none","pct25","(\u0645\u064f\u062e\u0637\u0637) \u063a\u064a\u0631 \u0645\u062a\u0627\u062d.")
# --- more Palestinian / supported examples (dialect balance) ---
A("\u0627\u062f\u064a\u0634 \u0633\u062e\u0648\u0646\u0629 \u0627\u0644\u062e\u0644\u064a\u0629 33871\u061f","palestinian","arabic","urban_heat_lst","get_cell_temperature",
  [("cell_id","33871",33871)],"heat_retrieval.get_lst_by_cell","supported","OK","focus_cell","pq_cell",
  "\u062d\u0631\u0627\u0631\u0629 \u0633\u0637\u062d \u0627\u0644\u062e\u0644\u064a\u0629 {cell_id} \u062d\u0648\u0627\u0644\u064a {observed_lst_c}\u00b0\u0645.")
A("\u0627\u062f\u064a\u0634 \u0645\u0624\u0634\u0631 \u0627\u0644\u0623\u0648\u0644\u0648\u064a\u0629 \u0644\u0644\u062e\u0644\u064a\u0629 94235\u061f","palestinian","arabic","heat_priority_index","get_cell_hpi",
  [("cell_id","94235",94235)],"heat_retrieval.get_hpi_by_cell","supported","OK","focus_cell","pq_hpi",
  "\u0645\u0624\u0634\u0631 \u0627\u0644\u0623\u0648\u0644\u0648\u064a\u0629 \u0644\u0644\u062e\u0644\u064a\u0629 {cell_id} \u0647\u0648 {hpi_corrected} \u0645\u0646 100.")
A("\u0639\u0637\u064a\u0646\u064a \u0623\u0639\u0644\u0649 7 \u062e\u0644\u0627\u064a\u0627 \u062d\u0631\u0627\u0631\u0629","palestinian","arabic","urban_heat_lst","rank_hottest_cells",
  [("count","7",7)],"heat_retrieval.top_lst_cells","supported","OK","show_cells","pq_rank",
  "\u0623\u0639\u0644\u0649 {n} \u062e\u0644\u0627\u064a\u0627 \u062d\u0631\u0627\u0631\u0629.")

# ---------------------------------------------------------------- materialize additions into row dicts
def locate_entities(q, ents):
    """left-to-right cursor locate so repeated surfaces map in order; whole-token snap later."""
    out = []; cursor = 0
    for (etype, surface, value) in ents:
        if surface == "":
            out.append({"type": etype, "text": "", "value": value, "start": -1, "end": -1, "implicit": True}); continue
        idx = q.find(surface, cursor)
        if idx < 0:
            idx = q.find(surface)  # fallback anywhere
        if idx < 0:
            out.append({"type": etype, "text": surface, "value": value, "start": -1, "end": -1, "implicit": True}); continue
        out.append({"type": etype, "text": surface, "value": value, "start": idx, "end": idx + len(surface), "implicit": False})
        cursor = idx + len(surface)
    return out

def args_from_entities(ents, intent):
    """derive a plausible argument dict from located entities (never fabricates results)."""
    cells = [e["value"] for e in ents if e["type"] == "cell_id"]
    args = {}
    if intent == "compare_locations" and len(cells) >= 2:
        args["cell_ids"] = cells
    elif cells:
        args["cell_id"] = cells[0]
    for e in ents:
        if e["type"] == "count": args["n"] = e["value"]
        elif e["type"] == "area": args["area_name"] = e["value"]
        elif e["type"] == "neighborhood": args.setdefault("area_name", e["value"])
        elif e["type"] == "scenario_id": args.setdefault("scenario_ids", []).append(e["value"])
        elif e["type"] == "intervention_type": args.setdefault("intervention_type", e["value"])
        elif e["type"] in ("percentage_point_change", "percentage_change"):
            args["magnitude"] = e["value"]
        elif e["type"] == "map_layer": args["layer"] = e["value"]
    return args

add_rows = []
for i, a in enumerate(ADD, 1):
    q = a["user_query"]
    ents = locate_entities(q, a["_ents"])
    r = {"record_id": f"URB-R{i:03d}", "user_query": q, "dialect_label": a["dialect_label"],
         "dialect_label_confidence": "0.6", "script": a["script"],
         "writing_style": "formal" if a["dialect_label"] == "msa" else "colloquial",
         "domain": a["domain"], "intent_primary": a["intent_primary"],
         "secondary_intent": a.get("secondary_intent", ""), "entities": ents,
         "conversation_id": a.get("conversation_id", ""), "turn_index": a.get("turn_index", ""),
         "context_required": bool(a.get("conversation_id")), "backend_action": a["backend_action"],
         "backend_capability": a["backend_capability"], "runtime_status": a["runtime_status"],
         "expected_tool_arguments": args_from_entities(ents, a["intent_primary"]),
         "expected_response_template": a["expected_response_template"],
         "visualization_action": a["visualization_action"], "requires_clarification": a.get("requires_clarification", False),
         "template_id": a["template_id"], "source_type": "synthetic_illustrative"}
    add_rows.append(r)

# normalize existing rows' entities to include implicit flag + ensure template_id
for r in rows:
    r.setdefault("template_id", "")
    norm = []
    for e in r.get("entities", []):
        e2 = dict(e)
        e2["implicit"] = (e.get("start", -1) is None or e.get("start", -1) < 0 or e.get("text", "") == "")
        norm.append(e2)
    r["entities"] = norm

ALL = rows + add_rows

print("after dedup:", len(rows), "| collapsed:", collapsed, "| additions:", len(add_rows), "| total:", len(ALL))

# ---------------------------------------------------------------- 5) re-derive tokens/BIO/offsets (whole-token policy)
def build_ner(r):
    q = r["user_query"]
    toks = tokenize(q)
    tags = ["O"] * len(toks)
    char_off = []; implicit = []
    # explicit entities with a locatable surface
    for e in r["entities"]:
        if e.get("implicit") or e.get("start", -1) is None or e.get("start", -1) < 0 or e.get("text", "") == "":
            implicit.append({"type": e["type"], "value": e.get("value"),
                             "ner_label": ner_label(e["type"], e.get("text", "")), "reason": "no_surface_span"})
            continue
        s, en = e["start"], e["end"]
        hit = [(idx, ts, te) for idx, (_, ts, te) in enumerate(toks) if ts < en and te > s]
        if not hit:
            implicit.append({"type": e["type"], "value": e.get("value"),
                             "ner_label": ner_label(e["type"], e.get("text", "")), "reason": "no_token_overlap"})
            continue
        lab = ner_label(e["type"], e.get("text", ""))
        a2 = min(h[1] for h in hit); b2 = max(h[2] for h in hit)  # snap to token boundaries
        for k, (idx, ts, te) in enumerate(hit):
            tags[idx] = ("B-" if k == 0 else "I-") + lab
        char_off.append({"type": e["type"], "ner_label": lab, "text": q[a2:b2],
                         "value": e.get("value"), "start": a2, "end": b2})
    return toks, tags, char_off, implicit

offset_bad = 0; bio_invalid = 0; recon_bad = 0; lone_mark = 0
bio_records = []; conll = []
for r in ALL:
    toks, tags, char_off, implicit = build_ner(r)
    q = r["user_query"]
    if not assert_no_lone_marks(toks): lone_mark += 1
    # verify offset==surface
    for e in char_off:
        if q[e["start"]:e["end"]] != e["text"]: offset_bad += 1
    # IOB2 validity
    prev = "O"
    for tg in tags:
        if tg.startswith("I-") and (prev == "O" or prev.split("-", 1)[1] != tg.split("-", 1)[1]):
            bio_invalid += 1
        prev = tg
    r["_tokens"] = toks; r["_tags"] = tags; r["_char_off"] = char_off; r["_implicit"] = implicit
    bio_records.append({"record_id": r["record_id"], "text": q,
                        "tokens": [t for t, _, _ in toks], "token_spans": [[ts, te] for _, ts, te in toks],
                        "bio_tags": tags, "entities": char_off, "implicit_slots": implicit,
                        "domain": r.get("domain", ""), "intent": r["intent_primary"]})
    for (tok, _, _), tg in zip(toks, tags):
        conll.append(f"{tok}\t{tg}")
    conll.append("")

# independent BIO->char reconstruction cross-check
def recon(b):
    toks, tags, sp = b["tokens"], b["bio_tags"], b["token_spans"]
    out = []; i = 0
    while i < len(tags):
        if tags[i].startswith("B-"):
            typ = tags[i][2:]; a = sp[i][0]; e = sp[i][1]; j = i + 1
            while j < len(tags) and tags[j] == f"I-{typ}": e = sp[j][1]; j += 1
            out.append((typ, a, e)); i = j
        else: i += 1
    return out
for b in bio_records:
    rec = sorted(recon(b))
    st = sorted((e["ner_label"], e["start"], e["end"]) for e in b["entities"])
    if rec != st: recon_bad += 1

# ---------------------------------------------------------------- 6) paraphrase + leakage groups (union-find)
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb: parent[rb] = ra
for r in ALL: find(r["record_id"])
# Connected leakage components over FOUR precise relations (audit item 1):
#  (a) exact normalized-text equality
#  (b) same conversation id (never split a conversation)
#  (c) same generation template id (explicit)
#  (d) "differ only in cell IDs / numeric arguments" = identical digit-masked
#      normalized text under the same intent (captures shared templates too)
DIGmask = re.compile(r"\d+")
def masked(r):
    return (r["intent_primary"], DIGmask.sub("<NUM>", normalize_text(r["user_query"])))
by_norm = collections.defaultdict(list)
by_conv = collections.defaultdict(list)
by_tmpl = collections.defaultdict(list)
by_numvar = collections.defaultdict(list)
for r in ALL:
    rid = r["record_id"]
    by_norm[normalize_text(r["user_query"])].append(rid)
    if r.get("conversation_id"): by_conv[r["conversation_id"]].append(rid)
    if r.get("template_id"): by_tmpl[r["template_id"]].append(rid)
    by_numvar[masked(r)].append(rid)
for grp in list(by_norm.values()) + list(by_conv.values()) + list(by_tmpl.values()) + list(by_numvar.values()):
    for x in grp[1:]: union(grp[0], x)
# assign leakage group ids
leak_id = {};
for r in ALL:
    root = find(r["record_id"])
    if root not in leak_id: leak_id[root] = "LG-%04d" % (len(leak_id) + 1)
    r["leakage_group_id"] = leak_id[root]
# semantic paraphrase group: intent + sorted (type,value) + conversation
pgid = {}
for r in ALL:
    sig = tuple(sorted((e["type"], str(e.get("value"))) for e in r["entities"] if not e.get("implicit")))
    key = (r["intent_primary"], sig, r.get("conversation_id", ""))
    if key not in pgid: pgid[key] = "PG-%04d" % (len(pgid) + 1)
    r["paraphrase_group_id"] = pgid[key]

# ---------------------------------------------------------------- 7) write exports
COLS = ["record_id","user_query","normalized_text","dialect_label","dialect_label_confidence",
        "writing_style","script","domain","intent_primary","secondary_intent","tokens","bio_tags",
        "entities","character_offsets","implicit_slots","conversation_id","turn_index","context_required",
        "backend_action","backend_capability","runtime_status",
        "research_model_status","assistant_integration_status","assistant_runtime_capability",
        "requires_clarification",
        "expected_tool_arguments","expected_response_template","response_dialect","visualization_action",
        "paraphrase_group_id","leakage_group_id","template_id","source_type","annotation_status",
        "reviewer_1","reviewer_2","adjudication_status","reviewer_notes"]

def finalize(r):
    r["normalized_text"] = normalize_text(r["user_query"])
    r["tokens"] = [t for t, _, _ in r["_tokens"]]
    r["bio_tags"] = r["_tags"]
    r["character_offsets"] = r["_char_off"]
    r["implicit_slots"] = r["_implicit"]
    rms, ais, arc = capability_status(r["intent_primary"])
    r["research_model_status"] = rms
    r["assistant_integration_status"] = ais
    r["assistant_runtime_capability"] = arc
    r["response_dialect"] = r["dialect_label"] if r["dialect_label"] in ("jordanian", "palestinian") else "shared_levantine"
    r.setdefault("dialect_label_confidence", "0.6")
    r.setdefault("expected_tool_arguments", {})
    r.setdefault("expected_response_template", "")
    r.setdefault("visualization_action", r.get("visualization_action", "none") or "none")
    r.setdefault("template_id", "")
    r["source_type"] = "synthetic_illustrative"
    r["annotation_status"] = "unverified"
    r["adjudication_status"] = "pending"
    r.setdefault("reviewer_1", ""); r.setdefault("reviewer_2", ""); r.setdefault("reviewer_notes", "")
    r.setdefault("requires_clarification", False)
    r.setdefault("secondary_intent", r.get("intent_secondary", "") or "")
    r.setdefault("turn_index", ""); r.setdefault("conversation_id", "")
    r.setdefault("context_required", bool(r.get("conversation_id")))
    return r

for r in ALL: finalize(r)

# CSV
with open(os.path.join(OUT, "Revised_Urban_Pilot_Dataset.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore"); w.writeheader()
    for r in ALL:
        row = dict(r)
        for k in ("tokens","bio_tags","entities","character_offsets","implicit_slots","expected_tool_arguments"):
            row[k] = json.dumps(r[k], ensure_ascii=False)
        w.writerow(row)
# JSONL
with open(os.path.join(OUT, "Revised_Urban_Pilot_Dataset.jsonl"), "w", encoding="utf-8") as f:
    for r in ALL:
        f.write(json.dumps({k: r[k] for k in COLS}, ensure_ascii=False) + "\n")
# BIO jsonl + CoNLL
with open(os.path.join(OUT, "Revised_Urban_NER_BIO.jsonl"), "w", encoding="utf-8") as f:
    for b in bio_records: f.write(json.dumps(b, ensure_ascii=False) + "\n")
with open(os.path.join(OUT, "Revised_Urban_NER_CoNLL.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(conll).rstrip("\n") + "\n")

# ---------------------------------------------------------------- 8) coverage report
ner_count = collections.Counter()
for b in bio_records:
    for e in b["entities"]: ner_count[e["ner_label"]] += 1
intent_fams = collections.defaultdict(set); intent_q = collections.defaultdict(set); intent_n = collections.Counter()
for r in ALL:
    intent_n[r["intent_primary"]] += 1
    intent_q[r["intent_primary"]].add(r["user_query"])
    intent_fams[r["intent_primary"]].add(r["leakage_group_id"])
with open(os.path.join(OUT, "Dataset_Coverage_Report.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["section", "key", "records", "distinct_queries", "independent_leakage_families"])
    for it in sorted(intent_n):
        w.writerow(["intent", it, intent_n[it], len(intent_q[it]), len(intent_fams[it])])
    w.writerow([])
    w.writerow(["entity_ner_label", "count", "", "", ""])
    for t in NER_TYPES:
        w.writerow(["entity", t, ner_count.get(t, 0), "", ""])

print("offset_bad:", offset_bad, "| bio_invalid:", bio_invalid, "| recon_bad:", recon_bad, "| lone_mark:", lone_mark)
print("leakage groups:", len(leak_id), "| paraphrase groups:", len(pgid))
print("entity coverage:", {t: ner_count.get(t, 0) for t in NER_TYPES})
absent = [t for t in NER_TYPES if ner_count.get(t, 0) == 0]
print("absent entity types:", absent)
print("DONE")
