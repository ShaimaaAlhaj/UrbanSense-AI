# -*- coding: utf-8 -*-
"""UrbanSense-AI - Phase 8: six-band CNN land-cover inference (SECONDARY, flag-gated).

What this module is for
-----------------------
The trained checkpoint `urbansense_cnn_six_band_*.pt` predicts the 9-class Dynamic World
area-fraction vector from the SAME 32 px / 320 m six-band patch the on-demand satellite image
pipeline already produces. This module runs that model and nothing else.

Hard rules (enforced here, not merely documented)
-------------------------------------------------
  * Dynamic World stays the PRIMARY operational reference. This module never edits, overrides or
    re-ranks the evidence bundle or the deterministic caption - it only ATTACHES a separate `cnn`
    block that the caller may show, ignore or drop.
  * Everything about the model is read FROM THE CHECKPOINT (band order, channel indices, training
    normalisation statistics, level thresholds, absence policy, class order). Nothing is re-derived
    or hard-coded here, so inference cannot silently drift from training.
  * The patch comes from `evidence_service._reflectance`, i.e. exactly the preprocessing the rest of
    the pipeline uses (verified pilot NPZ -> on-demand cache -> fresh read of the read-only GeoTIFF).
  * The labels this model was trained on are Dynamic World derived weak/silver labels from the SAME
    Sentinel-2 source. Agreement with Dynamic World is CONSISTENCY, never independent accuracy, and
    this module never claims otherwise. `human_verified` is always False.
  * Read-only: no file is written, no dataset is touched, no model is downloaded or fine-tuned.

Disabled (`URBANSENSE_CNN_ENABLED=0`), missing torch or a missing checkpoint are all non-fatal: the
caller gets an explicit status and the assistant behaves exactly as it did before Phase 8.
"""
import os
import math
import threading

import config
import evidence_service as ev

_VEG = ("trees", "grass", "shrub_and_scrub", "crops", "flooded_vegetation")
_GROUP_KEYS = ("vegetated", "dense_built", "bare_open", "water")

_LOAD_LOCK = threading.Lock()
_STATE = {"model": None, "meta": None, "error": None, "key": None}


# --------------------------------------------------------------------------- architecture
def _light_cnn(in_ch, n_out, width, dropout):
    """Rebuild the EXACT architecture the checkpoint was trained with (LightCNN, training notebook
    section 8.1). Module nesting must match or `load_state_dict(strict=True)` below will refuse."""
    import torch.nn as nn

    def blk(i, o):
        return nn.Sequential(
            nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
            nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
            nn.MaxPool2d(2))

    class LightCNN(nn.Module):
        def __init__(self):
            super().__init__()
            self.features = nn.Sequential(blk(in_ch, width), blk(width, width * 2),
                                          blk(width * 2, width * 4))
            self.pool = nn.AdaptiveAvgPool2d(1)
            self.head = nn.Sequential(nn.Flatten(), nn.Dropout(dropout), nn.Linear(width * 4, n_out))

        def forward(self, x):
            return self.head(self.pool(self.features(x)))

    return LightCNN()


# --------------------------------------------------------------------------- lazy load
def _checkpoint_key():
    p = config.CNN_CHECKPOINT
    try:
        return (p, os.path.getmtime(p))
    except OSError:
        return (p, None)


