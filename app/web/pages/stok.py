"""Stok Yönetimi (Inventory Management) page for Streamlit."""

import math

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator


def render_stok_yonetimi(simulator: FactorySimulator) -> None:
    """Render raw material stock table, warnings, replenishment, delays, and logs."""
    st.subheader("Stok Yönetimi")
    st.caption("Hammadde stokları, kritik uyarılar, stok takviyesi, tedarik gecikmeleri ve hareket geçmişi")

    warnings = simulator.get_stock_warnings()
    if warnings:
        for w in warnings:
            st.error(w)
    else:
        st.success("Tüm hammaddeler güvenli stok seviyesinde.")

    critical_only = st.checkbox(
        "Sadece Kritik / Tükenen Malzemeleri Göster",
        value=False,
        key="stok_critical_filter",
    )

    items = simulator.get_inventory_summary()
    if critical_only:
        items = [i for i in items if i["stock_status"] in ("Kritik", "Tükendi")]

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
                    "Minimum Stok": round(item["min_stock"], 1),
                    "Birim": item["unit"],
                    "Birim Maliyet (TL)": round(item["unit_cost"], 1),
                    "Ürün Başına Tüketim": item["consumption_per_unit"],
                    "Stok Durumu": item["stock_status"],
                    "Beklenen Teslimat": eta_text,
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.info("Filtre kriterine uyan kritik malzeme bulunmuyor.")

    with st.container(border=True):
        st.markdown("**Stok İşlemleri ve Tedarik Simülasyonu**")
        mat_options = {f"{m.material_id} - {m.name}": m.material_id for m in simulator.materials}
        c1, c2, c3, c4 = st.columns([2, 1, 1, 1.5])
        chosen_mat = c1.selectbox("Malzeme Seç", options=list(mat_options.keys()), key="stok_mat_sel")
        mat_id = mat_options[chosen_mat]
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

        if c4.button("🚚 Tedarik Gecikmesi (2 sa)", width="stretch", key="stok_delay_btn"):
            simulator.trigger_scenario_supplier_delay(mat_id, delay_hours=2)
            st.rerun()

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
