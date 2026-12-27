"""Çıktı Analizi sayfası: gerçek tıklamalarla çalıştır ve sonuçların doğruluğunu kontrol et."""
import os

from streamlit.testing.v1 import AppTest

from app.simulation.output_analysis import Scenario, run_study, summarize

APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "streamlit_app.py")


def open_page() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.sidebar.button(key="nav_Çıktı Analizi").click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_page_renders_and_explains_why_terminating_is_chosen():
    at = open_page()
    assert any("Neden bitişli" in i.value for i in at.info)
    assert at.number_input(key="ca_warm_True").disabled is True            # bitişli: ısınma kapalı


def test_nonterminating_choice_enables_warmup():
    at = open_page()
    at.radio(key="ca_kind").set_value("Bitimsiz (kararlı durum)").run()
    assert at.number_input(key="ca_warm_False").disabled is False
    assert at.number_input(key="ca_warm_False").value > 0


def test_run_produces_tables_matching_the_library():
    at = open_page()
    at.number_input(key="ca_reps").set_value(5)
    at.number_input(key="ca_hours_True").set_value(24).run()
    at.button(key="ca_run").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("tamamlandı" in s.value for s in at.success)
    assert len(at.dataframe) >= 3                                          # özet, tekrar sayısı, karşılaştırma

    # sayfanın gösterdiği ortalama, aynı ayarlarla doğrudan kütüphaneden gelenle AYNI olmalı
    base = Scenario("Baz sistem", failure_pct=2.0, repair_hours=2, repair_distribution="Üstel")
    alt = Scenario("Paralel montaj makinesi", failure_pct=2.0, repair_hours=2, repair_distribution="Üstel",
                   line_capacity=100.0, parallel_machine_of="MAK-02")
    study = run_study([base, alt], 24, 0, 5, 1000)
    expected = round(summarize(study.samples["Baz sistem"]["uretim"], 0.95).mean, 2)
    summary = at.dataframe[0].value
    shown = summary[(summary["Senaryo"] == "Baz sistem") & summary["Ölçüt"].str.startswith("Kabul Edilen")]["Ortalama"].iloc[0]
    assert shown == expected


def test_no_kpi_selected_gives_a_message_not_a_crash():
    at = open_page()
    at.multiselect(key="ca_kpis").set_value([]).run()
    at.button(key="ca_run").click().run()
    assert any("en az bir" in e.value.lower() for e in at.error) and not at.exception


def test_live_factory_is_not_touched_by_the_analysis():
    at = open_page()
    at.number_input(key="ca_reps").set_value(3)
    at.number_input(key="ca_hours_True").set_value(16).run()
    sim = at.session_state["simulator"]
    before = (sim.settings.current_hour, [m.status for m in sim.machines], len(sim.workers), len(sim.machines))
    at.button(key="ca_run").click().run()
    sim = at.session_state["simulator"]
    assert (sim.settings.current_hour, [m.status for m in sim.machines], len(sim.workers), len(sim.machines)) == before
