"""Proje Analizi sayfası: vardiya değişimi, maliyet / başabaş, girdi analizi."""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from app.simulation import proje


def render_proje_analizi(simulator=None) -> None:
    st.title("Proje Analizi")
    st.caption("Canlı fabrikadan bağımsızdır. Tüm değerler varsayımdır.")
    tab1, tab2 = st.tabs(["Vardiya ve maliyet", "Girdi analizi"])

    with tab1:
        c1, c2, c3, c4 = st.columns(4)
        brk = c1.number_input("Mola (dk / vardiya)", 0, 45, 30, key="pr_break")
        hand = c2.number_input("Devir kaybı (dk / vardiya)", 0, 45, 15, key="pr_hand")
        fail = c3.number_input("Arıza olasılığı (% / saat)", 0.0, 20.0, 2.0, key="pr_fail")
        reps = c4.number_input("Tekrar sayısı", 2, 200, 30, key="pr_reps")
        if st.button("Senaryoları çalıştır", key="pr_run"):
            base = dict(break_min=int(brk), handover_min=int(hand), failure_pct=float(fail))
            plans = [proje.Plan("S0 Mevcut", **base),
                     proje.Plan("S1 Örtüşmeli devir", overlap=True, **base),
                     proje.Plan("S2 Paralel makine", parallel=True, **base),
                     proje.Plan("S3 Ek teknisyen", technician=True, **base),
                     proje.Plan("S4 Devir + teknisyen", overlap=True, technician=True, **base)]
            with st.spinner("Çalışıyor..."):
                res = {p.name: proje.summarize_runs(p, int(reps)) for p in plans}
            first = res["S0 Mevcut"]
            rows = []
            for p in plans:
                r = res[p.name]
                b = proje.breakeven(first, r, proje.MACHINE_PRICE if p.parallel else 0)
                rows.append({"Senaryo": p.name, "Sağlam adet/gün": round(r["good"]["mean"], 1),
                             "± %95": round(r["good"]["hw"], 1),
                             "Birim maliyet (TL)": round(r["unit_cost"]["mean"], 2),
                             "Kâr (TL/gün)": round(r["profit"]["mean"]),
                             "S0'a göre kâr farkı": round(b["daily_gain"]),
                             "Geri ödeme (gün)": str(round(b["payback_days"])) if b["payback_days"] else "-"})
            st.dataframe(pd.DataFrame(rows), hide_index=True)

    with tab2:
        upload = st.file_uploader("CSV (tek sütun: onarım süresi, saat)", type="csv", key="pr_csv")
        try:
            data = (pd.read_csv(upload).iloc[:, 0].dropna().to_numpy(float) if upload
                    else proje.synthetic_repair_times())
            rows = proje.fit_distributions(data)
        except (ValueError, IndexError) as error:
            st.error(f"Veri okunamadı: {error}")
            return
        if not upload:
            st.info("Dosya yüklenmediği için SAHTE (rastgele üretilmiş) veri gösteriliyor.")
        fig, ax = plt.subplots(figsize=(7, 3))
        ax.hist(data, bins=np.histogram_bin_edges(data, "sturges"), edgecolor="white")
        ax.set_xlabel("Onarım süresi (saat)")
        ax.set_ylabel("Frekans")
        st.pyplot(fig)
        plt.close(fig)
        st.dataframe(pd.DataFrame(rows).drop(columns="params"), hide_index=True)
