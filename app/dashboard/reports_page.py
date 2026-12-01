"""Reports and Performance Analysis page (Raporlar)."""

from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    BG_CARD,
    BORDER_SUBTLE,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    style_matplotlib_axes,
)
from app.dashboard.widgets import ChartCard, DataTable, KpiCard, SectionHeader
from app.simulation.factory import FactorySimulator
from app.simulation.reports import (
    compute_inventory_consumption,
    compute_phase_comparison,
    export_report_to_csv,
)


class ReportsPage(ctk.CTkScrollableFrame):
    """Displays factory performance reports, phase comparisons, consumption, and CSV export."""

    def __init__(self, master: Any, simulator: FactorySimulator) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator

        header_row = ctk.CTkFrame(self, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(12, 8))
        SectionHeader(
            header_row,
            title="Raporlar ve Performans Analizi",
            subtitle="Problem öncesi, problem sırası ve yönetim kararı sonrası karşılaştırmalar",
        ).pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            header_row,
            text="📥 Raporu CSV Olarak Dışa Aktar",
            fg_color=STATUS_GREEN,
            width=230,
            height=36,
            command=self._export_csv,
        ).pack(side="right", pady=6)

        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=16, pady=(0, 10))
        self.cards = {}
        specs = [
            ("total_prod", "Toplam Üretim", "0 adet", ACCENT_BLUE),
            ("total_def", "Toplam Hatalı Ürün", "0 adet", STATUS_RED),
            ("eff", "Üretim Verimliliği", "%100.0", STATUS_GREEN),
            ("downtime", "Toplam Duruş", "0.00 sa", STATUS_AMBER),
            ("total_cost", "Tahmini Toplam Maliyet", "0 TL", ACCENT_CYAN),
        ]
        for idx, (key, title, val, color) in enumerate(specs):
            kpi_row.grid_columnconfigure(idx, weight=1, uniform="rep_kpi")
            c = KpiCard(kpi_row, title=title, initial_value=val, accent_color=color)
            c.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0))
            self.cards[key] = c

        # Comparison Charts + Phase Table
        comp_grid = ctk.CTkFrame(self, fg_color="transparent")
        comp_grid.pack(fill="x", padx=16, pady=(0, 10))
        comp_grid.grid_columnconfigure((0, 1), weight=1)

        self.phase_chart = ChartCard(comp_grid, figsize=(5.2, 2.9))
        self.phase_chart.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.cost_chart = ChartCard(comp_grid, figsize=(5.2, 2.9))
        self.cost_chart.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ctk.CTkLabel(
            self,
            text="Problem Öncesi / Problem Sırası / Karar Sonrası Karşılaştırma Tablosu",
            font=FONT_SUBTITLE,
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))
        self.phase_table = DataTable(
            self,
            columns=[
                ("phase", "Dönem", 170),
                ("hours", "Saat Sayısı", 100),
                ("out", "Ort. Üretim (ad/sa)", 150),
                ("acc", "Ort. Sağlam (ad/sa)", 150),
                ("avail", "Makine Kullanılabilirliği (%)", 190),
                ("dt", "Ort. Duruş (sa)", 130),
            ],
            height=3,
        )
        self.phase_table.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(
            self,
            text="Hammadde Tüketim ve Maliyet Özeti",
            font=FONT_SUBTITLE,
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))
        self.consumption_table = DataTable(
            self,
            columns=[
                ("id", "Kod", 80),
                ("name", "Malzeme Adı", 180),
                ("consumed", "Toplam Tüketim", 130),
                ("remaining", "Kalan Stok", 120),
                ("unit", "Birim", 80),
                ("cost", "Tüketim Maliyeti", 160),
            ],
            height=5,
        )
        self.consumption_table.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(
            self,
            text="Saatlik Üretim ve Maliyet Dökümü",
            font=FONT_SUBTITLE,
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))
        self.cost_table = DataTable(
            self,
            columns=[
                ("hour", "Saat", 70),
                ("actual", "Üretim", 85),
                ("accepted", "Sağlam", 85),
                ("defective", "Hatalı", 80),
                ("downtime", "Duruş (sa)", 95),
                ("mat_cost", "Hammadde Maliyeti", 150),
                ("op_cost", "İşletme Maliyeti", 140),
                ("def_cost", "Hata Maliyeti", 130),
            ],
            height=6,
        )
        self.cost_table.pack(fill="x", padx=16, pady=(0, 16))

    def _export_csv(self) -> None:
        chosen = filedialog.asksaveasfilename(
            title="Raporu CSV Olarak Kaydet",
            defaultextension=".csv",
            initialfile="akilli_fabrika_raporu.csv",
            filetypes=[("CSV Dosyası", "*.csv")],
        )
        if not chosen:
            return
        saved_path = export_report_to_csv(self.simulator, Path(chosen))
        messagebox.showinfo("Dışa Aktarıldı", f"Rapor başarıyla kaydedildi:\n{saved_path}")

    def refresh(self) -> None:
        """Refresh summary KPIs, comparison charts, consumption table, and cost log."""
        s = self.simulator.get_dashboard_summary()
        self.cards["total_prod"].set_value(f"{s['actual_production']} adet")
        self.cards["total_def"].set_value(f"{s['defective_products']} adet")
        self.cards["eff"].set_value(f"%{s['production_efficiency_pct']:.1f}")
        self.cards["downtime"].set_value(f"{s['total_downtime_hours']:.2f} sa")
        self.cards["total_cost"].set_value(f"{s['total_cost']:,.0f} TL")

        phases = compute_phase_comparison(self.simulator)
        self.phase_table.set_rows(
            [
                (
                    phase_name,
                    f"{m['hours']:.0f}",
                    f"{m['avg_output']:.1f}",
                    f"{m['avg_accepted']:.1f}",
                    f"%{m['avg_availability']:.1f}",
                    f"{m['avg_downtime']:.2f}",
                )
                for phase_name, m in phases.items()
            ]
        )

        # Phase comparison bar chart
        ax1 = self.phase_chart.ax
        ax1.clear()
        labels = list(phases.keys())
        outputs = [phases[k]["avg_output"] for k in labels]
        avails = [phases[k]["avg_availability"] for k in labels]
        x = list(range(len(labels)))
        width = 0.35
        ax1.bar([i - width / 2 for i in x], outputs, width=width, color=ACCENT_BLUE, label="Ort. Üretim (ad/sa)")
        ax1.bar([i + width / 2 for i in x], avails, width=width, color=STATUS_GREEN, label="Kullanılabilirlik (%)")
        ax1.set_xticks(x)
        ax1.set_xticklabels(labels, fontsize=8)
        ax1.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
        style_matplotlib_axes(ax1, "Müdahale Öncesi / Sırası / Sonrası Performans")
        self.phase_chart.redraw()

        # Cost breakdown chart
        ax2 = self.cost_chart.ax
        ax2.clear()
        cost_labels = ["Hammadde", "İşletme", "Hata / Fire"]
        cost_vals = [
            s["total_material_cost"],
            s["total_operating_cost"],
            s["total_defect_cost"],
        ]
        ax2.bar(cost_labels, cost_vals, color=[ACCENT_CYAN, STATUS_AMBER, STATUS_RED])
        style_matplotlib_axes(ax2, "Tahmini Üretim Maliyet Dağılımı (TL)", "TL")
        self.cost_chart.redraw()

        consumption = compute_inventory_consumption(self.simulator)
        self.consumption_table.set_rows(
            [
                (
                    c["material_id"],
                    c["name"],
                    f"{c['consumed_qty']:.0f}",
                    f"{c['remaining_qty']:.0f}",
                    c["unit"],
                    f"{c['consumed_cost']:,.0f} TL",
                )
                for c in consumption
            ]
        )

        self.cost_table.set_rows(
            [
                (
                    f"Saat {r.hour}",
                    r.actual_output,
                    r.accepted_output,
                    r.defective_output,
                    f"{r.downtime_hours:.2f}",
                    f"{r.material_cost:,.0f} TL",
                    f"{r.operating_cost:,.0f} TL",
                    f"{r.defect_cost:,.0f} TL",
                )
                for r in reversed(self.simulator.production_records)
            ]
        )
