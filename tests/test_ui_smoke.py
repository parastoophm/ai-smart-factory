"""UI smoke tests verifying all 9 navigation pages render and refresh cleanly."""

from pathlib import Path

from app.data.database import FactoryDatabase
from app.main import SmartFactoryApp
from app.simulation.factory import FactorySimulator


def test_desktop_app_all_pages_render_and_refresh(tmp_path: Path) -> None:
    """Instantiate SmartFactoryApp, step simulation, visit all 9 pages, and close."""
    db = FactoryDatabase(db_path=tmp_path / "ui_smoke.db")
    sim = FactorySimulator(database=db)
    app = SmartFactoryApp(simulator=sim)

    try:
        app.step_simulation()
        sim.trigger_scenario_machine_failure("MAK-02")
        app.step_simulation()

        app.select_page("ai")
        app.pages["ai"]._ask_question(
            "Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner."
        )
        assert app.pages["ai"].last_recommendation.suggested_decision_code == "repair_machine"

        sim.apply_management_decision("repair_machine")
        app.step_simulation()

        for key, _label in SmartFactoryApp.NAV_ITEMS:
            app.select_page(key)
            app.update_idletasks()

        assert sim.settings.current_hour == 3
        assert len(app.pages) == 9
    finally:
        app._cancel_tick()
        app.destroy()
