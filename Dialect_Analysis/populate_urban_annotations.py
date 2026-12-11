import os, glob, json
import pandas as pd

matches = glob.glob("**/Urban_Annotation_Template.csv", recursive=True)
assert len(matches) > 0, "❌ لم يتم العثور على Urban_Annotation_Template.csv!"
template_path = matches[0]
print(f"📂 سيتم تعبئة الملف: {template_path}")

template_df = pd.read_csv(template_path, encoding="utf-8-sig")
expected_cols = template_df.columns.tolist()

def make_entity(query, ent_type, text_span, value):
    start = query.find(text_span)
    assert start != -1, f"❌ النص '{text_span}' غير موجود داخل الاستعلام: '{query}'"
    return {
        "type": ent_type,
        "text": text_span,
        "value": value,
        "start": start,
        "end": start + len(text_span)
    }

raw_samples = [
    ("URB-0029", "في حفرة كبيرة بوسط شارع الجامعة مقابل البوابة الرئيسية عم تكسر السيارات", "jordanian", 0.85,
     "citizen_complaints", "report_road_defect", [("street", "شارع الجامعة", "شارع الجامعة"), ("defect_type", "حفرة", "pothole")],
     "planned:complaints.create", {"area": "شارع الجامعة", "category": "شوارع وتعبيد وزفتة"},
     "(مُخطَّط) تم تسجيل بلاغ الحفرة في {area} ضمن فئة {category}.", "none", "planned", False, "Ammani field complaint"),

    ("URB-0030", "المناهل بوسط البلد طافت من المطر والشارع كله غرقان مي", "jordanian", 0.85,
     "citizen_complaints", "report_drainage_issue", [("neighborhood", "وسط البلد", "وسط البلد"), ("defect_type", "المناهل", "drainage")],
     "planned:complaints.create", {"area": "وسط البلد", "category": "مناهل وشبكات تصريف"},
     "(مُخطَّط) تم تصنيف البلاغ كحالة طارئة (Tier 1) ضمن {category} في {area}.", "none", "planned", False, "Flooding emergency report"),

    ("URB-0031", "الإنارة طافية على طول طريق المطار من امبارح بالليل والوضع خطير", "jordanian", 0.80,
     "citizen_complaints", "report_lighting_issue", [("street", "طريق المطار", "طريق المطار"), ("time_reference", "امبارح بالليل", "last_night")],
     "planned:complaints.create", {"area": "طريق المطار", "category": "خدمات بلدية وبنية تحتية"},
     "(مُخطَّط) تم توجيه بلاغ إنارة الشوارع في {area} للجهة المختصة.", "none", "planned", False, "Airport highway lighting"),

    ("URB-0032", "قديش عدد شكاوى الحفريات اللي تسجلت بالجبيهة؟", "jordanian", 0.85,
     "citizen_complaints", "get_complaints_by_location", [("complaint_category", "الحفريات", "excavations"), ("neighborhood", "الجبيهة", "الجبيهة")],
     "planned:complaints.by_location", {"area": "الجبيهة", "category": "حفريات وبنية تحتية"},
     "(مُخطَّط) استرجاع عدد بلاغات {category} في {area} قيد الربط.", "none", "planned", False, "Irbidi/Ammani query marker قديش"),

    ("URB-0033", "الزفتة هابطة بشارع الاستقلال وصار في مطب مفاجئ بيسوي حوادث", "jordanian", 0.80,
     "citizen_complaints", "classify_complaint_category", [("street", "شارع الاستقلال", "شارع الاستقلال"), ("defect_type", "الزفتة هابطة", "asphalt_subsidence")],
     "planned:complaints.classify", {"text": "<full_text>"},
     "(مُخطَّط) التصنيف المقترح: شوارع وتعبيد وزفتة (أولوية عالية).", "none", "planned", False, "Asphalt subsidence"),

    ("URB-0034", "شو وضع الشكاوى المفتوحة بمرج الحمام اللي لسه ما انحلت؟", "shared_levantine", 0.65,
     "citizen_complaints", "get_unresolved_complaints", [("neighborhood", "مرج الحمام", "مرج الحمام")],
     "planned:complaints.status", {"area": "مرج الحمام", "status": "open"},
     "(مُخطَّط) تتبع حالة معالجة الشكاوى في {area} غير مفعّل بعد.", "none", "planned", False, "Resolution lifecycle tracking"),

    ("URB-0035", "في حفرية لشركة الكهربا بطبربور تركوها مفتوحة بدون إشارات تحذيرية", "jordanian", 0.85,
     "citizen_complaints", "report_road_defect", [("neighborhood", "طبربور", "طبربور"), ("defect_type", "حفرية", "utility_trench")],
     "planned:complaints.create", {"area": "طبربور", "category": "حفريات وبنية تحتية"},
     "(مُخطَّط) تم تسجيل شكوى الحفرية غير المعبدة في {area} بأولوية عالية.", "none", "planned", False, "Unpaved utility trench"),

    ("URB-0036", "اديش نسبة الشكاوى اللي انحلت بأمانة عمّان هالسنة؟", "palestinian", 0.80,
     "citizen_complaints", "get_resolution_statistics", [("area", "أمانة عمّان", "GAM"), ("time_reference", "هالسنة", "this_year")],
     "planned:complaints.stats", {"area_name": "GAM", "period": "this_year"},
     "(مُخطَّط) إحصائيات نسب الإغلاق والحلول غير متاحة بعد في الواجهة.", "none", "planned", False, "اديش = Palestinian marker"),

    ("URB-0037", "بدي أبلغ عن منهل مكسور جنب إشارات الجاردنز", "shared_levantine", 0.60,
     "citizen_complaints", "report_drainage_issue", [("defect_type", "منهل مكسور", "broken_manhole"), ("street", "الجاردنز", "Gardens St.")],
     "planned:complaints.create", {"area": "الجاردنز", "category": "مناهل وشبكات تصريف"},
     "(مُخطَّط) تم تصنيف البلاغ كخطر سلامة مرورية (Tier 1) في {area}.", "none", "planned", False, "Broken manhole safety hazard"),

    ("URB-0038", "الباص السريع واقف عند صويلح وفي أزمة سير خانقة", "jordanian", 0.85,
     "traffic_transportation", "get_transit_corridor_status", [("transit_system", "الباص السريع", "BRT"), ("neighborhood", "صويلح", "صويلح"), ("traffic_indicator", "أزمة سير", "congestion")],
     "planned:traffic.brt_status", {"corridor": "صويلح", "mode": "BRT"},
     "(مُخطَّط) حالة مسار {mode} في {corridor} غير مربوطة بالبث الحي بعد.", "none", "planned", False, "BRT corridor congestion"),

    ("URB-0039", "في تحويلات مرورية جديدة عند المدينة الرياضية؟", "shared_levantine", 0.60,
     "traffic_transportation", "get_traffic_detours", [("landmark", "المدينة الرياضية", "المدينة الرياضية"), ("traffic_indicator", "تحويلات مرورية", "detours")],
     "planned:traffic.detours", {"location": "المدينة الرياضية"},
     "(مُخطَّط) بيانات التحويلات المرورية اللحظية غير متاحة بعد.", "none", "planned", False, "Traffic detour query"),

    ("URB-0040", "كيف حركة السير بشارع وصفي التل هسا؟", "jordanian", 0.90,
     "traffic_transportation", "get_traffic_status", [("street", "شارع وصفي التل", "شارع وصفي التل"), ("time_reference", "هسا", "now")],
     "planned:traffic.status", {"location": "شارع وصفي التل", "time_reference": "now"},
     "(مُخطَّط) بيانات المرور اللحظية غير متوفرة في هذه النسخة.", "none", "planned", False, "هسا = Jordanian marker"),

    ("URB-0041", "وين أقرب محطة للباص السريع من الجامعة الأردنية؟", "shared_levantine", 0.65,
     "traffic_transportation", "find_transit_station", [("transit_system", "للباص السريع", "BRT"), ("landmark", "الجامعة الأردنية", "University of Jordan")],
     "planned:traffic.nearest_station", {"landmark": "الجامعة الأردنية", "mode": "BRT"},
     "(مُخطَّط) خدمة تحديد محطات النقل العام قيد التطوير.", "none", "planned", False, "BRT station lookup"),

    ("URB-0042", "الطريق مسكّر بنزول عين غزال بسبب حادث أو صيانة؟", "jordanian", 0.80,
     "traffic_transportation", "get_road_closure_status", [("landmark", "نزول عين غزال", "نزول عين غزال")],
     "planned:traffic.closures", {"location": "نزول عين غزال"},
     "(مُخطَّط) تنبيهات إغلاق الطرق غير مفعّلة حالياً.", "none", "planned", False, "Local Ammani landmark"),

    ("URB-0043", "شو أكثر منطقة شوب بعمّان حسب بيانات الستلايت؟", "jordanian", 0.85,
     "urban_heat_lst", "rank_hottest_cells", [("area", "عمّان", "GAM")],
     "heat_retrieval.top_lst_cells", {"n": 5},
     "هاي أعلى {n} خلايا من حيث حرارة سطح الأرض ضمن حدود أمانة عمّان.", "show_cells", "supported", False, "شوب = Levantine heat term"),

    ("URB-0044", "اعرضلي توزيع الـ HPI على الخريطة للمناطق الحرجة", "code_switch", 0.85,
     "gis_map_interaction", "show_layer_on_map", [("map_layer", "HPI", "hpi"), ("priority_tier", "للمناطق الحرجة", "Critical Priority")],
     "query_router.map_action", {"layer": "hpi", "filter_tier": "Critical Priority"},
     "فتحتلك طبقة مؤشر الأولوية الحرارية مع تصفية المناطق الحرجة.", "show_layer", "supported", False, "Code-switch HPI + tier"),

    ("URB-0045", "إيش الفرق بين حرارة السطح LST ومؤشر الأولوية HPI؟", "palestinian", 0.75,
     "heat_priority_index", "explain_hpi", [("temperature_metric", "LST", "lst"), ("heat_priority_indicator", "HPI", "hpi")],
     "none", {},
     "الـ LST هي حرارة السطح المقاسة بالقمر الصناعي، بينما HPI يدمج الحرارة مع الكثافة السكانية ونقص الأشجار والمدارس.", "none", "partial", False, "إيش + code-switch explanation"),

    ("URB-0046", "لو عملنا أسطح عاكسة بالخلايا الحرجة قديش بخف الحمل الحراري؟", "jordanian", 0.75,
     "heat_mitigation_scenarios", "run_cool_roof_scenario", [("intervention_type", "أسطح عاكسة", "cool_roofs"), ("priority_tier", "بالخلايا الحرجة", "Critical Priority")],
     "planned:mitigation.run_scenario", {"intervention_type": "cool_roofs", "target": "Critical Priority"},
     "(مُخطَّط) محاكاة الأسطح العاكسة قيد التطوير.", "show_scenario_delta_planned", "planned", False, "Cool roof policy simulation"),

    ("URB-0047", "في مدارس قريبة من الخلية 15420 بالمنطقة الحارة؟", "shared_levantine", 0.60,
     "heat_priority_index", "get_cell_sensitivity", [("cell_id", "15420", 15420)],
     "heat_retrieval.get_hpi_by_cell", {"cell_id": 15420},
     "بيانات حساسية الخلية {cell_id} تشمل عدد المدارس والمراكز الصحية ضمن نطاقها.", "focus_cell", "supported", False, "Social sensitivity component"),

    ("URB-0048", "بدي أشوف صورة القمر الصناعي للخلية 8810 لو سمحتي", "palestinian", 0.70,
     "image_captioning_visual", "lookup_satellite_image", [("image_reference", "صورة القمر الصناعي", "satellite"), ("cell_id", "8810", 8810)],
     "heat_retrieval.get_image_by_cell", {"cell_id": 8810},
     "تم جلب الصورة الفضائية للخلية {cell_id} بنجاح.", "none", "supported", False, "Polite PS request"),

    ("URB-0049", "ما هو مؤشر الأولوية الحرارية للخلية رقم 41000؟", "msa", 0.90,
     "heat_priority_index", "get_cell_hpi", [("cell_id", "41000", 41000)],
     "heat_retrieval.get_hpi_by_cell", {"cell_id": 41000},
     "مؤشر الأولوية الحرارية للخلية {cell_id} هو {hpi_corrected} من 100.", "focus_cell", "supported", False, "Formal MSA baseline"),

    ("URB-0050", "كم عدد الخلايا الموجودة ضمن الفئة الحرجة بأمانة عمّان؟", "msa", 0.90,
     "heat_priority_index", "count_cells_by_tier", [("priority_tier", "الفئة الحرجة", "Critical Priority"), ("area", "أمانة عمّان", "GAM")],
     "heat_retrieval.tier_summary", {"tier": "Critical Priority", "area": "GAM"},
     "يوجد 1,833 خلية ضمن الفئة الحرجة (بنسبة 4.4% من إجمالي 41,524 خلية).", "none", "supported", False, "Exact HPI summary metric")
]

