"""Çıktı Analizi sayfası: bağımsız tekrarlar, güven aralığı, tekrar sayısı ve alternatif karşılaştırma.

Bu sayfa, canlı fabrikaya DOKUNMAZ. Her tekrar, sıfırdan kurulmuş ayrı bir fabrikada çalışır.
"""

import io

import pandas as pd
import streamlit as st

from app.simulation.factory import FactorySimulator
from app.simulation.machines import REPAIR_DISTRIBUTIONS
from app.simulation.output_analysis import (
    KPI_DEFINITIONS, Scenario, compare_to_baseline, required_replications, run_study, summarize,
    summary_table,
)
from app.web.theme import ACCENT_BLUE, STATUS_AMBER, STATUS_GREEN, TEXT_SECONDARY, create_styled_figure, style_axes

RESULT_KEY = "_cikti_analizi_sonuc"
MAX_REPLICATIONS = 200


def _scenario_inputs(prefix: str, title: str, defaults: dict, machine_ids: list) -> Scenario:
    """Bir senaryonun parametre kutularını çiz ve Scenario nesnesi olarak döndür."""
    with st.container(border=True):
        name = st.text_input("Senaryo adı", value=defaults["name"], key=f"{prefix}_name", max_chars=40)
        c1, c2, c3 = st.columns(3)
        failure = c1.number_input("Saatlik arıza olasılığı (%)", 0.0, 50.0, float(defaults["failure"]), 0.5,
                                  key=f"{prefix}_fail",
                                  help="Her çalışan makine her saat bu olasılıkla bozulur (geometrik arıza aralığı).")
        repair = c2.number_input("Ort. onarım süresi (saat)", 1, 48, int(defaults["repair"]), key=f"{prefix}_rep")
        dist = c3.selectbox("Onarım süresi dağılımı", REPAIR_DISTRIBUTIONS,
                            index=REPAIR_DISTRIBUTIONS.index(defaults["dist"]), key=f"{prefix}_dist")
        d1, d2, d3 = st.columns(3)
        use_defect = d1.checkbox("Hata oranını değiştir", value=defaults["defect"] is not None, key=f"{prefix}_use_def")
        defect = d1.number_input("Hata oranı (%)", 0.0, 60.0, float(defaults["defect"] or 2.5), 0.5,
                                 key=f"{prefix}_def", disabled=not use_defect)
        use_cap = d2.checkbox("Merkezi hat kapasitesini değiştir", value=defaults["capacity"] is not None,
                              key=f"{prefix}_use_cap")
        capacity = d2.number_input("Hat kapasitesi (adet/saat)", 1.0, 1000.0, float(defaults["capacity"] or 60.0), 5.0,
                                   key=f"{prefix}_cap", disabled=not use_cap)
        parallel = d3.selectbox("Paralel makine ekle", [None] + machine_ids, index=0 if not defaults["parallel"]
                                else 1 + machine_ids.index(defaults["parallel"]),
                                format_func=lambda x: "Ekleme" if x is None else f"{x} ile paralel", key=f"{prefix}_par")
    return Scenario(name=name.strip() or title, failure_pct=float(failure), repair_hours=int(repair),
                    repair_distribution=dist, defect_rate_pct=float(defect) if use_defect else None,
                    line_capacity=float(capacity) if use_cap else None, parallel_machine_of=parallel)


def _download(df: pd.DataFrame, label: str, filename: str, key: str) -> None:
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, sep=";", decimal=",")
    st.download_button(label, ("\ufeff" + buffer.getvalue()).encode("utf-8"), file_name=filename,
                       mime="text/csv", key=key)


def _render_compact_pyplot(fig, max_width_ratio: float = 0.72) -> None:
    """Grafiği sayfa genişliğine taşmadan ortalanmış ve kompakt biçimde çiz."""
    side = max((1.0 - max_width_ratio) / 2.0, 0.05)
    _, mid, _ = st.columns([side, max_width_ratio, side])
    with mid:
        fig.tight_layout()
        st.pyplot(fig, use_container_width=True)


