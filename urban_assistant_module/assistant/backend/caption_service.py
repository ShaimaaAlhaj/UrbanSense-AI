# -*- coding: utf-8 -*-
"""UrbanSense-AI — Phase 7 deterministic evidence-grounded caption service (NO model inference).

Turns the evidence bundle from evidence_service into a grounded bilingual (Arabic + English) land-cover
caption with explicit provenance and uncertainty. This is the OPERATIONAL captioning baseline chosen
after the Qwen / RemoteCLIP experiments showed insufficient standalone reliability.

Rules (enforced, not aspirational):
  * FULL evidence (Dynamic World + spectral): fuse -> structured attributes -> deterministic bilingual
    render (bilingual_template) -> validate (caption_validator must pass). `not_detected` (no detection
    at 10 m) is kept distinct from `uncertain` (possible but unresolved) and from an observed area level.
  * SPECTRAL-ONLY (no Dynamic World for this cell): DO NOT invent a full classification. Report the
    limitation, give only what a single index supports (a cautious NDVI vegetation hint + MNDWI water
    hint), and say the built-up / bare / dominant land cover need Dynamic World evidence (unavailable).
  * NONE: say plainly that there is no land-cover evidence for this cell (and why).
  * No unsupported claims (building heights, traffic, people, temperature, individual objects) are ever
    produced — the renderer cannot express them and the validator rejects them.
  * RemoteCLIP is NOT consulted here. It may be attached later as a clearly-labelled EXPERIMENTAL hint,
    but it must never override or silently replace this verified evidence.
"""
import math
import config
import evidence_service as ev
from bilingual_template import bilingual
from caption_validator import validate_caption
import cnn_service   # Phase 8: SECONDARY CNN prediction, attached separately (never overrides)

# fusion thresholds (same provisional, uncalibrated values as the v4 benchmark)
TH = dict(absent_max=0.0, negligible_max=0.05, low_max=0.20, medium_max=0.50, mixed_margin=0.15,
          dominant_min=0.40, water_frac=0.10, water_mndwi=-0.05, subdominant_prob=0.10,
          sat_poor=0.10, bright_poor=0.05)
_VEG = ("trees", "grass", "shrub_and_scrub", "crops", "flooded_vegetation")


def _f(d, k):
    try:
        v = float(d.get(k)); return v if v == v else float("nan")
    except (TypeError, ValueError):
        return float("nan")


def _lvl(frac, prob):
    """Honest level from OBSERVED area fraction + mean probability. frac>0 -> negligible/low/medium/high;
    frac==0 & prob>=subdominant -> 'uncertain' (possible); frac==0 & prob< -> 'not_detected' (no detection,
    NOT confirmed absence). A nonzero probability is never treated as proof of presence."""
    if frac is None or (isinstance(frac, float) and math.isnan(frac)):
        return "uncertain"
    if frac > TH["absent_max"]:
        if frac <= TH["negligible_max"]: return "negligible"
        if frac <= TH["low_max"]:        return "low"
        if frac <= TH["medium_max"]:     return "medium"
        return "high"
    if prob == prob and prob >= TH["subdominant_prob"]:
        return "uncertain"
    return "not_detected"


