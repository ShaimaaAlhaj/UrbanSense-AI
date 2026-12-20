import os, re, glob, json, math
from collections import Counter, defaultdict
import pandas as pd
import numpy as np

# ---------------------------------------------------------
# 1. تحميل البيانات المرجعية
# ---------------------------------------------------------
p_path = glob.glob("**/Urban_Pilot_Examples.csv", recursive=True)[0]
t_path = glob.glob("**/Urban_Annotation_Template.csv", recursive=True)[0]
df = pd.concat([
    pd.read_csv(p_path, encoding="utf-8-sig"),
    pd.read_csv(t_path, encoding="utf-8-sig")
], ignore_index=True)

# [NEW] تحميل داتا الشكاوى المنظفة
complaints_matches = glob.glob("**/Amman_Complaints_NLP_Processed2.csv", recursive=True)
df_complaints = pd.read_csv(complaints_matches[0], encoding="utf-8-sig") if complaints_matches else pd.DataFrame()

# ---------------------------------------------------------
# 2. دوال التنظيف (Normalization)
# ---------------------------------------------------------
def normalize_dialect(text):
    text = str(text).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    text = re.sub(r"[\u064B-\u065F\u0640]", "", text)
    text = re.sub(r"[إأآا]", "ا", text)
    text = re.sub(r"ى", "ي", text)
    text = re.sub(r"ة", "ه", text)
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()

def normalize_ar(text):
    """نفس دالة التنظيف المستخدمة وقت تدريب MARBERTv2 (للحفاظ على دقة 95.56%)"""
    text = str(text)
    text = re.sub(r"[إأآا]", "ا", text)
    text = re.sub(r"ى", "ي", text)
    text = re.sub(r"ة", "ه", text)
    text = re.sub(r"[ًٌٍَُِّْـ]", "", text)
    return re.sub(r"\s+", " ", text).strip()

df["nlp_text"] = df["user_query"].apply(normalize_dialect)

# ربط كل intent بالـ expected_tool الخاص به
INTENT_TO_TOOL = (
    df.dropna(subset=["intent", "expected_tool"])
      .groupby("intent")["expected_tool"]
      .agg(lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0])
      .to_dict()
)

# ---------------------------------------------------------
# 3. قاموس الكيانات والتحليل اللغوي
# ---------------------------------------------------------
GAZETTEER = {
    "NEIGHBORHOOD": [
        "جبل الحسين", "الحسين", "صويلح", "وسط البلد", "الجبيهة", "مرج الحمام",
        "طبربور", "عبدون", "خلدا", "تلاع العلي", "الشميساني", "أمانة عمّان", "عمّان"
    ],
    "STREET": [
        "شارع الجامعة", "طريق المطار", "شارع الاستقلال", "الجاردنز", "شارع وصفي التل"
    ],
    "LANDMARK": [
        "دوار فراس", "الدوار السابع", "الدوار السادس", "الدوار الخامس", "الدوار الرابع",
        "المدينة الرياضية", "الجامعة الأردنية", "نزول عين غزال"
    ],
    "TRANSIT_SYSTEM": ["الباص السريع", "للباص السريع", "باص سريع", "BRT"],
    "DEFECT_TYPE": [
        "حفرة", "حفرية", "حفريات", "حفر", "المناهل", "مناهل", "منهل مكسور",
        "منهل مفتوح", "منهل", "الزفتة هابطة", "مطبات", "مطب", "نفايات", "الإنارة"
    ],
    "MAP_LAYER": ["خريطة", "خريطه", "طبقة", "طبقه"]
}

def extract_urban_entities(query):
    found = []
    for m in re.finditer(r"\b[\d٠-٩]{4,6}\b", query):
        found.append({"type": "CELL_ID", "text": m.group(), "start": m.start(), "end": m.end()})
    for ent_type, terms in GAZETTEER.items():
        for term in sorted(terms, key=len, reverse=True):
            pattern = rf"(?:^|(?<=[\s،؟!]))(?:ب|ل|و|ف)?{re.escape(term)}(?=$|[\s،؟!])"
            for m in re.finditer(pattern, query):
                if not any(f["start"] <= m.start() and m.end() <= f["end"] for f in found):
                    found.append({
                        "type": ent_type,
                        "text": m.group(),
                        "canonical": term,
                        "start": m.start(),
                        "end": m.end()
                    })
    found.sort(key=lambda x: x["start"])
    return found

