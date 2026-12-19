"""AI Asistanı (Advanced AI Decision Support) page for Streamlit."""

import json

import streamlit as st

from app.ai.assistant import FactoryAIAssistant
from app.ai.prompts import build_factory_context
from app.simulation.factory import FactorySimulator
from app.web.theme import STATUS_AMBER, STATUS_GREEN


QUICK_QUESTIONS = [
    "Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner.",
    "Hangi hammadde üretimi durdurmaya en yakın?",
    "Hangi makine ana darboğaz konumunda?",
    "Üretim kapasitesi %20 artarsa ne olur?",
    "Hangi tedarikçi düşük performans gösteriyor?",
    "Üretim maliyetlerini nasıl düşürebiliriz?",
    "Gerçekleşen üretim neden planlanandan düşük?",
    "Yönetim öncelikli olarak hangi iyileştirmeyi yapmalı?",
]


def render_ai_asistani(simulator: FactorySimulator) -> None:
    """Render live AI assistant or clearly labeled Demo Mode and 1-click apply."""
    st.subheader("AI Asistanı (Yapay Zekâ Fabrika Danışmanı)")
    st.caption(
        "Gerçek veriler, hesaplanan sonuçlar, AI tahminleri ve önerileri birbirinden ayırarak sunar"
    )

    assistant = FactoryAIAssistant()
    mode_label, is_live = assistant.get_active_provider_info()
    if is_live:
        st.markdown(
            f'<div class="alert-box" style="border: 1px solid {STATUS_GREEN}; color: {STATUS_GREEN};">'
            f"Aktif AI Modu: {mode_label}</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="alert-box" style="border: 1px solid {STATUS_AMBER}; color: {STATUS_AMBER};">'
            f"Aktif AI Modu: {mode_label}</div>",
            unsafe_allow_html=True,
        )

    if "ai_question" not in st.session_state:
        st.session_state["ai_question"] = QUICK_QUESTIONS[0]

    with st.container(border=True):
        st.markdown("**Hazır Endüstri Mühendisliği Analiz Soruları**")
        cols = st.columns(2)
        for idx, q_text in enumerate(QUICK_QUESTIONS):
            if cols[idx % 2].button(q_text, width="stretch", key=f"ai_q_{idx}"):
                st.session_state["ai_question"] = q_text
                with st.spinner("Fabrika verileri analiz ediliyor..."):
                    st.session_state["ai_last_rec"] = assistant.analyze(simulator, q_text)

        custom_q = st.text_input(
            "Özel Türkçe Soru",
            value=st.session_state["ai_question"],
            key="ai_custom_input",
        )
        if st.button("🤖 Analiz Et ve Öner", type="primary", key="ai_run_btn"):
            st.session_state["ai_question"] = custom_q
            with st.spinner("Fabrika verileri analiz ediliyor..."):
                st.session_state["ai_last_rec"] = assistant.analyze(simulator, custom_q)

    rec = st.session_state.get("ai_last_rec")
    if rec is not None:
        with st.container(border=True):
            st.markdown(f"**Çalışma Modu:** {rec.mode_label}")
            st.markdown(f"**1. Sorun Tespiti:** {rec.problem_identification}")
            st.markdown(f"**2. Veri, Hesaplama ve Tahmin Açıklaması:** {rec.explanation}")
            st.markdown(f"**3. Önerilen Aksiyon:** {rec.recommended_action}")
            st.markdown(f"**4. Beklenen Operasyonel Etki:** {rec.expected_impact}")
            st.markdown(f"**5. Öncelik Seviyesi:** `{rec.priority}`")

            if rec.suggested_decision_code and rec.suggested_decision_code != "none":
                if st.button(
                    "✓ Önerilen Yönetim Kararını Uygula",
                    type="primary",
                    key="ai_apply_btn",
                ):
                    record = simulator.apply_management_decision(rec.suggested_decision_code)
                    delta = simulator.evaluate_decision_impact(record)
                    st.session_state["ai_applied_msg"] = (
                        f"**{record.decision_name}** uygulandı. "
                        f"Kapasite: {record.before_metrics['hourly_capacity']:.0f} → "
                        f"{record.after_metrics['hourly_capacity']:.0f} ad/sa ({delta['capacity_delta']:+.1f}), "
                        f"Kullanılabilirlik: %{record.before_metrics['machine_availability_pct']:.1f} → "
                        f"%{record.after_metrics['machine_availability_pct']:.1f} ({delta['verdict']})"
                    )
                    st.rerun()

    if "ai_applied_msg" in st.session_state:
        st.success(st.session_state["ai_applied_msg"])

    with st.expander("AI'a Gönderilen Canlı Fabrika Verisi (JSON)"):
        st.code(
            json.dumps(build_factory_context(simulator), ensure_ascii=False, indent=2),
            language="json",
        )
