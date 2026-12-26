# -*- coding: utf-8 -*-
"""Read-only loader and query helper for public municipal complaints in Amman."""
import os
import re
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.abspath(
    os.path.join(HERE, "..", "..", "data", "complaints", "amman_complaints_master.csv")
)

CATEGORY_KEYWORDS = {
    "هبوطات وتلف طبقات الإسفلت والحفر": [
        "حفر", "حفرة", "كسور", "كسر", "تلف", "اسفلت", "إسفلت", "زفتة", "هبوط", "تشققات", "شوارع مكسرة",
    ],
    "أزمات وازدحامات مرورية": [
        "ازمة", "أزمة", "ازدحام", "زحمة", "سير", "اختناق", "توقف", "عجقة",
    ],
    "أعمال الطرق والتحويلات المرورية": [
        "تحويلة", "تحويلات", "اعمال", "أعمال", "حفريات", "صيانة", "اغلاق", "إغلاق",
    ],
    "إشارات مرورية ومفترقات وطرق التفافية": [
        "اشارة", "إشارة", "اشارات", "إشارات", "مفترق", "تقاطع", "التفاف", "التفافية", "دوار",
    ],
    "جسور وممرات وأنفاق المشاة والسلامة المرورية": [
        "جسر", "جسور", "مشاة", "ممر", "نفق", "انفاق", "أنفاق", "سلامة مرورية",
    ],
    "أرصفة وإنارة وعوائق سلامة مرورية": [
        "رصيف", "ارصفة", "أرصفة", "انارة", "إنارة", "اضاءة", "إضاءة", "عوائق", "مطب", "مطبات",
    ],
    "خدمات النقل العام والباص السريع": [
        "باص", "نقل", "مواصلات", "الباص السريع", "حافلة", "موقف",
    ],
    "تصريف مياه الأمطار وفيضان المناهيل": [
        "امطار", "أمطار", "مطر", "مناهيل", "منهول", "فيضان", "تصريف", "صرف صحي", "غرق",
    ],
}

KNOWN_LOCATIONS = [
    "صويلح", "الجبيهة", "زهران", "العبدلي", "مرج الحمام",
    "تلاع العلي", "المدينة", "وادي السير", "ناعور", "طارق",
    "طبربور", "خلدا", "ماركا", "القويسمة", "ابو نصير", "أبو نصير",
]

_CACHE_DF = None


def _norm(text: str) -> str:
    text = str(text or "")
    text = re.sub(r"[إأآا]", "ا", text)
    text = re.sub(r"ى", "ي", text)
    text = re.sub(r"ة", "ه", text)
    text = re.sub(r"[ًٌٍَُِّْـ]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def load_complaints() -> pd.DataFrame:
    global _CACHE_DF
    if _CACHE_DF is None:
        if not os.path.exists(DATA_PATH):
            return pd.DataFrame()
        df = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
        df["_norm_text"] = (
            df["عنوان_الشكوى"].fillna("") + " " + df["نص_الشكوى_الكامل"].fillna("")
        ).apply(_norm)
        df["_norm_loc"] = (
            df["المنطقة_في_عمان"].fillna("") + " " + df["الشارع_أو_المعلم_المحدد"].fillna("")
        ).apply(_norm)
        df["_norm_cat"] = df["تصنيف_الشكوى"].fillna("").apply(_norm)
        _CACHE_DF = df
    return _CACHE_DF


def detect_category(query: str):
    q = _norm(query)
    for cat, kws in CATEGORY_KEYWORDS.items():
        if any(_norm(k) in q for k in kws):
            return cat
    return None


def detect_location(query: str):
    q = _norm(query)
    for loc in KNOWN_LOCATIONS:
        if _norm(loc) in q:
            return loc
    return None


def query_complaints(query: str = "", category: str = None, location: str = None) -> dict:
    df = load_complaints()
    if df.empty:
        return {"count": 0, "items": [], "category": category, "location": location, "error": "dataset_missing"}

    cat = category or detect_category(query)
    loc = location or detect_location(query)

    res = df.copy()
    if loc:
        nloc = _norm(loc)
        res = res[res["_norm_loc"].str.contains(nloc, na=False) | res["_norm_text"].str.contains(nloc, na=False)]
    if cat:
        ncat = _norm(cat)
        res = res[res["_norm_cat"] == ncat]

    if "تاريخ_النشر" in res.columns:
        res = res.sort_values(by="تاريخ_النشر", ascending=False)

    items = []
    for _, row in res.head(5).iterrows():
        items.append({
            "id": row.get("رقم_الشكوى", ""),
            "title": row.get("عنوان_الشكوى", ""),
            "category": row.get("تصنيف_الشكوى", ""),
            "location": row.get("المنطقة_في_عمان", ""),
            "street": row.get("الشارع_أو_المعلم_المحدد", ""),
            "date": str(row.get("تاريخ_النشر", "")),
            "status": row.get("حالة_معالجة_الشكوى", "غير محدد"),
            "source": row.get("اسم_المصدر_الإخباري", ""),
        })

    return {
        "count": int(len(res)),
        "category": cat,
        "location": loc,
        "public_note": "بيانات شكاوى إخبارية وعامة منزوعة البيانات الشخصية.",
        "items": items,
    }