INT_WORDS  = {"قديش", "اديش", "شو", "ايش", "إيش", "وين", "كيف", "كم", "ما", "ليش"}
NEG_WORDS  = {"مش", "ما", "لا", "لسه", "بدون"}
DEM_WORDS  = {"هضا", "هظا", "هاظ", "هاد", "هادا", "هاي", "هذول", "هدول"}
EXCL_WORDS = {"يخي", "ياخي", "والله", "يعني"}
PREP_LOC   = {"في", "بوسط", "عند", "جنب", "على", "بنزول", "من", "بين", "ع", "ب", "بكل"}
VERB_ACT   = {"ورجيني", "اعرضلي", "حطيلي", "حطّيلي", "بتطلعيلي", "وصفيلي", "قارنيلي", "زرعنا", "عملنا", "أبلغ", "طافت", "واقف", "تكسر"}
METRIC_W   = {"حرارة", "حراره", "الخلية", "الخليه", "خلايا", "مؤشر", "الأولوية", "شوب", "أزمة", "زحمة", "تحويلات", "شكاوى", "الشكاوى"}

def linguistic_analysis(query, entities):
    tokens_with_spans = [(m.group(), m.start(), m.end()) for m in re.finditer(r"[\w\u0600-\u06FF٠-٩]+", query)]
    pos_tags = []
    iob_tags = []

    for tok, s, e in tokens_with_spans:
        norm_t = normalize_dialect(tok)
        iob = "O"
        for ent in entities:
            if s == ent["start"]:
                iob = f"B-{ent['type']}"
                break
            elif ent["start"] < s < ent["end"]:
                iob = f"I-{ent['type']}"
                break
        iob_tags.append({"token": tok, "iob": iob})

        if iob != "O":
            pos = f"NOUN_{iob.split('-')[1]}"
        elif re.fullmatch(r"[\d٠-٩]+", tok):
            pos = "NUM"
        elif re.fullmatch(r"[a-zA-Z]+", tok):
            pos = "LATIN_TERM"
        elif norm_t in INT_WORDS or tok in INT_WORDS:
            pos = "INT_PRON"
        elif norm_t in DEM_WORDS or tok in DEM_WORDS:
            pos = "DEM_PRON"
        elif norm_t in EXCL_WORDS or tok in EXCL_WORDS:
            pos = "INTERJ_DIALECT"
        elif norm_t in NEG_WORDS or tok in NEG_WORDS:
            pos = "NEG_PART"
        elif norm_t in PREP_LOC or tok in PREP_LOC:
            pos = "PREP_LOC"
        elif norm_t in VERB_ACT or tok in VERB_ACT:
            pos = "VERB_ACT"
        elif norm_t in METRIC_W or tok in METRIC_W:
            pos = "NOUN_METRIC"
        else:
            pos = "NOUN_GEN"
        pos_tags.append({"token": tok, "pos": pos})

    dependencies = []
    loc_ents = [e for e in entities if e["type"] in ("NEIGHBORHOOD", "STREET", "LANDMARK")]
    issue_ents = [e for e in entities if e["type"] in ("DEFECT_TYPE", "TRANSIT_SYSTEM")]
    cell_ents = [e for e in entities if e["type"] == "CELL_ID"]

    for iss in issue_ents:
        for loc in loc_ents:
            dependencies.append({
                "head": iss["canonical"],
                "relation": "located_at",
                "dependent": loc["canonical"]
            })

    for p in pos_tags:
        if p["pos"] == "INT_PRON":
            target = cell_ents[0]["text"] if cell_ents else (issue_ents[0]["canonical"] if issue_ents else (loc_ents[0]["canonical"] if loc_ents else "domain_metric"))
            dependencies.append({
                "head": p["token"],
                "relation": "query_target",
                "dependent": target
            })
        elif p["pos"] == "NEG_PART":
            dependencies.append({
                "head": p["token"],
                "relation": "negation_scope",
                "dependent": "clause_predicate"
            })

    return pos_tags, iob_tags, dependencies

