"""Üretim Yönetimi (Production Planning, OEE, Bottleneck & Decisions) page."""

import pandas as pd
import streamlit as st

from app.simulation.decisions import DECISION_CATALOG
from app.simulation.factory import FactorySimulator
from app.simulation.production import calculate_stage_capacities
from app.web.session import reset_web_simulator
from app.web.theme import ACCENT_BLUE, ACCENT_CYAN, STATUS_AMBER, STATUS_GREEN, render_kpi_card


def render_uretim_yonetimi(simulator: FactorySimulator) -> None:
    """Render production planning, OEE breakdown, bottleneck analysis, orders, and decisions."""
    st.subheader("Üretim Yönetimi ve Planlama")
    st.caption("Kapasite planlama, OEE analizi, darboğaz tespiti, sipariş takibi ve yönetim kararları")

    s = simulator.get_dashboard_summary()
    bottleneck = simulator.get_bottleneck_info()

    # OEE & Capacity Cards
    o1, o2, o3, o4, o5 = st.columns(5)
    with o1:
        render_kpi_card("Teorik Kapasite", f"{s['theoretical_capacity']:.0f} ad/sa", ACCENT_BLUE)
    with o2:
        render_kpi_card("Kullanılabilir Kapasite", f"{s['current_hourly_capacity']:.0f} ad/sa", ACCENT_CYAN)
    with o3:
        render_kpi_card("OEE = K × P × Ka", f"%{s['oee_score_pct']:.1f}", STATUS_GREEN if s["oee_score_pct"] >= 75 else STATUS_AMBER)
    with o4:
        render_kpi_card("Kullanılabilirlik / Perf.", f"%{s['oee_availability_pct']:.0f} / %{s['oee_performance_pct']:.0f}", ACCENT_BLUE)
    with o5:
        render_kpi_card("Kalite (OEE) / Hedef %", f"%{s['oee_quality_pct']:.0f} / %{round((s['actual_production'] / max(1, s['daily_target'])) * 100, 1)}", STATUS_GREEN)

    with st.expander("OEE (Toplam Ekipman Etkinliği) Hesaplama Açıklaması"):
        st.markdown(
            "- **OEE = Kullanılabilirlik × Performans × Kalite**\n"
            f"- **Kullanılabilirlik (%{s['oee_availability_pct']:.1f}):** Çalışan makinelerin toplam makine sayısına oranı.\n"
            f"- **Performans (%{s['oee_performance_pct']:.1f}):** Gerçekleşen saatlik üretimin teorik hat kapasitesine ({s['theoretical_capacity']:.0f} ad/sa) oranı.\n"
            f"- **Kalite (%{s['oee_quality_pct']:.1f}):** Sağlam ürünlerin toplam üretilen ürünlere oranı."
        )

    # Playback & Speed Controls
    with st.container(border=True):
        st.markdown("**Simülasyon ve Hat Hızı Kontrolleri**")
        c1, c2, c3, c4, c5 = st.columns(5)
        if c1.button("▶ Başlat", width="stretch", key="prod_start"):
            st.session_state["auto_running"] = True
            st.session_state["auto_paused"] = False
            st.rerun()
        if c2.button("⏸ Duraklat", width="stretch", key="prod_pause"):
            st.session_state["auto_paused"] = True
            st.rerun()
        if c3.button("⏯ Devam Et", width="stretch", key="prod_resume"):
            st.session_state["auto_running"] = True
            st.session_state["auto_paused"] = False
            st.rerun()
        if c4.button("⏭ +1 Saat", width="stretch", type="primary", key="prod_step"):
            simulator.step_one_hour()
            st.rerun()
        if c5.button("↺ Sıfırla", width="stretch", key="prod_reset"):
            reset_web_simulator()
            st.rerun()

        sp1, sp2 = st.columns(2)
        with sp1:
            speed_options = [0.5, 0.75, 1.0, 1.2, 1.5]
            current_mult = simulator.settings.speed_multiplier
            closest_idx = min(
                range(len(speed_options)),
                key=lambda i: abs(speed_options[i] - current_mult),
            )
            chosen_mult = st.selectbox(
                "Hat Hızı Çarpanı",
                options=speed_options,
                index=closest_idx,
                format_func=lambda v: f"{v:g}x ({'Normal' if v == 1.0 else 'Yavaş' if v < 1.0 else 'Hızlı'})",
                key="prod_speed_select",
            )
            if abs(chosen_mult - current_mult) > 0.001:
                simulator.set_speed_multiplier(chosen_mult)
                st.rerun()

        with sp2:
            tick_ms = st.slider(
                "Otomatik Oynatma Hızı (ms / saat)",
                min_value=500,
                max_value=4000,
                step=250,
                value=int(simulator.settings.simulation_tick_ms),
                key="prod_tick_slider",
            )
            if tick_ms != simulator.settings.simulation_tick_ms:
                simulator.set_simulation_tick_ms(tick_ms)

    # Bottleneck Analysis Panel
    st.warning(
        f"**Darboğaz Analizi:** En düşük kapasiteli aşama **{bottleneck['stage_name']}** "
        f"(Makine: {bottleneck['machine_label']}, Etkin Kapasite: **{bottleneck['capacity_per_hour']:.0f} ad/sa**). "
        "Önerilen İyileştirme: Darboğaz makine arızalıysa onarın veya 'Kapasite Dağılımını Dengele' kararını uygulayın."
    )

    stage_caps, _ = calculate_stage_capacities(
        simulator.stages, simulator.machines, simulator.settings
    )
    min_cap = min(stage_caps.values()) if stage_caps else 0.0
    stage_rows = [
        {
            "Kod": stg.stage_id,
            "Sıra": stg.order_index,
            "Üretim Aşaması": stg.name,
            "Nominal Kapasite (ad/sa)": int(stg.capacity_per_hour),
            "Etkin Kapasite (ad/sa)": round(stage_caps.get(stg.stage_id, 0.0), 1),
            "Çevrim Süresi (dk/ad)": round(60.0 / max(1.0, stage_caps.get(stg.stage_id, stg.capacity_per_hour)), 2),
            "Durum": stg.status,
            "Darboğaz": "Evet" if stage_caps.get(stg.stage_id, 0.0) == min_cap else "-",
        }
        for stg in sorted(simulator.stages, key=lambda x: x.order_index)
    ]
    st.dataframe(pd.DataFrame(stage_rows), width="stretch", hide_index=True)

    # Orders + Urgent toggle
    st.markdown("**Müşteri Siparişleri ve Üretim Planı**")
    oc1, oc2 = st.columns([3, 1])
    with oc1:
        order_rows = [
            {
                "Sipariş No": o.order_id,
                "Müşteri": o.customer_name,
                "Sipariş Adedi": o.quantity,
                "Tamamlanan": o.completed_quantity,
                "İlerleme (%)": round((o.completed_quantity / max(1, o.quantity)) * 100.0, 1),
                "Öncelik": "ACİL" if o.is_urgent else "Normal",
                "Termin (Saat)": f"Saat {o.due_hour}",
                "Durum": "Tamamlandı" if o.is_completed else "Bekliyor",
            }
            for o in simulator.orders
        ]
        st.dataframe(pd.DataFrame(order_rows), width="stretch", hide_index=True)

    with oc2:
        urgent_on = st.toggle(
            "Acil Sipariş Önceliği",
            value=simulator.prioritize_urgent_orders,
            key="urgent_toggle",
        )
        if urgent_on != simulator.prioritize_urgent_orders:
            simulator.prioritize_urgent_orders = urgent_on
            simulator.save()
            st.rerun()

        order_ids = [o.order_id for o in simulator.orders]
        selected_order = st.selectbox("Sipariş Seç", order_ids, key="order_urgent_select")
        if st.button("Acil Durumunu Değiştir", width="stretch"):
            for o in simulator.orders:
                if o.order_id == selected_order:
                    o.is_urgent = not o.is_urgent
                    break
            simulator.save()
            st.rerun()

    # Management Decisions & Before/After Comparison
    with st.container(border=True):
        st.markdown("**Yönetim Kararları ve Önce / Sonra Performans Karşılaştırması**")
        decision_map = {label: code for code, label in DECISION_CATALOG}
        dc1, dc2 = st.columns([3, 1])
        chosen_label = dc1.selectbox(
            "Uygulanacak Yönetim Kararı",
            options=[label for _, label in DECISION_CATALOG],
            key="mgmt_decision_select",
        )
        if dc2.button("✓ Kararı Uygula", type="primary", width="stretch"):
            record = simulator.apply_management_decision(decision_map[chosen_label])
            st.session_state["last_decision_id"] = record.decision_id
            st.rerun()

        decisions = simulator.get_decision_history()
        if decisions:
            latest = decisions[0]
            delta = simulator.evaluate_decision_impact(latest)
            b = latest.before_metrics
            a = latest.after_metrics
            verdict_fn = (
                st.success
                if delta["verdict"] == "İyileşti"
                else st.error
                if "Azaldı" in delta["verdict"]
                else st.info
            )
            verdict_fn(
                f"**Son Karar ({latest.decision_name}):** {latest.description}\n\n"
                f"- **Saatlik Kapasite:** {b['hourly_capacity']:.0f} → {a['hourly_capacity']:.0f} ad/sa ({delta['capacity_delta']:+.1f})\n"
                f"- **Makine Kullanılabilirliği:** %{b['machine_availability_pct']:.1f} → %{a['machine_availability_pct']:.1f} ({delta['availability_delta']:+.1f}%)\n"
                f"- **Etkin Hata Oranı:** %{b['effective_defect_rate_pct']:.2f} → %{a['effective_defect_rate_pct']:.2f} ({delta['defect_rate_delta']:+.2f}%)\n"
                f"- **Değerlendirme:** {delta['verdict']}"
            )
            dec_rows = [
                {
                    "Karar No": d.decision_id,
                    "Saat": f"Saat {d.hour}",
                    "Karar": d.decision_name,
                    "Önce Kapasite": f"{d.before_metrics['hourly_capacity']:.0f} ad/sa",
                    "Sonra Kapasite": f"{d.after_metrics['hourly_capacity']:.0f} ad/sa",
                    "Önce Kullanılabilirlik": f"%{d.before_metrics['machine_availability_pct']:.1f}",
                    "Sonra Kullanılabilirlik": f"%{d.after_metrics['machine_availability_pct']:.1f}",
                    "Sonuç": simulator.evaluate_decision_impact(d)["verdict"],
                }
                for d in decisions
            ]
            st.dataframe(pd.DataFrame(dec_rows), width="stretch", hide_index=True)
        else:
            st.info("Henüz yönetim kararı uygulanmadı.")

    # Hourly Production History
    st.markdown("**Saatlik Üretim ve OEE Kayıtları**")
    if simulator.production_records:
        hist_rows = [
            {
                "Saat": f"Saat {r.hour}",
                "Planlanan": r.planned_output,
                "Üretilen": r.actual_output,
                "Sağlam": r.accepted_output,
                "Hatalı": r.defective_output,
                "OEE (%)": r.oee_score,
                "Darboğaz Aşama": r.bottleneck_stage,
                "Darboğaz / Not": r.bottleneck_reason,
            }
            for r in reversed(simulator.production_records)
        ]
        st.dataframe(pd.DataFrame(hist_rows), width="stretch", hide_index=True)
    else:
        st.info("Henüz saatlik üretim kaydı yok. '+1 Saat' butonuna basarak simülasyonu ilerletin.")
