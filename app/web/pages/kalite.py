"""Kalite Kontrol (Advanced Quality Management, FPY, COPQ & Pareto) page."""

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
    """Render FPY, rework/scrap, COPQ, quality controls, and Pareto analysis."""
    st.subheader("Kalite Kontrol ve Maliyet Analizi")
    st.caption("FPY (İlk Geçiş Verimi), yeniden işleme/hurda ayrımı, COPQ ve Pareto analizi")

    q = simulator.get_quality_summary()
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    with k1:
        render_kpi_card("Toplam Denetlenen", f"{q['total_inspected']} adet", ACCENT_CYAN)
    with k2:
        render_kpi_card("Kabul Edilen", f"{q['accepted_products']} adet", STATUS_GREEN)
    with k3:
        render_kpi_card("FPY (İlk Geçiş)", f"%{q['fpy_pct']:.1f}", STATUS_GREEN if q["fpy_pct"] >= 95 else STATUS_AMBER)
    with k4:
        render_kpi_card("Hata Oranı", f"%{q['defect_rate_pct']:.2f}", STATUS_RED if q["defect_rate_pct"] > 5 else STATUS_GREEN)
    with k5:
        render_kpi_card("Yeniden İş / Hurda", f"{q['rework_count']} / {q['scrap_count']}", STATUS_AMBER)
    with k6:
        render_kpi_card("Kalitesizlik (COPQ)", f"{q['cost_of_poor_quality']:,.0f} TL", STATUS_RED)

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

    pareto = q["pareto"]
    col_chart, col_table = st.columns(2)

    with col_chart:
        fig, ax = create_styled_figure()
        labels = [row["defect_type"] for row in pareto]
        counts = [row["count"] for row in pareto]
        cum_pcts = [row["cumulative_pct"] for row in pareto]

        ax.bar(labels, counts, color=[STATUS_RED, STATUS_AMBER, ACCENT_BLUE, ACCENT_CYAN], label="Hata Adedi")
        ax.tick_params(axis="x", labelsize=8)
        style_axes(ax, "Hata Türleri Pareto Analizi", "Adet")

        if q["defective_products"] > 0:
            ax2 = ax.twinx()
            ax2.plot(labels, cum_pcts, color="#F8FAFC", marker="o", linewidth=1.8, label="Kümülatif %")
            ax2.set_ylim(0, 110)
            ax2.tick_params(colors="#94A3B8", labelsize=8)
            ax2.spines["top"].set_visible(False)

        fig.tight_layout(pad=1.2)
        st.pyplot(fig, width="stretch")

    with col_table:
        st.markdown("**Pareto ve Maliyet Dağılımı**")
        tbl = [
            {
                "Hata Türü": row["defect_type"],
                "Adet": row["count"],
                "Pay (%)": f"%{row['share_pct']:.1f}",
                "Kümülatif (%)": f"%{row['cumulative_pct']:.1f}",
            }
            for row in pareto
        ]
        st.dataframe(pd.DataFrame(tbl), width="stretch", hide_index=True)
        st.info(
            f"**Maliyet Özeti:** Yeniden İşleme: {q['total_rework_cost']:,.0f} TL | "
            f"Hurda: {q['total_scrap_cost']:,.0f} TL | Denetim: {q['total_qc_cost']:,.0f} TL"
        )
