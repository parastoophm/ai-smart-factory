from app.web.ui_polish import apply_industrial_polish

import streamlit as st

from app.web.extras import render_controls

from app.web.pages.ana_panel import render_ana_panel
from app.web.pages.ayarlar import render_ayarlar
from app.web.pages.proje_analizi import render_proje_analizi
from app.web.pages.calisanlar import render_calisanlar
from app.web.pages.fabrika_parametreleri import render_fabrika_parametreleri
from app.web.pages.kalite import render_kalite_kontrol
from app.web.pages.makineler import render_makine_takibi
from app.web.pages.mamul_deposu import render_mamul_deposu
from app.web.pages.olaylar import render_ariza_ve_olaylar
from app.web.pages.raporlar import render_raporlar
from app.web.pages.cikti_analizi import render_cikti_analizi
from app.web.pages.satinalma import render_satinalma_tedarik
from app.web.pages.senaryolar import render_senaryo_analizi
from app.web.pages.stok import render_stok_yonetimi
from app.web.pages.uretim import render_uretim_yonetimi
from app.web.session import (
    format_simulation_clock,
    get_simulator,
    reset_web_simulator,
)
from app.web.theme import (
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_SECONDARY,
    inject_industrial_css,
)


NAV_PAGES = [
    ("🏠  Ana Panel", "Ana Panel", render_ana_panel),
    ("🏭  Fabrika Parametreleri", "Fabrika Parametreleri", render_fabrika_parametreleri),
    ("⚙  Üretim Yönetimi", "Üretim Yönetimi", render_uretim_yonetimi),
    ("🔧  Makine Takibi", "Makine Takibi", render_makine_takibi),
    ("👷  Çalışanlar", "Çalışanlar", render_calisanlar),
    ("📦  Stok Yönetimi", "Stok Yönetimi", render_stok_yonetimi),
    ("🛒  Satın Alma ve Tedarik", "Satın Alma ve Tedarik", render_satinalma_tedarik),
    ("🚚  Mamül Deposu ve Sevkiyat", "Mamül Deposu ve Sevkiyat", render_mamul_deposu),
    ("✅  Kalite Kontrol", "Kalite Kontrol", render_kalite_kontrol),
    ("⚠  Arıza ve Olaylar", "Arıza ve Olaylar", render_ariza_ve_olaylar),
    ("🔬  Senaryo Analizi", "Senaryo Analizi", render_senaryo_analizi),
    ("📊  Raporlar", "Raporlar", render_raporlar),
    ("📈  Çıktı Analizi", "Çıktı Analizi", render_cikti_analizi),
    ("🎓  Proje Analizi", "Proje Analizi", render_proje_analizi),
    ("🛠  Ayarlar", "Ayarlar", render_ayarlar),
]


def _render_sidebar() -> str:
    """Render sidebar navigation for all application sections."""
    with st.sidebar:
        st.markdown("## AKILLI FABRİKA")
        st.caption("Koltuk Mekanizması Montaj Hattı")
        st.divider()

        current = st.session_state.get("active_page", "Ana Panel")
        for label, key, _renderer in NAV_PAGES:
            btn_type = "primary" if current == key else "secondary"
            if st.button(label, key=f"nav_{key}", width="stretch", type=btn_type):
                st.session_state["active_page"] = key
                st.rerun()

        st.divider()
        st.caption("Endüstri Mühendisliği Karar Destek Sistemi")
    return st.session_state.get("active_page", "Ana Panel")


def _render_topbar(simulator) -> None:
    """Render top simulation clock, engine-derived capacity, and playback buttons."""
    clock_text = format_simulation_clock(simulator)
    capacity = simulator.get_current_hourly_capacity()
    is_running = st.session_state.get("auto_running", False)
    is_paused = st.session_state.get("auto_paused", False)

    if is_running and not is_paused:
        status_html = f'<span style="color:{STATUS_GREEN}; font-weight:600;">● Çalışıyor</span>'
    elif is_paused:
        status_html = f'<span style="color:{STATUS_AMBER}; font-weight:600;">● Duraklatıldı</span>'
    else:
        status_html = f'<span style="color:{TEXT_SECONDARY}; font-weight:600;">● Hazır</span>'
    if not simulator.factory_open:
        status_html += f' &nbsp;|&nbsp; <span style="color:{STATUS_RED}; font-weight:700;">🔒 FABRİKA KAPALI</span>'

    with st.container():
        left, right = st.columns([2.2, 2.8])
        with left:
            st.markdown(
                f'<div class="factory-topbar">'
                f'<strong>{clock_text}</strong> &nbsp;|&nbsp; '
                f'Hat Kapasitesi: <strong>{capacity:.0f} ad/sa</strong> &nbsp;|&nbsp; {status_html}'
                f"</div>",
                unsafe_allow_html=True,
            )
        with right:
            b1, b2, b3, b4, b5 = st.columns(5)
            if b1.button("▶ Başlat", width="stretch", key="top_start"):
                st.session_state["auto_running"] = True
                st.session_state["auto_paused"] = False
                st.rerun()
            if b2.button("⏸ Duraklat", width="stretch", key="top_pause"):
                st.session_state["auto_paused"] = True
                st.rerun()
            if b3.button("⏭ +1 Saat", width="stretch", type="primary", key="top_step", disabled=simulator.limit_reached()):
                simulator.step_one_hour()
                st.rerun()
            if b4.button("↺ Sıfırla", width="stretch", key="top_reset"):
                reset_web_simulator()
                st.rerun()
            if simulator.factory_open:
                if b5.button("🔒 Kapat", width="stretch", key="top_factory", help="Fabrikayı kapatır: üretim durur, saat işler."):
                    simulator.close_factory()
                    st.rerun()
            elif b5.button("🔓 Aç", width="stretch", type="primary", key="top_factory", help="Fabrikayı yeniden açar."):
                simulator.open_factory()
                st.rerun()


def main() -> None:
    """Configure and render the Streamlit Smart Factory Simulator application."""
    st.set_page_config(
        page_title="Akıllı Fabrika Simülatörü",
        page_icon="🏭",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_industrial_css()
    apply_industrial_polish()

    simulator = get_simulator()
    active_key = _render_sidebar()
    _render_topbar(simulator)
    render_controls(simulator)

    # Her sayfa kendi kabında çizilir; önceki sayfanın grafikleri yeni sayfada kalmaz.
    page_slot = st.empty()
    for index, (_label, key, renderer) in enumerate(NAV_PAGES):
        if key == active_key:
            with page_slot.container(key=f"page_{index}"):
                renderer(simulator)
            break

    if st.session_state.get("auto_running", False) and not st.session_state.get("auto_paused", False):
        interval_sec = max(0.3, simulator.settings.simulation_tick_ms / 1000.0)

        @st.fragment(run_every=interval_sec)
        def _auto_tick() -> None:
            if st.session_state.get("auto_running", False) and not st.session_state.get("auto_paused", False):
                if simulator.limit_reached():
                    st.session_state["auto_running"] = False
                    st.rerun(scope="app")
                simulator.step_one_hour()
                st.rerun(scope="app")

        _auto_tick()


if __name__ == "__main__":
    main()
