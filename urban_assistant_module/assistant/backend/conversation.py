# -*- coding: utf-8 -*-
"""Phase 10 - the conversational layer: session memory + contextual references + multi-intent.

It ORCHESTRATES the existing services; it computes nothing of its own.
Every number still comes from heat_retrieval, caption_service (Dynamic World, primary),
cnn_service (secondary) and scenario_service (the heat-website engine).

Routing rule, so nothing regresses: a message that is a plain single-intent question
goes to query_router.answer() exactly as in Phase 9. The composer is used only when the
message refers back to the session, names several cells, or asks for several things at once.
"""
import re

import answer_formatter as af
import arabic_nlp as anlp
import caption_service
import config
import context_resolver as cr
import image_resolver
import intent_classifier
import nlp_gateway
import query_router as qr
import scenario_service
import pending_intent          # Phase 12C: requests waiting on a map selection
import session_store

IMAGES_MAX = 12          # bound the work one message can ask for
IMAGES_FIRST_PAGE = 4    # the rest are behind "عرض المزيد" in the UI

_COORDS = {"map": None}


def _coords():
    """cell_id -> (longitude, latitude), read once from the dataset the assistant already uses.
    Used only to label each image with its own location, so images cannot be mis-associated."""
    if _COORDS["map"] is None:
        try:
            import config
            import pandas as pd
            df = pd.read_csv(config.INTEGRATED_CSV, usecols=["cell_id", "longitude", "latitude"])
            _COORDS["map"] = {int(r.cell_id): (float(r.longitude), float(r.latitude))
                              for r in df.itertuples()}
        except Exception:
            _COORDS["map"] = {}
    return _COORDS["map"]


def _payload(text, *, rows=None, rank_field=None, map_action=None, image_cell=None,
             images=None, images_more=0, intent=None, status=None, session=None,
             context_used=None, extra=None):
    out = {"text": text, "rows": rows or [], "rank_field": rank_field,
           "map": map_action, "image_cell": image_cell,
           "images": images or [], "images_more": int(images_more or 0),
           "intent": intent, "status": status, "session": session,
           "context_used": context_used}
    # Phase 11C: the page needs the area overview and the view menu to render an imagery
    # card instead of a list of bare cell numbers.
    for k, v in (extra or {}).items():
        if v:
            out[k] = v
    return out


# --------------------------------------------------------------------- image blocks
def _image_entry(cid, with_caption):
    """One image + the metadata that ties it to its own cell. Never guesses a source."""
    r = image_resolver.resolve(int(cid))
    lon_lat = _coords().get(int(cid))
    entry = {"cell_id": int(cid),
             "status": r.get("status"),
             "url": f"/api/image/{int(cid)}" if r.get("status") == "OK" else None,
             "source": r.get("source"),
             "dataset": r.get("dataset"),
             "composite_period": r.get("composite_period"),
             "longitude": (round(lon_lat[0], 5) if lon_lat else None),
             "latitude": (round(lon_lat[1], 5) if lon_lat else None),
             "caption_ar": None, "evidence": None}
    # the resolver must be talking about the cell we asked for
    if r.get("cell_id") is not None and int(r["cell_id"]) != int(cid):
        entry["status"] = "MISMATCH"
        entry["url"] = None
    if with_caption and entry["status"] == "OK":
        cap = caption_service.caption_for_cell(int(cid))
        entry["caption_ar"] = cap.get("caption_ar")
        entry["evidence"] = {"status": cap.get("status"),
                             "sources": cap.get("evidence_sources"),
                             "cnn": (cap.get("cnn") or {}).get("status")}
    return entry


# --------------------------------------------------------------------- Arabic sections
def _sec_heat(cells, H):
    lines, got = [], []
    for c in cells:
        r = H.get_lst_by_cell(int(c))
        if r.get("status") == "OK":
            lines.append(f"• الخلية {c}: {af._num(r.get('observed_lst_c'))}°م")
            got.append((int(c), r.get("observed_lst_c")))
        else:
            lines.append(f"• الخلية {c}: ما في قيمة حرارة بالبيانات (الحالة: {r.get('status')})")
    if not lines:
        return None, []
    head = "حرارة سطح الأرض المرصودة (قياس تاريخي، مش حرارة جو):"
    return af.ltr_nums(head + "\n" + "\n".join(lines)) + "\n\n" + af.LST_CAVEAT_AR, got


def _sec_hpi(cells, H):
    lines, got = [], []
    for c in cells:
        r = H.get_hpi_by_cell(int(c))
        if r.get("status") == "OK":
            lines.append(f"• الخلية {c}: {af._num(r.get('hpi_corrected'))} "
                         f"({af.hpi_tier_ar(r.get('hpi_tier'))})")
            got.append((int(c), r.get("hpi_corrected"), r.get("hpi_tier")))
        elif r.get("status") == "NO_DATA":
            lines.append(f"• الخلية {c}: ما في قيمة HPI لأن بيانات السكان مش متوفرة — "
                         "وهاد ما بيعني أولوية منخفضة.")
        else:
            lines.append(f"• الخلية {c}: ما قدرت أجيب قيمة HPI (الحالة: {r.get('status')}).")
    if not lines:
        return None, []
    head = "مؤشر الأولوية الحرارية (HPI) التجريبي:"
    return af.ltr_nums(head + "\n" + "\n".join(lines)) + "\n\n" + af.HPI_CAVEAT_AR, got


def _sec_landcover(cells):
    blocks = []
    for c in cells:
        cap = caption_service.caption_for_cell(int(c))
        blocks.append(af.ltr_nums(f"الخلية {c}:") + af._caption_and_cnn_ar(cap))
    if not blocks:
        return None
    return "الغطاء الأرضي حسب الأدلة المتاحة:\n\n" + "\n\n".join(blocks)


def _sec_compare(cells, H):
    """A side-by-side table of the referenced cells. Values are read, never recomputed."""
    rows = []
    for c in cells:
        lst = H.get_lst_by_cell(int(c))
        hpi = H.get_hpi_by_cell(int(c))
        rows.append({"cell_id": int(c),
                     "lst": lst.get("observed_lst_c") if lst.get("status") == "OK" else None,
                     "hpi": hpi.get("hpi_corrected") if hpi.get("status") == "OK" else None,
                     "tier": af.hpi_tier_ar(hpi.get("hpi_tier")) if hpi.get("status") == "OK" else None})
    return rows


# --------------------------------------------------------------------- scenario follow-up
def _scenario_followup(sid, text, tn, sc, cells_in_msg, H):
    """"شو صار بعد التدخل؟" - re-present the scenario this session actually ran.
    With a cell id, report THAT cell from the engine's own per-cell output; citywide
    numbers are never presented as if they were a single location's result."""
    spec = sc.get("spec") or {}
    stype_ar = af.SC_TYPE_AR.get(spec.get("type"), spec.get("type"))
    pstr = af._sc_params_ar(spec.get("parameters"))
    meta = sc.get("meta") or {}
    head = af.ltr_nums(f"آخر سيناريو شغّلناه بهالمحادثة: {stype_ar} ({pstr}) على كل خلايا عمّان.")

    cells = cells_in_msg or []
    if cells:
        parts = [head]
        for c in cells[:5]:
            det = scenario_service.cell_detail(spec, int(c))
            if det is None:
                parts.append(af.ltr_nums(
                    f"الخلية {c}: ما قدرت أجيب نتيجتها من المحرّك، فما رح أعطيك رقم من عندي."))
            elif not det.get("modified"):
                parts.append(af.ltr_nums(
                    f"الخلية {c}: ما تغيّرت بهالسيناريو — المحرّك ما طبّق عليها التدخّل "
                    f"(مش ضمن الخلايا المؤهّلة). خط الأساس المتوقَّع إلها "
                    f"{af._num(det.get('predicted_baseline_lst_c'))}°م وبقي زي ما هو. "
                    "المتوسط اللي حكيناه قبل هو متوسط على مستوى المدينة، مش نتيجة هاي الخلية."))
            else:
                obs = H.get_lst_by_cell(int(c))
                obs_v = obs.get("observed_lst_c") if obs.get("status") == "OK" else None
                parts.append(af.ltr_nums(
                    f"الخلية {c} بعد التدخّل:\n"
                    f"• الحرارة المرصودة فعلياً: {af._num(obs_v)}°م (قياس، مش نموذج)\n"
                    f"• خط الأساس المتوقَّع: {af._num(det.get('predicted_baseline_lst_c'))}°م\n"
                    f"• المحاكاة بعد التدخّل: {af._num(det.get('simulated_scenario_lst_c'))}°م\n"
                    f"• الفرق: {af._sc_t(det.get('delta_lst_c'))}°م مقابل خط الأساس المتوقَّع."))
        parts.append(af.SC_DISCLAIMER_AR)
        return "\n\n".join(parts), []

    body = af.ltr_nums(
        f"• الخلايا اللي تغيّرت: {af._num(meta.get('n_modified_cells'))}\n"
        f"• متوسط التغيّر بالخلايا المتأثّرة: "
        f"{af._sc_t(meta.get('mean_delta_lst_c_modified_cells'))}°م\n"
        f"• متوسط التغيّر على كل المدينة: "
        f"{af._sc_t(meta.get('mean_delta_lst_c_selected_extent'), 3)}°م")
    tail = ("هاي أرقام على مستوى المدينة كلها. إذا بدك نتيجة خلية معيّنة، اكتبلي رقمها "
            "وبجيبلك قيمتها هي بالذات من المحرّك.")
    return "\n\n".join([head, body, tail, af.SC_DISCLAIMER_AR]), (sc.get("top_cells") or [])


