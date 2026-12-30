"""Arıza ve Olaylar sayfası: her senaryonun değerleri kullanıcı tarafından değiştirilebilir.

Her senaryo kartında önce değerleri seçersiniz, sonra altındaki "etki" satırıyla
sonucu görürsünüz, en son butona basarsınız. Önizlemeler motor tarafından hesaplanır ve
gerçek fabrikayı değiştirmez.
"""

import pandas as pd
import streamlit as st

from app.data.models import INCIDENT_ACTIVE, MACHINE_STATUS_FAILED
from app.simulation.factory import FactorySimulator

FLASH_KEY = "_olay_flash"

# Senaryo E'de seçilebilecek problemler (kart harfleri ile aynı)
PROBLEM_LABELS = {
    "A": "A — Makine arızası",
    "B": "B — Hammadde stok düşüşü",
    "C": "C — Hata oranı artışı",
    "D": "D — Tedarikçi gecikmesi",
}


from app.web.extras import render_problems

def _flash(kind: str, text: str) -> None:
    """Sonucu bir sonraki çalıştırmada göstermek için sakla (st.rerun mesajı silmesin diye)."""
    st.session_state[FLASH_KEY] = (kind, text)


def _show_flash() -> None:
    item = st.session_state.pop(FLASH_KEY, None)
    if item:
        kind, text = item
        (st.success if kind == "success" else st.error)(text)


def _run_single(action, success_text: str) -> None:
    """Tek senaryoyu çalıştırır; hata olursa Türkçe mesajı gösterir; sonra sayfayı yeniler."""
    try:
        action()
        _flash("success", success_text)
    except ValueError as exc:
        _flash("error", str(exc))
    st.rerun()


