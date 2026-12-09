# -*- coding: utf-8 -*-
"""Build Urban_Pilot_Dataset.csv — ~300 PROPOSED pilot queries for HUMAN review.

Every record is SYNTHETIC and UNVERIFIED (source_type=synthetic_illustrative,
annotation_status=unverified, review_status=pending). These illustrate the schema and
dialect coverage; they are NOT authentic human dialect data and must be reviewed by
native speakers before any use. No backend numbers are fabricated (response templates
use {placeholders}); cell ids / counts / real Amman place names are user-side tokens,
not computed results. Memory-lean: pure string ops, no dataset loads.
"""
import os, csv, json, collections

OUT = r"D:\Dialect_Analysis\Phase4\02_pilot_annotation"
FIELDS = ["record_id","conversation_id","turn_index","user_query","dialect_label",
          "dialect_label_confidence","domain","intent_primary","intent_secondary","entities",
          "expected_tool","expected_tool_arguments","capability_status",
          "expected_response_template","visualization_action","context_required",
          "requires_clarification","source_type","annotation_status","review_status","reviewer_notes"]

# ---- intent metadata (tool, response template, viz, capability) — grounded in backend ----
SUP, PAR, PLA = "supported", "partial", "planned"
META = {
 "get_cell_temperature": ("heat_retrieval.get_lst_by_cell",
   "درجة حرارة سطح الأرض للخلية {cell_id} هي {observed_lst_c}°م.", "focus_cell", SUP),
 "rank_hottest_cells": ("heat_retrieval.top_lst_cells",
   "هاي أعلى {n} خلايا حرارة، التفاصيل بالجدول.", "show_cells", SUP),
 "get_area_average_temperature": ("heat_retrieval.lst_by_area",
   "متوسط حرارة أمانة عمّان حوالي {mean_observed_lst_c}°م من {n_cells} خلية.", "show_layer", PAR),
 "get_cell_hpi": ("heat_retrieval.get_hpi_by_cell",
   "مؤشر الأولوية الحرارية للخلية {cell_id} هو {hpi_corrected} من 100 (تصنيف {hpi_tier}).", "focus_cell", SUP),
 "rank_hpi_cells": ("heat_retrieval.hpi_ranking",
   "هاي أعلى {n} خلايا حسب مؤشر الأولوية، التفاصيل بالجدول.", "show_cells", SUP),
 "explain_hpi": ("none",
   "مؤشر HPI تجريبي لترتيب أولويات التدخّل، مش قياس مباشر للمخاطر الصحية.", "none", PAR),
 "run_vegetation_scenario": ("planned:mitigation.run_scenario",
   "(مُخطَّط) نتيجة سيناريو التدخّل غير متاحة بعد — الوحدة قيد التطوير.", "show_scenario_delta_planned", PLA),
 "compare_scenarios": ("planned:mitigation.compare_scenarios",
   "(مُخطَّط) مقارنة السيناريوهات غير متاحة بعد.", "none", PLA),
 "get_complaints_by_location": ("planned:complaints.by_location",
   "(مُخطَّط) بيانات الشكاوى غير متاحة بعد.", "none", PLA),
 "classify_complaint_category": ("planned:complaints.classify",
   "(مُخطَّط) تصنيف الشكاوى غير متاح بعد.", "none", PLA),
 "get_traffic_status": ("planned:traffic.status",
   "(مُخطَّط) بيانات المرور غير متاحة بعد.", "none", PLA),
 "show_layer_on_map": ("query_router.map_action",
   "فتحتلك الطبقة المطلوبة على الخريطة.", "show_layer", SUP),
 "show_locations_on_map": ("query_router.map_action",
   "عرضتلك المواقع على الخريطة.", "show_cells", SUP),
 "lookup_satellite_image": ("heat_retrieval.get_image_by_cell",
   "في صورة فضائية للخلية {cell_id} معروضة تحت.", "none", SUP),
 "analyze_uploaded_image": ("planned:vision.caption",
   "(مُخطَّط) تحليل/وصف الصور غير متاح بعد؛ المتاح جلب صورة فضائية لخلية برقمها.", "none", PLA),
 "follow_up_question": ("none",
   "(مُخطَّط) متابعة السياق غير مفعّلة بعد.", "none", PLA),
 "request_clarification": ("query_router.CLARIFICATION_REQUIRED",
   "ممكن توضّحي أكثر؟", "none", SUP),
 "handle_unavailable_data": ("heat_retrieval.lst_by_area",
   "ما عنا بيانات موثّقة لهاد — المتاح الخلية برقمها أو أمانة عمّان الكبرى.", "none", SUP),
 "out_of_scope": ("query_router.OUT_OF_SCOPE",
   "هاد خارج نطاق النظام (حرارة سطح تاريخية + HPI + صور فضائية لعمّان).", "none", SUP),
}

