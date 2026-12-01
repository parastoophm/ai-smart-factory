"""Quality Control page (Kalite Kontrol)."""

from tkinter import messagebox
from typing import Any, Callable

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    FONT_BODY,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    style_matplotlib_axes,
)
from app.dashboard.widgets import (
    ChartCard,
    DataTable,
    KpiCard,
    SectionHeader,
    create_card_container,
)
from app.simulation.factory import FactorySimulator


class QualityPage(ctk.CTkScrollableFrame):
    """Displays quality KPIs, configurable defect parameters, and defect breakdowns."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_state_changed: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_state_changed = on_state_changed

        SectionHeader(
            self,
            title="Kalite Kontrol",
            subtitle="Denetlenen ürünler, hata kategorileri ve kalite parametre ayarları",
        ).pack(fill="x", padx=16, pady=(12, 8))

        # Quality KPI row
        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=16, pady=(0, 10))
        kpi_specs = [
            ("inspected", "Toplam Denetlenen", "0", ACCENT_CYAN),
            ("accepted", "Kabul Edilen Ürün", "0", STATUS_GREEN),
            ("defective", "Hatalı Ürün", "0", STATUS_RED),
            ("defect_rate", "Gerçekleşen Hata Oranı", "%2.50", STATUS_AMBER),
            ("quality_rate", "Kalite Başarı Oranı", "%97.50", STATUS_GREEN),
        ]
        self.cards = {}
        for idx, (key, title, val, color) in enumerate(kpi_specs):
            kpi_row.grid_columnconfigure(idx, weight=1, uniform="q_kpi")
            card = KpiCard(kpi_row, title=title, initial_value=val, accent_color=color)
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0))
            self.cards[key] = card

        # Quality Configuration Controls
        cfg_card = create_card_container(self, "Kalite Parametreleri ve Sorun Simülasyonu")
        cfg_card.pack(fill="x", padx=16, pady=(0, 10))

        ctrl_row = ctk.CTkFrame(cfg_card, fg_color="transparent")
        ctrl_row.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(ctrl_row, text="Temel Hata Oranı (%):", font=FONT_BODY, text_color=TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.defect_entry = ctk.CTkEntry(ctrl_row, width=70)
        self.defect_entry.insert(0, "2.5")
        self.defect_entry.pack(side="left", padx=(0, 6))
        ctk.CTkButton(ctrl_row, text="Oranı Uygula", fg_color=ACCENT_BLUE, width=110, command=self._apply_defect_rate).pack(side="left", padx=(0, 8))
        ctk.CTkButton(ctrl_row, text="⚠ Yüksek Hata Simüle Et (%18)", fg_color=STATUS_RED, width=190, command=self._spike_defects).pack(side="left", padx=(0, 14))

        ctk.CTkLabel(ctrl_row, text="Denetim Seviyesi:", font=FONT_BODY, text_color=TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.inspect_var = ctk.StringVar(value="1.0 (Standart)")
        self.inspect_menu = ctk.CTkOptionMenu(
            ctrl_row,
            values=["1.0 (Standart)", "1.5 (Sıkı)", "2.0 (Çok Sıkı)"],
            variable=self.inspect_var,
            command=self._apply_inspection,
            width=145,
        )
        self.inspect_menu.pack(side="left")

        # Bottom split: Defect chart + Defect table
        split = ctk.CTkFrame(self, fg_color="transparent")
        split.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        split.grid_columnconfigure((0, 1), weight=1)

        self.defect_chart = ChartCard(split, figsize=(5.2, 3.0))
        self.defect_chart.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        table_wrap = ctk.CTkFrame(split, fg_color="transparent")
        table_wrap.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        ctk.CTkLabel(table_wrap, text="Hata Türü Dağılımı", font=FONT_SUBTITLE, text_color=TEXT_PRIMARY, anchor="w").pack(fill="x", pady=(0, 4))
        self.defect_table = DataTable(
            table_wrap,
            columns=[
                ("type", "Hata Türü", 200),
                ("count", "Adet", 90),
                ("share", "Pay (%)", 100),
            ],
            height=7,
        )
        self.defect_table.pack(fill="both", expand=True)

    def _apply_defect_rate(self) -> None:
        try:
            pct = float(self.defect_entry.get().strip())
            self.simulator.set_defect_rate(pct / 100.0)
            self.on_state_changed()
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Değer", str(exc))

    def _spike_defects(self) -> None:
        self.simulator.trigger_scenario_high_defect_rate(0.18)
        self.on_state_changed()

    def _apply_inspection(self, choice: str) -> None:
        level = float(choice.split(" ")[0])
        self.simulator.set_inspection_level(level)
        self.on_state_changed()

    def refresh(self) -> None:
        """Update quality KPIs, inputs, chart, and defect table."""
        q = self.simulator.get_quality_summary()
        self.cards["inspected"].set_value(f"{q['total_inspected']} adet")
        self.cards["accepted"].set_value(f"{q['accepted_products']} adet")
        self.cards["defective"].set_value(f"{q['defective_products']} adet")
        self.cards["defect_rate"].set_value(
            f"%{q['defect_rate_pct']:.2f}",
            STATUS_RED if q["defect_rate_pct"] > 5 else STATUS_GREEN,
        )
        self.cards["quality_rate"].set_value(f"%{q['quality_rate_pct']:.2f}")

        # Avoid overwriting the entry if the user is actively typing in it
        if self.focus_get() != self.defect_entry._entry:
            self.defect_entry.delete(0, "end")
            self.defect_entry.insert(0, f"{q['base_defect_rate_pct']:.1f}")

        breakdown = q["defect_breakdown"]
        total_def = max(1, q["defective_products"])
        self.defect_table.set_rows(
            [
                (
                    dtype,
                    count,
                    f"%{(count / total_def) * 100:.1f}" if q["defective_products"] > 0 else "%0.0",
                )
                for dtype, count in breakdown.items()
            ]
        )

        ax = self.defect_chart.ax
        ax.clear()
        labels = list(breakdown.keys())
        values = list(breakdown.values())
        ax.bar(labels, values, color=[STATUS_RED, STATUS_AMBER, ACCENT_BLUE, ACCENT_CYAN])
        ax.tick_params(axis="x", labelsize=8)
        style_matplotlib_axes(ax, "Hata Türlerine Göre Hatalı Ürün Sayısı", "Adet")
        self.defect_chart.redraw()
