"""Unit tests for Phase 6 quality control and defect breakdown."""

from pathlib import Path

import pytest

from app.data.database import FactoryDatabase
from app.data.models import DEFECT_TYPES
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "quality.db"))


def test_increasing_defect_rate_reduces_accepted_output_and_raises_cost(
    tmp_path: Path,
) -> None:
    """Verify higher defect rate increases defective items, lowers efficiency, and raises cost."""
    baseline = _make_sim(tmp_path / "base")
    high_defect = _make_sim(tmp_path / "high")

    high_defect.set_defect_rate(0.20)  # 20% defect rate

    for _ in range(3):
        baseline.step_one_hour()
        high_defect.step_one_hour()

    base_q = baseline.get_quality_summary()
    high_q = high_defect.get_quality_summary()

    assert high_q["defective_products"] > base_q["defective_products"]
    assert high_q["quality_rate_pct"] < base_q["quality_rate_pct"]
    assert high_q["total_defect_cost"] > base_q["total_defect_cost"]
    assert (
        high_defect.get_dashboard_summary()["production_efficiency_pct"]
        < baseline.get_dashboard_summary()["production_efficiency_pct"]
    )


def test_defect_breakdown_and_inspection_improvement(tmp_path: Path) -> None:
    """Verify defect categories sum properly and stricter inspection cuts defect rate."""
    sim = _make_sim(tmp_path)
    sim.set_defect_rate(0.15)
    sim.step_one_hour()
    sim.step_one_hour()

    q_before = sim.get_quality_summary()
    assert sum(q_before["defect_breakdown"].values()) == q_before["defective_products"]
    assert set(q_before["defect_breakdown"].keys()) == set(DEFECT_TYPES)

    # Increase inspection strictness -> effective defect rate drops
    sim.set_inspection_level(2.0)
    assert sim.get_quality_summary()["effective_defect_rate_pct"] == 7.5

    with pytest.raises(ValueError):
        sim.set_defect_rate(0.95)
    with pytest.raises(ValueError):
        sim.set_inspection_level(0.1)
