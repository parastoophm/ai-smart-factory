"""Raporlar (Reports & Performance Analysis) page for Streamlit."""

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator
from app.simulation.reports import (
    compute_inventory_consumption,
    compute_phase_comparison,
    export_report_to_csv,
)
from app.web.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    BG_CARD,
    BORDER_SUBTLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    create_styled_figure,
    render_kpi_card,
    style_axes,
)


def render_raporlar(simulator: FactorySimulator) -> None:
    """Render summary KPIs, 3-phase comparison charts, consumption, and CSV download."""
    st.subheader("Raporlar ve Performans Analizi")
    st.caption("Problem öncesi, problem sırası ve yönetim kararı sonrası karşılaştırmalar")

    s = simulator.get_dashboard_summary()

    # Generate UTF-8 BOM CSV bytes via existing report exporter
    with tempfile.TemporaryDirectory() as tmpdir:
        csv_file = export_report_to_csv(simulator, Path(tmpdir) / "akilli_fabrika_raporu.csv")
        csv_bytes = csv_file.read_bytes()

    st.download_button(
        label="📥 Raporu CSV Olarak Dışa Aktar",
        data=csv_bytes,
        file_name="akilli_fabrika_raporu.csv",
        mime="text/csv",
        type="primary",
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Toplam Üretim", f"{s['actual_production']} adet", ACCENT_BLUE)
    with k2:
        render_kpi_card("Toplam Hatalı Ürün", f"{s['defective_products']} adet", STATUS_RED)
    with k3:
        render_kpi_card("Üretim Verimliliği", f"%{s['production_efficiency_pct']:.1f}", STATUS_GREEN)
    with k4:
        render_kpi_card("Toplam Duruş", f"{s['total_downtime_hours']:.2f} sa", STATUS_AMBER)
    with k5:
        render_kpi_card("Tahmini Toplam Maliyet", f"{s['total_cost']:,.0f} TL", ACCENT_CYAN)

    phases = compute_phase_comparison(simulator)
    col_a, col_b = st.columns(2)

    with col_a:
        fig1, ax1 = create_styled_figure()
        labels = list(phases.keys())
        outputs = [phases[k]["avg_output"] for k in labels]
        avails = [phases[k]["avg_availability"] for k in labels]
        x = list(range(len(labels)))
        width = 0.35
        ax1.bar([i - width / 2 for i in x], outputs, width=width, color=ACCENT_BLUE, label="Ort. Üretim (ad/sa)")
        ax1.bar([i + width / 2 for i in x], avails, width=width, color=STATUS_GREEN, label="Kullanılabilirlik (%)")
        ax1.set_xticks(x)
        ax1.set_xticklabels(labels, fontsize=8)
        ax1.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
        style_axes(ax1, "Müdahale Öncesi / Sırası / Sonrası Performans")
        fig1.tight_layout(pad=1.2)
        st.pyplot(fig1, width="stretch")

    with col_b:
        fig2, ax2 = create_styled_figure()
        cost_labels = ["Hammadde", "İşletme", "Hata / Fire"]
        cost_vals = [
            s["total_material_cost"],
            s["total_operating_cost"],
            s["total_defect_cost"],
        ]
        ax2.bar(cost_labels, cost_vals, color=[ACCENT_CYAN, STATUS_AMBER, STATUS_RED])
        style_axes(ax2, "Tahmini Üretim Maliyet Dağılımı (TL)", "TL")
        fig2.tight_layout(pad=1.2)
        st.pyplot(fig2, width="stretch")

    st.markdown("**Problem Öncesi / Problem Sırası / Karar Sonrası Karşılaştırma Tablosu**")
    phase_rows = [
        {
            "Dönem": name,
            "Saat Sayısı": int(m["hours"]),
            "Ort. Üretim (ad/sa)": m["avg_output"],
            "Ort. Sağlam (ad/sa)": m["avg_accepted"],
            "Makine Kullanılabilirliği (%)": m["avg_availability"],
            "Ort. Duruş (sa)": m["avg_downtime"],
        }
        for name, m in phases.items()
    ]
    st.dataframe(pd.DataFrame(phase_rows), width="stretch", hide_index=True)

    st.markdown("**Hammadde Tüketim ve Maliyet Özeti**")
    consumption = compute_inventory_consumption(simulator)
    cons_rows = [
        {
            "Kod": c["material_id"],
            "Malzeme Adı": c["name"],
            "Toplam Tüketim": c["consumed_qty"],
            "Kalan Stok": c["remaining_qty"],
            "Birim": c["unit"],
            "Tüketim Maliyeti (TL)": f"{c['consumed_cost']:,.0f}",
        }
        for c in consumption
    ]
    st.dataframe(pd.DataFrame(cons_rows), width="stretch", hide_index=True)

    st.markdown("**Saatlik Üretim ve Maliyet Dökümü**")
    if simulator.production_records:
        cost_rows = [
            {
                "Saat": f"Saat {r.hour}",
                "Üretim": r.actual_output,
                "Sağlam": r.accepted_output,
                "Hatalı": r.defective_output,
                "Duruş (sa)": r.downtime_hours,
                "Hammadde (TL)": f"{r.material_cost:,.0f}",
                "İşletme (TL)": f"{r.operating_cost:,.0f}",
                "Hata Maliyeti (TL)": f"{r.defect_cost:,.0f}",
            }
            for r in reversed(simulator.production_records)
        ]
        st.dataframe(pd.DataFrame(cost_rows), width="stretch", hide_index=True)
    else:
        st.info("Henüz saatlik maliyet kaydı bulunmuyor.")
