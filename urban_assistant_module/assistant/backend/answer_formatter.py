"""UrbanSense-AI — turn a routed structured result into a NATURAL, user-facing Arabic answer.

Two public functions, kept deliberately separate (Task 1 + Task 2 + Task 6):
  * format_arabic(result)  -> str : the conversational answer a person reads. Direct answer first,
                                    then a short, relevant scientific caveat only when it matters.
  * presentation(result)   -> dict: render hints for the UI (table rows, a map-button spec, an
                                    image cell). The UI uses these to draw REAL widgets instead of
                                    ever printing raw JSON to the user.

Guarantees:
  * NO number is invented here. Every value is read straight from `result["data"]`, which comes
    from the validated heat_retrieval.py. If a value is absent, the text says so — it is never
    filled in.
  * Wording may vary slightly between calls, but the variation is DETERMINISTIC (seeded from the
    cell id / question) and never changes a number, a unit, or a status.
  * Numbers and identifiers are wrapped in Unicode LTR isolates so they render correctly inside
    right-to-left Arabic sentences (Task 5).
"""
import re
import hashlib

from bilingual_template import DOM_AR as _DOM_AR   # Phase 8: shared Arabic land-cover vocabulary

# ---------------------------------------------------------------- glossary / labels
LST_FULL = "حرارة سطح الأرض (LST)"
HPI_FULL = "مؤشر الأولوية الحرارية (HPI)"

# display-only Arabic for the stored categorical HPI tiers; underlying values are never changed
HPI_TIER_AR = {
    "Critical": "حرجة",
    "High": "مرتفعة",
    "Moderate": "متوسطة",
    "Low": "منخفضة",
    "Very_Low": "منخفضة جداً",
    "Population_Data_Unavailable": "بيانات السكان غير متوفرة",
}

def hpi_tier_ar(tier):
    if tier is None:
        return "—"
    return HPI_TIER_AR.get(str(tier), str(tier))

# short, human caveats (used only where relevant, never stacked)
LST_CAVEAT_AR = ("بس انتبه، هاي حرارة سطح الأرض من بيانات صيفية تاريخية (لاندسات 2021–2025)، "
                 "مش درجة حرارة الجو الحالية.")
HPI_CAVEAT_AR = ("مؤشر HPI تجريبي بنستخدمه لترتيب أولويات التدخّل، مش درجة حرارة ولا قياس مباشر "
                 "للمخاطر الصحية.")

# Phase 7: provenance line for the deterministic evidence-grounded caption (no model inference)
CAPTION_PROV_AR = ("المصدر: Dynamic World + مؤشرات طيفية من سنتينل-2 (صيف 2025)، وصف آلي حتمي بدون نموذج "
                   "توليدي — تقدير «فضّي» مبني على الأدلة وغير مُتحقَّق بشرياً.")

def _lst_line_ar(lst):
    """One short Arabic line with the cell's surface temperature, if available."""
    if not lst or lst.get("status") != "OK" or lst.get("observed_lst_c") is None:
        return ""
    return f"حرارة سطح الأرض لهالخلية حوالي {_num(lst['observed_lst_c'])}°م (بيانات صيفية تاريخية)."

def _caption_block_ar(cap):
    """Render a caption_service bundle into a grounded Arabic block (text only; never fabricates)."""
    if not cap:
        return ""
    st = cap.get("status")
    if st == "OK":
        return "\n\n" + ltr_nums(cap["caption_ar"]) + "\n" + CAPTION_PROV_AR
    if st == "SPECTRAL_ONLY":
        return "\n\n" + ltr_nums(cap["caption_ar"])
    if st == "NO_EVIDENCE":
        why = cap.get("reason", "")
        return ("\n\nما في دليل كافٍ لوصف الغطاء الأرضي لهاي الخلية"
                + (f" ({why})" if why else "") + ". بس ممكن أعطيك حرارة الخلية إذا رقمها ضمن الشبكة.")
    if st == "DISABLED":
        return ""
    return ""


def _caption_and_cnn_ar(cap):
    """The evidence caption first, then the CNN estimate as a clearly separate block."""
    return _caption_block_ar(cap) + _cnn_block_ar(cap)

# Phase 8: the CNN prediction is shown SEPARATELY from the evidence, clearly as a model estimate.
CNN_PROV_AR = ("تقدير نموذج CNN (ست حزم طيفية، مدرَّب على إشارات Dynamic World نفسها) — "
               "تقدير نموذج للمقارنة فقط، مش دليل مستقل ولا متحقَّق بشرياً.")


def _cnn_block_ar(cap):
    """Render the Phase-8 CNN block: a model estimate, kept visibly apart from the evidence, and
    never presented as a correction of Dynamic World. Empty string when there is nothing to show."""
    c = (cap or {}).get("cnn")
    if not c or c.get("status") != "OK":
        return ""
    st = c.get("struct") or {}
    dom_ar = _DOM_AR.get(str(st.get("dominant_land_cover")), _DOM_AR["uncertain"])
    vs = c.get("vs_evidence")
    if vs is None:
        # no Dynamic World for this cell: the model estimate stands alone and stays provisional
        line = (f"وبالإضافة للمؤشرات الطيفية، نموذج CNN التجريبي بيتوقّع {dom_ar} لهاي الخلية. "
                "ما في دليل Dynamic World نقارن فيه، فخلّي التوقّع مبدئي.")
    elif vs.get("dominant_agrees"):
        line = f"وللمقارنة، نموذج CNN التجريبي طلّع نفس التصنيف ({dom_ar})."
        n = len(vs.get("disagreeing_attributes", []))     # absence-policy wording is excluded upstream
        if n:
            noun = "صفة وحدة" if n == 1 else ("صفتين" if n == 2 else f"{n} صفات")
            line += f" بس في اختلاف بـ{noun} من التفاصيل الثانوية."
    else:
        ev_dom = _DOM_AR.get(str((vs.get("per_attribute", {}).get("dominant_land_cover", {})
                                  or {}).get("evidence")), _DOM_AR["uncertain"])
        line = (f"وللمقارنة، نموذج CNN التجريبي طلّع تصنيف مختلف ({dom_ar}) عن دليل Dynamic World "
                f"({ev_dom}). المعتمد هو الدليل، وتوقّع النموذج معروض للمقارنة بس.")
    return "\n\n" + ltr_nums(line) + "\n" + CNN_PROV_AR


# ---------------------------------------------------------------- bidi helpers (Task 5)
_LRI, _PDI = "⁦", "⁩"          # LEFT-TO-RIGHT ISOLATE / POP DIRECTIONAL ISOLATE
_NUM_RUN = re.compile(r"[0-9]+(?:[.,][0-9]+)?")

def ltr_nums(s: str) -> str:
    """Isolate digit runs so numbers / cell IDs / units don't get reordered inside RTL text."""
    if not s:
        return s
    return _NUM_RUN.sub(lambda m: f"{_LRI}{m.group(0)}{_PDI}", s)

def _pick(options, key):
    """Deterministic choice from `options` seeded by `key` (same input -> same wording)."""
    h = int(hashlib.md5(str(key).encode("utf-8")).hexdigest(), 16)
    return options[h % len(options)]

def _num(x):
    """Render a stored number plainly (no trailing-zero noise), or '—' if missing."""
    if x is None:
        return "—"
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)

# layer display names (shared by text + legends)
LAYER_AR = {"lst": "حرارة سطح الأرض (LST)", "hpi": "مؤشر الأولوية الحرارية (HPI) التجريبي",
            "images": "مواقع الصور الفضائية (500)"}

# ================================================================ natural-language answer
# ---------------------------------------------------------------- Phase 9: scenario answers
SC_TYPE_AR = {
    "trees": "زيادة الغطاء الشجري",
    "cool-roofs": "رفع انعكاسية الأسطح (أسطح عاكسة)",
    "pavement": "رفع انعكاسية الأرصفة",
    "custom": "سيناريو مركّب (تشجير + أسطح عاكسة)",
}
SC_PARAM_AR = {
    "tree_increase_pp": "زيادة الغطاء الشجري",
    "roof_reflectance_pp": "زيادة انعكاسية الأسطح",
    "pavement_reflectance_pp": "زيادة انعكاسية الأرصفة",
    "treated_fraction_pct": "نسبة المساحة المعالَجة",
}
# the one disclaimer that must ride with every executed scenario
SC_DISCLAIMER_AR = ("هاي محاكاة إحصائية «ماذا لو» من نموذج تجريبي مدرَّب على بيانات المدينة، "
                    "مش وعد بتبريد فعلي على الأرض ولا علاقة سببية مثبتة، ولا هي حرارة جو.")
SC_EXPLORATORY_AR = ("⚠️ سيناريو الأرصفة استكشافي (exploratory) في النموذج نفسه — نتائجه أقل رسوخاً "
                     "من سيناريوهات التشجير والأسطح، فاستعمليه للاستكشاف مش للقرار.")


# the engine's policy tiers, said in Arabic (its own English message stays in the machine payload)
SC_TIER_AR = {
    "reference_tested": "هاي قيمة مرجعية مجرَّبة مباشرة بالدراسة (من سيناريوهات G1/G2).",
    "interpolation": "القيمة واقعة بين القيم المرجعية المجرَّبة، فالنتيجة استيفاء ضمن المدى المدروس.",
    "evaluated": ("ما في قيم مرجعية مجرَّبة مسبقاً لهذا التدخّل — اعتمدي على مؤشرات الدعم "
                  "الإحصائي لهالتشغيلة نفسها، مش على حجم القيمة المطلوبة."),
    "exploratory": ("القيمة خارج المدى المدروس جيداً: جزء أكبر من الخلايا رح يكون محدود بالسعة "
                    "أو معتمد على مدّ العلاقة التجريبية أبعد من نطاقها الموثوق. هاي ملاحظة "
                    "تطبيقية، مش عتبة علمية ثابتة."),
}


def _sc_t(x, nd=2):
    """Round a model temperature/delta for display (the engine returns 6 decimals)."""
    try:
        return _num(round(float(x), nd))
    except (TypeError, ValueError):
        return "—"