# [NEW] دالة البحث في داتا الشكاوى المنظفة
def search_complaints(entities, df_comp, top_k=3):
    if df_comp is None or df_comp.empty:
        return {"total_matches": 0, "results": []}

    loc_terms = [normalize_ar(e["canonical"]) for e in entities if e["type"] in ("NEIGHBORHOOD", "STREET", "LANDMARK")]
    defect_terms = [normalize_ar(e["canonical"]) for e in entities if e["type"] in ("DEFECT_TYPE", "TRANSIT_SYSTEM")]

    search_cols = (
        df_comp["المنطقة_في_عمان"].astype(str) + " " +
        df_comp["الشارع_أو_المعلم_المحدد"].astype(str) + " " +
        df_comp["تصنيف_الشكوى"].astype(str) + " " +
        df_comp["clean_text"].astype(str)
    ).apply(normalize_ar)

    scores = np.zeros(len(df_comp), dtype=int)
    for t in loc_terms:
        scores += search_cols.str.contains(re.escape(t), na=False).astype(int) * 2
    for t in defect_terms:
        scores += search_cols.str.contains(re.escape(t), na=False).astype(int)

    matched = df_comp[scores > 0].copy()
    matched["_score"] = scores[scores > 0]
    matched = matched.sort_values(by=["_score", "تاريخ_النشر"], ascending=[False, False])

    results = []
    for _, r in matched.head(top_k).iterrows():
        results.append({
            "id": r["رقم_الشكوى"],
            "title": r["عنوان_الشكوى"],
            "category": r["تصنيف_الشكوى"],
            "area": r["المنطقة_في_عمان"],
            "location_detail": r["الشارع_أو_المعلم_المحدد"],
            "authority": r["الجهة_المعنية_بالمعالجة"],
            "date": r["تاريخ_النشر"],
            "status": r["حالة_معالجة_الشكوى"],
            "source_url": r["رابط_الخبر_المتحقق_منه"]
        })

    return {"total_matches": int(len(matched)), "results": results}

DOMAIN_ANCHORS = {
    "citizen_complaints": "شكوى شكاوي حفرة حفر حفرية مناهل منهل انارة زفتة مكب نفايات بلاغ ابلغ انحلت مفتوحة مكسور",
    "traffic_transportation": "الباص السريع brt ازمة سير زحمة تحويلات مرورية حركة السير محطة طريق مسكر حادث",
    "urban_heat_lst": "حرارة الحراره سطح الارض خلية الخلية lst شوب اعلى خلايا متوسط قارنيلي",
    "heat_priority_index": "مؤشر الاولوية الحرارية hpi الفئة الحرجة مدارس حساسية",
    "heat_mitigation_scenarios": "لو زرعنا اشجار اسطح بيضا اسطح عاكسة سيناريو التخضير الحمل الحراري",
    "gis_map_interaction": "خريطة الخريطة ورجيني اعرضلي حطيلي طبقة open map",
    "image_captioning_visual": "صورة ستلايت القمر الصناعي فضائية وصفيلي رفعتها",
    "multi_turn_conversation": "وهاي الخلية والي بعدها",
    "general_and_unsupported": "حرارة الجو عدد سكان اعرف عن الحرارة"
}

def extract_hybrid_features(text):
    words = text.split()
    feats = [f"W:{w}" for w in words]
    feats.extend([f"W2:{words[i]}_{words[i+1]}" for i in range(len(words) - 1)])
    padded = f" {text} "
    for n in (3, 4):
        feats.extend([f"C{n}:{padded[i:i+n]}" for i in range(len(padded) - n + 1)])
    return feats

# ---------------------------------------------------------
# 4. المحرك الرئيسي (يدعم MARBERTv2 + TF-IDF Fallback)
# ---------------------------------------------------------
def find_marbert_model_dir():
    base = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base, "models", "marbertv2_intent_best"),
        os.path.join(os.getcwd(), "Dialect_Analysis", "models", "marbertv2_intent_best"),
        os.path.join(os.getcwd(), "models", "marbertv2_intent_best"),
    ]
    for path in candidates:
        if os.path.isfile(os.path.join(path, "config.json")) and os.path.isfile(os.path.join(path, "model.safetensors")):
            return path
    return None

