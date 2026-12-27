# -*- coding: utf-8 -*-
"""
UrbanSense-AI | Complaints Module — Standalone Dynamic Query-Driven Dashboard API
=================================================================================
100% standalone inside complaints_module/dashboard/ (leaves urban_assistant_module untouched).

Run with:
    python complaints_module\dashboard\dynamic_dashboard_api.py
Open in browser:
    http://127.0.0.1:8720

Capabilities:
- GET  /                   : Interactive RTL Amman Urban Twin AI Dashboard UI
- GET  /api/default        : Full 146-complaint default state (KPIs + 5 Charts + Map + SRL Table)
- POST /api/query          : Dynamic question-driven filtering via BGE-M3 + E5 + BM25+ RRF +
                               Cross-Encoder + OOD Guard + Offline Ollama (qwen2.5:3b) Jordanian Answer
                               + MARBERTv2 Dialect Intent (http://127.0.0.1:8790/predict)
- POST /api/voice_query    : Audio upload/recording -> Layer-1 Noise Gate -> Faster-Whisper -> Dynamic Dashboard
- GET  /api/audio_samples  : Lists the 8 saved real Jordanian audio samples + 4 noise traps
- POST /api/test_sample/{id}: One-click live voice demo on saved audio files
"""

import json
import os
import re
import sys
import tempfile
import time
import urllib.request
import warnings
from collections import Counter
from typing import Optional

import numpy as np
import pandas as pd
import torch
import uvicorn
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from transformers import AutoModel, AutoTokenizer

warnings.filterwarnings("ignore")

DASH_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(DASH_DIR))
sys.path.insert(0, os.path.join(REPO_ROOT, "complaints_module", "scripts"))
sys.path.insert(0, os.path.join(REPO_ROOT, "complaints_module", "service"))

from importlib import import_module
_p5a = import_module("04_cosine_similarity_and_srl_ner")
norm_ar_simple = _p5a.norm_ar_simple
detect_district_from_text = _p5a.detect_district_from_text

from voice_and_noise_guard import OfflineWhisperEngine, OutOfDomainGuard, norm_ar_guard, strip_conversational_fillers
from jordanian_ollama_rag import OfflineJordanianRAGEngine

# Explicit Lexical Category Anchors (prevents conversational filler from ever misrouting the topic!)
CATEGORY_LEXICAL_ANCHORS = {
    "أزمات وازدحامات مرورية": [
        "ازمه", "ازمات", "ازدحام", "ازدحامات", "عجقه", "زحمه", "زحام", "تباطؤ", "كثافه", "حادث", "حوادث", "تصادم", "اختناق", "بتجلط",
    ],
    "إشارات مرورية ومفترقات وطرق التفافية": [
        "اشاره", "اشارات", "ضوئيه", "مفترق", "مفترقات", "التفافيه", "التفاف", "خربانه", "مطفيه",
    ],
    "جسور وممرات وأنفاق المشاة والسلامة المرورية": [
        "مشاه", "جسر", "جسور", "دهس", "عبور", "تقطع", "سياج",
    ],
    "أعمال الطرق والتحويلات المرورية": [
        "حفريات", "تحويله", "تحويلات", "اعمال", "اغلاق", "تجار", "تعويض", "عطاء",
    ],
    "تصريف مياه الأمطار وفيضان المناهيل": [
        "امطار", "مطر", "شتا", "شتاء", "فيضان", "فيضانات", "مناهل", "مناهيل", "منهل", "تصريف", "غرق", "غرقت", "طافت", "مي", "مياه", "عباره", "عبارات",
    ],
    "أرصفة وإنارة وعوائق سلامة مرورية": [
        "اناره", "انوار", "عتمه", "ضو", "طافي", "طافيه", "اعمده", "عمود", "كهرباء", "رصيف", "ارصفه", "عواكس", "مصباح",
    ],
    "هبوطات وتلف طبقات الإسفلت والحفر": [
        "حفر", "حفره", "جور", "جوره", "هبوط", "هبوطات", "اسفلت", "تعبيد", "تزفيت", "زفته", "مطبات", "مطب", "مكسر", "تلف",
    ],
    "خدمات النقل العام والباص السريع": [
        "باص", "حافله", "حافلات", "نقل", "مواصلات", "ركاب", "اكتظاظ", "ملان", "موقف", "بتتاخر",
    ],
}


