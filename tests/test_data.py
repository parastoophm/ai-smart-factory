"""Unit tests for Phase 2 factory data models, initial data, and SQLite persistence."""

from pathlib import Path

from app.data.database import FactoryDatabase
from app.data.initial_data import (
    create_initial_machines,
    create_initial_materials,
    create_initial_orders,
    create_initial_settings,
    create_initial_stages,
)
from app.data.models import (
    MACHINE_STATUS_FAILED,
    STOCK_STATUS_CRITICAL,
    STOCK_STATUS_OK,
    STOCK_STATUS_OUT,
    HourlyProductionRecord,
)


def test_initial_factory_entities_match_specification() -> None:
    """Verify initial stages, machines, materials, and orders match spec counts and names."""
    settings = create_initial_settings()
    stages = create_initial_stages()
    machines = create_initial_machines()
    materials = create_initial_materials()
    orders = create_initial_orders()

    assert settings.product_name == "Otomobil Koltuk Mekanizması"
    assert settings.daily_target == 480
    assert len(stages) == 6
    assert [s.name for s in stages] == [
        "Hammadde Kabul",
        "Parça Hazırlama",
        "Mekanik Montaj",
        "Kalite Kontrol",
        "Paketleme",
        "Mamül Deposu",
    ]
    assert len(machines) == 5
    assert len(materials) == 5
    assert sum(o.quantity for o in orders) == 480


def test_material_stock_status_thresholds() -> None:
    """Verify dynamic stock status changes across yeterli, kritik, and tükendi."""
    materials = create_initial_materials()
    frame = materials[0]
    assert frame.stock_status == STOCK_STATUS_OK

    frame.current_stock = frame.min_stock
    assert frame.stock_status == STOCK_STATUS_CRITICAL

    frame.current_stock = 0.0
    assert frame.stock_status == STOCK_STATUS_OUT


def test_database_save_load_and_reset(tmp_path: Path) -> None:
    """Verify SQLite persistence round-trip and reset back to factory defaults."""
    db_file = tmp_path / "test_factory.db"
    db = FactoryDatabase(db_path=db_file)

    state = db.load_full_state()
    assert state["settings"].current_hour == 0
    assert len(state["machines"]) == 5
    assert len(state["materials"]) == 5

    # Mutate state and save
    state["settings"].current_hour = 3
    state["machines"][1].status = MACHINE_STATUS_FAILED
    state["materials"][0].current_stock = 120.0
    state["production_records"].append(
        HourlyProductionRecord(
            hour=1,
            planned_output=60,
            actual_output=58,
            accepted_output=56,
            defective_output=2,
            downtime_hours=0.0,
            machine_availability=100.0,
            material_cost=49590.0,
            operating_cost=870.0,
            defect_cost=360.0,
            bottleneck_reason="Normal operasyon",
        )
    )

    db.save_full_state(**state)

    reloaded = db.load_full_state()
    assert reloaded["settings"].current_hour == 3
    assert reloaded["machines"][1].status == MACHINE_STATUS_FAILED
    assert reloaded["materials"][0].current_stock == 120.0
    assert len(reloaded["production_records"]) == 1

    # Reset must restore defaults
    reset_state = db.reset_to_initial_state()
    assert reset_state["settings"].current_hour == 0
    assert reset_state["machines"][1].status == "Çalışıyor"
    assert reset_state["materials"][0].current_stock == 600.0
    assert reset_state["production_records"] == []