class FullStackUrbanNLPEngine:
    def __init__(self, model_dir=None):
        self.vocab = {}
        self.idf = None
        self.X = None
        self.anchor_vecs = {}
        self.df_ref = None
        self.intent_clf = None
        self.model_dir = model_dir or find_marbert_model_dir()
        self.session_state = {"last_cell_id": None, "last_cell_list": [], "last_intent": None, "last_area": None}

        if self.model_dir:
            try:
                from transformers import pipeline
                self.intent_clf = pipeline(
                    "text-classification",
                    model=self.model_dir,
                    tokenizer=self.model_dir
                )
                print(f"[INFO] Loaded MARBERTv2 intent model from: {self.model_dir}")
            except Exception as e:
                print(f"[WARN] Could not load MARBERTv2 ({e}). Falling back to TF-IDF.")
        else:
            print("[WARN] MARBERTv2 model folder not found. Using TF-IDF fallback.")

    def fit(self, df_ref):
        self.df_ref = df_ref.reset_index(drop=True)
        texts = self.df_ref["nlp_text"].tolist()
        docs_feats = [extract_hybrid_features(t) for t in texts]
        anchor_feats = {dom: extract_hybrid_features(normalize_dialect(anc)) for dom, anc in DOMAIN_ANCHORS.items()}

        all_terms = sorted({f for feats in docs_feats for f in feats} | {f for feats in anchor_feats.values() for f in feats})
        self.vocab = {term: i for i, term in enumerate(all_terms)}
        N = len(docs_feats)
        df_counts = np.zeros(len(all_terms))
        tf_mat = np.zeros((N, len(all_terms)), dtype=np.float32)

        for r_idx, feats in enumerate(docs_feats):
            for term, cnt in Counter(feats).items():
                c_idx = self.vocab[term]
                weight = 2.0 if term.startswith("W") else 1.0
                tf_mat[r_idx, c_idx] = weight * (1.0 + math.log(cnt))
                df_counts[c_idx] += 1

        self.idf = np.log((N + 1) / (df_counts + 1)) + 1.0
        tfidf = tf_mat * self.idf
        self.X = tfidf / (np.linalg.norm(tfidf, axis=1, keepdims=True) + 1e-12)

        for dom, feats in anchor_feats.items():
            v = np.zeros(len(self.vocab), dtype=np.float32)
            for term, cnt in Counter(feats).items():
                c_idx = self.vocab[term]
                weight = 2.0 if term.startswith("W") else 1.0
                v[c_idx] = weight * (1.0 + math.log(cnt)) * self.idf[c_idx]
            self.anchor_vecs[dom] = v / (np.linalg.norm(v) + 1e-12)
        return self

    def transform_one(self, text):
        v = np.zeros(len(self.vocab), dtype=np.float32)
        for term, cnt in Counter(extract_hybrid_features(text)).items():
            if term in self.vocab:
                c_idx = self.vocab[term]
                weight = 2.0 if term.startswith("W") else 1.0
                v[c_idx] = weight * (1.0 + math.log(cnt)) * self.idf[c_idx]
        return v / (np.linalg.norm(v) + 1e-12)

    def resolve_coreference(self, norm_q):
        resolved = {}
        if any(p in norm_q for p in ["هالخلايا", "هاي الخلايا"]) and self.session_state["last_cell_list"]:
            resolved["anaphora"] = "هالخلايا"
            resolved["resolved_cell_ids"] = self.session_state["last_cell_list"]
        elif any(p in norm_q for p in ["وهاي الخليه", "هاي الخليه"]) and self.session_state["last_cell_id"]:
            resolved["anaphora"] = "هاي الخلية"
            resolved["resolved_cell_id"] = self.session_state["last_cell_id"]
        elif "والي بعدها" in norm_q and self.session_state["last_intent"]:
            resolved["anaphora"] = "والي بعدها"
            resolved["inherited_intent"] = self.session_state["last_intent"]
            resolved["pagination_offset"] = "+1"
        return resolved

    def process(self, raw_query, mock_returned_cells=None):
        norm_q = normalize_dialect(raw_query)
        q_vec = self.transform_one(norm_q)
        sims = self.X @ q_vec
        entities = extract_urban_entities(raw_query)
        pos_tags, iob_tags, dependencies = linguistic_analysis(raw_query, entities)
        coref = self.resolve_coreference(norm_q)

        # حساب domain بالطريقة الهجينة الحالية
        domain_scores = defaultdict(float)
        for idx, sim in enumerate(sims):
            dom = self.df_ref.loc[idx, "domain"]
            if sim > domain_scores[dom]:
                domain_scores[dom] = float(sim)

        for dom, anc_vec in self.anchor_vecs.items():
            domain_scores[dom] = 0.65 * domain_scores[dom] + 0.35 * float(anc_vec @ q_vec)

        ent_types = {e["type"] for e in entities}
        if "DEFECT_TYPE" in ent_types:
            domain_scores["citizen_complaints"] += 0.30
        if "TRANSIT_SYSTEM" in ent_types:
            domain_scores["traffic_transportation"] += 0.30
        if "MAP_LAYER" in ent_types:
            domain_scores["gis_map_interaction"] += 0.25
        if any(w in norm_q for w in ["حراره الجو", "عدد سكان", "اعرف عن الحراره"]):
            domain_scores["general_and_unsupported"] += 0.35
        if any(w in norm_q for w in ["اولويه", "hpi", "مدارس", "الفئه الحرجه"]) and "MAP_LAYER" not in ent_types:
            domain_scores["heat_priority_index"] += 0.30
        if ("CELL_ID" in ent_types or "قارنيلي" in norm_q or "متوسط الحراره" in norm_q) and not any(w in norm_q for w in ["اولويه", "hpi", "مدارس", "صوره", "ستلايت", "القمر"]):
            domain_scores["urban_heat_lst"] += 0.25

        pred_domain = max(domain_scores.items(), key=lambda x: x[1])[0]
        dom_indices = self.df_ref[self.df_ref["domain"] == pred_domain].index.tolist()
        best_idx = max(dom_indices, key=lambda i: sims[i]) if dom_indices else int(np.argmax(sims))
        row = self.df_ref.iloc[best_idx]

        # تصنيف الـ intent باستخدام MARBERTv2 + normalize_ar
        if self.intent_clf is not None:
            pred = self.intent_clf(normalize_ar(raw_query), truncation=True, max_length=64)[0]
            pred_intent = pred["label"]
            intent_conf = round(float(pred["score"]), 4)
            pred_tool = INTENT_TO_TOOL.get(pred_intent, row["expected_tool"])
            intent_source = "marbertv2_intent_best"
        else:
            pred_intent = row["intent"]
            intent_conf = None
            pred_tool = row["expected_tool"]
            intent_source = "tfidf_fallback"

        pred_dialect = self.df_ref.iloc[int(np.argmax(sims))]["dialect_label"]
        if any(w in norm_q for w in ["اديش", "ايش", "بتطلعيلي", "وصفيلي"]):
            pred_dialect = "palestinian"
        elif any(w in norm_q for w in ["قديش", "هسا", "هالوقت", "شو", "بوسط", "ع الدوار", "هضا", "هظا", "يخي"]):
            pred_dialect = "jordanian"
        if re.search(r"[a-zA-Z]{2,}", raw_query):
            pred_dialect = "code_switch"

        # [NEW] البحث في داتا الشكاوى لما يكون السؤال أو النية مرتبطة بالشكاوى
        matched_complaints = None
        if pred_domain == "citizen_complaints" or "complaint" in str(pred_intent).lower():
            matched_complaints = search_complaints(entities, df_complaints, top_k=3)

        for e in entities:
            if e["type"] == "CELL_ID":
                self.session_state["last_cell_id"] = e["text"]
            elif e["type"] in ("NEIGHBORHOOD", "STREET", "LANDMARK"):
                self.session_state["last_area"] = e["canonical"]
        if mock_returned_cells:
            self.session_state["last_cell_list"] = mock_returned_cells
        self.session_state["last_intent"] = pred_intent

        return {
            "raw_query": raw_query,
            "normalized_query": norm_q,
            "dialect": pred_dialect,
            "domain": pred_domain,
            "intent": pred_intent,
            "intent_confidence": intent_conf,
            "intent_source": intent_source,
            "tool": pred_tool,
            "ner_entities": entities,
            "iob2_tags": iob_tags,
            "pos_tags": pos_tags,
            "dependencies": dependencies,
            "coreference_resolved": coref,
            "matched_complaints": matched_complaints  # [NEW]
        }

engine = FullStackUrbanNLPEngine().fit(df)

if __name__ == "__main__":
    test_sentence = "بالحسين في حفر بكل مكان خصوصا بدوار فراس يخي شو هضا"
    print(json.dumps(engine.process(test_sentence), ensure_ascii=False, indent=2))