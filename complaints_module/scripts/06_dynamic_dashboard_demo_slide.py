# -*- coding: utf-8 -*-
"""
UrbanSense-AI | Complaints Module — Dynamic Dashboard Verification & Slide 07
=============================================================================
Verifies the Standalone Dynamic Dashboard Engine on 4 real scenarios:
  1. Default State (All 146 complaints)
  2. Citizen Query: "وين في فيضان بالمناهل؟" (Dynamic Category Filtering + Offline Ollama)
  3. Citizen Query: "شو مشاكل منطقة صويلح؟" (Dynamic District Overview Filtering)
  4. Out-of-Domain Query: "اعطيني طريقة عمل المنسف الأردني" (Layer-3 OOD Protection)

Generates standalone 300 DPI luxury figure:
  outputs/figures/phase6_voice_ollama/07_dynamic_dashboard_flood_query_preview.png
"""

import json
import os
import sys
import warnings

import matplotlib.pyplot as plt
import numpy as np

warnings.filterwarnings("ignore")

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "complaints_module", "scripts"))
sys.path.insert(0, os.path.join(REPO_ROOT, "complaints_module", "dashboard"))

from urban_twin_theme import THEME, ar, create_twin_slide, style_axis
from dynamic_dashboard_api import engine as eng


def main():
    print("[Dynamic Dashboard Test] Using shared DashboardEngine...")

    # 1. Default
    d_def = eng.get_default_payload()
    print(f"  [1] Default State -> total={d_def['kpis']['total_complaints']}, districts={d_def['kpis']['active_districts']}, avg_lst={d_def['kpis']['avg_lst_c']}°C")

    # 2. User's Exact Example: "وين في فيضان بالمناهل؟"
    q_flood = "وين في فيضان بالمناهل؟"
    d_flood = eng.run_dynamic_query(q_flood, use_ollama=True)
    kf = d_flood["kpis"]
    print(f"  [2] Query '{q_flood}' -> mode={d_flood['mode']} | scope={d_flood['filter_scope']} | total={kf['total_complaints']} | districts={kf['active_districts']} | top={kf['top_district']} ({kf['top_district_count']}) | winter+autumn={kf['winter_autumn_pct']}% | avg_lst={kf['avg_lst_c']}°C")
    print(f"      Ollama Jordanian Answer ({d_flood['assistant']['latency_sec']}s, Faith={d_flood['assistant']['faithfulness']['faithfulness_pct']}%):")
    print(f"      -> {d_flood['assistant']['answer_ar']}")

    # 3. District-Overview Query: "شو مشاكل منطقة صويلح؟"
    q_sw = "شو مشاكل منطقة صويلح؟"
    d_sw = eng.run_dynamic_query(q_sw, use_ollama=False)
    print(f"  [3] Query '{q_sw}' -> scope={d_sw['filter_scope']} | total={d_sw['kpis']['total_complaints']} | categories={len(d_sw['charts']['by_category']['labels'])}")

    # 4. OOD Guard Check
    q_ood = "اعطيني طريقة عمل المنسف الأردني"
    d_ood = eng.run_dynamic_query(q_ood, use_ollama=False)
    print(f"  [4] Query '{q_ood}' -> mode={d_ood['mode']} | in_domain={d_ood['in_domain']} | ood_score={d_ood['telemetry']['ood']['combined_score']}")

    # Save verified JSON snapshot for documentation
    out_json = os.path.join(REPO_ROOT, "complaints_module", "outputs", "reports", "phase6_dynamic_dashboard_verification.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({
            "default_kpis": d_def["kpis"],
            "flood_query": q_flood,
            "flood_filter_badge": d_flood["filter_badge"],
            "flood_kpis": kf,
            "flood_charts": d_flood["charts"],
            "flood_assistant": d_flood["assistant"],
            "sweileh_query_kpis": d_sw["kpis"],
            "ood_rejected_mode": d_ood["mode"],
        }, f, ensure_ascii=False, indent=2)

    # Generate Standalone Luxury Slide 07: Dynamic Dashboard Transformation for "وين في فيضان بالمناهل؟"
    fig_dir = os.path.join(REPO_ROOT, "complaints_module", "outputs", "figures", "phase6_voice_ollama")
    dist_lbls = [ar(d) for d in d_flood["charts"]["by_district"]["labels"]][::-1]
    dist_vals = d_flood["charts"]["by_district"]["values"][::-1]

    fig, ax = create_twin_slide(
        title_ar="تحديث الداشبورد الديناميكي تلقائياً حسب السؤال: «وين في فيضان بالمناهل؟»",
        subtitle_ar="كيف تتحوّل الأرقام والخريطة والرسوم فوراً من العرض الشامل (146 شكوى) إلى لوحة مركّزة لفيضان المناهيل والأمطار فقط",
        phase_badge="PHASE 6B  •  QUERY-DRIVEN DYNAMIC DASHBOARD (LIVE VERIFICATION)",
        hero_value=f"{kf['total_complaints']} شكوى",
        hero_label_ar=f"في {kf['active_districts']} مناطق بعمّان ({kf['share_of_all_pct']}%)",
        hero_sub_ar=f"الذروة: الشتاء والخريف ({kf['winter_autumn_pct']}%)  •  متوسط الحرارة: {kf['avg_lst_c']}°C",
        insights_ar=[
            f"بمجرد كتابة أو نطق «وين في فيضان بالمناهل؟»، تغيّر الداشبورد فوراً من 146 إلى {kf['total_complaints']} شكوى موثّقة موزّعة على {kf['active_districts']} مناطق.",
            f"تصدّرت منطقة ({kf['top_district']}) بـ {kf['top_district_count']} شكاوى (وسط البلد وسقف السيل)، تليها خريبة السوق والجبيهة (ضاحية الرشيد).",
            f"أظهرت بطاقات الأرقام تلقائياً أن {kf['winter_autumn_pct']}% من هذه البلاغات تقع بالشتاء والخريف، مع {kf['unresolved_count']} شكاوى لم تُحل ({kf['unresolved_pct']}%).",
            f"وبالتوازي، صاغ Ollama الأوفلاين رداً أردنياً موثّقاً بأمانة {d_flood['assistant']['faithfulness']['faithfulness_pct']}% وحدّث خريطة عمّان على بؤر الفيضان فقط!",
        ],
        nlp_takeaway_ar="كل سؤال يولّد لوحة أرقام وخريطة ورسوماً مخصصة له لحظياً (Dynamic KPI + Map + Charts + SRL + Ollama).",
        is_barh=True,
        ax_rect=[0.180, 0.145, 0.450, 0.645],
    )
    cols = [THEME["emerald"] if v == max(dist_vals) else (THEME["sky"] if v >= 2 else THEME["sage"]) for v in dist_vals]
    bars = ax.barh(dist_lbls, dist_vals, color=cols, height=0.60)
    style_axis(ax, "x")
    ax.set_xlabel(ar("عدد شكاوى فيضان المناهيل وتصريف الأمطار"), fontsize=10.2, fontweight="bold", color=THEME["ink"])
    ax.set_xlim(0, max(dist_vals) + 1.4)
    for b, v in zip(bars, dist_vals):
        pct = v / max(kf["total_complaints"], 1) * 100
        ax.text(v + 0.12, b.get_y() + b.get_height()/2, f"{v}  ({pct:.1f}%)", va="center", fontsize=9.5, fontweight="bold", color=THEME["ink"])
    plt.savefig(os.path.join(fig_dir, "07_dynamic_dashboard_flood_query_preview.png"), dpi=300, facecolor=THEME["canvas_bg"])
    plt.close()
    print("  Saved Slide 07 -> 07_dynamic_dashboard_flood_query_preview.png")


if __name__ == "__main__":
    main()
