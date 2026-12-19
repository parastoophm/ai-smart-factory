"""Stok Yönetimi (Advanced Inventory Management & Material CRUD) page."""

import math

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


def render_stok_yonetimi(simulator: FactorySimulator) -> None:
    """Render inventory KPIs, 5-status table, CRUD tabs, delays, charts, and logs."""
    st.subheader("Stok Yönetimi")
    st.caption("Malzeme ekleme/düzenleme/silme, emniyet stoğu, ROP, stok devir hızı ve hareket geçmişi")

    kpis = simulator.get_inventory_kpis()
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Toplam Stok Değeri", f"{kpis['total_stock_value']:,.0f} TL", ACCENT_BLUE)
    with k2:
        render_kpi_card("Kritik Malzeme Sayısı", str(kpis["critical_count"]), STATUS_RED if kpis["critical_count"] > 0 else STATUS_GREEN)
    with k3:
        render_kpi_card("Toplam Malzeme Sayısı", str(kpis["total_materials_count"]), ACCENT_CYAN)
    with k4:
        render_kpi_card("Toplam Tüketim", f"{kpis['total_consumed_units']:,.0f} br", STATUS_AMBER)
    with k5:
        render_kpi_card("Stok Devir / Ortalama", f"{kpis['inventory_turnover']:.2f}x / {kpis['avg_stock_level']:.0f}", ACCENT_BLUE)

    warnings = simulator.get_stock_warnings()
    if warnings:
        for w in warnings:
            st.error(w)
    else:
        st.success("Tüm hammaddeler güvenli stok seviyesinde.")

    critical_only = st.checkbox(
        "Sadece Kritik / Düşük / Tükenen Malzemeleri Göster",
        value=False,
        key="stok_critical_filter",
    )

    items = simulator.get_inventory_summary()
    if critical_only:
        items = [i for i in items if i["stock_status"] in ("Kritik", "Düşük Stok", "Tükendi", "Sipariş Verildi")]

    if items:
        rows = []
        for item in items:
            if item["pending_delivery_qty"] > 0:
                eta_text = (
                    f"{item['pending_delivery_qty']:.0f} {item['unit']} "
                    f"(Saat {item['delivery_eta_hour']}"
                    f"{' - Gecikmeli' if item['delivery_delayed'] else ''})"
                )
            else:
                eta_text = "-"
            rows.append(
                {
                    "Kod": item["material_id"],
                    "Malzeme Adı": item["name"],
                    "Mevcut Stok": round(item["current_stock"], 1),
                    "Min. Stok": round(item["min_stock"], 1),
                    "Emniyet Stoğu": round(item["safety_stock"], 1),
                    "ROP": round(item["reorder_point"], 1),
                    "Birim": item["unit"],
                    "Birim Maliyet (TL)": round(item["unit_cost"], 1),
                    "Stok Değeri (TL)": f"{item['stock_value']:,.0f}",
                    "BOM Tüketim": item["consumption_per_unit"],
                    "Stok Durumu": item["stock_status"],
                    "Beklenen Teslimat": eta_text,
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.info("Filtre kriterine uyan malzeme bulunmuyor.")

    # Inventory Operations Tabs (Add/Delay, Edit, Create/Delete)
    tab_quick, tab_edit, tab_crud = st.tabs(
        ["➕ Stok Ekle / Gecikme", "✏ Malzeme Düzenle", "🆕 Yeni Malzeme Ekle / Sil"]
    )

    mat_options = {f"{m.material_id} - {m.name}": m for m in simulator.materials}

    with tab_quick:
        c1, c2, c3, c4 = st.columns([2, 1, 1, 1.5])
        chosen_mat_lbl = c1.selectbox("Malzeme Seç", options=list(mat_options.keys()), key="stok_mat_sel")
        mat_id = mat_options[chosen_mat_lbl].material_id
        qty_raw = c2.text_input("Miktar", value="200", key="stok_qty_input")

        if c3.button("+ Stok Ekle", type="primary", width="stretch", key="stok_add_btn"):
            try:
                qty = float(qty_raw.strip())
                if not math.isfinite(qty) or qty <= 0 or qty > 1_000_000:
                    raise ValueError("Miktar 0'dan büyük ve 1.000.000'dan küçük olmalıdır.")
                simulator.add_material_stock(mat_id, qty)
                st.rerun()
            except ValueError as exc:
                st.error(f"Geçersiz miktar: {exc}")

        if c4.button("🚚 Tedarik Gecikmesi", width="stretch", key="stok_delay_btn"):
            simulator.trigger_scenario_supplier_delay(mat_id)
            st.rerun()

    with tab_edit:
        edit_lbl = st.selectbox("Düzenlenecek Malzeme", options=list(mat_options.keys()), key="stok_edit_sel")
        emat = mat_options[edit_lbl]
        with st.form("edit_material_form"):
            ec1, ec2, ec3 = st.columns(3)
            e_code = ec1.text_input("Malzeme Kodu", value=emat.material_id)
            e_name = ec2.text_input("Malzeme Adı", value=emat.name)
            e_unit = ec3.text_input("Birim", value=emat.unit)

            ec4, ec5, ec6 = st.columns(3)
            e_cur = ec4.number_input("Mevcut Stok", min_value=0.0, max_value=1_000_000.0, value=float(emat.current_stock))
            e_min = ec5.number_input("Minimum Stok", min_value=0.0, max_value=500_000.0, value=float(emat.min_stock))
            e_safe = ec6.number_input("Emniyet Stoğu", min_value=0.0, max_value=500_000.0, value=float(emat.safety_stock))

            ec7, ec8, ec9 = st.columns(3)
            e_rop = ec7.number_input("Yeniden Sipariş Noktası (ROP)", min_value=0.0, max_value=500_000.0, value=float(emat.reorder_point))
            e_cost = ec8.number_input("Birim Maliyet (TL)", min_value=0.0, max_value=500_000.0, value=float(emat.unit_cost))
            e_bom = ec9.number_input("Ürün Başına Tüketim", min_value=0.0, max_value=1000.0, value=float(emat.consumption_per_unit), step=0.5)

            if st.form_submit_button("💾 Değişiklikleri Kaydet", type="primary"):
                try:
                    simulator.edit_material(
                        original_material_id=emat.material_id,
                        new_material_id=e_code,
                        name=e_name,
                        current_stock=float(e_cur),
                        min_stock=float(e_min),
                        safety_stock=float(e_safe),
                        reorder_point=float(e_rop),
                        max_stock=max(float(emat.max_stock), float(e_cur), float(e_min), 1.0),
                        unit=e_unit,
                        unit_cost=float(e_cost),
                        consumption_per_unit=float(e_bom),
                    )
                    st.success(f"{e_name} güncellendi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with tab_crud:
        st.markdown("**Yeni Malzeme Oluştur**")
        with st.form("add_new_material_form"):
            nc1, nc2, nc3 = st.columns(3)
            n_code = nc1.text_input("Yeni Malzeme Kodu", value=f"MAT-{len(simulator.materials) + 1:02d}")
            n_name = nc2.text_input("Malzeme Adı", placeholder="Örn: Koltuk Kumaşı")
            n_unit = nc3.text_input("Birim", value="adet")

            nc4, nc5, nc6 = st.columns(3)
            n_cur = nc4.number_input("Başlangıç Stoğu", min_value=0.0, max_value=1_000_000.0, value=400.0)
            n_min = nc5.number_input("Minimum Stok", min_value=0.0, max_value=500_000.0, value=100.0)
            n_safe = nc6.number_input("Emniyet Stoğu", min_value=0.0, max_value=500_000.0, value=80.0)

            nc7, nc8, nc9 = st.columns(3)
            n_rop = nc7.number_input("ROP", min_value=0.0, max_value=500_000.0, value=180.0)
            n_cost = nc8.number_input("Birim Maliyet (TL)", min_value=0.0, max_value=500_000.0, value=50.0)
            n_bom = nc9.number_input("Ürün Başına Tüketim", min_value=0.0, max_value=1000.0, value=1.0)

            if st.form_submit_button("🆕 Malzemeyi Ekle", type="primary"):
                try:
                    simulator.add_new_material(
                        material_id=n_code,
                        name=n_name,
                        current_stock=float(n_cur),
                        min_stock=float(n_min),
                        safety_stock=float(n_safe),
                        reorder_point=float(n_rop),
                        max_stock=max(2000.0, float(n_cur) * 2.0),
                        unit=n_unit,
                        unit_cost=float(n_cost),
                        consumption_per_unit=float(n_bom),
                    )
                    st.success(f"{n_name} sisteme eklendi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

        st.markdown("**Malzeme Sil**")
        dc1, dc2, dc3 = st.columns([2, 1.2, 1])
        del_lbl = dc1.selectbox("Silinecek Malzeme", options=list(mat_options.keys()), key="stok_del_sel")
        confirm_del = dc2.checkbox("Silme işlemini onaylıyorum", key="stok_del_confirm")
        if dc3.button("🗑 Malzemeyi Sil", width="stretch", key="stok_del_btn"):
            if not confirm_del:
                st.warning("Silmek için onay kutusunu işaretleyin.")
            else:
                try:
                    removed = simulator.delete_material(mat_options[del_lbl].material_id)
                    st.success(f"{removed} silindi.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    # Chart & Recent Movements
    fig, ax = create_styled_figure(figsize=(9.5, 2.6))
    names = [m.name for m in simulator.materials]
    stocks = [m.current_stock for m in simulator.materials]
    rops = [m.reorder_point for m in simulator.materials]
    x = list(range(len(names)))
    w = 0.35
    ax.bar([i - w / 2 for i in x], stocks, width=w, color=ACCENT_CYAN, label="Mevcut Stok")
    ax.bar([i + w / 2 for i in x], rops, width=w, color=STATUS_AMBER, label="ROP Eşiği")
    ax.set_xticks(x)
    ax.set_xticklabels([n[:14] for n in names], fontsize=8)
    ax.legend(fontsize=8)
    style_axes(ax, "Hammadde Stok Seviyeleri vs. Yeniden Sipariş Noktası (ROP)", "Birim")
    fig.tight_layout(pad=1.2)
    st.pyplot(fig, width="stretch")

    st.markdown("**Son Stok Hareketleri**")
    movements = simulator.get_stock_movements(limit=40)
    if movements:
        mv_rows = [
            {
                "Saat": f"Saat {mv.hour}",
                "Malzeme": mv.material_name,
                "Hareket Türü": mv.movement_type,
                "Miktar Değişimi": f"{mv.change_qty:+.0f}",
                "Açıklama": mv.note,
            }
            for mv in movements
        ]
        st.dataframe(pd.DataFrame(mv_rows), width="stretch", hide_index=True)
    else:
        st.info("Henüz stok hareketi kaydedilmedi.")