def render_ariza_ve_olaylar(simulator: FactorySimulator) -> None:
    """Senaryo A–E kartları, değer seçimleri, etki önizlemeleri ve olay kaydı."""
    st.subheader("Arıza ve Olaylar — Problem Simülasyonu")
    render_problems(simulator)
    st.caption("Fabrikaya yapay bir problem verin, etkisini izleyin, sonra çözün.")

    with st.expander("Bu sayfa nasıl kullanılır?"):
        st.markdown(
            "1. **Problemi seçin:** Aşağıdaki kartlarda hangi makine, hangi malzeme ve ne kadar şiddette olacağını belirleyin.\n"
            "2. **Etki satırına bakın:** Kartın altındaki \"Etki\" satırı, butona basmadan önce sonucu gösterir.\n"
            "3. **Başlat'a basın, sonra üstteki +1 Saat ile ilerleyin** ve Ana Panel'de değişimi izleyin.\n"
            "4. **Çözün:** Makine arızasını Makine Takibi sayfasında *Onar* ile giderin. "
            "Olay kaydı kendiliğinden kapanır."
        )

    _show_flash()

    capacity_now = simulator.get_current_hourly_capacity()
    active_count = sum(1 for inc in simulator.get_incident_log() if inc.status == INCIDENT_ACTIVE)
    m1, m2 = st.columns(2)
    m1.metric("Aktif olay sayısı", active_count)
    m2.metric("Mevcut hat kapasitesi", f"{capacity_now:.0f} adet/saat")

    machine_ids = [m.machine_id for m in simulator.machines]
    machine_by_id = {m.machine_id: m for m in simulator.machines}
    material_ids = [m.material_id for m in simulator.materials]
    material_by_id = {m.material_id: m for m in simulator.materials}

    def machine_label(mid: str) -> str:
        m = machine_by_id[mid]
        return f"{m.machine_id} — {m.name} ({m.status})"

    def material_label(mid: str) -> str:
        return material_by_id[mid].name

    with st.container(border=True):
        st.markdown("**Problem Senaryoları**")
        left, right = st.columns(2)

        # ------------------------------------------------------------ A
        with left:
            st.markdown("**A — Makine Arızası**")
            st.caption("Seçtiğiniz makine aniden durur. Aşamanın kapasitesi düşer, duruş süresi artar.")
            default_a = machine_ids.index("MAK-02") if "MAK-02" in machine_ids else 0
            machine_id = st.selectbox(
                "Hangi makine arızalansın?", machine_ids, index=default_a,
                format_func=machine_label, key="scen_a_machine",
            )
            already_failed = machine_by_id[machine_id].status == MACHINE_STATUS_FAILED
            if already_failed:
                st.info("Bu makine zaten arızalı. Başka bir makine seçin veya önce onarın.")
            else:
                after = simulator.preview_capacity_if_machine_status(machine_id, MACHINE_STATUS_FAILED)
                st.caption(f"**Etki:** hat kapasitesi {capacity_now:.0f} → {after:.0f} adet/saat")
            if st.button("Senaryo A'yı Başlat", width="stretch", key="scen_a", disabled=already_failed):
                _run_single(lambda: simulator.trigger_scenario_machine_failure(machine_id),
                            f"{machine_by_id[machine_id].name} arızalandı.")

        # ------------------------------------------------------------ B
        with right:
            st.markdown("**B — Hammadde Stok Düşüşü**")
            st.caption("Seçtiğiniz malzemenin stoğu belirlediğiniz seviyeye iner.")
            default_b = material_ids.index("MAT-01") if "MAT-01" in material_ids else 0
            mat_b_id = st.selectbox("Hangi malzeme?", material_ids, index=default_b,
                                    format_func=material_label, key="scen_b_material")
            mat_b = material_by_id[mat_b_id]
            target_stock = st.number_input(
                f"Yeni stok seviyesi ({mat_b.unit})", min_value=0.0, max_value=1_000_000.0,
                value=30.0, step=10.0, key="scen_b_stock",
                help=f"Şu an {mat_b.current_stock:.0f} {mat_b.unit}; minimum seviye {mat_b.min_stock:.0f} {mat_b.unit}.",
            )
            need_per_hour = mat_b.consumption_per_unit * capacity_now
            if need_per_hour > 0:
                st.caption(f"**Etki:** {mat_b.current_stock:.0f} → {target_stock:.0f} {mat_b.unit}; "
                           f"bu malzeme yaklaşık {target_stock / need_per_hour:.1f} saatlik üretime yeter.")
            if st.button("Senaryo B'yi Başlat", width="stretch", key="scen_b"):
                _run_single(lambda: simulator.trigger_scenario_material_shortage(mat_b_id, float(target_stock)),
                            f"{mat_b.name} stoğu {target_stock:.0f} {mat_b.unit} seviyesine indi.")

        left2, right2 = st.columns(2)

        # ------------------------------------------------------------ C
        with left2:
            st.markdown("**C — Hata Oranı Artışı**")
            st.caption("Temel hata oranı seçtiğiniz seviyeye yükselir. Hurda ve yeniden işleme maliyeti artar.")
            current_rate = simulator.get_quality_summary()["base_defect_rate_pct"]
            rate_pct = st.slider("Yeni hata oranı (%)", min_value=0, max_value=60, value=18, step=1,
                                 key="scen_c_rate")
            st.caption(f"**Etki:** hata oranı %{current_rate:.1f} → %{rate_pct}; "
                       f"saatte yaklaşık {capacity_now * rate_pct / 100:.1f} adet hatalı ürün.")
            if st.button("Senaryo C'yi Başlat", width="stretch", key="scen_c"):
                _run_single(lambda: simulator.trigger_scenario_high_defect_rate(rate_pct / 100.0),
                            f"Hata oranı %{rate_pct} seviyesine çıktı.")

        # ------------------------------------------------------------ D
        with right2:
            st.markdown("**D — Tedarikçi Gecikmesi**")
            st.caption("Seçtiğiniz malzemenin teslimatı gecikir.")
            default_d = material_ids.index("MAT-01") if "MAT-01" in material_ids else 0
            mat_d_id = st.selectbox("Hangi malzemenin teslimatı?", material_ids, index=default_d,
                                    format_func=material_label, key="scen_d_material")
            mat_d = material_by_id[mat_d_id]
            delay_hours = st.slider("Gecikme süresi (saat)", min_value=1, max_value=24, value=3, step=1,
                                    key="scen_d_hours")
            if mat_d.pending_delivery_qty > 0 and mat_d.delivery_eta_hour is not None:
                st.caption(f"**Etki:** bekleyen {mat_d.pending_delivery_qty:.0f} {mat_d.unit} teslimat "
                           f"Saat {mat_d.delivery_eta_hour} yerine Saat {mat_d.delivery_eta_hour + delay_hours}'te gelir.")
            else:
                st.caption("**Etki:** şu an yolda teslimat yok. Motor, bu süre kadar gecikmeli gelecek "
                           "yeni bir sipariş oluşturur (miktar yaklaşık minimum stoğun iki katı).")
            if st.button("Senaryo D'yi Başlat", width="stretch", key="scen_d"):
                _run_single(lambda: simulator.trigger_scenario_supplier_delay(mat_d_id, int(delay_hours)),
                            f"{mat_d.name} teslimatı {delay_hours} saat gecikti.")

    # ---------------------------------------------------------------- E
    with st.container(border=True):
        st.markdown("**E — Birden Fazla Problem Aynı Anda**")
        st.caption("Hangi problemlerin birlikte yaşanacağını seçin. Yukarıdaki kartlarda ayarladığınız "
                   "değerler aynen kullanılır.")
        chosen = st.multiselect("Birlikte uygulanacak problemler", list(PROBLEM_LABELS),
                                default=["A", "B", "C"], format_func=PROBLEM_LABELS.get,
                                key="scen_e_selection")
        if st.button("Seçili Problemleri Birlikte Uygula", width="stretch", key="scen_e",
                     disabled=not chosen):
            actions = {
                "A": lambda: simulator.trigger_scenario_machine_failure(machine_id),
                "B": lambda: simulator.trigger_scenario_material_shortage(mat_b_id, float(target_stock)),
                "C": lambda: simulator.trigger_scenario_high_defect_rate(rate_pct / 100.0),
                "D": lambda: simulator.trigger_scenario_supplier_delay(mat_d_id, int(delay_hours)),
            }
            done, failed = [], []
            for key in chosen:
                try:
                    actions[key]()
                    done.append(key)
                except ValueError as exc:
                    failed.append(f"{key}: {exc}")
            if failed:
                _flash("error", f"Uygulananlar: {', '.join(done) or 'yok'}. Uygulanamayanlar: " + " | ".join(failed))
            else:
                _flash("success", f"Birlikte uygulandı: {', '.join(done)}.")
            st.rerun()

    # ------------------------------------------------------------ Olay kaydı
    st.markdown("**Olay Kaydı**")
    events = simulator.get_incident_log()
    if events:
        rows = [
            {
                "Olay No": inc.incident_id,
                "Olay Adı": inc.title,
                "Olay Türü": inc.incident_type,
                "Başlangıç": f"Saat {inc.start_hour}",
                "Etkilenen Aşama": inc.affected_stage,
                "Durum": "🔴 Aktif" if inc.status == INCIDENT_ACTIVE else "✅ Çözüldü",
                "Çözüm Saati": f"Saat {inc.resolution_hour}" if inc.resolution_hour is not None else "-",
                "Detay": inc.details,
            }
            for inc in events
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        active = [inc for inc in events if inc.status == INCIDENT_ACTIVE]
        if active:
            st.caption("Dikkat: aşağıdaki düğme yalnızca kaydı kapatır, makineyi onarmaz. "
                       "Arızalı makineyi Makine Takibi sayfasında onarırsanız kayıt kendiliğinden kapanır.")
            rc1, rc2 = st.columns([3, 1])
            options = {f"{i.incident_id} — {i.title}": i.incident_id for i in active}
            chosen_incident = rc1.selectbox("Kaydı kapatılacak olay", list(options.keys()), key="inc_resolve_sel")
            if rc2.button("Kaydı Kapat", width="stretch", key="inc_resolve_btn"):
                simulator.resolve_incident(options[chosen_incident])
                st.rerun()
    else:
        st.info("Henüz kaydedilmiş fabrika olayı bulunmuyor.")
