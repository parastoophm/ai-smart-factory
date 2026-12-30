"""Çalışanlar sayfası: işe alma, çıkarma ve makinelere ELLE atama."""

import pandas as pd
import streamlit as st

from app.data.models import MACHINE_STATUS_RUNNING
from app.simulation.factory import FactorySimulator
from app.web.extras import render_stations
from app.web.ui_helpers import run_action, show_flash

PAGE = "calisanlar"
POOL = "Boşta (havuz)"
STATUS_ICON = {"Çalışıyor": "🟢", "Arızalı": "🔴", "Bakımda": "🟠", "Beklemede": "⚪"}


def render_calisanlar(simulator: FactorySimulator) -> None:
    st.subheader("Çalışanlar ve Görev Dağılımı")
    st.caption("Her makinenin gereken operatörü vardır. Eksik kadro makineyi orantılı yavaşlatır. "
               "Atamaları tamamen siz yaparsınız: otomatik yer değiştirme yoktur.")
    with st.expander("Bu sayfa nasıl çalışır?"):
        st.markdown(
            "- **Kapasite etkisi:** Gereken 3 operatörün 2'si varsa makine %67 hızla çalışır.\n"
            "- **Arızalı makine:** Çalışanlar o makinede *beklemede* kalır. Onları başka bir makineye siz gönderirsiniz.\n"
            "- **Maliyet:** Standart kadronun ücreti makinenin saatlik maliyetine dahildir. "
            "Fazladan işe aldığınız her çalışan maliyeti artırır, eksik kadro azaltır.\n"
            "- Değişikliklerin hat kapasitesine etkisi butona basmadan önce **\"Etki\"** satırında görünür."
        )
    show_flash(PAGE)

    summary = simulator.get_workforce_summary()
    capacity_now = simulator.get_current_hourly_capacity()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Toplam çalışan", summary["total_workers"])
    c2.metric("Gereken çalışan", summary["required_workers"])
    c3.metric("Üretimde olmayan", summary["idle_workers"])
    c4.metric("Saatlik ücret farkı", f"{summary['labor_cost_delta_per_hour']:+,.0f} TL")

    machines = {m.machine_id: m for m in simulator.machines}
    workers = simulator.workers

    render_stations(simulator)
    _render_live_status(simulator, machines, workers, capacity_now)

    idle = simulator.workforce.idle_workers()
    if idle:
        st.warning(f"{len(idle)} çalışan şu an üretimde değil: "
                   + ", ".join(f"{w.name} ({w.machine_id or 'havuz'})" for w in idle[:8])
                   + (" ..." if len(idle) > 8 else "")
                   + ". Aşağıdan başka bir makineye gönderebilirsiniz.")

    rows = []
    for m in simulator.machines:
        assigned = simulator.workforce.assigned_count(m.machine_id)
        rows.append({
            "Makine": f"{m.machine_id} — {m.name}",
            "Durum": f"{STATUS_ICON.get(m.status, '')} {m.status}",
            "Gereken": m.required_operators,
            "Atanan": assigned,
            "Kadro Doluluğu": round(m.staffing_factor * 100),
            "Etkin Kapasite (ad/sa)": m.effective_capacity,
        })
    st.markdown("**Makine Kadroları**")
    st.dataframe(
        pd.DataFrame(rows), width="stretch", hide_index=True,
        column_config={
            "Kadro Doluluğu": st.column_config.ProgressColumn(
                "Kadro Doluluğu (%)", min_value=0, max_value=100, format="%d%%",
                help="Atanan çalışan / gereken çalışan. %100'ün altı makineyi yavaşlatır."),
            "Gereken": st.column_config.NumberColumn(help="Makinenin tam hızda çalışması için gereken operatör sayısı."),
        },
    )

    def worker_label(wid: str) -> str:
        w = next(x for x in workers if x.worker_id == wid)
        place = w.machine_id or "havuz"
        status = machines[w.machine_id].status if w.machine_id in machines else "boşta"
        return f"{w.worker_id} — {w.name} ({place}, {status})"

    worker_ids = [w.worker_id for w in workers]
    machine_choices = [None] + list(machines)

    def place_label(mid):
        return POOL if mid is None else f"{mid} — {machines[mid].name} ({machines[mid].status})"

    left, right = st.columns(2)

    # ------------------------------------------------------------ elle atama
    with left, st.container(border=True):
        st.markdown("**Çalışanı Başka Yere Gönder**")
        if not worker_ids:
            st.info("Henüz çalışan yok.")
        else:
            wid = st.selectbox("Çalışan", worker_ids, format_func=worker_label, key="wk_assign_worker")
            target = st.selectbox("Yeni görev yeri", machine_choices, format_func=place_label, key="wk_assign_target")
            current = next(w for w in workers if w.worker_id == wid).machine_id
            if target == current:
                st.caption("Çalışan zaten burada.")
            else:
                after = simulator.preview_capacity_if_assignment(wid, target)
                st.caption(f"**Etki:** hat kapasitesi {capacity_now:.0f} → {after:.0f} adet/saat")
            if st.button("Gönder", width="stretch", key="wk_assign_btn", disabled=target == current):
                run_action(PAGE, lambda: simulator.assign_worker(wid, target),
                           f"{wid} → {place_label(target)} olarak atandı.")

    # ------------------------------------------------------------ işe alma
    with right, st.container(border=True):
        st.markdown("**Yeni Çalışan İşe Al**")
        name = st.text_input("Ad Soyad", key="wk_hire_name", max_chars=40)
        place = st.selectbox("İlk görev yeri", machine_choices, format_func=place_label, key="wk_hire_place")
        wage = st.number_input("Saatlik ücret (TL)", min_value=0.0, max_value=5000.0,
                               value=float(simulator.standard_hourly_wage), step=10.0, key="wk_hire_wage")
        if place is not None:
            after = simulator.preview_capacity_if_hired(place)
            st.caption(f"**Etki:** hat kapasitesi {capacity_now:.0f} → {after:.0f} adet/saat; "
                       f"maliyet saatte +{wage:,.0f} TL.")
        else:
            st.caption(f"**Etki:** üretime katkısı yok (boşta); maliyet saatte +{wage:,.0f} TL.")
        if st.button("İşe Al", width="stretch", key="wk_hire_btn"):
            run_action(PAGE, lambda: simulator.hire_worker(name, place, wage), f"{name.strip()} işe alındı.")

    left2, right2 = st.columns(2)

    # ------------------------------------------------------------ çıkarma
    with left2, st.container(border=True):
        st.markdown("**Çalışanı İşten Çıkar**")
        if worker_ids:
            fid = st.selectbox("Çalışan", worker_ids, format_func=worker_label, key="wk_fire_worker")
            after = simulator.preview_capacity_if_fired(fid)
            fired = next(w for w in workers if w.worker_id == fid)
            st.caption(f"**Etki:** hat kapasitesi {capacity_now:.0f} → {after:.0f} adet/saat; "
                       f"maliyet saatte −{fired.hourly_wage:,.0f} TL.")
            confirm = st.checkbox("Çıkarmayı onaylıyorum", key="wk_fire_confirm")
            if st.button("İşten Çıkar", width="stretch", key="wk_fire_btn", disabled=not confirm):
                run_action(PAGE, lambda: simulator.fire_worker(fid), f"{fired.name} işten çıkarıldı.")
        else:
            st.info("Çıkarılacak çalışan yok.")

    # ------------------------------------------------------------ gereken sayı
    with right2, st.container(border=True):
        st.markdown("**Makinenin Gereken Operatör Sayısı**")
        mid = st.selectbox("Makine", list(machines), format_func=lambda x: f"{x} — {machines[x].name}",
                           key="wk_req_machine")
        count = st.number_input("Gereken operatör", min_value=0, max_value=50,
                                value=int(machines[mid].required_operators), step=1, key="wk_req_count")
        st.caption(f"Şu an {simulator.workforce.assigned_count(mid)} çalışan atanmış. 0 yazarsanız operatör şartı kalkar.")
        if st.button("Kaydet", width="stretch", key="wk_req_btn"):
            run_action(PAGE, lambda: simulator.set_required_operators(mid, int(count)),
                       f"{mid} için gereken operatör sayısı {int(count)} oldu.")

    # ------------------------------------------------------------ çalışan listesi
    st.markdown("**Tüm Çalışanlar**")
    if workers:
        st.dataframe(pd.DataFrame([{
            "No": w.worker_id, "Ad": w.name,
            "Görev yeri": w.machine_id or POOL,
            "Üretimde mi?": "Evet" if (w.machine_id in machines and machines[w.machine_id].status == MACHINE_STATUS_RUNNING) else "Hayır",
            "Saatlik ücret (TL)": w.hourly_wage,
        } for w in workers]), width="stretch", hide_index=True)


