"""
dialect_eda.py — analysis engine for the Amman Urban Assistant dialect-dataset
validation phase (Alexandria JO/PS, JODA, Maknuune).

READ-ONLY with respect to the raw datasets: it never writes back to D:\\Dialect_Datasets.
All light Arabic normalization here is for ANALYSIS metrics only (vocab / overlap /
dedup detection) and is never persisted onto the raw data.

Used by the three deliverable notebooks (01 inventory / 02 quality / 03 EDA). Each
notebook sets DATA_DIR/OUT_DIR (env or de.configure(...)) then calls these functions,
so the notebooks stay short and the logic has one source of truth. On Kaggle/Colab:
upload this file next to the notebook and set DIALECT_DATA_DIR.
"""
import os, re, io, json, collections, math
import pandas as pd, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import arabic_reshaper
from bidi.algorithm import get_display

# ------------------------------------------------------------------ paths ----
DATA_DIR = os.environ.get("DIALECT_DATA_DIR", r"D:\Dialect_Datasets")
OUT_DIR  = os.environ.get("DIALECT_OUT_DIR",  r"D:\Dialect_Analysis")
VIZ_DIR  = os.path.join(OUT_DIR, "visualizations")

def configure(data_dir=None, out_dir=None):
    global DATA_DIR, OUT_DIR, VIZ_DIR
    if data_dir: DATA_DIR = data_dir
    if out_dir:  OUT_DIR  = out_dir
    VIZ_DIR = os.path.join(OUT_DIR, "visualizations")
    os.makedirs(VIZ_DIR, exist_ok=True)
    return DATA_DIR, OUT_DIR
os.makedirs(VIZ_DIR, exist_ok=True)

# ------------------------------------------------------- Arabic rendering ----
def _pick_arabic_font():
    for cand in ["Tahoma", "Arial", "Segoe UI", "Times New Roman"]:
        try:
            p = fm.findfont(fm.FontProperties(family=cand), fallback_to_default=False)
            if p and os.path.exists(p):
                fm.fontManager.addfont(p); return fm.FontProperties(fname=p).get_name()
        except Exception:
            continue
    return None
_AR_FONT = _pick_arabic_font()
if _AR_FONT: plt.rcParams["font.family"] = _AR_FONT
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 110
GREEN, BLUE, ORANGE, RED, GREY = "#2F6B4F", "#2b6cb0", "#dd6b20", "#c53030", "#8a8a8a"

def ar(s):
    try: return get_display(arabic_reshaper.reshape(str(s)))
    except Exception: return str(s)

# ------------------------------------------------------- Arabic text utils ---
_TASHKEEL  = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF]")
_TATWEEL   = re.compile(r"\u0640")
_ZEROWIDTH = re.compile(r"[\u200b\u200c\u200d\u200e\u200f\ufeff]")
_ARABIC_CH = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_LATIN_CH  = re.compile(r"[A-Za-z]")
_WORD      = re.compile(r"[A-Za-z]+|[\u0621-\u064A\u0671-\u06D3]+")
_ARABIZI   = re.compile(r"\b(?=[a-z']*[23579])[a-z0-9']{2,}\b", re.I)
_REPLCHAR  = "\ufffd"

def strip_tashkeel(s): return _TASHKEEL.sub("", _TATWEEL.sub("", str(s)))
def normalize_ar(s):
    s = strip_tashkeel(_ZEROWIDTH.sub("", str(s)))
    s = re.sub(r"[إأآٱ]", "ا", s).replace("ى","ي").replace("ؤ","و").replace("ئ","ي").replace("ة","ه")
    return re.sub(r"\s+", " ", s).strip()
def tokenize(s, normalize=False):
    return _WORD.findall(normalize_ar(s) if normalize else strip_tashkeel(str(s)))
def arabic_ratio(s):
    letters=[c for c in str(s) if c.isalpha()]
    return sum(1 for c in letters if _ARABIC_CH.match(c))/len(letters) if letters else 0.0
