# -*- coding: utf-8 -*-
"""Phase 13: talk about two scenario runs, not about the cells inside them.

Three things a user says right after a scenario:
  "قارنلي بين 3 و6 نقاط"      two intensities named in the message
  "قارنلي بينهم" / "مين أحسن"   the last two runs of this conversation
  "وإذا 6؟"                    the same intervention, same area, another intensity

Before this module the first answered only the first number, the second compared ten cells, and
the third was "out of scope" after a citywide run. Every number comes from analytics.scenario(),
the same function behind the dashboard, so chat and dashboard cannot disagree.
"""
import re

import analytics
import area_registry
import frame_router as FR
import query_frame as QF
import session_store

SCN_INTENTS = {"GEO_AREA_SCENARIO", "SCENARIO_RUN", "SCENARIO_COMPARE", "SCENARIO_FOLLOWUP"}
WHAT = {"trees": "زيادة الغطاء الشجري", "cool-roofs": "زيادة انعكاسية الأسطح",
        "pavement": "زيادة انعكاسية الرصف"}
ASK = {"trees": "التشجير", "cool-roofs": "انعكاسية الأسطح", "pavement": "انعكاسية الرصف"}
_BEST = QF._bank("أحسن افضل أفضل أقوى اقوى أنفع انفع أكثر اكثر أكتر اكتر better best stronger")
_THEM = QF._bank("بينهم بينهن بينهما بيناتهم فيهم فيهن منهم الثنتين التنتين الاثنين الاتنين "
                 "كلاهما السيناريوهين التجربتين الحالتين القيمتين النتيجتين سيناريوهين تجربتين نتيجتين حالتين them both")
_FILL = re.compile(r"^(طيب|طب|و|واذا|اذا|لو|ولو|وشو|شو|خليها|خليه|زدناها|زدنا|زيدها|جرب|جربي|بس|"
                   r"كانت|كان|صارت|تصير|نقطه|نقاط|نقط|مئويه|بالميه|بدل|مثلا|what|if|about|and|make|it)$")


def _runs(state):
    return list((state or {}).get("scenario_runs") or [])


def _num(v, nd):
    return "-" if v is None else ("%.*f" % (nd, v)).replace("-", "−")


def _pp(v):
    return ("%g" % v) + (" نقاط مئوية" if 3 <= v <= 10 and float(v).is_integer() else " نقطة مئوية")


def _where(scope, label):
    return "كل منطقة الدراسة" if scope.get("kind") == "city" else label


def _one(run):
    try:
        r = analytics.scenario(run["scope"], run["type"], run["pp"])
    except analytics.ScopeError as e:
        return None, getattr(e, "reason_ar", None) or "ما قدرت أرجع لحدود هاي المنطقة. ارسمها مرة تانية."
    if r.get("status") != "OK":
        return None, r.get("reason_ar") or "ما قدرت أشغّل واحد من السيناريوهين."
    return r, None


def _line(r):
    d = r["result"]
    if not d.get("n_cells_modified"):
        return "ما في خلايا مؤهلة لهاد التدخل هون، فما في تغيير."
    t = ("المواقع المعدّلة: %s°م، كامل المنطقة: %s°م، المساحة المعدّلة: %s كم²"
         % (_num(d["mean_simulated_change_over_treated_c"], 2),
            _num(d["mean_simulated_change_over_area_c"], 3), _num(d["area_modified_km2"], 2)))
    if d.get("area_warming_km2"):
        t += "، منها %s كم² بيتوقع النموذج إنها تسخن" % _num(d["area_warming_km2"], 2)
    return t + "."


def compare(a, b):
    """(text, ok, runs) for two runs {type, pp, scope, label_ar}."""
    ra, ea = _one(a)
    rb, eb = _one(b)
    if ea or eb:
        return ea or eb, False
    same_area = a["scope"] == b["scope"]
    da, db = ra["result"], rb["result"]
    la, lb = _where(a["scope"], ra["scope"]["label_ar"]), _where(b["scope"], rb["scope"]["label_ar"])
    if a["type"] == b["type"]:
        na, nb = _pp(a["pp"]), _pp(b["pp"])
    else:
        na, nb = "%s %s" % (WHAT[a["type"]], _pp(a["pp"])), "%s %s" % (WHAT[b["type"]], _pp(b["pp"]))
    if not same_area:
        na, nb = "%s، %s" % (la, na), "%s، %s" % (lb, nb)
    head = "**مقارنة السيناريوهين" + (" على %s**" % la if same_area else "**")
    out = [head]
    if a["type"] == b["type"]:
        out.append("التدخل: %s." % WHAT[a["type"]])
    out += ["• **%s**: %s" % (na, _line(ra)), "• **%s**: %s" % (nb, _line(rb))]
    xa, xb = da["mean_simulated_change_over_area_c"], db["mean_simulated_change_over_area_c"]
    if da.get("n_cells_modified") or db.get("n_cells_modified"):
        if xa is None or xb is None or abs(xa - xb) < 5e-4:
            out.append("على كامل المنطقة النتيجتين متقاربتين جداً." if same_area
                       else "متوسط التغيّر على كامل كل منطقة متقارب جداً.")
        else:
            w = nb if xb < xa else na
            out.append("الأقوى تبريداً على كامل المساحة: **%s**، بفرق %s°م." % (w, _num(abs(xa - xb), 3)))
        mae = 0.96
        if all(abs(x or 0) < mae for x in (da.get("mean_simulated_change_over_treated_c"),
                                           db.get("mean_simulated_change_over_treated_c"))):
            out.append("الفروق أصغر من متوسط خطأ النموذج (%s°م)، فخذها كاتجاه مش كرقم مضمون." % mae)
    return "\n".join(out), True