def fuse(dw, spec):
    """Dynamic World (+ spectral MNDWI for water) -> structured land-cover attributes + rationale."""
    frac_built, frac_bare, frac_water = _f(dw, "frac_built"), _f(dw, "frac_bare"), _f(dw, "frac_water")
    frac_veg = sum(_f(dw, "frac_" + c) for c in _VEG if _f(dw, "frac_" + c) == _f(dw, "frac_" + c))
    prob_built, prob_bare, prob_water = _f(dw, "prob_built"), _f(dw, "prob_bare"), _f(dw, "prob_water")
    prob_veg = sum(_f(dw, "prob_" + c) for c in _VEG if _f(dw, "prob_" + c) == _f(dw, "prob_" + c))
    mndwi = _f(spec, "mndwi")

    veg = _lvl(frac_veg, prob_veg); built = _lvl(frac_built, prob_built); bare = _lvl(frac_bare, prob_bare)
    if frac_water >= TH["water_frac"] and (mndwi != mndwi or mndwi >= TH["water_mndwi"]):
        water = "present"
    elif frac_water > TH["absent_max"] or (prob_water == prob_water and prob_water >= TH["subdominant_prob"]):
        water = "uncertain"
    else:
        water = "not_detected"

    fr = {"vegetated": frac_veg, "dense_built": frac_built, "bare_open": frac_bare, "water": frac_water}
    order = sorted(fr.items(), key=lambda kv: (kv[1] if kv[1] == kv[1] else -1), reverse=True)
    (t1, v1), (t2, v2) = order[0], order[1]
    if v1 != v1 or v1 < TH["dominant_min"]:
        dom = "mixed_other"
    elif (v1 - v2) < TH["mixed_margin"]:
        dom = "mixed_" + "_".join(sorted(x.replace("dense_", "").replace("_open", "") for x in (t1, t2)))
    else:
        dom = t1
    lc = _f(dw, "lowconf_fraction")
    unc = "high" if (lc == lc and lc > 0.4) else ("low" if (lc == lc and lc < 0.15) else "medium")
    topprob = _f(dw, "topprob_mean")
    return dict(dominant_land_cover=dom, vegetation_level=veg, builtup_density=built,
                bare_soil_level=bare, water_presence=water, uncertainty=unc,
                uncalibrated_confidence=(round(topprob, 3) if topprob == topprob else None),
                rationale=dict(
                    vegetation=f"frac_veg={frac_veg:.3f}, prob_veg={prob_veg:.3f}",
                    built_up=f"frac_built={frac_built:.3f}, prob_built={prob_built:.3f}",
                    bare_soil=f"frac_bare={frac_bare:.3f}, prob_bare={prob_bare:.3f}",
                    water=f"frac_water={frac_water:.3f}, prob_water={prob_water:.3f}, MNDWI={mndwi:.2f}",
                    dominant=f"top1 {t1}={v1:.3f}, top2 {t2}={v2:.3f}"))


# ------------------------------------------------------------------ spectral-only (honest limitation)
def _veg_hint(ndvi):
    """Cautious, PROVISIONAL NDVI vegetation hint (single index; not a classification)."""
    if ndvi != ndvi:
        return None, None
    if ndvi >= 0.30:  return "ملحوظ نسبياً", "relatively notable"
    if ndvi >= 0.18:  return "متوسط",        "moderate"
    if ndvi >= 0.10:  return "منخفض",        "low"
    return "ضئيل", "very low"


def _spectral_only_caption(cid, spec):
    ndvi = _f(spec, "ndvi"); mndwi = _f(spec, "mndwi")
    veg_ar, veg_en = _veg_hint(ndvi)
    water_ar = ("ومؤشر MNDWI موجب يُلمّح لاحتمال وجود ماء" if (mndwi == mndwi and mndwi > 0)
                else "ولا يُظهر مؤشر MNDWI دلالة على الماء")
    water_en = ("a positive MNDWI hints at possible water" if (mndwi == mndwi and mndwi > 0)
                else "MNDWI shows no water signal")
    ar = (f"لا تتوفّر بيانات Dynamic World لتصنيف الغطاء الأرضي الكامل لهذه الخلية؛ المتاح مؤشرات طيفية "
          f"فقط من صورة سنتينل-2. "
          + (f"يشير مؤشر NDVI إلى غطاء نباتي {veg_ar} (تقديري وغير مُعاير)، {water_ar}. " if veg_ar else "")
          + "أما كثافة العمران والتربة المكشوفة والغطاء السائد فتحتاج إلى بيانات Dynamic World غير المتوفرة "
          "حالياً لهذه الخلية. القراءة الطيفية وحدها غير مؤكدة عند هذه الدقة.")
    en = ("Dynamic World land-cover evidence is not available for this cell; only Sentinel-2 spectral "
          "indices are available. "
          + (f"NDVI indicates {veg_en} vegetation (provisional, uncalibrated), and {water_en}. " if veg_en else "")
          + "Built-up density, bare soil and the dominant land cover require Dynamic World evidence, which "
          "is not yet available for this cell. The spectral-only reading is uncertain at this resolution.")
    return ar, en


