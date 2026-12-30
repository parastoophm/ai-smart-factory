"""Ana Panel (Main Dashboard) page for the Streamlit web application."""

import html

import streamlit as st

from app.simulation.factory import FactorySimulator
from app.web.extras import render_alert_buttons, render_tracking
from app.web.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    BG_CARD,
    BORDER_SUBTLE,
    STATUS_AMBER,
    STATUS_GREEN,
    STATUS_RED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    create_styled_figure,
    render_kpi_card,
    style_axes,
)


def render_ana_panel(simulator: FactorySimulator) -> None:
    """Render factory-wide KPI cards, OEE, financial margin, alerts, and 5 charts."""
    st.subheader("Ana Panel — Fabrika Genel Durumu")
    st.caption("Otomobil Koltuk Mekanizması Montaj Hattı gerçek zamanlı performans özeti")

    s = simulator.get_dashboard_summary()
    warnings = simulator.get_stock_warnings()
    active_incidents = simulator.get_active_incidents()

    if active_incidents or warnings:
        parts = []
        if active_incidents:
            parts.append(
                f"Aktif Olay ({len(active_incidents)}): "
                + ", ".join(i.title for i in active_incidents)
            )
        if warnings:
            parts.append(warnings[0])
        alert_text = html.escape("UYARI — " + " | ".join(parts))
        st.markdown(
            f'<div class="alert-box" style="border: 1px solid {STATUS_RED}; color: {STATUS_RED};">{alert_text}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="alert-box" style="border: 1px solid {BORDER_SUBTLE}; color: {STATUS_GREEN};">'
            "Sistem durumu normal. Tüm hat aşamaları aktif ve stok seviyeleri yeterli.</div>",
            unsafe_allow_html=True,
        )

    for name, left in simulator.disruptions.items():
        st.error(f"{name}: {left} saat kaldı")
    render_alert_buttons(active_incidents or simulator.disruptions, warnings)
    render_tracking(simulator)

    # Row 1: Production & OEE KPIs
    st.markdown("**Üretim ve OEE Göstergeleri**")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    eff_color = (
        STATUS_GREEN
        if s["production_efficiency_pct"] >= 85
        else STATUS_AMBER
        if s["production_efficiency_pct"] >= 60
        else STATUS_RED
    )
    with c1:
        render_kpi_card("Hedef Üretim", f"{s['daily_target']} adet", ACCENT_BLUE)
    with c2:
        render_kpi_card("Gerçekleşen Üretim", f"{s['actual_production']} adet", ACCENT_CYAN)
    with c3:
        render_kpi_card(
            "Saatlik Üretim / Kapasite",
            f"{s['latest_hourly_output']} / {s['current_hourly_capacity']:.0f} ad/sa",
            ACCENT_BLUE,
        )
    with c4:
        render_kpi_card("OEE Skoru", f"%{s['oee_score_pct']:.1f}", eff_color)
    with c5:
        render_kpi_card("Tamamlanan Sipariş", str(s["completed_orders"]), STATUS_GREEN)
    with c6:
        render_kpi_card("Bekleyen Sipariş", str(s["pending_orders"]), STATUS_AMBER)

    # Row 2: Machine & Quality KPIs
    st.markdown("**Makine ve Kalite Göstergeleri**")
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    avail_color = (
        STATUS_GREEN
        if s["machine_availability_pct"] >= 90
        else STATUS_AMBER
        if s["machine_availability_pct"] >= 60
        else STATUS_RED
    )
    with m1:
        render_kpi_card("Çalışan Makine", f"{s['running_machines']}/{s['total_machines']}", STATUS_GREEN)
    with m2:
        render_kpi_card(
            "Arızalı Makine",
            str(s["failed_machines"]),
            STATUS_RED if s["failed_machines"] > 0 else STATUS_GREEN,
        )
    with m3:
        render_kpi_card("Makine Kullanılabilirliği", f"%{s['machine_availability_pct']:.1f}", avail_color)
    with m4:
        render_kpi_card("Toplam Duruş Süresi", f"{s['total_downtime_hours']:.2f} sa", STATUS_AMBER)
    with m5:
        render_kpi_card("Hatalı Ürün Sayısı", f"{s['defective_products']} adet", STATUS_RED)
    with m6:
        render_kpi_card(
            "Kalite Başarı Oranı",
            f"%{s['quality_rate_pct']:.1f}",
            STATUS_GREEN if s["quality_rate_pct"] >= 95 else STATUS_AMBER,
        )

    # Row 3: Inventory, Bottleneck & Financial KPIs
    st.markdown("**Stok, Darboğaz ve Finansal Göstergeler**")
    q1, q2, q3, q4, q5, q6 = st.columns(6)
    with q1:
        render_kpi_card("Darboğaz Aşama", s["bottleneck_stage"], STATUS_AMBER)
    with q2:
        render_kpi_card("Toplam Stok Değeri", f"{s['total_stock_value']:,.0f} TL", ACCENT_BLUE)
    with q3:
        render_kpi_card(
            "Kritik / Tükenen Stok",
            str(s["critical_stock_count"]),
            STATUS_RED if s["critical_stock_count"] > 0 else STATUS_GREEN,
        )
    with q4:
        render_kpi_card(
            "Aktif Olay / Arıza",
            str(s["active_incidents_count"]),
            STATUS_RED if s["active_incidents_count"] > 0 else STATUS_GREEN,
        )
    with q5:
        render_kpi_card("Toplam Maliyet", f"{s['total_cost']:,.0f} TL", ACCENT_CYAN)
    with q6:
        margin_color = STATUS_GREEN if s["contribution_margin"] >= 0 else STATUS_RED
        render_kpi_card("Katkı Marjı", f"{s['contribution_margin']:,.0f} TL", margin_color)

    # Charts
    records = simulator.production_records
    col_a, col_b = st.columns(2)

    with col_a:
        fig1, ax1 = create_styled_figure()
        if records:
            hours = [f"S{r.hour}" for r in records]
            ax1.bar(hours, [r.actual_output for r in records], color=ACCENT_BLUE, label="Gerçekleşen")
            ax1.plot(hours, [r.planned_output for r in records], color=STATUS_AMBER, marker="o", linewidth=1.8, label="Saatlik Hedef")
            ax1.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
        else:
            ax1.text(0.5, 0.5, "Henüz üretim verisi yok\n('+1 Saat' veya 'Başlat')", ha="center", va="center", color=TEXT_SECONDARY, transform=ax1.transAxes)
        style_axes(ax1, "Saatlik Üretim Performansı", "Adet")
        fig1.tight_layout(pad=1.2)
        st.pyplot(fig1, width="stretch")

    with col_b:
        fig2, ax2 = create_styled_figure()
        if records:
            hours = [f"S{r.hour}" for r in records]
            accepted = [r.accepted_output for r in records]
            defects = [r.defective_output for r in records]
            ax2.bar(hours, accepted, color=STATUS_GREEN, label="Sağlam")
            ax2.bar(hours, defects, bottom=accepted, color=STATUS_RED, label="Hatalı")
            ax2.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
        else:
            ax2.text(0.5, 0.5, "Kalite verisi bekleniyor", ha="center", va="center", color=TEXT_SECONDARY, transform=ax2.transAxes)
        style_axes(ax2, "Sağlam ve Hatalı Ürün Dağılımı", "Adet")
        fig2.tight_layout(pad=1.2)
        st.pyplot(fig2, width="stretch")

    col_c, col_d = st.columns(2)

    with col_c:
        fig3, ax3 = create_styled_figure()
        names = [m.machine_id for m in simulator.machines]
        utils = [m.current_utilization for m in simulator.machines]
        colors = [
            STATUS_GREEN if m.status == "Çalışıyor" else STATUS_AMBER if m.status == "Bakımda" else STATUS_RED
            for m in simulator.machines
        ]
        ax3.bar(names, utils, color=colors)
        ax3.set_ylim(0, 110)
        style_axes(ax3, "Makine Kullanım Oranları (%)", "%")
        fig3.tight_layout(pad=1.2)
        st.pyplot(fig3, width="stretch")

    with col_d:
        fig4, ax4 = create_styled_figure()
        mat_labels = [m.name.split()[0] for m in simulator.materials]
        supported_units = [
            int(m.current_stock / max(0.1, m.consumption_per_unit))
            if m.consumption_per_unit > 0
            else int(m.current_stock)
            for m in simulator.materials
        ]
        bar_colors = [
            STATUS_RED if m.stock_status == "Tükendi" else STATUS_AMBER if m.stock_status in ("Kritik", "Düşük Stok") else ACCENT_CYAN
            for m in simulator.materials
        ]
        ax4.barh(mat_labels, supported_units, color=bar_colors)
        style_axes(ax4, "Hammadde Yeterliliği (Üretilebilir Ürün Adedi)")
        fig4.tight_layout(pad=1.2)
        st.pyplot(fig4, width="stretch")

    fig5, ax5 = create_styled_figure(figsize=(10.5, 2.5))
    if records:
        hours = [f"S{r.hour}" for r in records]
        cumulative = []
        running_sum = 0
        for r in records:
            running_sum += r.accepted_output
            cumulative.append(running_sum)
        ax5.plot(hours, cumulative, color=STATUS_GREEN, marker="o", linewidth=2.2, label="Kümülatif Sağlam Üretim")
        ax5.axhline(y=s["daily_target"], color=STATUS_AMBER, linestyle="--", linewidth=1.6, label=f"Günlük Hedef ({s['daily_target']} adet)")
        ax5.legend(facecolor=BG_CARD, edgecolor=BORDER_SUBTLE, labelcolor=TEXT_PRIMARY, fontsize=8)
    else:
        ax5.text(0.5, 0.5, "Kümülatif hedef karşılaştırması için simülasyonu ilerletin", ha="center", va="center", color=TEXT_SECONDARY, transform=ax5.transAxes)
    style_axes(ax5, "Günlük Üretim Performansı vs. Hedef (Kümülatif)", "Adet")
    fig5.tight_layout(pad=1.2)
    st.pyplot(fig5, width="stretch")