# --------------------------------------------------------------------- the entry point
def _scn_view(gd):
    """What the map needs to show this scenario's layers: type, intensity, place.

    Returned only when the run actually produced an area result, so the page
    never offers a before/after view of a scenario that did not run.
    """
    sp = (gd or {}).get("spec") or {}
    t = str(sp.get("type") or "").strip()
    par = sp.get("parameters") or {}
    pp = next((par[k] for k in ("tree_increase_pp", "roof_reflectance_pp",
                                "pavement_reflectance_pp") if par.get(k) is not None), None)
    if not t or pp is None or t == "custom":
        return None
    # Phase 13: a drawn area has no place key. Without its own id the map showed the whole
    # city's scenario under a question about the drawn area.
    where = (gd or {}).get("place_key") or (gd or {}).get("area_id")
    return {"type": t, "pp": pp, "place": where,
            "label_ar": (gd or {}).get("label_ar"),
            "has_eligible": bool((gd or {}).get("n_cells_modified"))}


# ===================================================== Phase 12C: pending requests
_PM = pending_intent.Matcher(anlp.normalize)


def _pending_from(sid, text, res):
    """Turn a geo_router result that carries a `pending` descriptor into a stored
    pending request. Returns False when there is nothing to park."""
    d = res.get("data") or {}
    pd = d.get("pending")
    if not pd:
        return False
    place = {"name_ar": d.get("name_ar"), "key": d.get("key") or d.get("place_key"),
             "lon": d.get("lon"), "lat": d.get("lat")}
    return pending_intent.make(
        question=text, intent=pd.get("intent"), place=place,
        metric=pd.get("metric"), intervention=pd.get("intervention"),
        scenario_params=pd.get("scenario_params"), missing=pd.get("missing"),
        geo_scope="point", sid=sid)


def _resume_pending(sid, text, state):
    """The user says the area is ready. Resume the parked request - or say plainly
    that no selection has arrived, which is the one thing the old code got wrong by
    answering with a map layer instead.

    Returns a payload, or None when there is nothing pending to resume.
    """
    pr = (state or {}).get("pending_request")
    if not pending_intent.is_live(pr):
        return None
    sel = (state or {}).get("geo_selection")
    ok, why = pending_intent.selection_is_fresh(pr, sel, sid)
    if not ok:
        # NEVER pretend a geometry was received. Say which of the two situations it is.
        if why in ("older_than_request", "other_session"):
            msg = ("التحديد اللي عندي قديم ومش تبع هاد السؤال. ارسم المنطقة من جديد "
                   "واضغط «اعتماد المنطقة» وبكمّل.")
        else:
            msg = ("لسه ما وصلني تحديد المنطقة. ارسمها على الخريطة واضغط "
                   "«اعتماد المنطقة».")
        return _payload(msg, session=sid, intent="SELECTION_MISSING",
                        status="CLARIFICATION_REQUIRED", context_used=True,
                        extra={"actions": _selection_actions(pr),
                               "pending_summary": _pending_summary_ar(pr)})
    return _run_pending(sid, text, pending_intent.attach_selection(pr, sel), state)


_PP_NUM = re.compile(r"(\d+(?:[.,]\d+)?)")


_HERE_WORDS = [anlp.normalize(w) for w in
               ["هون", "هاي المنطقة", "هالمنطقة", "المنطقة هاي", "فيها", "عليها",
                "جواتها", "here", "this area"]]
_AGAIN_PP = [anlp.normalize(w) for w in
             ["لو زدناها", "لو زودناها", "طيب لو", "جرب", "جربي", "خليها", "وكمان",
              "زيدها", "نزيدها", "بدل", "try", "instead"]]


def _hit(tn, bank):
    return any(w and w in tn for w in bank)


def _active_selection(state, explicit=False):
    """A confirmed user-defined geometry this conversation is working over.

    explicit=True: the message itself says "the area I drew", so it wins over a place that
    was discussed in between."""
    sel = (state or {}).get("geo_selection")
    if not sel or not sel.get("version"):
        return None
    if explicit and sel.get("kind") in ("polygon", "radius"):
        return sel
    if (state or {}).get("geo_scope") not in ("polygon", "radius", "user_defined",
                                              "user_defined_polygon"):
        return None
    return sel


def _followup_on_selection(sid, text, tn, state):
    """Answer a follow-up over the area the user already drew, or return None."""
    import query_frame as _QF1
    sel = _active_selection(state, explicit=_QF1.Frame(text).drawn)
    if not sel:
        return None
    # a message that names another place is about THAT place, not this selection
    try:
        import geo_service as _G
        if _G.find_distinct(text):
            return None
    except Exception:
        pass
    pairs, _meta, kind = _pending_cells(sel)
    if not pairs:
        return None
    st_scn = (state or {}).get("scenario") or {}
    prev_spec = st_scn.get("spec") if st_scn.get("user_defined") else None

    # (a) a new intensity for the scenario already run over this area
    import query_frame as _QF
    _fr = _QF.Frame(text)
    m = _fr.amount
    if prev_spec and m and not _fr.cells and (_hit(tn, _AGAIN_PP) or m["points"]):
        val = m["value"]
        stype = _fr.type or prev_spec.get("type") or "trees"
        import frame_router as _FR
        if not 0 < val <= _FR.LIMITS_PP.get(stype, 100.0):
            bad = _FR.scenario({"label_ar": "المنطقة", "key": None}, stype, val)
            session_store.remember(sid, question=text, intent=bad["intent"])
            return _payload(af.presentation(bad)["text"], session=sid, intent=bad["intent"],
                            status=bad["status"], context_used=True)
        if True:
            label = st_scn.get("area_label_ar") or "منطقة الدراسة اللي حددتها"
            pr2 = {"intent": "GEO_AREA_SCENARIO", "intervention": stype,
                   "scenario_params": {"amount_pp": val}, "missing": [],
                   "selection": sel, "selection_status": "confirmed",
                   "place_name_ar": None, "question": text}
            return _run_pending_scenario(sid, text, pr2, pairs, label, _meta)

    # (a2) a NEW scenario question while an area is selected: run it on that area.
    # Without this the question fell through to the citywide scenario path, which is a
    # different quantity entirely - a city average, not this neighbourhood.
    import geo_router as _gr0
    _pd = None
    try:
        _pd = _gr0.pending_for(tn, text, {"name_ar": None, "key": None,
                                          "lon": None, "lat": None})
    except Exception:
        _pd = None
    if _pd and _pd.get("intent") == "GEO_AREA_SCENARIO":
        label = (st_scn.get("area_label_ar") if prev_spec else None) \
            or "منطقة الدراسة اللي حددتها"
        pr2 = {"intent": "GEO_AREA_SCENARIO",
               "intervention": _pd.get("intervention") or "trees",
               "scenario_params": dict(_pd.get("scenario_params") or {}),
               "missing": list(_pd.get("missing") or []),
               "selection": sel, "selection_status": "confirmed",
               "place_name_ar": None, "question": text}
        if pr2["scenario_params"].get("amount_pp") is None:
            session_store.remember(sid, question=text,
                                   intent="SCENARIO_NEEDS_INTENSITY",
                                   pending_request=pr2)
            return _payload("تمام، المنطقة محددة. " + _ask_amount_ar(pr2.get("intervention")),
                            session=sid, intent="SCENARIO_NEEDS_INTENSITY",
                            status="CLARIFICATION_REQUIRED", context_used=True,
                            extra={"actions": _intensity_actions(pr2)})
        return _run_pending_scenario(sid, text, pr2, pairs, label, _meta)

    # (b) a metric / statistics question about "here"
    import geo_router as _gr
    asks_metric = (_hit(tn, _HERE_WORDS) or _fr.heat or _fr.hpi or "مساحه" in _fr.all
                   or _gr.metric_intent(tn) is not None
                   or any(w in tn for w in ("حراره", "اولويه", "hpi", "غطاء", "نباتي",
                                            "اشجار", "مبني")))
    if not asks_metric:
        return None
    return _selection_stats(sid, text, tn, sel)


def _selection_stats(sid, text, tn, sel, ack=False):
    """Statistics over a confirmed user-drawn area, or None if they cannot be computed.

    ack=True prefixes a receipt line. It is used when the user only says they drew the
    area ("رسمتها"): the honest reply is that it arrived, followed by what it contains.
    """
    pairs, _meta, kind = _pending_cells(sel)
    if not pairs:
        return None
    import geo_router as _gr
    out = _agg(pairs, "منطقة الدراسة اللي حددتها", kind, _meta)
    if out.get("status") != "OK":
        return None
    out["user_defined_area"] = True
    out["focus_metric"] = _gr.metric_intent(tn)
    res = {"intent": "GEO_SELECTION_STATS", "status": "OK", "data": out}
    session_store.remember(sid, question=text, intent="GEO_SELECTION_STATS",
                           geo_selection=sel)
    pl = _geo_payload(sid, text, res, context_used=True)
    if ack and pl.get("text"):
        pl["text"] = "وصلني التحديد ✓\n" + pl["text"]
    return pl


