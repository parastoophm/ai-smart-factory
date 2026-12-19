"""Satın Alma ve Tedarik Yönetimi (Procurement & Suppliers) page for Streamlit."""

import pandas as pd
import streamlit as st

from app.data.models import (
    PO_STATUS_CANCELLED,
    PO_STATUS_DELIVERED,
    PO_STATUS_DRAFT,
    PO_STATUS_ORDERED,
    PO_STATUS_PENDING,
)
from app.simulation.factory import FactorySimulator
from app.web.theme import ACCENT_BLUE, ACCENT_CYAN, STATUS_AMBER, STATUS_GREEN, render_kpi_card


def render_satinalma_tedarik(simulator: FactorySimulator) -> None:
    """Render purchase order creation, tracking, receipts, delays, and supplier KPIs."""
    st.subheader("Satın Alma ve Tedarik Yönetimi")
    st.caption("Tedarikçi seçimi, satın alma siparişi oluşturma, gecikme simülasyonu ve teslim alma")

    suppliers = simulator.get_supplier_performance()
    pos = simulator.purchase_orders

    open_pos = [p for p in pos if p.status not in (PO_STATUS_DELIVERED, PO_STATUS_CANCELLED)]
    delivered_pos = [p for p in pos if p.status == PO_STATUS_DELIVERED]
    avg_on_time = round(
        sum(s["on_time_rate_pct"] for s in suppliers) / max(1, len(suppliers)), 1
    )
    total_spend = round(sum(s["total_spend"] for s in suppliers), 2)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Açık Satın Alma Siparişi", str(len(open_pos)), STATUS_AMBER)
    with k2:
        render_kpi_card("Teslim Edilen Sipariş", str(len(delivered_pos)), STATUS_GREEN)
    with k3:
        render_kpi_card("Ort. Zamanında Teslimat", f"%{avg_on_time:.1f}", ACCENT_BLUE)
    with k4:
        render_kpi_card("Toplam Satın Alma Tutarı", f"{total_spend:,.0f} TL", ACCENT_CYAN)

    # Create Purchase Order Form
    with st.container(border=True):
        st.markdown("**Yeni Satın Alma Siparişi Oluştur**")
        sup_map = {f"{s['supplier_id']} — {s['name']}": s["supplier_id"] for s in suppliers}
        mat_map = {f"{m.material_id} — {m.name} (Stok: {m.current_stock:.0f})": m.material_id for m in simulator.materials}

        with st.form("create_po_form"):
            c1, c2, c3, c4 = st.columns([2, 2, 1, 1.3])
            sel_sup = c1.selectbox("Tedarikçi Seç", list(sup_map.keys()))
            sel_mat = c2.selectbox("Malzeme Seç", list(mat_map.keys()))
            qty = c3.number_input(
                "Miktar",
                min_value=float(simulator.settings.min_order_qty),
                max_value=float(simulator.settings.max_order_qty),
                value=float(max(simulator.settings.min_order_qty, 200.0)),
                step=25.0,
            )
            init_status = c4.selectbox(
                "Başlangıç Durumu",
                options=[PO_STATUS_ORDERED, PO_STATUS_PENDING, PO_STATUS_DRAFT],
            )
            if st.form_submit_button("🛒 Satın Alma Siparişi Oluştur", type="primary"):
                try:
                    po = simulator.create_purchase_order(
                        supplier_id=sup_map[sel_sup],
                        material_id=mat_map[sel_mat],
                        quantity=float(qty),
                        initial_status=init_status,
                    )
                    st.success(
                        f"{po.po_id} oluşturuldu ({po.material_name}, {po.quantity:.0f} br, "
                        f"Toplam Maliyet: {po.total_cost:,.0f} TL, Beklenen Saat: {po.expected_hour})."
                    )
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # Purchase Orders Table & Actions
    st.markdown("**Satın Alma Siparişleri Takibi**")
    if pos:
        po_rows = [
            {
                "Sipariş ID": p.po_id,
                "Tedarikçi": p.supplier_name,
                "Malzeme": p.material_name,
                "Miktar": p.quantity,
                "Teslim Alınan": p.received_quantity,
                "Toplam Maliyet (TL)": f"{p.total_cost:,.0f}",
                "Sipariş Saati": f"Saat {p.order_hour}",
                "Beklenen Varış": f"Saat {p.expected_hour}",
                "Durum": p.status,
            }
            for p in reversed(pos)
        ]
        st.dataframe(pd.DataFrame(po_rows), width="stretch", hide_index=True)

        actionable = [p for p in pos if p.status not in (PO_STATUS_DELIVERED, PO_STATUS_CANCELLED)]
        if actionable:
            with st.container(border=True):
                po_opts = {f"{p.po_id} — {p.material_name} ({p.status})": p.po_id for p in reversed(actionable)}
                sel_po_lbl = st.selectbox("İşlem Yapılacak Sipariş", list(po_opts.keys()), key="po_action_sel")
                po_id = po_opts[sel_po_lbl]
                target_po = simulator.procurement_manager.get_order(po_id)
                remaining = max(0.0, target_po.quantity - target_po.received_quantity)

                a1, a2, a3, a4 = st.columns(4)
                if a1.button("📦 Tamamını Teslim Al", type="primary", width="stretch", key="po_rec_full"):
                    try:
                        simulator.receive_purchase_order(po_id)
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

                if a2.button("🚚 Gecikme Simüle Et", width="stretch", key="po_delay_btn"):
                    try:
                        simulator.simulate_purchase_order_delay(po_id)
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

                if a3.button("✓ Onayla / Gönder", width="stretch", key="po_approve_btn"):
                    try:
                        simulator.approve_purchase_order(po_id)
                        st.rerun()
                    except ValueError as exc:
                        st.warning(str(exc))

                if a4.button("✕ İptal Et", width="stretch", key="po_cancel_btn"):
                    try:
                        simulator.cancel_purchase_order(po_id)
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

                if remaining > 1:
                    pc1, pc2 = st.columns([2, 1])
                    part_qty = pc1.number_input(
                        "Kısmi Teslimat Miktarı",
                        min_value=1.0,
                        max_value=float(remaining),
                        value=round(remaining / 2.0, 1),
                        key="po_part_qty",
                    )
                    if pc2.button("Kısmi Teslim Al", width="stretch", key="po_rec_part"):
                        try:
                            simulator.receive_purchase_order(po_id, receive_quantity=float(part_qty))
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
    else:
        st.info("Henüz satın alma siparişi oluşturulmadı.")

    # Supplier Performance Table
    st.markdown("**Tedarikçi Performans İzleme**")
    sup_rows = [
        {
            "Kod": s["supplier_id"],
            "Tedarikçi Adı": s["name"],
            "Güvenilirlik (%)": s["reliability_pct"],
            "Normal Teslimat (sa)": s["normal_lead_time_hours"],
            "Toplam Sipariş": s["total_orders"],
            "Teslim Edilen": s["delivered_orders"],
            "Ort. Teslimat Süresi (sa)": s["avg_delivery_time"],
            "Zamanında Teslimat (%)": s["on_time_rate_pct"],
            "Ort. Sipariş Maliyeti (TL)": f"{s['avg_purchase_cost']:,.0f}",
        }
        for s in suppliers
    ]
    st.dataframe(pd.DataFrame(sup_rows), width="stretch", hide_index=True)
