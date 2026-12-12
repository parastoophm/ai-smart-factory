"""Streamlit session state and per-session SQLite isolation helpers."""

import tempfile
import uuid
from pathlib import Path

import streamlit as st

from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator


SESSION_DB_DIR = Path(tempfile.gettempdir()) / "ai_smart_factory_sessions"


def get_simulator() -> FactorySimulator:
    """Return the per-browser-session FactorySimulator stored in st.session_state."""
    if "session_id" not in st.session_state:
        st.session_state["session_id"] = uuid.uuid4().hex[:12]

    if "simulator" not in st.session_state:
        SESSION_DB_DIR.mkdir(parents=True, exist_ok=True)
        db_path = SESSION_DB_DIR / f"factory_{st.session_state['session_id']}.db"
        db = FactoryDatabase(db_path=db_path)
        st.session_state["simulator"] = FactorySimulator(database=db)

    if "auto_running" not in st.session_state:
        st.session_state["auto_running"] = False
    if "auto_paused" not in st.session_state:
        st.session_state["auto_paused"] = False
    if "active_page" not in st.session_state:
        st.session_state["active_page"] = "Ana Panel"

    return st.session_state["simulator"]


def reset_web_simulator() -> None:
    """Reset simulation state and stop automatic playback."""
    sim = get_simulator()
    sim.reset()
    st.session_state["auto_running"] = False
    st.session_state["auto_paused"] = False
    st.session_state.pop("ai_last_rec", None)


def format_simulation_clock(simulator: FactorySimulator) -> str:
    """Format total simulation hours as Day N - Hour H / shift_hours."""
    total_hours = simulator.settings.current_hour
    shift = max(1, simulator.settings.shift_hours)
    if total_hours == 0:
        return f"Gün 1 - Saat 0 / {shift}"
    day = ((total_hours - 1) // shift) + 1
    hour_in_day = ((total_hours - 1) % shift) + 1
    return f"Gün {day} - Saat {hour_in_day} / {shift} (Toplam: {total_hours} sa)"
