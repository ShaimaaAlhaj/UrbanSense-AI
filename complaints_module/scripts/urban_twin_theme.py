# -*- coding: utf-8 -*-


import re
import textwrap
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import arabic_reshaper
from bidi.algorithm import get_display

# Configure crisp Arabic-friendly typography
plt.rcParams["font.family"] = "Tahoma"
plt.rcParams["axes.unicode_minus"] = False

# Exact Amman Urban Twin AI Web Theme Tokens
THEME = {
    "canvas_bg":     "#EFF8EB",   # --bg-mint-right (main web background)
    "canvas_mint":   "#E2F4DC",   # --bg-mint-left (soft mint highlight)
    "card_bg":       "#FFFFFF",   # pure white chart card
    "side_bg":       "#F6FAF4",   # --road-sub (frosted botanical sidebar card)
    "border":        "#D4E4D6",   # subtle sage card border
    "border_strong": "#9DB3A5",   # axis & strong dividers
    "emerald":       "#1E6B5C",   # primary web CTA / brand green
    "emerald_dark":  "#144D42",   # deep forest accent
    "sage":          "#58A783",   # secondary fresh botanical green
    "mint_bright":   "#68C3A3",   # bright mint highlight
    "mint_soft":     "#B8E6C8",   # pale mint fill
    "ink":           "#192218",   # --text-dark (primary dark charcoal-green)
    "ink_soft":      "#4D5C50",   # --ud-soft (muted sage text)
    "sky":           "#257DE0",   # --ud-1 (dashboard analytical blue)
    "amber_bg":      "#FFF6E3",   # .ud-note warm sand background
    "amber_ink":     "#5B3D08",   # .ud-note warm dark text
    "amber":         "#D97706",   # warm highlight / heat accent
    "terracotta":    "#C85A32",   # critical / high-heat accent
    "stone":         "#8B978F",   # --ud-ref2 neutral comparison tone
}

# Cohesive chart series palette harmonized with Amman Urban Twin AI
CHART_COLORS = [
    "#1E6B5C",  # Primary Forest Emerald
    "#58A783",  # Botanical Sage
    "#257DE0",  # Dashboard Sky Blue
    "#D97706",  # Warm Sand Amber
    "#C85A32",  # Amman Terracotta
    "#3B8272",  # Deep Teal
    "#7B8B75",  # Olive Road Tone
    "#68C3A3",  # Fresh Mint
]


def ar(text: str) -> str:
    """Reshape and bidi-reorder a single Arabic line for crisp matplotlib rendering."""
    s = str(text)
    if not re.search(r"[\u0600-\u06FF]", s):
        return s
    return get_display(arabic_reshaper.reshape(s))


def ar_wrap(text: str, width: int = 38) -> list[str]:
    """Wrap Arabic text into clean logical lines, then reshape each line individually."""
    raw_lines = textwrap.wrap(str(text), width=width, break_long_words=False, break_on_hyphens=False)
    return [ar(line) for line in raw_lines]


