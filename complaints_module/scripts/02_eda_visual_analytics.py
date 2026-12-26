# -*- coding: utf-8 -*-
"""
UrbanSense-AI | Complaints Module — Phase 3: Exploratory Data Analysis (EDA)
============================================================================
Generates 11 standalone, 300 DPI luxury presentation figures styled in the
unified Amman Urban Twin AI visual theme (one chart per image + side insights panel),
plus a complete machine-readable JSON insights report.
"""

import json
import os
import sys
from collections import Counter

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from wordcloud import WordCloud

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from urban_twin_theme import THEME, CHART_COLORS, ar, create_twin_slide, style_axis

# Short clean Arabic category display names for crisp axes
CAT_SHORT = {
    "أزمات وازدحامات مرورية":                       "أزمات وازدحامات مرورية",
    "إشارات مرورية ومفترقات وطرق التفافية":          "إشارات مرورية ومفترقات",
    "جسور وممرات وأنفاق المشاة والسلامة المرورية":   "جسور وممرات المشاة",
    "أعمال الطرق والتحويلات المرورية":               "أعمال الطرق والتحويلات",
    "تصريف مياه الأمطار وفيضان المناهيل":            "تصريف الأمطار والمناهيل",
    "أرصفة وإنارة وعوائق سلامة مرورية":              "أرصفة وإنارة وعوائق",
    "هبوطات وتلف طبقات الإسفلت والحفر":              "هبوطات الإسفلت والحفر",
    "خدمات النقل العام والباص السريع":               "النقل العام والباص السريع",
}

AUTH_SHORT = {
    "أمانة عمّان الكبرى / إدارة السير المركزية":              "إدارة السير المركزية",
    "أمانة عمّان الكبرى / دائرة الإنشاءات":                   "أمانة عمّان / الإنشاءات",
    "أمانة عمّان الكبرى / دائرة عمليات المرور":               "أمانة عمّان / عمليات المرور",
    "أمانة عمّان الكبرى / دائرة تصريف مياه الأمطار":          "أمانة عمّان / تصريف الأمطار",
    "أمانة عمّان الكبرى / دائرة صيانة الطرق":                 "أمانة عمّان / صيانة الطرق",
    "أمانة عمّان الكبرى / دائرة عمليات النقل العام":          "أمانة عمّان / النقل العام",
    "وزارة الأشغال العامة والإسكان / إدارة العمليات الميدانية": "وزارة الأشغال العامة",
}

# Prettify normalized lemmas for clean human display on word frequency charts
DISPLAY_WORD_FIX = {
    "امانه": "أمانة", "ازمه": "أزمة", "اشاره": "إشارة", "حفره": "حفرة",
    "مركبه": "مركبة", "اداره": "إدارة", "حركه": "حركة", "منطقه": "منطقة",
    "مدينه": "مدينة", "سياره": "سيارة", "حافله": "حافلة", "اناره": "إنارة",
    "صيانه": "صيانة", "سلامه": "سلامة", "مشاه": "مشاة", "تحويله": "تحويلة",
    "عباره": "عبارة", "محطه": "محطة", "مدرسه": "مدرسة", "شكوي": "شكوى",
    "مروريه": "مرورية", "ضوئي": "ضوئية", "اشغال": "أشغال", "عامه": "عامة",
    "رئيسيه": "رئيسية", "مركزيه": "مركزية", "الاردن": "الأردن", "عمان": "عمّان",
    "امطار": "أمطار", "مطر": "مطر", "سير": "سير", "طريق": "طريق", "شارع": "شارع",
}


def pretty_ar_word(w: str) -> str:
    return DISPLAY_WORD_FIX.get(w, w)


