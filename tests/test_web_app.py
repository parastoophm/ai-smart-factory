"""Automated tests for the Streamlit web application using AppTest."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_web_app_loads_steps_navigates_and_runs_demo_flow() -> None:
    """Verify all Streamlit pages, simulation stepping, incidents, decisions, and settings."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=45)
    at.run()
    assert not at.exception

    # Step 1 hour from top bar
    at.button(key="top_step").click().run()
    assert not at.exception
    sim = at.session_state["simulator"]
    assert sim.settings.current_hour == 1
    assert sim.get_dashboard_summary()["actual_production"] == 60

    # Visit every sidebar page
    page_keys = [
        "Fabrika Parametreleri",
        "Üretim Yönetimi",
        "Makine Takibi",
        "Stok Yönetimi",
        "Satın Alma ve Tedarik",
        "Kalite Kontrol",
        "Arıza ve Olaylar",
        "Senaryo Analizi",
        "Raporlar",
        "Ayarlar",
        "Ana Panel",
    ]
    for page_name in page_keys:
        at.sidebar.button(key=f"nav_{page_name}").click().run()
        assert not at.exception, f"Exception on page {page_name}: {at.exception}"

    # Trigger Scenario A (Montaj Makinesi failure)
    at.sidebar.button(key="nav_Arıza ve Olaylar").click().run()
    at.button(key="scen_a").click().run()
    assert not at.exception
    assert at.session_state["simulator"].get_current_hourly_capacity() == 24.0

    # Step 1 hour during failure
    at.button(key="top_step").click().run()
    assert at.session_state["simulator"].production_records[-1].actual_output == 24

    # Apply the repair decision from Üretim Yönetimi
    from app.simulation.decisions import DECISION_CATALOG
    repair_label = next(label for code, label in DECISION_CATALOG if code == "repair_machine")
    at.sidebar.button(key="nav_Üretim Yönetimi").click().run()
    at.selectbox(key="mgmt_decision_select").set_value(repair_label)
    next(b for b in at.button if b.label == "✓ Kararı Uygula").click().run()
    assert not at.exception
    assert at.session_state["simulator"].get_current_hourly_capacity() == 60.0

    # Verify Reports page renders without error after recovery
    at.button(key="top_step").click().run()
    at.sidebar.button(key="nav_Raporlar").click().run()
    assert not at.exception

    # Verify Settings page and Reset
    at.sidebar.button(key="nav_Ayarlar").click().run()
    assert not at.exception
    at.button(key="settings_reset_btn").click().run()
    assert not at.exception
    assert at.session_state["simulator"].settings.current_hour == 0
