"""Canlı fabrika ekleri: üretim takibi, uyarıdan sayfaya geçiş, gerçek hayat sorunları, elektrik."""
import streamlit as st

from app.simulation.factory import PROBLEM_FACTORS as PROBLEMS

HOUR_LIMITS = {"Sınırsız": 0, "8 saat (1 vardiya)": 8, "16 saat (2 vardiya)": 16,
               "24 saat": 24, "40 saat (5 vardiya)": 40, "80 saat": 80}
SPEEDS = {"Yavaş": 3000, "Normal": 1500, "Hızlı": 700, "Çok hızlı": 250}


def go_to(page: str) -> None:
    st.session_state["active_page"] = page


def render_controls(simulator) -> None:
    """Üst çubuğun altında hız ve çalışma süresi seçimi."""
    c1, c2 = st.columns(2)
    speed = c1.select_slider("Simülasyon hızı", list(SPEEDS), value="Normal", key="ex_speed")
    if simulator.settings.simulation_tick_ms != SPEEDS[speed]:
        simulator.set_simulation_tick_ms(SPEEDS[speed])
    limit = c2.selectbox("Simülasyon kaç saat çalışsın?", list(HOUR_LIMITS), key="ex_limit")
    simulator.run_limit_hours = HOUR_LIMITS[limit]
    if simulator.limit_reached():
        st.session_state["auto_running"] = False
        st.success(f"Seçilen süre doldu ({simulator.run_limit_hours} saat). Yeniden başlamak için Sıfırla.")


def render_alert_buttons(incidents, warnings) -> None:
    cols = st.columns(3)
    if incidents:
        cols[0].button("➡ Olay / arıza sayfasına git", key="ex_go_inc", on_click=go_to,
                       args=("Arıza ve Olaylar",), width="stretch")
    if warnings:
        cols[1].button("➡ Stok sayfasına git", key="ex_go_stock", on_click=go_to,
                       args=("Stok Yönetimi",), width="stretch")


def render_tracking(simulator) -> None:
    """Kaç ürün yapıldı, nerede, kaç geride; elektrik ve işçilik gideri."""
    records = simulator.production_records
    planned = sum(r.planned_output for r in records)
    good = sum(r.accepted_output for r in records)
    bad = sum(r.defective_output for r in records)
    logistics = simulator.get_logistics_summary()
    st.markdown("**Üretim Takibi: kaç ürün yapıldı, nerede?**")
    c = st.columns(4)
    c[0].metric("Şimdiye kadar plan", planned)
    c[1].metric("Üretilen (toplam)", good + bad)
    c[2].metric("Sağlam", good)
    c[3].metric("Plana göre geride", max(0, planned - good))
    c = st.columns(4)
    c[0].metric("Depoda", int(logistics["finished_goods_stock"]))
    c[1].metric("Yolda", int(logistics["units_in_transit"]))
    c[2].metric("Teslim edildi", int(logistics["units_delivered"]))
    c[3].metric("Hatalı (ayrıldı)", bad)

    st.markdown("**Elektrik ve işçilik gideri (varsayım, bilgi amaçlı)**")
    simulator.power_price = st.number_input("Elektrik birim fiyatı (TL/kWh)", 0.0, 100.0,
                                            float(simulator.power_price), 0.5, key="ex_price")
    kwh = sum(e["kwh"] for e in simulator.energy_log)
    wages = sum(e["wage"] for e in simulator.energy_log)
    c = st.columns(4)
    c[0].metric("Tüketim", f"{kwh:,.0f} kWh")
    c[1].metric("Elektrik faturası", f"{kwh * simulator.power_price:,.0f} TL")
    c[2].metric("İşçilik", f"{wages:,.0f} TL")
    c[3].metric("Elektrik / sağlam adet", f"{kwh * simulator.power_price / good:,.2f} TL" if good else "-")
    st.caption("Makine gücü (kW): MAK-01 15, MAK-02 12, MAK-03 10, MAK-04 5, MAK-05 8; aydınlatma vb. 20. "
               "Bu giderler rapordaki kâr hesabına ayrıca eklenmez.")


def render_problems(simulator) -> None:
    with st.container(border=True):
        st.markdown("**Gerçek fabrikadaki diğer sorunları oluştur**")
        c1, c2 = st.columns([3, 1])
        name = c1.selectbox("Sorun", list(PROBLEMS), key="ex_problem")
        hours = c2.number_input("Kaç saat sürsün?", 1, 24, 2, key="ex_hours")
        if st.button("Sorunu başlat", key="ex_start"):
            simulator.disruptions[name] = int(hours)
            st.rerun()
        for active, left in list(simulator.disruptions.items()):
            st.error(f"{active}: {left} saat kaldı")
            if st.button("Çöz", key=f"ex_fix_{active}"):
                del simulator.disruptions[active]
                st.rerun()


def render_stations(simulator) -> None:
    """Hangi çalışan hangi makinenin başında; isim değiştirme."""
    st.markdown("**Kim hangi makinenin başında?**")
    cols = st.columns(len(simulator.machines))
    for col, machine in zip(cols, simulator.machines):
        with col.container(border=True):
            st.markdown(f"**{machine.machine_id}**  \n{machine.name}  \n{machine.status}")
            for worker in simulator.workers:
                if worker.machine_id == machine.machine_id:
                    st.write(f"👷 {worker.name}")
    with st.expander("Çalışanın adını değiştir"):
        names = {w.worker_id: w.name for w in simulator.workers}
        if names:
            wid = st.selectbox("Çalışan", list(names), format_func=lambda x: f"{x} — {names[x]}", key="ex_wid")
            new = st.text_input("Yeni ad soyad", key="ex_name", max_chars=40)
            if st.button("Adı kaydet", key="ex_rename") and new.strip():
                simulator.rename_worker(wid, new)
                st.rerun()