CELLS = [71198, 94235, 10432, 58210, 33871, 80567, 12045, 66190, 47523, 29004, 51120, 38890, 60345, 77213]
nums = [10, 5, 15, 20, 3, 25]
ivs = [("أشجار","vegetation"),("تشجير","vegetation"),("مساحات خضراء","vegetation"),
       ("أسطح بيضا","cool_roofs"),("أسطح عاكسة","cool_roofs"),("تظليل","shading"),("نوافير","water_features")]
cats = [("نفايات","waste"),("مكب نفايات","waste"),("إنارة","lighting"),("كهربا","lighting"),
        ("مياه","water"),("صرف صحي","sewage"),("حفرة بالشارع","roads"),("ضوضاء","noise")]
streets = ["شارع المدينة المنورة","شارع الجامعة","شارع مكة","شارع الاستقلال",
           "الدوار السابع","شارع وصفي التل","شارع الملك عبدالله"]
times = ["هسا","اليوم","هالشهر","الصيف","بالليل","هالاسبوع"]
records = []
_conv = [0]

def add(dom, q, dl, ip, ents, conf=0.7, isec="", ctx=False, clar=False,
        conv="", turn="", notes="", cap=None, tool=None, tmpl=None, viz=None, args=None):
    tool_, tmpl_, viz_, cap_ = META[ip]
    tool = tool or tool_; tmpl = tmpl if tmpl is not None else tmpl_
    viz = viz or viz_; cap = cap or cap_
    # entities: list of (type, surface, value) -> add char offsets over q
    elist = []
    for typ, surf, val in ents:
        i = q.find(surf)
        elist.append({"type": typ, "text": surf, "value": val, "start": i,
                      "end": (i + len(surf)) if i >= 0 else -1})
    if args is None:  # derive simple args from entities
        args = {}
        for e in elist:
            if e["type"] == "cell_id": args["cell_id"] = e["value"]
            elif e["type"] == "count": args["n"] = e["value"]
            elif e["type"] == "map_layer": args["layer"] = e["value"]
            elif e["type"] == "area": args["area_name"] = e["value"]
    records.append(dict(
        record_id="", conversation_id=conv, turn_index=turn, user_query=q,
        dialect_label=dl, dialect_label_confidence=conf, domain=dom,
        intent_primary=ip, intent_secondary=isec,
        entities=json.dumps(elist, ensure_ascii=False),
        expected_tool=tool, expected_tool_arguments=json.dumps(args, ensure_ascii=False),
        capability_status=cap, expected_response_template=tmpl, visualization_action=viz,
        context_required=ctx, requires_clarification=clar,
        source_type="synthetic_illustrative", annotation_status="unverified",
        review_status="pending", reviewer_notes=notes))

def C(i): return CELLS[i % len(CELLS)]

# =================================================================== urban_heat_lst (50)
D = "urban_heat_lst"
# cell temperature — many natural phrasings across dialects
cell_phr = [
 ("قديش حرارة الخلية {c}؟","jordanian",0.9,""),
 ("كم تطلع حرارة خلية {c}؟","jordanian",0.75,""),
 ("بدي حرارة السطح للخلية {c}","shared_levantine",0.55,""),
 ("الخلية {c} قديش حرارتها؟","jordanian",0.8,""),
 ("اديش سخونة الخلية {c}؟","palestinian",0.8,""),
 ("شو حرارة خلية {c}؟","shared_levantine",0.5,""),
 ("ما درجة حرارة سطح الأرض للخلية {c}؟","msa",0.9,""),
 ("شو الـ LST تبع cell {c}؟","code_switch",0.9,"Arabic+English tokens kept"),
 ("temperature للخلية {c} لو سمحت","code_switch",0.85,""),
 ("2adesh 7araret el khaliyeh {c}?","arabizi",0.7,"Arabizi transliteration; underlying JO"),
 ("قديه حراره الخليه {c}؟","jordanian",0.8,"informal spelling / typos"),
]
i = 0
for c in range(14):
    q, dl, conf, note = cell_phr[i % len(cell_phr)]
    cid = C(c); qq = q.format(c=cid)
    add(D, qq, dl, "get_cell_temperature", [("cell_id", str(cid), cid)], conf=conf, notes=note)
    i += 1
# ranking hottest
rank_phr = [
 ("ورجيني أسخن {n} خلايا بعمّان","jordanian",0.8),
 ("أعلى {n} خلايا حرارة؟","shared_levantine",0.55),
 ("عطيني أعلى {n} خلايا من حيث الحرارة","palestinian",0.6),
 ("ما هي أعلى {n} خلايا حرارة؟","msa",0.9),
 ("top {n} hottest cells لو سمحتي","code_switch",0.85),
 ("رتبيلي أكثر {n} خلايا سخونة","jordanian",0.75),
]
nums = [10,5,15,20,3,25]
for k in range(12):
    q, dl, conf = rank_phr[k % len(rank_phr)]
    n = nums[k % len(nums)]; qq = q.format(n=n)
    sec = "show_locations_on_map" if k % 4 == 0 else ""
    if sec: qq = qq + " وحطّهن ع الخريطة"
    add(D, qq, dl, "rank_hottest_cells", [("count", str(n), n)], conf=conf, isec=sec,
        notes=("primary+secondary (rank then map)" if sec else ""))
