"""Senaryo Analizi (Isolated What-If Scenario Comparison) page for Streamlit."""

import pandas as pd
import streamlit as st

from app.data.models import ScenarioConfig
from app.simulation.factory import FactorySimulator
from app.simulation.scenarios import DEFAULT_SCENARIO_PRESETS
from app.web.theme import (
    ACCENT_BLUE,
    BG_CARD,
    BORDER_SUBTLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    create_styled_figure,
    style_axes,
)


def render_senaryo_analizi(simulator: FactorySimulator) -> None:
    """Create, run, save, and compare isolated what-if scenarios without altering live state."""
    st.subheader("Senaryo Analizi (İzole Karşılaştırma)")
    st.caption(
        "Ana simülasyon verisini bozmadan farklı kapasite, tüketim, tedarik ve kalite senaryolarını test edin"
    )

    with st.container(border=True):
        st.markdown("**1. Hazır Şablon Yükle veya Özel Senaryo Oluştur**")
        preset_map = {p.name: p for p in DEFAULT_SCENARIO_PRESETS}
        p_col1, p_col2 = st.columns([3, 1])
        chosen_preset_name = p_col1.selectbox(
            "Örnek Senaryo Şablonu", list(preset_map.keys()), key="scen_preset_sel"
        )
        if p_col2.button("⚡ Şablonu Hızlı Çalıştır", width="stretch", key="scen_quick_run"):
            preset = preset_map[chosen_preset_name]
            simulator.run_and_save_scenario(preset)
            st.success(f"{preset.name} izole olarak çalıştırıldı ve kaydedildi.")
            st.rerun()

        p = preset_map[chosen_preset_name]
        with st.form("custom_scenario_form"):
            c1, c2, c3 = st.columns(3)
            s_id = c1.text_input("Senaryo Kodu", value=f"SEN-{len(simulator.scenario_results) + 1:02d}")
            s_name = c2.text_input("Senaryo Adı", value=f"Özel {p.name}")
            s_hrs = c3.number_input("Simülasyon Süresi (saat)", min_value=1, max_value=168, value=int(p.simulation_hours))

            c4, c5, c6 = st.columns(3)
            cap_m = c4.slider("Kapasite Çarpanı", min_value=0.5, max_value=2.0, value=float(p.capacity_multiplier), step=0.05)
            cons_m = c5.slider("Hammadde Tüketim Çarpanı", min_value=0.5, max_value=2.0, value=float(p.consumption_multiplier), step=0.05)
            lead_t = c6.number_input("Tedarikçi Teslimat Süresi (saat)", min_value=1, max_value=48, value=int(p.supplier_lead_time_hours))

            c7, c8, c9 = st.columns(3)
            def_r = c7.number_input("Hata Oranı (%)", min_value=0.0, max_value=80.0, value=round(p.defect_rate * 100.0, 2), step=0.5)
            safe_m = c8.slider("Emniyet Stoğu Çarpanı", min_value=0.5, max_value=3.0, value=float(p.safety_stock_multiplier), step=0.1)
            dt_red = c9.slider("Arıza/Duruş Azaltma (%)", min_value=0, max_value=100, value=int(p.downtime_reduction_factor * 100), step=10)

            s_desc = st.text_input("Açıklama", value=p.description)

            if st.form_submit_button("🔬 Senaryoyu İzole Çalıştır ve Kaydet", type="primary"):
                try:
                    cfg = ScenarioConfig(
                        scenario_id=s_id.strip() or f"SEN-{len(simulator.scenario_results) + 1:02d}",
                        name=s_name.strip() or "Özel Senaryo",
                        description=s_desc.strip(),
                        simulation_hours=int(s_hrs),
                        capacity_multiplier=float(cap_m),
                        consumption_multiplier=float(cons_m),
                        supplier_lead_time_hours=int(lead_t),
                        defect_rate=float(def_r) / 100.0,
                        safety_stock_multiplier=float(safe_m),
                        downtime_reduction_factor=float(dt_red) / 100.0,
                    )
                    res = simulator.run_and_save_scenario(cfg)
                    st.success(f"{res.name} tamamlandı. Ana fabrika durumu değiştirilmedi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # Comparison Results
    results = simulator.scenario_results
    if results:
        hdr_c1, hdr_c2 = st.columns([3, 1])
        hdr_c1.markdown("**2. Kaydedilen Senaryo Sonuçları Karşılaştırması**")
        if hdr_c2.button("🗑 Senaryo Geçmişini Temizle", width="stretch", key="scen_clear_btn"):
            simulator.clear_scenario_results()
            st.rerun()

        rows = [
            {
                "Kod": r.scenario_id,
                "Senaryo": r.name,
                "Süre (sa)": r.simulation_hours,
                "Toplam Üretim": r.total_production,
                "Sağlam Ürün": r.good_products,
                "Hatalı Ürün": r.defective_products,
                "OEE (%)": r.oee_pct,
                "Duruş (sa)": r.downtime_hours,
                "Sipariş Tamamlama (%)": r.on_time_delivery_pct,
                "Üretim Maliyeti (TL)": f"{r.total_production_cost:,.0f}",
                "Stok Maliyeti (TL)": f"{r.inventory_cost:,.0f}",
                "Katkı Marjı (TL)": f"{r.contribution_margin:,.0f}",
                "Parametreler": r.config_summary,
            }
            for r in results
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        col1, col2 = st.columns(2)
        names = [r.scenario_id for r in results]

        with col1:
            fig1, ax1 = create_styled_figure()
            x = list(range(len(names)))
            w = 0.35
            ax1.bar([i - w / 2 for i in x], [r.good_products for r in results], width=w, color=STATUS_GREEN, label="Sağlam Ürün")
            ax1.bar([i + w / 2 for i in x], [r.defective_products for r in results], width=w, color=STATUS_RED, label="Hatalı Ürün")
            ax1.set_xticks(x)
            ax1.set_xticklabels(names, fontsize=8)
            ax1.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
            style_axes(ax1, "Senaryolara Göre Sağlam vs. Hatalı Üretim", "Adet")
            fig1.tight_layout(pad=1.2)
            st.pyplot(fig1, width="stretch")

        with col2:
            fig2, ax2 = create_styled_figure()
            x = list(range(len(names)))
            w = 0.35
            ax2.bar([i - w / 2 for i in x], [r.total_production_cost for r in results], width=w, color=STATUS_AMBER, label="Üretim Maliyeti")
            ax2.bar([i + w / 2 for i in x], [r.contribution_margin for r in results], width=w, color=ACCENT_BLUE, label="Katkı Marjı")
            ax2.set_xticks(x)
            ax2.set_xticklabels(names, fontsize=8)
            ax2.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
            style_axes(ax2, "Maliyet ve Katkı Marjı Karşılaştırması (TL)", "TL")
            fig2.tight_layout(pad=1.2)
            st.pyplot(fig2, width="stretch")
    else:
        st.info("Henüz çalıştırılmış senaryo yok. Yukarıdan bir şablon çalıştırarak karşılaştırma başlatabilirsiniz.")
