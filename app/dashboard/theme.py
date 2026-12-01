"""Visual theme constants and styling helpers for the Turkish industrial UI."""

from typing import Tuple


# Dark Navy & Industrial Slate Palette
BG_APP = "#0B1120"
BG_SIDEBAR = "#0F172A"
BG_CARD = "#1E293B"
BG_CARD_ALT = "#263349"
BORDER_SUBTLE = "#334155"

TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"

ACCENT_BLUE = "#3B82F6"
ACCENT_BLUE_HOVER = "#2563EB"
ACCENT_CYAN = "#0EA5E9"

STATUS_GREEN = "#10B981"
STATUS_AMBER = "#F59E0B"
STATUS_RED = "#EF4444"
STATUS_SLATE = "#64748B"

FONT_TITLE: Tuple[str, int, str] = ("Segoe UI", 20, "bold")
FONT_SUBTITLE: Tuple[str, int, str] = ("Segoe UI", 14, "bold")
FONT_BODY: Tuple[str, int] = ("Segoe UI", 12)
FONT_SMALL: Tuple[str, int] = ("Segoe UI", 11)
FONT_KPI_VALUE: Tuple[str, int, str] = ("Segoe UI", 22, "bold")


def get_status_color(status_text: str) -> str:
    """Map Turkish operational statuses to semantic industrial badge colors."""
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


def style_matplotlib_axes(ax, title: str, ylabel: str = "") -> None:
    """Apply consistent dark-navy industrial styling to a Matplotlib Axes."""
    ax.set_facecolor(BG_CARD)
    ax.figure.set_facecolor(BG_CARD)
    ax.set_title(title, color=TEXT_PRIMARY, fontsize=11, fontweight="bold", pad=10)
    if ylabel:
        ax.set_ylabel(ylabel, color=TEXT_SECONDARY, fontsize=9)
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)
    ax.grid(axis="y", color=BORDER_SUBTLE, linestyle="--", linewidth=0.6, alpha=0.7)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("bottom", "left"):
        ax.spines[spine].set_color(BORDER_SUBTLE)