# GAM-level average
gam_phr = [
 ("قديش متوسط الحرارة بأمانة عمّان الكبرى؟","jordanian",0.85,"أمانة عمّان الكبرى"),
 ("شو معدل حرارة السطح لأمانة عمان؟","shared_levantine",0.6,"أمانة عمان"),
 ("ما متوسط حرارة سطح الأرض لعمّان الكبرى؟","msa",0.9,"عمّان الكبرى"),
 ("average LST لأمانة عمان؟","code_switch",0.85,"أمانة عمان"),
]
for k in range(6):
    q, dl, conf, area = gam_phr[k % len(gam_phr)]
    add(D, q, dl, "get_area_average_temperature", [("area", area, "GAM")], conf=conf,
        notes="GAM = only verified area")
# mixed extra heat phrasings
extra_heat = [
 ("وين أسخن منطقة بعمّان؟","jordanian",0.7,"rank_hottest_cells",[("count","",1)],"'أسخن منطقة' → top-1 cell (no neighbourhood polygons)"),
 ("الخلية {c} حارة ولا لأ؟","jordanian",0.75,"get_cell_temperature",None,""),
 ("كم كانت حرارة خلية {c} بالصيف؟","shared_levantine",0.55,"get_cell_temperature",None,"time=summer; data is historical summer LST"),
 ("احكيلي عن حرارة الخلية {c}","jordanian",0.7,"get_cell_temperature",None,""),
 ("بدي اعرف حرارة cell رقم {c}","code_switch",0.8,"get_cell_temperature",None,""),
 ("شو أعلى درجة حرارة مسجلة عندكو؟","shared_levantine",0.6,"rank_hottest_cells",[("count","",1)],"highest = top-1"),
 ("اعطيني الخلايا الأعلى حرارة","palestinian",0.6,"rank_hottest_cells",[("count","",10)],"default n=10"),
 ("hottest cell رقم كم؟","code_switch",0.8,"rank_hottest_cells",[("count","",1)],""),
 ("قديش حرارة سطح الخلية {c} بالضبط؟","jordanian",0.8,"get_cell_temperature",None,""),
 ("ممكن حرارة الخلية {c}؟","shared_levantine",0.55,"get_cell_temperature",None,""),
 ("كم درجة الخليه {c}؟ بدي اعرف","jordanian",0.75,"get_cell_temperature",None,"informal"),
 ("اديش بتوصل حرارة أسخن خلية؟","palestinian",0.7,"rank_hottest_cells",[("count","",1)],""),
 ("3atini 7araret cell {c}","arabizi",0.7,"get_cell_temperature",None,"Arabizi transliteration; underlying shared Levantine"),
 ("wein a5an khaliyeh bel 7arara?","arabizi",0.65,"rank_hottest_cells",[("count","",1)],"Arabizi; 'hottest cell' → top-1"),
 ("اديش حرارة الخلية {c} يا ريت","palestinian",0.75,"get_cell_temperature",None,""),
 ("ممكن تعطيني أعلى 20 خلية حرارة؟","msa",0.85,"rank_hottest_cells",[("count","20",20)],""),
 ("شو متوسط الحرارة بأمانة عمان الكبرى؟","palestinian",0.6,"get_area_average_temperature",[("area","أمانة عمان الكبرى","GAM")],"GAM"),
 ("حرارة سطح الخلية {c} لو سمحتي","shared_levantine",0.55,"get_cell_temperature",None,""),
]
for k,(q,dl,conf,ip,ents,note) in enumerate(extra_heat):
    cid=C(k+3); qq=q.format(c=cid)
    if ents is None: ents=[("cell_id",str(cid),cid)]
    add(D, qq, dl, ip, ents, conf=conf, notes=note)

# =================================================================== heat_priority_index (30)
D = "heat_priority_index"
hpi_cell = [
 ("شو الـ HPI تبع الخلية {c}؟","code_switch",0.85),
 ("قديش مؤشر الأولوية للخلية {c}؟","jordanian",0.85),
 ("اديش أولوية الخلية {c} الحرارية؟","palestinian",0.75),
 ("ما قيمة مؤشر الأولوية الحرارية للخلية {c}؟","msa",0.9),
 ("الخلية {c} أولويتها قديش؟","jordanian",0.75),
 ("priority index للخلية {c}؟","code_switch",0.85),
 ("قديش اولويه الخليه {c}؟","jordanian",0.75),
]
for k in range(14):
    q,dl,conf = hpi_cell[k%len(hpi_cell)]; cid=C(k); qq=q.format(c=cid)
    add(D, qq, dl, "get_cell_hpi", [("cell_id",str(cid),cid)], conf=conf,
        notes=("informal" if "اولويه" in q else ""))
