"""Isolated What-If Scenario Analysis engine.

Runs multi-hour factory experiments on deep-copied isolated factory state so
the main simulation state is never altered.
"""

import copy
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, List

from app.data.database import FactoryDatabase
from app.data.models import ScenarioConfig, ScenarioResult
from app.simulation.inventory import calculate_reorder_point

if TYPE_CHECKING:
    from app.simulation.factory import FactorySimulator


DEFAULT_SCENARIO_PRESETS: List[ScenarioConfig] = [
    ScenarioConfig(
        scenario_id="SEN-A",
        name="Senaryo A: Mevcut Durum (Baz)",
        description="Mevcut üretim kapasitesi, standart tüketim ve mevcut tedarik süresi.",
        simulation_hours=12,
        capacity_multiplier=1.0,
        consumption_multiplier=1.0,
        supplier_lead_time_hours=2,
        defect_rate=0.025,
        safety_stock_multiplier=1.0,
        downtime_reduction_factor=0.0,
    ),
    ScenarioConfig(
        scenario_id="SEN-B",
        name="Senaryo B: Yüksek Kapasite + Uzun Tedarik",
        description="Üretim kapasitesi %25 artırılır, tüketim %10 artar ve tedarik süresi 5 saate çıkar.",
        simulation_hours=12,
        capacity_multiplier=1.25,
        consumption_multiplier=1.10,
        supplier_lead_time_hours=5,
        defect_rate=0.04,
        safety_stock_multiplier=1.0,
        downtime_reduction_factor=0.0,
    ),
    ScenarioConfig(
        scenario_id="SEN-C",
        name="Senaryo C: Yalın Kalite + Yüksek Emniyet Stoğu",
        description="Duruş/arıza riski azaltılır, hata oranı %1.0'e düşer ve emniyet stoğu %50 artırılır.",
        simulation_hours=12,
        capacity_multiplier=1.10,
        consumption_multiplier=1.0,
        supplier_lead_time_hours=2,
        defect_rate=0.01,
        safety_stock_multiplier=1.5,
        downtime_reduction_factor=0.5,
    ),
]