def _intensity_reply(tn, pr, raw=None):
    """Is this message the missing intensity for a parked request? Returns a runner."""
    if not pending_intent.is_live(pr):
        return None
    import frame_router as FR
    import query_frame as QF
    miss = pr.get("missing") or []
    sel0 = pr.get("selection") or {}
    fr = QF.Frame(raw if raw is not None else tn)
    if sel0.get("kind") == "place" and miss:
        # parked over a VERIFIED place: complete it there, whichever part was missing
        import geo_service as _G
        if _G.find_distinct(raw or tn) or fr.why or fr.heat or fr.hpi or fr.compare:
            return None                                 # a new question, not the missing part
        stype = fr.type or pr.get("intervention")
        amt = (fr.amount["value"] if fr.amount
               else (pr.get("scenario_params") or {}).get("amount_pp"))
        if not fr.amount and not fr.type:
            return None
        pts = not (fr.amount and fr.amount["percent"] and not fr.amount["points"])

        def _place(sid, text, state):
            a = FR.area_of_place(_G.by_key(sel0["place_key"]))
            return _scenario_payload(sid, text, FR.scenario(a, stype, amt, pts))
        return _place
    if "intensity" not in miss:
        return None
    if fr.why or fr.heat or fr.hpi or fr.cells:
        return None
    if (pr.get("selection_status") != "confirmed") and not pr.get("selection"):
        return None
    if not fr.amount:
        return None
    # The project's own unit rule: the engine works in percentage POINTS, and a
    # relative percent is a different quantity. "نقاط" / "نقطة" makes it explicit; a
    # bare number answering our own question inherits the unit we asked in.
    val = fr.amount["value"]
    lim = FR.LIMITS_PP.get(pr.get("intervention") or "trees", 100.0)
    if not 0 < val <= lim:
        # refused by name; never rounded into range and never dropped to another route
        bad = FR.scenario({"label_ar": _user_area_label(pr), "key": None},
                          pr.get("intervention") or "trees", val)

        def _refuse(sid, text, state):
            session_store.remember(sid, question=text, intent=bad["intent"])
            return _payload(af.presentation(bad)["text"], session=sid, intent=bad["intent"],
                            status=bad["status"], context_used=True,
                            extra={"actions": _intensity_actions(pr)})
        return _refuse
    pct_only = ("بالميه" in tn or "بالمئه" in tn or "%" in tn or "بالمايه" in tn)
    points = ("نقط" in tn or "نقاط" in tn or "نقطه" in tn or "point" in tn)
    if pct_only and not points:
        def _ask_unit(sid, text, state):
            session_store.remember(sid, question=text, intent="GEO_SCENARIO_UNIT_AMBIGUOUS")
            return _payload(
                "قصدك %g نقاط مئوية تنضاف على نسبة الغطاء الحالية، ولا زيادة %g بالمئة "
                "من قيمتها الحالية؟ التنتين مش نفس الشي، والمحرّك بيشتغل بالنقاط المئوية."
                % (val, val), session=sid, intent="GEO_SCENARIO_UNIT_AMBIGUOUS",
                status="CLARIFICATION_REQUIRED", context_used=True)
        return _ask_unit

    def _run(sid, text, state):
        pr2 = dict(pr)
        pr2["scenario_params"] = dict(pr2.get("scenario_params") or {})
        pr2["scenario_params"]["amount_pp"] = val
        pr2["missing"] = [x for x in (pr2.get("missing") or []) if x != "intensity"]
        sel = pr2.get("selection") or (state or {}).get("geo_selection")
        pr2["selection"] = sel
        pairs, _meta, _k = _pending_cells(sel or {})
        if not pairs:
            return _payload("ضاع تحديد المنطقة. ارسمها من جديد واضغط «اعتماد المنطقة».",
                            session=sid, intent="SELECTION_MISSING",
                            status="CLARIFICATION_REQUIRED", context_used=True)
        return _run_pending_scenario(sid, text, pr2, pairs, _user_area_label(pr2), _meta)
    return _run


def resume_after_selection(sid, state=None):
    """Called by the map when a selection is CONFIRMED, not by a typed message.

    This is what makes the drawing itself continue the conversation: the user draws,
    presses «اعتماد المنطقة», and the original question is answered - no retyping.
    Returns the reply payload, or None when nothing was waiting.
    """
    st = state or session_store.get(sid)
    pr = (st or {}).get("pending_request")
    if not pending_intent.is_live(pr):
        return None
    sel = (st or {}).get("geo_selection")
    ok, _why = pending_intent.selection_is_fresh(pr, sel, sid)
    if not ok:
        return None
    # Phase 13: same after-care as a typed question, so the dashboard follows the drawn area
    return _with_dash(_run_pending(sid, pr.get("question") or "",
                                   pending_intent.attach_selection(pr, sel), st))


def _pending_cells(sel):
    """The study cells under a confirmed selection: (pairs, meta, kind).

    Phase 13: one exact intersection for every kind of selection. `meta` carries the
    coverage accounting, or - when there is nothing to compute on - the explicit reason,
    so the reply can say WHICH problem it is instead of a generic "no data".
    """
    import selection_geometry as SG
    kind = (sel or {}).get("kind")
    if kind not in ("polygon", "radius", "place"):
        return [], {}, None
    name = {"polygon": "user_defined_polygon", "radius": "radius",
            "place": "verified_polygon"}[kind]
    try:
        r = SG.select(kind, ring=sel.get("ring"), holes=sel.get("holes"), lon=sel.get("lon"),
                      lat=sel.get("lat"), radius_m=sel.get("radius_m"),
                      place_key=sel.get("place_key"))
    except SG.SelectionError as e:
        return [], {"location_status": e.status, "reason_ar": e.reason_ar,
                    "coverage": getattr(e, "coverage", None)}, name
    return r["pairs"], {"coverage": r["coverage"], "radius_m": r.get("radius_m"),
                        "geometry_repaired": r.get("repaired")}, name


def _agg(pairs, label, kind, meta):
    """Aggregate a selection with exact weights and its coverage attached."""
    import geo_service as G
    out = G.aggregate(pairs, label, kind or "user_defined",
                      weight_basis=("exact_polygon" if kind == "verified_polygon"
                                    else "exact_selection"),
                      coverage=(meta or {}).get("coverage"))
    out["geometry_repaired"] = bool((meta or {}).get("geometry_repaired"))
    return out


def _run_pending(sid, text, pr, state):
    """Run the parked request against the confirmed geometry, and clear it."""
    sel = pr.get("selection") or {}
    pairs, meta, kind = _pending_cells(sel)
    label = sel.get("label_ar") or _user_area_label(pr)
    if not pairs:
        session_store.remember(sid, question=text, intent="SELECTION_EMPTY",
                               pending_request=False)
        return _payload(
            meta.get("reason_ar") or
            ("المنطقة اللي حددتها ما بتقاطع مع أي خلية من خلايا الدراسة، فما بقدر "
             "أحسب عليها. جرّب تحديد منطقة تانية جوّا عمّان."),
            session=sid, intent="SELECTION_EMPTY", status="NO_DATA", context_used=True,
            extra={"actions": _selection_actions(pr)})

    if pr.get("intent") == "GEO_AREA_SCENARIO":
        params = pr.get("scenario_params") or {}
        pp = params.get("amount_pp")
        if pp is None:
            # TASK 5: the area is settled, the intensity is not. Ask ONCE, with the
            # options the engine actually supports - and keep the geometry.
            session_store.remember(sid, question=text, intent="SCENARIO_NEEDS_INTENSITY",
                                   pending_request=pr)
            return _payload("تمام، حددنا المنطقة. " + _ask_amount_ar(pr.get("intervention")),
                            session=sid, intent="SCENARIO_NEEDS_INTENSITY",
                            status="CLARIFICATION_REQUIRED", context_used=True,
                            extra={"actions": _intensity_actions(pr),
                                   "pending_summary": _pending_summary_ar(pr)})
        return _run_pending_scenario(sid, text, pr, pairs, label, meta)

    # Phase 13: a parked "where is it hottest", "why" or share question is answered as asked,
    # not with the area's general statistics
    import frame_router as _FR
    _res0 = _FR.area_answer({"label_ar": label, "pairs": pairs, "coverage": meta.get("coverage"),
                             "selection": kind, "key": None}, pr.get("metric"),
                            pr.get("question") or "")
    if _res0 is not None:
        session_store.remember(sid, question=text, intent=_res0["intent"],
                               geo_scope=(kind or "user_defined"), geo_selection=sel)
        return _geo_payload(sid, text, _res0, context_used=True)

    # a metric / statistics question over the drawn area
    out = _agg(pairs, label, kind, meta)
    if out.get("status") != "OK":
        session_store.remember(sid, question=text, intent="SELECTION_EMPTY",
                               pending_request=False)
        return _payload("ما قدرت أحسب على هاد التحديد.", session=sid,
                        intent="SELECTION_EMPTY", status="NO_DATA", context_used=True)
    out["user_defined_area"] = True
    out["answered_question"] = pr.get("question")
    out["focus_metric"] = pr.get("metric")
    res = {"intent": "GEO_SELECTION_STATS", "status": "OK", "data": out}
    session_store.remember(sid, question=text, intent="GEO_SELECTION_STATS",
                           geo_scope=(kind or "user_defined"), geo_selection=sel,
                           pending_request=False)
    return _geo_payload(sid, text, res, context_used=True)