def create_twin_slide(
    title_ar: str,
    subtitle_ar: str,
    phase_badge: str,
    hero_value: str,
    hero_label_ar: str,
    hero_sub_ar: str,
    insights_ar: list[str],
    nlp_takeaway_ar: str,
    footer_source_ar: str = "المصدر: البيانات الرسمية المعتمدة لشكاوى أمانة عمّان (146 سجل موثق، 2010–2026)",
    figsize=(15.6, 8.4),
    is_barh: bool = False,
    ax_rect=None,
):
    """
    Create a unified Amman Urban Twin AI 16:9 presentation slide with:
      - Brand header bar
      - Main left chart axes (`ax`) sitting cleanly inside a white rounded card
      - Right insights & evidence sidebar card (`hero KPI` + `bullets` + `NLP takeaway`)
      - Clean footer attribution

    Returns: (fig, ax)
    """
    fig = plt.figure(figsize=figsize, dpi=300, facecolor=THEME["canvas_bg"])

    # Full-canvas overlay axis for crisp geometric rounded cards & branding (zorder behind chart)
    bg_ax = fig.add_axes([0, 0, 1, 1], zorder=0)
    bg_ax.set_xlim(0, 1)
    bg_ax.set_ylim(0, 1)
    bg_ax.axis("off")

    # 1. Top Emerald Accent Stripe
    bg_ax.add_patch(
        FancyBboxPatch((0.0, 0.986), 1.0, 0.014, boxstyle="square,pad=0",
                       facecolor=THEME["emerald"], edgecolor="none")
    )

    # 2. Brand Pill Badge (Top-Left)
    bg_ax.add_patch(
        FancyBboxPatch((0.025, 0.912), 0.255, 0.046,
                       boxstyle="round,pad=0.004,rounding_size=0.016",
                       facecolor=THEME["emerald"], edgecolor="none")
    )
    bg_ax.text(
        0.1525, 0.935, "AMMAN URBAN TWIN AI  •  UrbanSense",
        ha="center", va="center", fontsize=8.8, fontweight="bold", color="#FFFFFF"
    )

    # Phase subtle tag below brand badge
    bg_ax.text(
        0.028, 0.888, phase_badge,
        ha="left", va="center", fontsize=8.5, fontweight="bold", color=THEME["sage"]
    )

    # 3. Main Title & Subtitle (Top-Right, RTL Arabic)
    bg_ax.text(
        0.972, 0.942, ar(title_ar),
        ha="right", va="center", fontsize=16.5, fontweight="bold", color=THEME["ink"]
    )
    bg_ax.text(
        0.972, 0.893, ar(subtitle_ar),
        ha="right", va="center", fontsize=10.3, color=THEME["ink_soft"]
    )

    # Thin subtle divider below header
    bg_ax.plot([0.025, 0.975], [0.865, 0.865], color=THEME["border"], linewidth=1.2)

    # 4. Left / Main Chart Card (Pure White Rounded Card)
    # x: 0.025 -> 0.655 (width 0.630), y: 0.068 -> 0.842 (height 0.774)
    bg_ax.add_patch(
        FancyBboxPatch((0.028, 0.064), 0.628, 0.776,
                       boxstyle="round,pad=0.006,rounding_size=0.022",
                       facecolor="#D9E7DC", edgecolor="none", alpha=0.55)  # soft drop shadow
    )
    bg_ax.add_patch(
        FancyBboxPatch((0.025, 0.070), 0.628, 0.774,
                       boxstyle="round,pad=0.006,rounding_size=0.022",
                       facecolor=THEME["card_bg"], edgecolor=THEME["border"], linewidth=1.4)
    )

    # 5. Right / Insights & Evidence Card (Botanical Frosted Card)
    # x: 0.675 -> 0.975 (width 0.300), y: 0.070 -> 0.844 (height 0.774)
    bg_ax.add_patch(
        FancyBboxPatch((0.678, 0.064), 0.298, 0.776,
                       boxstyle="round,pad=0.006,rounding_size=0.022",
                       facecolor="#D9E7DC", edgecolor="none", alpha=0.55)
    )
    bg_ax.add_patch(
        FancyBboxPatch((0.675, 0.070), 0.298, 0.774,
                       boxstyle="round,pad=0.006,rounding_size=0.022",
                       facecolor=THEME["side_bg"], edgecolor=THEME["border"], linewidth=1.4)
    )

    # Hero KPI Box inside top of Insights Card (sleek compact height for generous bullet room)
    bg_ax.add_patch(
        FancyBboxPatch((0.690, 0.700), 0.268, 0.128,
                       boxstyle="round,pad=0.005,rounding_size=0.018",
                       facecolor=THEME["canvas_mint"], edgecolor=THEME["sage"], linewidth=1.3)
    )
    bg_ax.text(
        0.824, 0.788, ar(hero_value),
        ha="center", va="center", fontsize=22, fontweight="bold", color=THEME["emerald"]
    )
    bg_ax.text(
        0.824, 0.742, ar(hero_label_ar),
        ha="center", va="center", fontsize=10.2, fontweight="bold", color=THEME["ink"]
    )
    bg_ax.text(
        0.824, 0.713, ar(hero_sub_ar),
        ha="center", va="center", fontsize=8.3, color=THEME["ink_soft"]
    )

    # Insights Section Title Pill
    bg_ax.add_patch(
        FancyBboxPatch((0.768, 0.646), 0.190, 0.034,
                       boxstyle="round,pad=0.003,rounding_size=0.012",
                       facecolor=THEME["emerald"], edgecolor="none")
    )
    bg_ax.text(
        0.863, 0.663, ar("الاستنتاجات والدلائل الرقمية"),
        ha="center", va="center", fontsize=9.6, fontweight="bold", color="#FFFFFF"
    )

    # Render Insights Bullets with adaptive spacing so they NEVER touch the bottom Takeaway box
    wrapped_bullets = [ar_wrap(b, width=44) for b in insights_ar]
    total_lines = sum(len(wb) for wb in wrapped_bullets)
    avail_h = 0.625 - 0.235  # safe vertical zone above amber takeaway box
    n_gaps = max(len(wrapped_bullets) - 1, 1)
    line_step = min(0.0275, (avail_h - n_gaps * 0.014) / max(total_lines, 1))
    gap_step = 0.014

    y_cursor = 0.625
    for idx, wrapped in enumerate(wrapped_bullets):
        bg_ax.plot(0.952, y_cursor - 0.009, marker="o", markersize=5.5, color=THEME["emerald"])
        for line in wrapped:
            bg_ax.text(
                0.940, y_cursor, line,
                ha="right", va="top", fontsize=9.0, color=THEME["ink"]
            )
            y_cursor -= line_step
        if idx < len(wrapped_bullets) - 1:
            y_cursor -= gap_step * 0.5
            bg_ax.plot([0.695, 0.952], [y_cursor, y_cursor],
                       color=THEME["border"], linewidth=0.8, linestyle="--")
            y_cursor -= gap_step * 0.5

    # Warm Sand "NLP Takeaway" Box at bottom of Insights Card
    bg_ax.add_patch(
        FancyBboxPatch((0.690, 0.086), 0.268, 0.130,
                       boxstyle="round,pad=0.005,rounding_size=0.016",
                       facecolor=THEME["amber_bg"], edgecolor=THEME["amber"], linewidth=1.2)
    )
    bg_ax.text(
        0.946, 0.204, ar("الأهمية في مشروع الـ NLP:"),
        ha="right", va="top", fontsize=9.4, fontweight="bold", color=THEME["amber_ink"]
    )
    y_t = 0.172
    for line in ar_wrap(nlp_takeaway_ar, width=44):
        bg_ax.text(0.946, y_t, line, ha="right", va="top", fontsize=8.5, color=THEME["amber_ink"])
        y_t -= 0.025

    # 6. Footer Bar
    bg_ax.text(
        0.972, 0.028, ar(footer_source_ar),
        ha="right", va="center", fontsize=8.5, color=THEME["ink_soft"]
    )
    bg_ax.text(
        0.028, 0.028, "UrbanSense-AI  |  Amman Urban Digital Twin  •  300 DPI Analytical Visual",
        ha="left", va="center", fontsize=8.3, color=THEME["stone"]
    )

    # Create Main Chart Axes cleanly inside the Left White Card (extra left padding for Arabic barh labels!)
    if ax_rect is not None:
        rect = ax_rect
    elif is_barh:
        rect = [0.195, 0.155, 0.435, 0.635]
    else:
        rect = [0.095, 0.155, 0.525, 0.635]
    ax = fig.add_axes(rect, zorder=2)
    ax.set_facecolor(THEME["card_bg"])
    return fig, ax


def style_axis(ax, grid_axis="x"):
    """Apply clean, minimal Amman Urban Twin AI axis styling."""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(THEME["border_strong"])
    ax.spines["bottom"].set_color(THEME["border_strong"])
    ax.tick_params(colors=THEME["ink"], labelsize=9.8)
    if grid_axis in ("x", "y", "both"):
        ax.grid(axis=grid_axis, linestyle="--", linewidth=0.8, color=THEME["border"], alpha=0.85)
        ax.set_axisbelow(True)
