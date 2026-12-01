"""Unit tests for Phase 7 factory incidents and combined problem scenarios."""

from pathlib import Path

from app.data.database import FactoryDatabase
from app.data.models import INCIDENT_ACTIVE, INCIDENT_RESOLVED
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "incidents.db"))


def test_scenario_a_machine_failure_and_resolution(tmp_path: Path) -> None:
    """Verify Scenario A logs incident, cuts output, and resolves on repair."""
    sim = _make_sim(tmp_path)
    inc = sim.trigger_scenario_machine_failure("MAK-02")

    assert inc.status == INCIDENT_ACTIVE
    assert inc.affected_stage == "Mekanik Montaj"
    assert len(sim.get_active_incidents()) == 1

    rec = sim.step_one_hour()
    assert rec.actual_output == 24

    sim.repair_machine("MAK-02")
    assert len(sim.get_active_incidents()) == 0
    assert sim.get_incident_log()[0].status == INCIDENT_RESOLVED
    assert sim.get_incident_log()[0].resolution_hour == 1


def test_scenario_b_c_d_individual_impacts(tmp_path: Path) -> None:
    """Verify Scenarios B (shortage), C (defect rate), and D (supplier delay)."""
    sim = _make_sim(tmp_path)
    sim.trigger_scenario_material_shortage("MAT-01", target_stock=20.0)
    sim.trigger_scenario_high_defect_rate(0.25)
    sim.trigger_scenario_supplier_delay("MAT-01", delay_hours=2)

    assert len(sim.get_active_incidents()) == 3
    rec1 = sim.step_one_hour()
    assert rec1.actual_output == 20  # Limited by Metal iskelet=20
    assert sim.get_quality_summary()["defect_rate_pct"] > 5.0


def test_scenario_e_multiple_problems_combined_effects(tmp_path: Path) -> None:
    """Verify Scenario E activates 3 problems simultaneously and computes combined impact."""
    sim = _make_sim(tmp_path)
    incidents = sim.trigger_scenario_multiple_problems()

    assert len(incidents) == 3
    assert len(sim.get_active_incidents()) == 3

    # Hour 1: MAK-02 failed -> max 24/hr, Metal iskelet=45 -> 24 produced, high defect rate
    rec1 = sim.step_one_hour()
    assert rec1.actual_output == 24
    assert sim.materials[0].current_stock == 21.0

    # Hour 2: Metal iskelet=21 -> output drops further to 21
    rec2 = sim.step_one_hour()
    assert rec2.actual_output == 21
    assert sim.materials[0].current_stock == 0.0
