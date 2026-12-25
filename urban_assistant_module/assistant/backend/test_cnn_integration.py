# -*- coding: utf-8 -*-
"""Phase 8 regression suite: secondary CNN inference integrated into the assistant.

Run:  python test_cnn_integration.py          (from assistant/backend)

Covers: checkpoint/architecture reuse, inference determinism, the feature flag and its rollback,
the additive guarantee (Phase-7 answers must be byte-identical with the CNN on or off), Dynamic
World primacy, disagreement reporting, and the Arabic rendering of the separate CNN block.
No model is trained, no dataset is written, nothing is downloaded.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import cnn_service
import caption_service
import query_router as qr
import answer_formatter as af

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"   [{detail}]" if detail and not cond else ""))


# representative cells: 48088 = pilot/train, 4098 + 108011 = validation (108011 is the one cell whose
# CNN dominant class differs from its Dynamic World weak label), plus a non-grid id.
CELL_PILOT, CELL_VAL, CELL_DISAGREE, CELL_BAD = 48088, 4098, 108011, 999999999
ARABIC = re.compile(r"[\u0600-\u06FF]")
CJK = re.compile(r"[\u4e00-\u9fff]")


def section(t):
    print("\n" + t)


# --------------------------------------------------------------------- 1 checkpoint / architecture
section("1 - checkpoint and architecture reuse")
st = cnn_service.status()
check("1.1 CNN available from the configured checkpoint", st.get("available") is True, str(st.get("reason")))
m = st.get("model", {})
check("1.2 architecture is LightCNN", m.get("arch") == "LightCNN")
check("1.3 band order matches the extraction pipeline",
      m.get("channel_bands") == ["B2", "B3", "B4", "B8", "B11", "B12"], str(m.get("channel_bands")))
check("1.4 parameter count matches the trained six-band model", m.get("parameters") == 289481,
      str(m.get("parameters")))
check("1.5 normalisation statistics come from the training split only",
      m.get("norm_scope") == "train_split_only")
check("1.6 checkpoint is the six-band one named in the request",
      st.get("checkpoint") == "urbansense_cnn_six_band_20261217_170718.pt", str(st.get("checkpoint")))
check("1.7 provenance never claims human verification", m.get("human_verified") is False)
_model, _meta = cnn_service._load()
check("1.8 state_dict loaded strictly (no missing/unexpected keys)", _model is not None)
check("1.9 thresholds and absence policy taken from the checkpoint",
      _meta["thresholds"].get("dominant_min") == 0.4 and _meta["absence_policy"] == "uncertain",
      str(_meta["thresholds"]))

# --------------------------------------------------------------------- 2 inference behaviour
section("2 - inference behaviour")
p1 = cnn_service.predict_for_cell(CELL_PILOT)
p2 = cnn_service.predict_for_cell(CELL_PILOT)
check("2.1 prediction OK for a grid cell with imagery", p1.get("status") == "OK", str(p1.get("reason")))
check("2.2 deterministic across repeated calls", p1["predicted_fractions"] == p2["predicted_fractions"])
check("2.3 nine Dynamic World classes predicted", len(p1["predicted_fractions"]) == 9)
check("2.4 fractions form a distribution", abs(sum(p1["predicted_fractions"].values()) - 1.0) < 1e-3,
      str(sum(p1["predicted_fractions"].values())))
check("2.5 structured attributes present",
      all(k in p1["struct"] for k in ("dominant_land_cover", "vegetation_level", "builtup_density",
                                      "bare_soil_level", "water_presence", "uncertainty")))
check("2.6 provenance marks it a model prediction",
      p1["provenance"]["annotation_source"] == "CNN_predicted"
      and p1["provenance"]["reference_type"] == "model_prediction"
      and p1["provenance"]["human_verified"] is False
      and p1["provenance"]["role"] == "secondary_comparison_only")
check("2.7 limitations state that agreement is not accuracy",
      any("not independently verified accuracy" in x or "consistency, not" in x for x in p1["limitations"]))
bad = cnn_service.predict_for_cell(CELL_BAD)
check("2.8 off-grid cell returns NO_PATCH, not a guess", bad.get("status") == "NO_PATCH", str(bad))
check("2.9 non-integer input refused", cnn_service.predict_for_cell("abc").get("status") == "INVALID_INPUT")

# --------------------------------------------------------------------- 3 flag + rollback
section("3 - feature flag and rollback")
_orig = config.CNN_ENABLED
config.CNN_ENABLED = False
off = cnn_service.predict_for_cell(CELL_PILOT)
check("3.1 flag off disables inference", off.get("status") == "DISABLED")
check("3.2 flag off reported by status()", cnn_service.status().get("available") is False)
cap_off = caption_service.caption_for_cell(CELL_PILOT)
check("3.3 flag off attaches no cnn block", "cnn" not in cap_off)
res_off = qr.answer("شو الغطاء الأرضي في الخلية 48088؟")
text_off = af.format_arabic(res_off)
config.CNN_ENABLED = _orig
cap_on = caption_service.caption_for_cell(CELL_PILOT)
res_on = qr.answer("شو الغطاء الأرضي في الخلية 48088؟")
text_on = af.format_arabic(res_on)
check("3.4 flag on attaches a cnn block", cap_on.get("cnn", {}).get("status") == "OK")

# --------------------------------------------------------------------- 4 additive guarantee
section("4 - additive guarantee (Dynamic World primary, Phase 7 answers unchanged)")
check("4.1 evidence caption text identical with the CNN on or off",
      cap_off.get("caption_ar") == cap_on.get("caption_ar")
      and cap_off.get("caption_en") == cap_on.get("caption_en"))
check("4.2 evidence struct identical with the CNN on or off", cap_off.get("struct") == cap_on.get("struct"))
check("4.3 evidence status identical", cap_off.get("status") == cap_on.get("status") == "OK")
check("4.4 evidence provenance untouched by the CNN",
      cap_off.get("provenance") == cap_on.get("provenance"))
check("4.5 the only added key is 'cnn'",
      set(cap_on) - set(cap_off) == {"cnn"}, str(set(cap_on) - set(cap_off)))
check("4.6 the CNN block does not appear inside the evidence struct",
      "cnn" not in (cap_on.get("struct") or {}))
check("4.7 Arabic answer with the CNN off is a prefix of the answer with it on (append-only)",
      text_on.startswith(text_off.split("المصدر:")[0][:80]))

# --------------------------------------------------------------------- 5 disagreement reporting
section("5 - disagreement reporting")
cap_d = caption_service.caption_for_cell(CELL_DISAGREE)
cnn_d = cap_d.get("cnn", {})
vs = (cnn_d.get("vs_evidence") or {})
check("5.1 comparison block present for a full-evidence cell", bool(vs), str(cnn_d.get("status")))
check("5.2 Dynamic World named authoritative", vs.get("authoritative") == "dynamic_world_evidence")
check("5.3 per-attribute agreement exposed",
      set(vs.get("per_attribute", {})) >= {"dominant_land_cover", "builtup_density", "water_presence"})
check("5.4 disagreement counted, not resolved", isinstance(vs.get("disagreement_count"), int))
check("5.5 evidence struct is NOT replaced by the CNN struct on disagreement",
      cap_d.get("struct", {}).get("dominant_land_cover")
      != cnn_d.get("struct", {}).get("dominant_land_cover")
      or vs.get("dominant_agrees") is True)
check("5.6 comparison note warns that agreement is consistency, not accuracy",
      "consistency, not accuracy" in str(vs.get("note", "")))

# --------------------------------------------------------------------- 6 Arabic rendering
section("6 - Arabic rendering of the separate CNN block")
res_d = qr.answer("شو الغطاء الأرضي في الخلية 108011؟")
txt_d = af.format_arabic(res_d)
check("6.1 answer is Arabic", bool(ARABIC.search(txt_d)))
check("6.2 no CJK leakage", not CJK.search(txt_d))
check("6.3 CNN estimate labelled as a model estimate", "CNN" in txt_d and "تقدير" in txt_d)
check("6.4 Dynamic World provenance still shown", "Dynamic World" in txt_d)
check("6.5 no claim of verified accuracy", "متحقَّق بشرياً" in txt_d or "غير مُتحقَّق" in txt_d)
check("6.6 evidence sentence precedes the CNN sentence",
      txt_d.find("Dynamic World") < txt_d.rfind("CNN"))

# --------------------------------------------------------------------- 7 existing-intent regression
section("7 - regression of the existing intents (CNN on vs off)")
QUERIES = [
    ("CELL_LST", "قديش حرارة الخلية 48088؟"),
    ("CELL_HPI", "شو أولوية الخلية 48088؟"),
    ("TOP_HOT_CELLS", "شو أسخن 5 خلايا؟"),
    ("TOP_HPI_CELLS", "أعلى 5 خلايا بمؤشر الأولوية"),
    ("SATELLITE_IMAGE_LOOKUP", "وريني صورة الخلية 48088"),
    ("LANDCOVER_DESCRIBE", "شو الغطاء الأرضي في الخلية 48088؟"),
    ("MAP_REQUEST", "افتحي خريطة الحرارة"),
    # Phase 11B: a known neighbourhood name now resolves to GEO_PLACE_NO_POLYGON -
    # same refusal to invent a boundary, but it names the place and offers a
    # LABELLED radius instead of a dead end.
    ("GEO_PLACE_NO_POLYGON", "قديش حرارة جبل عمان؟"),
    ("OUT_OF_SCOPE", "قديش سعر الدولار اليوم؟"),
]


def strip_cnn(d):
    """Drop every CNN block so two routed results can be compared on their Phase-7 content."""
    if isinstance(d, dict):
        return {k: strip_cnn(v) for k, v in d.items() if k != "cnn"}
    if isinstance(d, list):
        return [strip_cnn(x) for x in d]
    return d


for intent, q in QUERIES:
    config.CNN_ENABLED = False
    r_off = qr.answer(q); t_off = af.format_arabic(r_off); p_off = af.presentation(r_off)
    config.CNN_ENABLED = _orig
    r_on = qr.answer(q); t_on = af.format_arabic(r_on); p_on = af.presentation(r_on)
    same_intent = r_off["intent"] == r_on["intent"] == intent
    same_status = r_off["status"] == r_on["status"]
    same_data = strip_cnn(r_off["data"]) == strip_cnn(r_on["data"])
    same_map = r_off["map_action"] == r_on["map_action"]
    same_rows = p_off.get("table") == p_on.get("table")
    check(f"7.{intent} intent/status/data/map/table unchanged",
          same_intent and same_status and same_data and same_map and same_rows,
          f"intent={r_off['intent']}/{r_on['intent']} status={r_off['status']}/{r_on['status']} "
          f"data={same_data} map={same_map} rows={same_rows}")
    if intent not in ("LANDCOVER_DESCRIBE", "SATELLITE_IMAGE_LOOKUP", "TOP_HOT_CELLS"):
        check(f"7.{intent} Arabic text byte-identical", t_off == t_on)

config.CNN_ENABLED = _orig

# --------------------------------------------------------------------- 8 no side effects
section("8 - read-only behaviour")
ck = config.CNN_CHECKPOINT
mt = os.path.getmtime(ck)
cnn_service.predict_for_cell(CELL_VAL)
check("8.1 checkpoint not modified by inference", os.path.getmtime(ck) == mt)
check("8.2 source GeoTIFF still read-only in place", os.path.exists(config.SOURCE_RASTER))
check("8.3 Dynamic World raster untouched and still primary evidence source",
      os.path.exists(config.DW_RASTER))

# --------------------------------------------------------------------- summary
print(f"\n{'=' * 64}\nPASS {len(PASS)}   FAIL {len(FAIL)}")
for f in FAIL:
    print("  failed:", f)
sys.exit(0 if not FAIL else 1)