def _explicit_scope(fr, sel_area_id):
    import geo_service as G
    found = [p["place"] for p in G.find_distinct(fr.raw)]
    pl = [p for p in found if p.get("has_polygon")]
    if len(found) == 1 and len(pl) == 1:
        return {"kind": "place", "place_key": pl[0]["key"]}, pl[0].get("name_ar")
    if found or fr.inside or fr.direction or fr.circle:
        if fr.drawn and sel_area_id and not found:
            return {"kind": "area", "area_id": sel_area_id}, "المنطقة اللي حددتها"
        if found or fr.direction or fr.circle:
            return None, None               # a place we cannot run on: never widened to the city
    if FR.unknown_place(fr):
        return None, None
    return False, None


def handle(text, state, fr, sel_area_id=None, parked=None):
    """None, or {"rewrite": question} / {"text", "status", "runs", "pp"} for the conversation layer."""
    runs = _runs(state)
    last = runs[-1] if runs else None
    in_scn = (state or {}).get("last_intent") in SCN_INTENTS and last is not None
    vals = []
    for a in fr.amounts:
        if a["value"] not in vals:
            vals.append(a["value"])
    asks_cmp = fr.compare or bool(fr.all & _BEST)
    other = fr.why or fr.heat or fr.hpi or fr.cells or fr.air or fr.accident or fr.opening

    # -- two intensities in the message ------------------------------------------------------
    if len(vals) == 2 and (asks_cmp or fr.scenario) and (fr.type or in_scn or parked) \
            and not (fr.why or fr.hpi):
        base = parked or (last if in_scn else None)
        if any(a["percent"] and not a["points"] for a in fr.amounts):
            return None
        scope, label = _explicit_scope(fr, sel_area_id)
        if scope is None:
            return None
        if scope is False:
            scope, label = ((base["scope"], base["label_ar"]) if base
                            else ({"kind": "city"}, "كل منطقة الدراسة"))
        t = fr.type or base["type"]
        lim = FR.LIMITS_PP.get(t, 100.0)
        bad = [v for v in vals if not 0 < v <= lim]
        if bad:
            return {"text": "القيمة %g خارج المدى المسموح لهاد التدخل (أكبر من 0 ولحد %g نقطة مئوية)، "
                            "فما شغّلت المقارنة." % (bad[0], lim), "status": "INVALID_AMOUNT",
                    "intent": "GEO_SCENARIO_INVALID_AMOUNT"}
        pair = [{"type": t, "pp": v, "scope": scope, "label_ar": label} for v in vals]
        txt, ok = compare(*pair)
        return {"text": txt, "status": "OK" if ok else "NO_DATA", "runs": pair if ok else None}

    # -- "compare them" / "which is better" ----------------------------------------------------
    if in_scn and asks_cmp and not vals and not other and (fr.all & _THEM):
        if len(runs) < 2:
            return {"text": "عندي سيناريو واحد بهاي المحادثة (%s، %s). أعطيني قيمة تانية وبقارنلك بينهم."
                            % (WHAT[last["type"]], _pp(last["pp"])),
                    "status": "CLARIFICATION_REQUIRED", "need_amount": last}
        pair = runs[-2:]
        txt, ok = compare(*pair)
        return {"text": txt, "status": "OK" if ok else "NO_DATA", "runs": pair if ok else None}

    # -- the same citywide run with another intensity ------------------------------------------
    if in_scn and last["scope"].get("kind") == "city" and len(vals) == 1 and not other \
            and not fr.type and not fr.compare:
        a = fr.amounts[0]
        if a["percent"] and not a["points"]:
            return None
        rest = [w for w in re.sub(r"[^\w\s]", " ", fr.tn).split() if not re.match(r"^[\d.]+$", w)]
        if rest and all(_FILL.match(w) for w in rest) or not rest and a["points"]:
            return {"rewrite": "لو زدنا %s %g نقاط مئوية بكل عمّان شو بصير؟" % (ASK[last["type"]], a["value"])}
    return None


def record(sid, dash):
    """Keep the last four runs, newest last; the same run asked twice is kept once."""
    if not (dash or {}).get("scenario") or not dash.get("scope"):
        return
    item = {"type": dash["scenario"]["type"], "pp": float(dash["scenario"]["pp"]),
            "scope": dash["scope"], "label_ar": dash.get("label_ar")}
    session_store.push_run(sid, item)
