"""Arıza ve Olaylar (Incidents & Problem Simulation) page for Streamlit."""

import pandas as pd
import streamlit as st

from app.data.models import INCIDENT_ACTIVE
from app.simulation.factory import FactorySimulator


def render_ariza_ve_olaylar(simulator: FactorySimulator) -> None:
    """Render scenario triggers A–E and the factory event log."""
    st.subheader("Arıza ve Olaylar — Problem Simülasyonu")
    st.caption("Canlı sunum için tekil veya çoklu fabrika problemleri oluşturun ve etkilerini gözlemleyin")

    with st.container(border=True):
        st.markdown("**Problem Senaryoları (Senaryo A – E)**")
        r1c1, r1c2, r1c3 = st.columns(3)
        with r1c1:
            st.markdown("**Senaryo A: Montaj Makinesi Arızası**")
            st.caption("MAK-02 ani arıza ile durur, kapasite düşer ve duruş artar.")
            if st.button("Senaryo A Başlat", width="stretch", key="scen_a"):
                simulator.trigger_scenario_machine_failure("MAK-02")
                st.rerun()

        with r1c2:
            st.markdown("**Senaryo B: Metal İskelet Stok Darboğazı**")
            st.caption("Metal iskelet stoğu 30 adede düşer ve kritik uyarı verir.")
            if st.button("Senaryo B Başlat", width="stretch", key="scen_b"):
                simulator.trigger_scenario_material_shortage("MAT-01", 30.0)
                st.rerun()

        with r1c3:
            st.markdown("**Senaryo C: Yüksek Hata Oranı (%18)**")
            st.caption("Kalite hata oranı %18 seviyesine yükselir, maliyet artar.")
            if st.button("Senaryo C Başlat", width="stretch", key="scen_c"):
                simulator.trigger_scenario_high_defect_rate(0.18)
                st.rerun()

        r2c1, r2c2, _ = st.columns(3)
        with r2c1:
            st.markdown("**Senaryo D: Tedarikçi Gecikmesi (+3 sa)**")
            st.caption("Metal iskelet sevkiyatı 3 saat ertelenir.")
            if st.button("Senaryo D Başlat", width="stretch", key="scen_d"):
                simulator.trigger_scenario_supplier_delay("MAT-01", 3)
                st.rerun()

        with r2c2:
            st.markdown("**Senaryo E: Çoklu Problem (A+B+C)**")
            st.caption("Makine arızası, stok darboğazı ve hata artışı aynı anda.")
            if st.button("Senaryo E Başlat", type="primary", width="stretch", key="scen_e"):
                simulator.trigger_scenario_multiple_problems()
                st.rerun()

    st.markdown("**Olay Kaydı (Event Log)**")
    events = simulator.get_incident_log()
    if events:
        rows = [
            {
                "Olay ID": inc.incident_id,
                "Olay Adı": inc.title,
                "Olay Türü": inc.incident_type,
                "Başlangıç": f"Saat {inc.start_hour}",
                "Etkilenen Aşama": inc.affected_stage,
                "Durum": inc.status,
                "Çözüm Saati": f"Saat {inc.resolution_hour}" if inc.resolution_hour is not None else "-",
                "Detay": inc.details,
            }
            for inc in events
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        active = [inc for inc in events if inc.status == INCIDENT_ACTIVE]
        if active:
            rc1, rc2 = st.columns([3, 1])
            options = {f"{i.incident_id} — {i.title}": i.incident_id for i in active}
            chosen = rc1.selectbox("Çözüldü İşaretlenecek Olay", list(options.keys()), key="inc_resolve_sel")
            if rc2.button("✓ Seçili Olayı Çöz", width="stretch", key="inc_resolve_btn"):
                simulator.resolve_incident(options[chosen])
                st.rerun()
    else:
        st.info("Henüz kaydedilmiş fabrika olayı bulunmuyor.")