def _load():
    """Load the checkpoint once (thread-safe). Returns (model, meta) or (None, None); the reason for
    a failure is kept in _STATE['error'] and reported through status(), never raised at the caller."""
    key = _checkpoint_key()
    if _STATE["model"] is not None and _STATE["key"] == key:
        return _STATE["model"], _STATE["meta"]
    with _LOAD_LOCK:
        if _STATE["model"] is not None and _STATE["key"] == key:
            return _STATE["model"], _STATE["meta"]
        _STATE.update(model=None, meta=None, error=None, key=key)
        path = config.CNN_CHECKPOINT
        if not (path and os.path.exists(path)):
            _STATE["error"] = f"checkpoint not found: {path}"
            return None, None
        try:
            import torch
        except Exception as e:
            _STATE["error"] = f"PyTorch unavailable: {e}"
            return None, None
        try:
            ck = torch.load(path, map_location="cpu", weights_only=False)
        except Exception as e:
            _STATE["error"] = f"could not read the checkpoint: {e}"
            return None, None
        try:
            meta = dict(
                arch=ck.get("arch", "LightCNN"),
                in_channels=int(ck["in_channels"]),
                channel_indices=[int(i) for i in ck["channel_indices"]],
                channel_bands=[str(b) for b in ck["channel_bands"]],
                width=int(ck.get("width", 32)),
                dropout=float(ck.get("dropout", 0.3)),
                n_out=int(ck.get("n_out", 9)),
                dw_classes=[str(c) for c in ck["dw_classes"]],
                norm_mean=[float(x) for x in ck["norm_mean"]],
                norm_std=[float(x) for x in ck["norm_std"]],
                norm_scope=ck.get("norm_scope", "train_split_only"),
                thresholds=dict(ck.get("thresholds", {})),
                absence_policy=str((ck.get("config") or {}).get("pred_absence_policy", "uncertain")),
                selection_metric=ck.get("selection_metric"),
                best_epoch=ck.get("best_epoch"),
                best_val=ck.get("best_val"),
                label_type=ck.get("label_type", "dynamic_world_weak_silver_standard"),
                human_verified=bool(ck.get("human_verified", False)),
                created=ck.get("created"),
                splits=dict(ck.get("splits", {})),
                dw_mode=ck.get("dw_mode"),
                checkpoint=os.path.basename(path),
            )
            if meta["arch"] != "LightCNN":
                _STATE["error"] = f"unsupported architecture in checkpoint: {meta['arch']}"
                return None, None
            if len(meta["norm_mean"]) != len(ev._BANDS) or len(meta["norm_std"]) != len(ev._BANDS):
                _STATE["error"] = "normalisation statistics do not cover the 6 source bands"
                return None, None
            # the checkpoint must agree with the band order this pipeline extracts
            expected = [ev._BANDS[i] for i in meta["channel_indices"]]
            if expected != meta["channel_bands"]:
                _STATE["error"] = (f"band order mismatch: checkpoint {meta['channel_bands']} vs "
                                   f"pipeline {expected}")
                return None, None
            model = _light_cnn(meta["in_channels"], meta["n_out"], meta["width"], meta["dropout"])
            model.load_state_dict(ck["state_dict"], strict=True)   # strict: no silent drift
            model.eval()
            dev = str(getattr(config, "CNN_DEVICE", "cpu") or "cpu")
            if dev.startswith("cuda") and not torch.cuda.is_available():
                dev = "cpu"
            model.to(torch.device(dev))
            meta["device"] = dev
            meta["parameters"] = int(sum(p.numel() for p in model.parameters()))
        except Exception as e:
            _STATE["error"] = f"could not rebuild the model from the checkpoint: {e}"
            return None, None
        _STATE.update(model=model, meta=meta, error=None, key=key)
        return model, meta


def status():
    """Diagnostic: is CNN inference usable, and if not, exactly why."""
    if not getattr(config, "CNN_ENABLED", False):
        return {"enabled": False, "available": False, "reason": "disabled (URBANSENSE_CNN_ENABLED=0)",
                "checkpoint": config.CNN_CHECKPOINT}
    model, meta = _load()
    if model is None:
        return {"enabled": True, "available": False, "reason": _STATE["error"],
                "checkpoint": config.CNN_CHECKPOINT}
    return {"enabled": True, "available": True, "reason": None, "checkpoint": meta["checkpoint"],
            "model": {k: meta[k] for k in ("arch", "channel_bands", "device", "parameters",
                                           "best_epoch", "best_val", "created", "label_type",
                                           "human_verified", "norm_scope")}}


# --------------------------------------------------------------------------- structured attributes
def _level(frac, th, absence):
    if frac is None or not (frac == frac):
        return "uncertain"
    if frac <= th.get("detection_floor", 0.02):
        return absence
    if frac <= th.get("negligible_max", 0.05):
        return "negligible"
    if frac <= th.get("low_max", 0.20):
        return "low"
    if frac <= th.get("medium_max", 0.50):
        return "medium"
    return "high"