def has_arabic(s): return bool(_ARABIC_CH.search(str(s)))
def has_latin(s):  return bool(_LATIN_CH.search(str(s)))
def is_code_switch(s): return has_arabic(s) and has_latin(s)
def zero_width_count(s): return len(_ZEROWIDTH.findall(str(s)))
def is_arabizi(s): return (not has_arabic(s)) and bool(_ARABIZI.search(str(s)))
def is_blank(s): return (s is None) or (str(s).strip()=="")

# --------------------------------------------------------------- loaders -----
ALEX = {"Jordan": "Alexandria_Jordan", "Palestine": "Alexandria_Palestine"}
SPLITS_ALEX = {"train":"train-00000-of-00001.parquet","dev":"dev-00000-of-00001.parquet",
               "test":"test-00000-of-00001.parquet"}
JODA_FILES = {"train":"diacritized_train_set.xlsx","valid":"diacritized_valid_set.xlsx",
              "test":"diacritized_test_set.xlsx"}

def load_alexandria(country, split):
    return pd.read_parquet(os.path.join(DATA_DIR, ALEX[country], SPLITS_ALEX[split]))

def alex_turns(df, country, split):
    rows=[]
    for _, r in df.iterrows():
        for which, lang in (("dialectal_conversation","dialect"),("english_conversation","english")):
            conv = r[which]; conv = list(conv) if conv is not None else []
            for t in conv:
                if isinstance(t, dict):
                    rows.append({"country":country,"split":split,"conv_id":r["conv_id"],
                                 "domain":r["domain"],"dialect":r["dialect"],"lang":lang,
                                 "speaker":t.get("speaker"),"text":t.get("text","") or ""})
    return pd.DataFrame(rows)

def load_joda(split):
    return pd.read_excel(os.path.join(DATA_DIR,"JODA","Dataset",JODA_FILES[split]), engine="openpyxl")

def load_maknuune():
    return pd.read_csv(os.path.join(DATA_DIR,"Maknuune","maknuune-v1.0.1","maknuune-v1.0.1.tsv"),
                       sep="\t", dtype=str, keep_default_na=False)

def file_size(path):
    try: return os.path.getsize(path)
    except OSError: return None

# ----------------------------------------------------------- corpus cache ----
_CACHE = {}
def corpus():
    """Load everything once; return a dict of frames used across tasks."""
    if _CACHE: return _CACHE
    alex_conv, alex_turn = {}, []
    for c in ALEX:
        for sp in SPLITS_ALEX:
            df = load_alexandria(c, sp); alex_conv[(c,sp)] = df
            alex_turn.append(alex_turns(df, c, sp))
    alex_turn = pd.concat(alex_turn, ignore_index=True)
    joda = {sp: load_joda(sp) for sp in JODA_FILES}
    mak  = load_maknuune()
    _CACHE.update(alex_conv=alex_conv, alex_turn=alex_turn, joda=joda, mak=mak)
    return _CACHE

