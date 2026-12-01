"""Unit tests for Phase 9 management decisions and before/after comparisons."""

from pathlib import Path

from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "decisions.db"))


def test_repair_decision_calculates_real_before_after_improvement(
    tmp_path: Path,
) -> None:
    """Verify repair decision measures reduced capacity before and restored capacity after."""
    sim = _make_sim(tmp_path)
    sim.trigger_scenario_machine_failure("MAK-02")
    sim.step_one_hour()

    record = sim.apply_management_decision("repair_machine")
    impact = sim.evaluate_decision_impact(record)

    assert record.before_metrics["hourly_capacity"] == 24.0
    assert record.before_metrics["machine_availability_pct"] == 80.0
    assert record.after_metrics["hourly_capacity"] == 60.0
    assert record.after_metrics["machine_availability_pct"] == 100.0
    assert impact["capacity_delta"] == 36.0
    assert impact["availability_delta"] == 20.0
    assert impact["verdict"] == "İyileşti"


def test_replenish_inspection_and_speed_decisions(tmp_path: Path) -> None:
    """Verify stock replenishment, inspection boost, speed reduction, and capacity reallocation."""
    sim = _make_sim(tmp_path)
    sim.trigger_scenario_material_shortage("MAT-01", target_stock=20.0)
    sim.trigger_scenario_high_defect_rate(0.16)

    rec_stock = sim.apply_management_decision("replenish_stock", quantity=300.0)
    assert rec_stock.before_metrics["critical_stock_count"] == 1.0
    assert rec_stock.after_metrics["critical_stock_count"] == 0.0

    rec_insp = sim.apply_management_decision("increase_inspection")
    assert rec_insp.before_metrics["effective_defect_rate_pct"] == 16.0
    assert rec_insp.after_metrics["effective_defect_rate_pct"] == 8.0

    rec_slow = sim.apply_management_decision("reduce_speed")
    assert rec_slow.after_metrics["hourly_capacity"] < rec_slow.before_metrics["hourly_capacity"]
    assert "Azaldı" in sim.evaluate_decision_impact(rec_slow)["verdict"]

    sim.apply_management_decision("restore_speed")
    rec_realloc = sim.apply_management_decision("reallocate_capacity")
    assert rec_realloc.after_metrics["hourly_capacity"] > rec_realloc.before_metrics["hourly_capacity"]