def compute_category_lexical_hits(cleaned_query: str) -> dict[str, int]:
    toks = norm_ar_guard(cleaned_query).split()
    hits = {c: 0 for c in CATEGORY_LEXICAL_ANCHORS}
    for tok in toks:
        cands = [tok]
        for pref in ("وال", "بال", "عال", "لل", "فال", "ال", "و", "ب", "ع", "ل"):
            if tok.startswith(pref) and len(tok) - len(pref) >= 2:
                cands.append(tok[len(pref):])
        for cat, kws in CATEGORY_LEXICAL_ANCHORS.items():
            if any(c in kws for c in cands):
                hits[cat] += 1
    return hits

CAT_SHORT = {
    "أزمات وازدحامات مرورية":                       "أزمات مرورية",
    "إشارات مرورية ومفترقات وطرق التفافية":          "إشارات ومفترقات",
    "جسور وممرات وأنفاق المشاة والسلامة المرورية":   "جسور المشاة",
    "أعمال الطرق والتحويلات المرورية":               "أعمال وتحويلات",
    "تصريف مياه الأمطار وفيضان المناهيل":            "أمطار ومناهيل",
    "أرصفة وإنارة وعوائق سلامة مرورية":              "أرصفة وإنارة",
    "هبوطات وتلف طبقات الإسفلت والحفر":              "حفر وإسفلت",
    "خدمات النقل العام والباص السريع":               "النقل والباص",
}

GENERAL_DISTRICT_TRIGGERS = [
    "شو مشاكل", "ايش مشاكل", "ما مشاكل", "شو شكاوي", "شو الشكاوي", "كل شكاوي",
    "جميع شكاوي", "اعرض شكاوي", "فرجيني شكاوي", "مشاكل منطقه", "شكاوي منطقه",
]


def detect_ollama_model() -> str:
    import requests
    try:
        r = requests.get("http://127.0.0.1:11434/api/tags", timeout=3)
        models = [m["name"] for m in r.json().get("models", [])]
        # Prefer Aya-Expanse-8B (#1 Arabic LLM) -> Gemma3 -> Qwen2.5
        for pref in ("aya-expanse:8b", "aya-expanse", "gemma3:4b", "qwen2.5:7b", "qwen2.5:3b", "qwen2.5", "llama3"):
            for m in models:
                if pref in m.lower():
                    return m
        if models:
            return models[0]
    except Exception:
        pass
    return "aya-expanse:8b"


