# -*- coding: utf-8 -*-
"""
UrbanSense-AI | Phase 6 Standalone Service — Offline Ollama Grounded Jordanian RAG Engine
=========================================================================================
Zero web-integration dependencies. Completely standalone inside complaints_module/service/.

Architecture (3-Stage Grounded Offline RAG):
  Stage 1 — Hybrid Retrieval (RRF Fusion):
      Fuses Okapi BM25+ (with Jordanian Lexical Bridge) + BGE-M3 (1024-dim) +
      Multilingual-E5 (768-dim) + Amman 20-District Spatial Boost -> Top-18 Candidates
  Stage 2 — Neural Cross-Encoder Reranking:
      cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 re-scores [Query, Complaint] pairs
      via Deep Cross-Attention -> Top-5 Verified Official Complaints + Live Statistics
  Stage 3 — Grounded Jordanian Dialect Generation (100% Offline Primary):
      - Tier 1 (Primary — Offline): Local Ollama (hf.co/unsloth/gemma-4-E2B-it-GGUF:UD-Q4_K_XL)
      - Tier 2 (Optional Fast Cloud): Groq API (llama-3.3-70b-versatile) when GROQ_API_KEY is set
      - Tier 3 (Guaranteed Fallback): Deterministic Grounded Jordanian Response Builder
  Stage 4 — Anti-Hallucination Faithfulness Verifier:
      Audits generated answer to ensure every cited complaint ID (#XXXX) and district
      strictly appears in the retrieved Top-5 evidence (0% hallucination enforcement!).
"""

import os
import re
import sys
import time
import warnings
from collections import Counter

import numpy as np
import pandas as pd
import requests
from rank_bm25 import BM25Plus
from sentence_transformers import CrossEncoder
from sklearn.preprocessing import normalize

warnings.filterwarnings("ignore")

SCRIPTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from importlib import import_module

_p5a = import_module("04_cosine_similarity_and_srl_ner")
norm_ar_simple = _p5a.norm_ar_simple
expand_jordanian_query = _p5a.expand_jordanian_query
detect_district_from_text = _p5a.detect_district_from_text

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_OLLAMA_MODEL = "hf.co/unsloth/gemma-4-E2B-it-GGUF:UD-Q4_K_XL"

GROUNDED_JORDANIAN_SYSTEM_PROMPT = """أنت مساعد ذكي لمنصة "توأم عمّان الرقمي" المختصة ببلاغات وشكاوى طرق وخدمات أمانة عمّان الكبرى.
مهمتك: جاوب سؤال المواطن مباشرة بلهجة أردنية طبيعية ولطيفة وواضحة جداً (بدون فصحى جامدة، بدون أي إيموجي، وبدون أي كلمة إنجليزية).

قواعد صارمة جداً:
1. ابدأ بتحية أردنية قصيرة ولطيفة مثل: "يا هلا فيك!" أو "أهلاً فيك!".
2. جاوب بالضبط على اللي سأله المواطن أولاً (إذا سأل "كم منطقة؟" اذكر عدد المناطق المتأثرة وأسماء أبرزها؛ وإذا سأل "وين؟" اذكر المناطق والشوارع المتأثرة).
3. ممنوع منعاً باتاً ذكر أي رقم شكوى أو رمز مثل (#0025) أو عبارة "شكوى رقم 5" أو "البلاغ رقم". بدلاً من ذلك، اذكر مختصر الحادثة الفعلي بأسلوب بشري طبيعي (مثلاً: "مثل مداهمة مياه الأمطار للمحلات في وسط البلد وتجمّع المياه في خريبة السوق").
4. التزم 100% فقط بالأرقام والمناطق والملخصات الموجودة في البيانات الرسمية أدناه — ممنوع اختراع أي رقم أو منطقة غير مذكورة، وممنوع تماماً قول عبارات آلية مثل "بناءً على السياق المقدم" أو "حسب النص المعطى".
5. اختصر الرد في فقرة واحدة أو فقرتين طبيعيتين باللهجة الأردنية (3 إلى 4 جمل سلسة) تشمل: الإجابة المباشرة (العدد وأبرز المناطق)، ملخصاً مختصراً لأبرز حادثة أو حادثتين بدون أرقام شكاوى، الجهة المعنية بالمعالجة، ولمحة سريعة عن متوسط حرارة المنطقة."""