# ------------------------------------------------------------------ public API
def caption_for_cell(cell_id):
    """Return a grounded caption bundle for a cell. Never raises; never fabricates.
    Keys: status, caption_ar, caption_en, struct, uncertainty, provenance, evidence_sources, limitations."""
    if not config.CAPTION_ENABLED:
        return {"status": "DISABLED", "reason": "captioning disabled (URBANSENSE_CAPTION_ENABLED=0)"}
    e = ev.get_evidence(cell_id)
    st = e.get("evidence_status")
    base = {"cell_id": e.get("cell_id"), "acquisition_period": e.get("acquisition_period"),
            "method": "deterministic_evidence_grounded", "model_used": None,
            "not_independent_note": e.get("not_independent_note")}

    if st == "none":
        base.update(status="NO_EVIDENCE", caption_ar=None, caption_en=None, struct=None,
                    reason=e.get("reason"),
                    limitations=["no land-cover evidence available for this cell"])
        return base

    if st == "spectral_only":
        ar, en = _spectral_only_caption(e["cell_id"], e["spectral"])
        base.update(status="SPECTRAL_ONLY", caption_ar=ar, caption_en=en,
                    struct={"spectral": e["spectral"]}, uncertainty="high",
                    provenance={"evidence_sources": e["evidence_sources"], "dynamic_world": "unavailable",
                                "source_raster": e["source_raster"], "rendering": "deterministic (no model)"},
                    evidence_sources=e["evidence_sources"],
                    limitations=["Dynamic World land-cover classification unavailable for this cell; "
                                 "built-up / bare / dominant land cover not reported",
                                 "spectral vegetation hint is a single-index, uncalibrated estimate"])
        cnn_service.attach(base, e["cell_id"], None)      # additive; primary caption untouched
        return base

    # FULL: Dynamic World + spectral
    struct = fuse(e["dynamic_world"], e["spectral"])
    ar, en = bilingual(struct)
    ok, reasons, _ = validate_caption(ar, en, struct)
    if not ok:
        # defensive: the deterministic template should always validate; degrade honestly if not.
        base.update(status="SPECTRAL_ONLY", caption_ar=None, caption_en=None,
                    struct=struct, uncertainty=struct["uncertainty"],
                    reason="internal: deterministic caption failed validation " + ";".join(reasons)[:100],
                    limitations=["caption withheld (failed self-validation)"])
        cnn_service.attach(base, e["cell_id"], struct)    # additive; primary caption untouched
        return base
    base.update(status="OK", caption_ar=ar, caption_en=en, struct=struct,
                uncertainty=struct["uncertainty"],
                provenance={"evidence_sources": e["evidence_sources"], "dw_source": e.get("dw_source"),
                            "source_raster": e["source_raster"], "rendering": "deterministic (no model)",
                            "uncalibrated_confidence": struct.get("uncalibrated_confidence")},
                evidence_sources=e["evidence_sources"],
                limitations=["silver-standard (AI-derived from Dynamic World + spectral); not human-verified",
                             "attributes are land-cover only — no building height, traffic, people, "
                             "temperature or individual objects"])
    # Phase 8: attach the CNN prediction + disagreement AFTER the evidence caption is final.
    # Dynamic World stays primary: nothing above this line is re-read or rewritten.
    cnn_service.attach(base, e["cell_id"], struct)
    return base