def _run_pending_scenario(sid, text, pr, pairs, label, meta=None):
    """The scenario the user originally asked for, over the area they drew."""
    import scenario_spatial
    pp = float((pr.get("scenario_params") or {}).get("amount_pp"))
    stype = pr.get("intervention") or "trees"
    if stype == "trees":
        params = {"tree_increase_pp": pp}
    elif stype == "cool-roofs":
        params = {"roof_reflectance_pp": pp, "treated_fraction_pct": 100.0,
                  "data_mode": "standard", "prioritize_hottest_20pct": False}
    else:
        params = {"pavement_reflectance_pp": pp, "treated_fraction_pct": 100.0,
                  "prioritize_hottest_20pct": False}
    weights = {int(c): float(m2) for c, m2 in pairs}
    r = scenario_spatial.run_for_cells(weights, {"type": stype, "parameters": params},
                                       label, selection_kind="user_defined",
                                       coverage=(meta or {}).get("coverage"))
    if r.get("status") != "OK":
        session_store.remember(sid, question=text, intent="GEO_SCENARIO_UNAVAILABLE",
                               pending_request=False)
        return _payload(r.get("reason_ar") or "ما قدرت أشغّل السيناريو على هاي المنطقة.", session=sid,
                        intent="GEO_SCENARIO_UNAVAILABLE", status=r.get("status"),
                        context_used=True)
    r["user_defined_area"] = True
    import area_registry
    _sel_now = pr.get("selection") or {}
    r["area_id"] = area_registry.put(_sel_now, label)
    r["answered_question"] = pr.get("question")
    res = {"intent": "GEO_AREA_SCENARIO", "status": "OK", "data": r}
    # keep the geometry so "طيب لو زدناها 6 نقاط؟" runs on the SAME area
    keep = dict(pr); keep["selection_status"] = "confirmed"
    session_store.remember(sid, question=text, intent="GEO_AREA_SCENARIO",
                           geo_scope="user_defined", geo_selection=pr.get("selection"),
                           scenario={"spec": {"type": stype, "parameters": params},
                                     "area_label_ar": label, "user_defined": True},
                           pending_request=keep)
    return _geo_payload(sid, text, res, context_used=True)


def _park_incomplete(sid, text, res):
    """A pending request for a scenario whose place is known and whose amount/type is not."""
    d = res.get("data") or {}
    miss = {"GEO_SCENARIO_NEEDS_AMOUNT": ["intensity"], "GEO_SCENARIO_UNIT_AMBIGUOUS": ["intensity"],
            "GEO_SCENARIO_INVALID_AMOUNT": ["intensity"],
            "GEO_SCENARIO_NEEDS_TYPE": ["intervention"]}.get(res.get("intent"))
    if not miss or not d.get("place_key"):
        return False
    if miss == ["intervention"] and d.get("value") is None:
        miss = ["intervention", "intensity"]
    pr = pending_intent.make(question=text, intent="GEO_AREA_SCENARIO",
                             place={"name_ar": d.get("name_ar"), "key": d["place_key"]},
                             intervention=d.get("type"), missing=miss, geo_scope="place", sid=sid,
                             scenario_params=({"amount_pp": d["value"]}
                                              if miss == ["intervention"] else {}))
    pr["selection"] = {"kind": "place", "place_key": d["place_key"], "version": 0}
    pr["selection_status"] = "confirmed"
    return pr


def _scenario_payload(sid, text, res):
    """Render a scenario over a named place and remember it (or park what is missing).

    Phase 13: a scenario that only lacks its amount or its type is parked with the place, so
    "3 نقاط" or "تشجير" as the next message completes it."""
    pres = af.presentation(res)
    gd = res.get("data") or {}
    if res.get("status") == "OK":
        # geo_place is a PLACE RECORD, not a key string. Storing the bare key
        # here made _geo_of() raise on the next turn, the follow-up resolver was
        # skipped by its own except-guard, and "طيب جرب 6 نقاط مئوية" fell through
        # to OUT_OF_SCOPE with no sign that anything had gone wrong.
        _gp = None
        if gd.get("place_key"):
            try:
                import geo_service as _GS
                _g = _GS.by_key(gd["place_key"])
                if _g:
                    _gp = {"key": _g["key"], "name_ar": _g["name_ar"],
                           "level": _g["kind"], "has_polygon": _g["has_polygon"],
                           "lon": _g.get("lon"), "lat": _g.get("lat")}
            except Exception:
                _gp = None
        session_store.remember(
            sid, question=text, intent=res["intent"],
            geo_place=_gp, geo_scope="place",
            cells=[int(c["cell_id"]) for c in (gd.get("top_cooling_cells") or [])] or None,
            cells_origin="scenario_top",
            cells_label_ar="أكثر الخلايا استفادة من السيناريو داخل المنطقة",
            scenario={"spec": gd.get("spec"), "meta": gd.get("scenario_meta"),
                      "top_cells": gd.get("top_cooling_cells") or [],
                      "scope": "place", "place_key": gd.get("place_key"),
                      "place_name_ar": gd.get("label_ar")},
            pending_offer=False)
    else:
        _park = _park_incomplete(sid, text, res)
        # Phase 12C TASK 3. This is the branch the Umm Al-Hiran question took,
        # and it used to remember NOTHING about what had been asked - which is
        # why "رسمت حدوده ع الخريطة" had no request left to resume. Park it.
        session_store.remember(
            sid, question=text, intent=res["intent"],
            geo_place=({"key": gd.get("key"), "name_ar": gd.get("name_ar"),
                        "level": gd.get("kind"), "has_polygon": False,
                        "lon": gd.get("lon"), "lat": gd.get("lat")}
                       if gd.get("name_ar") and gd.get("lon") is not None else None),
            pending_request=(_pending_from(sid, text, res)
                             if gd.get("pending") else _park),
            pending_offer=False)
    _pr_now = (session_store.get(sid) or {}).get("pending_request")
    return _payload(pres["text"], map_action=_map_from(pres.get("map_button")),
                    session=sid, intent=res["intent"], status=res["status"],
                    extra={"place_key": gd.get("place_key"),
                           "scenario_area": gd.get("label_ar"),
                           # Phase 12B TASK 4: enough for the page to draw the
                           # before/after layers for exactly THIS scenario.
                           "scenario_view": _scn_view(gd),
                           # Phase 12C TASK 2: buttons instead of a paragraph
                           # of GIS instructions.
                           "actions": (_selection_actions(_pr_now)
                                       if gd.get("offer_tools") else
                                       _intensity_actions(_pr_now) if _pr_now and "intensity"
                                       in (_pr_now.get("missing") or []) else None),
                           "pending_summary": _pending_summary_ar(_pr_now)})


def _user_area_label(pr):
    """TASK 6: a drawn area is a user-defined study area, never a neighbourhood."""
    nm = pr.get("place_name_ar")
    return ("منطقة الدراسة اللي حددتها حوالي «%s»" % nm) if nm else "منطقة الدراسة اللي حددتها"


def _ask_amount_ar(stype):
    return {"cool-roofs": "قديش بدك نزيد انعكاسية الأسطح؟ (بالنقاط المئوية)",
            "pavement": "قديش بدك نزيد انعكاسية الرصف؟ (بالنقاط المئوية، وهاد سيناريو استكشافي)"
            }.get(stype, "قديش بدك نزيد الغطاء الشجري؟")


def _intensity_actions(pr):
    """Only intensities the engine is actually tested at are offered as one-click."""
    if (pr or {}).get("intervention") in ("cool-roofs", "pavement"):
        return [{"id": "pp_20", "label_ar": "20 نقطة مئوية", "value_pp": 20.0},
                {"id": "pp_custom", "label_ar": "قيمة مخصصة", "value_pp": None}]
    try:
        ref = list(scenario_service.status().get("reference_tested_pp") or [3.0, 6.0])
    except Exception:
        ref = [3.0, 6.0]
    acts = [{"id": "pp_%g" % v, "label_ar": "%g نقاط مئوية" % v, "value_pp": v}
            for v in ref]
    acts.append({"id": "pp_custom", "label_ar": "قيمة مخصصة", "value_pp": None})
    if len(ref) >= 2:
        acts.append({"id": "pp_compare", "label_ar": "قارنلي بين %g و%g" % (ref[0], ref[1]),
                     "compare": [ref[0], ref[1]]})
    return acts


def _selection_actions(pr):
    """The clickable Arabic buttons that replace a paragraph of GIS instructions."""
    return [
        {"id": "draw_polygon", "label_ar": "ارسم حدود المنطقة", "tool": "poly"},
        {"id": "draw_circle", "label_ar": "حدد دائرة", "tool": "radius"},
        {"id": "pick_point", "label_ar": "اختر موقعاً", "tool": "pick"},
        {"id": "cancel", "label_ar": "إلغاء", "tool": "cancel"},
    ]


def _pending_summary_ar(pr):
    """One short line naming what is still waiting, for the UI to show as a chip."""
    if not pr:
        return None
    what = {"GEO_AREA_SCENARIO": "سيناريو", "GEO_SELECTION_METRIC": "تحليل"}.get(
        pr.get("intent"), "طلب")
    kind = {"trees": "تشجير", "cool-roofs": "أسطح عاكسة",
            "pavement": "رصف عاكس"}.get(pr.get("intervention") or "", "")
    where = pr.get("place_name_ar") or ""
    bits = [b for b in (what, kind, ("بـ" + where) if where else "") if b]
    return " · ".join(bits) if bits else None


