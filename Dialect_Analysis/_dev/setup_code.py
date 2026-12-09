"""Shared setup + helpers for the Amman Urban Assistant dialect-dataset analysis.
Pure analysis (read-only): never writes back to the raw datasets. This same code is
embedded as the SETUP cell of each deliverable notebook so every notebook is
self-contained and reproducible on Kaggle / Colab (just set DATA_DIR)."""
import os, re, io, json, sys, collections, math
import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import arabic_reshaper
from bidi.algorithm import get_display

# --- paths (override DATA_DIR on Kaggle/Colab) --------------------------------
DATA_DIR = os.environ.get("DIALECT_DATA_DIR", r"D:\Dialect_Datasets")
OUT_DIR  = os.environ.get("DIALECT_OUT_DIR",  r"D:\Dialect_Analysis")
VIZ_DIR  = os.path.join(OUT_DIR, "visualizations")
os.makedirs(VIZ_DIR, exist_ok=True)

# --- Arabic-capable font for matplotlib ---------------------------------------
def _pick_arabic_font():
    for cand in ["Tahoma", "Arial", "Segoe UI", "Times New Roman"]:
        try:
            path = fm.findfont(fm.FontProperties(family=cand), fallback_to_default=False)
            if path and os.path.exists(path):
                fm.fontManager.addfont(path)
                return fm.FontProperties(fname=path).get_name()
        except Exception:
            continue
    return None
_AR_FONT = _pick_arabic_font()
if _AR_FONT:
    plt.rcParams["font.family"] = _AR_FONT
plt.rcParams["axes.unicode_minus"] = False

def ar(s):
    """Shape + reorder Arabic so matplotlib renders it connected and RTL-correct."""
    try:
        return get_display(arabic_reshaper.reshape(str(s)))
    except Exception:
        return str(s)

# --- Arabic text helpers (analysis only; raw data never mutated) ---------------
_TASHKEEL = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")
_TATWEEL  = re.compile(r"\u0640")
_ZEROWIDTH = re.compile(r"[\u200b\u200c\u200d\u200e\u200f\ufeff]")
_ARABIC_CHAR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_CHAR  = re.compile(r"[A-Za-z]")
_WORD = re.compile(r"[A-Za-z]+|[\u0621-\u064A\u0671-\u06D3]+")
_ARABIZI = re.compile(r"\b(?=[a-z]*[2379])[a-z0-9]{2,}\b", re.I)  # latin+digit tokens (3,7,9,2)

def strip_tashkeel(s): return _TASHKEEL.sub("", _TATWEEL.sub("", str(s)))

def normalize_ar(s):
    """Light normalization for vocab/overlap stats ONLY (not applied to raw data)."""
    s = strip_tashkeel(_ZEROWIDTH.sub("", str(s)))
    s = re.sub(r"[إأآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي").replace("ة", "ه")
    return s.strip()

def tokenize(s, normalize=False):
    s = normalize_ar(s) if normalize else strip_tashkeel(str(s))
    return _WORD.findall(s)

def arabic_ratio(s):
    s = str(s); letters = [c for c in s if c.isalpha()]
    if not letters: return 0.0
    return sum(1 for c in letters if _ARABIC_CHAR.match(c)) / len(letters)

def has_arabic(s): return bool(_ARABIC_CHAR.search(str(s)))
def has_latin(s):  return bool(_LATIN_CHAR.search(str(s)))
def is_code_switch(s): return has_arabic(s) and has_latin(s)
def zero_width_count(s): return len(_ZEROWIDTH.findall(str(s)))
def arabizi_tokens(s): return _ARABIC_CHAR.search(str(s)) is None and _ARABIZI.findall(str(s))

# --- loaders ------------------------------------------------------------------
ALEX = {"Jordan": "Alexandria_Jordan", "Palestine": "Alexandria_Palestine"}
SPLITS_ALEX = {"train": "train-00000-of-00001.parquet",
               "dev": "dev-00000-of-00001.parquet",
               "test": "test-00000-of-00001.parquet"}

def load_alexandria(country, split):
    return pd.read_parquet(os.path.join(DATA_DIR, ALEX[country], SPLITS_ALEX[split]))

def alex_turns(df, country, split):
    """Flatten conversations -> one row per dialectal turn."""
    rows = []
    for _, r in df.iterrows():
        conv = r["dialectal_conversation"]
        conv = list(conv) if conv is not None else []
        for t in conv:
            if isinstance(t, dict):
                rows.append({"country": country, "split": split, "conv_id": r["conv_id"],
                             "domain": r["domain"], "dialect": r["dialect"],
                             "speaker": t.get("speaker"), "text": t.get("text", "")})
    return pd.DataFrame(rows)

def load_joda(split):
    f = {"train": "diacritized_train_set.xlsx", "valid": "diacritized_valid_set.xlsx",
         "test": "diacritized_test_set.xlsx"}[split]
    return pd.read_excel(os.path.join(DATA_DIR, "JODA", "Dataset", f), engine="openpyxl")

def load_maknuune():
    return pd.read_csv(os.path.join(DATA_DIR, "Maknuune", "maknuune-v1.0.1", "maknuune-v1.0.1.tsv"),
                       sep="\t", dtype=str, keep_default_na=False)

print("setup OK | arabic font:", _AR_FONT, "| DATA_DIR:", DATA_DIR)
