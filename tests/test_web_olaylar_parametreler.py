"""Arıza ve Olaylar sayfası: kullanıcının seçtiği her değer motoru gerçekten değiştirmeli."""
import os

from streamlit.testing.v1 import AppTest

from app.data.models import MACHINE_STATUS_FAILED, MACHINE_STATUS_RUNNING

APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "streamlit_app.py")


def _open_page() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.button(key="nav_Arıza ve Olaylar").click().run()
    assert not at.exception
    return at


def _sim(at):
    return at.session_state["simulator"]


def _machine(at, mid):
    return next(m for m in _sim(at).machines if m.machine_id == mid)


def _material(at, mid):
    return next(m for m in _sim(at).materials if m.material_id == mid)


def test_default_values_still_work_like_before():
    at = _open_page()
    at.button(key="scen_a").click().run()
    assert _machine(at, "MAK-02").status == MACHINE_STATUS_FAILED


def test_user_can_choose_which_machine_fails():
    at = _open_page()
    at.selectbox(key="scen_a_machine").set_value("MAK-04").run()
    at.button(key="scen_a").click().run()
    assert _machine(at, "MAK-04").status == MACHINE_STATUS_FAILED
    assert _machine(at, "MAK-02").status == MACHINE_STATUS_RUNNING


def test_failure_preview_matches_the_real_result():
    at = _open_page()
    now = _sim(at).get_current_hourly_capacity()
    preview = _sim(at).preview_capacity_if_machine_status("MAK-02", MACHINE_STATUS_FAILED)
    text = " ".join(c.value for c in at.caption)
    assert f"{now:.0f} → {preview:.0f}" in text
    at.button(key="scen_a").click().run()
    assert _sim(at).get_current_hourly_capacity() == preview      # preview was truthful
    assert _machine(at, "MAK-02").status == MACHINE_STATUS_FAILED


def test_already_failed_machine_disables_its_button():
    at = _open_page()
    at.button(key="scen_a").click().run()
    assert at.button(key="scen_a").disabled is True


def test_user_can_choose_material_and_stock_level():
    at = _open_page()
    at.selectbox(key="scen_b_material").set_value("MAT-02").run()
    at.number_input(key="scen_b_stock").set_value(77.0).run()
    at.button(key="scen_b").click().run()
    assert _material(at, "MAT-02").current_stock == 77.0
    assert _material(at, "MAT-01").current_stock != 77.0           # other material untouched


def test_user_can_choose_defect_rate():
    at = _open_page()
    at.slider(key="scen_c_rate").set_value(33).run()
    at.button(key="scen_c").click().run()
    assert abs(_sim(at).get_quality_summary()["base_defect_rate_pct"] - 33.0) < 1e-9


def test_user_can_choose_supplier_delay_hours():
    at = _open_page()
    mat = _material(at, "MAT-01")
    hour = _sim(at).settings.current_hour
    expected = (mat.delivery_eta_hour + 6) if (mat.pending_delivery_qty > 0 and mat.delivery_eta_hour is not None) \
        else hour + 1 + 6
    at.slider(key="scen_d_hours").set_value(6).run()
    at.button(key="scen_d").click().run()
    assert _material(at, "MAT-01").delivery_eta_hour == expected
    assert _material(at, "MAT-01").delivery_delayed is True


def test_scenario_e_applies_only_the_chosen_problems_with_the_chosen_values():
    at = _open_page()
    at.selectbox(key="scen_a_machine").set_value("MAK-05").run()
    at.slider(key="scen_c_rate").set_value(27).run()
    at.multiselect(key="scen_e_selection").set_value(["A", "C"]).run()
    stock_before = _material(at, "MAT-01").current_stock
    at.button(key="scen_e").click().run()
    assert _machine(at, "MAK-05").status == MACHINE_STATUS_FAILED
    assert abs(_sim(at).get_quality_summary()["base_defect_rate_pct"] - 27.0) < 1e-9
    assert _material(at, "MAT-01").current_stock == stock_before   # B was not selected
    assert not at.exception


def test_result_message_is_shown_after_applying():
    at = _open_page()
    at.button(key="scen_c").click().run()
    assert any("Hata oranı" in s.value for s in at.success)


def test_every_scenario_widget_survives_a_simulated_hour():
    at = _open_page()
    at.slider(key="scen_c_rate").set_value(40).run()
    at.button(key="top_step").click().run()
    assert at.slider(key="scen_c_rate").value == 40


def test_machine_time_field_in_parameters_page_changes_capacity():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.button(key="nav_Fabrika Parametreleri").click().run()
    proc = [w for w in at.number_input if str(w.label).startswith("İşlem Süresi")][0]
    proc.set_value(2.0)          # no run() here: form values are sent on submit
    save = [b for b in at.button if b.label == "💾 Makine Parametrelerini Kaydet"][0]
    save.click().run()
    first = at.session_state["simulator"].machines[0]
    assert first.processing_time_min == 2.0 and first.capacity_per_hour == 30.0