def _also_asked(text, res):
    """Two measurements asked about one place in one message: the one the answer left out."""
    d, intent = res.get("data") or {}, res.get("intent")
    key = d.get("place_key") or d.get("key")
    if res.get("status") != "OK" or intent not in ("GEO_PLACE_STATS", "GEO_AREA_METRIC", "GEO_PRIORITY_SHARE"):
        return ""
    import geo_service as _G
    import query_frame as _QF
    if not key:
        ps = [p for p in (d.get("places") or d.get("groups") or d.get("areas") or []) if isinstance(p, dict)]
        found = [f["place"] for f in _G.find_distinct(text) if f["place"]["has_polygon"]]
        if len(ps) > 1 or len(found) != 1:
            return ""
        key = found[0]["key"]
    fr = _QF.Frame(text)
    st = _G.place_stats(key) or {}
    if st.get("status") != "OK":
        return ""
    out = []
    if fr.heat and intent != "GEO_PLACE_STATS" and st.get("mean_observed_lst_c") is not None:
        out.append("متوسط حرارة سطح الأرض: %.2f°م" % st["mean_observed_lst_c"])
    if fr.hpi and not fr.share and intent != "GEO_PLACE_STATS" and st.get("mean_hpi_corrected") is not None:
        out.append("متوسط مؤشر الأولوية الحرارية: %.2f من 100" % st["mean_hpi_corrected"])
    if fr.share and intent == "GEO_AREA_METRIC" and st.get("high_priority_area_pct") is not None:
        out.append("نسبة المساحة عالية الأولوية: %.2f٪" % st["high_priority_area_pct"])
    if fr.tree_share and (intent != "GEO_AREA_METRIC" or d.get("metric") != "tree_fraction_observed"):
        t = _G.tree_pct(key)
        if t is not None:
            out.append("الغطاء الشجري: %.2f٪ من المساحة (ESA WorldCover 2021)" % t)
    if not out:
        return ""
    return "**وكمان سألت عن «%s»:**\n" % (_G.by_key(key) or {}).get("name_ar", "") + "\n".join("• " + af.ltr_nums(x) for x in out)


def _geo_payload(sid, text, res, context_used=False):
    """Render a geographic result and PERSIST what it establishes about the conversation.

    Everything a later turn may need lives here: the resolved place, the scope, the cells
    just shown, and whatever the assistant is still waiting for.
    """
    pres = af.presentation(res)
    try:
        _also = _also_asked(text, res)
    except Exception:
        _also = ""
    if _also:
        _t, _m, _d = (pres["text"] or "").partition("<<<DETAILS")
        pres["text"] = _t.rstrip() + "\n\n" + _also + (("\n\n" + _m + _d) if _m else "")
    d = res.get("data") or {}
    intent = res.get("intent")
    rows, rf = _rows_for(res)
    if not rows and d.get("rows"):
        rows, rf = d["rows"], d.get("rank_field") or "lst"
    imgs = []
    for cid in (d.get("image_cells") or [])[:IMAGES_MAX]:
        imgs.append(_image_entry(int(cid), with_caption=True))

    place = None
    if d.get("place_key") or d.get("key"):
        k = d.get("place_key") or d.get("key")
        g = None
        try:
            import geo_service as _G
            g = _G.by_key(k)
        except Exception:
            pass
        if g:
            place = {"key": g["key"], "name_ar": g["name_ar"], "level": g["kind"],
                     "has_polygon": g["has_polygon"], "lon": g.get("lon"), "lat": g.get("lat")}
    # Phase 12: a comparison, a priority share or a metric question puts TWO places on
    # the table. Remember both, so "بكل وحدة" in the next message means those two.
    ckeys = None
    if intent in ("GEO_PLACE_COMPARE", "GEO_PRIORITY_SHARE", "GEO_METRIC_AMBIGUOUS",
                  "GEO_WHY", "GEO_AREA_METRIC"):
        def _k(seq):
            # places may be dicts (priority share) or bare names (the ambiguity prompt)
            return [x.get("key") for x in (seq or []) if isinstance(x, dict) and x.get("key")]
        ckeys = (_k(d.get("places")) or _k(d.get("groups"))
                 or list(d.get("place_keys") or []))
        ckeys = [k for k in ckeys if k] or None

    need = False
    if intent == "GEO_NEED_PLACE":
        need = {"need": d.get("need") or "place", "for": d.get("for") or "image"}

    # Phase 12D fix: the parked request is built once, so the same object is both stored
    # and offered to the user. Before this, a plain question ("درجة الحرارة بالبلد") was
    # parked correctly but the reply - which tells the user to draw the area - carried
    # no draw buttons: Phase 12C attached them only on the scenario route.
    _pr_new = _pending_from(sid, text, res) if d.get("pending") else False

    _rk = None
    if res.get("status") == "OK" and intent == "GEO_TOP_PLACES":
        _rk = {"kind": "places", "level": d.get("level"), "metric": d.get("metric"), "n": len(d.get("ranked") or []),
               "top": [x.get("key") for x in (d.get("ranked") or [])[:3]]}
    elif res.get("status") == "OK" and intent == "GEO_PLACE_CELLS" and d.get("how") in ("hottest", "coolest", "priority"):
        _st0 = session_store.peek(sid) or {}
        _rk = {"kind": "cells", "metric": "hpi" if d["how"] == "priority" else "lst", "n": len(d.get("cells") or []),
               "scope": ({"kind": "place", "place_key": d["place_key"]} if d.get("place_key") else
                         {"kind": "area"} if (_st0.get("geo_selection") or {}).get("version") else {"kind": "city"})}
    session_store.remember(
        sid, question=text, intent=intent, geo_compare_keys=ckeys, ranking=_rk,
        metric=("tree" if intent == "GEO_AREA_METRIC" and d.get("metric") == "tree_fraction_observed" else None),
        cells=[int(c) for c in (d.get("cells") or [])][:12] or None,
        cells_origin=("place_selection" if d.get("cells") else None),
        cells_label_ar=(("%s — %s" % (d.get("name_ar") or "", d.get("method_ar") or ""))
                        if d.get("cells") else None),
        geo_place=(place or None), geo_scope=("place" if place else None),
        pending_need=(need if need else False),
        # Phase 12C TASK 3. A geographic answer that could not be given because the
        # area has no verified boundary now PARKS the original request instead of
        # dropping it. Anything else clears a stale one, so a pending request can
        # never outlive the question that created it.
        pending_request=_pr_new,
        # a parked SCENARIO waits for a drawn area; a bare "يلا" must resume it, not accept a
        # circle-statistics offer made in the same breath
        pending_offer=(False if (_pr_new and _pr_new.get("intent") == "GEO_AREA_SCENARIO")
                       else (pres.get("offer") or False)))
    return _payload(pres["text"], rows=rows, rank_field=rf,
                    map_action=_map_from(pres.get("map_button")),
                    image_cell=pres.get("image_cell"), images=imgs, session=sid,
                    intent=intent, status=res.get("status"), context_used=context_used,
                    extra={"scenario_view": (_scn_view(d) if intent == "GEO_AREA_SCENARIO" else None),
                           "overview": d.get("overview"), "views": d.get("views"),
                           "place_key": d.get("place_key"),
                           "image_cells": [int(c) for c in (d.get("cells") or [])][:12],
                           "cells_method_ar": d.get("method_ar"),
                           "place_name_ar": d.get("name_ar") or d.get("label_ar"),
                           "actions": (_selection_actions(_pr_new)
                                       if (_pr_new or d.get("offer_tools")) else None),
                           "pending_summary": (_pending_summary_ar(_pr_new)
                                               if _pr_new else None)})


def _dash_scope(out, st):
    """What the analytics dashboard should show after this answer: the same area, the same
    comparison, the same scenario. Nothing is guessed - only what the answer was about."""
    I = str(out.get("intent") or "")
    m = out.get("map") or {}
    sel = (st or {}).get("geo_selection")
    sv = out.get("scenario_view")
    if I == "GEO_AREA_SCENARIO" and sv:
        w = sv.get("place")
        sc = ({"kind": "area", "area_id": w} if str(w or "").startswith("area:")
              else {"kind": "place", "place_key": w} if w else {"kind": "city"})
        return {"scope": sc, "scenario": {"type": sv["type"], "pp": sv["pp"]}}
    if I == "SCENARIO_RUN" and out.get("status") == "OK":
        sp = (((st or {}).get("scenario") or {}).get("spec")) or {}
        if (sp.get("scope") or "all") == "all":
            v = _scn_view({"spec": sp})
            if v:
                return {"scope": {"kind": "city"}, "scenario": {"type": v["type"], "pp": v["pp"]}}
        return None
    keys = [k for k in (m.get("place_keys") or []) if k]
    if I in ("GEO_PLACE_COMPARE", "GEO_WHY", "GEO_PRIORITY_SHARE") and len(keys) >= 2:
        return {"compare": [{"kind": "place", "place_key": k} for k in keys[:4]]}
    if I.startswith("GEO_SELECTION") and sel and sel.get("kind") in ("polygon", "radius"):
        import area_registry
        aid = area_registry.put(sel, sel.get("label_ar"))
        return {"scope": {"kind": "area", "area_id": aid}}
    if I.startswith("GEO_") and out.get("status") == "OK" and (m.get("place_key") or len(keys) == 1
                                                               or (I == "GEO_PLACE_CELLS" and out.get("place_key"))):
        return {"scope": {"kind": "place", "place_key": m.get("place_key") or (keys[0] if keys else out["place_key"])}}
    if I in ("CELL_LST", "CELL_HPI", "CELL_OVERVIEW") and out.get("status") == "OK":
        c = ((st or {}).get("cells") or [None])[0]
        if c:
            return {"scope": {"kind": "cell", "cell_id": int(c)}}
    return None


def _with_dash(out):
    """Attach what the dashboard should show, and remember a scenario run for "compare them"."""
    try:
        d = out.get("dash") or _dash_scope(out, session_store.peek(out.get("session")))
        if d:
            out["dash"] = d
            if d.get("scenario") and out.get("intent") != "SCENARIO_COMPARE":
                import scenario_compare
                scenario_compare.record(out.get("session"), d)
    except Exception:
        import sys
        import traceback
        sys.stderr.write("DASH SCOPE ERROR\n" + traceback.format_exc())
    return out


