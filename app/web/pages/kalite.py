"""Kalite Kontrol (Quality Control) page for Streamlit."""

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator
from app.web.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    create_styled_figure,
    render_kpi_card,
    style_axes,
)


def render_kalite_kontrol(simulator: FactorySimulator) -> None:
    """Render quality KPIs, defect parameters, and defect-type breakdown."""
    st.subheader("Kalite Kontrol")
    st.caption("Denetlenen ürünler, hata kategorileri ve kalite parametre ayarları")

    q = simulator.get_quality_summary()
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Toplam Denetlenen", f"{q['total_inspected']} adet", ACCENT_CYAN)
    with k2:
        render_kpi_card("Kabul Edilen Ürün", f"{q['accepted_products']} adet", STATUS_GREEN)
    with k3:
        render_kpi_card("Hatalı Ürün", f"{q['defective_products']} adet", STATUS_RED)
    with k4:
        render_kpi_card(
            "Hata Oranı",
            f"%{q['defect_rate_pct']:.2f}",
            STATUS_RED if q["defect_rate_pct"] > 5 else STATUS_GREEN,
        )
    with k5:
        render_kpi_card("Kalite Başarı Oranı", f"%{q['quality_rate_pct']:.2f}", STATUS_GREEN)

    with st.container(border=True):
        st.markdown("**Kalite Parametreleri ve Sorun Simülasyonu**")
        c1, c2, c3, c4 = st.columns([1.2, 1, 1.5, 1.5])
        rate_raw = c1.text_input(
            "Temel Hata Oranı (%)",
            value=f"{q['base_defect_rate_pct']:.1f}",
            key="kalite_rate_input",
        )
        if c2.button("Oranı Uygula", type="primary", width="stretch", key="kalite_apply_btn"):
            try:
                pct = float(rate_raw.strip())
                simulator.set_defect_rate(pct / 100.0)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

        if c3.button("⚠ Yüksek Hata Simüle Et (%18)", width="stretch", key="kalite_spike_btn"):
            simulator.trigger_scenario_high_defect_rate(0.18)
            st.rerun()

        inspect_levels = [1.0, 1.5, 2.0]
        cur_lvl = simulator.settings.inspection_level
        idx = min(range(len(inspect_levels)), key=lambda i: abs(inspect_levels[i] - cur_lvl))
        chosen_lvl = c4.selectbox(
            "Denetim Seviyesi",
            options=inspect_levels,
            index=idx,
            format_func=lambda v: f"{v:.1f}x ({'Standart' if v == 1.0 else 'Sıkı' if v == 1.5 else 'Çok Sıkı'})",
            key="kalite_inspect_sel",
        )
        if abs(chosen_lvl - cur_lvl) > 0.01:
            simulator.set_inspection_level(chosen_lvl)
            st.rerun()

        b_inc, b_dec = st.columns(2)
        if b_inc.button("▲ Hata Oranını Artır (+%2)", width="stretch"):
            new_rate = min(0.80, round(simulator.settings.base_defect_rate + 0.02, 4))
            simulator.set_defect_rate(new_rate)
            st.rerun()
        if b_dec.button("▼ Hata Oranını Azalt (-%2)", width="stretch"):
            new_rate = max(0.0, round(simulator.settings.base_defect_rate - 0.02, 4))
            simulator.set_defect_rate(new_rate)
            st.rerun()

    breakdown = q["defect_breakdown"]
    total_def = max(1, q["defective_products"])
    col_chart, col_table = st.columns(2)

    with col_chart:
        fig, ax = create_styled_figure()
        ax.bar(
            list(breakdown.keys()),
            list(breakdown.values()),
            color=[STATUS_RED, STATUS_AMBER, ACCENT_BLUE, ACCENT_CYAN],
        )
        ax.tick_params(axis="x", labelsize=8)
        style_axes(ax, "Hata Türlerine Göre Hatalı Ürün Sayısı", "Adet")
        fig.tight_layout(pad=1.2)
        st.pyplot(fig, width="stretch")

    with col_table:
        st.markdown("**Hata Türü Dağılımı**")
        tbl = [
            {
                "Hata Türü": dtype,
                "Adet": count,
                "Pay (%)": f"%{(count / total_def) * 100:.1f}" if q["defective_products"] > 0 else "%0.0",
            }
            for dtype, count in breakdown.items()
        ]
        st.dataframe(pd.DataFrame(tbl), width="stretch", hide_index=True)