def _groups(frac_by_class):
    veg = sum(frac_by_class.get(c, 0.0) for c in _VEG)
    return {"vegetated": veg, "dense_built": frac_by_class.get("built", 0.0),
            "bare_open": frac_by_class.get("bare", 0.0), "water": frac_by_class.get("water", 0.0)}


def _dominant(groups, th):
    order = sorted(groups.items(), key=lambda kv: kv[1], reverse=True)
    (t1, v1), (t2, v2) = order[0], order[1]
    if v1 < th.get("dominant_min", 0.40):
        return "mixed_other"
    if (v1 - v2) < th.get("mixed_margin", 0.15):
        a, b = sorted(x.replace("dense_", "").replace("_open", "") for x in (t1, t2))
        return "mixed_" + a + "_" + b
    return t1


def _entropy_uncertainty(probs):
    n = max(len(probs), 2)
    h = -sum(p * math.log(max(p, 1e-12)) for p in probs) / math.log(n)
    return ("low" if h < 0.35 else "medium" if h < 0.60 else "high"), round(h, 4)


def _structure(frac_by_class, probs, th, absence):
    g = _groups(frac_by_class)
    unc, h = _entropy_uncertainty(probs)
    wf = g["water"]
    water = ("present" if wf >= th.get("water_frac", 0.10)
             else ("uncertain" if wf > th.get("detection_floor", 0.02) else absence))
    return {
        "dominant_land_cover": _dominant(g, th),
        "vegetation_level": _level(g["vegetated"], th, absence),
        "builtup_density": _level(g["dense_built"], th, absence),
        "bare_soil_level": _level(g["bare_open"], th, absence),
        "water_presence": water,
        "uncertainty": unc,
        "normalised_entropy": h,
        "group_fractions": {k: round(float(g[k]), 4) for k in _GROUP_KEYS},
    }


# --------------------------------------------------------------------------- inference
def predict_for_cell(cell_id):
    """Run the CNN on a cell's six-band patch. Never raises.

    status: OK | DISABLED | UNAVAILABLE | NO_PATCH | INVALID_INPUT
    """
    if not getattr(config, "CNN_ENABLED", False):
        return {"status": "DISABLED", "reason": "CNN inference disabled (URBANSENSE_CNN_ENABLED=0)"}
    try:
        cid = int(str(cell_id).strip())
    except Exception:
        return {"status": "INVALID_INPUT", "reason": "cell_id must be an integer"}

    model, meta = _load()
    if model is None:
        return {"status": "UNAVAILABLE", "reason": _STATE["error"], "cell_id": cid}

    refl = ev._reflectance(cid)          # the SAME patch source as the on-demand image pipeline
    if refl is None:
        return {"status": "NO_PATCH", "cell_id": cid,
                "reason": "no six-band patch for this cell (outside grid, window clips, or imagery "
                          "dependencies unavailable)"}
    arr, vm = refl
    valid_fraction = float(vm.mean())
    if valid_fraction < config.ONDEMAND_MIN_VALID:
        return {"status": "NO_PATCH", "cell_id": cid, "valid_fraction": valid_fraction,
                "reason": "insufficient valid (non-NoData) pixels in the 320 m window"}

    try:
        import numpy as np
        import torch
        mu = np.asarray(meta["norm_mean"], dtype="float32")[:, None, None]
        sd = np.asarray(meta["norm_std"], dtype="float32")[:, None, None]
        x = ((arr.astype("float32") - mu) / sd)[meta["channel_indices"]]
        t = torch.from_numpy(np.ascontiguousarray(x))[None].to(torch.device(meta["device"]))
        with torch.no_grad():
            probs = torch.softmax(model(t), dim=1)[0].cpu().numpy().astype("float64")
    except Exception as e:
        return {"status": "UNAVAILABLE", "cell_id": cid, "reason": f"inference failed: {e}"}

    classes = meta["dw_classes"]
    frac = {c: float(probs[i]) for i, c in enumerate(classes)}
    th = meta["thresholds"]
    absence = str(getattr(config, "CNN_ABSENCE_POLICY", None) or meta["absence_policy"])
    struct = _structure(frac, list(probs), th, absence)

    return {
        "status": "OK",
        "cell_id": cid,
        "predicted_fractions": {c: round(v, 4) for c, v in frac.items()},
        "struct": struct,
        "valid_fraction": round(valid_fraction, 4),
        "provenance": {
            "annotation_source": "CNN_predicted",
            "reference_type": "model_prediction",
            "human_verified": False,
            "model_name": "UrbanSense_LightCNN_six_band",
            "checkpoint": meta["checkpoint"],
            "created": meta["created"],
            "input_bands": meta["channel_bands"],
            "input_patch": "32 px / 320 m window, surface reflectance, train-split normalisation",
            "normalisation_scope": meta["norm_scope"],
            "device": meta["device"],
            "absence_policy": absence,
            "trained_on": meta["label_type"],
            "training_splits": meta["splits"],
            "selection": {"metric": meta["selection_metric"], "best_epoch": meta["best_epoch"],
                          "best_val": meta["best_val"]},
            "role": "secondary_comparison_only",
        },
        "limitations": [
            "model prediction, not evidence: Dynamic World remains the primary operational reference",
            "trained on Dynamic World weak (silver) labels from the same Sentinel-2 source - "
            "agreement is consistency, not independently verified accuracy",
            "no human-verified land-cover ground truth exists for these cells",
            "confidence is uncalibrated; B11/B12 are natively 20 m",
        ],
    }