hpi_rank = [
 ("أعلى {n} خلايا أولوية حرارية؟","shared_levantine",0.55),
 ("رتبيلي أكثر {n} خلايا حسب HPI","jordanian",0.8),
 ("عطيني أعلى {n} خلايا بالأولوية","palestinian",0.6),
 ("ما أعلى {n} خلايا حسب مؤشر الأولوية؟","msa",0.9),
 ("top {n} HPI cells","code_switch",0.85),
]
for k in range(10):
    q,dl,conf = hpi_rank[k%len(hpi_rank)]; n=nums[k%len(nums)]; qq=q.format(n=n)
    sec = "show_locations_on_map" if k%5==0 else ""
    if sec: qq += " وورجيني إياهن ع الخريطة"
    add(D, qq, dl, "rank_hpi_cells", [("count",str(n),n)], conf=conf, isec=sec)
hpi_explain = [
 ("شو يعني مؤشر الأولوية الحرارية؟","shared_levantine",0.5),
 ("على شو بيعتمد الـ HPI؟","code_switch",0.75),
 ("اشرحيلي يعني ايش HPI","palestinian",0.7),
 ("ليش الخلية تطلع أولوية عالية؟","jordanian",0.75),
 ("وضّح لي معنى مؤشر الأولوية الحرارية","msa",0.9),
 ("HPI بيقيس الحرارة ولا شي ثاني؟","shared_levantine",0.6),
]
for k in range(6):
    q,dl,conf = hpi_explain[k%len(hpi_explain)]
    add(D, q, dl, "explain_hpi", [("heat_priority_indicator","HPI" if "HPI" in q else "مؤشر الأولوية","hpi_value")], conf=conf)

# =================================================================== heat_mitigation_scenarios (40) PLANNED
D = "heat_mitigation_scenarios"
mit_run = [
 ("لو زرعنا {iv} بالخلية {c} قديش بتنزل الحرارة؟","jordanian",0.75),
 ("اذا عملنا {iv} بالمنطقة شو بصير بالحرارة؟","palestinian",0.7),
 ("شو تأثير {iv} على حرارة الخلية {c}؟","shared_levantine",0.6),
 ("ما أثر إضافة {iv} على درجة الحرارة؟","msa",0.9),
 ("run a {iv} scenario للخلية {c}","code_switch",0.85),
 ("لو زدنا {iv} بنسبة ٢٠٪ قديش الفرق؟","jordanian",0.75),
 ("ممكن نجرب سيناريو {iv}؟","shared_levantine",0.6),
 ("بدي اشوف اثر {iv} على المنطقة الحارة","jordanian",0.7),
]
for k in range(26):
    q,dl,conf = mit_run[k%len(mit_run)]; cid=C(k); iv,ivv = ivs[k%len(ivs)]; qq=q.format(iv=iv,c=cid)
    ents=[("intervention_type",iv,ivv)]
    if "{c}" in q or str(cid) in qq:
        pass
    if "الخلية "+str(cid) in qq: ents.append(("cell_id",str(cid),cid))
    if "٢٠٪" in qq: ents.append(("percentage_change","٢٠٪","20%"))
    add(D, qq, dl, "run_vegetation_scenario", ents, conf=conf, notes="PLANNED; no fabricated delta",
        args={"intervention_type":ivv,"target":("cell "+str(cid)) if ("الخلية "+str(cid) in qq) else "<area>"})
mit_cmp = [
 ("شو أحسن، {a} ولا {b}؟","jordanian",0.75),
 ("قارنيلي بين {a} و{b} للتبريد","palestinian",0.7),
 ("أيّهما أفضل لتخفيف الحرارة: {a} أم {b}؟","msa",0.9),
 ("{a} vs {b} أيهن بينفع أكثر؟","code_switch",0.8),
 ("بتنصحيني بـ {a} ولا {b}؟","jordanian",0.7),
]
pairs = [("أشجار","أسطح بيضا"),("تشجير","تظليل"),("مساحات خضراء","نوافير"),
         ("أسطح عاكسة","تشجير"),("تظليل","مساحات خضراء")]
for k in range(14):
    q,dl,conf = mit_cmp[k%len(mit_cmp)]; a,b = pairs[k%len(pairs)]; qq=q.format(a=a,b=b)
    add(D, qq, dl, "compare_scenarios",
        [("intervention_type",a,"iv"),("intervention_type",b,"iv")], conf=conf,
        notes="PLANNED", args={"scenario_ids":["<s1>","<s2>"]})

