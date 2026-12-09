# -*- coding: utf-8 -*-
"""Emit Revised_Intent_Taxonomy.json, Revised_Entity_Schema.json and revised label
maps FROM the corrected dataset, so docs can never drift from data. Stdlib only."""
import os, json, collections

OUT = r"D:\Dialect_Analysis\Phase4\Phase4_QA_Revision"
rows = [json.loads(l) for l in open(os.path.join(OUT, "Revised_Urban_Pilot_Dataset.jsonl"), encoding="utf-8") if l.strip()]

UPPER = {
 "get_cell_temperature":"GET_CELL_TEMPERATURE","rank_hottest_cells":"RANK_HOTTEST_CELLS",
 "get_area_average_temperature":"GET_AREA_TEMPERATURE","get_cell_hpi":"GET_HEAT_PRIORITY",
 "rank_hpi_cells":"RANK_HPI_CELLS","explain_hpi":"EXPLAIN_HEAT_PRIORITY",
 "run_vegetation_scenario":"RUN_INTERVENTION_SCENARIO","compare_scenarios":"COMPARE_SCENARIOS",
 "compare_locations":"COMPARE_LOCATIONS",
 "get_complaints_by_location":"GET_COMPLAINTS_BY_LOCATION","classify_complaint_category":"CLASSIFY_COMPLAINT",
 "get_traffic_status":"GET_TRAFFIC_INFORMATION","show_layer_on_map":"SELECT_MAP_LAYER",
 "show_locations_on_map":"SHOW_ON_MAP","lookup_satellite_image":"LOOKUP_SATELLITE_IMAGE",
 "analyze_uploaded_image":"ANALYZE_IMAGE","follow_up_question":"FOLLOW_UP_QUESTION",
 "request_clarification":"REQUEST_CLARIFICATION","out_of_scope":"UNSUPPORTED_REQUEST",
}
DOMAIN = {}
AR = {
 "get_cell_temperature":"حرارة خلية محددة","rank_hottest_cells":"ترتيب أعلى الخلايا حرارة",
 "get_area_average_temperature":"متوسط حرارة منطقة","get_cell_hpi":"HPI لخلية محددة",
 "rank_hpi_cells":"ترتيب أعلى الخلايا أولوية","explain_hpi":"شرح مؤشر الأولوية",
 "run_vegetation_scenario":"تشغيل سيناريو تدخّل (مُخطَّط)","compare_scenarios":"مقارنة سيناريوهات (مُخطَّط)",
 "compare_locations":"مقارنة موقعين/خليتين","get_complaints_by_location":"شكاوى حسب الموقع (مُخطَّط)",
 "classify_complaint_category":"تصنيف فئة شكوى (مُخطَّط)","get_traffic_status":"حالة المرور (مُخطَّط)",
 "show_layer_on_map":"عرض طبقة على الخريطة","show_locations_on_map":"عرض مواقع على الخريطة",
 "lookup_satellite_image":"جلب صورة فضائية لخلية","analyze_uploaded_image":"تحليل/وصف صورة (مُخطَّط)",
 "follow_up_question":"سؤال متابعة سياقي (مُخطَّط)","request_clarification":"طلب توضيح",
 "out_of_scope":"خارج النطاق",
}

# aggregate per intent from the actual data
agg = collections.defaultdict(lambda: {"domains":collections.Counter(),"actions":collections.Counter(),
    "caps":collections.Counter(),"runtimes":collections.Counter(),"req_ent":collections.Counter(),
    "research":collections.Counter(),"integ":collections.Counter(),"runtime_cap":collections.Counter(),"n":0})
for r in rows:
    it = r["intent_primary"]; a = agg[it]; a["n"] += 1
    a["domains"][r["domain"]] += 1
    a["actions"][r["backend_action"]] += 1
    a["caps"][r["backend_capability"]] += 1
    a["runtimes"][r["runtime_status"]] += 1
    a["research"][r.get("research_model_status","")] += 1
    a["integ"][r.get("assistant_integration_status","")] += 1
    a["runtime_cap"][r.get("assistant_runtime_capability","")] += 1
    for e in r.get("entities", []):
        a["req_ent"][e["type"]] += 1

