"""Main desktop application window with 9-page navigation and simulation timer."""

from tkinter import messagebox
from typing import Any, Dict, Optional

import customtkinter as ctk

from app.dashboard.ai_page import AiAssistantPage
from app.dashboard.incidents_page import IncidentsPage
from app.dashboard.inventory_page import InventoryPage
from app.dashboard.machine_page import MachinePage
from app.dashboard.main_dashboard import MainDashboardPage
from app.dashboard.production_page import ProductionPage
from app.dashboard.quality_page import QualityPage
from app.dashboard.reports_page import ReportsPage
from app.dashboard.settings_page import SettingsPage
from app.dashboard.theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_HOVER,
    BG_APP,
    BG_CARD,
    BG_SIDEBAR,
    BORDER_SUBTLE,
    FONT_BODY,
    FONT_SMALL,
    FONT_SUBTITLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from app.simulation.factory import FactorySimulator


class SmartFactoryApp(ctk.CTk):
    """Top-level CustomTkinter desktop window for the AI Smart Factory Simulator."""

    NAV_ITEMS = [
        ("ana_panel", "🏠  Ana Panel"),
        ("uretim", "⚙  Üretim Yönetimi"),
        ("makineler", "🔧  Makine Takibi"),
        ("stok", "📦  Stok Yönetimi"),
        ("kalite", "✅  Kalite Kontrol"),
        ("olaylar", "⚠  Arıza ve Olaylar"),
        ("ai", "🤖  AI Asistanı"),
        ("raporlar", "📊  Raporlar"),
        ("ayarlar", "🛠  Ayarlar"),
    ]

    def __init__(self, simulator: Optional[FactorySimulator] = None) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.simulator = simulator or FactorySimulator()
        self._after_job: Optional[str] = None
        self._current_page_key: str = "ana_panel"

        self.title("AI Akıllı Fabrika Simülatörü — Otomobil Koltuk Mekanizması Montajı")
        self.geometry("1380x840")
        self.minsize(1150, 720)
        self.configure(fg_color=BG_APP)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_sidebar()
        self._build_topbar()
        self._build_pages()

        self.select_page("ana_panel")
        self.refresh_all_views()

    def _build_sidebar(self) -> None:
        self.sidebar = ctk.CTkFrame(
            self,
            width=230,
            fg_color=BG_SIDEBAR,
            corner_radius=0,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)

        ctk.CTkLabel(
            self.sidebar,
            text="AKILLI FABRİKA",
            font=("Segoe UI", 17, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(padx=16, pady=(18, 2), anchor="w")
        ctk.CTkLabel(
            self.sidebar,
            text="Koltuk Mekanizması Hattı",
            font=FONT_SMALL,
            text_color=TEXT_SECONDARY,
        ).pack(padx=16, pady=(0, 16), anchor="w")

        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        for key, label in self.NAV_ITEMS:
            btn = ctk.CTkButton(
                self.sidebar,
                text=label,
                anchor="w",
                height=38,
                corner_radius=8,
                font=FONT_BODY,
                fg_color="transparent",
                hover_color=BG_CARD,
                text_color=TEXT_PRIMARY,
                command=lambda k=key: self.select_page(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[key] = btn

    def _build_topbar(self) -> None:
        self.topbar = ctk.CTkFrame(
            self,
            height=58,
            fg_color=BG_SIDEBAR,
            corner_radius=0,
            border_width=1,
            border_color=BORDER_SUBTLE,
        )
        self.topbar.grid(row=0, column=1, sticky="ew")

        self.clock_label = ctk.CTkLabel(
            self.topbar,
            text="Simülasyon Saati: 0 / 8",
            font=FONT_SUBTITLE,
            text_color=TEXT_PRIMARY,
        )
        self.clock_label.pack(side="left", padx=18, pady=12)

        self.sim_status_label = ctk.CTkLabel(
            self.topbar,
            text="● Hazır",
            font=FONT_BODY,
            text_color=TEXT_SECONDARY,
        )
        self.sim_status_label.pack(side="left", padx=8)

        controls = ctk.CTkFrame(self.topbar, fg_color="transparent")
        controls.pack(side="right", padx=16, pady=10)

        ctk.CTkButton(controls, text="▶ Başlat", width=92, fg_color=STATUS_GREEN, command=self.start_simulation).pack(side="left", padx=4)
        ctk.CTkButton(controls, text="⏸ Duraklat", width=96, fg_color=STATUS_AMBER, text_color="#000000", command=self.pause_simulation).pack(side="left", padx=4)
        ctk.CTkButton(controls, text="⏭ +1 Saat", width=96, fg_color=ACCENT_BLUE, hover_color=ACCENT_BLUE_HOVER, command=self.step_simulation).pack(side="left", padx=4)
        ctk.CTkButton(controls, text="↺ Sıfırla", width=88, fg_color=STATUS_RED, command=self.reset_simulation).pack(side="left", padx=4)

    def _build_pages(self) -> None:
        self.content_container = ctk.CTkFrame(self, fg_color=BG_APP, corner_radius=0)
        self.content_container.grid(row=1, column=1, sticky="nsew")
        self.content_container.grid_rowconfigure(0, weight=1)
        self.content_container.grid_columnconfigure(0, weight=1)

        self.pages: Dict[str, Any] = {
            "ana_panel": MainDashboardPage(
                self.content_container, self.simulator, on_navigate=self.select_page
            ),
            "uretim": ProductionPage(
                self.content_container,
                self.simulator,
                on_start=self.start_simulation,
                on_pause=self.pause_simulation,
                on_resume=self.resume_simulation,
                on_step=self.step_simulation,
                on_reset=self.reset_simulation,
                on_state_changed=self.refresh_all_views,
            ),
            "makineler": MachinePage(
                self.content_container,
                self.simulator,
                on_state_changed=self.refresh_all_views,
            ),
            "stok": InventoryPage(
                self.content_container,
                self.simulator,
                on_state_changed=self.refresh_all_views,
            ),
            "kalite": QualityPage(
                self.content_container,
                self.simulator,
                on_state_changed=self.refresh_all_views,
            ),
            "olaylar": IncidentsPage(
                self.content_container,
                self.simulator,
                on_state_changed=self.refresh_all_views,
            ),
            "ai": AiAssistantPage(
                self.content_container,
                self.simulator,
                on_state_changed=self.refresh_all_views,
            ),
            "raporlar": ReportsPage(self.content_container, self.simulator),
            "ayarlar": SettingsPage(
                self.content_container,
                self.simulator,
                on_state_changed=self.refresh_all_views,
                on_reset=self.reset_simulation,
            ),
        }

        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

    def select_page(self, page_key: str) -> None:
        """Switch visible content page and highlight active sidebar button.

        BUG FIX: the old code used page.tkraise(). For CTkScrollableFrame pages,
        tkraise() raises an inner widget instead of the outer frame, so the page that
        was created last ("Ayarlar") always stayed on top. Now every page is hidden
        with grid_remove() and only the selected page is shown again with grid().
        This does not depend on stacking order, so it works for every page type.
        """
        if page_key not in self.pages:
            return
        self._current_page_key = page_key
        for key, btn in self.nav_buttons.items():
            btn.configure(fg_color=ACCENT_BLUE if key == page_key else "transparent")
        for page in self.pages.values():
            page.grid_remove()          # hide (grid options are remembered)
        selected = self.pages[page_key]
        selected.grid()                 # show again using the remembered options
        selected.refresh()

    def refresh_all_views(self) -> None:
        """Update topbar clock, status indicator, and active page."""
        s = self.simulator.settings
        self.clock_label.configure(
            text=f"Simülasyon Saati: {s.current_hour} / {s.shift_hours}  |  Kapasite: {self.simulator.get_current_hourly_capacity():.0f} ad/sa"
        )
        if self.simulator.is_running and not self.simulator.is_paused:
            self.sim_status_label.configure(text="● Çalışıyor", text_color=STATUS_GREEN)
        elif self.simulator.is_paused:
            self.sim_status_label.configure(text="● Duraklatıldı", text_color=STATUS_AMBER)
        else:
            self.sim_status_label.configure(text="● Hazır", text_color=TEXT_SECONDARY)

        self.pages[self._current_page_key].refresh()

    def start_simulation(self) -> None:
        """Start automatic hourly simulation ticks."""
        self.simulator.start()
        self.refresh_all_views()
        self._schedule_next_tick()

    def pause_simulation(self) -> None:
        """Pause automatic simulation playback."""
        self.simulator.pause()
        self._cancel_tick()
        self.refresh_all_views()

    def resume_simulation(self) -> None:
        """Resume paused automatic playback."""
        if not self.simulator.is_running:
            self.start_simulation()
            return
        self.simulator.resume()
        self.refresh_all_views()
        self._schedule_next_tick()

    def step_simulation(self) -> None:
        """Advance simulation by one hour immediately."""
        self.simulator.step_one_hour()
        self.refresh_all_views()

    def reset_simulation(self) -> None:
        """Confirm and reset factory simulation back to initial state."""
        if not messagebox.askyesno(
            "Fabrikayı Sıfırla",
            "Tüm simülasyon verileri başlangıç durumuna döndürülecek. Onaylıyor musunuz?",
        ):
            return
        self._cancel_tick()
        self.simulator.reset()
        self.refresh_all_views()

    def _cancel_tick(self) -> None:
        if self._after_job is not None:
            self.after_cancel(self._after_job)
            self._after_job = None

    def _schedule_next_tick(self) -> None:
        self._cancel_tick()
        if self.simulator.is_running and not self.simulator.is_paused:
            self._after_job = self.after(
                self.simulator.settings.simulation_tick_ms, self._on_timer_tick
            )

    def _on_timer_tick(self) -> None:
        if self.simulator.is_running and not self.simulator.is_paused:
            self.simulator.step_one_hour()
            self.refresh_all_views()
            self._schedule_next_tick()


def run_app() -> None:
    """Launch the AI Smart Factory Simulator desktop application."""
    app = SmartFactoryApp()
    app.mainloop()