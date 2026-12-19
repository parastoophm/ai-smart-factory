"""Raporlar (6-Category Executive Reports & Export) page for Streamlit."""

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator
from app.simulation.reports import (
    build_periodic_production_summary,
    build_printable_html_report,
    compute_inventory_consumption,
    compute_phase_comparison,
    export_report_to_csv,
    filter_production_records,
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
    """Render 6 report categories, hour filters, comparison charts, CSV and HTML export."""
    st.subheader("Raporlar ve Performans Analizi")
    st.caption("Üretim, stok, satın alma, makine, kalite ve finansal raporlar")

    s = simulator.get_dashboard_summary()
    inv_kpis = simulator.get_inventory_kpis()
    qual_kpis = simulator.get_quality_summary()
    periodic = build_periodic_production_summary(simulator)

    # Export buttons row
    with tempfile.TemporaryDirectory() as tmpdir:
        csv_file = export_report_to_csv(simulator, Path(tmpdir) / "akilli_fabrika_raporu.csv")
        csv_bytes = csv_file.read_bytes()
    html_report = build_printable_html_report(simulator).encode("utf-8")

    ex1, ex2 = st.columns(2)
    ex1.download_button(
        label="📥 Raporu CSV / Excel Olarak İndir (UTF-8)",
        data=csv_bytes,
        file_name="akilli_fabrika_raporu.csv",
        mime="text/csv",
        type="primary",
        width="stretch",
    )
    ex2.download_button(
        label="🖨 Yazdırılabilir HTML Rapor İndir",
        data=html_report,
        file_name="akilli_fabrika_raporu.html",
        mime="text/html",
        width="stretch",
    )

    # Hour Filter
    max_hr = max(1, simulator.settings.current_hour)
    if len(simulator.production_records) >= 2 and max_hr > 1:
        hr_range = st.slider(
            "Saat Aralığı Filtresi",
            min_value=1,
            max_value=max_hr,
            value=(1, max_hr),
            key="rep_hour_filter",
        )
        filtered_recs = filter_production_records(simulator, hr_range[0], hr_range[1])
    else:
        filtered_recs = list(simulator.production_records)

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Toplam Üretim", f"{s['actual_production']} adet", ACCENT_BLUE)
    with k2:
        render_kpi_card("OEE Skoru", f"%{s['oee_score_pct']:.1f}", STATUS_GREEN)
    with k3:
        render_kpi_card("FPY (İlk Geçiş)", f"%{qual_kpis['fpy_pct']:.1f}", STATUS_GREEN)
    with k4:
        render_kpi_card("Toplam Maliyet", f"{s['total_cost']:,.0f} TL", STATUS_AMBER)
    with k5:
        render_kpi_card("Katkı Marjı", f"{s['contribution_margin']:,.0f} TL", ACCENT_CYAN)

    t_prod, t_inv, t_proc, t_mac, t_qual, t_fin = st.tabs(
        [
            "⚙ Üretim",
            "📦 Stok",
            "🛒 Satın Alma",
            "🔧 Makine",
            "✅ Kalite",
            "💰 Finansal & Fazlar",
        ]
    )

    with t_prod:
        st.markdown("**Günlük / Haftalık / Aylık Projeksiyon ve OEE**")
        p_rows = [
            {
                "Gerçekleşen Toplam": f"{periodic['actual_total']} adet",
                "Günlük Hedef": f"{periodic['daily_target']} adet",
                "Hedef Gerçekleşme": f"%{periodic['target_achievement_pct']:.1f}",
                "Günlük Projeksiyon": f"{periodic['daily_projected']} adet",
                "Haftalık Projeksiyon": f"{periodic['weekly_projected']} adet",
                "Aylık Projeksiyon": f"{periodic['monthly_projected']} adet",
                "OEE (%)": f"%{periodic['oee_score_pct']:.1f}",
            }
        ]
        st.dataframe(pd.DataFrame(p_rows), width="stretch", hide_index=True)
        if filtered_recs:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Saat": f"Saat {r.hour}",
                            "Planlanan": r.planned_output,
                            "Üretilen": r.actual_output,
                            "Sağlam": r.accepted_output,
                            "Hatalı": r.defective_output,
                            "OEE (%)": r.oee_score,
                            "Darboğaz": r.bottleneck_stage,
                        }
                        for r in reversed(filtered_recs)
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

    with t_inv:
        st.markdown(
            f"**Stok Değeri:** {inv_kpis['total_stock_value']:,.0f} TL | "
            f"**Stok Devir Hızı:** {inv_kpis['inventory_turnover']:.2f}x | "
            f"**Kritik Malzeme:** {inv_kpis['critical_count']} | "
            f"**Depo Doluluğu:** %{inv_kpis['storage_utilization_pct']:.1f}"
        )
        consumption = compute_inventory_consumption(simulator)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Kod": c["material_id"],
                        "Malzeme Adı": c["name"],
                        "Toplam Tüketim": c["consumed_qty"],
                        "Kalan Stok": c["remaining_qty"],
                        "Birim": c["unit"],
                        "Tüketim Maliyeti (TL)": f"{c['consumed_cost']:,.0f}",
                        "Mevcut Stok Değeri (TL)": f"{c['stock_value']:,.0f}",
                    }
                    for c in consumption
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    with t_proc:
        st.markdown("**Tedarikçi Performansı ve Satın Alma Geçmişi**")
        st.dataframe(
            pd.DataFrame(simulator.get_supplier_performance()),
            width="stretch",
            hide_index=True,
        )
        if simulator.purchase_orders:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Sipariş ID": p.po_id,
                            "Tedarikçi": p.supplier_name,
                            "Malzeme": p.material_name,
                            "Miktar": p.quantity,
                            "Maliyet (TL)": f"{p.total_cost:,.0f}",
                            "Durum": p.status,
                        }
                        for p in reversed(simulator.purchase_orders)
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Henüz satın alma siparişi kaydı yok.")

    with t_mac:
        st.markdown("**Makine Kullanımı, Duruş ve Arıza Raporu**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": m["machine_id"],
                        "Makine": m["name"],
                        "Durum": m["status"],
                        "Kullanılabilirlik (%)": m["availability_pct"],
                        "Çalışma (sa)": m["operating_hours"],
                        "Duruş (sa)": m["downtime_hours"],
                        "Arıza Sayısı": m["breakdown_count"],
                        "Bakım Maliyeti (TL)": f"{m['maintenance_cost_total']:,.0f}",
                    }
                    for m in simulator.get_all_machine_details()
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    with t_qual:
        st.markdown(
            f"**FPY:** %{qual_kpis['fpy_pct']:.1f} | **Hata Oranı:** %{qual_kpis['defect_rate_pct']:.2f} | "
            f"**Yeniden İşleme:** {qual_kpis['rework_count']} adet | **Hurda:** {qual_kpis['scrap_count']} adet | "
            f"**COPQ:** {qual_kpis['cost_of_poor_quality']:,.0f} TL"
        )
        st.dataframe(
            pd.DataFrame(qual_kpis["pareto"]),
            width="stretch",
            hide_index=True,
        )

    with t_fin:
        phases = compute_phase_comparison(simulator)
        col_a, col_b = st.columns(2)
        with col_a:
            fig1, ax1 = create_styled_figure()
            labels = list(phases.keys())
            outputs = [phases[k]["avg_output"] for k in labels]
            avails = [phases[k]["avg_availability"] for k in labels]
            x = list(range(len(labels)))
            width = 0.35
            ax1.bar([i - width / 2 for i in x], outputs, width=width, color=ACCENT_BLUE, label="Ort. Üretim")
            ax1.bar([i + width / 2 for i in x], avails, width=width, color=STATUS_GREEN, label="Kullanılabilirlik %")
            ax1.set_xticks(x)
            ax1.set_xticklabels(labels, fontsize=8)
            ax1.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
            style_axes(ax1, "Müdahale Öncesi / Sırası / Sonrası Performans")
            fig1.tight_layout(pad=1.2)
            st.pyplot(fig1, width="stretch")

        with col_b:
            fig2, ax2 = create_styled_figure()
            cost_labels = ["Hammadde", "Makine", "Stok Bul.", "Kalite/Hata", "Bakım"]
            cost_vals = [
                s["total_material_cost"],
                s["total_operating_cost"],
                s["total_holding_cost"] + s["total_shortage_cost"],
                qual_kpis["cost_of_poor_quality"],
                s["total_maintenance_cost"],
            ]
            ax2.bar(cost_labels, cost_vals, color=[ACCENT_CYAN, ACCENT_BLUE, STATUS_AMBER, STATUS_RED, STATUS_GREEN])
            style_axes(ax2, "Toplam İşletme Maliyet Dağılımı (TL)", "TL")
            fig2.tight_layout(pad=1.2)
            st.pyplot(fig2, width="stretch")

        st.markdown(
            f"**Finansal Özet:** Toplam Gelir: **{s['total_revenue']:,.0f} TL** | "
            f"Toplam Maliyet: **{s['total_cost']:,.0f} TL** | "
            f"Katkı Marjı: **{s['contribution_margin']:,.0f} TL**"
        )
