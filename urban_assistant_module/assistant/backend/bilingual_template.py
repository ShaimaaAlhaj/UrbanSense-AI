# -*- coding: utf-8 -*-
"""UrbanSense-AI Phase 6E — reliable deterministic bilingual (Arabic + English) caption generator v4.

Produces cautious, evidence-grounded captions from a SHARED structured representation. It never
invents building height/size, materials, tree species/forest, terrain, drainage, land-use, weather, or
objects — it only verbalises the structured land-cover attributes it is given.

Phase-6E honesty rules:
  * A level of `not_detected` is phrased as "no X DETECTED at this resolution" — a statement about
    detection, NOT a claim of confirmed physical absence.
  * A level of `uncertain` is phrased as "X uncertain / possibly present".
  * `negligible`/`low`/`medium`/`high` describe the OBSERVED area fraction.
  * Medium AND high uncertainty are communicated explicitly in both languages.

Input `struct` keys: dominant_land_cover, vegetation_level, builtup_density, bare_soil_level,
water_presence, uncertainty. Unknown/missing -> cautious "uncertain" wording.
"""
# natural phrasing (no English class tokens leak into Arabic, and vice-versa)
# NOTE: no building-height/size categories. Density is supported by Dynamic World built-fraction;
# building height/size is NOT observable at 10 m and is never emitted.
DOM_AR = {
    "dense_built": "عمران كثيف",
    "vegetated": "غطاء نباتي", "bare_open": "أرض مكشوفة", "water": "مسطّح مائي",
    "mixed_other": "غطاء مختلط", "mixed_built_vegetated": "مزيج من العمران والغطاء النباتي",
    "mixed_bare_built": "مزيج من العمران والأرض المكشوفة",
    "mixed_bare_vegetated": "مزيج من الغطاء النباتي والأرض المكشوفة",
    "uncertain": "غطاء غير مؤكد", "not_detected": "غطاء غير مؤكد",
}
DOM_EN = {
    "dense_built": "dense built-up land",
    "vegetated": "vegetation cover", "bare_open": "open bare ground", "water": "a water body",
    "mixed_other": "mixed land cover", "mixed_built_vegetated": "a mix of built-up and vegetation",
    "mixed_bare_built": "a mix of built-up and bare ground",
    "mixed_bare_vegetated": "a mix of vegetation and bare ground",
    "uncertain": "an uncertain land cover", "not_detected": "an uncertain land cover",
}
VEG_AR = {"high":"غطاء نباتي كثيف","medium":"غطاء نباتي متوسط","low":"غطاء نباتي متناثر",
          "negligible":"غطاء نباتي ضئيل جداً","uncertain":"غطاء نباتي غير مؤكد (قد يكون موجوداً)",
          "not_detected":"لم يُرصد غطاء نباتي عند هذه الدقة"}
BUILT_AR = {"high":"كثافة عمران مرتفعة","medium":"كثافة عمران متوسطة","low":"كثافة عمران منخفضة",
            "negligible":"عمران ضئيل جداً","uncertain":"كثافة عمران غير مؤكدة (قد يكون موجوداً)",
            "not_detected":"لم يُرصد عمران عند هذه الدقة"}
BARE_AR = {"high":"تربة مكشوفة واسعة","medium":"تربة مكشوفة متوسطة","low":"تربة مكشوفة قليلة",
           "negligible":"تربة مكشوفة ضئيلة جداً","uncertain":"تربة مكشوفة غير مؤكدة (قد تكون موجودة)",
           "not_detected":"لم تُرصد تربة مكشوفة عند هذه الدقة"}
VEG_EN = {"high":"dense vegetation","medium":"moderate vegetation","low":"sparse vegetation",
          "negligible":"negligible vegetation","uncertain":"uncertain vegetation (possibly present)",
          "not_detected":"no vegetation detected at this resolution"}
BUILT_EN = {"high":"high built-up density","medium":"moderate built-up density","low":"low built-up density",
            "negligible":"negligible built-up","uncertain":"uncertain built-up (possibly present)",
            "not_detected":"no built-up detected at this resolution"}
BARE_EN = {"high":"extensive bare soil","medium":"moderate bare soil","low":"sparse bare soil",
           "negligible":"negligible bare soil","uncertain":"uncertain bare soil (possibly present)",
           "not_detected":"no bare soil detected at this resolution"}
# water phrasing: present / not_detected (detection statement) / uncertain
WATER_AR = {"present":"مع وجود ماء","uncertain":"ووجود الماء غير مؤكد",
            "not_detected":"ولم يُرصد ماء عند هذه الدقة","negligible":"ولم يُرصد ماء عند هذه الدقة"}
WATER_EN = {"present":", and water present","uncertain":", and water presence uncertain",
            "not_detected":", and no water detected at this resolution",
            "negligible":", and no water detected at this resolution"}

def _g(d, k): return d.get(str(k), d["uncertain"])

def caption_ar(s):
    dom = DOM_AR.get(str(s.get("dominant_land_cover")), DOM_AR["uncertain"])
    parts = [f"رقعة فضائية بدقة ~10 م يغلب عليها {dom}",
             _g(VEG_AR, s.get("vegetation_level")), _g(BUILT_AR, s.get("builtup_density")),
             _g(BARE_AR, s.get("bare_soil_level"))]
    body = "، ".join(parts[1:])
    wp = str(s.get("water_presence"))
    if wp in WATER_AR: body += " " + WATER_AR[wp]
    txt = parts[0] + "؛ " + body + "."
    u = str(s.get("uncertainty"))
    if u == "high":   txt += " القراءة غير مؤكدة عند هذه الدقة."
    elif u == "medium": txt += " القراءة غير مؤكدة جزئياً عند هذه الدقة."
    return txt

def caption_en(s):
    dom = DOM_EN.get(str(s.get("dominant_land_cover")), DOM_EN["uncertain"])
    body = f"{_g(VEG_EN, s.get('vegetation_level'))}, {_g(BUILT_EN, s.get('builtup_density'))}, and {_g(BARE_EN, s.get('bare_soil_level'))}"
    txt = f"A ~10 m satellite patch dominated by {dom}, with {body}"
    wp = str(s.get("water_presence"))
    if wp in WATER_EN: txt += WATER_EN[wp]
    txt += "."
    u = str(s.get("uncertainty"))
    if u == "high":   txt += " This reading is uncertain at this resolution."
    elif u == "medium": txt += " This reading is partly uncertain at this resolution."
    return txt

def bilingual(struct):
    """Return (caption_ar, caption_en) — always available, never raises."""
    s = struct or {}
    try: return caption_ar(s), caption_en(s)
    except Exception:
        return ("رقعة فضائية؛ قراءة غير مؤكدة عند هذه الدقة.",
                "A satellite patch; reading uncertain at this resolution.")
