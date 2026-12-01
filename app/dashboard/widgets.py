"""Reusable UI building blocks: KPI cards, styled tables, headers, and charts."""

from tkinter import ttk
from typing import Any, Callable, List, Optional, Sequence, Tuple

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from app.dashboard.theme import (
    ACCENT_BLUE,
    BG_CARD,
    BG_CARD_ALT,
    BORDER_SUBTLE,
    FONT_BODY,
    FONT_KPI_VALUE,
    FONT_SMALL,
    FONT_SUBTITLE,
    FONT_TITLE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class SectionHeader(ctk.CTkFrame):
    """Consistent page header with title and subtitle."""

    def __init__(self, master: Any, title: str, subtitle: str = "") -> None:
        super().__init__(master, fg_color="transparent")
        ctk.CTkLabel(
            self,
            text=title,
            font=FONT_TITLE,
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(
                self,
                text=subtitle,
                font=FONT_BODY,
                text_color=TEXT_SECONDARY,
                anchor="w",
            ).pack(anchor="w", pady=(2, 0))


class KpiCard(ctk.CTkFrame):
    """Compact metric card displaying a label, primary value, and optional note."""

    def __init__(
        self,
        master: Any,
        title: str,
        initial_value: str = "0",
        accent_color: str = ACCENT_BLUE,
    ) -> None:
        super().__init__(
            master,
            fg_color=BG_CARD,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.accent_bar = ctk.CTkFrame(
            self, height=3, fg_color=accent_color, corner_radius=2
        )
        self.accent_bar.pack(fill="x", padx=12, pady=(10, 6))

        self.title_label = ctk.CTkLabel(
            self,
            text=title,
            font=FONT_SMALL,
            text_color=TEXT_SECONDARY,
            anchor="w",
        )
        self.title_label.pack(fill="x", padx=12)

        self.value_label = ctk.CTkLabel(
            self,
            text=initial_value,
            font=FONT_KPI_VALUE,
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.value_label.pack(fill="x", padx=12, pady=(2, 10))

    def set_value(self, value_text: str, accent_color: Optional[str] = None) -> None:
        """Update displayed KPI value and optional accent color."""
        self.value_label.configure(text=value_text)
        if accent_color:
            self.accent_bar.configure(fg_color=accent_color)


class DataTable(ctk.CTkFrame):
    """Scrollable dark-themed Treeview table with optional row selection callback."""

    _style_initialized = False

    def __init__(
        self,
        master: Any,
        columns: Sequence[Tuple[str, str, int]],
        height: int = 7,
        on_select: Optional[Callable[[List[str]], None]] = None,
    ) -> None:
        super().__init__(
            master,
            fg_color=BG_CARD,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self._init_style()
        self._on_select = on_select

        col_ids = [c[0] for c in columns]
        self.tree = ttk.Treeview(
            self,
            columns=col_ids,
            show="headings",
            height=height,
            style="Factory.Treeview",
            selectmode="browse",
        )

        for col_id, heading, width in columns:
            self.tree.heading(col_id, text=heading)
            self.tree.column(col_id, width=width, anchor="w", stretch=True)

        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        scrollbar.pack(side="right", fill="y", padx=(0, 6), pady=8)

        if on_select is not None:
            self.tree.bind("<<TreeviewSelect>>", self._handle_select)

    @classmethod
    def _init_style(cls) -> None:
        if cls._style_initialized:
            return
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Factory.Treeview",
            background=BG_CARD,
            foreground=TEXT_PRIMARY,
            fieldbackground=BG_CARD,
            borderwidth=0,
            rowheight=28,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Factory.Treeview.Heading",
            background=BG_CARD_ALT,
            foreground=TEXT_PRIMARY,
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Factory.Treeview",
            background=[("selected", ACCENT_BLUE)],
            foreground=[("selected", "#FFFFFF")],
        )
        cls._style_initialized = True

    def _handle_select(self, _event: Any) -> None:
        selected = self.get_selected_values()
        if selected and self._on_select:
            self._on_select(selected)

    def get_selected_values(self) -> Optional[List[str]]:
        """Return cell values of the currently selected row, if any."""
        selection = self.tree.selection()
        if not selection:
            return None
        item = self.tree.item(selection[0])
        return [str(v) for v in item.get("values", [])]

    def set_rows(self, rows: Sequence[Sequence[Any]]) -> None:
        """Replace all table rows while preserving selection by first column ID."""
        prev = self.get_selected_values()
        prev_key = prev[0] if prev else None

        for item_id in self.tree.get_children():
            self.tree.delete(item_id)

        reselect_id = None
        for row in rows:
            item_id = self.tree.insert("", "end", values=list(row))
            if prev_key is not None and row and str(row[0]) == prev_key:
                reselect_id = item_id

        if reselect_id is not None:
            self.tree.selection_set(reselect_id)


class ChartCard(ctk.CTkFrame):
    """Reusable Matplotlib chart container embedded into CustomTkinter."""

    def __init__(
        self,
        master: Any,
        figsize: Tuple[float, float] = (5.0, 2.8),
    ) -> None:
        super().__init__(
            master,
            fg_color=BG_CARD,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.figure = Figure(figsize=figsize, dpi=96, facecolor=BG_CARD)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

    def redraw(self) -> None:
        """Refresh the embedded Matplotlib canvas cleanly."""
        self.figure.tight_layout(pad=1.4)
        self.canvas.draw_idle()


def create_card_container(master: Any, title: str = "") -> ctk.CTkFrame:
    """Create a dark-navy framed section card with an optional title label."""
    frame = ctk.CTkFrame(
        master,
        fg_color=BG_CARD,
        corner_radius=10,
        border_width=1,
        border_color=BORDER_SUBTLE,
    )
    if title:
        ctk.CTkLabel(
            frame,
            text=title,
            font=FONT_SUBTITLE,
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(10, 6))
    return frame