def ask(text, session_id=None):
    sid = session_id or session_store.new_id()
    out = _ask(text, sid)
    if nlp_gateway.status()["connected"]:       # Phase 13: off unless a model was registered
        out = nlp_gateway.after((text or "").strip(), session_store.get(sid), out,
                                lambda q: _ask(q, sid))
    return _with_dash(out)


def _scenario_pair_reply(sid, text, state, fr):
    """Answers about two runs ("compare them", "3 or 6?") and "what about 6?" after a city run."""
    import scenario_compare as SC
    sel = _active_selection(state, explicit=fr.drawn)
    aid = None
    if sel and sel.get("kind") in ("polygon", "radius"):
        import area_registry
        aid = area_registry.put(sel, sel.get("label_ar"))
    # a request parked over a known area, with only the intensity missing
    parked = None
    pr = (state or {}).get("pending_request")
    if pending_intent.is_live(pr) and pr.get("intervention"):
        ps = pr.get("selection") or {}
        if ps.get("kind") == "place" and ps.get("place_key"):
            parked = {"type": pr["intervention"], "label_ar": pr.get("place_name_ar"),
                      "scope": {"kind": "place", "place_key": ps["place_key"]}}
        elif ps.get("kind") in ("polygon", "radius"):
            import area_registry
            parked = {"type": pr["intervention"], "label_ar": ps.get("label_ar"),
                      "scope": {"kind": "area", "area_id": area_registry.put(ps, ps.get("label_ar"))}}
    r = SC.handle(text, state, fr, aid, parked)
    if r is None:
        return None
    if r.get("rewrite"):
        out = _ask(r["rewrite"], sid)
        out["context_used"] = True
        return out
    I = r.get("intent") or "SCENARIO_COMPARE"
    session_store.remember(sid, question=text, intent=I, pending_offer=False)
    extra = {}
    runs = r.get("runs")
    if runs:
        for x in runs:
            session_store.push_run(sid, dict(x, pp=float(x["pp"])))
        last = runs[-1]
        w = last["scope"].get("place_key") or last["scope"].get("area_id")
        extra["scenario_view"] = {"type": last["type"], "pp": last["pp"], "place": w,
                                  "label_ar": last.get("label_ar"), "has_eligible": True}
        if runs[0]["scope"] == last["scope"]:
            extra["dash"] = {"scope": last["scope"],
                             "scenario": {"type": last["type"], "pp": last["pp"]}}
    elif r.get("need_amount"):
        extra["actions"] = _intensity_actions({"intervention": r["need_amount"]["type"]})
    return _payload(r["text"], session=sid, intent=I, status=r["status"], context_used=True,
                    extra=extra)


