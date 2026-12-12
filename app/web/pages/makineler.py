"""Makine Takibi (Machine Monitoring) page for Streamlit."""

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator
from app.web.theme import render_status_pill


def render_makine_takibi(simulator: FactorySimulator) -> None:
    """Render virtual machines status table, details, and operational actions."""
    st.subheader("Makine Takibi")
    st.caption("5 sanal makinenin durumu, kullanım oranı, duruş süresi ve bakım yönetimi")

    details = simulator.get_all_machine_details()
    rows = [
        {
            "Makine ID": d["machine_id"],
            "Makine Adı": d["name"],
            "Üretim Aşaması": d["stage_name"],
            "Durum": d["status"],
            "Kapasite (ad/sa)": int(d["capacity_per_hour"]),
            "Kullanım (%)": round(d["current_utilization"], 1),
            "Çalışma (sa)": round(d["operating_hours"], 1),
            "Duruş (sa)": round(d["downtime_hours"], 1),
            "Bakım Durumu": d["maintenance_status"],
        }
        for d in details
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    with st.container(border=True):
        st.markdown("**Makine Detayı ve Müdahale**")
        machine_options = {f"{d['machine_id']} — {d['name']}": d["machine_id"] for d in details}
        selected_label = st.selectbox(
            "Makine Seçin",
            options=list(machine_options.keys()),
            index=1 if len(machine_options) > 1 else 0,
            key="machine_select_box",
        )
        selected_id = machine_options[selected_label]
        d = simulator.get_machine_details(selected_id)

        col_info, col_badge = st.columns([3, 1])
        with col_info:
            st.markdown(
                f"**Aşama:** {d['stage_name']}  |  **Kapasite:** {d['capacity_per_hour']:.0f} ad/sa  |  "
                f"**Kullanım:** %{d['current_utilization']:.1f}\n\n"
                f"**Çalışma:** {d['operating_hours']:.1f} sa  |  **Duruş:** {d['downtime_hours']:.1f} sa  |  "
                f"**Saatlik Maliyet:** {d['hourly_operating_cost']:.0f} TL  |  **Bakım:** {d['maintenance_status']}"
            )
        with col_badge:
            st.markdown(
                f"Durum: {render_status_pill(d['status'])}",
                unsafe_allow_html=True,
            )

        b1, b2, b3, b4 = st.columns(4)
        if b1.button("▶ Başlat", width="stretch", key="mac_start"):
            try:
                simulator.start_machine(selected_id)
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

        if b2.button("⏹ Durdur (Bekleme)", width="stretch", key="mac_stop"):
            try:
                simulator.stop_machine(selected_id)
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

        if b3.button("⚠ Arıza Oluştur", width="stretch", key="mac_fail"):
            simulator.trigger_scenario_machine_failure(selected_id)
            st.rerun()

        if b4.button("🔧 Onar", type="primary", width="stretch", key="mac_repair"):
            simulator.repair_machine(selected_id)
            st.rerun()

        m1, m2 = st.columns([2, 1])
        maint_hour_raw = m1.text_input(
            "Planlı Bakım Saati (boş bırakılırsa hemen bakıma alınır)",
            value="",
            placeholder="Örn: 4",
            key="mac_maint_hour",
        )
        if m2.button("🛠 Bakım Planla", width="stretch", key="mac_maint_btn"):
            target_hour = None
            raw = maint_hour_raw.strip()
            if raw:
                try:
                    target_hour = int(raw)
                except ValueError:
                    st.error("Bakım saati geçerli bir tam sayı olmalıdır.")
                    return
            try:
                simulator.schedule_machine_maintenance(selected_id, target_hour=target_hour)
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))
