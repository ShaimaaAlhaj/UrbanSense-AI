# -*- coding: utf-8 -*-
"""Phase 10 regression suite: session memory, Arabic contextual references, multi-intent,
multi-image rendering and scenario context.

Run:  python test_conversation_integration.py      (from assistant/backend)

Checks that the new layer resolves references only against what THIS session was actually
shown, asks instead of guessing, keeps sessions isolated, never presents citywide scenario
results as one cell's result, and leaves Phase 7/8/9 behaviour untouched.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import answer_formatter as af
import config
import context_resolver as cr
import conversation as C
import query_router as qr
import scenario_service as ss
import session_store as S

PASS, FAIL = [], []
ARABIC = re.compile(r"[\u0600-\u06FF]")


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"   [{detail}]" if detail and not cond else ""))


def section(t):
    print("\n" + t)


def plain(s):
    return (s or "").replace("\u2066", "").replace("\u2069", "")


# --------------------------------------------------------------------- 1 memory
section("1 - session-scoped memory")
sid = S.new_id()
r1 = C.ask("شو أسخن 3 خلايا؟", sid)
check("1.1 ranking answered", r1["intent"] == "TOP_HOT_CELLS" and len(r1["rows"]) == 3)
st = S.get(sid)
ranked = [int(x["cell_id"]) for x in r1["rows"]]
check("1.2 the shown cells are remembered", st["cells"] == ranked, str(st["cells"]))
check("1.3 their origin is recorded", st["cells_origin"] == "ranking")
check("1.4 the metric in play is remembered", st["metric"] == "lst")
check("1.5 the ranking rows are kept", len(st["ranked"]) == 3)
r2 = C.ask("شو أولوية الخلية 48088؟", sid)
check("1.6 an explicit cell replaces the referent set", S.get(sid)["cells"] == [48088])
check("1.7 turn counter advances", S.get(sid)["turn"] >= 2)

# --------------------------------------------------------------------- 2 references
section("2 - Arabic contextual references")
sid2 = S.new_id()
C.ask("شو أسخن 3 خلايا؟", sid2)
cells2 = S.get(sid2)["cells"]
CASES = [
    ("ورجيني صورهم", "images"),
    ("شو درجة حرارتهم؟", "heat"),
    ("قارن بينهم", "compare"),
    ("اعرضهم على الخريطة", "map"),
]
for q, kind in CASES:
    r = C.ask(q, sid2)
    ok = r["intent"] == "MULTI" and r["context_used"] is True
    if kind == "images":
        ok = ok and len(r["images"]) == len(cells2) and \
             [e["cell_id"] for e in r["images"]] == cells2
    if kind == "heat":
        ok = ok and all(str(c) in plain(r["text"]) for c in cells2)
    if kind == "compare":
        ok = ok and r["rank_field"] == "compare" and len(r["rows"]) == len(cells2)
    if kind == "map":
        ok = ok and (r["map"] or {}).get("cells") == cells2
    check(f"2.{kind}  «{q}» resolved to the same cells", ok,
          f"{r['intent']}/{r['context_used']}/{r.get('rank_field')}")

check("2.5 the referent set survives several follow-ups", S.get(sid2)["cells"] == cells2)

# --------------------------------------------------------------------- 3 ambiguity
section("3 - ambiguous or unsupported references: ask, never invent")
fresh = S.new_id()
amb = C.ask("ورجيني صورهم", fresh)
check("3.1 a pronoun with no antecedent asks instead of guessing",
      amb["status"] == "CLARIFICATION_REQUIRED" and not amb["images"])
check("3.2 the question is Arabic and says what is missing",
      ARABIC.search(amb["text"]) and ("رقم الخلية" in amb["text"] or "مين" in amb["text"]))
sid3 = S.new_id()
C.ask("شو أسخن 3 خلايا؟", sid3)
sing = C.ask("شو حرارتها؟", sid3)
check("3.3 a singular pronoun over several cells asks which one",
      sing["status"] == "CLARIFICATION_REQUIRED" and "أي خلية" in sing["text"])
noscn = C.ask("شو صار بعد التدخل؟", S.new_id())
check("3.4 a scenario reference with no scenario run asks for the intervention",
      noscn["status"] == "CLARIFICATION_REQUIRED" and "سيناريو" in noscn["text"])
bare = C.ask("هدول؟", sid3)
check("3.5 a bare reference asks which aspect is wanted",
      bare["status"] == "CLARIFICATION_REQUIRED")
noplace = C.ask("ورجيني صور جبل عمان", S.new_id())
# Phase 11B: the place is now named and its location offered, but still NO cells, NO images
# and NO average are invented for a name with no verified boundary.
check("3.6 an unsupported place: no cells invented, no images, and the limit is stated",
      noplace["status"] == "CLARIFICATION_REQUIRED" and not noplace["images"]
      and not (noplace["map"] or {}).get("cells")
      # Phase 12C TASK 7 wording; the claim and every other condition are unchanged
      and "حدود الحي الدقيقة مش متوفرة" in noplace["text"] and "دائرة" in noplace["text"],
      f"{noplace['status']}/{noplace['text'][:40]}")

# --------------------------------------------------------------------- 4 isolation + reset
section("4 - session isolation and context reset")
a, b = S.new_id(), S.new_id()
C.ask("شو أسخن 3 خلايا؟", a)
C.ask("شو الغطاء الأرضي في الخلية 108011؟", b)
check("4.1 two sessions keep different referent sets",
      S.get(a)["cells"] != S.get(b)["cells"], f"{S.get(a)['cells']} vs {S.get(b)['cells']}")
rb = C.ask("ورجيني صورهم", b)
check("4.2 session B resolves to ITS own cell",
      [e["cell_id"] for e in rb["images"]] == [108011], str([e["cell_id"] for e in rb["images"]]))
ra = C.ask("ورجيني صورهم", a)
check("4.3 session A is unaffected by B",
      [e["cell_id"] for e in ra["images"]] == S.get(a)["cells"])
rst = C.ask("ابدأ من جديد", a)
check("4.4 reset acknowledged", rst["intent"] == "CONTEXT_RESET")
check("4.5 memory is actually cleared", S.get(a)["cells"] == [] and S.get(a)["scenario"] is None)
after = C.ask("ورجيني صورهم", a)
check("4.6 after a reset a pronoun has nothing to resolve to",
      after["status"] == "CLARIFICATION_REQUIRED")

# --------------------------------------------------------------------- 5 multi-intent
section("5 - multi-intent in one message")
sid5 = S.new_id()
multi = C.ask("وريني صور الخلايا 48088 و71198 و108011 وشو حرارتهم وأولويتهم", sid5)
txt = plain(multi["text"])
check("5.1 three cells parsed from Arabic conjunctions",
      [e["cell_id"] for e in multi["images"]] == [48088, 71198, 108011],
      str([e["cell_id"] for e in multi["images"]]))
check("5.2 heat section present for all three",
      all(f"الخلية {c}" in txt for c in (48088, 71198, 108011)) and "43.804" in txt)
check("5.3 HPI section present", "HPI" in txt and "57.111" in txt)
check("5.4 both caveats kept", "مش درجة حرارة الجو" in txt and "مؤشر HPI تجريبي" in txt)
check("5.5 map action carries exactly those cells",
      (multi["map"] or {}).get("cells") == [48088, 71198, 108011])
lc = C.ask("شو الغطاء الأرضي للخلايا 48088 و108011؟", S.new_id())
check("5.6 land-cover for several cells uses the evidence captions",
      "الغطاء الأرضي" in lc["text"] and "48088" in plain(lc["text"]) and "108011" in plain(lc["text"]))

# --------------------------------------------------------------------- 6 images
section("6 - multiple images: association, metadata, pagination")
check("6.1 every image carries its own cell id",
      all(e["cell_id"] in (48088, 71198, 108011) for e in multi["images"]))
check("6.2 every image carries its own coordinates",
      all(e["latitude"] is not None and e["longitude"] is not None for e in multi["images"]))
lats = [e["latitude"] for e in multi["images"]]
check("6.3 the coordinates differ per cell (not one copied over)", len(set(lats)) == 3, str(lats))
check("6.4 each image URL points at its own cell",
      all(e["url"] == f"/api/image/{e['cell_id']}" for e in multi["images"] if e["url"]))
check("6.5 source metadata present per image",
      all(e.get("source") for e in multi["images"] if e["status"] == "OK"))
check("6.6 no image is served for a mismatched cell",
      not any(e["status"] == "MISMATCH" for e in multi["images"]))
many = "وريني صور الخلايا " + " و".join(str(c) for c in
        [48088, 71198, 108011, 56137, 56141, 222177, 10135, 161097, 70131, 121193, 118194,
         202252, 35148, 83228])
rmany = C.ask(many, S.new_id())
check("6.7 a large request is capped, not truncated silently",
      len(rmany["images"]) == C.IMAGES_MAX and rmany["images_more"] == 2,
      f"{len(rmany['images'])}/{rmany['images_more']}")
check("6.8 the cap is stated to the user in Arabic", "باقي" in rmany["text"])
missing = C.ask("وريني صور الخلايا 48088 و999999", S.new_id())
check("6.9 a cell with no image is named, and absence is explained",
      any(e["status"] != "OK" for e in missing["images"]) and "غياب الصورة" in missing["text"])

# --------------------------------------------------------------------- 7 scenario context
section("7 - scenario context")
sid7 = S.new_id()
run = C.ask("شو بصير لو زدنا التشجير 3 نقاط مئوية؟", sid7)
check("7.1 scenario executed through the existing engine", run["intent"] == "SCENARIO_RUN"
      and run["status"] == "OK")
sc = S.get(sid7)["scenario"]
check("7.2 the scenario spec is remembered",
      sc and sc["spec"]["type"] == "trees" and sc["spec"]["parameters"]["tree_increase_pp"] == 3.0)
fu = C.ask("شو صار بعد التدخل؟", sid7)
check("7.3 the follow-up re-presents THAT scenario without re-asking",
      fu["intent"] == "SCENARIO_FOLLOWUP" and "زيادة الغطاء الشجري" in fu["text"])
check("7.4 citywide numbers are labelled citywide",
      "على مستوى المدينة" in fu["text"] and "كل خلايا عمّان" in fu["text"])
hit = C.ask("شو صار بالخلية 56137 بعد التدخل؟", sid7)
ht = plain(hit["text"])
check("7.5 a modified cell gets ITS own engine values",
      hit["intent"] == "SCENARIO_FOLLOWUP" and "48.021" in ht and "49.096" in ht)
check("7.6 the three LST concepts stay distinct in the follow-up",
      "المرصودة" in ht and "خط الأساس المتوقَّع" in ht and "المحاكاة بعد التدخّل" in ht)
miss = C.ask("شو صار بالخلية 48088 بعد التدخل؟", sid7)
mt = plain(miss["text"])
check("7.7 an unmodified cell is told so, not given the citywide mean",
      "ما تغيّرت بهالسيناريو" in mt and "مش نتيجة هاي الخلية" in mt)
check("7.8 the citywide mean is NOT quoted as that cell's result", "-0.37" not in mt)
det = ss.cell_detail(sc["spec"], 48088)
check("7.9 cell_detail reports unmodified cells honestly",
      det and det["modified"] is False and det["delta_lst_c"] == 0.0)
det2 = ss.cell_detail(sc["spec"], 56137)
check("7.10 cell_detail values come from the engine's own per-cell output",
      det2 and det2["modified"] and abs(det2["delta_lst_c"] - (-1.075)) < 0.002, str(det2))
nolevel = C.ask("طيب لو زدنا التشجير؟", S.new_id())
check("7.11 a scenario without a level still asks, never assumes",
      nolevel["status"] == "CLARIFICATION_REQUIRED")
check("7.12 no sub-area scope is invented",
      ss.run({"type": "trees", "parameters": {"tree_increase_pp": 3},
              "scope": "area"})["status"] == "INVALID_INPUT")

# --------------------------------------------------------------------- 8 no regression
section("8 - Phase 7/8/9 behaviour unchanged")
REG = [("CELL_LST", "قديش حرارة الخلية 48088؟"),
       ("CELL_HPI", "شو أولوية الخلية 48088؟"),
       ("TOP_HOT_CELLS", "شو أسخن 3 خلايا؟"),
       ("TOP_HPI_CELLS", "أعلى 5 خلايا بمؤشر الأولوية"),
       ("SATELLITE_IMAGE_LOOKUP", "وريني صورة الخلية 48088"),
       ("LANDCOVER_DESCRIBE", "شو الغطاء الأرضي في الخلية 108011؟"),
       ("MAP_REQUEST", "افتحي خريطة الحرارة"),
       # Phase 11B: a known neighbourhood name now resolves to GEO_PLACE_NO_POLYGON -
       # same refusal to invent a boundary, but it names the place and offers a
       # LABELLED radius instead of a dead end.
       ("GEO_PLACE_NO_POLYGON", "قديش حرارة جبل عمان؟"),
       ("OUT_OF_SCOPE", "قديش سعر الدولار اليوم؟")]
for intent, q in REG:
    direct = qr.answer(q)
    conv = C.ask(q, S.new_id())
    check(f"8.{intent} same intent through the conversation layer",
          conv["intent"] == intent == direct["intent"], f"{conv['intent']} vs {direct['intent']}")
    check(f"8.{intent} same Arabic text as the stateless path",
          conv["text"] == af.format_arabic(direct) or conv["intent"] == "MULTI")
cap = qr.answer("شو الغطاء الأرضي في الخلية 108011؟")["data"]["caption"]
check("8.dw Dynamic World still the primary evidence",
      "dynamic_world_v1" in (cap.get("evidence_sources") or []))
check("8.cnn CNN still attached as the secondary block",
      (cap.get("cnn") or {}).get("status") == "OK")
icap = [e for e in multi["images"] if e["cell_id"] == 108011]
check("8.cap image captions come from the evidence service",
      icap and icap[0]["evidence"] and icap[0]["evidence"]["sources"]
      and "dynamic_world_v1" in icap[0]["evidence"]["sources"])

# --------------------------------------------------------------------- 9 rollback
section("9 - rollback")
_orig = config.CONVERSATION_ENABLED
config.CONVERSATION_ENABLED = False
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import api  # noqa: E402
p_off = api.answer_payload("شو أسخن 3 خلايا؟", "ignored")
check("9.1 flag off returns the stateless Phase-9 payload",
      p_off["intent"] is None if "intent" in p_off else True)
check("9.2 flag off still answers correctly", len(p_off["rows"]) == 3 and p_off["images"] == [])
config.CONVERSATION_ENABLED = _orig
p_on = api.answer_payload("شو أسخن 3 خلايا؟", S.new_id())
check("9.3 flag back on restores the conversation layer", p_on["intent"] == "TOP_HOT_CELLS")
check("9.4 session store is in-process only (nothing written to disk)",
      not any(f.startswith("session") and f.endswith((".json", ".db", ".pkl"))
              for f in os.listdir(os.path.dirname(os.path.abspath(__file__)))))

# ===================================================================== 10 - Phase 10C
# The exact multi-turn interactions real users hit, which the earlier suites missed.
section("10 - Phase 10C: real-user multi-turn interactions")

import image_resolver as IR  # noqa: E402

# 10.1 the assistant offers an alternative; a bare yes runs exactly what was offered
for word in ("اعطيني", "اه", "تمام", "يلا"):
    sid = S.new_id()
    first = C.ask("شو درجة حرارة الجو اليوم بعمان؟", sid)
    second = C.ask(word, sid)
    check(f"10.1 «{word}» resolves the pending offer",
          first["status"] == "OUT_OF_SCOPE" and second["status"] == "OK"
          and second["intent"] == "AREA_LST" and second["context_used"] is True,
          f"{second['intent']}/{second['status']}")

# a yes with no offer on the table must not be routed as if it were a question
sid = S.new_id()
bare = C.ask("اه", sid)
check("10.2 a bare yes with no pending offer is answered honestly, not OUT_OF_SCOPE",
      bare["status"] == "CLARIFICATION_REQUIRED" and "اقتراح" in plain(bare["text"]))

# an offer lives exactly one turn
sid = S.new_id()
C.ask("شو درجة حرارة الجو اليوم بعمان؟", sid)
C.ask("وين أعلى 5 خلايا حرارة؟", sid)          # a real question clears the offer
stale = C.ask("اعطيني", sid)
check("10.3 an offer does not survive an unrelated turn",
      stale["status"] == "CLARIFICATION_REQUIRED")

# "no" is understood as a refusal, not as a question
sid = S.new_id()
C.ask("شو درجة حرارة الجو اليوم بعمان؟", sid)
no = C.ask("لا", sid)
check("10.4 «لا» declines the offer", no["intent"] == "OFFER_DECLINED" and no["status"] == "OK")

# a question that merely CONTAINS a confirmation word is still a question
sid = S.new_id()
notyes = C.ask("تمام شو حرارة الخلية 71198؟", sid)
check("10.5 a confirmation word inside a real question is not swallowed",
      notyes["intent"] == "CELL_LST" and notyes["status"] == "OK", notyes["intent"])

# 10.6 images for the cells just ranked, without asking for ids again
for phrasing in ("عندك صورة الهم؟", "ورجيني صورهم", "بدي صورهم", "عندك صور الهم"):
    sid = S.new_id()
    top = C.ask("وين أعلى 5 خلايا حرارة؟", sid)
    imgs = C.ask(phrasing, sid)
    ranked = [r["cell_id"] for r in top["rows"]]
    got = [e["cell_id"] for e in imgs["images"]]
    check(f"10.6 «{phrasing}» returns the ranked cells' images",
          imgs["status"] == "OK" and imgs["context_used"] is True
          and got == ranked and all(e["status"] == "OK" for e in imgs["images"]),
          f"{imgs['intent']}/{imgs['status']} got={got} ranked={ranked}")
    check(f"10.6b «{phrasing}» never asks for cell ids again",
          "اكتبي رقمها" not in plain(imgs["text"]) and "لأي خلية" not in plain(imgs["text"]))

# 10.7 ONE authoritative image-availability resolver: map and chat must agree
for cid in (71198, 86248, 48088, 108011):
    chat = C.ask(f"وريني صورة الخلية {cid}", S.new_id())
    check(f"10.7 cell {cid}: resolver and chat agree on availability",
          IR.has_image(cid) == (chat["status"] == "OK"),
          f"has_image={IR.has_image(cid)} chat={chat['status']}")

check("10.8 the two cells the map used to call unavailable do have images",
      IR.has_image(71198) and IR.has_image(86248)
      and IR.resolve(71198).get("dataset") == "operational_targeted_185")

# the endpoint the map now asks, rather than the static research-500 flag in the page
_avail = {}
for cid in (71198, 86248, 999999):
    try:
        _avail[cid] = bool(IR.has_image(cid))
    except Exception:
        _avail[cid] = None
check("10.9 availability is answerable per cell without loading image bytes",
      _avail[71198] is True and _avail[86248] is True and _avail[999999] is False)

print(f"\n{'=' * 64}\nPASS {len(PASS)}   FAIL {len(FAIL)}")
for f in FAIL:
    print("  failed:", f)
sys.exit(0 if not FAIL else 1)
