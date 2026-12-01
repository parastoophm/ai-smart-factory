"""Unit tests for Phase 4 machine monitoring and controls."""

from pathlib import Path

import pytest

from app.data.database import FactoryDatabase
from app.data.models import (
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_IDLE,
    MACHINE_STATUS_MAINTENANCE,
    MACHINE_STATUS_RUNNING,
)
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "machines.db"))


def test_machine_details_and_start_stop_transitions(tmp_path: Path) -> None:
    """Verify machine listing, stopping to Beklemede, and starting back up."""
    sim = _make_sim(tmp_path)
    details = sim.get_all_machine_details()
    assert len(details) == 5
    assert details[1]["name"] == "Montaj Makinesi"
    assert details[1]["stage_name"] == "Mekanik Montaj"

    sim.stop_machine("MAK-02")
    assert sim.get_machine_details("MAK-02")["status"] == MACHINE_STATUS_IDLE
    assert sim.get_current_hourly_capacity() == 24.0

    sim.start_machine("MAK-02")
    assert sim.get_machine_details("MAK-02")["status"] == MACHINE_STATUS_RUNNING
    assert sim.get_current_hourly_capacity() == 60.0


def test_machine_failure_blocks_start_until_repaired(tmp_path: Path) -> None:
    """Verify failed machine cannot start directly and repair restores full capacity."""
    sim = _make_sim(tmp_path)
    sim.fail_machine("MAK-02")
    assert sim.get_machine_details("MAK-02")["status"] == MACHINE_STATUS_FAILED
    assert sim.get_current_hourly_capacity() < 60.0

    with pytest.raises(ValueError):
        sim.start_machine("MAK-02")

    sim.repair_machine("MAK-02")
    assert sim.get_machine_details("MAK-02")["status"] == MACHINE_STATUS_RUNNING
    assert sim.get_current_hourly_capacity() == 60.0


def test_scheduled_preventive_maintenance_lifecycle(tmp_path: Path) -> None:
    """Verify future scheduled maintenance activates at target hour and auto-completes."""
    sim = _make_sim(tmp_path)
    sim.schedule_machine_maintenance("MAK-05", target_hour=2)
    assert "Saat 2" in sim.get_machine_details("MAK-05")["maintenance_status"]

    # Hour 1: normal operation
    rec1 = sim.step_one_hour()
    assert rec1.actual_output == 60

    # Hour 2: MAK-05 enters maintenance (STG-05 single machine -> 0 output during maintenance hour)
    rec2 = sim.step_one_hour()
    assert rec2.actual_output == 0
    assert sim.machines[4].downtime_hours == 1.0
    # After hour 2 completes, MAK-05 returns to running automatically
    assert sim.get_machine_details("MAK-05")["status"] == MACHINE_STATUS_RUNNING

    # Hour 3: normal operation resumes
    rec3 = sim.step_one_hour()
    assert rec3.actual_output == 60


def test_immediate_maintenance_puts_machine_in_bakimda(tmp_path: Path) -> None:
    """Verify immediate maintenance switches status to Bakımda for 1 hour."""
    sim = _make_sim(tmp_path)
    sim.schedule_machine_maintenance("MAK-03")
    assert sim.get_machine_details("MAK-03")["status"] == MACHINE_STATUS_MAINTENANCE
    rec = sim.step_one_hour()
    assert rec.actual_output == 24
    assert sim.get_machine_details("MAK-03")["status"] == MACHINE_STATUS_RUNNING
