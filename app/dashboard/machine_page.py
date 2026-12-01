"""Machine Monitoring page (Makine Takibi)."""

from tkinter import messagebox
from typing import Any, Callable, List, Optional

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    FONT_BODY,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    STATUS_SLATE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    get_status_color,
)
from app.dashboard.widgets import DataTable, SectionHeader, create_card_container
from app.simulation.factory import FactorySimulator


class MachinePage(ctk.CTkScrollableFrame):
    """Displays all 5 virtual machines with detailed monitoring and control actions."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_state_changed: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_state_changed = on_state_changed
        self.selected_machine_id: str = "MAK-02"

        SectionHeader(
            self,
            title="Makine Takibi",
            subtitle="Makine durumları, kullanım oranları, duruş süreleri ve bakım yönetimi",
        ).pack(fill="x", padx=16, pady=(12, 8))

        self.table = DataTable(
            self,
            columns=[
                ("id", "Makine ID", 95),
                ("name", "Makine Adı", 220),
                ("stage", "Üretim Aşaması", 155),
                ("status", "Durum", 105),
                ("cap", "Kapasite (ad/sa)", 125),
                ("util", "Kullanım (%)", 105),
                ("op_hr", "Çalışma (sa)", 100),
                ("dt_hr", "Duruş (sa)", 95),
                ("maint", "Bakım Durumu", 150),
            ],
            height=6,
            on_select=self._on_row_select,
        )
        self.table.pack(fill="x", padx=16, pady=(0, 12))

        # Selected Machine Details & Actions Card
        detail_card = create_card_container(self, "Seçili Makine Detayı ve Müdahale")
        detail_card.pack(fill="x", padx=16, pady=(0, 16))

        self.detail_label = ctk.CTkLabel(
            detail_card,
            text="",
            font=FONT_BODY,
            text_color=TEXT_PRIMARY,
            justify="left",
            anchor="w",
        )
        self.detail_label.pack(fill="x", padx=14, pady=(0, 10))

        self.status_badge = ctk.CTkLabel(
            detail_card,
            text="Durum: Çalışıyor",
            font=FONT_SUBTITLE,
            text_color=STATUS_GREEN,
            anchor="w",
        )
        self.status_badge.pack(fill="x", padx=14, pady=(0, 10))

        actions = ctk.CTkFrame(detail_card, fg_color="transparent")
        actions.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkButton(actions, text="▶ Başlat", fg_color=STATUS_GREEN, width=120, command=self._start).pack(side="left", padx=(0, 6))
        ctk.CTkButton(actions, text="⏹ Durdur (Bekleme)", fg_color=STATUS_SLATE, width=140, command=self._stop).pack(side="left", padx=(0, 6))
        ctk.CTkButton(actions, text="⚠ Arıza Oluştur", fg_color=STATUS_RED, width=130, command=self._fail).pack(side="left", padx=(0, 6))
        ctk.CTkButton(actions, text="🔧 Onar", fg_color=ACCENT_BLUE, width=120, command=self._repair).pack(side="left", padx=(0, 14))

        ctk.CTkLabel(actions, text="Bakım Saati (isteğe bağlı):", font=FONT_BODY, text_color=TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.maint_hour_entry = ctk.CTkEntry(actions, width=70, placeholder_text="Hemen")
        self.maint_hour_entry.pack(side="left", padx=(0, 6))
        ctk.CTkButton(actions, text="🛠 Bakım Planla", fg_color=STATUS_AMBER, text_color="#000000", width=130, command=self._schedule_maint).pack(side="left")

    def _on_row_select(self, values: List[str]) -> None:
        if values:
            self.selected_machine_id = values[0]
            self._refresh_detail_panel()

    def _run_action(self, fn: Callable[[], Any]) -> None:
        try:
            fn()
            self.on_state_changed()
        except ValueError as exc:
            messagebox.showwarning("Uyarı", str(exc))

    def _start(self) -> None:
        self._run_action(lambda: self.simulator.start_machine(self.selected_machine_id))

    def _stop(self) -> None:
        self._run_action(lambda: self.simulator.stop_machine(self.selected_machine_id))

    def _fail(self) -> None:
        self._run_action(
            lambda: self.simulator.trigger_scenario_machine_failure(self.selected_machine_id)
        )

    def _repair(self) -> None:
        self._run_action(lambda: self.simulator.repair_machine(self.selected_machine_id))

    def _schedule_maint(self) -> None:
        raw = self.maint_hour_entry.get().strip()
        target_hour: Optional[int] = None
        if raw:
            try:
                target_hour = int(raw)
            except ValueError:
                messagebox.showwarning("Geçersiz Giriş", "Bakım saati tam sayı olmalıdır.")
                return
        self._run_action(
            lambda: self.simulator.schedule_machine_maintenance(
                self.selected_machine_id, target_hour=target_hour
            )
        )

    def _refresh_detail_panel(self) -> None:
        try:
            d = self.simulator.get_machine_details(self.selected_machine_id)
        except ValueError:
            return
        self.detail_label.configure(
            text=(
                f"Makine: {d['machine_id']} — {d['name']}  |  Aşama: {d['stage_name']}\n"
                f"Kapasite: {d['capacity_per_hour']:.0f} ad/sa  |  Anlık Kullanım: %{d['current_utilization']:.1f}  |  "
                f"Çalışma: {d['operating_hours']:.1f} sa  |  Duruş: {d['downtime_hours']:.1f} sa\n"
                f"Saatlik İşletme Maliyeti: {d['hourly_operating_cost']:.0f} TL  |  Bakım: {d['maintenance_status']}"
            )
        )
        self.status_badge.configure(
            text=f"Durum: {d['status']}",
            text_color=get_status_color(d["status"]),
        )

    def refresh(self) -> None:
        """Reload machine table and detail panel."""
        details = self.simulator.get_all_machine_details()
        self.table.set_rows(
            [
                (
                    d["machine_id"],
                    d["name"],
                    d["stage_name"],
                    d["status"],
                    f"{d['capacity_per_hour']:.0f}",
                    f"%{d['current_utilization']:.1f}",
                    f"{d['operating_hours']:.1f}",
                    f"{d['downtime_hours']:.1f}",
                    d["maintenance_status"],
                )
                for d in details
            ]
        )
        self._refresh_detail_panel()
