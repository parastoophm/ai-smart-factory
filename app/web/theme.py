"""Dark-navy industrial styling, KPI cards, and Matplotlib helpers for Streamlit."""

import html
from typing import Tuple

from matplotlib.figure import Figure
import streamlit as st


BG_APP = "#0B1120"
BG_SIDEBAR = "#0F172A"
BG_CARD = "#1E293B"
BORDER_SUBTLE = "#334155"

TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"

ACCENT_BLUE = "#3B82F6"
ACCENT_CYAN = "#0EA5E9"

STATUS_GREEN = "#10B981"
STATUS_AMBER = "#F59E0B"
STATUS_RED = "#EF4444"
STATUS_SLATE = "#64748B"


def inject_industrial_css() -> None:
    """Inject custom dark-navy industrial styling across the Streamlit app."""
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {BG_APP};
            color: {TEXT_PRIMARY};
        }}
        section[data-testid="stSidebar"] {{
            background-color: {BG_SIDEBAR};
            border-right: 1px solid {BORDER_SUBTLE};
        }}
        .factory-topbar {{
            background-color: {BG_SIDEBAR};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 10px;
            padding: 12px 16px;
            margin-bottom: 14px;
        }}
        .kpi-card {{
            background-color: {BG_CARD};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 10px;
            padding: 12px 14px;
            margin-bottom: 10px;
        }}
        .kpi-accent {{
            height: 3px;
            border-radius: 2px;
            margin-bottom: 8px;
        }}
        .kpi-title {{
            font-size: 12px;
            color: {TEXT_SECONDARY};
            margin-bottom: 4px;
        }}
        .kpi-value {{
            font-size: 22px;
            font-weight: 700;
            color: {TEXT_PRIMARY};
            line-height: 1.2;
        }}
        .status-pill {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 12px;
            font-weight: 600;
            color: #FFFFFF;
        }}
        .alert-box {{
            border-radius: 8px;
            padding: 10px 14px;
            margin-bottom: 12px;
            font-size: 14px;
            font-weight: 500;
            background-color: {BG_CARD};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(title: str, value: str, accent_color: str = ACCENT_BLUE) -> None:
    """Render a styled dark-navy KPI card."""
    safe_title = html.escape(title)
    safe_value = html.escape(value)
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-accent" style="background-color: {accent_color};"></div>
            <div class="kpi-title">{safe_title}</div>
            <div class="kpi-value">{safe_value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_status_color(status_text: str) -> str:
    """Map Turkish operational statuses to semantic industrial colors."""
    mapping = {
        "Çalışıyor": STATUS_GREEN,
        "Yeterli": STATUS_GREEN,
        "Çözüldü": STATUS_GREEN,
        "Tamamlandı": STATUS_GREEN,
        "Bakımda": STATUS_AMBER,
        "Kritik": STATUS_AMBER,
        "Beklemede": STATUS_SLATE,
        "Arızalı": STATUS_RED,
        "Tükendi": STATUS_RED,
        "Aktif": STATUS_RED,
    }
    return mapping.get(status_text, ACCENT_BLUE)


def render_status_pill(status_text: str) -> str:
    """Return HTML badge for a Turkish status value."""
    color = get_status_color(status_text)
    safe_text = html.escape(status_text)
    return f'<span class="status-pill" style="background-color: {color};">{safe_text}</span>'


def create_styled_figure(figsize: Tuple[float, float] = (5.4, 3.0)) -> tuple[Figure, object]:
    """Create a headless Matplotlib Figure and dark-navy Axes."""
    fig = Figure(figsize=figsize, dpi=110, facecolor=BG_CARD)
    ax = fig.add_subplot(111)
    return fig, ax


def style_axes(ax: object, title: str, ylabel: str = "") -> None:
    """Apply dark-navy styling to a Matplotlib Axes."""
    ax.set_facecolor(BG_CARD)  # type: ignore[attr-defined]
    ax.set_title(title, color=TEXT_PRIMARY, fontsize=11, fontweight="bold", pad=10)  # type: ignore[attr-defined]
    if ylabel:
        ax.set_ylabel(ylabel, color=TEXT_SECONDARY, fontsize=9)  # type: ignore[attr-defined]
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)  # type: ignore[attr-defined]
    ax.grid(axis="y", color=BORDER_SUBTLE, linestyle="--", linewidth=0.6, alpha=0.7)  # type: ignore[attr-defined]
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)  # type: ignore[attr-defined]
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color(BORDER_SUBTLE)  # type: ignore[attr-defined]