# =================================================================== citizen_complaints (40) PLANNED
D = "citizen_complaints"
cmp_loc = [
 ("شو الشكاوي اللي إجت من {nb} {t}؟","jordanian",0.75),
 ("في شكاوى مسجلة بمنطقة {nb}؟","shared_levantine",0.6),
 ("اعطيني شكاوى {nb}","palestinian",0.6),
 ("ما الشكاوى المسجلة في {nb} خلال {t}؟","msa",0.9),
 ("complaints من {nb} {t}؟","code_switch",0.8),
]
for k in range(18):
    q,dl,conf = cmp_loc[k%len(cmp_loc)]; nb=["صويلح","خلدا","الجبيهة","ماركا","طبربور","القويسمة"][k%6]; t=times[k%len(times)]
    qq=q.format(nb=nb,t=t)
    ents=[("neighborhood",nb,nb)]
    if t in qq: ents.append(("time_reference",t,t))
    add(D, qq, dl, "get_complaints_by_location", ents, conf=conf, notes="PLANNED",
        args={"area":nb,"time_reference":t})
cmp_rep = [
 ("في {cat} جنب بيتنا وبدنا حل","jordanian",0.75),
 ("الشارع عنا مش منوّر بالليل","palestinian",0.7),
 ("بدي أبلّغ عن {cat}","shared_levantine",0.6),
 ("أريد الإبلاغ عن {cat} في الحي","msa",0.9),
 ("في {cat} من زمان وما حدا تحرّك","jordanian",0.7),
 ("هون {cat} وريحتها بتجنن","jordanian",0.7),
 ("عنا مشكلة {cat} بالمنطقة","shared_levantine",0.6),
]
for k in range(22):
    q,dl,conf = cmp_rep[k%len(cmp_rep)]; cat,catv = cats[k%len(cats)]; qq=q.format(cat=cat)
    ents=[("complaint_category",cat,catv)] if cat in qq else []  # implicit category -> classifier infers it
    add(D, qq, dl, "classify_complaint_category", ents, conf=conf, notes="PLANNED",
        args={"text":"<full_text>"})

# =================================================================== traffic_transportation (30) PLANNED
D = "traffic_transportation"
trf = [
 ("كيف الزحمة ع {st} {t}؟","jordanian",0.75),
 ("في ازمة سير ع {st}؟","palestinian",0.7),
 ("ما حالة الازدحام على {st} {t}؟","msa",0.9),
 ("شو الـ traffic ع {st}؟","code_switch",0.8),
 ("قديش بياخد الطريق ل{st} {t}؟","jordanian",0.7),
 ("الطريق ل{st} سالكة ولا زحمة؟","shared_levantine",0.6),
]
for k in range(30):
    q,dl,conf = trf[k%len(trf)]; st=streets[k%len(streets)]; t=times[k%len(times)]; qq=q.format(st=st,t=t)
    ents=[("street",st,st)]
    for ind in ["ازمة سير","الازدحام","ازدحام","زحمة","traffic"]:
        if ind in qq: ents.append(("traffic_indicator",ind,"congestion")); break
    if t in qq: ents.append(("time_reference",t,t))
    add(D, qq, dl, "get_traffic_status", ents, conf=conf, notes="PLANNED",
        args={"location":st,"time_reference":t})

# =================================================================== gis_map_interaction (30)
D = "gis_map_interaction"
mp_layer = [
 ("ورجيني خريطة {ln}","jordanian",0.7),
 ("افتحيلي خارطة {ln}","palestinian",0.7),
 ("اعرض طبقة {ln} على الخريطة","msa",0.9),
 ("open the {ln} map","code_switch",0.8),
 ("بدي أشوف خريطة {ln}","shared_levantine",0.6),
 ("فيكي تفتحي خريطة {ln}؟","jordanian",0.7),
]
layer_disp = [("الحرارة","lst"),("LST","lst"),("HPI","hpi"),("الأولوية","hpi"),("الصور الفضائية","images"),("الصور","images")]
for k in range(18):
    q,dl,conf = mp_layer[k%len(mp_layer)]; ldisp,lval = layer_disp[k%len(layer_disp)]; qq=q.format(ln=ldisp)
    add(D, qq, dl, "show_layer_on_map", [("map_layer",ldisp,lval)], conf=conf, args={"layer":lval})
