"""Üretim Yönetimi (Production Planning, OEE, Bottleneck & Decisions) page."""

import pandas as pd
import streamlit as st

from app.simulation.decisions import DECISION_CATALOG
from app.simulation.factory import FactorySimulator
from app.simulation.production import calculate_stage_capacities
from app.web.session import reset_web_simulator
from app.web.theme import ACCENT_BLUE, ACCENT_CYAN, STATUS_AMBER, STATUS_GREEN, render_kpi_card


def _safe_save(simulator: FactorySimulator) -> None:
    save_fn = getattr(simulator, "save", None)
    if callable(save_fn):
        save_fn()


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
        render_kpi_card(
            "OEE = K × P × Ka",
            f"%{s['oee_score_pct']:.1f}",
            STATUS_GREEN if s["oee_score_pct"] >= 75 else STATUS_AMBER,
        )
    with o4:
        render_kpi_card(
            "Kullanılabilirlik / Perf.",
            f"%{s['oee_availability_pct']:.0f} / %{s['oee_performance_pct']:.0f}",
            ACCENT_BLUE,
        )
    with o5:
        target_pct = round((s["actual_production"] / max(1, s["daily_target"])) * 100, 1)
        render_kpi_card(
            "Kalite (OEE) / Hedef %",
            f"%{s['oee_quality_pct']:.0f} / %{target_pct}",
            STATUS_GREEN,
        )

    with st.expander("OEE (Toplam Ekipman Etkinliği) Hesaplama Açıklaması"):
        st.markdown(
            "- **OEE = Kullanılabilirlik × Performans × Kalite**\n"
            f"- **Kullanılabilirlik (%{s['oee_availability_pct']:.1f}):** Çalışan makinelerin toplam makine sayısına oranı.\n"
            f"- **Performans (%{s['oee_performance_pct']:.1f}):** Gerçekleşen saatlik üretimin teorik hat kapasitesine "
            f"({s['theoretical_capacity']:.0f} ad/sa) oranı.\n"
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

    # Editable Stages Table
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

    edited_stages_df = st.data_editor(
        pd.DataFrame(stage_rows),
        width="stretch",
        hide_index=True,
        disabled=["Kod", "Sıra", "Üretim Aşaması", "Etkin Kapasite", "Çevrim Süresi (dk/ad)", "Darboğaz"],
        column_config={
            "Nominal Kapasite (ad/sa)": st.column_config.NumberColumn(
                min_value=1,
                max_value=2000,
                step=5,
            ),
            "Durum": st.column_config.SelectboxColumn(
                options=["Çalışıyor", "Bakımda", "Arızalı", "Beklemede"],
            ),
        },
        key="uretim_stages_editor",
    )
    if st.button("Aşama Değişikliklerini Kaydet", type="primary", key="save_stages_btn"):
        stage_map = {stg.stage_id: stg for stg in simulator.stages}
        for _, row in edited_stages_df.iterrows():
            stg = stage_map.get(row["Kod"])
            if stg is not None:
                stg.capacity_per_hour = float(max(1, int(row["Nominal Kapasite (ad/sa)"])))
                stg.status = str(row["Durum"])
        _safe_save(simulator)
        st.success("Üretim aşamaları güncellendi.")
        st.rerun()

    # Orders + Editable Table + Urgent toggle
    st.markdown("**Müşteri Siparişleri ve Üretim Planı**")
    oc1, oc2 = st.columns([3, 1])
    with oc1:
        order_rows = [
            {
                "Sipariş No": o.order_id,
                "Müşteri": o.customer_name,
                "Sipariş Adedi": int(o.quantity),
                "Tamamlanan": int(o.completed_quantity),
                "İlerleme (%)": round((o.completed_quantity / max(1, o.quantity)) * 100.0, 1),
                "Öncelik": "ACİL" if o.is_urgent else "Normal",
                "Termin (Saat)": int(o.due_hour),
                "Durum": "Tamamlandı" if o.is_completed else "Bekliyor",
            }
            for o in simulator.orders
        ]
        edited_orders_df = st.data_editor(
            pd.DataFrame(order_rows),
            width="stretch",
            hide_index=True,
            disabled=["Sipariş No", "İlerleme (%)", "Durum"],
            column_config={
                "Sipariş Adedi": st.column_config.NumberColumn(min_value=1, max_value=100000, step=10),
                "Tamamlanan": st.column_config.NumberColumn(min_value=0, max_value=100000, step=10),
                "Öncelik": st.column_config.SelectboxColumn(options=["Normal", "ACİL"]),
                "Termin (Saat)": st.column_config.NumberColumn(min_value=1, max_value=1000, step=1),
            },
            key="uretim_orders_editor",
        )
        if st.button("Sipariş Değişikliklerini Kaydet", key="save_orders_btn"):
            order_map = {o.order_id: o for o in simulator.orders}
            for _, row in edited_orders_df.iterrows():
                o = order_map.get(row["Sipariş No"])
                if o is not None:
                    o.customer_name = str(row["Müşteri"])
                    o.quantity = int(max(1, row["Sipariş Adedi"]))
                    o.completed_quantity = int(max(0, min(o.quantity, row["Tamamlanan"])))
                    o.is_urgent = str(row["Öncelik"]) == "ACİL"
                    o.due_hour = int(max(1, row["Termin (Saat)"]))
            _safe_save(simulator)
            st.success("Sipariş planı güncellendi.")
            st.rerun()
                    o.completed_quantity = int(