def run_phase3_eda():
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    in_csv = os.path.join(repo_root, "complaints_module", "data", "processed", "Amman_Complaints_NLP_Ready_146.csv")
    heat_csv = os.path.join(repo_root, "heat_module", "data", "processed", "Amman_Heat_Preprocessed_2026.csv")
    fig_dir = os.path.join(repo_root, "complaints_module", "outputs", "figures", "phase3_eda")
    report_json = os.path.join(repo_root, "complaints_module", "outputs", "reports", "phase3_eda_report.json")
    os.makedirs(fig_dir, exist_ok=True)

    print("[Phase 3 | 1/4] Loading preprocessed 146-record dataset...")
    df = pd.read_csv(in_csv, encoding="utf-8-sig")
    N = len(df)
    phase_tag = "PHASE 3  •  EXPLORATORY DATA ANALYSIS (EDA)"

    # ==================================================================
    # 01: Category Distribution (8 Classes)
    # ==================================================================
    cat_counts = df["تصنيف_الشكوى"].value_counts()
    top_cat = cat_counts.index[0]
    top_cat_n = int(cat_counts.iloc[0])
    top_cat_pct = round(top_cat_n / N * 100, 1)

    fig, ax = create_twin_slide(
        title_ar="توزيع شكاوى وحوادث عمّان على الفئات الثمانية",
        subtitle_ar="رصد التوزيع التكراري لكافة الفئات الحضرية والمرورية في قاعدة البيانات المعتمدة (146 سجل)",
        phase_badge=phase_tag,
        hero_value=f"{top_cat_pct}%",
        hero_label_ar="أزمات وازدحامات مرورية",
        hero_sub_ar=f"61 شكوى من أصل 146  •  وباقي 7 فئات: 10–14 شكوى",
        insights_ar=[
            f"تتصدّر فئة (أزمات وازدحامات مرورية) بـ {top_cat_n} سجلاً ({top_cat_pct}%) نتيجة الضغط المروري اليومي والحوادث.",
            "تتساوى في المرتبة الثانية فئتا (إشارات مرورية ومفترقات) و(جسور وممرات المشاة) بـ 14 شكوى لكل منهما (9.6%).",
            "تليها (أعمال الطرق والتحويلات: 13)، ثم (تصريف الأمطار والمناهيل: 12)، ثم (الحفر) و(الأرصفة والإنارة: 11 لكل منهما).",
            "أقل فئة عدداً هي (النقل العام والباص السريع: 10 سجلات = 6.8%)، مما يؤكد تغطية شاملة لكل محاور البنية التحتية.",
        ],
        nlp_takeaway_ar="وجود 8 فئات بتوزيع غير متساوٍ يوجّهنا لاستخدام Stratified 5-Fold CV لضمان تمثيل كل فئة في التدريب والاختبار.",
        is_barh=True,
    )
    c_labels = [ar(CAT_SHORT.get(c, c)) for c in cat_counts.index][::-1]
    c_vals = cat_counts.values[::-1]
    c_cols = [THEME["emerald"] if v == top_cat_n else (THEME["sage"] if v >= 13 else THEME["mint_bright"]) for v in c_vals]
    bars = ax.barh(c_labels, c_vals, color=c_cols, height=0.62)
    style_axis(ax, "x")
    ax.set_xlabel(ar("عدد الشكاوى في كل فئة"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, max(c_vals) * 1.22)
    for b, v in zip(bars, c_vals):
        pct = v / N * 100
        ax.text(v + 1.1, b.get_y() + b.get_height()/2, f"{v}  ({pct:.1f}%)", va="center", fontsize=10, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "01_category_distribution_8classes.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 02: Class Imbalance Diagnostic (Academic Proof for Macro F1!)
    # ==================================================================
    imbalance_ratio = round(cat_counts.iloc[0] / cat_counts.iloc[-1], 2)
    minority_mean = round(cat_counts.iloc[1:].mean(), 1)
    ideal_balanced = round(N / 8, 1)

    fig, ax = create_twin_slide(
        title_ar="تشخيص عدم توازن الفئات (Class Imbalance Analysis)",
        subtitle_ar="مقارنة حجم كل فئة مع التوزيع المثالي المتوازن (18.3 شكوى/فئة) لضبط استراتيجية التدريب والتقييم",
        phase_badge=phase_tag,
        hero_value=f"{imbalance_ratio} : 1",
        hero_label_ar="نسبة عدم التوازن (Imbalance Ratio)",
        hero_sub_ar=f"أكبر فئة (61) مقابل أصغر فئة (10)  •  متوسط الفئات السبع: {minority_mean}",
        insights_ar=[
            f"تبلغ نسبة عدم التوازن {imbalance_ratio} أضعاف بين أكبر فئة (61) وأصغر فئة (10)، بينما المتوسط المثالي هو {ideal_balanced} شكوى.",
            "الفئات السبع الأخرى متقاربة جداً فيما بينها (بين 10 و14 شكوى)، مما يعني أن عدم التوازن محصور في الفئة الأولى فقط.",
            "اعتماد مقياس Accuracy وحده سيكون مضلّلاً؛ لأن أي موديل يتوقع الفئة الأولى دائماً سيحصل على 41.8% دون أن يتعلم شيئاً!",
            "الحل العلمي: استخدام أوزان موازنة (class_weight='balanced') والاعتماد على Macro F1-Score كمقياس رسمي للمقارنة.",
        ],
        nlp_takeaway_ar="هذا التشخيص يُعد دليلاً أكاديمياً حاسماً أمام اللجنة لتبرير اختيار Macro F1 وStratified 5-Fold بدل التقسيم العشوائي.",
    )
    x_idx = np.arange(len(cat_counts))
    short_x = [ar(CAT_SHORT[c].replace(" ", "\n", 1)) for c in cat_counts.index]
    b_cols = [THEME["terracotta"]] + [THEME["emerald"]] * (len(cat_counts) - 1)
    bars = ax.bar(x_idx, cat_counts.values, color=b_cols, width=0.58)
    ax.axhline(ideal_balanced, color=THEME["sky"], linestyle="--", linewidth=2.0,
               label=ar(f"خط التوازن المثالي ({ideal_balanced} شكوى/فئة)"))
    ax.axhline(minority_mean, color=THEME["amber"], linestyle=":", linewidth=2.0,
               label=ar(f"متوسط الفئات السبع الأخرى ({minority_mean} شكوى)"))
    style_axis(ax, "y")
    ax.set_xticks(x_idx)
    ax.set_xticklabels(short_x, fontsize=8.3, fontweight="bold")
    ax.set_ylabel(ar("عدد الشكاوى"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_ylim(0, 72)
    ax.legend(fontsize=9.2, frameon=True, facecolor=THEME["side_bg"], edgecolor=THEME["border"], loc="upper right")
    for b, v in zip(bars, cat_counts.values):
        ax.text(b.get_x() + b.get_width()/2, v + 1.3, f"{v}", ha="center", fontsize=10, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "02_class_imbalance_diagnostic.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 03: All 20 Official GAM Districts Distribution
    # ==================================================================
    dist_counts = df["المنطقة_في_عمان"].value_counts()
    top5_sum = int(dist_counts.head(5).sum())
    top5_pct = round(top5_sum / N * 100, 1)

    fig, ax = create_twin_slide(
        title_ar="توزيع الشكاوى على مناطق أمانة عمّان الـ 20 الرسمية",
        subtitle_ar="رصد البؤر المكانية الأكثر تكراراً للبلاغات والشكاوى على مستوى كافة مناطق العاصمة",
        phase_badge=phase_tag,
        hero_value=f"{top5_pct}%",
        hero_label_ar="تركّز في أعلى 5 مناطق",
        hero_sub_ar=f"{top5_sum} شكوى في: مرج الحمام، زهران، العبدلي، المدينة، وادي السير",
        insights_ar=[
            "تصدّرت منطقتا (مرج الحمام) و(زهران) القائمة بـ 17 شكوى لكل منهما (11.6% لكل منطقة) نظراً لمرور طريق المطار والدواوير الحيوية فيهما.",
            "جاءت (العبدلي) و(المدينة/وسط البلد) بـ 14 شكوى لكل منهما، تليهما (وادي السير: 13) و(صويلح: 11) و(الجبيهة وتلاع العلي: 10).",
            f"أعلى 5 مناطق وحدها تستحوذ على {top5_pct}% من إجمالي شكاوى العاصمة، ما يحدد بوضوح أولويات التدخل الميداني للأمانة.",
            "ظهور كافة الـ 20 منطقة يثبت شمولية التغطية الجغرافية لشرق وغرب وشمال وجنوب عمّان.",
        ],
        nlp_takeaway_ar="معرفة توزيع المناطق الـ 20 تضمن بناء Spatial NER ومعجم جغرافي شامل لا يهمل المناطق الأقل عدداً مثل ماركا وبدر والنصر.",
        is_barh=True,
        ax_rect=[0.155, 0.125, 0.475, 0.685],
    )
    d_labels = [ar(d) for d in dist_counts.index][::-1]
    d_vals = dist_counts.values[::-1]
    d_cols = [THEME["emerald"] if v >= 13 else (THEME["sage"] if v >= 8 else (THEME["mint_bright"] if v >= 4 else THEME["stone"])) for v in d_vals]
    bars = ax.barh(d_labels, d_vals, color=d_cols, height=0.72)
    style_axis(ax, "x")
    ax.tick_params(axis="y", labelsize=9.0)
    ax.set_xlabel(ar("عدد الشكاوى المسجّلة في المنطقة"), fontsize=10.2, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, max(d_vals) * 1.22)
    for b, v in zip(bars, d_vals):
        ax.text(v + 0.35, b.get_y() + b.get_height()/2, f"{v}", va="center", fontsize=9.0, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "03_districts_20_distribution.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 04: Top 15 Most Frequent Meaningful Lemmas (Unigrams)
    # ==================================================================
    all_lemmas = [w for s in df["text_lemmas"].astype(str) for w in s.split() if len(w) >= 3 and not w.isdigit()]
    uni_counts = Counter(all_lemmas).most_common(15)

    fig, ax = create_twin_slide(
        title_ar="أكثر 15 كلمة دلالية تكراراً في نصوص الشكاوى (Unigrams)",
        subtitle_ar="تحليل التكرار المعجمي بعد إزالة الضوضاء الصحفية وتطبيق الـ Lemmatization العربي السليم",
        phase_badge=phase_tag,
        hero_value=f"{uni_counts[0][1]}",
        hero_label_ar=f"تكرار لأعلى كلمة: ({pretty_ar_word(uni_counts[0][0])})",
        hero_sub_ar=f"من إجمالي {len(all_lemmas):,} كلمة دلالية نظيفة عبر 146 شكوى",
        insights_ar=[
            f"تصدّرت الكلمات المحورية للنطاق الحضري: ({pretty_ar_word(uni_counts[0][0])}: {uni_counts[0][1]})، ({pretty_ar_word(uni_counts[1][0])}: {uni_counts[1][1]})، ({pretty_ar_word(uni_counts[2][0])}: {uni_counts[2][1]})، ({pretty_ar_word(uni_counts[3][0])}: {uni_counts[3][1]}).",
            "اختفت تماماً أسماء الصحف وكلمات الحشو (مثل سرايا، خبرني، حقوق محفوظة)، مما يثبت نجاح التنظيف بنسبة 100%.",
            "تكرار كلمات (أمانة، مواطن، شارع، طريق، مركبة، حادث، أزمة) يعكس التوازن بين البعد الهندسي والبعد المجتمعي.",
            "تكرار كلمة (عمّان) و(منطقة) يؤكد الهوية المكانية الصافية للبيانات داخل حدود العاصمة.",
        ],
        nlp_takeaway_ar="تكرار الكلمات العامة (مثل عمّان وسير) في معظم الشكاوى هو السبب الذي يجعلنا نستخدم TF-IDF ليُخفض وزن العام ويرفع وزن المميّز!",
        is_barh=True,
        ax_rect=[0.145, 0.135, 0.485, 0.665],
    )
    u_labels = [ar(pretty_ar_word(w)) for w, _ in uni_counts][::-1]
    u_vals = [c for _, c in uni_counts][::-1]
    u_cols = [THEME["emerald"] if i >= 10 else (THEME["sage"] if i >= 5 else THEME["mint_bright"]) for i in range(len(u_vals))]
    bars = ax.barh(u_labels, u_vals, color=u_cols, height=0.66)
    style_axis(ax, "x")
    ax.set_xlabel(ar("عدد مرات التكرار في قاعدة البيانات"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, max(u_vals) * 1.18)
    for b, v in zip(bars, u_vals):
        ax.text(v + 5, b.get_y() + b.get_height()/2, f"{v}", va="center", fontsize=9.8, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "04_top_unigrams_frequency.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 05: Top 15 Meaningful Bigrams (Two-Word Phrases)
    # ==================================================================
    bigram_counter = Counter()
    for s in df["text_lemmas"].astype(str):
        toks = [w for w in s.split() if len(w) >= 2 and not w.isdigit()]
        for i in range(len(toks) - 1):
            w1, w2 = pretty_ar_word(toks[i]), pretty_ar_word(toks[i + 1])
            if w1 != w2:
                bigram_counter[f"{w1} {w2}"] += 1
    bi_top = bigram_counter.most_common(15)

    fig, ax = create_twin_slide(
        title_ar="أكثر 15 عبارة ثنائية تكراراً في الشكاوى (Top Bigrams)",
        subtitle_ar="إثبات أهمية التقاط الكلمات المركّبة (مثل: إدارة السير، جسر مشاة، باص سريع، تصريف مطر) في فهم المعنى",
        phase_badge=phase_tag,
        hero_value=f"{bi_top[0][1]}",
        hero_label_ar=f"أعلى عبارة: ({bi_top[0][0]})",
        hero_sub_ar="العبارات الثنائية تكشف الفئة والجهة بدقة تفوق الكلمات المفردة",
        insights_ar=[
            f"تصدّرت عبارات الجهات والعمليات: ({bi_top[0][0]}: {bi_top[0][1]}) و({bi_top[1][0]}: {bi_top[1][1]}) و({bi_top[2][0]}: {bi_top[2][1]}).",
            "ظهرت عبارات شديدة التمييز لكل فئة مثل: (الباص السريع)، (جسر مشاة)، (طريق المطار)، (أزمة سير)، (مياه الأمطار)، و(إشارة ضوئية).",
            "الكلمة المفردة (جسر) قد تعني جسر سيارات أو مشاة، لكن الـ Bigram (جسر مشاة) يحدد الفئة فوراً بدقة عالية.",
            "هذه النتائج تمثل الدليل المباشر لتفعيل ngram_range=(1, 2) في مرحلة TF-IDF القادمة.",
        ],
        nlp_takeaway_ar="إضافة العبارات الثنائية (Bigrams) إلى TF-IDF ترفع قدرة المصنّف على التمييز بين الفئات المتقاربة مثل الطرق والمشاة والنقل.",
        is_barh=True,
        ax_rect=[0.185, 0.135, 0.445, 0.665],
    )
    b_labels = [ar(w) for w, _ in bi_top][::-1]
    b_vals = [c for _, c in bi_top][::-1]
    b_cols = [THEME["emerald"] if i >= 10 else (THEME["sky"] if i >= 5 else THEME["sage"]) for i in range(len(b_vals))]
    bars = ax.barh(b_labels, b_vals, color=b_cols, height=0.66)
    style_axis(ax, "x")
    ax.set_xlabel(ar("عدد مرات ظهور العبارة الثنائية"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, max(b_vals) * 1.18)
    for b, v in zip(bars, b_vals):
        ax.text(v + 2, b.get_y() + b.get_height()/2, f"{v}", va="center", fontsize=9.8, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "05_top_bigrams_phrases.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 06: Luxury Arabic WordCloud (Amman Urban Twin AI Colors!)
    # ==================================================================
    freq_dict = {ar(pretty_ar_word(w)): c for w, c in Counter(all_lemmas).most_common(90)}
    twin_wc_colors = [THEME["emerald"], THEME["emerald_dark"], THEME["sage"], THEME["sky"], THEME["amber"], THEME["terracotta"]]

    def twin_color_func(word, font_size, position, orientation, random_state=None, **kwargs):
        return twin_wc_colors[abs(hash(word)) % len(twin_wc_colors)]

    font_path = r"C:\Windows\Fonts\tahoma.ttf"
    wc = WordCloud(
        font_path=font_path,
        width=1400,
        height=850,
        background_color="#FFFFFF",
        max_words=85,
        prefer_horizontal=0.92,
        relative_scaling=0.45,
        random_state=42,
        color_func=twin_color_func,
    ).generate_from_frequencies(freq_dict)

    fig, ax = create_twin_slide(
        title_ar="سحابة الكلمات المفتاحية لشكاوى العاصمة عمّان (Arabic WordCloud)",
        subtitle_ar="تصوير بصري لأهم 85 مفردة حضرية تتكرر في شكاوى وبلاغات الطرق والخدمات داخل عمّان",
        phase_badge=phase_tag,
        hero_value="85",
        hero_label_ar="مصطلحاً محورياً بارزاً",
        hero_sub_ar="حجم الكلمة يعكس وزن تكرارها الفعلي في قاعدة البيانات",
        insights_ar=[
            "تبرز في قلب السحابة ثلاثية التوأم الحضري: (أمانة عمّان، إدارة السير، الشوارع والمركبات)، ما يعكس نقاء المجال 100%.",
            "تظهر بوضوح كافة أبعاد البنية التحتية: (الباص السريع، الجسور، الأنفاق، الإشارات، الحفر، الأمطار، الإنارة، المشاة).",
            "تبرز المحاور الحيوية الأكثر حساسية في عمّان مثل: (المطار، صويلح، الاستقلال، الجامعة، الثامن، السابع، وسط البلد).",
            "خلوّ السحابة تماماً من أي مفردات سياسية أو رياضية أو إعلانية يثبت جودة التنقية قبل النمذجة.",
        ],
        nlp_takeaway_ar="السحابة البصرية تمنح لجنة المناقشة إثباتاً فورياً أن قاعدة النصوص نظيفة ومركّزة 100% على مشاكل عمّان الحضرية.",
        ax_rect=[0.045, 0.100, 0.588, 0.715],
    )
    ax.imshow(wc, interpolation="bilinear")
    ax.axis("off")
    plt.savefig(os.path.join(fig_dir, "06_arabic_wordcloud.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 07: Responsible Municipal Authorities (7 Authorities)
    # ==================================================================
    auth_counts = df["الجهة_المعنية_بالمعالجة"].value_counts()
    gam_total = int(df["الجهة_المعنية_بالمعالجة"].str.contains("أمانة").sum())
    gam_pct = round(gam_total / N * 100, 1)

    fig, ax = create_twin_slide(
        title_ar="توزيع الشكاوى حسب الجهة والدائرة الرسمية المعنية بالمعالجة",
        subtitle_ar="خريطة المسؤولية المؤسسية (7 دوائر) لتوجيه أوامر العمل آلياً وتقييم دقة استخراج الجهات في الـ NLP",
        phase_badge=phase_tag,
        hero_value=f"{gam_pct}%",
        hero_label_ar="ضمن اختصاص أمانة عمّان والسير",
        hero_sub_ar=f"{gam_total} شكوى لأمانة عمّان وإدارة السير  •  و{N - gam_total} لوزارة الأشغال",
        insights_ar=[
            f"تستحوذ (إدارة السير المركزية) على النصيب الأكبر بـ {int(auth_counts.iloc[0])} سجلاً ({round(auth_counts.iloc[0]/N*100,1)}%) للتعامل مع الحوادث والأزمات.",
            f"تأتي (دائرة الإنشاءات: {int(auth_counts.iloc[1])}) و(دائرة عمليات المرور: {int(auth_counts.iloc[2])}) في صدارة دوائر أمانة عمّان الهندسية.",
            "تتوزع بقية الأعمال التخصصية على: تصريف الأمطار (12)، صيانة الطرق (11)، النقل العام (10)، ووزارة الأشغال للطرق النافذة (8).",
            "هذا العمود يمثّل مرجعاً ذهبياً (Ground Truth) لتقييم دقة محرك استخراج الجهة المسؤولة تلقائياً في المرحلة 5.",
        ],
        nlp_takeaway_ar="يمكن ربط تصنيف الشكوى مباشرة بالتوجيه التلقائي (Auto-Routing) للدائرة المختصة داخل أمانة عمّان الكبرى.",
        is_barh=True,
        ax_rect=[0.205, 0.155, 0.425, 0.635],
    )
    a_labels = [ar(AUTH_SHORT.get(a, a)) for a in auth_counts.index][::-1]
    a_vals = auth_counts.values[::-1]
    a_cols = [THEME["emerald"] if v >= 20 else (THEME["sage"] if v >= 12 else (THEME["sky"] if v >= 10 else THEME["amber"])) for v in a_vals]
    bars = ax.barh(a_labels, a_vals, color=a_cols, height=0.60)
    style_axis(ax, "x")
    ax.set_xlabel(ar("عدد الشكاوى ضمن اختصاص كل جهة"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, max(a_vals) * 1.24)
    for b, v in zip(bars, a_vals):
        pct = v / N * 100
        ax.text(v + 1.1, b.get_y() + b.get_height()/2, f"{v}  ({pct:.1f}%)", va="center", fontsize=10, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "07_responsible_authorities_7.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 08: Resolution Status Breakdown by Category (Stacked Horizontal Bar)
    # ==================================================================
    ct = pd.crosstab(df["تصنيف_الشكوى"], df["حالة_معالجة_الشكوى"])
    for col in ("لم يتم الحل", "غير معروف", "تم الحل"):
        if col not in ct.columns:
            ct[col] = 0
    ct = ct[["لم يتم الحل", "غير معروف", "تم الحل"]]
    ct["total"] = ct.sum(axis=1)
    ct = ct.sort_values("total", ascending=True)

    unres_n = int((df["حالة_معالجة_الشكوى"] == "لم يتم الحل").sum())
    unk_n = int((df["حالة_معالجة_الشكوى"] == "غير معروف").sum())
    res_n = int((df["حالة_معالجة_الشكوى"] == "تم الحل").sum())

    fig, ax = create_twin_slide(
        title_ar="حالة معالجة الشكاوى داخل كل فئة من الفئات الثمانية",
        subtitle_ar="تتبع الفجوة بين الإبلاغ والاستجابة الفعلية (لم يتم الحل، غير معروف، تم الحل) لكل قطاع خدمي",
        phase_badge=phase_tag,
        hero_value=f"{round(unres_n/N*100,1)}%",
        hero_label_ar="شكاوى موثّقة لم تُحل وقت النشر",
        hero_sub_ar=f"لم يتم الحل: {unres_n}  •  غير معروف: {unk_n}  •  تم الحل: {res_n}",
        insights_ar=[
            f"في فئات البنية التحتية المزمنة (الحفر، المشاة، الإشارات، الأرصفة، النقل) تغلب حالة (لم يتم الحل) لأنها تحتاج عطاءات ومشاريع.",
            f"في فئة (أزمات وازدحامات مرورية)، أغلب الحالات (غير معروف: {int(ct.loc['أزمات وازدحامات مرورية', 'غير معروف'])}) لأن الخبر يُنشر لحظة الحادث قبل انتهاء الأثر المروري.",
            f"بلغت الحالات المؤكد حلها داخل الخبر {res_n} حالة ({round(res_n/N*100,1)}%) معظمها استجابات سريعة لفتح طرق أو إزالة عوائق وإنارة.",
            "توثيق قيمة (غير معروف) بصدق يمنع التضليل العلمي ويعكس الحاجة لنظام متابعة مغلق الحلقة داخل التوأم الرقمي.",
        ],
        nlp_takeaway_ar="يكشف هذا التحليل لماذا تحتاج أمانة عمّان لمنصة تتبع لحظية تغلق الفجوة بين رصد الشكوى والتحقق من حلّها.",
        is_barh=True,
    )
    y_pos = np.arange(len(ct))
    y_labels = [ar(CAT_SHORT.get(c, c)) for c in ct.index]
    v_unres = ct["لم يتم الحل"].values
    v_unk = ct["غير معروف"].values
    v_res = ct["تم الحل"].values

    ax.barh(y_pos, v_unres, color=THEME["terracotta"], height=0.62, label=ar(f"لم يتم الحل ({unres_n})"))
    ax.barh(y_pos, v_unk, left=v_unres, color=THEME["stone"], height=0.62, label=ar(f"غير معروف ({unk_n})"))
    ax.barh(y_pos, v_res, left=v_unres + v_unk, color=THEME["emerald"], height=0.62, label=ar(f"تم الحل ({res_n})"))
    style_axis(ax, "x")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(y_labels)
    ax.set_xlabel(ar("عدد الشكاوى في كل فئة"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, ct["total"].max() * 1.15)
    ax.legend(fontsize=9.5, frameon=True, facecolor=THEME["side_bg"], edgecolor=THEME["border"], loc="lower right")
    for i, tot in enumerate(ct["total"].values):
        ax.text(tot + 0.9, i, f"{int(tot)}", va="center", fontsize=9.8, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "08_resolution_status_by_category.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 09: Yearly Chronological Timeline (2010–2026)
    # ==================================================================
    yearly = df.groupby("year").size()
    recent_25_26 = int(df[df["year"].isin([2025, 2026])].shape[0])
    recent_pct = round(recent_25_26 / N * 100, 1)

    fig, ax = create_twin_slide(
        title_ar="التطور الزمني لتوثيق شكاوى وحوادث عمّان (2010–2026)",
        subtitle_ar="تتبع التسلسل التاريخي للبيانات الموثقة وإبراز حداثة السجلات المجمّعة في العامين الأخيرين",
        phase_badge=phase_tag,
        hero_value=f"{recent_pct}%",
        hero_label_ar="سجلات حديثة (2025–2026)",
        hero_sub_ar=f"{recent_25_26} شكوى خلال 2025–2026  •  أعلى سنة: 2026 ({int(yearly.get(2026, 0))} شكوى)",
        insights_ar=[
            f"تمثل السنوات الحديثة (2025–2026) نسبة {recent_pct}% ({recent_25_26} شكوى)، مما يجعل النموذج مدرباً على واقع عمّان الحالي.",
            f"سجّل عام 2026 وحده {int(yearly.get(2026, 0))} شكوى، يليه عام 2025 بـ {int(yearly.get(2025, 0))} شكوى، مع توسّع التغطية الرقمية.",
            "السجلات التاريخية (2010–2024، عددها 52) توثق مشاكل بنيوية متكررة مثل غرق وسط البلد ومشاريع الباص السريع.",
            "الامتداد الزمني عبر 16 عاماً يتيح تتبع تكرار نفس المشكلة في نفس الموقع عبر السنوات (مثل نفق صويلح ووسط البلد).",
        ],
        nlp_takeaway_ar="حداثة 64.4% من البيانات تعني أن المصطلحات وأسماء المشاريع (الباص السريع، إشارة التطبيقية) مواكبة تماماً للواقع الحالي.",
    )
    ax.fill_between(yearly.index, yearly.values, color=THEME["mint_soft"], alpha=0.55)
    ax.plot(yearly.index, yearly.values, marker="o", color=THEME["emerald"], linewidth=2.6, markersize=7.5, markerfacecolor="#FFFFFF", markeredgewidth=2.2)
    style_axis(ax, "y")
    ax.set_xlabel(ar("سنة النشر"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_ylabel(ar("عدد الشكاوى الموثقة"), fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_xticks(yearly.index)
    ax.set_xticklabels([str(y) for y in yearly.index], rotation=35, fontsize=9.0)
    ax.set_ylim(0, max(yearly.values) * 1.18)
    for x, y in zip(yearly.index, yearly.values):
        dx = -0.35 if x == 2025 else 0.0
        ax.text(x + dx, y + 1.9, f"{y}", ha="center", fontsize=9.2, fontweight="bold", color=THEME["emerald_dark"])
    plt.savefig(os.path.join(fig_dir, "09_yearly_timeline_2010_2026.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 10: Seasonal × Category Heatmap (Proves Climate-Infrastructure Link!)
    # ==================================================================
    season_order = ["الشتاء", "الربيع", "الصيف", "الخريف"]
    sc = pd.crosstab(df["تصنيف_الشكوى"], df["season"]).reindex(columns=season_order, fill_value=0)
    sc = sc.loc[cat_counts.index]  # keep sorted by volume

    drain_row = sc.loc["تصريف مياه الأمطار وفيضان المناهيل"]
    drain_win_aut = int(drain_row["الشتاء"] + drain_row["الخريف"])
    drain_total = int(drain_row.sum())
    drain_pct = round(drain_win_aut / max(drain_total, 1) * 100, 1)

    fig, ax = create_twin_slide(
        title_ar="الخريطة الحرارية للموسمية مقابل فئات الشكاوى (Season × Category)",
        subtitle_ar="اكتشاف الأنماط الموسمية للمشاكل الحضرية (الشتاء والفيضانات مقابل الصيف والخريف والأزمات المرورية)",
        phase_badge=phase_tag,
        hero_value=f"{drain_pct}%",
        hero_label_ar="من فيضانات المناهيل بالشتاء والخريف",
        hero_sub_ar=f"{drain_win_aut} من أصل {drain_total} شكوى تصريف أمطار وقعت في موسمي الأمطار",
        insights_ar=[
            f"تتركّز شكاوى (تصريف الأمطار والمناهيل) بنسبة {drain_pct}% ({drain_win_aut}/{drain_total}) في فصلي الشتاء والخريف (و0 شكاوى في الصيف، وحالة واحدة بالربيع).",
            f"يُسجّل فصل الخريف أعلى حجم إجمالي ({int(sc['الخريف'].sum())} شكوى) تزامناً مع عودة المدارس والجامعات وبداية أولى الشتوات.",
            f"في الصيف ({int(sc['الصيف'].sum())} شكوى) تتصدّر الأزمات المرورية وأعمال الصيانة، مع ذروة الحرارة الحضرية بعمّان.",
            "هذا النمط الموسمي الصارخ يثبت اتساق التواريخ الحقيقية مع الفيزياء المناخية لمدينة عمّان.",
        ],
        nlp_takeaway_ar="دمج المتغير الموسمي (Season) مع موديول الحرارة يمكّن التوأم الرقمي من الإنذار المبكر قبل ذروة كل فصل.",
        is_barh=True,
        ax_rect=[0.195, 0.165, 0.435, 0.625],
    )
    mat = sc.values
    im = ax.imshow(mat, cmap="YlGn", aspect="auto")
    ax.set_xticks(np.arange(len(season_order)))
    ax.set_xticklabels([ar(s) for s in season_order], fontsize=10.5, fontweight="bold", color=THEME["ink"])
    ax.set_yticks(np.arange(len(sc.index)))
    ax.set_yticklabels([ar(CAT_SHORT.get(c, c)) for c in sc.index], fontsize=9.5, fontweight="bold", color=THEME["ink"])
    for sp in ax.spines.values():
        sp.set_color(THEME["border"])
    for r in range(mat.shape[0]):
        for c in range(mat.shape[1]):
            val = int(mat[r, c])
            txt_col = "#FFFFFF" if val >= mat.max() * 0.55 else THEME["ink"]
            ax.text(c, r, str(val), ha="center", va="center", fontsize=11, fontweight="bold", color=txt_col)
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cbar.set_label(ar("عدد الشكاوى"), fontsize=9.5, color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "10_seasonal_category_heatmap.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # ==================================================================
    # 11: Amman Spatial Complaints Hotspots Map Over Urban Grid
    # ==================================================================
    heat = pd.read_csv(heat_csv, usecols=["longitude", "latitude", "lst_c"])
    heat_sample = heat.iloc[::4]  # fast crisp urban silhouette

    fig, ax = create_twin_slide(
        title_ar="الخريطة المكانية لبؤر الشكاوى فوق النسيج الحضري لعمّان",
        subtitle_ar="إسقاط جغرافي حقيقي للـ 146 شكوى فوق حدود شبكة عمّان الحضرية لإبراز الممرات والبؤر الساخنة",
        phase_badge=phase_tag,
        hero_value="146",
        hero_label_ar="نقطة مكانية موثّقة على خريطة عمّان",
        hero_sub_ar="تركّز كثيف على محاور: طريق المطار، زهران، العبدلي، وصويلح",
        insights_ar=[
            "يُظهر الإسقاط الجغرافي تركزاً كثيفاً على شكل محور يمتد من صويلح والجامعة شمالاً عبر العبدلي والمدينة حتى طريق المطار جنوباً.",
            "أكبر العناقيد المكانية تتشكل حول الدواوير (السابع والثامن والرابع)، ونفق صويلح، وشارع الاستقلال، ووسط البلد.",
            "النقاط الطرفية (سحاب شرقاً، ناعور وعدسية غرباً، شفا بدران وأبو نصير شمالاً) توثّق تحديات المداخل الشريانية للعاصمة.",
            "الجمع بين طبقة عمّان الحضرية (بالخلفية) ونقاط الشكاوى يمهّد مباشرة للخريطة التفاعلية في الداشبورد.",
        ],
        nlp_takeaway_ar="توزيع النقاط المكانية يبرر استخدام القيد المكاني (Spatial Filter) مع Cosine Similarity للتركيز على حيّ السؤال فقط.",
        ax_rect=[0.080, 0.145, 0.545, 0.655],
    )
    # Soft urban footprint of Amman (from 41,524 heat grid cells)
    ax.scatter(heat_sample["longitude"], heat_sample["latitude"], s=2.2, c="#DCECE0", alpha=0.65, edgecolors="none", zorder=1)

    # Group complaints by coordinates to size bubbles by density
    grouped_pts = df.groupby(["longitude", "latitude", "المنطقة_في_عمان"]).agg(
        count=("رقم_الشكوى", "count"),
        top_cat=("تصنيف_الشكوى", lambda s: s.mode().iloc[0]),
    ).reset_index()

    # Color by top 3 macro groups for clean legibility
    def macro_group(cat):
        if "أزمات" in cat or "إشارات" in cat:
            return "مرور وأزمات وإشارات"
        elif "أمطار" in cat or "حفر" in cat or "أعمال" in cat:
            return "طرق وحفر وتصريف أمطار"
        else:
            return "مشاة وإنارة ونقل عام"

    grouped_pts["group"] = grouped_pts["top_cat"].apply(macro_group)
    grp_colors = {
        "مرور وأزمات وإشارات":   THEME["terracotta"],
        "طرق وحفر وتصريف أمطار": THEME["emerald"],
        "مشاة وإنارة ونقل عام":  THEME["sky"],
    }
    for grp, col in grp_colors.items():
        sub = grouped_pts[grouped_pts["group"] == grp]
        ax.scatter(
            sub["longitude"], sub["latitude"],
            s=45 + sub["count"] * 38,
            c=col, alpha=0.82, edgecolors="#FFFFFF", linewidth=1.2,
            label=ar(grp), zorder=3,
        )

    # Annotate top 6 hotspot hubs cleanly
    callouts = [
        ("صويلح (11)",      35.8381, 32.0250, (-28, 12)),
        ("العبدلي (14)",    35.9108, 31.9648, (12, 16)),
        ("المدينة (14)",    35.9334, 31.9516, (14, -10)),
        ("زهران (17)",      35.9041, 31.9543, (-48, -18)),
        ("وادي السير (13)", 35.8299, 31.9546, (-52, 8)),
        ("مرج الحمام (17)", 35.8518, 31.9016, (-45, -18)),
    ]
    for lbl, lon, lat, (dx, dy) in callouts:
        ax.annotate(
            ar(lbl), xy=(lon, lat), xytext=(dx, dy), textcoords="offset points",
            fontsize=8.8, fontweight="bold", color=THEME["ink"],
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#FFFFFF", edgecolor=THEME["emerald"], alpha=0.92, lw=0.9),
            arrowprops=dict(arrowstyle="-", color=THEME["emerald"], lw=0.9),
            zorder=5,
        )

    style_axis(ax, "both")
    ax.set_xlabel(ar("خط الطول (Longitude)"), fontsize=10, fontweight="bold", color=THEME["ink"])
    ax.set_ylabel(ar("خط العرض (Latitude)"), fontsize=10, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(35.745, 36.055)
    ax.set_ylim(31.815, 32.085)
    ax.legend(fontsize=9.2, frameon=True, facecolor="#FFFFFF", edgecolor=THEME["border"], loc="upper right", markerscale=0.75)
    plt.savefig(os.path.join(fig_dir, "11_amman_spatial_hotspots_map.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()

    # Save JSON summary report
    eda_report = {
        "phase": "Phase 3 — Exploratory Data Analysis (EDA)",
        "total_records": N,
        "category_counts": {k: int(v) for k, v in cat_counts.items()},
        "imbalance_ratio": imbalance_ratio,
        "minority_classes_mean": minority_mean,
        "district_counts": {k: int(v) for k, v in dist_counts.items()},
        "top5_districts_share_pct": top5_pct,
        "top15_unigrams": [(pretty_ar_word(w), int(c)) for w, c in uni_counts],
        "top15_bigrams": [(w, int(c)) for w, c in bi_top],
        "authority_counts": {k: int(v) for k, v in auth_counts.items()},
        "gam_share_pct": gam_pct,
        "status_counts": {"لم يتم الحل": unres_n, "غير معروف": unk_n, "تم الحل": res_n},
        "yearly_counts": {str(k): int(v) for k, v in yearly.items()},
        "recent_2025_2026_pct": recent_pct,
        "seasonal_totals": {s: int(sc[s].sum()) for s in season_order},
        "drainage_winter_autumn_pct": drain_pct,
        "figures_generated": 11,
    }
    with open(report_json, "w", encoding="utf-8") as f:
        json.dump(eda_report, f, ensure_ascii=False, indent=2)

    print("PHASE 3 EDA COMPLETED! Generated 11 standalone luxury figures in:", fig_dir)


if __name__ == "__main__":
    run_phase3_eda()
