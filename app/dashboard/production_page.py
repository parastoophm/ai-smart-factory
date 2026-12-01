"""Production Management page (Üretim Yönetimi)."""

from typing import Any, Callable

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    BG_CARD,
    BORDER_SUBTLE,
    FONT_BODY,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from app.dashboard.widgets import DataTable, SectionHeader, create_card_container
from app.simulation.decisions import DECISION_CATALOG
from app.simulation.factory import FactorySimulator


class ProductionPage(ctk.CTkScrollableFrame):
    """Controls production playback, stages, customer orders, and hourly history."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_start: Callable[[], None],
        on_pause: Callable[[], None],
        on_resume: Callable[[], None],
        on_step: Callable[[], None],
        on_reset: Callable[[], None],
        on_state_changed: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_state_changed = on_state_changed

        SectionHeader(
            self,
            title="Üretim Yönetimi",
            subtitle="Simülasyon zaman kontrolü, 6 üretim aşaması ve müşteri sipariş takibi",
        ).pack(fill="x", padx=16, pady=(12, 8))

        # Control bar
        ctrl_card = create_card_container(self, "Simülasyon Kontrolleri")
        ctrl_card.pack(fill="x", padx=16, pady=(0, 10))

        btn_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(0, 10))

        ctk.CTkButton(btn_row, text="▶ Başlat", fg_color=STATUS_GREEN, width=110, command=on_start).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="⏸ Duraklat", fg_color=STATUS_AMBER, text_color="#000000", width=110, command=on_pause).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="⏯ Devam Et", fg_color=ACCENT_BLUE, width=110, command=on_resume).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="⏭ 1 Saat İlerlet", fg_color=ACCENT_BLUE, width=130, command=on_step).pack(side="left", padx=(0, 6))
        ctk.CTkButton(btn_row, text="↺ Sıfırla", fg_color=STATUS_RED, width=100, command=on_reset).pack(side="left", padx=(0, 14))

        ctk.CTkLabel(btn_row, text="Hat Hızı Çarpanı:", font=FONT_BODY, text_color=TEXT_SECONDARY).pack(side="left", padx=(6, 6))
        self.speed_var = ctk.StringVar(value="1.0x (Normal)")
        self.speed_menu = ctk.CTkOptionMenu(
            btn_row,
            values=["0.5x (Yavaş)", "0.75x (Korumalı)", "1.0x (Normal)", "1.2x (Hızlı)"],
            variable=self.speed_var,
            command=self._on_speed_change,
            width=150,
        )
        self.speed_menu.pack(side="left")

        # 6 Production Stages Table
        ctk.CTkLabel(self, text="Üretim Aşamaları (6 İstasyon)", font=FONT_SUBTITLE, text_color=TEXT_PRIMARY, anchor="w").pack(fill="x", padx=16, pady=(4, 4))
        self.stages_table = DataTable(
            self,
            columns=[
                ("id", "Kod", 80),
                ("order", "Sıra", 60),
                ("name", "Üretim Aşaması", 200),
                ("cap", "Nominal Kapasite (ad/sa)", 170),
                ("time", "İşlem Süresi (dk/ad)", 160),
                ("status", "Durum", 130),
            ],
            height=6,
        )
        self.stages_table.pack(fill="x", padx=16, pady=(0, 10))

        # Orders section + Urgent priority toggle
        orders_header = ctk.CTkFrame(self, fg_color="transparent")
        orders_header.pack(fill="x", padx=16, pady=(4, 4))
        ctk.CTkLabel(orders_header, text="Müşteri Siparişleri", font=FONT_SUBTITLE, text_color=TEXT_PRIMARY).pack(side="left")
        self.urgent_btn = ctk.CTkButton(
            orders_header,
            text="Acil Sipariş Önceliği: Açık",
            width=210,
            fg_color=ACCENT_BLUE,
            command=self._toggle_urgent_priority,
        )
        self.urgent_btn.pack(side="right")

        self.orders_table = DataTable(
            self,
            columns=[
                ("id", "Sipariş No", 100),
                ("customer", "Müşteri", 220),
                ("qty", "Sipariş Adedi", 110),
                ("done", "Tamamlanan", 110),
                ("urgent", "Öncelik", 100),
                ("due", "Termin (Saat)", 110),
                ("state", "Durum", 130),
            ],
            height=4,
        )
        self.orders_table.pack(fill="x", padx=16, pady=(0, 10))

        # Hourly production records
        ctk.CTkLabel(self, text="Saatlik Üretim Kayıtları", font=FONT_SUBTITLE, text_color=TEXT_PRIMARY, anchor="w").pack(fill="x", padx=16, pady=(4, 4))
        self.history_table = DataTable(
            self,
            columns=[
                ("hour", "Saat", 70),
                ("planned", "Planlanan", 90),
                ("actual", "Üretilen", 90),
                ("accepted", "Sağlam", 90),
                ("defect", "Hatalı", 80),
                ("avail", "Kullanılabilirlik", 120),
                ("reason", "Darboğaz / Not", 320),
            ],
            height=6,
        )
        self.history_table.pack(fill="x", padx=16, pady=(0, 12))

        # Management Decisions & Before/After Comparison Card
        dec_card = create_card_container(
            self, "Yönetim Kararları ve Önce / Sonra Performans Karşılaştırması"
        )
        dec_card.pack(fill="x", padx=16, pady=(0, 16))

        dec_row = ctk.CTkFrame(dec_card, fg_color="transparent")
        dec_row.pack(fill="x", padx=14, pady=(0, 10))

        self._decision_map = {label: code for code, label in DECISION_CATALOG}
        labels = [label for _, label in DECISION_CATALOG]
        self.decision_var = ctk.StringVar(value=labels[0])
        ctk.CTkLabel(
            dec_row, text="Yönetim Kararı:", font=FONT_BODY, text_color=TEXT_SECONDARY
        ).pack(side="left", padx=(0, 8))
        self.decision_menu = ctk.CTkOptionMenu(
            dec_row, values=labels, variable=self.decision_var, width=290
        )
        self.decision_menu.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            dec_row,
            text="✓ Kararı Uygula ve Etkisini Ölç",
            fg_color=STATUS_GREEN,
            width=220,
            command=self._apply_selected_decision,
        ).pack(side="left")

        self.comparison_label = ctk.CTkLabel(
            dec_card,
            text="Henüz yönetim kararı uygulanmadı. Karar uygulandığında karar öncesi ve sonrası hesaplanan metrikler burada gösterilir.",
            font=FONT_BODY,
            text_color=TEXT_SECONDARY,
            justify="left",
            anchor="w",
        )
        self.comparison_label.pack(fill="x", padx=14, pady=(0, 10))

        self.decisions_table = DataTable(
            dec_card,
            columns=[
                ("id", "Karar No", 85),
                ("hour", "Saat", 65),
                ("name", "Karar", 200),
                ("before_cap", "Önce Kap.", 90),
                ("after_cap", "Sonra Kap.", 90),
                ("before_avail", "Önce Kull.", 95),
                ("after_avail", "Sonra Kull.", 95),
                ("verdict", "Sonuç", 170),
            ],
            height=4,
        )
        self.decisions_table.pack(fill="x", padx=14, pady=(0, 12))

    def _apply_selected_decision(self) -> None:
        code = self._decision_map[self.decision_var.get()]
        self.simulator.apply_management_decision(code)
        self.on_state_changed()

    def _on_speed_change(self, choice: str) -> None:
        factor = float(choice.split("x")[0])
        self.simulator.set_speed_multiplier(factor)
        self.on_state_changed()

    def _toggle_urgent_priority(self) -> None:
        self.simulator.prioritize_urgent_orders = not self.simulator.prioritize_urgent_orders
        self.simulator.save()
        self.on_state_changed()

    def refresh(self) -> None:
        """Reload stage, order, speed, and hourly history tables."""
        mult = self.simulator.settings.speed_multiplier
        self.speed_var.set(f"{mult:g}x ({'Normal' if mult == 1.0 else 'Özel'})")
        self.urgent_btn.configure(
            text=f"Acil Sipariş Önceliği: {'Açık' if self.simulator.prioritize_urgent_orders else 'Kapalı'}"
        )

        self.stages_table.set_rows(
            [
                (
                    s.stage_id,
                    s.order_index,
                    s.name,
                    f"{s.capacity_per_hour:.0f}",
                    f"{s.processing_time_min:.2f}",
                    s.status,
                )
                for s in self.simulator.stages
            ]
        )

        self.orders_table.set_rows(
            [
                (
                    o.order_id,
                    o.customer_name,
                    o.quantity,
                    o.completed_quantity,
                    "ACİL" if o.is_urgent else "Normal",
                    f"Saat {o.due_hour}",
                    "Tamamlandı" if o.is_completed else "Bekliyor",
                )
                for o in self.simulator.orders
            ]
        )

        self.history_table.set_rows(
            [
                (
                    f"Saat {r.hour}",
                    r.planned_output,
                    r.actual_output,
                    r.accepted_output,
                    r.defective_output,
                    f"%{r.machine_availability:.1f}",
                    r.bottleneck_reason,
                )
                for r in reversed(self.simulator.production_records)
            ]
        )

        decisions = self.simulator.get_decision_history()
        if decisions:
            latest = decisions[0]
            delta = self.simulator.evaluate_decision_impact(latest)
            b = latest.before_metrics
            a = latest.after_metrics
            verdict_color = (
                STATUS_GREEN
                if delta["verdict"] == "İyileşti"
                else STATUS_RED
                if "Azaldı" in delta["verdict"]
                else STATUS_AMBER
            )
            self.comparison_label.configure(
                text=(
                    f"Son Karar: {latest.decision_name} — {latest.description}\n"
                    f"Önce → Saatlik Kapasite: {b['hourly_capacity']:.0f} ad/sa | Kullanılabilirlik: %{b['machine_availability_pct']:.1f} | Hata Oranı: %{b['effective_defect_rate_pct']:.2f}\n"
                    f"Sonra → Saatlik Kapasite: {a['hourly_capacity']:.0f} ad/sa ({delta['capacity_delta']:+.1f}) | "
                    f"Kullanılabilirlik: %{a['machine_availability_pct']:.1f} ({delta['availability_delta']:+.1f}%) | "
                    f"Hata Oranı: %{a['effective_defect_rate_pct']:.2f} ({delta['defect_rate_delta']:+.2f}%)  |  Değerlendirme: {delta['verdict']}"
                ),
                text_color=verdict_color,
            )
        else:
            self.comparison_label.configure(
                text="Henüz yönetim kararı uygulanmadı. Karar uygulandığında karar öncesi ve sonrası hesaplanan metrikler burada gösterilir.",
                text_color=TEXT_SECONDARY,
            )

        self.decisions_table.set_rows(
            [
                (
                    d.decision_id,
                    f"Saat {d.hour}",
                    d.decision_name,
                    f"{d.before_metrics['hourly_capacity']:.0f} ad/sa",
                    f"{d.after_metrics['hourly_capacity']:.0f} ad/sa",
                    f"%{d.before_metrics['machine_availability_pct']:.1f}",
                    f"%{d.after_metrics['machine_availability_pct']:.1f}",
                    self.simulator.evaluate_decision_impact(d)["verdict"],
                )
                for d in decisions
            ]
        )
