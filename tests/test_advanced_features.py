"""Comprehensive tests for advanced configuration, CRUD, procurement, OEE, scenarios, and AI."""

from pathlib import Path

import pytest

from app.ai.assistant import FactoryAIAssistant
from app.ai.prompts import build_factory_context
from app.data.database import FactoryDatabase
from app.data.models import (
    PO_STATUS_DELAYED,
    PO_STATUS_DELIVERED,
    PO_STATUS_DRAFT,
    STOCK_STATUS_LOW,
    STOCK_STATUS_ORDERED,
    ScenarioConfig,
)
from app.simulation.factory import FactorySimulator
from app.simulation.reports import (
    build_periodic_production_summary,
    build_printable_html_report,
    export_report_to_csv,
)


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "adv.db"))


def test_dynamic_production_and_machine_configuration_effects(tmp_path: Path) -> None:
    """Verify production capacity ceiling, working hours, and machine config affect output."""
    sim = _make_sim(tmp_path)

    # Lowering configured hourly capacity caps output at 40
    sim.configure_production_parameters(
        configured_hourly_capacity=40.0,
        shift_hours=10,
        num_shifts=2,
        working_days_per_week=6,
        num_production_lines=1,
        daily_target=600,
        speed_multiplier=1.0,
    )
    assert sim.get_current_hourly_capacity() == 40.0
    rec = sim.step_one_hour()
    assert rec.actual_output == 40
    assert rec.planned_output == 30  # 600 / (10 * 2)

    # Raising configured capacity above machine limit (60) must NOT exceed real bottleneck
    sim.configure_production_parameters(
        configured_hourly_capacity=80.0,
        shift_hours=8,
        num_shifts=1,
        working_days_per_week=6,
        num_production_lines=1,
        daily_target=480,
        speed_multiplier=1.0,
    )
    assert sim.get_current_hourly_capacity() == 60.0

    # Raising bottleneck machine speed (MAK-02 from 60 -> 60*1.25 = 75, STG-03 stage=60 -> cap=60,
    # or lowering MAK-02 capacity to 45 drops bottleneck directly)
    sim.configure_machine(
        machine_id="MAK-02",
        name="Montaj Makinesi",
        capacity_per_hour=45.0,
        processing_time_min=1.33,
        operating_speed=1.0,
        failure_probability=0.0,
        avg_repair_hours=2,
        maintenance_duration_hours=1,
        maintenance_interval_hours=0,
        hourly_operating_cost=240.0,
    )
    assert sim.get_current_hourly_capacity() == 45.0
    assert sim.get_bottleneck_info()["stage_name"] == "Mekanik Montaj"


def test_inventory_crud_rop_and_safe_deletion(tmp_path: Path) -> None:
    """Verify editing, adding, ROP calculation, and dependency-checked deletion."""
    sim = _make_sim(tmp_path)

    # Edit existing material
    sim.edit_material(
        original_material_id="MAT-01",
        new_material_id="MAT-01",
        name="Metal iskelet v2",
        current_stock=200.0,
        min_stock=150.0,
        safety_stock=120.0,
        reorder_point=240.0,
        max_stock=2500.0,
        unit="adet",
        unit_cost=460.0,
        consumption_per_unit=1.0,
    )
    assert sim.materials[0].name == "Metal iskelet v2"
    assert sim.materials[0].stock_status == STOCK_STATUS_LOW

    # Recalculate ROP from configured capacity & supplier lead time
    sim.configure_supplier_parameters(
        normal_delivery_time_hours=4,
        supplier_delay_hours=2,
        supplier_reliability=0.95,
        ordering_cost=500.0,
        min_order_qty=50.0,
        max_order_qty=2000.0,
    )
    new_rop = sim.recalculate_material_rop("MAT-01")
    assert new_rop == 60.0 * 4 + 120.0  # 360.0

    # Add brand new material and verify simulation consumes it
    sim.add_new_material(
        material_id="MAT-06",
        name="Koltuk Kumaşı",
        current_stock=300.0,
        min_stock=50.0,
        safety_stock=40.0,
        reorder_point=120.0,
        max_stock=1000.0,
        unit="metre",
        unit_cost=90.0,
        consumption_per_unit=2.0,
    )
    rec = sim.step_one_hour()
    mat6 = sim.inventory_manager.get_material("MAT-06")
    assert mat6.current_stock == 300.0 - (rec.actual_output * 2.0)

    # Safe deletion: blocked while consumption_per_unit > 0 and open orders exist
    with pytest.raises(ValueError):
        sim.delete_material("MAT-06")

    # Resolve dependency by setting BOM consumption to 0, then delete safely
    sim.edit_material(
        original_material_id="MAT-06",
        new_material_id="MAT-06",
        name="Koltuk Kumaşı",
        current_stock=mat6.current_stock,
        min_stock=50.0,
        safety_stock=40.0,
        reorder_point=120.0,
        max_stock=1000.0,
        unit="metre",
        unit_cost=90.0,
        consumption_per_unit=0.0,
    )
    removed = sim.delete_material("MAT-06")
    assert removed == "Koltuk Kumaşı"


