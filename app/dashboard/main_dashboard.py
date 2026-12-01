"""Main Dashboard page (Ana Panel) showing factory-wide KPIs and charts."""

from typing import Any, Callable, Dict

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    BG_CARD,
    BORDER_SUBTLE,
    FONT_BODY,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    style_matplotlib_axes,
)
from app.dashboard.widgets import ChartCard, KpiCard, SectionHeader
from app.simulation.factory import FactorySimulator


class MainDashboardPage(ctk.CTkScrollableFrame):
    """Overview page displaying Production, Machine, Quality, and Inventory KPIs."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_navigate: Callable[[str], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_navigate = on_navigate
        self.cards: Dict[str, KpiCard] = {}

        SectionHeader(
            self,
            title="Ana Panel — Fabrika Genel Durumu",
            subtitle="Otomobil Koltuk Mekanizması Montaj Hattı gerçek zamanlı performans özeti",
        ).pack(fill="x", padx=16, pady=(12, 8))

        # Alert banner for active incidents or stock warnings
        self.alert_frame = ctk.CTkFrame(
            self,
            fg_color=BG_CARD,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.alert_frame.pack(fill="x", padx=16, pady=(0, 10))
        self.alert_label = ctk.CTkLabel(
            self.alert_frame,
            text="Sistem durumu normal. Aktif arıza veya kritik stok uyarısı bulunmuyor.",
            font=FONT_BODY,
            text_color=STATUS_GREEN,
            anchor="w",
        )
        self.alert_label.pack(fill="x", padx=14, pady=8)

        # 4 KPI Groups
        self._build_kpi_group(
            "Üretim Göstergeleri",
            [
                ("daily_target", "Hedef Üretim", "480", ACCENT_BLUE),
                ("actual_production", "Gerçekleşen Üretim", "0", ACCENT_CYAN),
                ("latest_hourly", "Saatlik Üretim Miktarı", "0", ACCENT_BLUE),
                ("efficiency", "Üretim Verimliliği (%)", "%100.0", STATUS_GREEN),
                ("completed_orders", "Tamamlanan Sipariş", "0", STATUS_GREEN),
                ("pending_orders", "Bekleyen Sipariş", "3", STATUS_AMBER),
            ],
        )

        self._build_kpi_group(
            "Makine ve Kalite Göstergeleri",
            [
                ("running_machines", "Çalışan Makine", "5", STATUS_GREEN),
                ("failed_machines", "Arızalı Makine", "0", STATUS_RED),
                ("availability", "Makine Kullanılabilirliği (%)", "%100.0", STATUS_GREEN),
                ("downtime", "Toplam Duruş Süresi (saat)", "0.0", STATUS_AMBER),
                ("defective", "Hatalı Ürün Sayısı", "0", STATUS_RED),
                ("quality_rate", "Kalite Başarı Oranı (%)", "%97.5", STATUS_GREEN),
            ],
        )

        self._build_kpi_group(
            "Kalite Özeti ve Stok Göstergeleri",
            [
                ("total_inspected", "Toplam Denetlenen Ürün", "0", ACCENT_CYAN),
                ("defect_rate", "Hata Oranı (%)", "%2.5", STATUS_AMBER),
                ("total_stock", "Toplam Hammadde Stoku", "10050", ACCENT_BLUE),
                ("critical_stock", "Kritik / Tükenen Stok", "0", STATUS_RED),
                ("active_incidents", "Aktif Olay / Arıza", "0", STATUS_RED),
                ("total_cost", "Toplam Maliyet (TL)", "0", ACCENT_CYAN),
            ],
        )

        # Charts 2x2 Grid
        charts_grid = ctk.CTkFrame(self, fg_color="transparent")
        charts_grid.pack(fill="both", expand=True, padx=16, pady=(6, 16))
        charts_grid.grid_columnconfigure((0, 1), weight=1)

        self.prod_chart = ChartCard(charts_grid, figsize=(5.2, 2.7))
        self.prod_chart.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 8))

        self.quality_chart = ChartCard(charts_grid, figsize=(5.2, 2.7))
        self.quality_chart.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 8))

        self.machine_chart = ChartCard(charts_grid, figsize=(5.2, 2.7))
        self.machine_chart.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(4, 0))

        self.inventory_chart = ChartCard(charts_grid, figsize=(5.2, 2.7))
        self.inventory_chart.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(4, 0))

    def _build_kpi_group(self, heading: str, items: list) -> None:
        ctk.CTkLabel(
            self,
            text=heading,
            font=FONT_SUBTITLE,
            text_color=TEXT_SECONDARY,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(6, 4))

        row_frame = ctk.CTkFrame(self, fg_color="transparent")
        row_frame.pack(fill="x", padx=16, pady=(0, 6))
        for idx, (key, title, initial, color) in enumerate(items):
            row_frame.grid_columnconfigure(idx, weight=1, uniform="kpi")
            card = KpiCard(row_frame, title=title, initial_value=initial, accent_color=color)
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0))
            self.cards[key] = card

    def refresh(self) -> None:
        """Refresh all KPI values, alerts, and embedded charts from simulator state."""
        s = self.simulator.get_dashboard_summary()

        self.cards["daily_target"].set_value(f"{s['daily_target']} adet")
        self.cards["actual_production"].set_value(f"{s['actual_production']} adet")
        self.cards["latest_hourly"].set_value(
            f"{s['latest_hourly_output']} / {s['current_hourly_capacity']:.0f} ad/sa"
        )
        eff_color = (
            STATUS_GREEN
            if s["production_efficiency_pct"] >= 85
            else STATUS_AMBER
            if s["production_efficiency_pct"] >= 60
            else STATUS_RED
        )
        self.cards["efficiency"].set_value(f"%{s['production_efficiency_pct']:.1f}", eff_color)
        self.cards["completed_orders"].set_value(str(s["completed_orders"]))
        self.cards["pending_orders"].set_value(str(s["pending_orders"]))

        self.cards["running_machines"].set_value(
            f"{s['running_machines']}/{s['total_machines']}"
        )
        self.cards["failed_machines"].set_value(
            str(s["failed_machines"]),
            STATUS_RED if s["failed_machines"] > 0 else STATUS_GREEN,
        )
        avail_color = (
            STATUS_GREEN
            if s["machine_availability_pct"] >= 90
            else STATUS_AMBER
            if s["machine_availability_pct"] >= 60
            else STATUS_RED
        )
        self.cards["availability"].set_value(
            f"%{s['machine_availability_pct']:.1f}", avail_color
        )
        self.cards["downtime"].set_value(f"{s['total_downtime_hours']:.2f} sa")
        self.cards["defective"].set_value(f"{s['defective_products']} adet")
        self.cards["quality_rate"].set_value(
            f"%{s['quality_rate_pct']:.1f}",
            STATUS_GREEN if s["quality_rate_pct"] >= 95 else STATUS_AMBER,
        )

        self.cards["total_inspected"].set_value(f"{s['total_inspected']} adet")
        self.cards["defect_rate"].set_value(
            f"%{s['defect_rate_pct']:.2f}",
            STATUS_RED if s["defect_rate_pct"] > 5 else STATUS_GREEN,
        )
        self.cards["total_stock"].set_value(f"{s['total_stock_units']:.0f} br")
        self.cards["critical_stock"].set_value(
            str(s["critical_stock_count"]),
            STATUS_RED if s["critical_stock_count"] > 0 else STATUS_GREEN,
        )
        self.cards["active_incidents"].set_value(
            str(s["active_incidents_count"]),
            STATUS_RED if s["active_incidents_count"] > 0 else STATUS_GREEN,
        )
        self.cards["total_cost"].set_value(f"{s['total_cost']:,.0f} TL")

        # Update top alert banner
        warnings = self.simulator.get_stock_warnings()
        active_incidents = self.simulator.get_active_incidents()
        if active_incidents or warnings:
            parts = [f"Aktif Olay ({len(active_incidents)}): " + ", ".join(i.title for i in active_incidents)] if active_incidents else []
            if warnings:
                parts.append(warnings[0])
            self.alert_label.configure(
                text="UYARI — " + " | ".join(parts),
                text_color=STATUS_RED,
            )
            self.alert_frame.configure(border_color=STATUS_RED)
        else:
            self.alert_label.configure(
                text="Sistem durumu normal. Tüm hat aşamaları aktif ve stok seviyeleri yeterli.",
                text_color=STATUS_GREEN,
            )
            self.alert_frame.configure(border_color=BORDER_SUBTLE)

        self._update_charts()

    def _update_charts(self) -> None:
        records = self.simulator.production_records

        # 1. Hourly Production vs Planned Target
        ax1 = self.prod_chart.ax
        ax1.clear()
        if records:
            hours = [f"S{r.hour}" for r in records]
            actual = [r.actual_output for r in records]
            planned = [r.planned_output for r in records]
            ax1.bar(hours, actual, color=ACCENT_BLUE, label="Gerçekleşen")
            ax1.plot(hours, planned, color=STATUS_AMBER, marker="o", linewidth=1.8, label="Hedef")
            ax1.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
        else:
            ax1.text(0.5, 0.5, "Henüz üretim verisi yok\n('1 Saat İlerlet' veya 'Başlat')", ha="center", va="center", color=TEXT_SECONDARY, transform=ax1.transAxes)
        style_matplotlib_axes(ax1, "Saatlik Üretim Performansı", "Adet")
        self.prod_chart.redraw()

        # 2. Defective vs Accepted Products per Hour
        ax2 = self.quality_chart.ax
        ax2.clear()
        if records:
            hours = [f"S{r.hour}" for r in records]
            accepted = [r.accepted_output for r in records]
            defects = [r.defective_output for r in records]
            ax2.bar(hours, accepted, color=STATUS_GREEN, label="Sağlam")
            ax2.bar(hours, defects, bottom=accepted, color=STATUS_RED, label="Hatalı")
            ax2.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
        else:
            ax2.text(0.5, 0.5, "Kalite verisi bekleniyor", ha="center", va="center", color=TEXT_SECONDARY, transform=ax2.transAxes)
        style_matplotlib_axes(ax2, "Sağlam ve Hatalı Ürün Dağılımı", "Adet")
        self.quality_chart.redraw()

        # 3. Machine Utilization (%)
        ax3 = self.machine_chart.ax
        ax3.clear()
        short_names = [m.machine_id for m in self.simulator.machines]
        utils = [m.current_utilization for m in self.simulator.machines]
        colors = [
            STATUS_GREEN if m.status == "Çalışıyor" else STATUS_AMBER if m.status == "Bakımda" else STATUS_RED
            for m in self.simulator.machines
        ]
        ax3.bar(short_names, utils, color=colors)
        ax3.set_ylim(0, 110)
        style_matplotlib_axes(ax3, "Makine Kullanım Oranları (%)", "%")
        self.machine_chart.redraw()

        # 4. Inventory Levels (% of Initial / Min Stock)
        ax4 = self.inventory_chart.ax
        ax4.clear()
        mat_labels = [m.name.split()[0] for m in self.simulator.materials]
        # Express stock as remaining assembly capacity (units of finished product supported)
        supported_units = [
            int(m.current_stock / max(0.1, m.consumption_per_unit))
            for m in self.simulator.materials
        ]
        bar_colors = [
            STATUS_RED if m.stock_status == "Tükendi" else STATUS_AMBER if m.stock_status == "Kritik" else ACCENT_CYAN
            for m in self.simulator.materials
        ]
        ax4.barh(mat_labels, supported_units, color=bar_colors)
        style_matplotlib_axes(ax4, "Hammadde Yeterliliği (Üretilebilir Ürün Adedi)")
        self.inventory_chart.redraw()