# =============================================================================
# TASK 1 — INVENTORY
# =============================================================================
def build_inventory():
    C = corpus(); rows=[]
    for c in ALEX:
        for sp in SPLITS_ALEX:
            df = C["alex_conv"][(c,sp)]
            tt = C["alex_turn"][(C["alex_turn"].country==c)&(C["alex_turn"].split==sp)&(C["alex_turn"].lang=="dialect")]
            rows.append(dict(dataset=f"Alexandria-{c}", split=sp, format="parquet",
                             unit="conversation", records=len(df), turns=len(tt),
                             columns=df.shape[1],
                             size_bytes=file_size(os.path.join(DATA_DIR,ALEX[c],SPLITS_ALEX[sp]))))
    for sp in JODA_FILES:
        df = C["joda"][sp]
        rows.append(dict(dataset="JODA", split=sp, format="xlsx", unit="sentence",
                         records=len(df), turns=None, columns=df.shape[1],
                         size_bytes=file_size(os.path.join(DATA_DIR,"JODA","Dataset",JODA_FILES[sp]))))
    mk = C["mak"]
    rows.append(dict(dataset="Maknuune", split="(single)", format="tsv", unit="lexicon_entry",
                     records=len(mk), turns=None, columns=mk.shape[1],
                     size_bytes=file_size(os.path.join(DATA_DIR,"Maknuune","maknuune-v1.0.1","maknuune-v1.0.1.tsv"))))
    summary = pd.DataFrame(rows)
    summary["size_MB"] = (summary["size_bytes"]/1e6).round(2)
    meta = {
      "Alexandria-Jordan": dict(columns=list(C["alex_conv"][("Jordan","train")].columns),
          purpose="Parallel English->Jordanian-dialect task-oriented conversations (domain-grounded).",
          source="Alexandria multilingual dialectal conversation dataset (Jordanian subset).",
          license="See dataset card on source hub (per-dataset terms)."),
      "Alexandria-Palestine": dict(columns=list(C["alex_conv"][("Palestine","train")].columns),
          purpose="Parallel English->Palestinian-dialect task-oriented conversations (domain-grounded).",
          source="Alexandria multilingual dialectal conversation dataset (Palestinian subset)."),
      "JODA": dict(columns=list(C["joda"]["train"].columns),
          purpose="Jordanian dialect sentences with MSA-style correction + full diacritization.",
          source="JODA (Jordanian Diacritized) — see JODA/README.md + LICENSE.txt in the dataset."),
      "Maknuune": dict(columns=list(C["mak"].columns),
          purpose="Open Palestinian Arabic lexicon (roots/lemmas/forms/glosses) for lexical enrichment.",
          source="Maknuune v1.0.1 Palestinian Arabic lexicon — see LICENSE.txt in the dataset."),
    }
    return summary, meta

# =============================================================================
# TASK 2 — DATA QUALITY
# =============================================================================
def _examples(series, mask, k=3, maxlen=90):
    vals = series[mask].astype(str).tolist()[:k]
    return [v[:maxlen] for v in vals]

def text_quality(series, name):
    s = series.fillna("").astype(str)
    n = len(s)
    blank = s.map(is_blank)
    norm = s.map(normalize_ar)
    toks = s.map(lambda x: len(tokenize(x)))
    zw = s.map(zero_width_count)
    repl = s.map(lambda x: _REPLCHAR in x)
    nonar = s.map(lambda x: arabic_ratio(x) < 0.3) & ~blank
    cs = s.map(is_code_switch)
    arz = s.map(is_arabizi)
    exact_dup = s.duplicated(keep="first") & ~blank
    norm_dup = norm.duplicated(keep="first") & ~blank
    return dict(
        name=name, rows=int(n),
        blank=int(blank.sum()), blank_ex=_examples(s, blank),
        exact_dupes=int(exact_dup.sum()), exact_dup_ex=_examples(s, exact_dup),
        near_dupes_norm=int(norm_dup.sum()),
        zero_width_rows=int((zw>0).sum()), zero_width_ex=_examples(s, zw>0),
        replacement_char_rows=int(repl.sum()), repl_ex=_examples(s, repl),
        nonarabic_rows=int(nonar.sum()), nonarabic_ex=_examples(s, nonar),
        codeswitch_rows=int(cs.sum()), codeswitch_ex=_examples(s, cs),
        arabizi_rows=int(arz.sum()), arabizi_ex=_examples(s, arz),
        tok_mean=round(float(toks.mean()),2), tok_median=float(toks.median()),
        tok_max=int(toks.max()) if n else 0,
    )

def _leakage(split_series: dict):
    """Normalized-text overlap between splits (data leakage)."""
    norm = {k: set(v.fillna("").map(normalize_ar)) - {""} for k,v in split_series.items()}
    out = {}
    keys = list(norm)
    for i in range(len(keys)):
        for j in range(i+1,len(keys)):
            a,b = keys[i],keys[j]
            inter = norm[a] & norm[b]
            out[f"{a}∩{b}"] = int(len(inter))
    return out

