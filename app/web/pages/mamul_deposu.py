"""Mamül Deposu ve Sevkiyat sayfası: bitmiş ürün stoğu, hedeflere sevkiyat, elle depo çıkışı."""

import pandas as pd
import streamlit as st

from app.data.models_ext import SHIPMENT_CANCELLED, SHIPMENT_DELIVERED, SHIPMENT_IN_TRANSIT
from app.simulation.factory import FactorySimulator
from app.web.ui_helpers import run_action, show_flash

PAGE = "mamul"
STATUS_ICON = {SHIPMENT_IN_TRANSIT: "🚚", SHIPMENT_DELIVERED: "✅", SHIPMENT_CANCELLED: "⛔"}
REASONS = ["Numune", "Fire / hasar", "Sayım düzeltmesi", "İç kullanım", "Diğer"]


def render_mamul_deposu(simulator: FactorySimulator) -> None:
    st.subheader("Mamül Deposu ve Sevkiyat")
    st.caption("Üretilen ve kalite kontrolden geçen ürünler burada birikir. "
               "Onları hedef fabrikalara gönderebilir veya elle depodan çıkarabilirsiniz.")
    with st.expander("Bu sayfa nasıl çalışır?"):
        st.markdown(
            "- **Stok** = başlangıç stoğu + kabul edilen üretim − sevkiyatlar − elle çıkışlar. "
            "Ayrı bir sayaç yoktur, bu yüzden tutarsızlık olmaz.\n"
            "- **Sevkiyat:** hedefi ve miktarı seçersiniz. Ürün hemen depodan düşer, taşıma süresi sonunda "
            "*Teslim Edildi* olur. Yoldayken iptal ederseniz ürünler depoya geri döner.\n"
            "- **Gelir** hâlâ üretim anında hesaplanır; sevkiyat yalnızca stok hareketi ve nakliye maliyeti oluşturur.\n"
            "- Depo dolarsa uyarı çıkar, ancak üretim durdurulmaz."
        )
    show_flash(PAGE)

    sm = simulator.get_logistics_summary()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Depodaki ürün", f"{sm['finished_goods_stock']:,} adet", f"Doluluk %{sm['finished_goods_fill_pct']:.0f}", delta_color="off")
    c2.metric("Yolda", f"{sm['units_in_transit']:,} adet", f"{sm['shipments_in_transit']} sevkiyat", delta_color="off")
    c3.metric("Teslim edilen", f"{sm['units_delivered']:,} adet")
    c4.metric("Toplam nakliye maliyeti", f"{sm['total_logistics_cost']:,.0f} TL")
    if sm["finished_goods_fill_pct"] >= 90:
        st.warning("Mamül deposu neredeyse dolu. Ürünleri sevk edin veya depodan çıkarın.")

    stock = int(sm["finished_goods_stock"])
    destinations = {d.destination_id: d for d in simulator.destinations}
    now = simulator.settings.current_hour

    left, right = st.columns(2)

    # ------------------------------------------------------------ sevkiyat oluştur
    with left, st.container(border=True):
        st.markdown("**Sevkiyat Oluştur**")
        if not destinations:
            st.info("Önce aşağıdan bir sevkiyat hedefi ekleyin.")
        elif stock <= 0:
            st.info("Depoda gönderilecek ürün yok. Üretim yapıldıkça stok oluşur.")
        else:
            did = st.selectbox(
                "Hedef fabrika", list(destinations),
                format_func=lambda x: f"{destinations[x].name} — {destinations[x].transit_hours} saat, "
                                      f"{destinations[x].cost_per_unit:,.0f} TL/adet",
                key="lg_ship_dest")
            qty = st.number_input("Miktar (adet)", min_value=1, max_value=stock, value=min(50, stock),
                                  step=10, key="lg_ship_qty")
            d = destinations[did]
            st.caption(f"**Etki:** depo {stock:,} → {stock - qty:,} adet; nakliye maliyeti {qty * d.cost_per_unit:,.0f} TL; "
                       f"varış: Saat {now + d.transit_hours}.")
            if st.button("Sevk Et", width="stretch", key="lg_ship_btn"):
                run_action(PAGE, lambda: simulator.create_shipment(did, int(qty)),
                           f"{int(qty)} adet ürün {d.name} hedefine yola çıktı.")

    # ------------------------------------------------------------ elle çıkış
    with right, st.container(border=True):
        st.markdown("**Depodan Elle Çıkış**")
        if stock <= 0:
            st.info("Depoda çıkarılacak ürün yok.")
        else:
            wqty = st.number_input("Miktar (adet)", min_value=1, max_value=stock, value=1, step=1, key="lg_wd_qty")
            reason = st.selectbox("Neden", REASONS, key="lg_wd_reason")
            if reason == "Diğer":
                reason = st.text_input("Nedeni yazın", key="lg_wd_other", max_chars=80)
            st.caption(f"**Etki:** depo {stock:,} → {stock - wqty:,} adet.")
            if st.button("Depodan Çıkar", width="stretch", key="lg_wd_btn"):
                run_action(PAGE, lambda: simulator.withdraw_finished_goods(int(wqty), reason),
                           f"{int(wqty)} adet ürün depodan çıkarıldı ({reason}).")

    # ------------------------------------------------------------ sevkiyat listesi
    st.markdown("**Sevkiyatlar**")
    if simulator.shipments:
        st.dataframe(pd.DataFrame([{
            "No": s.shipment_id, "Hedef": s.destination_name, "Miktar": s.quantity,
            "Çıkış": f"Saat {s.created_hour}", "Varış": f"Saat {s.arrival_hour}",
            "Durum": f"{STATUS_ICON.get(s.status, '')} {s.status}", "Nakliye (TL)": s.shipping_cost,
        } for s in reversed(simulator.shipments)]), width="stretch", hide_index=True)
        transit = [s for s in simulator.shipments if s.status == SHIPMENT_IN_TRANSIT]
        if transit:
            cc1, cc2 = st.columns([3, 1])
            sid = cc1.selectbox("İptal edilecek sevkiyat", [s.shipment_id for s in transit], key="lg_cancel_sel",
                                format_func=lambda x: next(f"{s.shipment_id} — {s.destination_name}, {s.quantity} adet"
                                                           for s in transit if s.shipment_id == x))
            if cc2.button("İptal Et", width="stretch", key="lg_cancel_btn"):
                run_action(PAGE, lambda: simulator.cancel_shipment(sid), f"{sid} iptal edildi; ürünler depoya döndü.")
    else:
        st.info("Henüz sevkiyat yok.")

    if simulator.withdrawals:
        st.markdown("**Elle Depo Çıkışları**")
        st.dataframe(pd.DataFrame([{
            "No": w.withdrawal_id, "Saat": f"Saat {w.hour}", "Miktar": w.quantity, "Neden": w.reason,
        } for w in reversed(simulator.withdrawals)]), width="stretch", hide_index=True)

    # ------------------------------------------------------------ hedefler
    with st.expander("Sevkiyat Hedeflerini Yönet"):
        if destinations:
            st.dataframe(pd.DataFrame([{
                "No": d.destination_id, "Ad": d.name, "Taşıma süresi (saat)": d.transit_hours,
                "Nakliye (TL/adet)": d.cost_per_unit,
            } for d in destinations.values()]), width="stretch", hide_index=True)
            eid = st.selectbox("Düzenlenecek / silinecek hedef", list(destinations),
                               format_func=lambda x: f"{x} — {destinations[x].name}", key="lg_dest_sel")
            sel = destinations[eid]
            e1, e2, e3 = st.columns(3)
            ename = e1.text_input("Ad", value=sel.name, key=f"lg_dest_name_{eid}", max_chars=60)
            ehours = e2.number_input("Taşıma süresi (saat)", min_value=1, max_value=240, value=int(sel.transit_hours),
                                     step=1, key=f"lg_dest_hours_{eid}")
            ecost = e3.number_input("Nakliye (TL/adet)", min_value=0.0, max_value=100000.0,
                                    value=float(sel.cost_per_unit), step=1.0, key=f"lg_dest_cost_{eid}")
            b1, b2 = st.columns(2)
            if b1.button("Hedefi Güncelle", width="stretch", key="lg_dest_edit_btn"):
                run_action(PAGE, lambda: simulator.edit_destination(eid, ename, int(ehours), float(ecost)),
                           f"{eid} güncellendi.")
            if b2.button("Hedefi Sil", width="stretch", key="lg_dest_del_btn"):
                run_action(PAGE, lambda: simulator.delete_destination(eid), f"{eid} silindi.")
        st.markdown("**Yeni Hedef Ekle**")
        n1, n2, n3 = st.columns(3)
        nname = n1.text_input("Ad", key="lg_new_name", max_chars=60)
        nhours = n2.number_input("Taşıma süresi (saat)", min_value=1, max_value=240, value=6, step=1, key="lg_new_hours")
        ncost = n3.number_input("Nakliye (TL/adet)", min_value=0.0, max_value=100000.0, value=8.0, step=1.0, key="lg_new_cost")
        if st.button("Hedef Ekle", width="stretch", key="lg_new_btn"):
            run_action(PAGE, lambda: simulator.add_destination(nname, int(nhours), float(ncost)),
                       f"{nname.strip()} hedef olarak eklendi.")
