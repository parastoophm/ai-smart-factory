"""Inventory Management page (Stok Yönetimi)."""

from tkinter import messagebox
from typing import Any, Callable, List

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
from app.simulation.factory import FactorySimulator


class InventoryPage(ctk.CTkScrollableFrame):
    """Manages raw materials, stock additions, supplier delays, and movement logs."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_state_changed: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_state_changed = on_state_changed
        self.selected_material_id: str = "MAT-01"

        SectionHeader(
            self,
            title="Stok Yönetimi",
            subtitle="Hammadde seviyeleri, kritik stok uyarıları, tedarik gecikmeleri ve hareket geçmişi",
        ).pack(fill="x", padx=16, pady=(12, 8))

        # Warnings box
        self.warning_frame = ctk.CTkFrame(
            self,
            fg_color=BG_CARD,
            corner_radius=8,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.warning_frame.pack(fill="x", padx=16, pady=(0, 10))
        self.warning_label = ctk.CTkLabel(
            self.warning_frame,
            text="Tüm hammaddeler güvenli stok seviyesinde.",
            font=FONT_BODY,
            text_color=STATUS_GREEN,
            justify="left",
            anchor="w",
        )
        self.warning_label.pack(fill="x", padx=14, pady=8)

        # Materials Table
        self.materials_table = DataTable(
            self,
            columns=[
                ("id", "Kod", 80),
                ("name", "Malzeme Adı", 180),
                ("stock", "Mevcut Stok", 110),
                ("min", "Minimum Stok", 110),
                ("unit", "Birim", 75),
                ("cost", "Birim Maliyet", 110),
                ("bom", "Ürün Tüketimi", 115),
                ("status", "Stok Durumu", 110),
                ("eta", "Beklenen Teslimat", 170),
            ],
            height=5,
            on_select=self._on_select_material,
        )
        self.materials_table.pack(fill="x", padx=16, pady=(0, 10))

        # Stock Actions Card
        action_card = create_card_container(self, "Stok İşlemleri ve Tedarik Simülasyonu")
        action_card.pack(fill="x", padx=16, pady=(0, 10))

        row = ctk.CTkFrame(action_card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(row, text="Seçili Malzeme:", font=FONT_BODY, text_color=TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.material_var = ctk.StringVar(value="MAT-01 - Metal iskelet")
        self.material_menu = ctk.CTkOptionMenu(
            row,
            values=[f"{m.material_id} - {m.name}" for m in self.simulator.materials],
            variable=self.material_var,
            command=self._on_dropdown_change,
            width=210,
        )
        self.material_menu.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(row, text="Miktar:", font=FONT_BODY, text_color=TEXT_SECONDARY).pack(side="left", padx=(0, 6))
        self.qty_entry = ctk.CTkEntry(row, width=90)
        self.qty_entry.insert(0, "200")
        self.qty_entry.pack(side="left", padx=(0, 8))

        ctk.CTkButton(row, text="+ Stok Ekle", fg_color=STATUS_GREEN, width=120, command=self._add_stock).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="🚚 Tedarik Gecikmesi (2 sa)", fg_color=STATUS_AMBER, text_color="#000000", width=190, command=self._simulate_delay).pack(side="left")

        # Movements table
        ctk.CTkLabel(self, text="Son Stok Hareketleri", font=FONT_SUBTITLE, text_color=TEXT_PRIMARY, anchor="w").pack(fill="x", padx=16, pady=(4, 4))
        self.movements_table = DataTable(
            self,
            columns=[
                ("hour", "Saat", 70),
                ("mat", "Malzeme", 170),
                ("type", "Hareket Türü", 160),
                ("qty", "Miktar Değişimi", 130),
                ("note", "Açıklama", 380),
            ],
            height=6,
        )
        self.movements_table.pack(fill="x", padx=16, pady=(0, 16))

    def _on_select_material(self, values: List[str]) -> None:
        if values:
            self.selected_material_id = values[0]
            self.material_var.set(f"{values[0]} - {values[1]}")

    def _on_dropdown_change(self, choice: str) -> None:
        self.selected_material_id = choice.split(" - ")[0]

    def _add_stock(self) -> None:
        try:
            qty = float(self.qty_entry.get().strip())
            self.simulator.add_material_stock(self.selected_material_id, qty)
            self.on_state_changed()
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Miktar", str(exc))

    def _simulate_delay(self) -> None:
        try:
            self.simulator.trigger_scenario_supplier_delay(
                self.selected_material_id, delay_hours=2
            )
            self.on_state_changed()
        except ValueError as exc:
            messagebox.showwarning("Uyarı", str(exc))

    def refresh(self) -> None:
        """Reload inventory rows, warnings, and recent stock movements."""
        warnings = self.simulator.get_stock_warnings()
        if warnings:
            self.warning_label.configure(text="\n".join(warnings), text_color=STATUS_RED)
            self.warning_frame.configure(border_color=STATUS_RED)
        else:
            self.warning_label.configure(
                text="Tüm hammaddeler güvenli stok seviyesinde.", text_color=STATUS_GREEN
            )
            self.warning_frame.configure(border_color=BORDER_SUBTLE)

        rows = []
        for item in self.simulator.get_inventory_summary():
            if item["pending_delivery_qty"] > 0:
                eta_text = (
                    f"{item['pending_delivery_qty']:.0f} {item['unit']} "
                    f"(Saat {item['delivery_eta_hour']}"
                    f"{' - Gecikmeli' if item['delivery_delayed'] else ''})"
                )
            else:
                eta_text = "-"
            rows.append(
                (
                    item["material_id"],
                    item["name"],
                    f"{item['current_stock']:.0f}",
                    f"{item['min_stock']:.0f}",
                    item["unit"],
                    f"{item['unit_cost']:.0f} TL",
                    f"{item['consumption_per_unit']:g}",
                    item["stock_status"],
                    eta_text,
                )
            )
        self.materials_table.set_rows(rows)

        movements = self.simulator.get_stock_movements(limit=40)
        self.movements_table.set_rows(
            [
                (
                    f"Saat {mv.hour}",
                    mv.material_name,
                    mv.movement_type,
                    f"{mv.change_qty:+.0f}",
                    mv.note,
                )
                for mv in movements
            ]
        )