def render_cikti_analizi(simulator: FactorySimulator) -> None:
    st.subheader("Simülasyon Çıktı Analizi")
    st.caption("Tek bir koşunun sonucuna güvenmek yerine, bağımsız tekrarlarla sonucun belirsizliğini ölçün "
               "ve alternatif sistemleri istatistiksel olarak karşılaştırın.")
    with st.expander("Çıktı analizi adımları ve bu sayfadaki karşılıkları"):
        st.markdown(
            "1. **Performans ölçütlerinin belirlenmesi:** Aşağıda seçersiniz.\n"
            "2. **Bitişli / bitimsiz benzetim türü:** Aşağıda seçersiniz, gerekçesi yazılıdır.\n"
            "3. **Süre ve ısınma dönemi:** Ufuk (saat) ve ısınma süresi.\n"
            "4. **Bağımsız tekrarlar:** Her tekrar farklı bir tohumla çalışır (tohum = taban + tekrar no).\n"
            "5. **Ortalama, standart sapma, güven aralığı:** t dağılımıyla hesaplanır.\n"
            "6. **Tekrar sayısının artırılması:** Hedef hassasiyete göre gereken tekrar sayısı hesaplanır.\n"
            "7. **Alternatiflerin karşılaştırılması:** Aynı tohumlarla çalıştırılıp eşleştirilmiş farkın güven "
            "aralığıyla (Bonferroni düzeltmeli) karar verilir."
        )

    machine_ids = [m.machine_id for m in simulator.machines if m.parallel_of is None]

    # ---------------------------------------------------------------- 1. ölçütler
    st.markdown("**1) Performans ölçütleri**")
    kpi_keys = st.multiselect(
        "Raporlanacak ölçütler", list(KPI_DEFINITIONS), default=["uretim", "hedef", "durus", "birim_maliyet"],
        format_func=lambda k: f"{KPI_DEFINITIONS[k].label} ({KPI_DEFINITIONS[k].unit})", key="ca_kpis")

    # ---------------------------------------------------------------- 2-3. tür ve süre
    st.markdown("**2) Benzetim türü ve 3) süre**")
    kind = st.radio("Benzetim türü", ["Bitişli (terminating)", "Bitimsiz (kararlı durum)"], horizontal=True, key="ca_kind")
    terminating = kind.startswith("Bitişli")
    if terminating:
        st.info("**Neden bitişli?** Fabrika her hafta aynı başlangıç durumundan başlar (tam stok, tüm makineler "
                "çalışıyor) ve belirli bir olayla (haftanın sonu) biter. Kararlı duruma ulaşması beklenmediği için "
                "ısınma dönemi gerekmez ve ilk saatler atılmaz.")
    else:
        st.info("**Bitimsiz benzetimde** başlangıç durumunun etkisini ortadan kaldırmak için ilk saatler (ısınma "
                "dönemi) ölçütlerden çıkarılır. Ufku uzun tutun.")
    t1, t2 = st.columns(2)
    hours = int(t1.number_input("Simülasyon süresi / ufuk (saat)", 8, 5000, 40 if terminating else 500, 8,
                                key=f"ca_hours_{terminating}",
                                help="40 saat = 5 vardiya (bir iş haftası)."))
    warmup = int(t2.number_input("Isınma süresi (saat)", 0, max(0, hours - 1), 0 if terminating else min(100, hours // 5),
                                 key=f"ca_warm_{terminating}", disabled=terminating))

    # ---------------------------------------------------------------- senaryolar
    st.markdown("**Senaryolar (alternatif sistemler)**")
    st.caption("İlk senaryo **baz sistemdir**; diğerleri onunla karşılaştırılır.")
    base = _scenario_inputs("ca_s1", "Baz", {"name": "Baz sistem", "failure": 2.0, "repair": 2, "dist": "Üstel",
                                             "defect": None, "capacity": None, "parallel": None}, machine_ids)
    alt1 = _scenario_inputs("ca_s2", "Alternatif 1", {"name": "Paralel montaj makinesi", "failure": 2.0, "repair": 2,
                                                       "dist": "Üstel", "defect": None, "capacity": 100.0,
                                                       "parallel": "MAK-02" if "MAK-02" in machine_ids else None}, machine_ids)
    scenarios = [base, alt1]
    if st.checkbox("Üçüncü bir senaryo ekle", key="ca_third"):
        scenarios.append(_scenario_inputs("ca_s3", "Alternatif 2", {"name": "Kısa onarım süresi", "failure": 2.0,
                                                                     "repair": 1, "dist": "Üstel", "defect": None,
                                                                     "capacity": None, "parallel": None}, machine_ids))

    # ---------------------------------------------------------------- 4-5. tekrar
    st.markdown("**4-5) Bağımsız tekrarlar ve güven aralığı**")
    r1, r2, r3, r4 = st.columns(4)
    reps = int(r1.number_input("Tekrar sayısı", 2, MAX_REPLICATIONS, 20, key="ca_reps"))
    confidence = float(r2.radio("Güven düzeyi", [0.90, 0.95, 0.99], index=1, horizontal=True,
                                format_func=lambda c: f"%{int(c * 100)}", key="ca_conf"))
    seed = int(r3.number_input("Taban tohum", 1, 10_000_000, 1000, key="ca_seed"))
    target = float(r4.number_input("Hedef göreli yarı genişlik (%)", 0.5, 50.0, 5.0, 0.5, key="ca_target")) / 100.0

    with st.container(border=True):
        st.caption("**Varsayımlar:** Arıza ve onarım parametreleri gerçek ölçüm değil, varsayımdır. Rastgelelik iki "
                   "kaynaktan gelir: makine arızaları ve hatalı ürünler. Hammadde stoğu ufuk boyunca yetecek "
                   "şekilde tamamlanır (tedarik rastgele değildir). Canlı fabrikanız bu analizden etkilenmez.")

    if st.button("Analizi Çalıştır", type="primary", use_container_width=True, key="ca_run"):
        if not kpi_keys:
            st.error("En az bir performans ölçütü seçin.")
        else:
            bar = st.progress(0.0, text="Tekrarlar çalışıyor...")
            try:
                study = run_study(scenarios, hours, warmup, reps, seed, progress=lambda f: bar.progress(f))
                st.session_state[RESULT_KEY] = {"study": study, "confidence": confidence, "kpis": kpi_keys,
                                                "target": target, "terminating": terminating}
            except ValueError as exc:
                st.error(str(exc))
            bar.empty()

    saved = st.session_state.get(RESULT_KEY)
    if not saved:
        return
    study, confidence, kpi_keys, target = saved["study"], saved["confidence"], saved["kpis"], saved["target"]
    st.success(f"{len(study.scenarios)} senaryo × {study.replications} tekrar tamamlandı "
               f"(ufuk {study.hours} saat, ısınma {study.warmup} saat, güven düzeyi %{int(confidence * 100)}).")

    # ---------------------------------------------------------------- özet tablo
    st.markdown("**Sonuçlar: ortalama, standart sapma ve güven aralığı**")
    rows = [r for r in summary_table(study, confidence) if r["kpi"] in kpi_keys]
    summary_df = pd.DataFrame([{
        "Senaryo": r["senaryo"], "Ölçüt": r["ölçüt"], "Tekrar": r["n"], "Ortalama": round(r["ortalama"], 2),
        "Std. sapma": round(r["std"], 2), "Alt sınır": round(r["alt"], 2), "Üst sınır": round(r["üst"], 2),
        "Yarı genişlik": round(r["yarı genişlik"], 2), "Göreli yarı genişlik (%)": round(r["göreli yarı genişlik %"], 1),
    } for r in rows])
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    # ---------------------------------------------------------------- 6. gereken tekrar
    st.markdown(f"**6) Gereken tekrar sayısı** (hedef: göreli yarı genişlik ≤ %{target * 100:.1f})")
    need_rows, worst = [], study.replications
    for sc in study.scenarios:
        for key in kpi_keys:
            values = study.samples[sc.name][key]
            s = summarize(values, confidence)
            try:
                n_star = required_replications(values, target, confidence, max_n=100_000)
            except ValueError:
                n_star = None
            if n_star:
                worst = max(worst, n_star)
            need_rows.append({"Senaryo": sc.name, "Ölçüt": f"{KPI_DEFINITIONS[key].label} ({KPI_DEFINITIONS[key].unit})",
                              "Mevcut tekrar": s.n, "Göreli yarı genişlik (%)": round(100 * s.rel_half_width, 1),
                              "Gereken tekrar": n_star if n_star else "tanımsız",
                              "Yeterli mi?": "Evet" if n_star and n_star <= s.n else "Hayır"})
    st.dataframe(pd.DataFrame(need_rows), use_container_width=True, hide_index=True)
    if worst > study.replications:
        capped = min(worst, MAX_REPLICATIONS)
        st.warning(f"Seçilen hedef için en az {worst} tekrar gerekir. Tekrar sayısını artırıp analizi yeniden çalıştırın.")
        st.button(f"Tekrar sayısını {capped} yap", key="ca_apply_reps",
                  on_click=lambda: st.session_state.update(ca_reps=capped))
    else:
        st.success("Seçilen ölçütlerin tümü hedef hassasiyete ulaştı.")

    # ---------------------------------------------------------------- 7. karşılaştırma
    if len(study.scenarios) >= 2:
        baseline = study.scenarios[0].name
        st.markdown(f"**7) Alternatiflerin karşılaştırılması** (baz sistem: {baseline})")
        st.caption("Aynı tohumlarla çalıştırılan senaryoların tekrar başına farkı alınır (eşleştirilmiş). Fark güven "
                   "aralığı 0'ı içermiyorsa fark istatistiksel olarak anlamlıdır. Birden fazla alternatif varsa "
                   "güven düzeyi Bonferroni ile düzeltilir.")
        comp = [r for r in compare_to_baseline(study, baseline, confidence) if r["kpi"] in kpi_keys]
        icon = {"Baz sistemden daha iyi": "🟢", "Baz sistemden daha kötü": "🔴", "Fark anlamlı değil": "⚪"}
        comp_df = pd.DataFrame([{
            "Senaryo": r["senaryo"], "Ölçüt": r["ölçüt"], "Fark (senaryo − baz)": round(r["fark (alt. − baz)"], 2),
            "Alt sınır": round(r["alt"], 2), "Üst sınır": round(r["üst"], 2), "Güven düzeyi": f"%{r['güven düzeyi'] * 100:.1f}",
            "Karar": f"{icon[r['karar']]} {r['karar']}",
        } for r in comp])
        st.dataframe(comp_df, use_container_width=True, hide_index=True)
        _download(comp_df, "Karşılaştırmayı CSV olarak indir", "karsilastirma.csv", "ca_dl_comp")

        chart_kpi = st.selectbox("Grafik için ölçüt", kpi_keys, key="ca_chart_kpi",
                                 format_func=lambda k: f"{KPI_DEFINITIONS[k].label} ({KPI_DEFINITIONS[k].unit})")
        fig, ax = create_styled_figure((6.4, 2.8))
        stats = [summarize(study.samples[sc.name][chart_kpi], confidence) for sc in study.scenarios]
        colors = [TEXT_SECONDARY] + [ACCENT_BLUE, STATUS_GREEN, STATUS_AMBER][: len(stats) - 1]
        ax.bar([sc.name for sc in study.scenarios], [s.mean for s in stats], yerr=[s.half_width for s in stats],
               color=colors, capsize=5, ecolor="#F8FAFC")
        style_axes(ax, f"{KPI_DEFINITIONS[chart_kpi].label}: ortalama ve %{int(confidence * 100)} güven aralığı",
                   KPI_DEFINITIONS[chart_kpi].unit)
        _render_compact_pyplot(fig, max_width_ratio=0.72)
    _download(summary_df, "Özet tabloyu CSV olarak indir", "cikti_analizi_ozet.csv", "ca_dl_sum")

    # ---------------------------------------------------------------- 8. Simio-tarzı Pivot, Ham Veri, Yönetişim ve Tornado
    from app.simulation.simio_exports import (
        build_pivot_rows,
        governance_report,
        replications_to_csv,
        run_tornado_sensitivity,
    )

    st.divider()
    st.markdown("**8) Simio Tarzı Pivot Grid ve Ham Tekrar Verisi**")
    pivot_df = pd.DataFrame(build_pivot_rows(study, confidence))
    st.dataframe(pivot_df, use_container_width=True, hide_index=True)

    dl1, dl2 = st.columns(2)
    with dl1:
        _download(pivot_df, "Pivot Grid CSV indir", "pivot_summary.csv", "ca_dl_pivot")
    with dl2:
        raw_csv = replications_to_csv(study)
        st.download_button(
            "Ham Tekrar Verisi CSV indir",
            ("\ufeff" + raw_csv).encode("utf-8"),
            file_name="replications.csv",
            mime="text/csv",
            key="ca_dl_raw_reps",
        )

    st.markdown("**9) Model Yönetişimi ve Doğrulama Sınırları**")
    gov = governance_report(study.scenarios)
    st.warning(
        "Açık Sınır: `supplier_reliability` parametresi arayüzde tanımlıdır ancak hesaplamaya dahil değildir. "
        "Bu saatlik modelde entity bazlı `TimeInSystem` ve istasyon kuyruk tamponu metrikleri üretilmez."
    )
    with st.expander("Stokastik ve deterministik bileşen özeti"):
        st.json(gov)

    st.markdown("**10) Tornado Duyarlılık Analizi (±%20)**")
    tornado_kpi = st.selectbox(
        "Duyarlılık için ölçüt",
        kpi_keys,
        key="ca_tornado_kpi",
        format_func=lambda k: f"{KPI_DEFINITIONS[k].label} ({KPI_DEFINITIONS[k].unit})",
    )
    if st.button("Tornado Analizini Çalıştır", key="ca_run_tornado"):
        with st.spinner("Tornado duyarlılık koşuları çalışıyor..."):
            tornado_rows = run_tornado_sensitivity(
                study.scenarios[0],
                kpi_key=tornado_kpi,
                hours=study.hours,
                warmup=study.warmup,
                replications=min(study.replications, 15),
                base_seed=study.base_seed,
                pct_delta=0.20,
            )
        tornado_df = pd.DataFrame(tornado_rows)
        st.dataframe(tornado_df, use_container_width=True, hide_index=True)

        t_fig, t_ax = create_styled_figure((6.4, 2.5))
        labels = [r["parametre"] for r in tornado_rows]
        lows = [r["düşük_etki"] for r in tornado_rows]
        highs = [r["yüksek_etki"] for r in tornado_rows]
        t_ax.barh(labels, lows, color=STATUS_AMBER, label="-%20 değişim")
        t_ax.barh(labels, highs, color=STATUS_GREEN, label="+%20 değişim")
        t_ax.axvline(0, color=TEXT_SECONDARY, linewidth=1)
        style_axes(
            t_ax,
            f"Tornado: {KPI_DEFINITIONS[tornado_kpi].label} üzerindeki etki ({study.scenarios[0].name})",
            KPI_DEFINITIONS[tornado_kpi].unit,
        )
        t_ax.legend(fontsize=8)
        _render_compact_pyplot(t_fig, max_width_ratio=0.72)

    st.divider()
    st.markdown("**11) Hat Kuyruğu & Entity DES (SimPy — Araç Üretim Hattı)**")
    from app.simulation.des_queue import des_metrics_to_rows, run_car_line_des

    des_c1, des_c2, des_c3 = st.columns(3)
    with des_c1:
        interarrival = st.number_input(
            "Geliş aralığı (saat/parça)", min_value=0.05, max_value=5.0, value=0.22, step=0.02, key="ca_des_arr"
        )
    with des_c2:
        sim_hrs = st.number_input(
            "Vardiya / simülasyon süresi (saat)", min_value=1.0, max_value=168.0, value=8.0, step=1.0, key="ca_des_hrs"
        )
    with des_c3:
        extra_workers = st.number_input(
            "Montaj ek operatör (+)", min_value=0, max_value=5, value=0, step=1, key="ca_des_workers"
        )

    if st.button("DES Kuyruk Analizini Çalıştır", key="ca_run_des"):
        sc0 = study.scenarios[0]
        with st.spinner("SimPy entity ve tampon kuyrukları simüle ediliyor..."):
            des_res = run_car_line_des(
                scenario_name=sc0.name,
                interarrival_hours=float(interarrival),
                sim_hours=float(sim_hrs),
                replications=min(study.replications, 15),
                base_seed=study.base_seed,
                failure_pct=float(sc0.failure_pct),
                repair_hours=float(sc0.repair_hours),
                extra_workers=int(extra_workers),
            )
        m1, m2 = st.columns(2)
        m1.metric("Tamamlanan Araç/Entity (Ort.)", des_res.completed_entities)
        m2.metric("Sistemde Kalma Süresi (saat)", des_res.avg_time_in_system_hours)

        des_df = pd.DataFrame(des_metrics_to_rows(des_res))
        st.dataframe(des_df, use_container_width=True, hide_index=True)
        _download(des_df, "DES Kuyruk CSV indir", "des_queue_metrics.csv", "ca_dl_des")