mp_show = [
 ("حطّيلي هالخلايا ع الخريطة","jordanian",0.7,True),
 ("ورجيني إياهن ع الخارطة","palestinian",0.7,True),
 ("اعرض هذه الخلايا على الخريطة","msa",0.9,True),
 ("show them on the map","code_switch",0.8,True),
 ("ورجيني الخلية {c} ع الخريطة","jordanian",0.8,False),
 ("زووم ع الخلية {c} بالخريطة","code_switch",0.75,False),
 ("فين تقع الخلية {c} ع الخارطة؟","palestinian",0.75,False),
 ("وريني مكان الخلية {c}","shared_levantine",0.6,False),
 ("حدّديلي الخلية {c} ع الخريطة","jordanian",0.75,False),
 ("locate cell {c} على الخريطة","code_switch",0.8,False),
 ("ورجيني مواقع أعلى الخلايا ع الخريطة","jordanian",0.7,True),
 ("اعرضيلي النتائج ع الخارطة","shared_levantine",0.6,True),
]
for k in range(12):
    q,dl,conf,ctx = mp_show[k%len(mp_show)]; cid=C(k)
    if "{c}" in q:
        qq=q.format(c=cid); ents=[("cell_id",str(cid),cid)]; args={"cell_ids":[cid],"layer":"lst"}
    else:
        qq=q; ents=[]; args={"cell_ids":"<from_prev_result>","layer":"lst"}
    add(D, qq, dl, "show_locations_on_map", ents, conf=conf, ctx=ctx, args=args,
        notes=("needs previous result" if ctx else ""))

# =================================================================== image_captioning_visual (30)
D = "image_captioning_visual"
# satellite lookup by cell (SUPPORTED) ~8
img_lookup = [
 ("في صورة فضائية للخلية {c}؟","jordanian",0.8),
 ("بتطلعيلي صورة ستلايت للخلية {c}؟","palestinian",0.7),
 ("اعرض الصورة الفضائية للخلية {c}","msa",0.9),
 ("satellite image للخلية {c}","code_switch",0.8),
 ("ورجيني صورة الخلية {c}","shared_levantine",0.6),
]
for k in range(8):
    q,dl,conf = img_lookup[k%len(img_lookup)]; cid=C(k); qq=q.format(c=cid)
    # pick the image_reference surface that is actually present in this query
    img_surf = "الصورة" if "الصورة" in qq else ("صورة" if "صورة" in qq else ("image" if "image" in qq else "صورة"))
    add(D, qq, dl, "lookup_satellite_image",
        [("cell_id",str(cid),cid),("image_reference",img_surf,"satellite")], conf=conf)
# visual analysis questions (PLANNED) ~22 across the 8 visual topics
img_q = [
 ("بهالصورة قديش في أشجار وخضرة؟","jordanian",0.75,"tree canopy / greenery"),
 ("شو نسبة المساحات الخضرا بصورة الخلية {c}؟","shared_levantine",0.6,"greenery; planned analysis"),
 ("في هالصورة قديش إسفلت ومناطق مبلّطة؟","jordanian",0.7,"asphalt / paved"),
 ("اديش نسبة الشوارع المعبّدة بالصورة؟","palestinian",0.7,"paved surfaces"),
 ("قديش في مباني وكثافة عمرانية بالصورة؟","jordanian",0.7,"buildings / density"),
 ("ما نسبة المباني في هذه الصورة؟","msa",0.9,"building density"),
 ("في ظل وأشجار بتظلل بهالصورة؟","jordanian",0.7,"shade"),
 ("هل يوجد تظليل كافٍ في الصورة؟","msa",0.85,"shade"),
 ("في حفر أو تلف بالشارع بالصورة؟","jordanian",0.7,"road defects — likely NOT visible at 10m"),
 ("شكل الطريق فيه خراب بالصورة؟","shared_levantine",0.6,"road defects"),
 ("كيف حالة الأرصفة بهالصورة؟","jordanian",0.7,"sidewalk condition — likely NOT visible"),
 ("في رصيف مناسب للمشي بالصورة؟","shared_levantine",0.6,"sidewalk accessibility"),
 ("في تجمّع نفايات بهالصورة؟","jordanian",0.7,"waste accumulation — likely NOT visible"),
 ("بتشوفي زبالة متجمّعة بالصورة؟","palestinian",0.7,"waste"),
 ("في مشاكل تصريف مياه أو برك بالصورة؟","jordanian",0.7,"drainage — likely NOT visible"),
 ("هل تظهر مشكلة تصريف في الصورة؟","msa",0.85,"drainage"),
 ("describe this image لمنطقة حضرية","code_switch",0.8,"general caption; planned"),
 ("وصفيلي شو في بهالصورة اللي رفعتها","palestinian",0.7,"uploaded image analysis"),
 ("حلّلي هالصورة الحضرية","jordanian",0.7,"analysis; planned"),
 ("شو أهم المعالم الظاهرة بالصورة؟","shared_levantine",0.6,"salient objects"),
 ("قارنيلي صورة الخلية {c} من ناحية الخضرة","jordanian",0.7,"greenery compare; planned"),
 ("بهالصورة المنطقة خضرا ولا إسمنتية أكثر؟","jordanian",0.7,"greenery vs built"),
]
for k,(q,dl,conf,note) in enumerate(img_q):
    cid=C(k); qq=q.format(c=cid)
    ents=[("image_reference","الصورة" if "الصورة" in qq else ("صورة" if "صورة" in qq else "image"),"uploaded_or_cell")]
    if "الخلية "+str(cid) in qq: ents.append(("cell_id",str(cid),cid))
    add(D, qq, dl, "analyze_uploaded_image", ents, conf=conf, notes="PLANNED; "+note,
        args={"image_reference":("cell "+str(cid)) if ("الخلية "+str(cid) in qq) else "<uploaded_id>"})