intents = sorted(agg)
tax = {
 "schema":"urban_intent_taxonomy","version":"1.1.0-phase4.1",
 "generated":"2026-12-05",
 "grounding":"Derived from the corrected pilot (read-only backend inspection of heat_retrieval.py signatures: get_lst_by_cell, get_hpi_by_cell, get_image_by_cell, top_lst_cells, hpi_ranking(eligible_only), lst_by_area, compare_areas, compare_regions_bbox, verified_admin_areas). Backend NOT modified.",
 "design_note_intent_vs_runtime":"USER INTENT is separated from RUNTIME STATUS and BACKEND CAPABILITY (audit item 4). 'handle_unavailable_data' is NOT an intent: an out-of-grid cell keeps its real intent (e.g. get_cell_hpi) with runtime_status=NO_DATA; an unverified neighbourhood keeps get_area_average_temperature with runtime_status=NOT_SUPPORTED. Only genuinely out-of-domain asks (weather/population) are intent=out_of_scope.",
 "fields_per_intent":["intent","canonical_uppercase_id","label_ar","backend_action(observed)","backend_capability(observed)","runtime_statuses(observed)","required_entities(observed)"],
 "runtime_status_legend":{
   "OK":"backend can answer now","NO_DATA":"valid request, data absent (e.g. cell outside the 41,524-cell grid)",
   "NOT_SUPPORTED":"valid intent, resource not verified (e.g. neighbourhood has no polygon)",
   "PARTIAL_CLIENT_SIDE":"answerable only by composing >1 backend call (e.g. compare two cells = two get_lst_by_cell)",
   "NOT_IMPLEMENTED":"module planned, not built","UNSUPPORTED_INTERVENTION":"intervention outside the model's canopy (G1/G2) design",
   "OUT_OF_SCOPE":"outside this historical-LST system"},
 "capability_legend":{"supported":"executable today","partial":"limited (GAM-only area, client-side compose, static explainer)","planned":"not implemented; never shown as working"},
 "three_axis_capability_legend":{
   "note":"Added 2026-12-05 for the HTTP-API integration phase. Separates research-model provenance from assistant availability; see Capability_Registry.json and Heat_Scenario_API_Contract.md.",
   "research_model_status":{"implemented":"built & validated in the Amman heat-modeling research project (G1/G2 engine, XGBoost LST, HPI, Sentinel-2 retrieval)","not_implemented":"no research artifact exists (complaints/traffic/vision)","not_applicable":"pure dialog control, not a research capability"},
   "assistant_integration_status":{"integrated":"wired into the assistant backend and callable now","pending":"research model exists; HTTP bridge to the heat API not built yet","planned":"roadmap module, no research model and no bridge"},
   "assistant_runtime_capability":{"available":"assistant can answer today","currently_unavailable":"assistant cannot answer yet (pending or planned)"}},
 "intents":[]
}
for it in intents:
    a = agg[it]
    tax["intents"].append({
        "intent":it,"canonical_uppercase_id":UPPER.get(it,it.upper()),"label_ar":AR.get(it,it),
        "domain":a["domains"].most_common(1)[0][0],
        "backend_action":a["actions"].most_common(1)[0][0],
        "backend_capability":a["caps"].most_common(1)[0][0],
        "runtime_statuses_observed":dict(a["runtimes"]),
        "research_model_status":a["research"].most_common(1)[0][0],
        "assistant_integration_status":a["integ"].most_common(1)[0][0],
        "assistant_runtime_capability":a["runtime_cap"].most_common(1)[0][0],
        "required_entities_observed":dict(a["req_ent"]),
        "n_records":a["n"]})