def worker_status(simulator, worker, machines, capacity_now) -> tuple:
    """Sıradaki saat için (durum, neden)."""
    machine = machines.get(worker.machine_id)
    label, _ = simulator.shift_state()
    if not simulator.factory_open:
        return "⚪ Boşta", "Fabrika kapalı"
    if machine is None:
        return "⚪ Boşta", "Makineye atanmamış (havuz)"
    if machine.status != MACHINE_STATUS_RUNNING:
        return "🔴 Boşta", f"{machine.machine_id}: {machine.status}"
    if capacity_now <= 0:
        return "🔴 Boşta", "Hat durdu"
    if label.startswith("Mola"):
        return "☕ Molada", label
    if label.startswith("Vardiya"):
        return "🔄 Devirde", label
    return "🟢 Çalışıyor", machine.name


def _render_live_status(simulator, machines, workers, capacity_now) -> None:
    st.markdown("**Kim çalışıyor, kim boşta? (sıradaki saat)**")
    rows = []
    for w in workers:
        status, reason = worker_status(simulator, w, machines, capacity_now)
        rows.append({"Ad": w.name, "Makine": w.machine_id or "havuz", "Durum": status, "Açıklama": reason})
    if not rows:
        st.info("Henüz çalışan yok.")
        return
    working = sum(r["Durum"].endswith("Çalışıyor") for r in rows)
    idle = sum(r["Durum"].endswith("Boşta") for r in rows)
    c1, c2, c3 = st.columns(3)
    c1.metric("Çalışan", working)
    c2.metric("Boşta", idle)
    c3.metric("Molada / devirde", len(rows) - working - idle)
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    if simulator.shift_plan is None:
        st.caption("Mola ve devri görmek için: Proje Analizi → Canlı hatta vardiya kutusunu işaretleyin.")