# =================================================================== multi_turn_conversations (30)
D = "multi_turn_conversations"
def conv_id():
    _conv[0]+=1; return f"CONV-{1000+_conv[0]}"
# 10 families x 3 turns
fam = []
# family builder: list of (q, dl, ip, ents, ctx, cap_override, notes)
def family(turns):
    cid_ = conv_id()
    for ti,(q,dl,ip,ents,ctx,note) in enumerate(turns):
        add(D, q, dl, ip, ents, conf=0.7 if ctx else 0.8, ctx=ctx, conv=cid_, turn=ti, notes=note)

c1=C(0); c2=C(1)
family([
 (f"قديش حرارة الخلية {c1}؟","jordanian","get_cell_temperature",[("cell_id",str(c1),c1)],False,"turn1 full query (supported)"),
 ("وهاي الخلية؟ ","shared_levantine","follow_up_question",[],True,"refers to another cell by pointing — needs context"),
 (f"طب و{c2}؟","jordanian","follow_up_question",[("cell_id",str(c2),c2)],True,"elliptical follow-up; resolves to get_cell_temperature"),
])
family([
 ("ورجيني أعلى 5 خلايا حرارة","jordanian","rank_hottest_cells",[("count","5",5)],False,"turn1"),
 ("والأولوية إلهن قديش؟","jordanian","follow_up_question",[],True,"resolves to HPI of the listed cells"),
 ("حطّهن ع الخريطة","jordanian","follow_up_question",[],True,"resolves to show_locations_on_map"),
])
family([
 ("شو الـ HPI للخلية 94235؟","code_switch","get_cell_hpi",[("cell_id","94235",94235)],False,"turn1"),
 ("ليش طلعت عالية؟","jordanian","follow_up_question",[],True,"resolves to explain_hpi for that cell"),
 ("وفي صورة إلها؟","shared_levantine","follow_up_question",[],True,"resolves to lookup_satellite_image"),
])
family([
 ("اديش متوسط حرارة أمانة عمّان؟","palestinian","get_area_average_temperature",[("area","أمانة عمّان","GAM")],False,"turn1"),
 ("وأعلى خلية فيها؟","palestinian","follow_up_question",[],True,"resolves to top-1 hottest cell"),
 ("ورجيهالي ع الخارطة","palestinian","follow_up_question",[],True,"show that cell"),
])
family([
 ("ما أعلى 10 خلايا حسب مؤشر الأولوية؟","msa","rank_hpi_cells",[("count","10",10)],False,"turn1"),
 ("اعرضها على الخريطة","msa","follow_up_question",[],True,"show_locations_on_map"),
 ("وما حرارة الأولى منها؟","msa","follow_up_question",[],True,"temperature of the first listed cell"),
])
family([
 (f"في صورة فضائية للخلية {C(4)}؟","jordanian","lookup_satellite_image",[("cell_id",str(C(4)),C(4)),("image_reference","صورة","satellite")],False,"turn1"),
 ("شو باين فيها؟","jordanian","follow_up_question",[],True,"planned visual analysis of that image"),
 ("وقديش حرارتها؟","jordanian","follow_up_question",[],True,"temperature of same cell"),
])
family([
 ("ورجيني خريطة الحرارة","shared_levantine","show_layer_on_map",[("map_layer","الحرارة","lst")],False,"turn1"),
 ("بدّليها لطبقة الأولوية","jordanian","follow_up_question",[],True,"switch layer to hpi"),
 ("وزووم ع أسخن منطقة","jordanian","follow_up_question",[],True,"focus hottest cell"),
])
family([
 (f"قارنيلي الخلية {C(2)} والخلية {C(3)}","jordanian","get_cell_temperature",[("cell_id",str(C(2)),C(2)),("cell_id",str(C(3)),C(3))],False,"turn1 (two cells)"),
 ("أيّهن أسخن؟","shared_levantine","follow_up_question",[],True,"compare the two"),
 ("والأولوية؟","jordanian","follow_up_question",[],True,"HPI of both"),
])
family([
 ("بدي أعلى 3 خلايا حرارة","shared_levantine","rank_hottest_cells",[("count","3",3)],False,"turn1"),
 ("طيب خليهن 10","jordanian","follow_up_question",[("count","10",10)],True,"revise n to 10"),
 ("تمام، ورجيهن ع الخريطة","jordanian","follow_up_question",[],True,"show on map"),
])
family([
 ("شو حرارة خلية 10432؟","shared_levantine","get_cell_temperature",[("cell_id","10432",10432)],False,"turn1"),
 ("وهي ضمن أمانة عمّان؟","jordanian","follow_up_question",[],True,"membership question; planned context"),
 ("طب ورجيني المتوسط العام","jordanian","follow_up_question",[],True,"resolves to GAM average"),
])

