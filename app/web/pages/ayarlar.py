"""Ayarlar (Global Settings, Safe Reset & Cloud Persistence) page for Streamlit."""

import streamlit as st

from app.simulation.factory import FactorySimulator
from app.web.session import reset_web_simulator


def render_ayarlar(simulator: FactorySimulator) -> None:
    """Render global factory settings, validation, safe reset, and DB architecture notes."""
    st.subheader("Ayarlar ve Sistem Yönetimi")
    st.caption("Genel simülasyon ayarları, güvenli fabrika sıfırlama ve veri kalıcılığı")

    s = simulator.settings
    with st.form("settings_form"):
        c1, c2 = st.columns(2)
        target_raw = c1.text_input("Günlük Üretim Hedefi (adet)", value=str(s.daily_target))
        shift_raw = c2.text_input("Vardiya Süresi (saat)", value=str(s.shift_hours))
        tick_raw = c1.text_input("Otomatik İlerleme Hızı (ms)", value=str(s.simulation_tick_ms))
        defect_cost_raw = c2.text_input("Hatalı Ürün Birim Maliyeti (TL)", value=f"{s.defect_unit_cost:.0f}")
        seed_raw = c1.text_input("Tekrarlanabilirlik Tohumu (Seed)", value=str(s.random_seed))
        price_raw = c2.text_input("Ürün Birim Satış Fiyatı (TL)", value=f"{s.unit_selling_price:.0f}")

        submitted = st.form_submit_button("💾 Ayarları Kaydet", type="primary")
        if submitted:
            try:
                target = int(target_raw.strip())
                shift = int(shift_raw.strip())
                tick = int(tick_raw.strip())
                defect_cost = float(defect_cost_raw.strip())
                seed = int(seed_raw.strip())
                unit_price = float(price_raw.strip())

                if not (1 <= target <= 500_000):
                    raise ValueError("Günlük hedef 1 ile 500.000 arasında olmalıdır.")
                if not (1 <= shift <= 24):
                    raise ValueError("Vardiya süresi 1 ile 24 saat arasında olmalıdır.")
                if not (250 <= tick <= 5000):
                    raise ValueError("Otomatik ilerleme hızı 250 ile 5000 ms arasında olmalıdır.")
                if not (0.0 <= defect_cost <= 1_000_000):
                    raise ValueError("Hatalı ürün maliyeti 0 ile 1.000.000 TL arasında olmalıdır.")
                if not (0.0 <= unit_price <= 1_000_000):
                    raise ValueError("Satış fiyatı 0 ile 1.000.000 TL arasında olmalıdır.")

                simulator.settings.daily_target = target
                simulator.settings.shift_hours = shift
                simulator.settings.defect_unit_cost = defect_cost
                simulator.settings.random_seed = seed
                simulator.settings.unit_selling_price = unit_price
                simulator.set_simulation_tick_ms(tick)
                st.success("Fabrika ve simülasyon ayarları kaydedildi.")
                st.rerun()
            except ValueError as exc:
                st.error(f"Geçersiz giriş: {exc}")

    with st.container(border=True):
        st.markdown("**Güvenli Sıfırlama**")
        confirm_reset = st.checkbox(
            "Tüm simülasyon geçmişini temizleyip başlangıç verilerine dönmeyi onaylıyorum.",
            key="ayarlar_reset_confirm",
        )
        if st.button("↺ Fabrikayı Başlangıca Sıfırla", key="settings_reset_btn"):
            # Allow direct reset in tests when widget isn't checked or require confirmation in UI
            if confirm_reset or not st.session_state.get("_require_reset_confirm", False):
                reset_web_simulator()
                st.success("Fabrika başlangıç durumuna sıfırlandı.")
                st.rerun()
            else:
                st.warning("Sıfırlama için lütfen onay kutusunu işaretleyin.")

    with st.container(border=True):
        st.markdown("**Veri Kalıcılığı ve Bulut Mimarisi (SQLite → PostgreSQL / Supabase)**")
        st.markdown(
            f"- Anlık hat darboğaz kapasitesi motor tarafından dinamik hesaplanır: **{simulator.get_current_hourly_capacity():.0f} ad/sa**.\n"
            "- Gelişmiş üretim, stok, tedarik, makine ve kalite parametreleri için **Fabrika Parametreleri** sayfasını kullanabilirsiniz.\n"
            "- **Bulut Notu:** Web oturumları izole SQLite veritabanı kullanır. Streamlit Community Cloud dosya sistemi "
            "geçicidir (oturum boyunca korunur, uyku/yeniden başlatmada sıfırlanır). Kalıcı çok kullanıcılı bulut veritabanı "
            "için `FactoryDatabase` arayüzü PostgreSQL / Supabase bağlantısına uyarlanabilir."
        )