def _ask(text, session_id=None, whole=False):
    """whole=True: the message has already been written out in full (see message_reader)."""
    sid = session_id or session_store.new_id()
    state = session_store.get(sid)
    text = (text or "").strip()
    if config.GEO_ENABLED and text and not whole:
        import message_reader
        text = message_reader.latin(text).strip()
        if not cr.is_confirmation(text) and not cr.wants_reset(anlp.normalize(text)):
            _full = message_reader.complete(text, state)
            if _full and _full != text:
                out = _ask(_full, sid, whole=True)
                out["context_used"] = True
                return out
    if not text:
        return _payload("اكتبلي سؤالك — مثلاً «شو حرارة سطح الأرض بصويلح؟».", session=sid,
                        intent="CLARIFICATION_REQUIRED", status="CLARIFICATION_REQUIRED")

    tn = anlp.normalize(text)
    # Context fills GAPS; it never overrides a question that already stands on its own.
    # A message the rule engine can answer without a referent (a ranking, a map, a scenario,
    # a named cell) is answered as asked, even if it happens to contain a pronoun.
    probe = intent_classifier.classify(text)
    _NEEDS_CELL = ("CELL_LST", "CELL_HPI", "CELL_OVERVIEW", "SATELLITE_IMAGE_LOOKUP",
                   "LANDCOVER_DESCRIBE")
    self_sufficient = (probe.intent not in ("CLARIFICATION_REQUIRED", "OUT_OF_SCOPE")
                       and not (probe.intent in _NEEDS_CELL and probe.cell_id is None))
    ctx = cr.resolve(text, state)
    # Only the singular forms are ambiguous enough to be a false reference; a plural pronoun
    # ("اعرضهم", "قارن بينهم") always means the cells we just showed, whatever the intent is.
    if (self_sufficient and ctx.get("kind") == "cells" and ctx.get("from_context")
            and probe.intent not in _NEEDS_CELL and cr.reference(tn) == "singular"):
        ctx = {"kind": None}

    # ---- Phase 12C TASK 4: "رسمت حدوده ع الخريطة" ------------------------------------
    # This message used to be answered with "فتحتلك طبقة حرارة سطح الأرض على الخريطة",
    # because it contains the word "الخريطة" and the map-layer branch matched it first.
    # A confirmation that a selection is ready must be read against the PENDING REQUEST
    # and the actual map state, and it must outrank any keyword route. It is checked
    # here, before everything except the explicit reset below it.
    # A bare "يلا" counts as "the area is ready" ONLY when a selection is what we are
    # waiting for and nothing else was offered; otherwise it is the user accepting that
    # other offer, which this branch must not swallow.
    _confirms = _PM.confirms_selection(tn)
    if _confirms and config.GEO_ENABLED:
        # Phase 13. "وين أسخن 3 خلايا بالمنطقة اللي رسمتها؟" SAYS which area and ASKS something.
        # It used to be read as "I have drawn it", and the question itself was dropped.
        import query_frame as _QFc
        _fc = _QFc.Frame(text)
        if _fc.drawn and re.search(r"(?:اللي|يلي) ?(?:انا )?(?:رسمت|حددت|اخترت|ظللت|علمت)", tn) and (
                _fc.heat or _fc.hpi or _fc.type or _fc.sup or _fc.why or _fc.cells or _fc.amounts
                or _fc.pct or _fc.eligible or _fc.start or "مساحه" in _fc.all):
            _confirms = False
    if (not _confirms
            and (_PM.is_bare_go_ahead(tn) or _PM.is_bare_deictic(tn))
            and pending_intent.is_live((state or {}).get("pending_request"))
            and not (state or {}).get("pending_offer")):
        _confirms = True
    if _confirms:
        if pending_intent.is_live((state or {}).get("pending_request")):
            resumed = _resume_pending(sid, text, state)
            if resumed is not None:
                return resumed
        else:
            # Nothing is parked. The user still said they drew something, so answer
            # THAT, honestly - never fall through to the map-layer branch, which used
            # to reply "فتحتلك طبقة حرارة سطح الأرض" because the word الخريطة matched.
            _sel_now = _active_selection(state)
            if _sel_now:
                _onsel0 = _followup_on_selection(sid, text, tn, state)
                if _onsel0 is not None:
                    return _onsel0
                # Phase 12D fix. An area HAS arrived and nothing is parked. This used to
                # fall through to "لسه ما وصلني تحديد المنطقة" - false, and to the user
                # it looked as if the assistant had forgotten the area they just drew.
                # Acknowledge it and report what it contains, as "شو في هون؟" would.
                _ack = _selection_stats(sid, text, tn, _sel_now, ack=True)
                if _ack is not None:
                    return _ack
                session_store.remember(sid, question=text, intent="SELECTION_EMPTY")
                _why = _pending_cells(_sel_now)[1].get("reason_ar") or (
                    "ما قدرت أحسب عليه. جرّب منطقة تانية جوّا عمّان.")
                return _payload(
                    "وصلني التحديد. " + _why,
                    session=sid, intent="SELECTION_EMPTY", status="NO_DATA",
                    context_used=True, extra={"actions": _selection_actions(None)})
            session_store.remember(sid, question=text, intent="SELECTION_MISSING")
            return _payload(
                "لسه ما وصلني تحديد المنطقة. ارسمها على الخريطة واضغط «اعتماد المنطقة»، "
                "وقلّي شو بدك أحسبلك عليها.",
                session=sid, intent="SELECTION_MISSING",
                status="CLARIFICATION_REQUIRED", context_used=bool(state),
                extra={"actions": _selection_actions(None)})

    # ---- Phase 12C TASK 5: the answer to "قديش بدك نزيد؟" --------------------------
    # The area is settled and only the intensity was missing. A bare "3 نقاط مئوية" or
    # "خليها 6" completes the parked request over the SAME geometry - the selection is
    # never thrown away just because a parameter changed.
    # Phase 13: "3 or 6?" names two amounts, so it is a comparison and not the missing amount.
    if config.GEO_ENABLED and not ctx.get("reset"):
        import query_frame as _QF0
        _pair = _scenario_pair_reply(sid, text, state, _QF0.Frame(text))
        if _pair is not None:
            return _pair
    _supplied = _intensity_reply(tn, (state or {}).get("pending_request"), text)
    if _supplied is not None:
        return _supplied(sid, text, state)

    # ---- Phase 13 TASK 8: the whole frame of the question, before any single keyword ---
    if config.GEO_ENABLED and not ctx.get("reset") and not cr.is_confirmation(text):
        import frame_router as _FR
        import query_frame as _QF
        _fr = _QF.Frame(text)
        _sel_fr = _active_selection(state, explicit=_fr.drawn)
        if _fr.drawn and _sel_fr is None and not _confirms:
            session_store.remember(sid, question=text, intent="SELECTION_MISSING")
            return _payload("ما في منطقة مرسومة محفوظة بهاي المحادثة. ارسمها على الخريطة "
                            "واضغط «اعتماد المنطقة».", session=sid, intent="SELECTION_MISSING",
                            status="CLARIFICATION_REQUIRED", context_used=bool(state),
                            extra={"actions": _selection_actions(None)})

        def _sel_area():
            if not _sel_fr:
                return None
            _p, _m, _k = _pending_cells(_sel_fr)
            return ({"label_ar": "منطقة الدراسة اللي حددتها", "pairs": _p,
                     "coverage": _m.get("coverage"), "selection": _k, "key": None}
                    if _p else None)
        # a pronoun that points at CELLS just listed belongs to the cell machinery
        _cells_ref = (ctx.get("kind") in ("cells", "ambiguous") and not _fr.sup and not _fr.why
                      and not _fr.scenario and not _fr.start
                      # "ماركا حرارتها": the pronoun points at the place in the same message
                      and not (cr.reference(tn) == "singular" and _FR.find_places(text)[0]))
        try:
            _fres = (_FR.no_data_subject(text, _fr) if _cells_ref
                     else _FR.answer(text, state, _sel_area, _fr))
        except Exception:
            import sys
            import traceback
            sys.stderr.write("FRAME ERROR\n" + traceback.format_exc())
            _fres = None
        if _fres is not None:
            _i = _fres["intent"]
            if _sel_fr is not None and _i == "GEO_AREA_SCENARIO" and not _fres["data"].get("place_key"):
                _p, _m, _k = _pending_cells(_sel_fr)
                return _run_pending_scenario(
                    sid, text, {"intent": _i, "intervention": _fr.type, "missing": [],
                                "scenario_params": {"amount_pp": _fr.amount["value"]},
                                "selection": _sel_fr, "selection_status": "confirmed",
                                "place_name_ar": None, "question": text},
                    _p, "منطقة الدراسة اللي حددتها", _m)
            if _i in ("GEO_AREA_SCENARIO", "GEO_SCENARIO_INVALID_AMOUNT",
                      "GEO_SCENARIO_UNIT_AMBIGUOUS", "GEO_SCENARIO_NEEDS_TYPE") or (
                    _i == "GEO_SCENARIO_NEEDS_AMOUNT" and _fres["data"].get("place_key")):
                if (_fres["data"].get("place_key") or _fres["data"].get("citywide")
                        or _i == "GEO_SCENARIO_INVALID_AMOUNT"):
                    return _scenario_payload(sid, text, _fres)
                if _i == "GEO_SCENARIO_NEEDS_TYPE":
                    return _scenario_payload(sid, text, _fres)
            elif _i != "GEO_SCENARIO_NEEDS_AMOUNT":
                _d = _fres["data"]
                out = _geo_payload(sid, text, _fres, context_used=not _d.get("read_as_ar")
                                   and bool((state or {}).get("turn")))
                if _sel_fr is not None and _fres["status"] == "OK" and not (
                        _d.get("place_key") or _d.get("key") or _d.get("place_keys") or _d.get("ranked")):
                    # an answer about the drawn area: the dashboard shows that area, and the
                    # area stays the subject of the conversation
                    import area_registry
                    if _sel_fr.get("kind") in ("polygon", "radius"):
                        session_store.remember(sid, geo_scope=_sel_fr["kind"], same_turn=True)
                        out["dash"] = {"scope": {"kind": "area", "area_id": area_registry.put(
                            _sel_fr, _sel_fr.get("label_ar"))}}
                return out

    # ---- Phase 12C TASK 5 + 6: follow-ups over the area already drawn ---------------
    # "طيب لو زدناها 6 نقاط؟" and "شو درجة الحرارة هون؟" must run on the SAME geometry.
    # Only reached when a confirmed user-defined selection is active and the message
    # does not name a different place of its own.
    _onsel = _followup_on_selection(sid, text, tn, state)
    if _onsel is not None:
        return _onsel

    # ---- start over ----
    if ctx.get("reset"):
        # reset() blanks the whole state, so the pending request and any confirmed
        # selection go with it - which is exactly what Phase 12C requires.
        session_store.reset(sid)
        return _payload("تمام، نسيت سياق المحادثة السابق. اسألني من جديد.",
                        session=sid, intent="CONTEXT_RESET", status="OK")

    # ---- a bare "yes"/"no" answering the alternative we offered last turn ----
    # Resolved from state, not guessed: without a pending offer a bare "اعطيني" is answered
    # honestly instead of being routed as if it were a question.
    yn = cr.is_confirmation(text)
    if yn:
        offer = (state or {}).get("pending_offer")
        if yn == "no":
            session_store.remember(sid, question=text, intent="OFFER_DECLINED",
                                   pending_offer=False)
            return _payload("تمام، ما رح أعرضه. اسألني عن إشي تاني وقت ما بدك.",
                            session=sid, intent="OFFER_DECLINED", status="OK",
                            context_used=bool(offer))
        if offer and offer.get("query"):
            out = ask(offer["query"], sid)          # run exactly what was offered
            out["text"] = ("تمام — " + offer.get("label_ar", "اللي عرضته عليكي")
                           + ":\n\n" + (out.get("text") or ""))
            out["context_used"] = True
            out["resolved_offer"] = offer.get("label_ar")
            return out
        return _payload("ما في اقتراح معلّق أردّ عليه. تقدر تسألني مثلاً: "
                        "«شو حرارة الخلية 71198؟» أو «وين أعلى 5 خلايا حرارة؟»",
                        session=sid, intent="CLARIFICATION_REQUIRED",
                        status="CLARIFICATION_REQUIRED", context_used=False)

    # ---- Phase 11C: resolve against the conversation's GEOGRAPHIC context ----
    # "اعطيني صورة" after asking about صويلح means صويلح, and "لصويلح" answers the question
    # we just asked. A message that names a cell id, or that the engine can answer on its
    # own, never reaches here.
    if config.GEO_ENABLED and not getattr(probe, "cell_id", None):
        try:
            import geo_router as _gr
            # "بكل عمّان" names its own scope: the remembered place must not take it over
            gres = (None if probe.intent == "SCENARIO_RUN" and _gr._has(tn, _gr._CITYWIDE)
                    else _gr.followup(text, state, probe))
        except Exception:
            gres = None
        if gres is not None:
            return _geo_payload(sid, text, gres, context_used=True)

    # ---- a back-reference with nothing to refer to: ask, never guess ----
    if ctx.get("kind") == "ambiguous":
        return _payload(ctx["ask_ar"], session=sid, intent="CLARIFICATION_REQUIRED",
                        status="CLARIFICATION_REQUIRED", context_used=False)

    H = qr.hr()
    cells = [int(c) for c in (ctx.get("cells") or [])]
    from_context = bool(ctx.get("from_context"))
    asp = cr.aspects(tn)

    # ---- "شو صار بعد التدخل؟" ----
    if ctx.get("kind") == "scenario":
        # only cells named in THIS message scope the follow-up; the remembered referent set
        # must not be mistaken for "the cells the user just asked about"
        in_msg = [int(c) for c in (ctx.get("cells_in_message") or [])]
        txt, top = _scenario_followup(sid, text, tn, ctx["scenario"], in_msg, H)
        ma = ({"action": "highlight", "layer": "lst",
               "cells": [int(c["cell_id"]) for c in top][:10], "focus": None} if top else None)
        session_store.remember(sid, question=text, intent="SCENARIO_FOLLOWUP",
                               cells=(in_msg or [int(c["cell_id"]) for c in top][:10]) or None,
                               cells_origin="scenario_top", pending_offer=False)
        return _payload(txt, map_action=ma, session=sid, intent="SCENARIO_FOLLOWUP",
                        status="OK", context_used=True)

    # ---- a scenario asked for in THIS message: Phase 9 path, then remember it ----
    if probe.intent == "SCENARIO_RUN":
        # Phase 12 TASK 6. This branch called qr.handle() directly, which skips the
        # geography hook in qr.answer() - so "لو زدنا التشجير بصويلح" and the same
        # question about ماركا both came back with the identical citywide answer, with
        # the named place silently dropped. A scenario that names a VERIFIED place is
        # answered over that place; geo_router returns None for anything else, and the
        # citywide path below is then reached exactly as before.
        res = None
        if config.GEO_ENABLED:
            try:
                import geo_router as _gr2
                res = _gr2.maybe_answer(text, probe)
            except Exception:
                res = None
        if res is not None and str(res.get("intent", "")).startswith("GEO_"):
            return _scenario_payload(sid, text, res)
        res = qr.handle(probe)
        pres = af.presentation(res)
        d = res.get("data") or {}
        rows, rf = _rows_for(res)
        if res.get("status") == "OK":
            session_store.remember(
                sid, question=text, intent="SCENARIO_RUN",
                cells=[int(c["cell_id"]) for c in (d.get("top_cooling_cells") or [])] or None,
                cells_origin="scenario_top", cells_label_ar="أكثر الخلايا استفادة من السيناريو",
                scenario={"spec": d.get("spec"), "meta": d.get("scenario_meta"),
                          "top_cells": d.get("top_cooling_cells") or [],
                          "scope": "citywide"}, pending_offer=False)
        else:
            session_store.remember(sid, question=text, intent="SCENARIO_RUN",
                                   pending_offer=False)
        return _payload(pres["text"], rows=rows, rank_field=rf,
                        map_action=_map_from(pres.get("map_button")),
                        image_cell=pres.get("image_cell"), session=sid,
                        intent=res["intent"], status=res["status"],
                        extra={"scenario_view": (_scn_view(dict(d, n_cells_modified=1))
                                                 if res.get("status") == "OK" else None)})

    # ---- decide: legacy single-intent path, or the composer ----
    data_aspects = [a for a in asp if a in ("heat", "hpi", "image", "landcover")]
    use_composer = bool(cells) and (from_context or len(cells) >= 2 or len(data_aspects) >= 2
                                    or "compare" in asp)
    if not use_composer:
        res = qr.answer(text)                      # unchanged Phase <=9 behaviour
        pres = af.presentation(res)
        rows, rf = _rows_for(res)
        txt = pres["text"]
        # A named neighbourhood with no cell id: say WHY we can't use the name, instead of
        # only asking for a cell number. No boundary is invented and no answer changes.
        if (res.get("status") == "CLARIFICATION_REQUIRED"
                and not str(res.get("intent", "")).startswith("GEO_")   # geo says this itself
                and (res.get("data") or {}).get("cell_id") is None):
            kind, surface = anlp._find_area(tn)
            if kind == "neighbourhood":
                txt = (f"«{surface}» اسم حي، وما عنا حدود أحياء موثّقة ضمن بيانات المشروع، "
                       "فما بقدر أعطيك نتيجة محسوبة على اسم الحي بدون ما أختلق حدود.\n\n") + txt
        # Phase 11B: a verified place can carry its own images ("ورجيني صور صويلح")
        gimgs = []
        if str(res.get("intent", "")).startswith("GEO_"):
            for cid in ((res.get("data") or {}).get("image_cells") or [])[:IMAGES_MAX]:
                gimgs.append(_image_entry(int(cid), with_caption=True))
        if str(res.get("intent", "")).startswith("GEO_"):
            return _geo_payload(sid, text, res, context_used=False)
        _remember_from_result(sid, text, res, rows, rf, offer=pres.get("offer"))
        return _payload(txt, rows=rows, rank_field=rf,
                        map_action=_map_from(pres.get("map_button")),
                        image_cell=pres.get("image_cell"), images=gimgs, session=sid,
                        intent=res["intent"], status=res["status"],
                        context_used=False)

    # ---------------- composer: several cells and/or several things at once ----------------
    if not data_aspects and "compare" not in asp and "map" not in asp:
        # a bare reference ("هدول؟") - ask rather than assume which metric
        return _payload("شو بدك أعرضلك عنهم: الحرارة، مؤشر الأولوية، الصور، ولا وصف الغطاء الأرضي؟",
                        session=sid, intent="CLARIFICATION_REQUIRED",
                        status="CLARIFICATION_REQUIRED", context_used=True)

    shown = cells[:IMAGES_MAX]
    more = max(0, len(cells) - len(shown))
    parts, rows, rank_field, images = [], [], None, []

    label = ctx.get("label_ar") or "الخلايا"
    if from_context:
        parts.append(af.ltr_nums(
            f"بالنسبة لـ{label} ({'، '.join(str(c) for c in shown)}):"))

    if "heat" in asp:
        sec, _ = _sec_heat(shown, H)
        if sec:
            parts.append(sec)
    if "hpi" in asp:
        sec, _ = _sec_hpi(shown, H)
        if sec:
            parts.append(sec)
    if "landcover" in asp:
        sec = _sec_landcover(shown[:4])
        if sec:
            parts.append(sec)
            if len(shown) > 4:
                parts.append(af.ltr_nums(f"(وصفت أول 4 خلايا؛ في {len(shown) - 4} كمان "
                                         "بتقدر تسألني عنهم بالاسم.)"))
    if "image" in asp:
        images = [_image_entry(c, with_caption=("landcover" not in asp)) for c in shown]
        ok = [e for e in images if e["status"] == "OK"]
        missing = [e["cell_id"] for e in images if e["status"] != "OK"]
        line = af.ltr_nums(f"عندي {len(ok)} صورة من أصل {len(shown)} خلية طلبتها، "
                           "وكل صورة مربوطة برقم خليتها وإحداثياتها.")
        if missing:
            line += af.ltr_nums(
                "\nما لقيت صورة لهاي الخلايا بأي من مصادر الصور المتاحة: "
                + "، ".join(str(m) for m in missing)
                + ". غياب الصورة ما بيعني غياب بيانات الحرارة إلها.")
        parts.append(line)
    if "compare" in asp:
        rows = _sec_compare(shown, H)
        rank_field = "compare"
        if "heat" not in asp and "hpi" not in asp and len(rows) <= 4:   # say the values, not only "see the table"
            for r_ in rows:
                parts.append(af.ltr_nums("• الخلية %d: %s · %s" % (
                    r_["cell_id"],
                    ("%.3f°م" % r_["lst"]) if r_["lst"] is not None else "ما إلها حرارة بالبيانات",
                    ("أولوية %.2f من 100" % r_["hpi"]) if r_["hpi"] is not None else "ما إلها مؤشر أولوية")))
        parts.append(af.ltr_nums(
            "المقارنة بالجدول تحت: الحرارة المرصودة ومؤشر الأولوية لكل خلية جنب بعض."))

    if more:
        parts.append(af.ltr_nums(f"عرضتلك أول {len(shown)} خلية من {len(cells)}؛ "
                                 f"باقي {more} — اكتب أرقامهم إذا بدك إياهم."))

    ma = {"action": ("focus" if len(shown) == 1 else "highlight"),
          "layer": ("hpi" if ("hpi" in asp and "heat" not in asp) else "lst"),
          "cells": shown, "focus": (shown[0] if len(shown) == 1 else None)}
    if "map" in asp:
        parts.append(af.ltr_nums(
            f"جهّزتلك {len(shown)} خلية للعرض على الخريطة — اضغط الزر تحت وبتنحدد عليها."))

    session_store.remember(sid, question=text, intent="MULTI", cells=shown,
                           cells_origin=ctx.get("origin") or "explicit",
                           cells_label_ar=label, pending_offer=False,
                           metric=("hpi" if "hpi" in asp else ("lst" if "heat" in asp else None)))
    return _payload("\n\n".join(p for p in parts if p), rows=rows, rank_field=rank_field,
                    map_action=ma, images=images, images_more=more, session=sid,
                    intent="MULTI", status="OK", context_used=from_context)