class DashboardEngine:
    """Lazy-cached SOTA NLP + Dynamic Analytics + Offline Ollama Backend."""
    def __init__(self):
        proc_dir = os.path.join(REPO_ROOT, "complaints_module", "data", "processed")
        models_dir = os.path.join(REPO_ROOT, "complaints_module", "models")

        df_main = pd.read_csv(os.path.join(proc_dir, "Amman_Complaints_NLP_Ready_146.csv"), encoding="utf-8-sig")
        df_srl = pd.read_csv(os.path.join(proc_dir, "Amman_Complaints_Entities_SRL_146.csv"), encoding="utf-8-sig")
        srl_cols = [
            "رقم_الشكوى", "الفاعل_المستخرج_Stanza", "فئة_الفاعل",
            "الفعل_المستخرج_Stanza", "نوع_الفعل_أو_الحدث",
            "المشكلة_أو_المفعول_Stanza", "المتضرر_المستخرج",
        ]
        self.df = df_main.merge(df_srl[srl_cols], on="رقم_الشكوى", how="left")
        self.df["short_id"] = self.df["رقم_الشكوى"].str.replace("AMM-COMP-", "#", regex=False)

        self.ollama_model = detect_ollama_model()
        self.rag = OfflineJordanianRAGEngine(REPO_ROOT, ollama_model=self.ollama_model)
        self.ood_guard = OutOfDomainGuard(
            np.load(os.path.join(models_dir, "embeddings_bge_m3.npy")),
            np.load(os.path.join(models_dir, "embeddings_bge_m3_catdesc.npy")),
            semantic_threshold=0.56,
        )

        # Lazy-loaded encoders (loaded once on first query and kept in RAM)
        self._bge_tok = None
        self._bge_mod = None
        self._e5_tok = None
        self._e5_mod = None
        self._whisper = None

    def _ensure_encoders(self):
        if self._bge_mod is None:
            print("[DashboardEngine] Loading BGE-M3 (1024d) & Multilingual-E5 (768d) encoders into RAM...")
            self._bge_tok = AutoTokenizer.from_pretrained("BAAI/bge-m3")
            self._bge_mod = AutoModel.from_pretrained("BAAI/bge-m3").eval()
            self._e5_tok = AutoTokenizer.from_pretrained("intfloat/multilingual-e5-base")
            self._e5_mod = AutoModel.from_pretrained("intfloat/multilingual-e5-base").eval()

    def _ensure_whisper(self):
        if self._whisper is None:
            print("[DashboardEngine] Loading Offline Faster-Whisper ('large-v3-turbo' 809M int8 + Silero VAD)...")
            self._whisper = OfflineWhisperEngine(model_size="large-v3-turbo")

    def encode_query(self, query: str) -> tuple[np.ndarray, np.ndarray]:
        self._ensure_encoders()
        with torch.no_grad():
            enc_b = self._bge_tok([query], padding=True, truncation=True, max_length=96, return_tensors="pt")
            out_b = self._bge_mod(**enc_b).last_hidden_state[:, 0]
            q_bge = torch.nn.functional.normalize(out_b, p=2, dim=1).cpu().numpy()[0].astype(np.float32)

            enc_e = self._e5_tok([f"query: {query}"], padding=True, truncation=True, max_length=96, return_tensors="pt")
            out_e = self._e5_mod(**enc_e).last_hidden_state
            mask = enc_e["attention_mask"].unsqueeze(-1).expand(out_e.size()).float()
            pooled = torch.sum(out_e * mask, dim=1) / torch.clamp(mask.sum(dim=1), min=1e-9)
            q_e5 = torch.nn.functional.normalize(pooled, p=2, dim=1).cpu().numpy()[0].astype(np.float32)
        return q_bge, q_e5

    def serialize_dashboard_state(self, sub_df: pd.DataFrame, scores_by_id: Optional[dict] = None) -> dict:
        n = len(sub_df)
        if n == 0:
            return {"kpis": {"total": 0}, "charts": {}, "map_points": [], "records": []}

        unresolved = int((sub_df["حالة_معالجة_الشكوى"] == "لم يتم الحل").sum())
        resolved = int((sub_df["حالة_معالجة_الشكوى"] == "تم الحل").sum())
        unknown = int((sub_df["حالة_معالجة_الشكوى"] == "غير معروف").sum())
        valid_lst = sub_df["cell_lst_c"].dropna()
        avg_lst = round(float(valid_lst.mean()), 1) if len(valid_lst) else 43.3
        max_lst = round(float(valid_lst.max()), 1) if len(valid_lst) else 49.8
        high_heat = int(sub_df["cell_hpi_tier"].isin(["High", "Critical"]).sum())

        cat_counts = sub_df["تصنيف_الشكوى"].value_counts()
        dist_counts = sub_df["المنطقة_في_عمان"].value_counts()
        auth_counts = sub_df["الجهة_المعنية_بالمعالجة"].value_counts()
        season_order = ["الشتاء", "الربيع", "الصيف", "الخريف"]
        season_counts = {s: int((sub_df["season"] == s).sum()) for s in season_order}
        year_counts = sub_df["year"].value_counts().sort_index()
        actor_counts = sub_df["فئة_الفاعل"].fillna("غير محدد").value_counts()
        action_counts = sub_df["نوع_الفعل_أو_الحدث"].fillna("غير محدد").value_counts()

        top_season = max(season_counts.items(), key=lambda kv: kv[1])
        winter_autumn_pct = round((season_counts["الشتاء"] + season_counts["الخريف"]) / max(n, 1) * 100, 1)

        kpis = {
            "total_complaints": n,
            "share_of_all_pct": round(n / len(self.df) * 100, 1),
            "active_districts": int(sub_df["المنطقة_في_عمان"].nunique()),
            "unresolved_count": unresolved,
            "unresolved_pct": round(unresolved / n * 100, 1),
            "resolved_count": resolved,
            "resolved_pct": round(resolved / n * 100, 1),
            "unknown_count": unknown,
            "avg_lst_c": avg_lst,
            "max_lst_c": max_lst,
            "high_heat_count": high_heat,
            "high_heat_pct": round(high_heat / max(len(valid_lst), 1) * 100, 1),
            "top_category": str(cat_counts.index[0]),
            "top_category_short": CAT_SHORT.get(str(cat_counts.index[0]), str(cat_counts.index[0])),
            "top_district": str(dist_counts.index[0]),
            "top_district_count": int(dist_counts.iloc[0]),
            "top_authority": str(auth_counts.index[0]).split("/")[0].strip(),
            "top_authority_full": str(auth_counts.index[0]),
            "top_season": top_season[0],
            "top_season_count": int(top_season[1]),
            "winter_autumn_pct": winter_autumn_pct,
        }

        charts = {
            "by_district": {
                "labels": [str(k) for k in dist_counts.head(10).index],
                "values": [int(v) for v in dist_counts.head(10).values],
            },
            "by_category": {
                "labels": [CAT_SHORT.get(str(k), str(k)) for k in cat_counts.index],
                "full_labels": [str(k) for k in cat_counts.index],
                "values": [int(v) for v in cat_counts.values],
            },
            "by_status": {
                "labels": ["لم يتم الحل", "غير معروف", "تم الحل"],
                "values": [unresolved, unknown, resolved],
            },
            "by_season": {
                "labels": season_order,
                "values": [season_counts[s] for s in season_order],
            },
            "by_year": {
                "labels": [str(int(y)) for y in year_counts.index],
                "values": [int(v) for v in year_counts.values],
            },
            "by_authority": {
                "labels": [str(k).replace("أمانة عمّان الكبرى / ", "الأمانة / ").replace("وزارة الأشغال العامة والإسكان / ", "الأشغال / ") for k in auth_counts.head(6).index],
                "values": [int(v) for v in auth_counts.head(6).values],
            },
            "by_actor": {
                "labels": [str(k) for k in actor_counts.head(6).index],
                "values": [int(v) for v in actor_counts.head(6).values],
            },
            "by_action": {
                "labels": [str(k) for k in action_counts.head(6).index],
                "values": [int(v) for v in action_counts.head(6).values],
            },
        }

        records = []
        map_points = []
        for _, r in sub_df.iterrows():
            cid = str(r["رقم_الشكوى"])
            rel_sc = float(scores_by_id.get(cid, 0.0)) if scores_by_id else None
            body_clean = str(r.get("clean_body", "")) if pd.notna(r.get("clean_body", "")) else ""
            # Concise human-readable incident summary (title + first sentence of clean body)
            first_sent = re.split(r"[\.!\؟\n]", body_clean)[0].strip() if body_clean else ""
            brief = str(r["عنوان_الشكوى"]).strip()
            if first_sent and first_sent[:25] not in brief:
                brief = f"{brief} — {first_sent[:150]}"
            rec = {
                "id": cid,
                "short_id": str(r["short_id"]),
                "title": str(r["عنوان_الشكوى"]),
                "brief": brief,
                "full_summary": body_clean[:550],
                "category": str(r["تصنيف_الشكوى"]),
                "category_short": CAT_SHORT.get(str(r["تصنيف_الشكوى"]), str(r["تصنيف_الشكوى"])),
                "district": str(r["المنطقة_في_عمان"]),
                "landmark": str(r["الشارع_أو_المعلم_المحدد"]),
                "authority": str(r["الجهة_المعنية_بالمعالجة"]),
                "status": str(r["حالة_معالجة_الشكوى"]),
                "year": int(r["year"]),
                "season": str(r["season"]),
                "source": str(r["اسم_المصدر_الإخباري"]),
                "url": str(r["رابط_الخبر_المتحقق_منه"]),
                "lat": float(r["latitude"]),
                "lon": float(r["longitude"]),
                "lst_c": round(float(r["cell_lst_c"]), 1) if pd.notna(r["cell_lst_c"]) else None,
                "hpi_tier_ar": str(r["cell_hpi_tier_ar"]) if pd.notna(r["cell_hpi_tier_ar"]) else "غير محدد",
                "tree_pct": round(float(r["cell_tree_fraction"]) * 100, 1) if pd.notna(r.get("cell_tree_fraction")) else None,
                "built_pct": round(float(r["cell_built_up_fraction"]) * 100, 1) if pd.notna(r.get("cell_built_up_fraction")) else None,
                "actor": str(r["الفاعل_المستخرج_Stanza"]) if pd.notna(r["الفاعل_المستخرج_Stanza"]) else "—",
                "action": str(r["الفعل_المستخرج_Stanza"]) if pd.notna(r["الفعل_المستخرج_Stanza"]) else "—",
                "issue": str(r["المشكلة_أو_المفعول_Stanza"]) if pd.notna(r["المشكلة_أو_المفعول_Stanza"]) else "—",
                "affected": str(r["المتضرر_المستخرج"]) if pd.notna(r["المتضرر_المستخرج"]) else "—",
                "relevance": round(rel_sc, 3) if rel_sc is not None else None,
            }
            records.append(rec)
            map_points.append({
                "id": rec["id"],
                "short_id": rec["short_id"],
                "title": rec["title"],
                "brief": rec["brief"],
                "category_short": rec["category_short"],
                "district": rec["district"],
                "landmark": rec["landmark"],
                "authority": rec["authority"],
                "status": rec["status"],
                "year": rec["year"],
                "lat": rec["lat"],
                "lon": rec["lon"],
                "lst_c": rec["lst_c"],
                "hpi_tier_ar": rec["hpi_tier_ar"],
                "actor": rec["actor"],
                "action": rec["action"],
                "issue": rec["issue"],
                "relevance": rec["relevance"],
            })

        # Compute Priority Hotspots (Districts ranked by count + unresolved rate + thermal heat)
        hotspots = []
        for dist_name, grp in sub_df.groupby("المنطقة_في_عمان"):
            cnt = len(grp)
            unres_c = int((grp["حالة_معالجة_الشكوى"] == "لم يتم الحل").sum())
            unres_p = round(unres_c / cnt * 100, 1)
            dlst = grp["cell_lst_c"].dropna()
            mlst = round(float(dlst.mean()), 1) if len(dlst) else 43.0
            top_c = CAT_SHORT.get(str(grp["تصنيف_الشكوى"].value_counts().index[0]), "")
            # Composite priority index (0-100)
            prio = round(min(100.0, (cnt / max(int(dist_counts.iloc[0]), 1)) * 55.0 + (unres_p / 100.0) * 25.0 + max(0.0, (mlst - 38.0) / 12.0) * 20.0), 1)
            hotspots.append({
                "district": str(dist_name),
                "count": cnt,
                "unresolved_count": unres_c,
                "unresolved_pct": unres_p,
                "avg_lst_c": mlst,
                "top_category_short": top_c,
                "priority_score": prio,
            })
        hotspots.sort(key=lambda x: (x["count"], x["priority_score"]), reverse=True)

        filter_options = {
            "districts": sorted(self.df["المنطقة_في_عمان"].dropna().unique().tolist()),
            "categories": self.df["تصنيف_الشكوى"].value_counts().index.tolist(),
            "statuses": ["لم يتم الحل", "غير معروف", "تم الحل"],
            "seasons": ["الشتاء", "الربيع", "الصيف", "الخريف"],
        }

        return {
            "kpis": kpis,
            "charts": charts,
            "hotspots": hotspots[:8],
            "filter_options": filter_options,
            "map_points": map_points,
            "records": records,
        }

    def get_default_payload(self) -> dict:
        state = self.serialize_dashboard_state(self.df)
        return {
            "mode": "default",
            "in_domain": True,
            "query": "",
            "filter_badge": "جميع مناطق عمّان (146 بلاغاً • 20 منطقة)",
            "filter_scope": "all_amman",
            "ollama_model": self.ollama_model,
            **state,
            "assistant": None,
            "telemetry": None,
        }

    def run_dynamic_query(self, query: str, use_ollama: bool = True) -> dict:
        t_all = time.time()
        q_clean = str(query).strip()
        if not q_clean:
            return self.get_default_payload()

        # Strip spoken Jordanian greetings & hesitation fillers ('إسمع شو أخبارك... شو اسمه... صراحة')
        # so BGE-M3, E5, BM25+ and OOD Guard focus 100% on the citizen's actual core question!
        q_core = strip_conversational_fillers(q_clean)
        q_bge, q_e5 = self.encode_query(q_core)
        ood = self.ood_guard.check(q_core, q_bge)
        if not ood["in_domain"]:
            default_state = self.get_default_payload()
            default_state["mode"] = "ood_rejected"
            default_state["in_domain"] = False
            default_state["query"] = q_clean
            default_state["filter_badge"] = "السؤال خارج نطاق خدمات أمانة عمّان"
            default_state["assistant"] = {
                "answer_ar": ood["deflection_ar"],
                "backend_used": "Layer-3 OOD Semantic Guard (BGE-M3)",
                "latency_sec": round(time.time() - t_all, 2),
                "faithfulness": {"faithfulness_pct": 100.0, "cited_valid_ids": [], "hallucinated_ids": []},
            }
            default_state["telemetry"] = {"ood": ood, "cleaned_query": q_core, "total_sec": round(time.time() - t_all, 2)}
            return default_state

        # Stage 1 RRF + Stage 2 Neural Cross-Encoder Reranker on core query
        ret = self.rag.retrieve_and_rerank(q_core, q_bge, q_e5, top_k=12)
        top_recs = ret["top_records"]
        q_dist = detect_district_from_text(q_core)
        q_norm = norm_ar_simple(q_core)

        # Smart Dynamic Filtering:
        #   Route 1: All-Amman General Overview (e.g. "كم منطقة مسجل فيها شكاوى؟" / "كم شكوى عنا إجمالاً؟")
        #   Route 2: Specific District Overview (e.g. "شو مشاكل منطقة صويلح؟")
        #   Route 3: Specific Category + District
        #   Route 4: Specific Category Across Amman
        is_general_district = bool(q_dist and any(norm_ar_simple(t) in q_norm for t in GENERAL_DISTRICT_TRIGGERS))
        cat_order = self.df["تصنيف_الشكوى"].value_counts().index.tolist()
        lex_hits = compute_category_lexical_hits(q_core)
        max_lex = max(lex_hits.values())
        overview_triggers = ("كم منطق", "كم شكو", "كم عدد", "اجمالي", "ملخص", "احصائي", "اكثر منطق", "اكثر فئ", "كل الشكاوي", "جميع الشكاوي", "فيهم شكاوي", "فيها شكاوي")
        is_all_amman_overview = bool(max_lex == 0 and q_dist is None and any(t in q_norm for t in overview_triggers))

        proto_sims = (self.rag.BGE_catdesc @ q_bge).ravel()
        proto_norm = (proto_sims - proto_sims.min()) / max(proto_sims.max() - proto_sims.min(), 1e-6)
        cat_scores = {}
        for i, cname in enumerate(cat_order):
            lex_boost = (0.85 * (lex_hits[cname] / max_lex)) if max_lex > 0 else 0.0
            cat_scores[cname] = lex_boost + 0.45 * float(proto_norm[i])
        for rank_i, rec in enumerate(top_recs[:6]):
            w_r = (0.35 / (rank_i + 1.2))
            cat_scores[rec["category"]] = cat_scores.get(rec["category"], 0.0) + w_r
        primary_cat = max(cat_scores.items(), key=lambda kv: kv[1])[0]
        scores_by_id = {r["id"]: r["final_score"] for r in top_recs}

        if is_all_amman_overview:
            sub_df = self.df.copy()
            filter_scope = "all_amman_overview"
            filter_badge = f"شامل عمّان: {len(sub_df)} بلاغاً عبر 20 منطقة"
        elif is_general_district:
            sub_df = self.df[self.df["المنطقة_في_عمان"] == q_dist].copy()
            filter_scope = "district_all_categories"
            filter_badge = f"منطقة {q_dist} ({len(sub_df)} بلاغ)"
        elif q_dist:
            exact_both = self.df[(self.df["تصنيف_الشكوى"] == primary_cat) & (self.df["المنطقة_في_عمان"] == q_dist)].copy()
            if len(exact_both) >= 1:
                sub_df = exact_both
                filter_scope = "category_and_district"
                filter_badge = f"{CAT_SHORT.get(primary_cat, primary_cat)} — {q_dist} ({len(sub_df)} بلاغ)"
            else:
                sub_df = self.df[self.df["تصنيف_الشكوى"] == primary_cat].copy()
                filter_scope = "category_full"
                filter_badge = f"{CAT_SHORT.get(primary_cat, primary_cat)} في عمّان ({len(sub_df)} بلاغ)"
        else:
            sub_df = self.df[self.df["تصنيف_الشكوى"] == primary_cat].copy()
            filter_scope = "category_full"
            filter_badge = f"{CAT_SHORT.get(primary_cat, primary_cat)} في عمّان ({len(sub_df)} بلاغ)"

        # Sort filtered dataframe so highest RRF+Cross-Encoder relevance complaints appear FIRST!
        sub_df["_rel"] = sub_df["رقم_الشكوى"].map(lambda x: scores_by_id.get(x, 0.0))
        sub_df = sub_df.sort_values(["_rel", "year"], ascending=[False, False]).drop(columns=["_rel"])

        state = self.serialize_dashboard_state(sub_df, scores_by_id=scores_by_id)

        # Build rich analytical summary stats matching the exact filtered dashboard slice for Ollama!
        kpis = state["kpis"]
        d_ch = state["charts"]["by_district"]
        c_ch = state["charts"]["by_category"]
        top_dists_pairs = [f"{lbl} ({val})" for lbl, val in zip(d_ch["labels"][:5], d_ch["values"][:5])]
        top_cats_pairs = [f"{lbl} ({val})" for lbl, val in zip(c_ch["labels"][:4], c_ch["values"][:4])]
        rag_stats = {
            "is_all_amman_overview": is_all_amman_overview,
            "detected_district": q_dist,
            "top_category": kpis["top_category"],
            "top_district": kpis["top_district"],
            "active_districts": kpis["active_districts"],
            "top_districts_str": "، ".join(top_dists_pairs),
            "top_cats_str": "، ".join(top_cats_pairs),
            "unresolved_count": kpis["unresolved_count"],
            "matched_total": kpis["total_complaints"],
            "avg_lst_c": kpis["avg_lst_c"],
        }
        # Ensure Top-3 context sent to Ollama comes strictly from the displayed filtered subset
        ctx_records = [
            {
                "id": r["id"], "short_id": r["short_id"], "title": r["title"], "brief": r["brief"],
                "category": r["category"], "district": r["district"], "landmark": r["landmark"],
                "authority": r["authority"], "status": r["status"], "year": r["year"],
            }
            for r in state["records"][:5]
        ]

        backend = "ollama" if use_ollama else "deterministic"
        gen = self.rag.generate_jordanian_answer(q_clean, ctx_records, rag_stats, backend=backend)

        return {
            "mode": "filtered",
            "in_domain": True,
            "query": q_clean,
            "filter_badge": filter_badge,
            "filter_scope": filter_scope,
            "ollama_model": self.ollama_model,
            **state,
            "assistant": gen,
            "telemetry": {
                "ood": ood,
                "stage1_rrf_ms": ret["stage1_rrf_ms"],
                "stage2_rerank_ms": ret["stage2_rerank_ms"],
                "ollama_sec": gen["latency_sec"],
                "total_sec": round(time.time() - t_all, 2),
            },
        }