def run_isolated_scenario(
    base_simulator: "FactorySimulator", config: ScenarioConfig
) -> ScenarioResult:
    """Execute an isolated N-hour simulation without modifying `base_simulator`."""
    from app.simulation.factory import FactorySimulator

    if config.simulation_hours <= 0 or config.simulation_hours > 168:
        raise ValueError("Senaryo simülasyon süresi 1 ile 168 saat arasında olmalıdır.")
    if config.capacity_multiplier <= 0 or config.consumption_multiplier <= 0:
        raise ValueError("Kapasite ve tüketim çarpanları pozitif olmalıdır.")
    if not (0.0 <= config.defect_rate <= 0.80):
        raise ValueError("Senaryo hata oranı %0 ile %80 arasında olmalıdır.")

    with tempfile.TemporaryDirectory() as tmpdir:
        iso_db = FactoryDatabase(db_path=Path(tmpdir) / "scenario.db")
        iso_sim = FactorySimulator(database=iso_db)

        # Copy current baseline configuration cleanly without touching base_simulator
        iso_sim.settings = copy.deepcopy(base_simulator.settings)
        iso_sim.settings.current_hour = 0
        iso_sim.stages = copy.deepcopy(base_simulator.stages)
        iso_sim.machines = copy.deepcopy(base_simulator.machines)
        iso_sim.materials = copy.deepcopy(base_simulator.materials)
        iso_sim.suppliers = copy.deepcopy(base_simulator.suppliers)
        iso_sim.orders = copy.deepcopy(base_simulator.orders)
        for o in iso_sim.orders:
            o.completed_quantity = 0
        for m in iso_sim.machines:
            m.operating_hours = 0.0
            m.downtime_hours = 0.0
        iso_sim.incidents = []
        iso_sim.production_records = []
        iso_sim.stock_movements = []
        iso_sim.quality_records = []
        iso_sim.decision_records = []
        iso_sim.purchase_orders = []
        iso_sim.scenario_results = []
        # Çalışan kadrosu da kopyalanır; yoksa what-if gerçek kadroyu görmezdi.
        iso_sim.workers = copy.deepcopy(base_simulator.workers)
        iso_sim.standard_hourly_wage = base_simulator.standard_hourly_wage
        iso_sim.factory_open = True          # what-if her zaman açık fabrika varsayar
        iso_sim._rebuild_managers()

        # Apply scenario parameter overrides
        iso_sim.settings.configured_hourly_capacity = round(
            iso_sim.settings.configured_hourly_capacity * config.capacity_multiplier, 1
        )
        for stg in iso_sim.stages:
            stg.capacity_per_hour = round(stg.capacity_per_hour * config.capacity_multiplier, 1)
        for mac in iso_sim.machines:
            mac.capacity_per_hour = round(mac.capacity_per_hour * config.capacity_multiplier, 1)
            mac.failure_probability = round(
                mac.failure_probability * max(0.0, 1.0 - config.downtime_reduction_factor),
                4,
            )

        iso_sim.settings.base_defect_rate = config.defect_rate
        iso_sim.settings.normal_delivery_time_hours = max(1, config.supplier_lead_time_hours)
        for sup in iso_sim.suppliers:
            sup.normal_lead_time_hours = max(1, config.supplier_lead_time_hours)
            sup.total_orders = 0
            sup.delivered_orders = 0
            sup.on_time_deliveries = 0
            sup.total_delivery_hours = 0.0
            sup.total_spend = 0.0

        hourly_demand = iso_sim.settings.configured_hourly_capacity
        for mat in iso_sim.materials:
            mat.consumption_per_unit = round(
                mat.consumption_per_unit * config.consumption_multiplier, 3
            )
            mat.safety_stock = round(mat.safety_stock * config.safety_stock_multiplier, 1)
            mat.min_stock = round(mat.min_stock * config.safety_stock_multiplier, 1)
            mat.reorder_point = calculate_reorder_point(
                avg_hourly_demand=hourly_demand * mat.consumption_per_unit,
                lead_time_hours=iso_sim.settings.normal_delivery_time_hours,
                safety_stock=mat.safety_stock,
            )
            mat.pending_delivery_qty = 0.0
            mat.delivery_eta_hour = None
            mat.delivery_delayed = False

        # Run isolated hours with automatic ROP purchase order placement
        for _ in range(config.simulation_hours):
            for mat in iso_sim.materials:
                if (
                    mat.current_stock <= mat.reorder_point
                    and mat.pending_delivery_qty <= 0
                ):
                    order_qty = min(
                        iso_sim.settings.max_order_qty,
                        max(iso_sim.settings.min_order_qty, mat.reorder_point * 1.5),
                    )
                    iso_sim.create_purchase_order(
                        supplier_id=iso_sim.suppliers[0].supplier_id,
                        material_id=mat.material_id,
                        quantity=round(order_qty, 0),
                    )
            iso_sim.step_one_hour()

        summary = iso_sim.get_dashboard_summary()
        total_prod_cost = round(
            summary["total_material_cost"]
            + summary["total_operating_cost"]
            + summary["total_defect_cost"]
            + summary["total_qc_cost"],
            2,
        )
        inv_cost = round(
            summary["total_holding_cost"] + summary["total_shortage_cost"], 2
        )
        revenue = round(sum(r.revenue for r in iso_sim.production_records), 2)
        margin = round(revenue - total_prod_cost - inv_cost, 2)
        avg_oee = (
            round(
                sum(r.oee_score for r in iso_sim.production_records)
                / max(1, len(iso_sim.production_records)),
                1,
            )
            if iso_sim.production_records
            else 0.0
        )
        completed_orders = sum(1 for o in iso_sim.orders if o.is_completed)
        on_time_pct = round(
            (completed_orders / max(1, len(iso_sim.orders))) * 100.0, 1
        )

        return ScenarioResult(
            scenario_id=config.scenario_id,
            name=config.name,
            description=config.description,
            simulation_hours=config.simulation_hours,
            total_production=summary["actual_production"],
            good_products=summary["accepted_production"],
            defective_products=summary["defective_products"],
            total_production_cost=total_prod_cost,
            inventory_cost=inv_cost,
            downtime_hours=summary["total_downtime_hours"],
            on_time_delivery_pct=on_time_pct,
            oee_pct=avg_oee,
            revenue=revenue,
            contribution_margin=margin,
            config_summary=(
                f"Kapasite x{config.capacity_multiplier:.2f}, Tüketim x{config.consumption_multiplier:.2f}, "
                f"Tedarik {config.supplier_lead_time_hours} sa, Hata %{config.defect_rate * 100:.1f}, "
                f"Emniyet Stoğu x{config.safety_stock_multiplier:.2f}"
            ),
        )
