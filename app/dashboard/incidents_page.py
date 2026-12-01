"""Factory Incidents and Problem Simulation page (Arıza ve Olaylar)."""

from tkinter import messagebox
from typing import Any, Callable

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    FONT_BODY,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from app.dashboard.widgets import DataTable, SectionHeader, create_card_container
from app.simulation.factory import FactorySimulator


class IncidentsPage(ctk.CTkScrollableFrame):
    """Allows triggering classroom incident scenarios A–E and managing the event log."""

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
            title="Arıza ve Olaylar — Problem Simülasyonu",
            subtitle="Canlı demo için tekil veya çoklu fabrika problemleri oluşturun ve etkilerini gözlemleyin",
        ).pack(fill="x", padx=16, pady=(12, 8))

        # Scenario buttons card
        scen_card = create_card_container(self, "Problem Senaryoları (Senaryo A – E)")
        scen_card.pack(fill="x", padx=16, pady=(0, 12))

        grid = ctk.CTkFrame(scen_card, fg_color="transparent")
        grid.pack(fill="x", padx=14, pady=(0, 12))
        grid.grid_columnconfigure((0, 1, 2), weight=1)

        scenarios = [
            (
                "Senaryo A: Montaj Makinesi Arızası",
                "MAK-02 ani arıza ile durur, kapasite düşer.",
                STATUS_RED,
                lambda: self.simulator.trigger_scenario_machine_failure("MAK-02"),
            ),
            (
                "Senaryo B: Metal İskelet Stok Darboğazı",
                "Metal iskelet stoğu 30 adede düşer.",
                STATUS_AMBER,
                lambda: self.simulator.trigger_scenario_material_shortage("MAT-01", 30.0),
            ),
            (
                "Senaryo C: Yüksek Hata Oranı (%18)",
                "Kalite hata oranı %18'e yükselir.",
                STATUS_RED,
                lambda: self.simulator.trigger_scenario_high_defect_rate(0.18),
            ),
            (
                "Senaryo D: Tedarikçi Gecikmesi (+3 sa)",
                "Metal iskelet sevkiyatı 3 saat gecikir.",
                STATUS_AMBER,
                lambda: self.simulator.trigger_scenario_supplier_delay("MAT-01", 3),
            ),
            (
                "Senaryo E: Çoklu Problem (A+B+C)",
                "Makine arızası, stok darboğazı ve hata artışı birlikte.",
                STATUS_RED,
                self.simulator.trigger_scenario_multiple_problems,
            ),
        ]

        for idx, (title, desc, color, action) in enumerate(scenarios):
            box = ctk.CTkFrame(grid, fg_color="#162032", corner_radius=8)
            box.grid(row=idx // 3, column=idx % 3, sticky="nsew", padx=5, pady=5)
            ctk.CTkLabel(box, text=title, font=FONT_SUBTITLE, text_color=TEXT_PRIMARY, anchor="w").pack(fill="x", padx=10, pady=(8, 2))
            ctk.CTkLabel(box, text=desc, font=FONT_BODY, text_color=TEXT_SECONDARY, anchor="w", wraplength=280, justify="left").pack(fill="x", padx=10, pady=(0, 8))
            ctk.CTkButton(
                box,
                text="Senaryoyu Başlat",
                fg_color=color,
                text_color="#000000" if color == STATUS_AMBER else "#FFFFFF",
                command=lambda fn=action: self._trigger(fn),
            ).pack(fill="x", padx=10, pady=(0, 10))

        # Event Log Table + Resolve Selected Button
        log_header = ctk.CTkFrame(self, fg_color="transparent")
        log_header.pack(fill="x", padx=16, pady=(4, 4))
        ctk.CTkLabel(log_header, text="Olay Kaydı (Event Log)", font=FONT_SUBTITLE, text_color=TEXT_PRIMARY).pack(side="left")
        ctk.CTkButton(
            log_header,
            text="✓ Seçili Olayı Çözüldü İşaretle",
            fg_color=STATUS_GREEN,
            width=220,
            command=self._resolve_selected,
        ).pack(side="right")

        self.log_table = DataTable(
            self,
            columns=[
                ("id", "Olay ID", 85),
                ("title", "Olay Adı", 200),
                ("type", "Olay Türü", 145),
                ("start", "Başlangıç", 85),
                ("stage", "Etkilenen Aşama", 145),
                ("status", "Durum", 85),
                ("res", "Çözüm Saati", 95),
                ("details", "Detay", 260),
            ],
            height=8,
        )
        self.log_table.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def _trigger(self, fn: Callable[[], Any]) -> None:
        fn()
        self.on_state_changed()

    def _resolve_selected(self) -> None:
        selected = self.log_table.get_selected_values()
        if not selected:
            messagebox.showinfo("Bilgi", "Lütfen tablodan çözülecek olayı seçin.")
            return
        self.simulator.resolve_incident(selected[0])
        self.on_state_changed()

    def refresh(self) -> None:
        """Reload event log rows."""
        self.log_table.set_rows(
            [
                (
                    inc.incident_id,
                    inc.title,
                    inc.incident_type,
                    f"Saat {inc.start_hour}",
                    inc.affected_stage,
                    inc.status,
                    f"Saat {inc.resolution_hour}" if inc.resolution_hour is not None else "-",
                    inc.details,
                )
                for inc in self.simulator.get_incident_log()
            ]
        )
