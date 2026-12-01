"""Unit tests for Phase 5 inventory management and supplier delays."""

from pathlib import Path

import pytest

from app.data.database import FactoryDatabase
from app.data.models import STOCK_STATUS_CRITICAL
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "inventory.db"))


def test_add_stock_and_view_movements(tmp_path: Path) -> None:
    """Verify adding stock updates inventory, logs movement, and validates positive qty."""
    sim = _make_sim(tmp_path)
    before = sim.materials[0].current_stock

    sim.add_material_stock("MAT-01", 100.0, note="Acil takviye")
    assert sim.materials[0].current_stock == before + 100.0

    movements = sim.get_stock_movements()
    assert len(movements) == 1
    assert movements[0].movement_type == "Stok Ekleme"
    assert movements[0].change_qty == 100.0

    with pytest.raises(ValueError):
        sim.add_material_stock("MAT-01", -10.0)


def test_critical_stock_warning_and_shortage_impact(tmp_path: Path) -> None:
    """Verify low stock triggers warnings and eventual exhaustion halts production."""
    sim = _make_sim(tmp_path)
    sim.inventory_manager.set_stock_level("MAT-01", 90.0, hour=0, note="Test düşük stok")
    sim.save()

    assert sim.materials[0].stock_status == STOCK_STATUS_CRITICAL
    warnings = sim.get_stock_warnings()
    assert any("Metal iskelet" in w for w in warnings)

    # Hour 1 produces 60 -> 30 left
    rec1 = sim.step_one_hour()
    assert rec1.actual_output == 60
    assert sim.materials[0].current_stock == 30.0

    # Hour 2 can only produce 30 -> 0 left
    rec2 = sim.step_one_hour()
    assert rec2.actual_output == 30
    assert sim.materials[0].current_stock == 0.0

    # Hour 3 stops at 0
    rec3 = sim.step_one_hour()
    assert rec3.actual_output == 0


def test_supplier_delivery_delay_postpones_replenishment(tmp_path: Path) -> None:
    """Verify delayed delivery arrives only after extended ETA and logs arrival."""
    sim = _make_sim(tmp_path)
    sim.inventory_manager.set_stock_level("MAT-01", 60.0, hour=0)
    sim.schedule_material_delivery("MAT-01", 200.0, eta_hour=1)
    sim.simulate_supplier_delay("MAT-01", delay_hours=2)  # New ETA = hour 3

    assert sim.materials[0].delivery_delayed is True
    assert sim.materials[0].delivery_eta_hour == 3

    # Hour 1: consumes remaining 60, delivery has NOT arrived yet
    rec1 = sim.step_one_hour()
    assert rec1.actual_output == 60
    assert sim.materials[0].current_stock == 0.0

    # Hour 2: still waiting for delayed delivery -> 0 produced
    rec2 = sim.step_one_hour()
    assert rec2.actual_output == 0

    # Hour 3: delayed delivery arrives at start of hour 3 -> production resumes!
    rec3 = sim.step_one_hour()
    assert rec3.actual_output == 60
    assert sim.materials[0].current_stock == 140.0
    assert sim.materials[0].delivery_delayed is False