records = []
for item in raw_samples:
    (rid, query, dialect, conf, domain, intent, ent_specs,
     tool, tool_args, resp_tpl, viz, cap_status, req_clar, notes) = item

    norm_q = query.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    entities = [make_entity(query, etype, espan, eval_) for (etype, espan, eval_) in ent_specs]

    records.append({
        "record_id": rid,
        "user_query": query,
        "dialect_label": dialect,
        "dialect_label_confidence": conf,
        "normalized_query": norm_q,
        "domain": domain,
        "intent": intent,
        "entities": json.dumps(entities, ensure_ascii=False),
        "conversation_id": "",
        "turn_index": "",
        "context_required": False,
        "expected_tool": tool,
        "expected_tool_arguments": json.dumps(tool_args, ensure_ascii=False),
        "expected_response_template": resp_tpl,
        "visualization_action": viz,
        "capability_status": cap_status,
        "requires_clarification": req_clar,
        "source_type": "urban_domain_extension",
        "annotation_status": "verified",
        "reviewer_notes": notes
    })

out_df = pd.DataFrame(records)[expected_cols]

assert len(out_df) == 22, "❌ عدد الصفوف غير متطابق!"
assert out_df["record_id"].is_unique, "❌ يوجد تكرار في record_id!"
assert out_df["user_query"].isna().sum() == 0, "❌ يوجد استعلام فارغ!"
for _, r in out_df.iterrows():
    ents = json.loads(r["entities"])
    for e in ents:
        assert r["user_query"][e["start"]:e["end"]] == e["text"], f"❌ خطأ تطابق في {r['record_id']}"

out_df.to_csv(template_path, index=False, encoding="utf-8-sig")
print("=====================================================")
print(f"✅ تم بنجاح تعبئة وتدقيق {len(out_df)} مثالاً جديداً في:")
print(f"   {template_path}")
print("\n📊 توزيع المجالات الجديدة:")
print(out_df["domain"].value_counts().to_string())
print("\n🗣️ توزيع اللهجات الجديدة:")
print(out_df["dialect_label"].value_counts().to_string())
print("=====================================================")