def test_procurement_lifecycle_delay_and_duplicate_receipt_guard(tmp_path: Path) -> None:
    """Verify PO creation, approval, delay, partial/full receipt, and no duplicate stock add."""
    sim = _make_sim(tmp_path)
    sim.inventory_manager.set_stock_level("MAT-01", 200.0, hour=0)

    # Create Draft PO then approve it
    po = sim.create_purchase_order(
        supplier_id="TED-01",
        material_id="MAT-01",
        quantity=200.0,
        initial_status=PO_STATUS_DRAFT,
    )
    assert po.status == PO_STATUS_DRAFT
    sim.approve_purchase_order(po.po_id)
    assert sim.materials[0].stock_status == STOCK_STATUS_ORDERED

    # Delay PO using global/supplier delay
    sim.simulate_purchase_order_delay(po.po_id, delay_hours=2)
    assert po.status == PO_STATUS_DELAYED

    # Partial receipt (+80), then remaining (+120)
    sim.receive_purchase_order(po.po_id, receive_quantity=80.0)
    assert sim.materials[0].current_stock == 280.0
    sim.receive_purchase_order(po.po_id)
    assert po.status == PO_STATUS_DELIVERED
    assert sim.materials[0].current_stock == 400.0

    # Duplicate receipt must fail cleanly
    with pytest.raises(ValueError):
        sim.receive_purchase_order(po.po_id)


def test_oee_quality_fpy_copq_and_persistence(tmp_path: Path) -> None:
    """Verify OEE, FPY, COPQ, Pareto, and full SQLite save/reload round-trip."""
    db_path = tmp_path / "persist.db"
    sim = FactorySimulator(database=FactoryDatabase(db_path=db_path))
    sim.set_defect_rate(0.10)
    rec = sim.step_one_hour()

    assert 0 < rec.oee_score <= 100.0
    assert rec.rework_count + rec.scrap_count == rec.defective_output

    qual = sim.get_quality_summary()
    assert qual["cost_of_poor_quality"] > 0
    assert len(qual["pareto"]) == 4

    # Reload from SQLite and verify new fields survive
    reloaded = FactorySimulator(database=FactoryDatabase(db_path=db_path))
    assert reloaded.settings.configured_hourly_capacity == sim.settings.configured_hourly_capacity
    assert reloaded.production_records[0].oee_score == rec.oee_score
    assert reloaded.quality_records[0].rework_count == rec.rework_count


def test_isolated_scenario_analysis_and_reports_and_ai(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify scenarios do not mutate live state, reports stay consistent, and AI reads new data."""
    monkeypatch.setenv("AI_PROVIDER", "demo")
    sim = _make_sim(tmp_path)
    sim.step_one_hour()
    live_hour_before = sim.settings.current_hour
    live_stock_before = sim.materials[0].current_stock

    scen_a = sim.run_and_save_scenario(
        ScenarioConfig(
            scenario_id="SEN-A",
            name="Baz Senaryo",
            simulation_hours=4,
            capacity_multiplier=1.0,
            consumption_multiplier=1.0,
            supplier_lead_time_hours=2,
            defect_rate=0.025,
        )
    )
    scen_b = sim.run_and_save_scenario(
        ScenarioConfig(
            scenario_id="SEN-B",
            name="Yüksek Kapasite",
            simulation_hours=4,
            capacity_multiplier=1.25,
            consumption_multiplier=1.1,
            supplier_lead_time_hours=3,
            defect_rate=0.02,
        )
    )

    # Live simulation must remain untouched
    assert sim.settings.current_hour == live_hour_before
    assert sim.materials[0].current_stock == live_stock_before
    assert scen_b.total_production > scen_a.total_production

    # Reports & CSV/HTML consistency
    periodic = build_periodic_production_summary(sim)
    assert periodic["actual_total"] == sim.get_dashboard_summary()["actual_production"]
    csv_file = export_report_to_csv(sim, tmp_path / "full_report.csv")
    assert "OEE Skoru" in csv_file.read_text(encoding="utf-8-sig")
    html_text = build_printable_html_report(sim)
    assert "Katkı Marjı" in html_text

    # AI Assistant full context & new IE questions
    ctx = build_factory_context(sim)
    assert "supplier_performance" in ctx
    assert len(ctx["scenario_results"]) == 2
    assistant = FactoryAIAssistant(load_env=False)
    r_cap = assistant.analyze(sim, "Üretim kapasitesi %20 artarsa ne olur?")
    assert "Gerçek Veri" in r_cap.explanation
    r_sup = assistant.analyze(sim, "Hangi tedarikçi düşük performans gösteriyor?")
    assert r_sup.priority == "Yüksek"