tax["n_intents"]=len(intents)
json.dump(tax, open(os.path.join(OUT,"Revised_Intent_Taxonomy.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=2)

# ---- entity schema + label maps from data ----
NER_TYPES = ["LOCATION","NEIGHBORHOOD","STREET","LANDMARK","CELL_ID","METRIC","TOP_K",
             "SCENARIO_ID","INTERVENTION_TYPE","PERCENTAGE","PERCENTAGE_POINT_CHANGE",
             "COMPLAINT_CATEGORY","TRAFFIC_INDICATOR","TIME_REFERENCE","IMAGE_REFERENCE"]
NE_VS_SLOT = {"LOCATION":"named_entity","NEIGHBORHOOD":"named_entity","STREET":"named_entity",
 "LANDMARK":"named_entity","TIME_REFERENCE":"named_entity","CELL_ID":"slot","METRIC":"slot","TOP_K":"slot",
 "SCENARIO_ID":"slot","INTERVENTION_TYPE":"slot","PERCENTAGE":"slot","PERCENTAGE_POINT_CHANGE":"slot",
 "COMPLAINT_CATEGORY":"slot","TRAFFIC_INDICATOR":"slot","IMAGE_REFERENCE":"slot"}
NER_TYPE = {"cell_id":"CELL_ID","count":"TOP_K","area":"LOCATION","neighborhood":"NEIGHBORHOOD",
 "street":"STREET","landmark":"LANDMARK","intervention_type":"INTERVENTION_TYPE",
 "complaint_category":"COMPLAINT_CATEGORY","traffic_indicator":"TRAFFIC_INDICATOR",
 "time_reference":"TIME_REFERENCE","image_reference":"IMAGE_REFERENCE","map_layer":"METRIC",
 "temperature_metric":"METRIC","heat_priority_indicator":"METRIC","percentage_change":"PERCENTAGE",
 "percentage_point_change":"PERCENTAGE_POINT_CHANGE","scenario_id":"SCENARIO_ID"}
obs = collections.Counter()
for r in rows:
    for e in r["character_offsets"]: obs[e["ner_label"]] += 1
bio_labels = ["O"] + [f"{p}-{t}" for t in NER_TYPES for p in ("B","I")]
schema = {
 "schema":"urban_entity_schema","version":"1.1.0-phase4.1","generated":"2026-12-05",
 "tokenizer":{"type":"unicode_aware_whitespace_punct",
   "regex":"[\\u0621-\\u065F\\u0670-\\u06D3]+ | [\\u0660-\\u0669]+ | [A-Za-z0-9']+ | [^\\s]",
   "note":"Arabic letters AND attached combining marks (tashkeel/shadda U+064B-U+065F, superscript alef U+0670) stay in ONE token. Arabic-Indic digits are a separate token. This fixes the 37 records where diacritics were split."},
 "clitic_policy":{"decision":"WHOLE-TOKEN",
   "rule":"An entity span is the whole orthographic token(s); attached proclitics (ب/ل/ك/و/ف, ال) and enclitics are INCLUDED in the span. The canonical value in entity.value strips them (e.g. token 'بأمانة عمّان الكبرى' -> value 'GAM').",
   "why":"Guarantees BIO<->character-offset consistency by construction on whitespace tokens with NO morphological segmenter dependency. Character offsets are DERIVED from the tagged token boundaries, not from string search, so the 43 audit mismatches cannot recur.",
   "alternative_deferred":"Morphological proclitic segmentation (Farasa/CAMeL) would give linguistically cleaner spans but needs an external segmenter (dependency); deferred and documented, not used."},
 "explicit_vs_implicit":{"explicit":"entity has a surface span -> appears in bio_tags + character_offsets",
   "implicit":"entity is semantically present but has NO surface span -> recorded ONLY in implicit_slots (start=-1), never tagged. Not fabricated.",
   "rule":"Do not invent a span for an implicit entity; separate the two lists."},
 "percentage_vs_point":{"PERCENTAGE":"a percent change of an area/quantity (e.g. +10% greenery)",
   "PERCENTAGE_POINT_CHANGE":"an absolute percentage-POINT change of a fraction (e.g. tree canopy +3pp = G1, +6pp = G2). Distinct label; disambiguated by 'نقاط/نقطة/pp/point'."},
 "ner_types":NER_TYPES,"named_entity_vs_slot":NE_VS_SLOT,"entity_type_to_ner_label":NER_TYPE,
 "observed_counts":dict(sorted(obs.items())),
 "bio_label_to_id":{l:i for i,l in enumerate(bio_labels)},
 "id_to_bio_label":{i:l for i,l in enumerate(bio_labels)},
 "n_labels":len(bio_labels),"scheme":"BIO (IOB2)"}
json.dump(schema, open(os.path.join(OUT,"Revised_Entity_Schema.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=2)

# revised label maps (handy for modelling)
intent_map = {"intent_to_id":{v:i for i,v in enumerate(intents)},"id_to_intent":{i:v for i,v in enumerate(intents)},
 "canonical_uppercase_alias":{v:UPPER.get(v,v.upper()) for v in intents},"n_intents":len(intents)}
json.dump(intent_map, open(os.path.join(OUT,"Revised_Intent_Label_Map.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=2)

# ---- Capability_Registry.json: single source of truth for the three capability axes ----
# Scenario intents map to the heat website's FastAPI (read-only inspection of app.py/engine.py,
# 2026-12-05). Non-scenario intents carry their assistant backend action. No heat model modified.
API_MAP = {
 "run_vegetation_scenario":{"endpoint":"POST /api/scenario","scenario_type":"trees",
   "primary_param":"tree_increase_pp","named_scenarios":{"G1":"+3pp","G2":"+6pp"},
   "note":"Also reachable: type='cool-roofs'/'custom'/'pavement' for non-vegetation canopy increases."},
 "compare_scenarios":{"endpoint":"POST /api/scenario (x2) + POST /api/eligibility",
   "scenario_type":"trees","primary_param":"tree_increase_pp","named_scenarios":{"G1":"+3pp","G2":"+6pp"},
   "note":"Compare = two scenario runs (e.g. G1 then G2) over the SAME selection, differenced client-side; the engine also returns a rule-derived 'suggestions.alternatives' block per run."},
}
reg_intents = []
for it in intents:
    a = agg[it]
    reg_intents.append({
        "intent":it,"canonical_uppercase_id":UPPER.get(it,it.upper()),
        "research_model_status":a["research"].most_common(1)[0][0],
        "assistant_integration_status":a["integ"].most_common(1)[0][0],
        "assistant_runtime_capability":a["runtime_cap"].most_common(1)[0][0],
        "backend_action":a["actions"].most_common(1)[0][0],
        "backend_capability":a["caps"].most_common(1)[0][0],
        "runtime_statuses_observed":dict(a["runtimes"]),
        "maps_to_heat_api":API_MAP.get(it),
        "n_records":a["n"]})
registry = {
 "schema":"urban_capability_registry","version":"1.0.0-phase4.1","generated":"2026-12-05",
 "purpose":"Single source of truth distinguishing (a) what is implemented & validated in the original Amman heat-modeling research project, (b) what is integrated into the Arabic smart-assistant backend today, and (c) what the assistant can answer at runtime now. Generated FROM the revised pilot so it cannot drift from the dataset.",
 "grounding":"Read-only inspection of the heat website FastAPI (C:\\\\Users\\\\Dell\\\\Desktop\\\\Amman-Heat-Website\\\\backend\\\\app.py + engine.py) and the assistant backend (D:\\\\Amman_Urban_Assistant_Web\\\\backend). No heat model, website, assistant or raw data modified.",
 "status_axes":tax["three_axis_capability_legend"],
 "heat_scenario_api":{
   "base_project":"C:\\\\Users\\\\Dell\\\\Desktop\\\\Amman-Heat-Website",
   "service":"backend/app.py (FastAPI, title 'Amman Heat -- Urban Greening & Cool-Roof Scenario API')",
   "integration_architecture":"HTTP (user-chosen) — the assistant will CALL this API; no in-process import of engine.py, no duplication of the model or scenario results.",
   "endpoints":["POST /api/scenario","POST /api/eligibility","POST /api/population","GET /api/policy","GET /api/health"],
   "supported_intervention_types":{
     "trees":{"validation":"implemented_validated","param":"tree_increase_pp","named_scenarios":{"G1":"+3pp","G2":"+6pp"},"suggestions_block":True},
     "cool-roofs":{"validation":"implemented_validated","params":["roof_reflectance_pp","treated_fraction_pct(required)","data_mode","prioritize_hottest_20pct"],"suggestions_block":True},
     "custom":{"validation":"implemented_api_complete_not_on_ui","params":["tree_increase_pp","roof_reflectance_pp","treated_fraction_pct","data_mode","prioritize_hottest_20pct"],"suggestions_block":False,"note":"combines tree + roof in ONE model call"},
     "pavement":{"validation":"experimental_exploratory","params":["pavement_reflectance_pp","treated_fraction_pct(required)","prioritize_hottest_20pct"],"suggestions_block":False,"note":"reflective-pavement layer; exploratory, NOT validated"}},
   "contract_doc":"Heat_Scenario_API_Contract.md"},
 "intents":reg_intents,
 "summary_counts":{
   "research_implemented":sum(1 for x in reg_intents if x["research_model_status"]=="implemented"),
   "assistant_integrated":sum(1 for x in reg_intents if x["assistant_integration_status"]=="integrated"),
   "assistant_pending":sum(1 for x in reg_intents if x["assistant_integration_status"]=="pending"),
   "assistant_planned":sum(1 for x in reg_intents if x["assistant_integration_status"]=="planned"),
   "runtime_available":sum(1 for x in reg_intents if x["assistant_runtime_capability"]=="available"),
   "runtime_currently_unavailable":sum(1 for x in reg_intents if x["assistant_runtime_capability"]=="currently_unavailable")},
}
json.dump(registry, open(os.path.join(OUT,"Capability_Registry.json"),"w",encoding="utf-8"), ensure_ascii=False, indent=2)
print("emitted Capability_Registry.json | registry summary:", registry["summary_counts"])
print("emitted taxonomy/entity-schema/label-map | intents:",len(intents),"| bio labels:",len(bio_labels))
print("runtime split check — out_of_scope kept, handle_unavailable_data removed:", "handle_unavailable_data" not in intents)
