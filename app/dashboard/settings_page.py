"""Settings page (Ayarlar) for factory configuration and simulation parameters."""

from tkinter import messagebox
from typing import Any, Callable

import customtkinter as ctk

from app.dashboard.theme import (
    ACCENT_BLUE,
    FONT_BODY,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from app.dashboard.widgets import SectionHeader, create_card_container
from app.simulation.factory import FactorySimulator


class SettingsPage(ctk.CTkScrollableFrame):
    """Configures daily targets, simulation clock speed, seed, and reset."""

    def __init__(
        self,
        master: Any,
        simulator: FactorySimulator,
        on_state_changed: Callable[[], None],
        on_reset: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color="transparent")
        self.simulator = simulator
        self.on_state_changed = on_state_changed
        self.on_reset = on_reset

        SectionHeader(
            self,
            title="Ayarlar",
            subtitle="Fabrika hedefleri, simülasyon hızı ve varsayılan fabrika sıfırlama",
        ).pack(fill="x", padx=16, pady=(12, 8))

        card = create_card_container(self, "Simülasyon ve Fabrika Parametreleri")
        card.pack(fill="x", padx=16, pady=(0, 12))

        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=14, pady=(0, 14))
        form.grid_columnconfigure(1, weight=1)

        fields = [
            ("Günlük Üretim Hedefi (adet):", "target"),
            ("Vardiya Süresi (saat):", "shift"),
            ("Otomatik İlerleme Hızı (ms):", "tick"),
            ("Hatalı Ürün Birim Maliyeti (TL):", "defect_cost"),
            ("Tekrarlanabilirlik Tohumu (Seed):", "seed"),
        ]
        self.entries = {}
        for row_idx, (label_text, key) in enumerate(fields):
            ctk.CTkLabel(
                form, text=label_text, font=FONT_BODY, text_color=TEXT_SECONDARY, anchor="w"
            ).grid(row=row_idx, column=0, sticky="w", padx=(0, 16), pady=6)
            entry = ctk.CTkEntry(form, width=180)
            entry.grid(row=row_idx, column=1, sticky="w", pady=6)
            self.entries[key] = entry

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkButton(btn_row, text="💾 Ayarları Kaydet", fg_color=ACCENT_BLUE, width=160, command=self._save).pack(side="left", padx=(0, 10))
        ctk.CTkButton(btn_row, text="↺ Fabrikayı Başlangıca Sıfırla", fg_color=STATUS_RED, width=220, command=self.on_reset).pack(side="left")

        note_card = create_card_container(self, "Endüstri Mühendisliği Varsayımları Hakkında")
        note_card.pack(fill="x", padx=16, pady=(0, 16))
        ctk.CTkLabel(
            note_card,
            text=(
                "• Simülasyondaki saatlik kapasite (60 ad/saat), işlem süreleri, BOM tüketim katsayıları "
                "ve birim maliyetler eğitim amaçlı basitleştirilmiş varsayımlardır.\n"
                "• 1 simülasyon saati, gerçek dünya saatinden bağımsız olarak 1 saatlik fabrika operasyonunu temsil eder.\n"
                "• Aynı başlangıç ayarları ve Tohum (Seed) değeri ile aynı senaryo tekrar çalıştırıldığında tutarlı sonuçlar üretilir."
            ),
            font=FONT_BODY,
            text_color=TEXT_PRIMARY,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 12))

    def _save(self) -> None:
        try:
            target = int(self.entries["target"].get().strip())
            shift = int(self.entries["shift"].get().strip())
            tick = int(self.entries["tick"].get().strip())
            defect_cost = float(self.entries["defect_cost"].get().strip())
            seed = int(self.entries["seed"].get().strip())

            if target <= 0 or shift <= 0 or defect_cost < 0:
                raise ValueError("Hedef ve vardiya süresi pozitif olmalıdır.")

            self.simulator.settings.daily_target = target
            self.simulator.settings.shift_hours = shift
            self.simulator.settings.defect_unit_cost = defect_cost
            self.simulator.settings.random_seed = seed
            self.simulator.set_simulation_tick_ms(tick)
            self.on_state_changed()
            messagebox.showinfo("Kaydedildi", "Fabrika ve simülasyon ayarları güncellendi.")
        except ValueError as exc:
            messagebox.showwarning("Geçersiz Giriş", str(exc))

    def refresh(self) -> None:
        """Populate input fields from current settings."""
        s = self.simulator.settings
        values = {
            "target": str(s.daily_target),
            "shift": str(s.shift_hours),
            "tick": str(s.simulation_tick_ms),
            "defect_cost": f"{s.defect_unit_cost:.0f}",
            "seed": str(s.random_seed),
        }
        for key, val in values.items():
            entry = self.entries[key]
            if self.focus_get() == entry._entry:
                continue
            entry.delete(0, "end")
            entry.insert(0, val)