# =================================================================== ambiguous_unsupported (20)
D = "ambiguous_unsupported"
amb = [
 ("قديش حرارة عمّان؟","jordanian",0.8,"request_clarification",[("area","عمّان","ambiguous")],False,True,"city vs municipality vs cell"),
 ("بدي أعرف عن الحرارة","shared_levantine",0.5,"request_clarification",[],False,True,"too vague"),
 ("اعطيني معلومات","palestinian",0.6,"request_clarification",[],False,True,"no topic"),
 ("الخلية؟","jordanian",0.6,"request_clarification",[],False,True,"no cell id"),
 ("قديش حرارة الجو هسا بعمّان؟","jordanian",0.9,"out_of_scope",[("temperature_metric","حرارة الجو","air_weather_out_of_scope"),("time_reference","هسا","now")],False,False,"current weather OOS"),
 ("شو درجة الحرارة بكرا؟","jordanian",0.85,"out_of_scope",[("time_reference","بكرا","future")],False,False,"forecast OOS"),
 ("اديش عدد سكان المنطقة؟","palestinian",0.8,"out_of_scope",[],False,False,"population OOS"),
 ("قديش نسبة الرطوبة اليوم؟","shared_levantine",0.7,"out_of_scope",[("time_reference","اليوم","today")],False,False,"humidity OOS"),
 ("كم مساحة عمّان؟","shared_levantine",0.7,"out_of_scope",[],False,False,"area OOS"),
 ("وين أقرب مطعم؟","jordanian",0.8,"out_of_scope",[],False,False,"off-topic"),
 ("قديش حرارة حي عبدون؟","jordanian",0.85,"handle_unavailable_data",[("neighborhood","عبدون","عبدون"),("temperature_metric","حرارة","lst")],False,False,"no neighbourhood polygon"),
 ("اديش سخونة منطقة خلدا؟","palestinian",0.8,"handle_unavailable_data",[("neighborhood","خلدا","خلدا")],False,False,"unsupported neighbourhood"),
 ("متوسط حرارة الصويفية؟","shared_levantine",0.6,"handle_unavailable_data",[("neighborhood","الصويفية","الصويفية")],False,False,"unsupported neighbourhood"),
 ("قارنيلي بين خلدا وعبدون بالحرارة","jordanian",0.75,"handle_unavailable_data",[("neighborhood","خلدا","خلدا"),("neighborhood","عبدون","عبدون")],False,False,"neighbourhood compare unsupported"),
 ("قديش حرارة الخلية 999999؟","jordanian",0.85,"handle_unavailable_data",[("cell_id","999999",999999)],False,False,"out-of-grid NO_DATA"),
 ("ورجيني HPI للخلية 888888","code_switch",0.8,"handle_unavailable_data",[("cell_id","888888",888888)],False,False,"out-of-grid"),
 ("قديش ارتفاع المنطقة عن سطح البحر؟","shared_levantine",0.7,"out_of_scope",[],False,False,"elevation OOS"),
 ("شو أخبارك؟","jordanian",0.8,"out_of_scope",[],False,False,"chitchat OOS"),
 ("بدي تقرير كامل عن كل شي","shared_levantine",0.5,"request_clarification",[],False,True,"unscoped"),
 ("احكيلي عن المدينة","jordanian",0.6,"request_clarification",[],False,True,"too broad"),
]
for (q,dl,conf,ip,ents,ctx,clar,note) in amb:
    cap = None
    add(D, q, dl, ip, ents, conf=conf, ctx=ctx, clar=clar, notes=note)

# ------------------------------------------------------------------- finalize
for i,r in enumerate(records):
    r["record_id"] = f"URB-{i+1:04d}"

with open(os.path.join(OUT,"Urban_Pilot_Dataset.csv"),"w",newline="",encoding="utf-8-sig") as f:
    w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader()
    for r in records: w.writerow(r)

# validate entity offsets + JSON
bad=0
for r in records:
    for e in json.loads(r["entities"]):
        if e["start"]>=0 and r["user_query"][e["start"]:e["end"]]!=e["text"]:
            bad+=1
    json.loads(r["expected_tool_arguments"])
dom=collections.Counter(r["domain"] for r in records)
dl=collections.Counter(r["dialect_label"] for r in records)
cap=collections.Counter(r["capability_status"] for r in records)
print("total records:", len(records))
print("by domain:", dict(dom))
print("by dialect:", dict(dl))
print("by capability:", dict(cap))
print("with secondary intent:", sum(1 for r in records if r["intent_secondary"]))
print("multi-turn conversations:", len({r["conversation_id"] for r in records if r["conversation_id"]}))
print("entity offset mismatches:", bad)
print("DONE")