def pp_ar(v):
    """'3 نقاط مئوية' / '11 نقطة مئوية' - the counted noun follows the number."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "%s نقطة مئوية" % v
    n = _num(round(f, 2))
    if f == 1:
        return "نقطة مئوية وحدة"
    if f == 2:
        return "نقطتين مئويتين"
    return "%s %s" % (n, "نقاط مئوية" if 3 <= f <= 10 else "نقطة مئوية")


def _sc_params_ar(params):
    bits = []
    for k, v in (params or {}).items():
        label = SC_PARAM_AR.get(k)
        if not label:
            continue
        bits.append(f"{label} {_num(v)}%" if k == "treated_fraction_pct"
                    else f"{label} {pp_ar(v)}")
    return "، ".join(bits)


def _sc_three_lst_ar(cmp_):
    """The three LST concepts for one cell, each named for what it actually is."""
    if not cmp_:
        return ""
    cid = cmp_.get("cell_id")
    obs, base, after = (cmp_.get("observed_lst_c"), cmp_.get("predicted_baseline_lst_c"),
                        cmp_.get("simulated_scenario_lst_c"))
    lines = [f"مثال — الخلية {_num(cid)} (أكثر خلية استفادت):"]
    if obs is not None:
        lines.append(f"• الحرارة المرصودة فعلياً: {_num(obs)}°م (قياس لاندسات، مش ناتج نموذج)")
    lines.append(f"• خط الأساس المتوقَّع من النموذج: {_num(base)}°م")
    lines.append(f"• الحرارة المحاكاة بعد التدخّل: {_num(after)}°م")
    lines.append(f"• الفرق = {_sc_t(cmp_.get('delta_lst_c'))}°م، وهو محسوب مقابل خط الأساس المتوقَّع، "
                 "مش مقابل القياس المرصود.")
    return "\n".join(lines)


def _format_scenario_ar(result):
    d = result.get("data") or {}
    S = result.get("status")
    parsed = result.get("parsed") or {}
    stype = parsed.get("scenario_type") or d.get("scenario_type")

    if S == "UNAVAILABLE":
        return ltr_nums(
            "ما بقدر أشغّل السيناريو هلق. المكوّن الناقص بالضبط: "
            + str(d.get("missing_component") or d.get("reason") or "غير محدد")
            + ". ما رح أحسبلك أرقام بديلة من عندي.")

    if S == "CLARIFICATION_REQUIRED":
        name = SC_TYPE_AR.get(stype, "السيناريو")
        refs = d.get("reference_tested_pp") or []
        miss_ar = "، ".join("مقدار " + SC_PARAM_AR.get(m, m) for m in (d.get("missing") or []))
        t = (f"بقدر أشغّللك سيناريو {name}، بس لازم تحدّد: {miss_ar}. "
             "النموذج بيرفض أي سيناريو بدون قيمة صريحة، وما بفترض قيمة افتراضية.")
        if stype == "trees" and refs:
            t += ("\n\nالقيم المرجعية المجرَّبة للتشجير هي "
                  + " و".join(f"+{_num(r)} نقطة مئوية" for r in refs)
                  + " (سيناريوهات G1 وG2). مثال: «شو بصير لو زدنا التشجير 3 نقاط مئوية؟»")
        elif stype in ("cool-roofs", "custom"):
            t += "\n\nمثال: «ماذا لو رفعنا انعكاسية الأسطح 20 نقطة مئوية لنصف الأسطح؟»"
        elif stype == "pavement":
            t += "\n\nمثال: «لو رفعنا انعكاسية الأرصفة 15 نقطة مئوية لكل الأرصفة؟»\n" + SC_EXPLORATORY_AR
        sup = d.get("supported_interventions") or []
        if sup:
            t += ("\n\nالتدخّلات المتاحة فعلياً بالنموذج: "
                  + "، ".join(SC_TYPE_AR.get(x, x) for x in sup) + ".")
        return ltr_nums(t)

    if S == "INVALID_INPUT":
        return ltr_nums("النموذج رفض القيمة اللي طلبتها: " + str(d.get("reason", "")) +
                        "\nما رح أقرّب القيمة لحدود مسموحة من عندي — جرّب قيمة ضمن المدى.")

    if S == "UNSUPPORTED_INTERVENTION":
        sup = "، ".join(SC_TYPE_AR.get(x, x) for x in (d.get("supported") or []))
        return ltr_nums(f"هاد التدخّل («{d.get('requested')}») مش موصول بنموذج بهالمشروع. "
                        f"المتاح فعلياً: {sup}.")

    if S != "OK":
        return "ما قدرت أشغّل السيناريو، وما رح أخمّن نتيجة."

    m = d.get("scenario_meta") or {}
    spec = d.get("spec") or {}
    name = SC_TYPE_AR.get(spec.get("type"), "سيناريو")
    pstr = _sc_params_ar(spec.get("parameters"))
    head = f"شغّلت سيناريو {name} ({pstr}) على كل خلايا عمّان ({_num(m.get('n_selected_cells'))} خلية)."

    body = [
        f"• الخلايا المؤهّلة للتدخّل: {_num(m.get('n_eligible_cells'))}، واللي فعلياً تغيّرت: "
        f"{_num(m.get('n_modified_cells'))} (مساحة {_num(m.get('modified_area_km2'))} كم²).",
        f"• متوسط التغيّر بالخلايا المتأثّرة: {_sc_t(m.get('mean_delta_lst_c_modified_cells'))}°م.",
        f"• متوسط التغيّر لو وزّعناه على كل المدينة: "
        f"{_sc_t(m.get('mean_delta_lst_c_selected_extent'), 3)}°م.",
    ]
    if m.get("n_capacity_limited_cells"):
        body.append(f"• {_num(m.get('n_capacity_limited_cells'))} خلية ما بتستوعب كل الزيادة المطلوبة "
                    "(محدودة بالسعة)، فالنموذج طبّق عليها أقل من المطلوب.")
    if d.get("n_warming_cells"):
        body.append(f"• انتبه: {_num(d.get('n_warming_cells'))} خلية طلعت أسخن مش أبرد بهالسيناريو.")

    parts = [ltr_nums(head), ltr_nums("\n".join(body))]

    lc = d.get("level_comparison")
    if lc:
        a, b = lc["a"], lc["b"]
        parts.append(ltr_nums(
            f"مقارنة المستويين (نفس التشغيلة ونفس الاختيار من النموذج):\n"
            f"• +{_num(a['increment_pp'])} نقطة: متوسط التغيّر {_sc_t(a['mean_delta_lst_c_modified_cells'])}°م "
            f"بالخلايا المتأثّرة ({_num(a['n_modified_cells'])} خلية، "
            f"{_num(a['n_warming_modified'])} منها سخنت).\n"
            f"• +{_num(b['increment_pp'])} نقطة: متوسط التغيّر {_sc_t(b['mean_delta_lst_c_modified_cells'])}°م "
            f"بالخلايا المتأثّرة ({_num(b['n_modified_cells'])} خلية، "
            f"{_num(b['n_warming_modified'])} منها سخنت، "
            f"{_num(b['n_capacity_limited_cells'])} محدودة بالسعة)."))

    cmp_ = d.get("focus_cell_comparison")
    if cmp_:
        parts.append(ltr_nums(_sc_three_lst_ar(cmp_)))
    tier = m.get("policy_tier")
    if tier in SC_TIER_AR:
        parts.append(ltr_nums(SC_TIER_AR[tier]))
    elif m.get("policy_message"):
        parts.append(ltr_nums("ملاحظة على مستوى القيمة المطلوبة من النموذج."))
    if spec.get("type") == "pavement":
        parts.append(SC_EXPLORATORY_AR)
    parts.append(SC_DISCLAIMER_AR)
    return "\n\n".join(parts)


def _elig_details(d):
    """Phase 12B TASK 1: the full funnel, behind a details block.

    Independent counts and funnel counts are shown apart, with the warning that
    the independent ones do not add up - one cell can fail several criteria.
    """
    L = ["<<<DETAILS:ليش ما في مساحة مؤهّلة — التفصيل الكامل>>>"]
    L.append("القمع التسلسلي (هاد اللي بيعطي العدد النهائي):")
    for f in d["eligibility_funnel"]:
        L.append("  %s: دخل %d → ضلّ %d  (طلع %d)"
                 % (f["label_ar"], f["n_in"], f["n_out"], f["n_removed_here"]))
    if d.get("eligibility_independent"):
        L.append("")
        L.append("كل شرط لحاله (كم خلية بتعدّيه بغضّ النظر عن الباقي):")
        for c in d["eligibility_independent"]:
            L.append("  %s: بتعدّي %d · بتفشل %d"
                     % (c["label_ar"], c["n_pass"], c["n_fail"]))
    if d.get("eligibility_counts_note_ar"):
        L.append("")
        L.append("⚠ " + d["eligibility_counts_note_ar"])
    if d.get("hot20_threshold_c"):
        L.append("")
        L.append("حد «أسخن 20%%»: %s°م — المئين 80 للحرارة الأساسية المتوقَّعة على "
                 "كل خلايا الدراسة (41,524 خلية)." % d["hot20_threshold_c"])
    for f in d["eligibility_funnel"]:
        for c in f.get("removed_cells") or []:
            L.append("  خلية %d (طلعت عند «%s»): أساس متوقَّع %.2f°م · مبني %.1f٪ · أشجار %.1f٪"
                     % (c["cell_id"], f["label_ar"], c["predicted_baseline_lst_c"],
                        100 * c["built_up_fraction"], 100 * c["tree_fraction"]))
    L.append("<<<END>>>")
    return "\n".join(L)


# Phase 12B TASK 8. _format_geo renders these too, but they do not carry the GEO_
# prefix, so the dispatch below never reached them: a traffic question got the right
# intent and the generic "could you clarify?" text. Found by actually asking the
# assistant a traffic question instead of reading the router's return value.
_GEO_FORMATTED_ALSO = ("TRAFFIC_CORRIDOR", "TRAFFIC_UNAVAILABLE", "COMPLAINTS_UNAVAILABLE",
                       "LANDCOVER_DESCRIBE", "SATELLITE_IMAGE_LOOKUP", "TOP_HOT_CELLS",
                       "CELL_OVERVIEW")


def format_arabic(result: dict) -> str:
    _i = str(result.get("intent", ""))
    if _i.startswith("GEO_") or _i in _GEO_FORMATTED_ALSO:
        _g = _format_geo(result)
        if _g is not None:
            return _g
    I, S = result["intent"], result["status"]
    d = result.get("data") or {}
    key = d.get("cell_id") or result.get("parsed", {}).get("raw") or I

    # -------------------------------------------------- CELL_LST
    if I == "CELL_LST":
        if S == "OK":
            opener = _pick(["درجة حرارة سطح الأرض المسجّلة للخلية",
                            "حرارة سطح الأرض للخلية"], key)
            t = f"{opener} {d['cell_id']} هي {_num(d['observed_lst_c'])}°م.\n\n{LST_CAVEAT_AR}"
            return ltr_nums(t)
        if S == "NO_DATA":
            _cid = d.get("cell_id") or (result.get("parsed") or {}).get("cell_id") or ""
            return ltr_nums(f"ما لقيت بيانات حرارة للخلية {_cid} ضمن الشبكة "
                            f"(41,524 خلية). تأكد من رقم الخلية.")
        if S == "INVALID_INPUT":
            return "رقم الخلية مش صالح. اكتب رقم خلية صحيح، مثلاً 71198."
        return "أي خلية تقصد؟ اكتب رقمها، مثلاً: «كم حرارة الخلية 71198؟»"

    # -------------------------------------------------- CELL_HPI
    if I == "CELL_HPI":
        if S == "OK":
            tier = hpi_tier_ar(d.get("hpi_tier"))
            t = (f"{HPI_FULL} للخلية {d['cell_id']} هو {_num(d['hpi_corrected'])} من 100 "
                 f"(تصنيف {tier}).\n\n{HPI_CAVEAT_AR}")
            ps = d.get("population_scenario") or {}
            if ps.get("applies"):   # rare: exposure term unknown even for a scored cell
                t += (f"\n\nفي مدى سيناريو لنقص بيانات السكان بين {_num(ps.get('lower'))} "
                      f"و{_num(ps.get('upper'))}، وهو سيناريو تعرّض مش فترة ثقة.")
            return ltr_nums(t)
        if S == "NO_DATA":
            return ltr_nums(
                f"ما في قيمة HPI للخلية {d.get('cell_id','')} لأن بيانات السكان لإلها مش متوفرة.\n\n"
                "مهم: هاد ما بيعني إنها أولوية منخفضة — بيعني إنه ما قدرنا نحسب المؤشر إلها.")
        if S == "INVALID_INPUT":
            return "رقم الخلية مش صالح. اكتب رقم خلية صحيح لمعرفة قيمة HPI."
        return "لأي خلية بدك قيمة HPI؟ اكتب رقمها."

    # a ranking asked at area level is answered at cell level; say so up front
    area_note_ar = ""
    if any("answered at CELL level" in str(x) for x in ((result.get("parsed") or {}).get("notes") or [])):
        area_note_ar = ("ما عنا حدود أحياء أو مناطق موثّقة ضمن بيانات المشروع، فبجاوبك على مستوى "
                        "الخلايا — نفس الترتيب، بس الوحدة خلية مش حي.\n\n")

    # -------------------------------------------------- TOP_HOT_CELLS
    if I == "TOP_HOT_CELLS":
        n = d.get("n")
        # "where is the hottest area — show its image + description": lead with the single hottest cell.
        if d.get("focus_image_cell") is not None and d.get("cells"):
            top = d["cells"][0]
            t = (f"أحر خلية في بياناتنا التاريخية هي الخلية {top['cell_id']} "
                 f"بحرارة سطح أرض حوالي {_num(top.get('observed_lst_c'))}°م، وصورتها الفضائية معروضة تحت.")
            t = ltr_nums(t) + _caption_and_cnn_ar(d.get("caption")) + "\n\n" + LST_CAVEAT_AR
            return t
        t = (f"هاي أعلى {n} خلايا من حيث حرارة سطح الأرض في بياناتنا التاريخية، "
             f"مرتبة من الأعلى للأقل. {_first_ar(d, 'observed_lst_c', '°م')}التفاصيل بالجدول تحت.\n\n{LST_CAVEAT_AR}")
        return area_note_ar + ltr_nums(t)

    # -------------------------------------------------- TOP_HPI_CELLS
    if I == "TOP_HPI_CELLS":
        n = d.get("n")
        t = (f"هاي أعلى {n} خلايا حسب مؤشر الأولوية الحرارية (HPI) التجريبي، "
             f"مرتبة من الأعلى للأقل. {_first_ar(d, 'hpi_corrected', ' من 100')}التفاصيل بالجدول تحت.\n\n{HPI_CAVEAT_AR}")
        return area_note_ar + ltr_nums(t)

    # -------------------------------------------------- AREA_LST
    if I == "AREA_LST":
        if S == "OK":
            t = (f"متوسط حرارة سطح الأرض على مستوى أمانة عمّان الكبرى (الحدود البلدية الحالية) "
                 f"حوالي {_num(d['mean_observed_lst_c'])}°م، محسوب من {d['n_cells']} خلية، "
                 f"والمدى بين {_num(d['min_observed_lst_c'])} و{_num(d['max_observed_lst_c'])}°م.\n\n"
                 f"{LST_CAVEAT_AR}")
            return ltr_nums(t)
        return "ما قدرت أحسب متوسط المنطقة من البيانات المتوفرة."

    # -------------------------------------------------- AREA_COMPARISON
    if I == "AREA_COMPARISON":
        if S == "OK":
            a, b = d["area_a"], d["area_b"]
            t = (f"الفرق في متوسط حرارة السطح بين {a['area_name']} و{b['area_name']} هو "
                 f"{_num(d['delta_mean_lst_c'])}°م. التفاصيل بالجدول تحت.\n\n{LST_CAVEAT_AR}")
            return ltr_nums(t)
        return ("بقدر أعمل المقارنة، بس حالياً ما عنا حدود جغرافية موثّقة لهاي الأحياء ضمن البيانات "
                "المستخدمة، فمش رح أعطيك متوسطات غير دقيقة.\n\n"
                "المتاح حالياً تحليل الحرارة على مستوى الخلايا، أو على مستوى أمانة عمّان الكبرى.")

    # -------------------------------------------------- SATELLITE_IMAGE_LOOKUP
    if I == "SATELLITE_IMAGE_LOOKUP":
        if S == "OK":
            t = ltr_nums(f"آه، في صورة فضائية للخلية {d['cell_id']} — معروضة تحت "
                         f"(المصدر: {d.get('source','Sentinel-2')}، {d.get('composite_period','')}).")
            return t + _caption_and_cnn_ar(d.get("caption"))   # append grounded description if requested
        if S == "NO_DATA":
            return ltr_nums(
                f"ما عنا صورة فضائية منفصلة للخلية {d.get('cell_id','')} ضمن مجموعة الـ500 صورة، "
                "لكن بيانات حرارة سطح الأرض للخلية موجودة. غياب الصورة ما بيعني غياب بيانات الحرارة.")
        return "لأي خلية بدك الصورة؟ اكتب رقمها."

    # -------------------------------------------------- LANDCOVER_DESCRIBE (Phase 7)
    if I == "LANDCOVER_DESCRIBE":
        if S == "OK":
            cap = d.get("caption") or {}
            cid = d.get("cell_id")
            head = ltr_nums(f"طبيعة الغطاء الأرضي للخلية {cid} حسب الأدلة المتاحة:")
            body = _caption_and_cnn_ar(cap)
            tail = _lst_line_ar(d.get("lst"))
            return head + body + ("\n\n" + ltr_nums(tail) if tail else "")
        if S == "NO_EVIDENCE":
            return _caption_block_ar(d.get("caption") or {"status": "NO_EVIDENCE",
                                     "reason": "cell outside grid or no valid pixels"}).strip()
        return "لأي خلية بدك وصف الغطاء الأرضي؟ اكتب رقمها، مثلاً: «شو الغطاء الأرضي في الخلية 71198؟»"

    # -------------------------------------------------- SCENARIO_RUN (Phase 9)
    if I == "SCENARIO_RUN":
        return _format_scenario_ar(result)

    # -------------------------------------------------- CELL_OVERVIEW (bare cell id)
    if I == "CELL_OVERVIEW":
        if S == "INVALID_CELL":
            return ltr_nums(
                f"الرقم {d.get('cell_id','')} مش رقم خلية موجود بشبكة الدراسة، فما بقدر أعطيك "
                "قيمة إلها. تأكد من الرقم، أو اسألني عن أعلى الخلايا حرارة وبعطيك أرقام حقيقية.")
        if S == "OK":
            lst, hpi = d.get("lst") or {}, d.get("hpi") or {}
            lines = [f"الخلية {d.get('cell_id')} — هاي الخلاصة إلها:"]
            if lst.get("status") == "OK":
                lines.append(f"• حرارة سطح الأرض المرصودة: {_num(lst.get('observed_lst_c'))}°م")
            if hpi.get("status") == "OK":
                lines.append(f"• مؤشر الأولوية الحرارية: {_num(hpi.get('hpi_corrected'))} "
                             f"({hpi_tier_ar(hpi.get('hpi_tier'))})")
            elif hpi.get("status") == "NO_DATA":
                lines.append("• مؤشر الأولوية: ما في قيمة لأن بيانات السكان مش متوفرة — "
                             "وهاد ما بيعني أولوية منخفضة.")
            lines.append("• صورة فضائية: " + ("متوفرة" if d.get("image_available") else
                                              "مش متوفرة ضمن مجموعة الصور"))
            tail = ("\n\nبتقدر تسألني عنها بالتحديد: «شو الغطاء الأرضي فيها؟»، «وريني صورتها»، "
                    "أو تشغّل عليها سيناريو تدخّل.")
            return ltr_nums("\n".join(lines)) + ltr_nums(tail) + "\n\n" + LST_CAVEAT_AR
        return "اكتبلي رقم الخلية اللي بدك إياها."

    # -------------------------------------------------- MAP_REQUEST
    if I == "MAP_REQUEST":
        layer = (result.get("map_action") or {}).get("layer", "lst")
        return f"فتحتلك طبقة {LAYER_AR.get(layer, layer)} على الخريطة. اضغط الزر تحت للانتقال إليها."

    # -------------------------------------------------- UNSUPPORTED_NEIGHBORHOOD
    if I == "UNSUPPORTED_NEIGHBORHOOD":
        return ("ما عندي حدود موثّقة لهاد الحي، فما بقدر أعطيك متوسط إله. اكتب اسم لواء أو قضاء "
                "أو بلدية، أو ارسم المنطقة على الخريطة وبحسبلك عليها.")

    # -------------------------------------------------- UPLOADED_IMAGE_UNSUPPORTED
    if I == "UPLOADED_IMAGE_UNSUPPORTED":
        return "\n".join(x for x in (d.get("reason_ar"), d.get("what_i_can_do_ar")) if x)

    # -------------------------------------------------- OUT_OF_SCOPE
    if I == "OUT_OF_SCOPE":
        reason = d.get("reason")
        if d.get("reason_ar"):
            return ltr_nums(d["reason_ar"])
        if reason == "current_weather":
            return ("البيانات اللي عندي بتخص حرارة سطح الأرض خلال فترات صيفية سابقة (2021–2025)، "
                    "مش درجة حرارة الجو الحالية. عشان هيك ما بقدر أحدد الحرارة الحالية من هاي البيانات.\n\n"
                    "بس بقدر أعطيك الحرارة التاريخية لخلية أو لأمانة عمّان بدل هيك.")
        if reason == "unsupported_metric":
            return ("النظام الحالي بيعطي حرارة سطح الأرض ومؤشر HPI والصور الفضائية لعمّان بس — "
                    "مش معلومات زي عدد السكان أو المساحة أو الرطوبة أو الأمطار.")
        return ("هاد خارج نطاق النظام الحالي، اللي بيغطي حرارة سطح الأرض وHPI والصور الفضائية "
                "لمدينة عمّان بس. جرّب تعيد صياغة سؤالك.")

    # -------------------------------------------------- CLARIFICATION_REQUIRED
    notes = (d or {}).get("notes") or result.get("parsed", {}).get("notes") or []
    if any("AREA" in str(n) or "area" in str(n) for n in notes):
        return ("أي مناطق بتقصد؟ اكتب اسم لواء أو قضاء أو بلدية، مثلاً «ماركا» أو «صويلح»، "
                "أو ارسم المنطقة على الخريطة. وإذا بتحب، بعطيك أعلى 10 خلايا حرارة بعمّان.")
    return ("ممكن توضّح سؤالك؟ مثلاً: «كم حرارة الخلية 71198؟»، «أعلى 10 خلايا حرارة»، "
            "«HPI للخلية 94235»، «متوسط حرارة أمانة عمّان»، أو «ورجيني خريطة HPI».")

# ================================================================ structured render hints
def _map_button_from(result):
    """Translate the internal map_action into a user-facing button spec (never shown as JSON)."""
    ma = result.get("map_action")
    if not ma:
        return None
    act = ma.get("action")
    layer = ma.get("layer", "lst")
    if act in ("show_cells", "show_cells_in_place"):   # Phase 13: the second was never drawn
        ids = [int(c) for c in ma.get("cell_ids", [])]
        if not ids:
            return None
        return {"label": "📍 عرض النتائج على الخريطة", "layer": layer,
                "cell_ids": ids, "focus_cell": None, "fit": True}
    if act == "focus_cell":
        cid = int(ma["cell_id"])
        return {"label": "📍 عرض الخلية على الخريطة", "layer": layer,
                "cell_ids": [cid], "focus_cell": cid, "fit": False}
    if act == "show_layer":
        return {"label": f"🗺️ افتح خريطة {LAYER_AR.get(layer, layer)}", "layer": layer,
                "cell_ids": [], "focus_cell": None, "fit": False}
    if act == "show_place":                       # Phase 11B: one verified boundary
        return {"label": "🗺️ عرض الحدود على الخريطة", "layer": layer, "cell_ids": [],
                "focus_cell": None, "fit": True, "place_keys": [ma["place_key"]],
                # Phase 12C TASK 1: the map moves by itself when the backend resolved
                # the place; the button stays for a second look.
                "navigate": bool(ma.get("navigate")),
                "zoom_to_bounds": bool(ma.get("zoom_to_bounds"))}
    if act == "show_places":                      # several verified boundaries
        keys = list(ma.get("place_keys") or [])
        if not keys:
            return None
        return {"label": "🗺️ عرض المناطق على الخريطة", "layer": layer, "cell_ids": [],
                "focus_cell": None, "fit": True, "place_keys": keys}
    if act == "center_point":                     # a name we only know a point for
        return {"label": "📍 عرض الموقع على الخريطة", "layer": layer, "cell_ids": [],
                "focus_cell": None, "fit": False,
                "point": {"lon": ma["lon"], "lat": ma["lat"], "label_ar": ma.get("label_ar")},
                "navigate": bool(ma.get("navigate")), "zoom": ma.get("zoom") or 14,
                # a point is a point: the client says so on the marker
                "approximate": bool(ma.get("approximate", True))}
    return None

def _table_from(result):
    """Build display rows (Arabic headers) for ranking/comparison intents, else None."""
    I, S, d = result["intent"], result["status"], result.get("data") or {}
    if I == "TOP_HOT_CELLS" and S == "OK":
        rows = [{"الترتيب": i + 1, "رقم الخلية": c["cell_id"],
                 "حرارة السطح (°م)": c["observed_lst_c"],
                 "تصنيف HPI (تجريبي)": hpi_tier_ar(c.get("hpi_tier")),
                 "صورة فضائية": "متوفرة" if c.get("image_available") else "—"}
                for i, c in enumerate(d.get("cells", []))]
        return rows, "الترتيب حسب حرارة سطح الأرض المرصودة (ليس حسب HPI)."
    if I == "TOP_HPI_CELLS" and S == "OK":
        rows = [{"الترتيب": i + 1, "رقم الخلية": c["cell_id"],
                 "HPI (0–100، تجريبي)": c["hpi_corrected"],
                 "التصنيف": hpi_tier_ar(c.get("hpi_tier")),
                 "حرارة السطح (°م)": c.get("observed_lst_c")}
                for i, c in enumerate(d.get("cells", []))]
        return rows, "الترتيب حسب مؤشر الأولوية الحرارية التجريبي (ليس حسب الحرارة المرصودة)."
    if I == "AREA_COMPARISON" and S == "OK":
        a, b = d["area_a"], d["area_b"]
        rows = [{"المنطقة": a["area_name"], "متوسط الحرارة (°م)": a["mean_observed_lst_c"],
                 "عدد الخلايا": a["n_cells"]},
                {"المنطقة": b["area_name"], "متوسط الحرارة (°م)": b["mean_observed_lst_c"],
                 "عدد الخلايا": b["n_cells"]}]
        return rows, "مقارنة متوسط حرارة السطح بين منطقتين مُعتمدتين."
    return None, None

def pending_offer(result: dict):
    """The alternative THIS answer offered the user, as a question the assistant can run itself.

    One source of truth: the wording below is the same wording format_arabic() produced, so a
    later "اعطيني" / "اه" runs exactly what was offered and never something the user did not see.
    Returns None when the answer offered nothing.
    """
    d = result.get("data") or {}
    I, S = result.get("intent"), result.get("status")
    if S == "OUT_OF_SCOPE" and (d.get("reason") or d.get("metric")) == "current_weather":
        return {"query": "متوسط حرارة سطح الأرض لأمانة عمّان",
                "label_ar": "الحرارة التاريخية لأمانة عمّان"}
    notes = (d.get("notes") or result.get("parsed", {}).get("notes") or [])
    if S == "CLARIFICATION_REQUIRED" and any("AREA" in str(n) or "area" in str(n) for n in notes):
        return {"query": "أعلى 10 خلايا حرارة", "label_ar": "أعلى الخلايا حرارة"}
    if I == "GEO_METRIC_UNAVAILABLE" and d.get("suggested_query"):
        return {"query": d["suggested_query"], "label_ar": "حرارة سطح الأرض%s"
                % (" بـ«%s»" % d["name_ar"] if d.get("name_ar") else "")}
    if I == "GEO_PLACE_AMBIGUOUS" and d.get("suggested_query"):
        return {"query": d["suggested_query"], "label_ar": "قصدتي «%s»" % d.get("suggested")}
    if I == "GEO_PLACE_NO_POLYGON" and d.get("radius_possible") and d.get("name_ar"):
        r = int(d.get("default_radius_m") or 1000)
        return {"query": "نصف قطر %d متر حول %s" % (r, d["name_ar"]),
                "label_ar": "إحصاء دائرة نصف قطرها %d م حول «%s»" % (r, d["name_ar"])}
    if I == "CELL_OVERVIEW" and S == "OK" and d.get("image_available") and d.get("cell_id"):
        return {"query": "وريني صورة الخلية %s" % d["cell_id"],
                "label_ar": "صورة الخلية %s" % d["cell_id"]}
    return None



# ================================================================ Phase 11B: geography
GEO_LEVEL_AR = {"liwa": "لواء", "qada_nahiya": "قضاء/ناحية", "municipality": "بلدية",
                "place_polygon": "حي، حدوده من OpenStreetMap"}
GEO_KIND_AR = {"gam_district": "منطقة من مناطق أمانة عمّان الـ22",
               "gam_neighbourhood": "حي مسجّل عند أمانة عمّان",
               "osm_place_neighbourhood": "حي معروف على OpenStreetMap",
               "osm_place_suburb": "ضاحية على OpenStreetMap",
               "osm_place_town": "بلدة على OpenStreetMap",
               "osm_place_village": "قرية على OpenStreetMap"}
GEO_ATTRIB_AR = ("المصدر: حدود OpenStreetMap (رخصة ODbL) — الأرقام محسوبة على خلايا الدراسة "
                 "الواقعة ضمن الحدود، مرجّحة بمساحة التقاطع.")


def _fv(r, side):
    return "%.*f%s" % (r["decimals"], r[side], r["unit"])


def _why_text(d):
    """Difference first, then what was measured, then what this cannot say."""
    a, b, ex = d["a"], d["b"], d["explanation"]
    diff = ex["observed_difference_c"]
    A, B = "«%s»" % d["a_label"], ("متوسط منطقة الدراسة" if d.get("b_is_city")
                                  else "«%s»" % d["b_label"])
    va, vb = _geo_num(a["mean_observed_lst_c"]), _geo_num(b["mean_observed_lst_c"])
    if abs(diff) < 0.05:
        t = ["%s و%s تقريباً بنفس حرارة سطح الأرض (%s مقابل %s°م)." % (A, B, va, vb)]
    elif diff > 0:
        t = ["%s أسخن من %s بـ %s°م بحرارة سطح الأرض (%s مقابل %s°م)." % (A, B, _geo_num(diff), va, vb)]
    else:
        t = ["بالبيانات العكس: %s أبرد من %s بـ %s°م (%s مقابل %s°م)."
             % (A, B, _geo_num(-diff), va, vb)]
    dr = [r for r in ex["drivers"] if not r["feature"].startswith("aspect")][:3]
    if dr:
        t.append("أكثر الفروقات المقاسة المرتبطة بهاد الفرق:")
        for r in dr:
            t.append("• %s: %s مقابل %s" % (r["label_ar"], _fv(r, "a"), _fv(r, "b")))
    op = [r for r in ex["opposing"] if not r["feature"].startswith("aspect")]
    if op:
        r = op[0]
        t.append("وبالاتجاه المعاكس: %s (%s مقابل %s)." % (r["label_ar"], _fv(r, "a"), _fv(r, "b")))
    if d.get("metric") == "hpi" or (a.get("mean_hpi_corrected") and b.get("mean_hpi_corrected")
                                    and not d.get("b_is_city")):
        t.append("مؤشر الأولوية: %s مقابل %s." % (_geo_num(a.get("mean_hpi_corrected")),
                                                _geo_num(b.get("mean_hpi_corrected"))))
    t.append(d["limits_ar"])
    t.append("<<<DETAILS:كل الفروقات وحصّة كل عامل بالنموذج>>>")
    t.append("• الفرق المرصود: %s°م · الفرق حسب النموذج: %s°م"
             % (_geo_num(diff), _geo_num(ex["model_difference_c"])))
    for r in ex["all"]:
        t.append("• %s: %s مقابل %s — حصّته بالنموذج %+.2f°م (%s، %s)"
                 % (r["label_ar"], _fv(r, "a"), _fv(r, "b"), r["model_contribution_c"],
                    r["source"], r["period"]))
    t.append("• الحصص محسوبة من نموذج XGBoost الموجود نفسه، كمتوسط مرجّح بالمساحة.")
    for s in (a, b):
        c = coverage_ar(s.get("coverage"), s.get("label_ar"))
        if c:
            t.append("• " + c)
    t.append("<<<END>>>")
    return "\n".join(t)


def _first_ar(d, field, unit):
    """The top row in words, so the sentence says something without the table."""
    c = (d.get("cells") or [None])[0]
    v = (c or {}).get(field)
    return "" if v is None else "الأعلى الخلية %s (%s%s). " % (c["cell_id"], _geo_num(v), unit)


def _area_metric_text(d):
    m, ps = d["metric"], d["places"]
    t = []
    if m == "proposed_intervention_pp":
        t.append("ما في نسبة تشجير مقترحة محسوبة مسبقاً. هاي قيمة بتحددها إنت، وبعدها بحسبلك أثرها.")
        t.append("اللي بقدر أعطيك إياه عشان تقرري:")
    for p in ps:
        n = "«%s»" % p["name_ar"]
        if m == "tree_fraction_observed":
            t.append("• %s: الغطاء الشجري المرصود **%s٪** من المساحة" % (n, _geo_num(p["tree_fraction_pct"])))
        elif m == "high_priority_area_pct":
            t.append("• %s: المساحة عالية الأولوية **%s٪** (فئات «مرتفعة» و«حرجة» من مؤشر الأولوية)"
                     % (n, _geo_num(p["high_priority_area_pct"])))
        elif m == "eligible_area_pct":
            t.append("• %s: المساحة المؤهلة لسيناريو التشجير **%s٪** (%s كم² من %s كم²)"
                     % (n, _geo_num(p["eligible_area_pct"]), _km2(p["area_eligible_km2"]),
                        _km2(p["area_valid_km2"])))
        else:
            t.append("• %s: غطاء شجري مرصود %s٪ · مساحة مؤهلة للتشجير %s٪ · مساحة عالية الأولوية %s٪"
                     % (n, _geo_num(p["tree_fraction_pct"]), _geo_num(p["eligible_area_pct"]),
                        _geo_num(p["high_priority_area_pct"])))
    if m == "proposed_intervention_pp":
        if all((p.get("area_eligible_km2") or 0) == 0 for p in ps):
            t.append("ما في خلايا مؤهلة لسيناريو التشجير هون حسب قاعدة المشروع، فالتشجير رح يطلع بدون "
                     "أثر. جرّب الأسطح العاكسة.")
        else:
            t.append("جرّب مثلاً: «لو زدنا التشجير 3 نقاط مئوية بـ%s»." % ps[0]["name_ar"])
    if m == "tree_fraction_observed" and len(ps) == 2 and None not in (ps[0]["tree_fraction_pct"], ps[1]["tree_fraction_pct"]):
        hi, lo = sorted(ps, key=lambda p: -p["tree_fraction_pct"])
        t.append("الفرق %s نقطة مئوية، و«%s» هو الأعلى."
                 % (_geo_num(hi["tree_fraction_pct"] - lo["tree_fraction_pct"]), hi["name_ar"]))
    for p in ps:
        c = coverage_ar(p.get("coverage"), p["name_ar"])
        if c:
            t.append(c)
    t.append("<<<DETAILS:التعريفات والمصادر>>>")
    if m in ("eligible_area_pct", "proposed_intervention_pp"):
        t.append("• " + d["rule_ar"])
        t.append("• مقام نسبة المساحة المؤهلة: المساحة اللي النموذج بيغطيها.")
    if m in ("tree_fraction_observed", "proposed_intervention_pp"):
        t.append("• الغطاء الشجري من ESA WorldCover لسنة 2021، متوسط مرجّح بالمساحة. خريطة الغطاء الأرضي "
                 "بالموقع مصدرها Dynamic World، فممكن يختلف الرقمين بنفس المكان.")
    if m in ("proposed_intervention_pp", "high_priority_area_pct"):
        t.append("• مقام نسبة الأولوية: المساحة المؤهلة لحساب المؤشر.")
    t.append("<<<END>>>")
    return "\n".join(t)


# =========================================================== Phase 13 TASK 3: coverage
def _km2(x):
    """Areas read naturally: 277.7 / 15.76 / 7 - and never rounded to a misleading 0."""
    if x is None:
        return "—"
    x = float(x)
    if x >= 100:
        t = "%.1f" % x
    elif x >= 0.1 or x == 0:
        t = "%.2f" % x
    else:
        t = "%.4f" % x
    return t.rstrip("0").rstrip(".") if "." in t else t


def coverage_ar(cov, subject_ar=None):
    """The sentence a partly-covered selection must open with, or "" when fully covered.

    Uncovered ground is described as ground without data. It is never called cool, low
    priority or unchanged, and never enters a mean as zero.
    """
    if not cov or cov.get("selected_m2") in (None, 0):
        return ""
    pct = cov.get("data_coverage_pct")
    if pct is None or pct >= 99.5:
        return ""
    head = ("مساحة «%s» %s كم²." % (subject_ar, _km2(cov["selected_km2"])) if subject_ar
            else "المساحة اللي حددتها %s كم²." % _km2(cov["selected_km2"]))
    share = "أقل من 1%" if 0 < pct < 1 else "حوالي %d%%" % round(pct)
    return ("%s البيانات المتوفرة بتغطي %s كم² منها، أي %s. "
            "النتائج التالية خاصة بالجزء المغطى بالبيانات."
            % (head, _km2(cov["valid_observation_km2"]), share))


def _coverage_rows(cov, d=None):
    """The A..H accounting for the expandable block, every denominator named."""
    if not cov:
        return []
    d = d or {}
    r = ["**التغطية** (النسب من كامل المساحة المحددة)",
         "• المساحة المحددة كاملة: %s كم²" % _geo_num(cov.get("selected_km2"), 4),
         "• منها داخل شبكة الدراسة: %s كم² (%s٪)"
         % (_geo_num(cov.get("grid_km2"), 4), _geo_num(cov.get("grid_coverage_pct"))),
         "• فيها قياس حرارة صالح: %s كم² (%s٪)"
         % (_geo_num(cov.get("valid_observation_km2"), 4),
            _geo_num(cov.get("data_coverage_pct")))]
    if d.get("area_valid_km2") is not None:
        r.append("• فيها توقّع صالح من النموذج: %s كم² (%s٪)"
                 % (_geo_num(d.get("area_valid_km2"), 4), _geo_num(d.get("model_coverage_pct"))))
    r.append("• بدون بيانات: %s كم² (%s٪) — ما انحسبت صفر ولا دخلت بأي متوسط"
             % (_geo_num(cov.get("missing_km2"), 4), _geo_num(cov.get("missing_pct"))))
    if cov.get("area_geodesic_km2") is not None:
        r.append("• المساحة على سطح الأرض الفعلي (إهليلجي): %s كم²؛ الأرقام فوق بإسقاط "
                 "EPSG:32636 مثل شبكة الدراسة" % _geo_num(cov["area_geodesic_km2"], 4))
    return r


def _scenario_details(d):
    """Everything the brief asks a scenario answer to carry, including its limits."""
    t = ["<<<DETAILS:تفاصيل السيناريو وحدوده>>>"]
    t.append("**العملية اللي تمّت**")
    t.append(d.get("operation_ar") or "")
    t.append(d.get("localized_equivalence_ar") or "")
    t.append(d.get("bbox_caveat_ar") or "")
    t.append("")
    if d.get("coverage"):
        t.extend(_coverage_rows(d["coverage"], d))
        t.append("")
    t.append("**التدخّل** (النسب من المساحة اللي النموذج بيغطيها: %s كم²)"
             % _geo_num(d.get("area_valid_km2"), 4))
    for lab, km, pc in (("مؤهّلة", "area_eligible_km2", "eligible_area_pct"),
                        ("تعدّلت", "area_modified_km2", "modified_area_pct"),
                        ("ما تغيّرت", "area_unchanged_km2", "unchanged_area_pct"),
                        ("بردت", "area_cooling_km2", "cooling_area_pct"),
                        ("سخنت", "area_warming_km2", "warming_area_pct")):
        t.append("• %s: %s كم² (%s٪)" % (lab, _geo_num(d.get(km), 4), _geo_num(d.get(pc))))
    if d.get("max_cooling_c") is not None:
        t.append("• أقصى تبريد بخلية: %s°م" % _geo_num(d["max_cooling_c"], 3))
    if d.get("max_warming_c") is not None:
        t.append("• أقصى تسخين بخلية: +%s°م (المتوسط بالخلايا اللي سخنت: +%s°م)"
                 % (_geo_num(d["max_warming_c"], 3), _geo_num(d.get("mean_warming_c"), 3)))
    if d.get("requested_intensity_pp") is not None and d.get("achieved_intensity_pp") is not None:
        t.append("• الشدّة: مطلوبة %s، ومتحقّقة بالمتوسط %s نقطة مئوية (من %s إلى %s)"
                 % (_geo_num(d["requested_intensity_pp"]), _geo_num(d["achieved_intensity_pp"]),
                    _geo_num(d.get("achieved_intensity_min_pp")),
                    _geo_num(d.get("achieved_intensity_max_pp"))))
    if d.get("n_cells_modified"):
        t.append("• إسناد النموذج بالمساحة المعدّلة: جيّد %s٪ · ضعيف %s٪ · ضعيف جداً %s٪"
                 % (_geo_num(d.get("well_supported_pct_of_modified")),
                    _geo_num(d.get("low_support_pct_of_modified")),
                    _geo_num(d.get("very_low_support_pct_of_modified"))))
    t.append("")
    t.append("**الأرقام**")
    t.append("• الوحدة المطلوبة: %s" % (d.get("requested_unit_ar") or ""))
    if d.get("requested_intervention"):
        t.append("• التدخّل المطلوب: %s"
                 % _sc_params_ar(d["requested_intervention"]))
    t.append("• خلايا عدّلها المحرّك: %s من %s داخل المنطقة"
             % (d.get("n_cells_modified"), d.get("n_cells_selected")))
    if d.get("n_cells_capacity_limited"):
        t.append("• خلايا وصلت سقف الطاقة الاستيعابية (ما قدرت تاخد كل الزيادة المطلوبة): %s"
                 % d["n_cells_capacity_limited"])
    if d.get("n_cells_without_model_output"):
        t.append("• خلايا بلا مخرج من النموذج (ما انحسبت، وما صارت صفر): %s"
                 % d["n_cells_without_model_output"])
    t.append("• %s" % (d.get("weighting_ar") or ""))
    t.append("")
    t.append("**القاعدة**")
    t.append(d.get("change_rule_ar") or "")
    t.append(d.get("observed_vs_baseline_note_ar") or "")
    pv = d.get("provenance") or {}
    if pv:
        t.append("")
        t.append("**المصدر**")
        t.append("• نموذج XGBoost التجريبي لحرارة سطح عمّان (محرّك سيناريوهات موقع الحرارة)")
        if pv.get("model_version"):
            t.append("• بصمة النموذج: %s" % pv["model_version"])
        t.append("• نتيجة محاكاة غير مُتحقَّق منها بشرياً.")
    if d.get("disclaimer"):
        t.append("")
        t.append(SC_DISCLAIMER_AR)
    t.append("<<<END>>>")
    return "\n".join(x for x in t if x)


def _priority_details(d):
    """The whole tier breakdown, by area, with every denominator written out."""
    t = ["<<<DETAILS:تفصيل فئات الأولوية بالمساحة>>>"]
    for x in d.get("places") or []:
        t.append("**%s**" % x["name_ar"])
        pct = x.get("hpi_tier_area_pct") or {}
        km = x.get("hpi_tier_area_km2") or {}
        for tier in ("Critical", "High", "Moderate", "Low", "Very_Low"):
            if tier in pct:
                t.append("• %s: %s٪ (%s كم²)"
                         % (hpi_tier_ar(tier), _geo_num(pct[tier]), _geo_num(km.get(tier), 3)))
        t.append("• المساحة المؤهلة لحساب HPI: %s كم² من %s كم² داخل شبكة الدراسة"
                 % (_geo_num(x.get("hpi_eligible_area_km2"), 3), _geo_num(x.get("area_km2"), 3)))
        if x.get("n_cells_hpi_excluded"):
            t.append("• خلايا مستثناة من HPI (ما إلها تصنيف، وما انحسبت بأي طرف من الكسر): %d"
                     % x["n_cells_hpi_excluded"])
        if x.get("grid_coverage_of_place_pct") is not None:
            t.append("• ما تغطيه شبكة الدراسة من الحدود: %s٪"
                     % _geo_num(x["grid_coverage_of_place_pct"]))
        t.append("")
    t.append("<<<END>>>")
    return "\n".join(t)


def _geo_details(d):
    """TASK 4 + TASK 6: every count named for exactly what it counts, in one collapsible
    block so the answer itself stays readable.

    A cell that straddles the boundary contributes only its share to the means, which is why
    the area-equivalent count is smaller than the number of cells touched. Both are shown.
    """
    uni = d.get("n_cells_unique") or d.get("n_cells") or 0
    rows = [
        ("خلايا متقاطعة مع الحدود (فريدة)", "%d" % uni),
        ("منها مقسومة على الحدود", "%d" % (d.get("n_cells_boundary_split") or 0)),
        ("مكافئ المساحة بالخلايا", _geo_num(d.get("area_equivalent_cells"), 2)),
        ("المساحة داخل الحدود", "%s كم²" % _geo_num(d.get("area_km2"), 4)),
        ("خلايا إلها حرارة مرصودة", "%d" % (d.get("n_cells_with_lst") or 0)),
        ("خلايا مؤهّلة لمؤشر الأولوية", "%d" % (d.get("n_cells_hpi_eligible") or 0)),
        ("خلايا مستثناة من المؤشر", "%d" % (d.get("n_cells_hpi_excluded") or 0)),
        ("مقام متوسط الحرارة", "%s م²" % _geo_num(d.get("lst_denominator_m2"), 0)),
        ("مقام متوسط المؤشر", "%s م²" % _geo_num(d.get("hpi_denominator_m2"), 0)),
        ("حصّته من منطقة الدراسة", "%s%%" % _geo_num(d.get("share_of_study_area_pct"), 2)),
    ]
    if d.get("grid_coverage_of_place_pct") is not None:
        rows.insert(4, ("مساحة الحدود كاملة",
                        "%s كم²" % _geo_num(d.get("place_polygon_area_km2"), 4)))
        rows.insert(5, ("ما تغطيه شبكة الدراسة منها",
                        "%s%%" % _geo_num(d.get("grid_coverage_of_place_pct"), 2)))
    body = "\n".join("  - %s: %s" % (k, v) for k, v in rows)
    if d.get("coverage"):
        body += "\n" + "\n".join("  - " + x.replace("• ", "").replace("**", "")
                                 for x in _coverage_rows(d["coverage"]))
    wb = {"exact_polygon": "مرجّح بالمساحة — كل مربّع خلية مقطوع مع حدود هاي المنطقة نفسها "
                           "(EPSG:32636)",
          "exact_selection": "مرجّح بالمساحة — كل مربّع خلية مقطوع مع الشكل اللي رسمته نفسه "
                             "(EPSG:32636)",
          "mapping": "مرجّح بالمساحة — نِسَب تقاطع مأخوذة من طبقة الألوية، مش من حدود "
                     "المنطقة نفسها",
          "equal": "وزن متساوٍ لكل خلية"}.get(d.get("weight_basis"), d.get("weighting") or "")
    return ("<<<DETAILS:تفاصيل علمية وأرقام الاحتساب>>>\n" + body
            + "\n  - الترجيح: " + wb
            + "\n  - " + LST_CAVEAT_AR
            + ("\n  - " + GEO_ATTRIB_AR if d.get("selection") == "verified_polygon" else "")
            + "\n<<<END>>>")


def _geo_num(x, nd=2):
    return "—" if x is None else ("%.*f" % (nd, x))


def _format_geo(result):
    I, S = result["intent"], result["status"]
    d = result.get("data") or {}

    # ---- a verified polygon -------------------------------------------------------------
    if I == "GEO_PLACE_STATS" and S == "OK":
        lvl = GEO_LEVEL_AR.get(d.get("level"), d.get("level") or "")
        # Phase 13 TASK 14: the answer first, then what puts it in proportion. Cell counts,
        # denominators and sources are in the expandable block.
        t = []
        if d.get("read_as_ar"):
            t.append("قرأت الاسم على إنه «%s»." % d["read_as_ar"])
        v, c0 = d.get("mean_observed_lst_c"), (d.get("city") or {}).get("mean_lst_c")
        line = "متوسط حرارة سطح الأرض بـ«%s» (%s): **%s°م**" % (d["label_ar"], lvl, _geo_num(v))
        if v is not None and c0 is not None:
            df = v - c0
            line += ("، قريب من متوسط منطقة الدراسة (%s°م)." % _geo_num(c0) if abs(df) < 0.25 else
                     "، %s من متوسط منطقة الدراسة بـ %s°م."
                     % ("أسخن" if df > 0 else "أبرد", _geo_num(abs(df))))
        else:
            line += "."
        t.append(line)
        t.append("• المدى بين خلاياها: %s–%s°م"
                 % (_geo_num(d.get("min_observed_lst_c")), _geo_num(d.get("max_observed_lst_c"))))
        if d.get("mean_hpi_corrected") is not None:
            t.append("• مؤشر الأولوية الحرارية: %s من 100 · المساحة عالية الأولوية: %s٪"
                     % (_geo_num(d["mean_hpi_corrected"]), _geo_num(d.get("high_priority_area_pct"))))
        t.append(coverage_ar(d.get("coverage"), d["label_ar"]))
        if d.get("image_cells"):
            t.append("• عندي %d صورة فضائية لخلايا جوّا الحدود، معروضة تحت."
                     % len(d["image_cells"]))
        elif d.get("wants_image"):
            t.append("• ما لقيت صورة فضائية لأي خلية ضمن هاي الحدود.")
        if d.get("alternatives"):
            alts = "، ".join("«%s»" % a["name_ar"] for a in d["alternatives"]
                             if a["name_ar"] != d["label_ar"])
            if alts:
                t.append("(في أسماء قريبة كمان: %s — قلّي إذا بتقصد وحدة منهم.)" % alts)
        t.append(_geo_details(d))
        return ltr_nums("\n".join(x for x in t if x))

    # ---- a name with a location but no boundary ------------------------------------------
    if I == "GEO_PLACE_NO_POLYGON":
        if d.get("unresolved"):
            un = d["unresolved"][0]
            t = ["عشان أقارن، بحتاج حدود موثّقة للطرفين."]
            if d.get("resolved"):
                t.append("«%s» عندي حدوده." % d["resolved"][0])
            t.append("«%s» ما عندي حدوده — %s."
                     % (un["name_ar"], GEO_KIND_AR.get(un["kind"], "اسم معروف بدون حدود")))
            if un.get("radius_possible"):
                t.append("بقدر أحسبلك إحصاء على **دائرة حوالي موقعه** بنصف قطر تختاره، بس "
                         "لازم أكون واضح: هاد مش متوسط الحي، هاد متوسط دائرة.")
            return ltr_nums("\n".join(t))
        # Phase 12C TASK 7. The old answer opened with OpenStreetMap, ODbL and the word
        # مضلّع, and the user had to read a paragraph of GIS to learn what to do next.
        # The answer now says what happened and what to do; the provenance and the
        # licence are kept in full, one tap away, because removing them would strip the
        # scientific source - and the one limitation that would mislead if hidden (a
        # drawn area is not the neighbourhood) stays in the main text.
        kind = GEO_KIND_AR.get(d.get("kind"), "اسم مكان")
        name = d.get("name_ar") or ""
        if d.get("kind") == "direction":
            return ltr_nums("ما في حدود موثّقة لـ«%s»، وما بدي أرسم خط من عندي وأعطيك رقم عليه.\n"
                            "حدد المنطقة اللي بتقصدها على الخريطة وبكمّل سؤالك عليها، أو اسألني "
                            "عن لواء أو قضاء باسمه." % name)
        if d.get("kind") == "landmark":
            return ltr_nums("ما عندي موقع ولا حدود موثّقة لـ«%s» ضمن بيانات المشروع.\n"
                            "كبّر الخريطة عليه، حدد المنطقة حواليه (دائرة أو مضلّع)، وبكمّل سؤالك "
                            "عليها." % name)
        if not d.get("radius_possible"):
            # no point either: there is nothing to show and nothing to draw around
            t = ["ما لقيت موقع مضبوط لـ«%s» عندي، فما بقدر أحسب عليها." % name,
                 "جرّب اسم تاني، أو حدد المنطقة مباشرة على الخريطة وبكمّل سؤالك."]
            return ltr_nums("\n".join(t))
        t = ["لقيت «%s» وحددتلك موقعها على الخريطة." % name,
             "حدود الحي الدقيقة مش متوفرة عندي، فحدد المنطقة اللي بدك ندرسها عشان أكمل معك.",
             "المساحة اللي بتحددها بتنحسب كمنطقة دراسة من عندك، مش كحدود رسمية للحي."]
        t.append("<<<DETAILS:مصادر البيانات والتفاصيل العلمية>>>")
        t.append("**الاسم والموقع**")
        t.append("• التصنيف: %s" % kind)
        if d.get("lon") is not None:
            t.append("• الموقع التقريبي: %s، %s (نقطة مرجعية للاسم، مش مركز الحي)"
                     % (_geo_num(d.get("lat"), 5), _geo_num(d.get("lon"), 5)))
        if d.get("kind", "").startswith("gam_"):
            t.append("• الاسم رسمي ومن نظام أمانة عمّان الجغرافي، لكن مضلّعات المناطق هناك "
                     "محفوظة الحقوق وما بنقدر نستعملها بدون إذن.")
        else:
            t.append("• مصدر الاسم والإحداثيات: OpenStreetMap (رخصة ODbL).")
        t.append("")
        t.append("**ليش ما في متوسط للحي**")
        t.append("إعطاء متوسط لحي بدون حدوده الموثّقة بتطلّب اختلاق حدود، وهاد بيغيّر الرقم "
                 "حسب الحدود المفترضة. فبدل ما نختلق حدود، منحسب على المساحة اللي بتحددها "
                 "إنت، وبنوسمها باسمها الصحيح.")
        t.append("")
        t.append("**البدائل المتاحة**")
        t.append("• ارسم حدود المنطقة بنفسك (مضلّع).")
        t.append("• أو دائرة حول الموقع، افتراضياً %d م — والنتيجة بتنوسم «دائرة»، مش «حي»."
                 % (d.get("default_radius_m") or 1000))
        t.append("• الأرقام بتتحسب على خلايا الدراسة (شبكة 100 م) الواقعة داخل التحديد، "
                 "مرجّحة بمساحة التقاطع الفعلية.")
        t.append("<<<END>>>")
        return ltr_nums("\n".join(t))

    # ---- ranking of verified units ---------------------------------------------------------
    if I == "GEO_TOP_PLACES" and S == "OK":
        m = d.get("metric")
        met = {"hpi": "مؤشر الأولوية الحرارية",
               "high_priority_pct": "نسبة المساحة ذات الأولوية العالية",
               "tree": "نسبة الغطاء الشجري"}.get(m, "حرارة سطح الأرض")
        unit = {"hpi": " من 100", "high_priority_pct": "٪", "tree": "٪"}.get(m, "°م")
        lv = {"liwa": ("الألوية", "اللواء"), "qada_nahiya": ("الأقضية والنواحي", "القضاء"),
              "municipality": ("البلديات", "البلدية"),
              "place_polygon": ("الأحياء اللي إلها حدود", "الحي")}.get(d.get("level"), ("الوحدات", "الوحدة"))
        t = [d["level_note_ar"]] if d.get("level_note_ar") else []
        top = d["ranked"][0]
        t.append("%s «%s»: %s%s." % ("الأعلى" if d.get("descending", True) else "الأقل",
                                     top["name_ar"], _geo_num(top["value"]), unit))
        c0 = top.get("coverage_pct")
        if c0 is not None and c0 < 50:
            t.append("انتبه: بياناتنا بتغطي %d%% بس من «%s»، فالرقم عن الجزء المغطى مش عن كله."
                     % (round(c0), top["name_ar"]))
            ok = next((r for r in d["ranked"] if (r.get("coverage_pct") or 0) >= 50), None)
            if ok:
                t.append("%s بين اللي بياناتنا بتغطي نصفهم أو أكثر: «%s» (%s%s)."
                         % ("الأعلى" if d.get("descending", True) else "الأقل", ok["name_ar"],
                            _geo_num(ok["value"]), unit))
        # a unit held out of the ranking that would have led it is named, not hidden
        sm = d.get("excluded_small") or []
        if sm:
            hi = d.get("descending", True)
            x = (max if hi else min)(sm, key=lambda r: r["value"])
            if (x["value"] > top["value"]) if hi else (x["value"] < top["value"]):
                t.append("«%s» قيمته %s (%s%s)، بس بياناتنا بتغطي منه %s كم² بس، فما دخل بالترتيب."
                         % (x["name_ar"], "أعلى" if hi else "أقل", _geo_num(x["value"]), unit, _geo_num(x["area_km2"])))
        t.append("ترتيب %s%s حسب %s:" % (lv[0], (" داخل «%s»" % d["inside_ar"]) if d.get("inside_ar")
                                         else "", met))
        part = False
        for i, r in enumerate(d["ranked"], 1):
            c = r.get("coverage_pct")
            part = part or (c is not None and c < 99.5)
            t.append("%d. %s — %s%s%s" % (i, r["name_ar"], _geo_num(r["value"]), unit,
                                          (" (بياناتنا بتغطي %d%% منه)" % round(c))
                                          if c is not None and c < 99.5 else ""))
        if m == "high_priority_pct":
            t.append("هاي نسبة أولوية: بتقول وين الحاجة أعلى، مش قديش ممكن ننفّذ.")
        t.append("<<<DETAILS:تفاصيل الترتيب>>>")
        t.append("• كل رقم مرجّح بمساحة تقاطع الخلايا مع حدود %s نفسه (EPSG:32636)." % lv[1])
        t.append("• عدد الوحدات بهاد الترتيب: %s." % d.get("n_units"))
        if part:
            t.append("• الأرقام على الجزء المغطى بالبيانات من كل وحدة، والباقي ما دخل بالحساب.")
        if d.get("excluded_small"):
            t.append("• برّا الترتيب لأن بياناتنا بتغطي منها أقل من %s كم²: %s."
                     % (_geo_num(d.get("min_area_km2"), 0),
                        "، ".join(r["name_ar"] for r in d["excluded_small"][:6])))
        if d.get("level_assumed"):
            t.append("• ما حددت المستوى الإداري، فرتّبت الألوية. بقدر أرتّب الأقضية كمان.")
        t.append("• هاي وحدات إدارية، مش أحياء — ما عندي حدود أحياء موثّقة لكل عمّان.")
        t.append("• " + GEO_ATTRIB_AR)
        t.append("<<<END>>>")
        return ltr_nums("\n".join(t))

    # ---- comparison --------------------------------------------------------------------------
    if I == "GEO_PLACE_COMPARE" and S == "OK":
        gs = [g for g in d.get("groups", []) if g.get("status") == "OK"]
        t = ["مقارنة بين %s:" % " و".join("«%s»" % g["label_ar"] for g in gs)]
        for g in gs:
            t.append("• %s: حرارة %s°م · أولوية %s · %d خلية · %s كم²"
                     % (g["label_ar"], _geo_num(g.get("mean_observed_lst_c")),
                        _geo_num(g.get("mean_hpi_corrected")), g.get("n_cells") or 0,
                        _geo_num(g.get("area_km2"), 1)))
        for g in gs:
            _cv = coverage_ar(g.get("coverage"), g["label_ar"])
            if _cv:
                c = g["coverage"]
                t.append("⚠ بياناتنا بتغطي %s كم² من أصل %s كم² بـ«%s» (حوالي %d%%)، والمقارنة "
                         "على الجزء المغطى." % (_km2(c["valid_observation_km2"]),
                                               _km2(c["selected_km2"]), g["label_ar"],
                                               round(c["data_coverage_pct"])))
        if d.get("delta"):
            t.append("الفرق بالحرارة: %s°م، و«%s» هو الأسخن."
                     % (_geo_num(abs(d["delta"]["lst_difference_c"])),
                        d["delta"]["hotter_label_ar"]))
        if d.get("user_defined"):
            t.append("⚠ المقارنة على مجموعات حدّدتها إنت، مش على تقسيم رسمي.")
        # the OSM credit belongs only where an OSM boundary was actually used
        if any(g.get("selection") == "verified_polygon" for g in gs):
            t.append(GEO_ATTRIB_AR)
        return ltr_nums("\n".join(t))

    # ---- East / West --------------------------------------------------------------------------
    if I == "GEO_EAST_WEST_UNDEFINED":
        t = ["ما في حدّ رسمي ولا موثّق بين «عمان الشرقية» و«عمان الغربية» — دوّرت بنظام أمانة "
             "عمّان الجغرافي، وبمستويات OpenStreetMap الإدارية كلها، وبملف UN-Habitat، وما في "
             "خط معرّف. التقسيم بالأدبيات اجتماعي واقتصادي، مش حدود قانونية.",
             "عشان هيك ما رح أخترع خط وأحسب عليه.",
             "اللي بقدر أعمله بدل هيك:",
             "• أقارن بين وحدتين إداريتين موثّقتين (مثلاً «لواء ماركا» مقابل «لواء وادي السير»).",
             "• إنت ترسم مضلّعين على الخريطة وأنا بحسبلك المقارنة عليهم، وبوسمها بوضوح إنها "
             "تقسيم من عندك مش رسمي."]
        if d.get("verified_units"):
            t.append("الوحدات الموثّقة المتاحة: " + "، ".join(d["verified_units"][:8]) + ".")
        return ltr_nums("\n".join(t))

    # ---- TASK 2: an image asked for over a whole AREA -------------------------------------
    if I == "GEO_PLACE_IMAGE_MENU" and S == "OK":
        t = ["هاي نظرة عامة على «%s» — %d خلية ضمن الحدود."
             % (d.get("name_ar"), d.get("n_cells") or 0)]
        t.append("فوق بتشوف المنطقة كلها على صور جوية تفصيلية وحدودها مرسومة عليها.")
        t.append("إذا بدك تنزل لتفاصيل أكتر، اختار وحدة من هدول:")
        for v in d.get("views", []):
            t.append("• %s" % v["label_ar"])
        n_sci = d.get("n_cells_with_scientific_image") or 0
        t.append("عندي %d خلية إلها رقعة Sentinel-2 علمية ضمن هاي المنطقة." % n_sci
                 if n_sci else "ما في رقعة Sentinel-2 علمية لأي خلية ضمن هاي المنطقة.")
        return ltr_nums("\n".join(t))

    if I == "GEO_PLACE_CELLS":
        if S != "OK":
            return ltr_nums("ما لقيت خلايا بـ«%s» تنطبق عليها هاي الطريقة."
                            % (d.get("name_ar") or ""))
        how_ar = {"hottest": "أحر المواقع", "priority": "أعلى المواقع أولوية",
                  "coolest": "أبرد المواقع",
                  "spread": "عيّنات موزّعة جغرافياً"}.get(d.get("how"), "مواقع مختارة")
        rs = d.get("rows") or []
        if len(rs) == 1 and rs[0].get("lst") is not None:
            r = rs[0]
            one = {"hottest": "أحر خلية", "priority": "أعلى خلية أولوية",
                   "coolest": "أبرد خلية"}.get(d.get("how"), "الخلية المختارة")
            t = ["%s بـ«%s» هي %s: حرارة سطحها **%s°م**%s."
                 % (one, d.get("name_ar"), r["cell_id"], _geo_num(r["lst"]),
                    ("، ومؤشر أولويتها %s من 100" % _geo_num(r["hpi"]))
                    if r.get("hpi") is not None else "، وما إلها مؤشر أولوية (نقص بيانات سكان)")]
            t.append("حددتها على الخريطة، وصورتها تحت.")
            return ltr_nums("\n".join(t))
        t = ["%s بـ«%s» — %d مواقع:" % (how_ar, d.get("name_ar"), len(d.get("cells") or []))]
        t.append("طريقة الاختيار: %s." % d.get("method_ar"))
        if d.get("sampling_doc_ar"):
            t.append(d["sampling_doc_ar"])
        if d.get("scientific_only"):
            t.append("اخترت بس الخلايا اللي إلها رقعة Sentinel-2 علمية.")
        t.append("كل موقع معروض تحت بصورة جوية تفصيلية مع حدود الخلية، والصورة العلمية "
                 "بتبديلة وحدة. مواقعها معلّمة عالخريطة.")
        return ltr_nums("\n".join(t))
# ------------------------------------------- Phase 12 TASK 13: transport / complaints
    if I == "COMPLAINTS_UNAVAILABLE":
        if isinstance(d, dict) and d.get("available"):
            return d.get("reason_ar", "")
        t = [d.get("reason_ar") or ""]
        t.append("")
        t.append("عشان أقدر أجاوب، لازم يصير في:")
        for r in d.get("required_to_enable") or []:
            t.append("• %s" % r)
        return "\n".join(x for x in t if x)
    if I == "TRAFFIC_UNAVAILABLE" and d.get("reason_ar"):
        return d["reason_ar"]
    if I == "TRAFFIC_UNAVAILABLE":
        return ("ما في مصدر بيانات سير متاح هلأ (%s)."
                % (d.get("reason") or "الملفات مش موجودة"))
    if I == "TRAFFIC_CORRIDOR" and S == "OK":
        t = ["**محاكاة السير — %s**" % (d.get("corridor_ar") or "")]
        t.append("• متوسط السرعة بالمحاكاة: **%s كم/س**" % _geo_num(d.get("avg_speed_kmh")))
        t.append("• متوسط زمن الرحلة: **%s دقيقة**" % _geo_num(d.get("avg_travel_time_min")))
        t.append("• مركبات خدمتها المحاكاة: %s" % d.get("vehicles_served"))
        gt = d.get("ground_truth") or {}
        if gt.get("tomtom_speed_kmh") is not None:
            t.append("• مرجع المعايرة: قراءة واحدة من TomTom، %s كم/س و%s دقيقة"
                     % (_geo_num(gt.get("tomtom_speed_kmh")),
                        _geo_num(gt.get("tomtom_travel_time_min"))))
            t.append("  (%s)" % gt.get("note_ar"))
        t.append("")
        for c in d.get("caveats_ar") or []:
            t.append("• %s" % c)
        return "\n".join(x for x in t if x)

    # -------------------------------------------- Phase 12 TASK 6: scenario over an area
    if I in ("GEO_SCENARIO_NEEDS_TYPE", "GEO_SCENARIO_NEEDS_AMOUNT",
             "GEO_SCENARIO_UNIT_AMBIGUOUS"):
        t = [d.get("question_ar") or ""]
        if d.get("why_ar"):
            t.append(d["why_ar"])
        if d.get("options"):
            t.append(" · ".join(d["options"]))
        return "\n".join(x for x in t if x)

    if I == "GEO_SCENARIO_INVALID_AMOUNT":
        return ltr_nums(d.get("reason_ar") or "القيمة المطلوبة خارج المدى المسموح.")

    if I == "GEO_SCENARIO_UNAVAILABLE" and d.get("reason_ar"):
        return ltr_nums(d["reason_ar"])
    if I == "GEO_SCENARIO_UNAVAILABLE":
        return ("ما قدرت أشغّل السيناريو: %s"
                % (d.get("reason") or d.get("status") or "سبب غير معروف"))

    if I == "GEO_AREA_SCENARIO" and S == "OK":
        nm = d.get("label_ar") or ""
        t = ["**سيناريو داخل «%s»**" % nm]
        _what = _sc_params_ar({k: v for k, v in (d.get("requested_intervention") or {}).items()
                               if k != "treated_fraction_pct"})
        if _what:
            # the share treated is an assumption the reader must see, not a footnote
            _all = (d.get("requested_intervention") or {}).get("treated_fraction_pct") == 100
            t.append("التدخّل: %s%s." % (_what, "، على كل المساحة القابلة للمعالجة بالخلايا المؤهلة (100٪ منها)" if _all else ""))
        if ((d.get("requested_intervention") or {}).get("tree_increase_pp") or 0) > 20:
            # Phase 13: this limit was computed and never printed
            t.append("⚠ قيمة استكشافية: أكبر من المدى اللي بياناته كثيفة (لحد 20 نقطة مئوية)، فاعتبر النتيجة تقريبية.")
        _cv = coverage_ar(d.get("coverage"),
                          nm if d.get("selection_kind") == "verified_polygon" else None)
        if _cv:
            t.append(_cv)
        t.append("")
        if d.get("n_cells_modified"):
            # Phase 12D TASK 1. Two figures, each labelled by the area it averages over.
            # Phase 13: the label follows the SIGN, so a warming mean is never printed
            # under the word cooling, and a genuine 0.0 is shown, not replaced.
            def _lab(v):
                return "متوسط التسخين" if (v is not None and v > 0) else "متوسط التبريد"
            _tr = d.get("mean_simulated_change_over_treated_c")
            _ar = d.get("mean_simulated_change_over_area_c")
            t.append("**%s**" % ("التغيّر" if ((_tr or 0) > 0 or (_ar or 0) > 0) else "التبريد"))
            t.append("• %s في المواقع اللي انطبق عليها التدخل: **%s°م**"
                     % (_lab(_tr), _geo_num(_tr, 3)))
            t.append("• %s على كامل المنطقة المحددة%s: **%s°م**"
                     % (_lab(_ar), " (الجزء المغطى)" if _cv else "", _geo_num(_ar, 4)))
            t.append("  (الخلايا اللي ما انطبق عليها التدخل محسوبة بصفر — هاد الرقم "
                     "اللي بيوصف أثر التدخل على المنطقة ككل)")
            if d.get("warming_area_pct"):
                t.append("• في %s٪ من المساحة سخنت بدل ما تبرد (لحد +%s°م) — نتيجة من النموذج "
                         "وعرضناها زي ما هي"
                         % (_geo_num(d["warming_area_pct"]), _geo_num(d.get("max_warming_c"), 2)))
            t.append("")
            t.append("**نسبة المساحة** (من %s كم² بيغطيها النموذج)"
                     % _geo_num(d.get("area_valid_km2"), 3))
            t.append("• مؤهّلة للتدخّل: **%s٪** (%s كم²)"
                     % (_geo_num(d.get("eligible_area_pct")),
                        _geo_num(d.get("area_eligible_km2"), 3)))
            t.append("• اتأثّرت فعلاً: **%s٪** (%s كم²)"
                     % (_geo_num(d.get("modified_area_pct")),
                        _geo_num(d.get("area_modified_km2"), 3)))
            t.append("• ما تغيّرت: %s٪" % _geo_num(d.get("unchanged_area_pct")))
            if d.get("model_applicability") in ("mixed", "weak"):
                t.append("• ⚠ إسناد النموذج محدود هون: %s٪ بس من المساحة المعدّلة قريبة من بيانات "
                         "تدريبه" % _geo_num(d.get("well_supported_pct_of_modified")))
            t.append("")
            t.append("**الحرارة في المواقع المعالَجة** (نفس الخلايا، عشان تكون المقارنة عادلة)")
            t.append("• المرصودة: %s°م · الأساس المتوقَّع: %s°م · بعد المحاكاة: %s°م"
                     % (_geo_num(d.get("mean_observed_lst_over_treated_c")),
                        _geo_num(d.get("mean_predicted_baseline_lst_c")),
                        _geo_num(d.get("mean_simulated_lst_c"))))
            if d.get("mean_observed_lst_c") is not None:
                t.append("• الحرارة المرصودة على كامل المنطقة (للسياق): %s°م"
                         % _geo_num(d.get("mean_observed_lst_c")))
            if (d.get("spec") or {}).get("type") == "pavement":
                t.append(SC_EXPLORATORY_AR)
        else:
            t.append(d.get("no_eligible_ar") or "ما في مساحة مؤهلة لهاد التدخّل هون.")
            # Phase 12B TASK 1: say which criterion did it, not just that none qualified.
            if d.get("no_eligible_reason_ar"):
                t.append("")
                t.append(d["no_eligible_reason_ar"])
            t.append("")
            t.append("• المساحة المفحوصة (المغطّاة بالنموذج): %s كم²"
                     % _geo_num(d.get("area_valid_km2"), 3))
            t.append("• الحرارة المرصودة فيها: %s°م" % _geo_num(d.get("mean_observed_lst_c")))
            if d.get("eligibility_funnel"):
                t.append(_elig_details(d))
        t.append("")
        t.append(_scenario_details(d))
        return "\n".join(x for x in t if x)

    # ------------------------------------------------- Phase 12 TASK 4: metric routing
    if I == "GEO_METRIC_AMBIGUOUS":
        t = [d.get("why_ar") or "", "", d.get("question_ar") or ""]
        for o in d.get("options") or []:
            t.append("• " + " — ".join(x for x in (o.get("label_ar"), o.get("note_ar")) if x))
        pl = d.get("places") or []
        if len(pl) > 1:
            t.append("")
            t.append("وبقارنهن لإلك بين %s." % " و".join("«%s»" % x for x in pl))
        return "\n".join(x for x in t if x is not None).strip()

    if I == "GEO_PLACE_AMBIGUOUS" and d.get("question_ar"):
        return d["question_ar"]

    if I == "GEO_WHY" and S == "OK":
        return ltr_nums(_why_text(d))

    if I == "GEO_AREA_METRIC" and S == "OK":
        return ltr_nums(_area_metric_text(d))

    if I == "GEO_METRIC_UNAVAILABLE":
        return d.get("reason_ar") or "هاي الكمية مش متوفّرة عندي."

    if I == "GEO_PRIORITY_SHARE" and S == "OK":
        pls = d.get("places") or []
        t = []
        if d.get("first_ar") and len(pls) == 2:
            t.append("«%s» أولى بالتدخّل حسب مؤشر الأولوية الحرارية." % d["first_ar"])
        t.append("**نسبة المساحة ذات الأولوية العالية**")
        for x in pls:
            t.append("• %s (%s): **%s٪**"
                     % (x["name_ar"], GEO_LEVEL_AR.get(x.get("level"), x.get("level") or ""),
                        _geo_num(x.get("high_priority_area_pct"))))
        if len(pls) == 2:
            a, b = pls
            av = a.get("high_priority_area_pct")
            bv = b.get("high_priority_area_pct")
            if av is not None and bv is not None:
                hi, lo = (a, b) if av >= bv else (b, a)
                t.append("الفرق: **%s نقطة مئوية**، و«%s» هو الأعلى."
                         % (_geo_num(abs(av - bv)), hi["name_ar"]))
            if d.get("levels_differ"):
                t.append("انتبه: الوحدتين مش بنفس المستوى الإداري، فالمقارنة وصفية.")
        t.append("")
        t.append(d.get("definition_ar") or "")
        t.append(d.get("denominator_ar") or "")
        t.append(d.get("not_an_intervention_ar") or "")
        t.append("")
        t.append(_priority_details(d))
        return "\n".join(x for x in t if x)

    if I == "GEO_NEED_PLACE":
        if d.get("for") != "image":
            return ltr_nums("عن أي منطقة بتسأل؟ اكتبلي اسمها — مثلاً «لصويلح» أو «لواء ماركا» — "
                            "أو حددها على الخريطة.")
        return ltr_nums("لأي منطقة بدك الصورة؟ اكتبلي اسم المكان بس — مثلاً «لصويلح» أو "
                        "«ماركا» — وإذا بدك خلية بعينها اكتب رقمها.")

    # ---- Phase 13 TASK 7: a location problem, named for what it is ---------------------------
    if I == "GEO_LOCATION_STATUS":
        return ltr_nums(d.get("reason_ar") or "ما قدرت أحدد المكان المطلوب.")

    # ---- a selection drawn on the map ---------------------------------------------------------
    if I == "GEO_SELECTION_STATS" and S == "OK":
        kind = {"radius": "دائرة", "drawn_polygon": "مضلّع مرسوم",
                "user_defined_polygon": "مضلّع مرسوم"}.get(d.get("selection"), "منطقة")
        t = ["%s — %s:" % (d.get("label_ar") or kind, kind)]
        _cv = coverage_ar(d.get("coverage"))
        if _cv:
            t.append(_cv)
        t.append("• متوسط حرارة سطح الأرض: %s°م (المدى %s–%s) على %d خلية"
                 % (_geo_num(d.get("mean_observed_lst_c")), _geo_num(d.get("min_observed_lst_c")),
                    _geo_num(d.get("max_observed_lst_c")), d.get("n_cells") or 0))
        if d.get("mean_hpi_corrected") is not None:
            t.append("• متوسط مؤشر الأولوية: %s (على %d خلية مؤهّلة، %d مستثناة)"
                     % (_geo_num(d["mean_hpi_corrected"]), d.get("n_cells_hpi_eligible") or 0,
                        d.get("n_cells_hpi_excluded") or 0))
        if d.get("high_priority_area_pct") is not None:
            t.append("• المساحة عالية الأولوية: %s٪" % _geo_num(d["high_priority_area_pct"]))
        if d.get("radius_clamped"):
            t.append("⚠ نصف القطر المطلوب (%s م) برّا المسموح، فالحساب على %s م."
                     % (_geo_num(d.get("radius_requested_m"), 0), _geo_num(d.get("radius_m"), 0)))
        if d.get("geometry_repaired"):
            t.append("⚠ خطوط الشكل اللي رسمته متقاطعة مع بعضها، فانحسبت المساحات المغلقة منه.")
        t.append("⚠ هاد إحصاء **%s من تحديدك إنت**، مش متوسط حي ولا منطقة إدارية." % kind)
        t.append(_geo_details(d))
        return ltr_nums("\n".join(t))
    return None


def presentation(result: dict) -> dict:
    """Everything the UI needs to render this answer with real widgets (no raw JSON for the user)."""
    table, table_caption = _table_from(result)
    image_cell = None
    d = result.get("data") or {}
    I, S = result["intent"], result["status"]
    if I == "SATELLITE_IMAGE_LOOKUP" and S == "OK":
        image_cell = d.get("cell_id")
    elif I == "LANDCOVER_DESCRIBE" and S == "OK" and d.get("image"):
        image_cell = d.get("cell_id")
    elif I == "CELL_OVERVIEW" and S == "OK" and d.get("image_available"):
        image_cell = d.get("cell_id")
    elif I == "TOP_HOT_CELLS" and S == "OK" and d.get("focus_image_cell") is not None:
        image_cell = d.get("focus_image_cell")
    return {
        "text": format_arabic(result),
        "table": table,
        "table_caption": table_caption,
        "map_button": _map_button_from(result),
        "image_cell": image_cell,
        "intent": result["intent"],
        "status": result["status"],
        "offer": pending_offer(result),
    }

def render(result: dict) -> dict:
    """Back-compat helper: attach the Arabic text to the structured result."""
    out = dict(result)
    out["answer_ar"] = format_arabic(result)
    return out
