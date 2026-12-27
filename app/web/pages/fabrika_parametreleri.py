"""Fabrika Parametreleri (Central Factory Configuration) page for Streamlit."""

import streamlit as st

from app.simulation.machines import REPAIR_DISTRIBUTIONS
from app.simulation.factory import FactorySimulator


def render_fabrika_parametreleri(simulator: FactorySimulator) -> None:
    """Central configuration hub (Single Source of Truth) across categories A–E."""
    st.subheader("Fabrika Parametreleri (Merkezi Yapılandırma)")
    st.caption("Tüm üretim, stok, tedarik, makine ve kalite parametrelerini tek merkezden yönetin")

    tab_prod, tab_inv, tab_sup, tab_mac, tab_qual = st.tabs(
        [
            "⚙ Üretim",
            "📦 Stok",
            "🚚 Tedarik",
            "🔧 Makineler",
            "✅ Kalite",
        ]
    )

    s = simulator.settings

    # --- A. Production Parameters ---
    with tab_prod:
        st.markdown("**A. Üretim Parametreleri**")
        with st.form("cfg_prod_form"):
            c1, c2, c3 = st.columns(3)
            cap = c1.number_input("Saatlik Hat Kapasitesi (ad/sa)", min_value=1.0, max_value=5000.0, value=float(s.configured_hourly_capacity), step=5.0)
            shift_hrs = c2.number_input("Günlük Çalışma Süresi (saat)", min_value=1, max_value=24, value=int(s.shift_hours), step=1)
            shifts = c3.number_input("Vardiya Sayısı", min_value=1, max_value=3, value=int(s.num_shifts), step=1)

            c4, c5, c6 = st.columns(3)
            days_wk = c4.number_input("Haftalık Çalışma Günü", min_value=1, max_value=7, value=int(s.working_days_per_week), step=1)
            lines = c5.number_input("Üretim Hattı Sayısı", min_value=1, max_value=10, value=int(s.num_production_lines), step=1)
            st.session_state["_cfg_machine_count"] = len(simulator.machines)
            c6.metric("Aktif Makine Sayısı", f"{len(simulator.machines)} adet")

            c7, c8, c9 = st.columns(3)
            init_qty = c7.number_input("Başlangıç Üretim Miktarı", min_value=0, max_value=100000, value=int(s.initial_production_qty), step=10)
            target = c8.number_input("Günlük Üretim Hedefi (adet)", min_value=1, max_value=500000, value=int(s.daily_target), step=20)
            speed = c9.slider("Üretim Hızı Çarpanı", min_value=0.25, max_value=1.50, value=float(s.speed_multiplier), step=0.05)

            if st.form_submit_button("💾 Üretim Parametrelerini Kaydet", type="primary"):
                try:
                    simulator.configure_production_parameters(
                        configured_hourly_capacity=cap,
                        shift_hours=int(shift_hrs),
                        num_shifts=int(shifts),
                        working_days_per_week=int(days_wk),
                        num_production_lines=int(lines),
                        daily_target=int(target),
                        speed_multiplier=float(speed),
                        initial_production_qty=int(init_qty),
                        storage_capacity=s.storage_capacity,
                    )
                    st.success("Üretim parametreleri güncellendi ve motora bağlandı.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # --- B. Inventory Parameters ---
    with tab_inv:
        st.markdown("**B. Stok ve Depo Parametreleri**")
        with st.form("cfg_storage_form"):
            storage_cap = st.number_input(
                "Toplam Depo Kapasitesi (birim)",
                min_value=100.0,
                max_value=1_000_000.0,
                value=float(s.storage_capacity),
                step=500.0,
            )
            if st.form_submit_button("Depo Kapasitesini Güncelle"):
                simulator.settings.storage_capacity = round(float(storage_cap), 1)
                simulator.save()
                st.success("Depo kapasitesi güncellendi.")
                st.rerun()

        mat_map = {f"{m.material_id} - {m.name}": m for m in simulator.materials}
        sel_mat_lbl = st.selectbox("Düzenlenecek Malzeme", list(mat_map.keys()), key="cfg_mat_sel")
        mat = mat_map[sel_mat_lbl]
        with st.form("cfg_mat_form"):
            mc1, mc2, mc3 = st.columns(3)
            cur_s = mc1.number_input("Mevcut / Başlangıç Stok", min_value=0.0, max_value=1_000_000.0, value=float(mat.current_stock))
            min_s = mc2.number_input("Minimum Stok", min_value=0.0, max_value=500_000.0, value=float(mat.min_stock))
            safe_s = mc3.number_input("Emniyet Stoğu (Safety Stock)", min_value=0.0, max_value=500_000.0, value=float(mat.safety_stock))

            mc4, mc5, mc6 = st.columns(3)
            rop_s = mc4.number_input("Yeniden Sipariş Noktası (ROP)", min_value=0.0, max_value=500_000.0, value=float(mat.reorder_point))
            max_s = mc5.number_input("Maksimum Stok Seviyesi", min_value=1.0, max_value=2_000_000.0, value=float(mat.max_stock))
            cost_s = mc6.number_input("Birim Maliyet (TL)", min_value=0.0, max_value=500_000.0, value=float(mat.unit_cost))

            bom_s = st.number_input("Ürün Başına Tüketim (BOM)", min_value=0.0, max_value=1000.0, value=float(mat.consumption_per_unit), step=0.5)

            b_save, b_rop = st.columns(2)
            if b_save.form_submit_button("💾 Malzeme Parametrelerini Kaydet", type="primary"):
                try:
                    simulator.edit_material(
                        original_material_id=mat.material_id,
                        new_material_id=mat.material_id,
                        name=mat.name,
                        current_stock=cur_s,
                        min_stock=min_s,
                        safety_stock=safe_s,
                        reorder_point=rop_s,
                        max_stock=max_s,
                        unit=mat.unit,
                        unit_cost=cost_s,
                        consumption_per_unit=bom_s,
                    )
                    st.success(f"{mat.name} stok parametreleri güncellendi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

            if b_rop.form_submit_button("📐 ROP'u Formülle Otomatik Hesapla"):
                new_rop = simulator.recalculate_material_rop(mat.material_id)
                st.success(f"Yeni ROP = {new_rop:.1f} {mat.unit} (Talep × Tedarik + Emniyet Stoğu)")
                st.rerun()

    # --- C. Supplier Parameters ---
    with tab_sup:
        st.markdown("**C. Tedarik ve Sipariş Parametreleri**")
        with st.form("cfg_sup_form"):
            sc1, sc2, sc3 = st.columns(3)
            lead_t = sc1.number_input("Normal Teslimat Süresi (saat)", min_value=1, max_value=72, value=int(s.normal_delivery_time_hours))
            delay_t = sc2.number_input("Varsayılan Gecikme Süresi (saat)", min_value=1, max_value=72, value=int(s.supplier_delay_hours))
            rel = sc3.slider("Tedarikçi Güvenilirliği", min_value=0.10, max_value=1.00, value=float(s.supplier_reliability), step=0.02)

            sc4, sc5, sc6 = st.columns(3)
            ord_cost = sc4.number_input("Sipariş Verme Maliyeti (TL)", min_value=0.0, max_value=100_000.0, value=float(s.ordering_cost), step=50.0)
            min_oq = sc5.number_input("Minimum Sipariş Miktarı", min_value=1.0, max_value=10_000.0, value=float(s.min_order_qty), step=10.0)
            max_oq = sc6.number_input("Maksimum Sipariş Miktarı", min_value=10.0, max_value=100_000.0, value=float(s.max_order_qty), step=50.0)

            if st.form_submit_button("💾 Tedarik Parametrelerini Kaydet", type="primary"):
                try:
                    simulator.configure_supplier_parameters(
                        normal_delivery_time_hours=int(lead_t),
                        supplier_delay_hours=int(delay_t),
                        supplier_reliability=float(rel),
                        ordering_cost=float(ord_cost),
                        min_order_qty=float(min_oq),
                        max_order_qty=float(max_oq),
                    )
                    st.success("Tedarik parametreleri güncellendi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # --- D. Machine Parameters ---
    with tab_mac:
        st.markdown("**D. Makine Parametreleri (Makine Bazlı)**")
        mac_map = {f"{m.machine_id} — {m.name}": m for m in simulator.machines}
        sel_mac_lbl = st.selectbox("Yapılandırılacak Makine", list(mac_map.keys()), key="cfg_mac_sel")
        mac = mac_map[sel_mac_lbl]
        with st.form("cfg_mac_form"):
            mc1, mc2, mc3 = st.columns(3)
            m_name = mc1.text_input("Makine Adı", value=mac.name)
            m_cap = mc2.number_input("Üretim Kapasitesi (ad/sa)", min_value=1.0, max_value=5000.0, value=float(mac.capacity_per_hour))
            m_proc = mc3.number_input("İşlem Süresi (dk/ad)", min_value=0.05, max_value=600.0, value=float(mac.processing_time_min), step=0.05)
            st.caption("Kapasite = 60 ÷ işlem süresi. İkisinden birini değiştirirseniz diğeri otomatik güncellenir.")

            mc4, mc5, mc6 = st.columns(3)
            m_spd = mc4.slider("Çalışma Hızı Çarpanı", min_value=0.2, max_value=2.5, value=float(mac.operating_speed), step=0.05)
            m_fail = mc5.number_input("Saatlik Arıza Olasılığı (%)", min_value=0.0, max_value=50.0, value=round(mac.failure_probability * 100.0, 2), step=0.5)
            m_rep = mc6.number_input("Ort. Onarım Süresi (saat)", min_value=1, max_value=48, value=int(mac.avg_repair_hours))

            mc7, mc8, mc9 = st.columns(3)
            m_mdur = mc7.number_input("Bakım Süresi (saat)", min_value=1, max_value=24, value=int(mac.maintenance_duration_hours))
            m_mint = mc8.number_input("Periyodik Bakım Aralığı (sa, 0=kapalı)", min_value=0, max_value=500, value=int(mac.maintenance_interval_hours))
            m_cost = mc9.number_input("Saatlik İşletme Maliyeti (TL)", min_value=0.0, max_value=50000.0, value=float(mac.hourly_operating_cost), step=10.0)
            m_dist = st.selectbox(
                "Onarım Süresi Dağılımı (rastgele arızalarda)", REPAIR_DISTRIBUTIONS,
                index=REPAIR_DISTRIBUTIONS.index(mac.repair_distribution) if mac.repair_distribution in REPAIR_DISTRIBUTIONS else 0,
                key=f"m_dist_{mac.machine_id}",
                help="Sabit: her onarım tam ortalama süre sürer. Üstel: ortalaması bu süre olan üstel dağılım. "
                     "Üçgen: ortalamanın %50 ile %150'si arasında, en olası değeri ortalama olan dağılım.")
            st.caption("Rastgele arızalar, onarım süresi dolunca kendiliğinden onarılır. "
                       "\"Arıza Oluştur\" ile yaptığınız arızalar ise elle onarılana kadar sürer.")

            if st.form_submit_button("💾 Makine Parametrelerini Kaydet", type="primary"):
                try:
                    simulator.configure_machine(
                        machine_id=mac.machine_id,
                        name=m_name,
                        capacity_per_hour=float(m_cap),
                        processing_time_min=float(m_proc),
                        operating_speed=float(m_spd),
                        failure_probability=float(m_fail) / 100.0,
                        avg_repair_hours=int(m_rep),
                        maintenance_duration_hours=int(m_mdur),
                        maintenance_interval_hours=int(m_mint),
                        hourly_operating_cost=float(m_cost),
                        repair_distribution=m_dist,
                    )
                    st.success(f"{mac.machine_id} parametreleri güncellendi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # --- E. Quality Parameters ---
    with tab_qual:
        st.markdown("**E. Kalite Kontrol Parametreleri**")
        with st.form("cfg_qual_form"):
            qc1, qc2, qc3 = st.columns(3)
            q_def = qc1.number_input("Temel Hata Oranı (%)", min_value=0.0, max_value=80.0, value=round(s.base_defect_rate * 100.0, 2), step=0.5)
            q_lvl = qc2.slider("Denetim Seviyesi (Çarpan)", min_value=0.5, max_value=3.0, value=float(s.inspection_level), step=0.25)
            q_cap = qc3.number_input("Saatlik Denetim Kapasitesi (ad/sa)", min_value=1.0, max_value=10000.0, value=float(s.inspection_capacity_per_hour), step=5.0)

            qc4, qc5, qc6 = st.columns(3)
            q_rew = qc4.number_input("Yeniden İşleme Payı (%)", min_value=0.0, max_value=100.0, value=round(s.rework_rate * 100.0, 1), step=5.0)
            q_scr = qc5.number_input("Hurda Payı (%)", min_value=0.0, max_value=100.0, value=round(s.scrap_rate * 100.0, 1), step=5.0)
            q_hcost = qc6.number_input("Saatlik Kalite Sabit Maliyeti (TL)", min_value=0.0, max_value=50000.0, value=float(s.qc_hourly_cost), step=25.0)

            qc7, qc8 = st.columns(2)
            q_rcost = qc7.number_input("Yeniden İşleme Birim Maliyeti (TL)", min_value=0.0, max_value=50000.0, value=float(s.rework_unit_cost), step=5.0)
            q_scost = qc8.number_input("Hurda / Hata Birim Maliyeti (TL)", min_value=0.0, max_value=50000.0, value=float(s.defect_unit_cost), step=10.0)

            if st.form_submit_button("💾 Kalite Parametrelerini Kaydet", type="primary"):
                try:
                    simulator.configure_quality_parameters(
                        base_defect_rate=float(q_def) / 100.0,
                        inspection_level=float(q_lvl),
                        inspection_capacity_per_hour=float(q_cap),
                        rework_rate=float(q_rew) / 100.0,
                        scrap_rate=float(q_scr) / 100.0,
                        rework_unit_cost=float(q_rcost),
                        scrap_unit_cost=float(q_scost),
                        qc_hourly_cost=float(q_hcost),
                    )
                    st.success("Kalite parametreleri kaydedildi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