# FastAPI App
app = FastAPI(title="Amman Urban Twin AI — Standalone Dynamic Complaints Dashboard")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
engine = DashboardEngine()


class QueryReq(BaseModel):
    query: str
    use_ollama: bool = True


class FilterReq(BaseModel):
    district: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None
    season: Optional[str] = None


@app.get("/")
def serve_home():
    return FileResponse(os.path.join(DASH_DIR, "index.html"))


@app.get("/api/default")
def api_default():
    return JSONResponse(engine.get_default_payload())


@app.post("/api/filter")
def api_filter(req: FilterReq):
    sub = engine.df.copy()
    parts = []
    if req.district:
        sub = sub[sub["المنطقة_في_عمان"] == req.district]
        parts.append(f"المنطقة: {req.district}")
    if req.category:
        sub = sub[sub["تصنيف_الشكوى"] == req.category]
        parts.append(f"الفئة: {CAT_SHORT.get(req.category, req.category)}")
    if req.status:
        sub = sub[sub["حالة_معالجة_الشكوى"] == req.status]
        parts.append(f"الحالة: {req.status}")
    if req.season:
        sub = sub[sub["season"] == req.season]
        parts.append(f"الموسم: {req.season}")
    if not parts:
        return JSONResponse(engine.get_default_payload())
    state = engine.serialize_dashboard_state(sub)
    return JSONResponse({
        "mode": "filtered",
        "in_domain": True,
        "query": "",
        "filter_badge": f"{'  •  '.join(parts)} ({len(sub)} بلاغ)",
        "filter_scope": "manual_filter",
        "ollama_model": engine.ollama_model,
        **state,
        "assistant": None,
        "telemetry": None,
    })


