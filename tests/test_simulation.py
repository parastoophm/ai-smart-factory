"""Unit tests for Phase 3 production simulation engine."""

from pathlib import Path

from app.data.database import FactoryDatabase
from app.data.models import MACHINE_STATUS_FAILED, MACHINE_STATUS_RUNNING
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    """Create an isolated FactorySimulator backed by a temporary SQLite file."""
    db = FactoryDatabase(db_path=tmp_path / "sim_test.db")
    return FactorySimulator(database=db)


def test_normal_production_step_consumes_stock_and_updates_kpis(tmp_path: Path) -> None:
    """Verify 1 normal hour produces 60 units, consumes BOM stock, and logs quality."""
    sim = _make_sim(tmp_path)
    initial_frame_stock = sim.materials[0].current_stock

    record = sim.step_one_hour()
    summary = sim.get_dashboard_summary()

    assert record.hour == 1
    assert record.actual_output == 60
    assert record.accepted_output + record.defective_output == 60
    assert record.machine_availability == 100.0
    assert sim.materials[0].current_stock == initial_frame_stock - 60.0
    assert summary["current_hour"] == 1
    assert summary["actual_production"] == 60
    assert summary["running_machines"] == 5


def test_machine_failure_reduces_output_and_increases_downtime(tmp_path: Path) -> None:
    """Verify assembly failure cuts production capacity and single-stage failure halts line."""
    sim = _make_sim(tmp_path)

    # Fail Montaj Makinesi (MAK-02 in multi-machine STG-03) -> degraded output
    sim.machines[1].status = MACHINE_STATUS_FAILED
    rec1 = sim.step_one_hour()
    assert 0 < rec1.actual_output < 60
    assert rec1.machine_availability == 80.0
    assert rec1.downtime_hours > 0
    assert sim.machines[1].downtime_hours == 1.0

    # Repair MAK-02, then fail Parça Hazırlama Makinesi (MAK-01, sole machine in STG-02) -> halt
    sim.machines[1].status = MACHINE_STATUS_RUNNING
    sim.machines[0].status = MACHINE_STATUS_FAILED
    rec2 = sim.step_one_hour()
    assert rec2.actual_output == 0
    assert rec2.downtime_hours == 1.0


def test_zero_stock_stops_production(tmp_path: Path) -> None:
    """Verify production stops cleanly without crashing when a material reaches zero."""
    sim = _make_sim(tmp_path)
    sim.materials[0].current_stock = 0.0  # Metal iskelet exhausted

    rec = sim.step_one_hour()
    summary = sim.get_dashboard_summary()

    assert rec.actual_output == 0
    assert "Metal iskelet" in rec.bottleneck_reason
    assert "Metal iskelet" in summary["out_of_stock_names"]


def test_reproducibility_and_reset(tmp_path: Path) -> None:
    """Verify identical runs produce identical outputs and reset restores defaults."""
    sim_a = _make_sim(tmp_path / "a")
    sim_b = _make_sim(tmp_path / "b")

    for _ in range(4):
        sim_a.step_one_hour()
        sim_b.step_one_hour()

    assert sim_a.get_dashboard_summary() == sim_b.get_dashboard_summary()

    sim_a.reset()
    assert sim_a.settings.current_hour == 0
    assert sim_a.production_records == []
    assert sim_a.materials[0].current_stock == 600.0