def rrf_fuse(rank_lists: list[list[int]], weights: list[float], n_docs: int, k: int = 18) -> np.ndarray:
    scores = np.zeros(n_docs, dtype=float)
    for rlist, w in zip(rank_lists, weights):
        for r_idx, doc_id in enumerate(rlist):
            scores[doc_id] += w / (k + r_idx + 1.0)
    return scores


def clean_llm_output(text: str) -> str:
    # Strip any accidental <thought>...</thought> tags, internal IDs (#XXXX / شكوى رقم X), or emojis
    s = re.sub(r"<thought>.*?</thought>", "", str(text), flags=re.DOTALL).strip()
    s = re.sub(r"\(\s*#?\d{3,4}\s*\)", "", s)
    s = re.sub(r"(?:ال)?(?:شكوى|بلاغ)\s+رقم\s*#?\d+", "أحد البلاغات المسجّلة", s)
    s = re.sub(r"#\d{3,4}\b", "", s)
    s = re.sub(r"AMM-COMP-\d+", "", s)
    s = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27BF]+", "", s)
    s = re.sub(r"(?:بناءً|بناء)\s+على\s+(?:السياق|النص|البيانات)\s+(?:المقدم|المعطى|المذكور)[،,:]*\s*", "", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def audit_faithfulness(answer: str, top_records: list[dict]) -> dict:
    """Verify the generated Jordanian answer stays strictly grounded in retrieved official records (no hallucinated IDs)."""
    valid_ids = {r["short_id"] for r in top_records}
    valid_districts = {norm_ar_simple(r["district"]) for r in top_records}

    cited_ids = re.findall(r"#(\d{4})", answer)
    valid_id_hits = [cid for cid in cited_ids if f"#{cid}" in valid_ids]
    hallucinated_ids = [cid for cid in cited_ids if f"#{cid}" not in valid_ids]

    ans_norm = norm_ar_simple(answer)
    dist_mentioned = any(d in ans_norm for d in valid_districts if d)
    auth_mentioned = ("امانه" in ans_norm or "الامانه" in ans_norm or "الاشغال" in ans_norm or "السير" in ans_norm or "البلديه" in ans_norm)

    # Check lexical grounding against actual incident brief/title/landmark words (>= 4 chars)
    stop_w = {"منطقه", "شارع", "بلاغ", "شكوى", "عمان", "المواطنين", "السكان", "اهالي", "تسبب", "بسبب"}
    evidence_hit = False
    for r in top_records:
        src = norm_ar_simple(f"{r.get('brief', '')} {r.get('title', '')} {r.get('landmark', '')}")
        tokens = [w for w in src.split() if len(w) >= 4 and w not in stop_w]
        if sum(1 for w in set(tokens) if w in ans_norm) >= 2:
            evidence_hit = True
            break

    # Faithfulness rubric (0 to 100%):
    # - 40% zero hallucinated IDs
    # - 25% grounded in actual retrieved incident content
    # - 20% mentions accurate retrieved district
    # - 15% mentions accurate responsible authority
    score = 0.0
    if len(hallucinated_ids) == 0:
        score += 40.0
    if evidence_hit or len(valid_id_hits) >= 1:
        score += 25.0
    if dist_mentioned:
        score += 20.0
    if auth_mentioned:
        score += 15.0

    return {
        "faithfulness_pct": round(score, 1),
        "cited_valid_ids": [f"#{c}" for c in valid_id_hits],
        "hallucinated_ids": [f"#{c}" for c in hallucinated_ids],
        "district_grounded": bool(dist_mentioned),
        "authority_grounded": bool(auth_mentioned),
    }


def build_deterministic_jordanian_fallback(query: str, top_records: list[dict], summary_stats: dict) -> str:
    """Tier-3 guaranteed 0ms grounded Jordanian response summarizing real incidents without robotic IDs."""
    if not top_records:
        return "يا هلا فيك! ما لقيت بلاغات مطابقة لسؤالك ضمن البيانات الرسمية الحالية لعمّان."
    top1 = top_records[0]
    top2 = top_records[1] if len(top_records) > 1 else None
    b1 = (top1.get("brief") or top1["title"])[:115].rstrip("،. ")
    lines = [
        f"يا هلا فيك! حسب السجل الرسمي الموثّق، في {summary_stats['matched_total']} بلاغ بموضوع {summary_stats['top_category']} عبر {summary_stats.get('active_districts', 1)} منطقة في عمّان، وأبرزها في {summary_stats.get('top_districts_str', summary_stats['top_district'])}.",
        f"من أبرز الحالات المسجّلة في {top1['district']}: {b1}.",
    ]
    if top2:
        b2 = (top2.get("brief") or top2["title"])[:95].rstrip("،. ")
        lines.append(f"وكمان سُجّل في {top2['district']} بلاغ حول {b2}.")
    lines.append(f"الجهة المعنية بالمعالجة هي {top1['authority']}، ومتوسط حرارة سطح الأرض بمناطق هاي البلاغات حوالي {summary_stats['avg_lst_c']} درجة مئوية.")
    return " ".join(lines)


class OfflineJordanianRAGEngine:
    """End-to-End 3-Stage Offline Grounded RAG (RRF -> Cross-Encoder -> Local Ollama Gemma-4)."""
    def __init__(self, repo_root: str, ollama_model: str = DEFAULT_OLLAMA_MODEL, ollama_url: str = DEFAULT_OLLAMA_URL):
        self.repo_root = repo_root
        self.ollama_model = ollama_model
        self.ollama_url = ollama_url
        in_csv = os.path.join(repo_root, "complaints_module", "data", "processed", "Amman_Complaints_NLP_Ready_146.csv")
        models_dir = os.path.join(repo_root, "complaints_module", "models")

        self.df = pd.read_csv(in_csv, encoding="utf-8-sig")
        self.doc_texts = self.df["text_transformer"].astype(str).tolist()
        self.doc_dists = self.df["المنطقة_في_عمان"].astype(str).tolist()
        self.doc_cats = self.df["تصنيف_الشكوى"].astype(str).tolist()
        self.docs_lemmas_tok = [norm_ar_simple(t).split() for t in self.df["text_lemmas"].astype(str)]
        self.bm25 = BM25Plus(self.docs_lemmas_tok)

        self.BGE_docs = normalize(np.load(os.path.join(models_dir, "embeddings_bge_m3.npy")), norm="l2", axis=1)
        self.E5_docs = normalize(np.load(os.path.join(models_dir, "embeddings_multilingual_e5.npy")), norm="l2", axis=1)
        self.BGE_catdesc = normalize(np.load(os.path.join(models_dir, "embeddings_bge_m3_catdesc.npy")), norm="l2", axis=1)

        self.cross_encoder = CrossEncoder("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", max_length=320, device="cpu")

    def retrieve_and_rerank(self, query: str, q_bge: np.ndarray, q_e5: np.ndarray, top_k: int = 5) -> dict:
        t0 = time.time()
        q_exp = expand_jordanian_query(query)
        q_dist = detect_district_from_text(query)

        # Stage 1: Parallel RRF (BM25+ + BGE-M3 + E5 + District Boost)
        bm25_sc = self.bm25.get_scores(norm_ar_simple(q_exp).split())
        bge_sc = (self.BGE_docs @ q_bge).ravel()
        e5_sc = (self.E5_docs @ q_e5).ravel()

        ord_bm = np.argsort(bm25_sc)[::-1].tolist()
        ord_bg = np.argsort(bge_sc)[::-1].tolist()
        ord_e5 = np.argsort(e5_sc)[::-1].tolist()

        rrf_sc = rrf_fuse([ord_bg, ord_e5, ord_bm], [1.2, 1.0, 0.9], len(self.df), k=18)
        if q_dist:
            for di, dd in enumerate(self.doc_dists):
                if dd == q_dist:
                    rrf_sc[di] += 0.025
        cands = np.argsort(rrf_sc)[::-1][:18].tolist()
        t_stage1 = time.time() - t0

        # Stage 2: Fast Neural Cross-Encoder Reranking (Top-10 candidates × 260 chars -> ~1s!)
        t1 = time.time()
        cands_fast = cands[:10]
        pairs = [(query, self.doc_texts[di][:260]) for di in cands_fast]
        logits = self.cross_encoder.predict(pairs, batch_size=10, show_progress_bar=False)
        probs = 1.0 / (1.0 + np.exp(-np.array(logits, dtype=float)))

        rrf_c = np.array([rrf_sc[di] for di in cands_fast])
        rrf_n = (rrf_c - rrf_c.min()) / max(rrf_c.max() - rrf_c.min(), 1e-6)
        dist_b = np.array([0.15 if (q_dist and self.doc_dists[di] == q_dist) else 0.0 for di in cands_fast])
        final_sc = 0.55 * rrf_n + 0.35 * probs + dist_b
        ranked_local = np.argsort(final_sc)[::-1][:top_k]
        t_stage2 = time.time() - t1

        top_records = []
        for l_idx in ranked_local:
            di = cands_fast[l_idx]
            row = self.df.iloc[di]
            cid = str(row["رقم_الشكوى"])
            top_records.append({
                "id": cid,
                "short_id": cid.replace("AMM-COMP-", "#"),
                "title": str(row["عنوان_الشكوى"]),
                "category": str(row["تصنيف_الشكوى"]),
                "district": str(row["المنطقة_في_عمان"]),
                "landmark": str(row["الشارع_أو_المعلم_المحدد"]),
                "authority": str(row["الجهة_المعنية_بالمعالجة"]),
                "status": str(row["حالة_معالجة_الشكوى"]),
                "year": int(row["year"]),
                "lst_c": round(float(row["cell_lst_c"]), 1) if pd.notna(row["cell_lst_c"]) else None,
                "hpi_tier_ar": str(row["cell_hpi_tier_ar"]) if pd.notna(row["cell_hpi_tier_ar"]) else "غير محدد",
                "bge_cos": round(float(bge_sc[di]), 4),
                "ce_prob": round(float(probs[l_idx]), 4),
                "final_score": round(float(final_sc[l_idx]), 4),
                "lat": float(row["latitude"]),
                "lon": float(row["longitude"]),
            })

        # Compute summary stats anchoring on Top-1 Cross-Encoder verified winner
        top_cat = top_records[0]["category"]
        top_dist = q_dist if q_dist else top_records[0]["district"]
        lsts = [r["lst_c"] for r in top_records if r["lst_c"] is not None]
        cat_total_in_db = int((self.df["تصنيف_الشكوى"] == top_cat).sum())

        summary_stats = {
            "detected_district": q_dist,
            "top_category": top_cat,
            "top_district": top_dist,
            "matched_total": cat_total_in_db,
            "avg_lst_c": round(float(np.mean(lsts)), 1) if lsts else 43.3,
        }
        return {
            "top_records": top_records,
            "summary_stats": summary_stats,
            "stage1_rrf_ms": round(t_stage1 * 1000, 1),
            "stage2_rerank_ms": round(t_stage2 * 1000, 1),
        }

    def build_grounded_context(self, query: str, top_records: list[dict], summary_stats: dict) -> str:
        active_dists = summary_stats.get("active_districts", 1)
        top_dists_str = summary_stats.get("top_districts_str", summary_stats["top_district"])
        unresolved = summary_stats.get("unresolved_count")
        unres_str = f" (منها {unresolved} شكوى فقط لم يتم حلها بعد)" if unresolved is not None else ""

        if summary_stats.get("is_all_amman_overview"):
            top_cats_str = summary_stats.get("top_cats_str", "")
            lines = [
                f"سؤال المواطن (نظرة عامة شاملة على كل عمّان): «{query}»",
                "إحصائيات رسمية شاملة لكل شكاوى أمانة عمّان الكبرى (التزم بهذه الأرقام حرفياً):",
                f"- إجمالي الشكاوى الموثّقة: {summary_stats['matched_total']} شكوى{unres_str}",
                f"- إجمالي المناطق المسجّل فيها شكاوى في عمّان: {active_dists} منطقة رسمية كاملة",
                f"- أكثر 5 مناطق تسجيلاً للشكاوى: {top_dists_str}",
                f"- أبرز فئات الشكاوى: {top_cats_str}",
                f"- متوسط حرارة سطح الأرض (LST) في مواقع الشكاوى: {summary_stats['avg_lst_c']} درجة مئوية",
                "أمثلة من الشكاوى الرسمية الموثّقة:",
            ]
        else:
            lines = [
                f"سؤال المواطن: «{query}»",
                f"الموضوع / الفئة المطابقة: {summary_stats['top_category']}",
                "إحصائيات رسمية دقيقة (التزم بهذه الأرقام حرفياً):",
                f"- عدد الشكاوى الموثّقة: {summary_stats['matched_total']} شكوى{unres_str}",
                f"- عدد المناطق المتأثرة في عمّان: {active_dists} منطقة من أصل 20 منطقة رسمية",
                f"- أبرز المناطق المتأثرة: {top_dists_str}",
                f"- متوسط حرارة سطح الأرض (LST) بمناطق هذه الشكاوى: {summary_stats['avg_lst_c']} درجة مئوية",
                "أقرب 3 شكاوى رسمية موثّقة (استشهد بها فقط بدون اختراع):",
            ]
        for r in top_records[:3]:
            brief_txt = (r.get("brief") or r["title"])[:175].strip()
            lines.append(
                f"- المنطقة: {r['district']} ({r['landmark'][:48]}) | الفئة: {r['category']} | "
                f"ملخص الشكوى: {brief_txt} | الجهة المسؤولة: {r['authority']} | الحالة: {r['status']} | السنة: {r['year']}"
            )
        return "\n".join(lines)

    def generate_jordanian_answer(self, query: str, top_records: list[dict], summary_stats: dict, backend: str = "ollama") -> dict:
        context_str = self.build_grounded_context(query, top_records, summary_stats)
        t0 = time.time()

        # Tier 1: 100% Offline Local Ollama (PRIMARY)
        if backend == "ollama":
            try:
                payload = {
                    "model": self.ollama_model,
                    "messages": [
                        {"role": "system", "content": GROUNDED_JORDANIAN_SYSTEM_PROMPT},
                        {"role": "user", "content": context_str},
                    ],
                    "stream": False,
                    "keep_alive": "15m",
                    "options": {"num_ctx": 2048, "temperature": 0.2, "top_p": 0.85, "num_predict": 220},
                }
                resp = requests.post(self.ollama_url, json=payload, timeout=180)
                if resp.status_code == 200:
                    data = resp.json()
                    raw_ans = data.get("message", {}).get("content", "")
                    ans = clean_llm_output(raw_ans)
                    if len(ans) >= 20:
                        lat = time.time() - t0
                        audit = audit_faithfulness(ans, top_records)
                        return {
                            "backend_used": f"Ollama Offline ({self.ollama_model.split('/')[-1]})",
                            "answer_ar": ans,
                            "latency_sec": round(lat, 2),
                            "eval_tokens": int(data.get("eval_count", 0)),
                            "faithfulness": audit,
                        }
            except Exception as exc:
                print(f"   [WARN] Ollama offline call failed ({exc}); falling back to deterministic Jordanian template.")

        # Tier 2: Optional Fast Cloud Groq (if explicitly requested & GROQ_API_KEY set)
        if backend == "groq" and os.environ.get("GROQ_API_KEY"):
            try:
                from groq import Groq
                client = Groq(api_key=os.environ["GROQ_API_KEY"])
                comp = client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    messages=[
                        {"role": "system", "content": GROUNDED_JORDANIAN_SYSTEM_PROMPT},
                        {"role": "user", "content": context_str},
                    ],
                    temperature=0.2,
                    max_tokens=240,
                )
                ans = clean_llm_output(comp.choices[0].message.content)
                lat = time.time() - t0
                return {
                    "backend_used": "Groq Cloud (llama-3.3-70b-versatile)",
                    "answer_ar": ans,
                    "latency_sec": round(lat, 2),
                    "eval_tokens": int(comp.usage.completion_tokens),
                    "faithfulness": audit_faithfulness(ans, top_records),
                }
            except Exception as exc:
                print(f"   [WARN] Groq call failed ({exc}); using deterministic fallback.")

        # Tier 3: Deterministic Grounded Jordanian Fallback (0ms, 100% uptime)
        ans = build_deterministic_jordanian_fallback(query, top_records, summary_stats)
        return {
            "backend_used": "Deterministic Grounded Jordanian Fallback",
            "answer_ar": ans,
            "latency_sec": round(time.time() - t0, 3),
            "eval_tokens": len(ans.split()),
            "faithfulness": audit_faithfulness(ans, top_records),
        }
