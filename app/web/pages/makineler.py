"""Makine Takibi (Advanced Machine Monitoring & Configuration) page."""

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator
from app.web.theme import (
    ACCENT_BLUE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    create_styled_figure,
    render_status_pill,
    style_axes,
)


def render_makine_takibi(simulator: FactorySimulator) -> None:
    """Render machine statuses, maintenance types, breakdown/repair, config, and charts."""
    st.subheader("Makine Takibi ve Bakım Yönetimi")
    st.caption("Makine durumları, bireysel makine parametreleri, arıza geçmişi ve bakım planlama")

    details = simulator.get_all_machine_details()
    rows = [
        {
            "Makine ID": d["machine_id"],
            "Makine Adı": d["name"],
            "Üretim Aşaması": d["stage_name"],
            "Durum": d["status"],
            "Kapasite (ad/sa)": int(d["capacity_per_hour"]),
            "Etkin Kap. (ad/sa)": d["effective_capacity"],
            "Kullanım (%)": round(d["current_utilization"], 1),
            "Kullanılabilirlik (%)": d["availability_pct"],
            "Çalışma (sa)": round(d["operating_hours"], 1),
            "Duruş (sa)": round(d["downtime_hours"], 1),
            "Arıza Sayısı": d["breakdown_count"],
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
                f"**Aşama:** {d['stage_name']}  |  **Kapasite:** {d['capacity_per_hour']:.0f} ad/sa (Hız: {d['operating_speed']:.2f}x)  |  "
                f"**Kullanım:** %{d['current_utilization']:.1f}\n\n"
                f"**Çalışma:** {d['operating_hours']:.1f} sa  |  **Duruş:** {d['downtime_hours']:.1f} sa  |  "
                f"**Arıza Sayısı:** {d['breakdown_count']}  |  **Bakım Maliyeti:** {d['maintenance_cost_total']:,.0f} TL"
            )
        with col_badge:
            st.markdown(
                f"Durum: {render_status_pill(d['status'])}",
                unsafe_allow_html=True,
            )

        b1, b2, b3, b4, b5 = st.columns(5)
        if b1.button("▶ Başlat", width="stretch", key="mac_start"):
            try:
                simulator.start_machine(selected_id)
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

        if b2.button("⏹ Durdur", width="stretch", key="mac_stop"):
            try:
                simulator.stop_machine(selected_id)
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

        if b3.button("⏸ Boşta Yap", width="stretch", key="mac_empty"):
            try:
                simulator.machine_manager.set_machine_empty(selected_id)
                simulator._sync_stage_statuses()
                simulator.save()
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

        if b4.button("⚠ Arıza Oluştur", width="stretch", key="mac_fail"):
            simulator.trigger_scenario_machine_failure(selected_id)
            st.rerun()

        if b5.button("🔧 Onar", type="primary", width="stretch", key="mac_repair"):
            simulator.repair_machine(selected_id)
            st.rerun()

        m1, m2, m3 = st.columns([1.5, 1.5, 1])
        maint_type = m1.selectbox(
            "Bakım Türü",
            options=["Önleyici Bakım", "Planlı Bakım", "Arızi Bakım"],
            key="mac_maint_type",
        )
        maint_hour_raw = m2.text_input(
            "Planlı Bakım Saati (boş=hemen)",
            value="",
            placeholder="Örn: 4",
            key="mac_maint_hour",
        )
        if m3.button("🛠 Bakım Planla", width="stretch", key="mac_maint_btn"):
            target_hour = None
            raw = maint_hour_raw.strip()
            if raw:
                try:
                    target_hour = int(raw)
                except ValueError:
                    st.error("Bakım saati geçerli bir tam sayı olmalıdır.")
                    return
            try:
                simulator.schedule_machine_maintenance(
                    selected_id, target_hour=target_hour, maintenance_type=maint_type
                )
                st.rerun()
            except ValueError as exc:
                st.warning(str(exc))

    with st.expander("Seçili Makine Parametrelerini Düzenle"):
        with st.form("mac_inline_cfg"):
            mc1, mc2, mc3 = st.columns(3)
            m_name = mc1.text_input("Makine Adı", value=d["name"])
            m_cap = mc2.number_input("Kapasite (ad/sa)", min_value=1.0, max_value=5000.0, value=float(d["capacity_per_hour"]))
            m_spd = mc3.slider("Çalışma Hızı", min_value=0.2, max_value=2.5, value=float(d["operating_speed"]), step=0.05)

            mc4, mc5, mc6 = st.columns(3)
            m_fail = mc4.number_input("Saatlik Arıza Olasılığı (%)", min_value=0.0, max_value=50.0, value=round(d["failure_probability"] * 100.0, 2))
            m_rep = mc5.number_input("Ort. Onarım Süresi (sa)", min_value=1, max_value=48, value=int(d["avg_repair_hours"]))
            m_int = mc6.number_input("Bakım Aralığı (sa, 0=kapalı)", min_value=0, max_value=500, value=int(d["maintenance_interval_hours"]))

            if st.form_submit_button("💾 Makine Ayarını Kaydet", type="primary"):
                try:
                    simulator.configure_machine(
                        machine_id=selected_id,
                        name=m_name,
                        capacity_per_hour=float(m_cap),
                        processing_time_min=float(d["processing_time_min"]),
                        operating_speed=float(m_spd),
                        failure_probability=float(m_fail) / 100.0,
                        avg_repair_hours=int(m_rep),
                        maintenance_duration_hours=int(d["maintenance_duration_hours"]),
                        maintenance_interval_hours=int(m_int),
                        hourly_operating_cost=float(d["hourly_operating_cost"]),
                    )
                    st.success(f"{selected_id} ayarları güncellendi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # Machine Performance Chart
    fig, ax = create_styled_figure(figsize=(9.5, 2.8))
    ids = [m["machine_id"] for m in details]
    avails = [m["availability_pct"] for m in details]
    utils = [m["current_utilization"] for m in details]
    x = list(range(len(ids)))
    w = 0.35
    ax.bar([i - w / 2 for i in x], avails, width=w, color=STATUS_GREEN, label="Kullanılabilirlik (%)")
    ax.bar([i + w / 2 for i in x], utils, width=w, color=ACCENT_BLUE, label="Anlık Kullanım (%)")
    ax.set_xticks(x)
    ax.set_xticklabels(ids)
    ax.set_ylim(0, 115)
    ax.legend(fontsize=8)
    style_axes(ax, "Makine Kullanılabilirliği ve Kullanım Oranları (%)", "%")
    fig.tight_layout(pad=1.2)
    st.pyplot(fig, width="stretch")
