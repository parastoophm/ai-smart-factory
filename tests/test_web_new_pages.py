"""Web arayüzü: çalışanlar, mamül deposu, fabrika aç/kapat ve yeni makine ekleme (gerçek tıklamalarla)."""
import os

from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "streamlit_app.py")


def open_page(name: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.button(key=f"nav_{name}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def sim(at):
    return at.session_state["simulator"]


def step(at, n=1):
    for _ in range(n):
        at.button(key="top_step").click().run()


# ------------------------------------------------------------------ fabrika aç/kapat
def test_top_bar_closes_and_reopens_the_factory():
    at = open_page("Ana Panel")
    at.button(key="top_factory").click().run()
    assert sim(at).factory_open is False
    assert "FABRİKA KAPALI" in " ".join(m.value for m in at.markdown)
    assert at.button(key="top_factory").label == "🔓 Aç"
    step(at, 2)
    assert sim(at).get_dashboard_summary()["actual_production"] == 0
    at.button(key="top_factory").click().run()
    assert sim(at).factory_open is True and at.button(key="top_factory").label == "🔒 Kapat"
    step(at)
    assert sim(at).get_dashboard_summary()["actual_production"] == 60


# ------------------------------------------------------------------ çalışanlar
def test_workers_page_renders_and_shows_full_staffing():
    at = open_page("Çalışanlar")
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Toplam çalışan"] == "11" and metrics["Gereken çalışan"] == "11"
    assert not at.warning


def test_fire_then_hire_and_assign_through_the_page():
    at = open_page("Çalışanlar")
    victim = next(w for w in sim(at).workers if w.machine_id == "MAK-02").worker_id
    at.selectbox(key="wk_fire_worker").set_value(victim)
    at.checkbox(key="wk_fire_confirm").set_value(True).run()
    at.button(key="wk_fire_btn").click().run()
    assert sim(at).get_current_hourly_capacity() == 40.0
    at.text_input(key="wk_hire_name").set_value("Ayşe Yılmaz")
    at.number_input(key="wk_hire_wage").set_value(190.0).run()
    at.button(key="wk_hire_btn").click().run()
    hired = sim(at).workers[-1]
    assert hired.name == "Ayşe Yılmaz" and hired.hourly_wage == 190.0 and hired.machine_id is None
    assert at.warning                                                          # boşta çalışan uyarısı
    at.selectbox(key="wk_assign_worker").set_value(hired.worker_id).run()
    at.selectbox(key="wk_assign_target").set_value("MAK-02").run()
    assert any("40 → 60" in c.value for c in at.caption)                      # önizleme
    at.button(key="wk_assign_btn").click().run()
    assert sim(at).get_current_hourly_capacity() == 60.0


def test_fire_requires_confirmation():
    at = open_page("Çalışanlar")
    assert at.button(key="wk_fire_btn").disabled is True


def test_required_operators_can_be_changed_in_the_page():
    at = open_page("Çalışanlar")
    at.selectbox(key="wk_req_machine").set_value("MAK-01").run()
    at.number_input(key="wk_req_count").set_value(4).run()
    at.button(key="wk_req_btn").click().run()
    assert sim(at).machines[0].required_operators == 4 and sim(at).machines[0].staffing_factor == 0.5


# ------------------------------------------------------------------ mamül deposu
def test_warehouse_page_with_no_stock_explains_itself():
    at = open_page("Mamül Deposu ve Sevkiyat")
    assert any("Depoda gönderilecek ürün yok" in i.value for i in at.info)


def test_ship_cancel_and_withdraw_through_the_page():
    at = open_page("Ana Panel")
    step(at, 5)
    at.sidebar.button(key="nav_Mamül Deposu ve Sevkiyat").click().run()
    stock = sim(at).logistics.stock()
    assert stock == sim(at).get_dashboard_summary()["accepted_production"] > 0
    at.selectbox(key="lg_ship_dest").set_value("HDF-02").run()
    at.number_input(key="lg_ship_qty").set_value(100).run()
    assert any(f"{stock:,} → {stock - 100:,}" in c.value and "600" in c.value for c in at.caption)
    at.button(key="lg_ship_btn").click().run()
    assert sim(at).logistics.stock() == stock - 100 and sim(at).shipments[0].shipping_cost == 600.0
    at.selectbox(key="lg_cancel_sel").set_value("SVK-001").run()
    at.button(key="lg_cancel_btn").click().run()
    assert sim(at).logistics.stock() == stock
    at.number_input(key="lg_wd_qty").set_value(25).run()
    at.selectbox(key="lg_wd_reason").set_value("Numune").run()
    at.button(key="lg_wd_btn").click().run()
    assert sim(at).logistics.stock() == stock - 25 and sim(at).withdrawals[0].reason == "Numune"


def test_destinations_can_be_added_and_deleted_in_the_page():
    at = open_page("Mamül Deposu ve Sevkiyat")
    at.text_input(key="lg_new_name").set_value("Ankara Tesisi")
    at.number_input(key="lg_new_hours").set_value(9).run()
    at.button(key="lg_new_btn").click().run()
    assert sim(at).destinations[-1].name == "Ankara Tesisi" and sim(at).destinations[-1].transit_hours == 9
    at.selectbox(key="lg_dest_sel").set_value("HDF-04").run()
    at.button(key="lg_dest_del_btn").click().run()
    assert all(d.destination_id != "HDF-04" for d in sim(at).destinations)


def test_bad_shipment_shows_a_message_instead_of_crashing():
    at = open_page("Mamül Deposu ve Sevkiyat")
    sim(at).withdrawals.clear()
    at.text_input(key="lg_new_name").set_value("")
    at.button(key="lg_new_btn").click().run()
    assert any("boş olamaz" in e.value for e in at.error) and not at.exception


# ------------------------------------------------------------------ yeni makine
def test_adding_and_removing_a_parallel_machine_through_the_page():
    at = open_page("Makine Takibi")
    at.selectbox(key="mk_add_base").set_value("MAK-02").run()
    at.button(key="mk_add_btn").click().run()
    new = next(m for m in sim(at).machines if m.machine_id == "MAK-06")
    assert new.parallel_of == "MAK-02" and new.required_operators == 3 and len(sim(at).workers) == 14
    assert any("merkezi kapasite" in i.value or "Etki" in i.value for i in list(at.info) + list(at.caption))
    at.checkbox(key="mk_rm_confirm").set_value(True).run()
    at.button(key="mk_rm_btn").click().run()
    assert all(m.machine_id != "MAK-06" for m in sim(at).machines)


def test_all_pages_still_render_with_the_new_state():
    at = open_page("Ana Panel")
    at.button(key="top_factory").click().run()
    sim(at).add_machine("Paralel", "MAK-02", 60.0, 100.0, 3)
    step(at, 2)
    for key in [lbl[1] for lbl in __import__("streamlit_app").NAV_PAGES]:
        at.sidebar.button(key=f"nav_{key}").click().run()
        assert not at.exception, (key, [e.value for e in at.exception])