def spelling_variation(series):
    s = " ".join(series.fillna("").astype(str).map(strip_tashkeel).tolist())
    total_alef = len(re.findall(r"[اأإآ]", s))
    return dict(
        hamza_alef=len(re.findall(r"[أإآ]", s)), plain_alef=len(re.findall(r"ا", s)),
        alef_variants_pct=round(100*len(re.findall(r"[أإآ]", s))/total_alef,1) if total_alef else 0,
        ta_marbuta=len(re.findall(r"ة", s)), ha=len(re.findall(r"ه", s)),
        alef_maqsura=len(re.findall(r"ى", s)), ya=len(re.findall(r"ي", s)),
    )

def assess_quality():
    C = corpus(); Q = {}
    at = C["alex_turn"]
    for c in ALEX:
        dia = at[(at.country==c)&(at.lang=="dialect")]
        Q[f"Alexandria-{c} (dialect turns)"] = text_quality(dia["text"], f"Alexandria-{c}")
        Q[f"Alexandria-{c} (dialect turns)"]["spelling"] = spelling_variation(dia["text"])
        # dialect label consistency
        conv_all = pd.concat([C["alex_conv"][(c,sp)] for sp in SPLITS_ALEX], ignore_index=True)
        Q[f"Alexandria-{c} (dialect turns)"]["dialect_labels"] = conv_all["dialect"].value_counts().to_dict()
        Q[f"Alexandria-{c} (dialect turns)"]["country_values"] = conv_all["country"].value_counts().to_dict()
        Q[f"Alexandria-{c} (dialect turns)"]["domains"] = conv_all["domain"].value_counts().to_dict()
        Q[f"Alexandria-{c} (dialect turns)"]["top_translator_share_pct"] = round(
            100*conv_all["translator_id"].value_counts(normalize=True).iloc[0],1)
    # Alexandria leakage (dialect turn text) per country across splits
    for c in ALEX:
        sseries = {sp: at[(at.country==c)&(at.split==sp)&(at.lang=="dialect")]["text"] for sp in SPLITS_ALEX}
        Q[f"Alexandria-{c} (dialect turns)"]["leakage_norm_text"] = _leakage(sseries)
        convid = {sp: set(C["alex_conv"][(c,sp)]["conv_id"]) for sp in SPLITS_ALEX}
        Q[f"Alexandria-{c} (dialect turns)"]["leakage_conv_id"] = {
            f"{a}∩{b}": len(convid[a]&convid[b]) for i,a in enumerate(SPLITS_ALEX) for b in list(SPLITS_ALEX)[i+1:]}
    # JODA
    for sp in JODA_FILES:
        df = C["joda"][sp]
        Q[f"JODA-{sp} (Text)"] = text_quality(df["Text"], f"JODA-{sp}")
        Q[f"JODA-{sp} (Text)"]["spelling"] = spelling_variation(df["Text"])
        Q[f"JODA-{sp} (Text)"]["source_dist"] = df["Source"].value_counts().to_dict()
        Q[f"JODA-{sp} (Text)"]["type_dist"] = df["Type"].value_counts().to_dict()
        Q[f"JODA-{sp} (Text)"]["missing_corrected"] = int(df["Corrected Text"].map(is_blank).sum())
        Q[f"JODA-{sp} (Text)"]["missing_diacritized"] = int(df["Diacritized Text"].map(is_blank).sum())
    Q["JODA (leakage Text)"] = _leakage({sp: C["joda"][sp]["Text"] for sp in JODA_FILES})
    # Maknuune (lexicon-specific)
    mk = C["mak"]
    Q["Maknuune (lexicon)"] = dict(
        name="Maknuune", rows=int(len(mk)),
        unique_lemmas=int(mk["LEMMA"].nunique()), unique_roots=int(mk["ROOT"].nunique()),
        unique_forms=int(mk["FORM"].nunique()),
        missing_gloss=int(mk["GLOSS"].map(is_blank).sum()),
        missing_gloss_msa=int(mk["GLOSS_MSA"].map(is_blank).sum()),
        missing_example=int(mk["EXAMPLE_USAGE"].map(is_blank).sum()),
        missing_root=int(mk["ROOT"].map(is_blank).sum()),
        dup_lemma_analysis=int(mk.duplicated(subset=["LEMMA","ANALYSIS","GLOSS"]).sum()),
        pos_dist=mk["ANALYSIS"].map(lambda x: str(x).split(":")[0]).value_counts().head(15).to_dict(),
        top_annotator_share_pct=round(100*mk["ANNOTATOR"].value_counts(normalize=True).iloc[0],1) if mk["ANNOTATOR"].notna().any() else None,
    )
    return Q

