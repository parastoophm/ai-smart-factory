"""Ayarlar (Settings & Factory Reset) page for Streamlit."""

import streamlit as st

from app.simulation.factory import FactorySimulator
from app.web.session import reset_web_simulator


def render_ayarlar(simulator: FactorySimulator) -> None:
    """Render factory configuration settings, validation, and reset controls."""
    st.subheader("Ayarlar")
    st.caption("Fabrika hedefleri, simülasyon hızı ve varsayılan fabrika sıfırlama")

    s = simulator.settings
    with st.form("settings_form"):
        c1, c2 = st.columns(2)
        target_raw = c1.text_input("Günlük Üretim Hedefi (adet)", value=str(s.daily_target))
        shift_raw = c2.text_input("Vardiya Süresi (saat)", value=str(s.shift_hours))
        tick_raw = c1.text_input("Otomatik İlerleme Hızı (ms)", value=str(s.simulation_tick_ms))
        defect_cost_raw = c2.text_input("Hatalı Ürün Birim Maliyeti (TL)", value=f"{s.defect_unit_cost:.0f}")
        seed_raw = c1.text_input("Tekrarlanabilirlik Tohumu (Seed)", value=str(s.random_seed))

        submitted = st.form_submit_button("💾 Ayarları Kaydet", type="primary")
        if submitted:
            try:
                target = int(target_raw.strip())
                shift = int(shift_raw.strip())
                tick = int(tick_raw.strip())
                defect_cost = float(defect_cost_raw.strip())
                seed = int(seed_raw.strip())

                if not (1 <= target <= 100_000):
                    raise ValueError("Günlük hedef 1 ile 100.000 arasında olmalıdır.")
                if not (1 <= shift <= 24):
                    raise ValueError("Vardiya süresi 1 ile 24 saat arasında olmalıdır.")
                if not (250 <= tick <= 5000):
                    raise ValueError("Otomatik ilerleme hızı 250 ile 5000 ms arasında olmalıdır.")
                if not (0.0 <= defect_cost <= 1_000_000):
                    raise ValueError("Hatalı ürün maliyeti 0 ile 1.000.000 TL arasında olmalıdır.")

                simulator.settings.daily_target = target
                simulator.settings.shift_hours = shift
                simulator.settings.defect_unit_cost = defect_cost
                simulator.settings.random_seed = seed
                simulator.set_simulation_tick_ms(tick)
                st.success("Fabrika ve simülasyon ayarları kaydedildi.")
                st.rerun()
            except ValueError as exc:
                st.error(f"Geçersiz giriş: {exc}")

    if st.button("↺ Fabrikayı Başlangıca Sıfırla", key="settings_reset_btn"):
        reset_web_simulator()
        st.success("Fabrika başlangıç durumuna sıfırlandı.")
        st.rerun()

    with st.container(border=True):
        st.markdown("**Endüstri Mühendisliği Varsayımları ve Bulut Kalıcılığı**")
        st.markdown(
            f"- Mevcut hat darboğaz kapasitesi motor tarafından dinamik hesaplanır "
            f"(anlık kapasite: **{simulator.get_current_hourly_capacity():.0f} ad/sa**).\n"
            "- 1 simülasyon saati, gerçek dünya saatinden bağımsız olarak 1 saatlik fabrika operasyonunu temsil eder.\n"
            "- **Bulut Oturum Kalıcılığı:** Web sürümünde her tarayıcı oturumu izole bir SQLite dosyası kullanır. "
            "Streamlit Community Cloud geçici dosya sistemine sahip olduğundan, veriler aktif oturum boyunca korunur; "
            "uygulama uyku moduna geçtiğinde veya yeniden başlatıldığında oturum verileri sıfırlanır."
        )