# --------------------------------------------------------------------------- comparison / disagreement
def compare_with_evidence(pred, evidence_struct):
    """Compare the CNN structure with the Dynamic World evidence structure. Reports agreement per
    attribute and never resolves a disagreement in the model's favour."""
    if not pred or pred.get("status") != "OK" or not evidence_struct:
        return None
    ps, es = pred.get("struct") or {}, evidence_struct
    attrs = ("dominant_land_cover", "vegetation_level", "builtup_density", "bare_soil_level",
             "water_presence")
    # A model cannot assert absence, so a near-zero PREDICTION is rendered "uncertain" while observed
    # Dynamic World zero is "not_detected". That pairing is a wording policy, not a disagreement about
    # the ground, and is reported separately so it cannot inflate the disagreement count.
    _POLICY_PAIR = {"not_detected", "uncertain"}
    per = {}
    for a in attrs:
        pv, evv = ps.get(a), es.get(a)
        agree = bool(pv == evv)
        artifact = bool(not agree and {str(pv), str(evv)} == _POLICY_PAIR)
        per[a] = {"cnn": pv, "evidence": evv, "agree": agree, "policy_artifact": artifact}
    disagreements = [a for a in attrs if not per[a]["agree"] and not per[a]["policy_artifact"]]
    artifacts = [a for a in attrs if per[a]["policy_artifact"]]
    return {
        "per_attribute": per,
        "dominant_agrees": per["dominant_land_cover"]["agree"],
        "disagreement_count": len(disagreements),
        "disagreeing_attributes": disagreements,
        "absence_policy_artifacts": artifacts,
        "authoritative": "dynamic_world_evidence",
        "note": ("Dynamic World evidence is authoritative here; the CNN figure is shown for comparison "
                 "only and does not override it. The CNN was trained on Dynamic World labels, so "
                 "agreement measures consistency, not accuracy."),
    }


def attach(bundle, cell_id, evidence_struct=None):
    """Attach a `cnn` block to a caption bundle WITHOUT altering any existing key.
    Returns the same bundle object for convenience."""
    if bundle is None or not getattr(config, "CNN_ENABLED", False):
        return bundle
    try:
        pred = predict_for_cell(cell_id)
    except Exception as e:                      # defensive: inference must never break an answer
        bundle["cnn"] = {"status": "UNAVAILABLE", "reason": f"unexpected error: {e}"}
        return bundle
    if pred.get("status") == "OK":
        pred["vs_evidence"] = compare_with_evidence(pred, evidence_struct)
    bundle["cnn"] = pred
    return bundle