# =============================================================================
# TASK 3 — EXPLORATORY DATA ANALYSIS (figures -> VIZ_DIR)
# =============================================================================
def _save(fig, name):
    os.makedirs(VIZ_DIR, exist_ok=True)
    path = os.path.join(VIZ_DIR, name)
    fig.tight_layout(); fig.savefig(path, bbox_inches="tight"); plt.close(fig)
    return path

def _counter(series, normalize=True, min_len=2):
    c = collections.Counter()
    for x in series:
        for w in tokenize(x, normalize=normalize):
            if len(w) >= min_len and not w.isascii():  # Arabic word-forms only for vocab
                c[w] += 1
    return c

def run_eda(save=True):
    C = corpus(); at = C["alex_turn"]; E = {}
    jo = at[(at.country=="Jordan")&(at.lang=="dialect")]["text"]
    ps = at[(at.country=="Palestine")&(at.lang=="dialect")]["text"]
    joda_text = pd.concat([C["joda"][sp]["Text"] for sp in JODA_FILES], ignore_index=True)

    # ---- 1. dataset sizes (records; units differ -> annotate) ----
    inv,_ = build_inventory()
    agg = inv.groupby("dataset")["records"].sum()
    fig,axp=plt.subplots(figsize=(7,4))
    axp.bar([ar("ألكسندريا-الأردن") if "Jordan" in k else ar("ألكسندريا-فلسطين") if "Palestine" in k else k for k in agg.index],
            agg.values, color=[GREEN,GREEN,BLUE,ORANGE])
    axp.set_yscale("log"); axp.set_ylabel("records (log)")
    axp.set_title(ar("حجم كل مجموعة بيانات (وحدات مختلفة: محادثات/جُمل/مدخلات)"))
    for i,v in enumerate(agg.values): axp.text(i,v,f"{v:,}",ha="center",va="bottom",fontsize=8)
    if save:_save(fig,"01_dataset_sizes.png")
    E["records_by_dataset"]={k:int(v) for k,v in agg.items()}

    # ---- 2. Alexandria splits (conversations) ----
    fig,axp=plt.subplots(figsize=(7,4)); x=np.arange(3); w=0.35
    jov=[len(C["alex_conv"][("Jordan",sp)]) for sp in SPLITS_ALEX]
    psv=[len(C["alex_conv"][("Palestine",sp)]) for sp in SPLITS_ALEX]
    axp.bar(x-w/2,jov,w,label=ar("الأردن"),color=GREEN); axp.bar(x+w/2,psv,w,label=ar("فلسطين"),color=BLUE)
    axp.set_xticks(x); axp.set_xticklabels(["train","dev","test"]); axp.legend()
    axp.set_title(ar("توزيع تقسيمات ألكسندريا (عدد المحادثات)")); axp.set_ylabel("conversations")
    if save:_save(fig,"02_alex_splits.png")

    # ---- 3. turns per conversation ----
    def turns_per_conv(c):
        d=at[(at.country==c)&(at.lang=="dialect")]
        return d.groupby("conv_id").size()
    fig,axp=plt.subplots(figsize=(7,4))
    axp.hist(turns_per_conv("Jordan"),bins=range(0,16),alpha=.6,label=ar("الأردن"),color=GREEN)
    axp.hist(turns_per_conv("Palestine"),bins=range(0,16),alpha=.6,label=ar("فلسطين"),color=BLUE)
    axp.set_xlabel("turns / conversation"); axp.set_ylabel("conversations"); axp.legend()
    axp.set_title(ar("عدد الأدوار في كل محادثة")); 
    if save:_save(fig,"03_alex_turns_per_conv.png")
    E["turns_per_conv_mean"]={"Jordan":round(float(turns_per_conv("Jordan").mean()),2),
                              "Palestine":round(float(turns_per_conv("Palestine").mean()),2)}

    # ---- 4. token-length distributions ----
    jo_len=jo.map(lambda x:len(tokenize(x))); ps_len=ps.map(lambda x:len(tokenize(x)))
    jd_len=joda_text.map(lambda x:len(tokenize(x)))
    fig,axp=plt.subplots(figsize=(7,4))
    for d,l,col in [(jo_len,ar("ألكسندريا-الأردن (دور)"),GREEN),(ps_len,ar("ألكسندريا-فلسطين (دور)"),BLUE),(jd_len,ar("JODA (جملة)"),ORANGE)]:
        axp.hist(d.clip(upper=40),bins=range(0,41,2),alpha=.5,label=l,color=col,density=True)
    axp.set_xlabel("tokens"); axp.set_ylabel("density"); axp.legend()
    axp.set_title(ar("توزيع أطوال النصوص بالكلمات")); 
    if save:_save(fig,"04_token_length.png")
    E["token_len"]={"alex_JO_mean":round(float(jo_len.mean()),2),"alex_PS_mean":round(float(ps_len.mean()),2),
                    "joda_mean":round(float(jd_len.mean()),2)}

    # ---- vocab counters ----
    cj,cp = _counter(jo), _counter(ps); cjd=_counter(joda_text)
    mak_forms=set(C["mak"]["FORM"].map(normalize_ar))-{""}
    E["vocab"]={"alex_JO":len(cj),"alex_PS":len(cp),"JODA":len(cjd),"Maknuune_forms":len(mak_forms)}

    # ---- 5. vocab sizes ----
    fig,axp=plt.subplots(figsize=(7,4))
    vs=E["vocab"]
    axp.bar([ar("ألكسندريا-الأردن"),ar("ألكسندريا-فلسطين"),"JODA",ar("مكنونة (أشكال)")],
            [vs["alex_JO"],vs["alex_PS"],vs["JODA"],vs["Maknuune_forms"]],color=[GREEN,BLUE,ORANGE,RED])
    axp.set_ylabel("unique normalized word-forms"); axp.set_title(ar("حجم المفردات (بعد تطبيع خفيف للتحليل)"))
    for i,v in enumerate([vs["alex_JO"],vs["alex_PS"],vs["JODA"],vs["Maknuune_forms"]]):
        axp.text(i,v,f"{v:,}",ha="center",va="bottom",fontsize=8)
    if save:_save(fig,"05_vocab_sizes.png")

    # ---- 6-8 top words ----
    def top_fig(counter,title,fname,color,k=20):
        items=counter.most_common(k)
        fig,axp=plt.subplots(figsize=(7,5))
        axp.barh([ar(w) for w,_ in items][::-1],[n for _,n in items][::-1],color=color)
        axp.set_title(ar(title)); axp.set_xlabel("frequency")
        if save:_save(fig,fname)
        return items[:15]
    E["top_JO"]=[w for w,_ in top_fig(cj,"أكثر الكلمات تكراراً — ألكسندريا الأردن","06_top_words_alex_jo.png",GREEN)]
    E["top_PS"]=[w for w,_ in top_fig(cp,"أكثر الكلمات تكراراً — ألكسندريا فلسطين","07_top_words_alex_ps.png",BLUE)]
    E["top_JODA"]=[w for w,_ in top_fig(cjd,"أكثر الكلمات تكراراً — JODA","08_top_words_joda.png",ORANGE)]

    # ---- 9 Zipf ----
    freqs=sorted(cjd.values(),reverse=True)
    fig,axp=plt.subplots(figsize=(6,5))
    axp.loglog(range(1,len(freqs)+1),freqs,color=ORANGE,lw=1)
    axp.set_xlabel("rank (log)"); axp.set_ylabel("frequency (log)")
    axp.set_title(ar("توزيع تكرار الكلمات — JODA (مقياس Zipf)"))
    if save:_save(fig,"09_zipf.png")

    # ---- 10 JO/PS vocab overlap ----
    sj=set(w for w,n in cj.items() if n>=2); sp=set(w for w,n in cp.items() if n>=2)
    shared=sj&sp; jacc=len(shared)/len(sj|sp) if (sj|sp) else 0
    fig,axp=plt.subplots(figsize=(6,4))
    axp.bar([ar("الأردن فقط"),ar("مشترك"),ar("فلسطين فقط")],
            [len(sj-sp),len(shared),len(sp-sj)],color=[GREEN,GREY,BLUE])
    axp.set_title(ar(f"تداخل المفردات الأردني↔الفلسطيني (Jaccard={jacc:.2f})")); axp.set_ylabel("word-forms (count≥2)")
    if save:_save(fig,"10_jo_ps_overlap.png")
    E["jo_ps_jaccard"]=round(jacc,3); E["jo_ps_counts"]={"JO_only":len(sj-sp),"shared":len(shared),"PS_only":len(sp-sj)}

    # ---- 11 distinctive words ----
    tj=sum(cj.values()); tp=sum(cp.values())
    cand=[w for w in (sj|sp) if (cj[w]+cp[w])>=10]
    score={w:(cj[w]/tj+1e-9)/(cj[w]/tj+cp[w]/tp+2e-9) for w in cand}
    jo_dist=sorted(cand,key=lambda w:-score[w])[:12]; ps_dist=sorted(cand,key=lambda w:score[w])[:12]
    fig,(a1,a2)=plt.subplots(1,2,figsize=(11,5))
    a1.barh([ar(w) for w in jo_dist][::-1],[cj[w] for w in jo_dist][::-1],color=GREEN); a1.set_title(ar("مميِّزة للأردني"))
    a2.barh([ar(w) for w in ps_dist][::-1],[cp[w] for w in ps_dist][::-1],color=BLUE); a2.set_title(ar("مميِّزة للفلسطيني"))
    if save:_save(fig,"11_jo_ps_distinctive.png")
    E["distinctive_JO"]=jo_dist; E["distinctive_PS"]=ps_dist

    # ---- 12 code-switching rate ----
    def cs_rate(s): s=s.fillna("").astype(str); return round(100*s.map(is_code_switch).mean(),2)
    rates={"Alex-JO":cs_rate(jo),"Alex-PS":cs_rate(ps),"JODA":cs_rate(joda_text)}
    fig,axp=plt.subplots(figsize=(6,4))
    axp.bar(list(rates),list(rates.values()),color=[GREEN,BLUE,ORANGE])
    axp.set_ylabel("% rows w/ Arabic+Latin"); axp.set_title(ar("نسبة التبديل اللغوي (عربي+لاتيني)"))
    for i,v in enumerate(rates.values()): axp.text(i,v,f"{v}%",ha="center",va="bottom")
    if save:_save(fig,"12_code_switch.png")
    E["code_switch_pct"]=rates

    # ---- 13 missing + duplicate rates ----
    def rate_blank_dup(s):
        s=s.fillna("").astype(str); b=100*s.map(is_blank).mean()
        d=100*(s.duplicated()&~s.map(is_blank)).mean(); return round(b,2),round(d,2)
    names=["Alex-JO","Alex-PS","JODA"]; series=[jo,ps,joda_text]
    bl=[rate_blank_dup(s)[0] for s in series]; du=[rate_blank_dup(s)[1] for s in series]
    fig,axp=plt.subplots(figsize=(6,4)); x=np.arange(len(names)); w=.35
    axp.bar(x-w/2,bl,w,label=ar("فارغ %"),color=RED); axp.bar(x+w/2,du,w,label=ar("مكرر %"),color=GREY)
    axp.set_xticks(x); axp.set_xticklabels(names); axp.legend(); axp.set_title(ar("نسب الفراغ والتكرار"))
    if save:_save(fig,"13_missing_dupes.png")
    E["blank_pct"]=dict(zip(names,bl)); E["dup_pct"]=dict(zip(names,du))

    # ---- 14 domains ----
    convJO=pd.concat([C["alex_conv"][("Jordan",sp)] for sp in SPLITS_ALEX]); 
    convPS=pd.concat([C["alex_conv"][("Palestine",sp)] for sp in SPLITS_ALEX])
    doms=sorted(set(convJO["domain"])|set(convPS["domain"]))
    dj=convJO["domain"].value_counts(); dp=convPS["domain"].value_counts()
    fig,axp=plt.subplots(figsize=(8,max(4,0.32*len(doms))))
    y=np.arange(len(doms))
    axp.barh(y-0.2,[dj.get(d,0) for d in doms],0.4,label=ar("الأردن"),color=GREEN)
    axp.barh(y+0.2,[dp.get(d,0) for d in doms],0.4,label=ar("فلسطين"),color=BLUE)
    axp.set_yticks(y); axp.set_yticklabels([ar(d) for d in doms],fontsize=7); axp.legend()
    axp.set_title(ar("توزيع المجالات (المحادثات)")); 
    if save:_save(fig,"14_alex_domains.png")
    E["n_domains"]=len(doms)

    # ---- 15 JODA source + type ----
    jall=pd.concat([C["joda"][sp].assign(split=sp) for sp in JODA_FILES],ignore_index=True)
    src=jall["Source"].value_counts().head(10); typ=jall["Type"].value_counts()
    fig,(a1,a2)=plt.subplots(1,2,figsize=(11,4))
    a1.barh([ar(s) for s in src.index][::-1],src.values[::-1],color=ORANGE); a1.set_title(ar("مصادر JODA (أعلى 10)"))
    a2.bar([str(t) for t in typ.index],typ.values,color=ORANGE); a2.set_title(ar("توزيع عمود Type في JODA"))
    if save:_save(fig,"15_joda_source_type.png")
    E["joda_sources_top"]={str(k):int(v) for k,v in src.items()}; E["joda_type_dist"]={str(k):int(v) for k,v in typ.items()}

    # ---- 16 Maknuune POS + coverage ----
    mk=C["mak"]; pos=mk["ANALYSIS"].map(lambda x:str(x).split(":")[0]).value_counts().head(10)
    cov={"gloss":100*(1-mk["GLOSS"].map(is_blank).mean()),"gloss_msa":100*(1-mk["GLOSS_MSA"].map(is_blank).mean()),
         "example":100*(1-mk["EXAMPLE_USAGE"].map(is_blank).mean())}
    fig,(a1,a2)=plt.subplots(1,2,figsize=(11,4))
    a1.barh([ar(p) for p in pos.index][::-1],pos.values[::-1],color=RED); a1.set_title(ar("أقسام الكلام — مكنونة (أعلى 10)"))
    a2.bar([ar("شرح"),ar("شرح فصحى"),ar("مثال")],list(cov.values()),color=RED); a2.set_ylabel("% filled")
    a2.set_title(ar("تغطية الحقول — مكنونة"))
    if save:_save(fig,"16_maknuune_coverage.png")
    E["maknuune_coverage_pct"]={k:round(v,1) for k,v in cov.items()}
    return E

# =============================================================================
# ORCHESTRATION
# =============================================================================
def _jsonable(o):
    if isinstance(o,(np.integer,)): return int(o)
    if isinstance(o,(np.floating,)): return float(o)
    if isinstance(o,dict): return {str(k):_jsonable(v) for k,v in o.items()}
    if isinstance(o,(list,tuple)): return [_jsonable(x) for x in o]
    return o

def save_all():
    os.makedirs(OUT_DIR, exist_ok=True); os.makedirs(VIZ_DIR, exist_ok=True)
    summary, meta = build_inventory()
    summary.to_csv(os.path.join(OUT_DIR,"Dataset_Summary.csv"), index=False, encoding="utf-8-sig")
    quality = assess_quality()
    eda = run_eda(save=True)
    stats = dict(inventory=summary.to_dict(orient="records"), meta=meta, quality=quality, eda=eda)
    with open(os.path.join(OUT_DIR,"stats.json"),"w",encoding="utf-8") as f:
        json.dump(_jsonable(stats), f, ensure_ascii=False, indent=2)
    return stats