# --------------------------------------------------------------------- helpers reused from api
def _map_from(mb):
    if not mb:
        return None
    cells = [int(c) for c in mb.get("cell_ids", [])]
    focus = mb.get("focus_cell")
    layer = mb.get("layer", "lst")
    if mb.get("place_keys"):
        return {"action": "places", "layer": layer, "cells": [], "focus": None,
                "place_keys": list(mb["place_keys"]), "label": mb.get("label"),
                # Phase 12C TASK 1
                "navigate": bool(mb.get("navigate")),
                "zoom_to_bounds": bool(mb.get("zoom_to_bounds"))}
    if mb.get("point"):
        return {"action": "point", "layer": layer, "cells": [], "focus": None,
                "point": mb["point"], "label": mb.get("label"),
                "navigate": bool(mb.get("navigate")), "zoom": mb.get("zoom") or 14,
                "lon": (mb["point"] or {}).get("lon"), "lat": (mb["point"] or {}).get("lat"),
                "label_ar": (mb["point"] or {}).get("label_ar"),
                "approximate": bool(mb.get("approximate", True))}
    action = "focus" if focus is not None else ("highlight" if cells else "layer")
    return {"action": action, "layer": layer, "cells": cells,
            "focus": (int(focus) if focus is not None else None)}


def _rows_for(res):
    I, S = res["intent"], res["status"]
    d = res.get("data") or {}
    if S == "OK" and I == "SCENARIO_RUN":
        rows = [{"cell_id": int(c["cell_id"]), "lst": c["simulated_scenario_lst_c"],
                 "delta": c["delta_lst_c"], "hpi": None, "tier": None}
                for c in (d.get("top_cooling_cells") or [])]
        return rows, ("scenario" if rows else None)
    if S != "OK" or I not in ("TOP_HOT_CELLS", "TOP_HPI_CELLS"):
        return [], None
    rows = [{"cell_id": int(c["cell_id"]), "lst": c.get("observed_lst_c"),
             "hpi": c.get("hpi_corrected"), "tier": af.hpi_tier_ar(c.get("hpi_tier"))}
            for c in d.get("cells", [])]
    return rows, ("hpi" if I == "TOP_HPI_CELLS" else "lst")


def _remember_from_result(sid, text, res, rows, rank_field, offer=None):
    """Record what the user was actually shown, so the next turn can refer to it."""
    I, S, d = res["intent"], res["status"], (res.get("data") or {})
    cells, origin, label, metric = None, None, None, None
    if S == "OK" and I in ("TOP_HOT_CELLS", "TOP_HPI_CELLS"):
        cells = [int(c["cell_id"]) for c in d.get("cells", [])]
        origin, label = "ranking", ("أعلى الخلايا حرارة" if I == "TOP_HOT_CELLS"
                                    else "أعلى الخلايا بمؤشر الأولوية")
        metric = "lst" if I == "TOP_HOT_CELLS" else "hpi"
    elif d.get("cell_id") is not None:
        cells = [int(d["cell_id"])]
        origin, label = "explicit", "الخلية اللي سألت عنها"
        metric = {"CELL_LST": "lst", "CELL_HPI": "hpi"}.get(I)
    session_store.remember(sid, question=text, intent=I, cells=cells, cells_origin=origin,
                           ranking=({"kind": "cells", "metric": metric, "n": len(cells or []), "scope": {"kind": "city"}}
                                    if origin == "ranking" else None),
                           cells_label_ar=label, metric=metric,
                           ranked=(rows if rank_field in ("lst", "hpi") else None),
                           ranked_intent=(I if rank_field in ("lst", "hpi") else None),
                           pending_offer=(offer or False))
