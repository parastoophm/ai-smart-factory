"""Navigation test: clicking each sidebar button must show the matching page.

The old smoke test called select_page() directly and never checked what the user actually
SEES, so it missed the bug where the sidebar changed color but the page stayed on "Ayarlar".
"""
from pathlib import Path

from app.data.database import FactoryDatabase
from app.main import SmartFactoryApp
from app.simulation.factory import FactorySimulator


def _visible_page(app: SmartFactoryApp) -> str | None:
    """Return the key of the top-most visible page."""
    app.update()
    container = app.content_container
    stacking = [str(w) for w in container.tk.call("winfo", "children", str(container))]
    outer = {key: str(getattr(page, "_parent_frame", page)) for key, page in app.pages.items()}
    mapped = [k for k, name in outer.items() if container.nametowidget(name).winfo_ismapped()]
    return max(mapped, key=lambda k: stacking.index(outer[k])) if mapped else None


def test_app_starts_on_main_dashboard_and_every_nav_button_switches_page(tmp_path: Path) -> None:
    sim = FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "nav.db"))
    app = SmartFactoryApp(simulator=sim)
    try:
        assert _visible_page(app) == "ana_panel"
        for key in app.nav_buttons:
            app.nav_buttons[key].invoke()          # a real click on the sidebar button
            assert _visible_page(app) == key, f"clicked '{key}' but another page is visible"
    finally:
        app._cancel_tick()
        app.destroy()