@app.post("/api/query")
def api_query(req: QueryReq):
    result = engine.run_dynamic_query(req.query, use_ollama=req.use_ollama)
    try:
        payload = json.dumps({"text": req.query}).encode("utf-8")
        dialect_req = urllib.request.Request(
            "http://127.0.0.1:8790/predict",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(dialect_req, timeout=3) as resp:
            result["marbert_dialect"] = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        result["marbert_dialect"] = {"error": str(e)}
    return JSONResponse(result)


@app.get("/api/audio_samples")
def api_audio_samples():
    audio_dir = os.path.join(REPO_ROOT, "complaints_module", "data", "audio_samples")
    items = []
    if os.path.exists(audio_dir):
        for fn in sorted(os.listdir(audio_dir)):
            if fn.endswith((".mp3", ".wav")):
                items.append({"filename": fn, "is_noise_trap": fn.startswith("T")})
    return JSONResponse({"samples": items})


@app.post("/api/test_sample/{filename}")
def api_test_sample(filename: str, use_ollama: bool = True):
    audio_path = os.path.join(REPO_ROOT, "complaints_module", "data", "audio_samples", os.path.basename(filename))
    if not os.path.exists(audio_path):
        return JSONResponse({"error": "Audio file not found"}, status_code=404)
    engine._ensure_whisper()
    tr = engine._whisper.transcribe(audio_path)
    if not tr["accepted"]:
        base = engine.get_default_payload()
        base["mode"] = "voice_blocked"
        base["filter_badge"] = f"تم رفض الصوت في ({tr['stage_blocked']}) — ضجيج أو صمت!"
        base["voice_telemetry"] = tr
        base["assistant"] = {
            "answer_ar": tr["message_ar"],
            "backend_used": tr["stage_blocked"],
            "latency_sec": tr["audio_metrics"]["latency_ms"] / 1000.0,
            "faithfulness": {"faithfulness_pct": 100.0, "cited_valid_ids": [], "hallucinated_ids": []},
        }
        return JSONResponse(base)
    res = engine.run_dynamic_query(tr["text"], use_ollama=use_ollama)
    res["voice_telemetry"] = tr
    return JSONResponse(res)


@app.post("/api/voice_query")
async def api_voice_query(file: UploadFile = File(...), use_ollama: bool = Form(True)):
    suffix = os.path.splitext(file.filename or "rec.webm")[1] or ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        engine._ensure_whisper()
        tr = engine._whisper.transcribe(tmp_path)
        if not tr["accepted"]:
            base = engine.get_default_payload()
            base["mode"] = "voice_blocked"
            base["filter_badge"] = f"تم رفض الصوت في ({tr['stage_blocked']})"
            base["voice_telemetry"] = tr
            base["assistant"] = {
                "answer_ar": tr["message_ar"],
                "backend_used": tr["stage_blocked"],
                "latency_sec": tr["audio_metrics"]["latency_ms"] / 1000.0,
                "faithfulness": {"faithfulness_pct": 100.0, "cited_valid_ids": [], "hallucinated_ids": []},
            }
            return JSONResponse(base)
        res = engine.run_dynamic_query(tr["text"], use_ollama=use_ollama)
        res["voice_telemetry"] = tr
        return JSONResponse(res)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


if __name__ == "__main__":
    print("=" * 72)
    print("  Amman Urban Twin AI — Standalone Dynamic Query-Driven Dashboard")
    print("  Open in Browser -> http://127.0.0.1:8720")
    print("=" * 72)
    uvicorn.run(app, host="127.0.0.1", port=8720, log_level="info")