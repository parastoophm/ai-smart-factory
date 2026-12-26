"""SQLite persistence layer with safe schema migrations.

Stores factory configuration, stages, machines, materials, suppliers, purchase
orders, customer orders, production/quality/stock history, incidents, decisions,
and saved scenario analysis results.
"""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from app.data.initial_data import (
    create_initial_machines,
    create_initial_materials,
    create_initial_orders,
    create_initial_settings,
    create_initial_stages,
    create_initial_suppliers,
)
from app.data.models import (
    CustomerOrder,
    DecisionRecord,
    HourlyProductionRecord,
    Incident,
    Machine,
    Material,
    ProductionStage,
    PurchaseOrder,
    QualityRecord,
    ScenarioResult,
    SimulationSettings,
    StockMovement,
    Supplier,
)


DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "factory_sim.db"


class FactoryDatabase:
    """Manages SQLite schema creation, safe migrations, saving/loading, and reset."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a SQLite connection, commit/rollback transaction, and always close it."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _ensure_columns(
        conn: sqlite3.Connection, table: str, columns: List[Tuple[str, str]]
    ) -> None:
        """Add any missing columns to an existing SQLite table safely."""
        existing = {
            row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        for col_name, col_def in columns:
            if col_name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

    def initialize_schema(self) -> None:
        """Create database tables if needed and migrate older schemas safely."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    factory_name TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    current_hour INTEGER NOT NULL,
                    daily_target INTEGER NOT NULL,
                    shift_hours INTEGER NOT NULL,
                    speed_multiplier REAL NOT NULL,
                    base_defect_rate REAL NOT NULL,
                    inspection_level REAL NOT NULL,
                    defect_unit_cost REAL NOT NULL,
                    simulation_tick_ms INTEGER NOT NULL,
                    random_seed INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS extras (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stages (
                    stage_id TEXT PRIMARY KEY,
                    order_index INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    capacity_per_hour REAL NOT NULL,
                    processing_time_min REAL NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS machines (
                    machine_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    stage_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    capacity_per_hour REAL NOT NULL,
                    current_utilization REAL NOT NULL,
                    operating_hours REAL NOT NULL,
                    downtime_hours REAL NOT NULL,
                    maintenance_status TEXT NOT NULL,
                    scheduled_maintenance_hour INTEGER,
                    hourly_operating_cost REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS materials (
                    material_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    current_stock REAL NOT NULL,
                    min_stock REAL NOT NULL,
                    unit TEXT NOT NULL,
                    unit_cost REAL NOT NULL,
                    consumption_per_unit REAL NOT NULL,
                    pending_delivery_qty REAL NOT NULL,
                    delivery_eta_hour INTEGER,
                    delivery_delayed INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS suppliers (
                    supplier_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    reliability REAL NOT NULL,
                    normal_lead_time_hours INTEGER NOT NULL,
                    delay_duration_hours INTEGER NOT NULL,
                    unit_price_multiplier REAL NOT NULL,
                    total_orders INTEGER NOT NULL,
                    delivered_orders INTEGER NOT NULL,
                    on_time_deliveries INTEGER NOT NULL,
                    total_delivery_hours REAL NOT NULL,
                    total_spend REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS purchase_orders (
                    po_id TEXT PRIMARY KEY,
                    supplier_id TEXT NOT NULL,
                    supplier_name TEXT NOT NULL,
                    material_id TEXT NOT NULL,
                    material_name TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    received_quantity REAL NOT NULL,
                    unit_cost REAL NOT NULL,
                    total_cost REAL NOT NULL,
                    ordering_cost REAL NOT NULL,
                    order_hour INTEGER NOT NULL,
                    expected_hour INTEGER NOT NULL,
                    actual_delivery_hour INTEGER,
                    status TEXT NOT NULL,
                    inventory_updated INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY,
                    customer_name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    completed_quantity INTEGER NOT NULL,
                    is_urgent INTEGER NOT NULL,
                    due_hour INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    incident_type TEXT NOT NULL,
                    start_hour INTEGER NOT NULL,
                    affected_stage TEXT NOT NULL,
                    status TEXT NOT NULL,
                    resolution_hour INTEGER,
                    details TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS production_records (
                    hour INTEGER PRIMARY KEY,
                    planned_output INTEGER NOT NULL,
                    actual_output INTEGER NOT NULL,
                    accepted_output INTEGER NOT NULL,
                    defective_output INTEGER NOT NULL,
                    downtime_hours REAL NOT NULL,
                    machine_availability REAL NOT NULL,
                    material_cost REAL NOT NULL,
                    operating_cost REAL NOT NULL,
                    defect_cost REAL NOT NULL,
                    bottleneck_reason TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stock_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    hour INTEGER NOT NULL,
                    material_id TEXT NOT NULL,
                    material_name TEXT NOT NULL,
                    change_qty REAL NOT NULL,
                    movement_type TEXT NOT NULL,
                    note TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quality_records (
                    hour INTEGER PRIMARY KEY,
                    inspected_count INTEGER NOT NULL,
                    accepted_count INTEGER NOT NULL,
                    defective_count INTEGER NOT NULL,
                    defect_breakdown_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS decision_records (
                    decision_id TEXT PRIMARY KEY,
                    hour INTEGER NOT NULL,
                    decision_name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    before_metrics_json TEXT NOT NULL,
                    after_metrics_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scenario_results (
                    scenario_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    simulation_hours INTEGER NOT NULL,
                    total_production INTEGER NOT NULL,
                    good_products INTEGER NOT NULL,
                    defective_products INTEGER NOT NULL,
                    total_production_cost REAL NOT NULL,
                    inventory_cost REAL NOT NULL,
                    downtime_hours REAL NOT NULL,
                    on_time_delivery_pct REAL NOT NULL,
                    oee_pct REAL NOT NULL,
                    revenue REAL NOT NULL,
                    contribution_margin REAL NOT NULL,
                    config_summary TEXT NOT NULL
                );
                """
            )

            # Non-destructive migrations for databases created on earlier versions
            self._ensure_columns(
                conn,
                "settings",
                [
                    ("num_shifts", "INTEGER NOT NULL DEFAULT 1"),
                    ("working_days_per_week", "INTEGER NOT NULL DEFAULT 6"),
                    ("num_production_lines", "INTEGER NOT NULL DEFAULT 1"),
                    ("configured_hourly_capacity", "REAL NOT NULL DEFAULT 60.0"),
                    ("initial_production_qty", "INTEGER NOT NULL DEFAULT 0"),
                    ("storage_capacity", "REAL NOT NULL DEFAULT 15000.0"),
                    ("normal_delivery_time_hours", "INTEGER NOT NULL DEFAULT 2"),
                    ("supplier_delay_hours", "INTEGER NOT NULL DEFAULT 3"),
                    ("supplier_reliability", "REAL NOT NULL DEFAULT 0.92"),
                    ("ordering_cost", "REAL NOT NULL DEFAULT 500.0"),
                    ("min_order_qty", "REAL NOT NULL DEFAULT 50.0"),
                    ("max_order_qty", "REAL NOT NULL DEFAULT 2500.0"),
                    ("inspection_capacity_per_hour", "REAL NOT NULL DEFAULT 80.0"),
                    ("rework_rate", "REAL NOT NULL DEFAULT 0.60"),
                    ("scrap_rate", "REAL NOT NULL DEFAULT 0.40"),
                    ("rework_unit_cost", "REAL NOT NULL DEFAULT 95.0"),
                    ("qc_hourly_cost", "REAL NOT NULL DEFAULT 250.0"),
                    ("unit_selling_price", "REAL NOT NULL DEFAULT 1450.0"),
                ],
            )
            self._ensure_columns(
                conn,
                "machines",
                [
                    ("processing_time_min", "REAL NOT NULL DEFAULT 1.0"),
                    ("operating_speed", "REAL NOT NULL DEFAULT 1.0"),
                    ("failure_probability", "REAL NOT NULL DEFAULT 0.0"),
                    ("avg_repair_hours", "INTEGER NOT NULL DEFAULT 2"),
                    ("maintenance_duration_hours", "INTEGER NOT NULL DEFAULT 1"),
                    ("maintenance_interval_hours", "INTEGER NOT NULL DEFAULT 0"),
                    ("repair_remaining_hours", "INTEGER NOT NULL DEFAULT 0"),
                    ("maintenance_remaining_hours", "INTEGER NOT NULL DEFAULT 0"),
                    ("breakdown_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("maintenance_cost_total", "REAL NOT NULL DEFAULT 0.0"),
                ],
            )
            self._ensure_columns(
                conn,
                "materials",
                [
                    ("safety_stock", "REAL NOT NULL DEFAULT 100.0"),
                    ("reorder_point", "REAL NOT NULL DEFAULT 220.0"),
                    ("max_stock", "REAL NOT NULL DEFAULT 2000.0"),
                    ("holding_cost_per_unit_hour", "REAL NOT NULL DEFAULT 0.15"),
                    ("shortage_cost_per_unit", "REAL NOT NULL DEFAULT 120.0"),
                ],
            )
            self._ensure_columns(
                conn,
                "production_records",
                [
                    ("theoretical_capacity", "REAL NOT NULL DEFAULT 60.0"),
                    ("available_capacity", "REAL NOT NULL DEFAULT 60.0"),
                    ("oee_availability", "REAL NOT NULL DEFAULT 100.0"),
                    ("oee_performance", "REAL NOT NULL DEFAULT 100.0"),
                    ("oee_quality", "REAL NOT NULL DEFAULT 100.0"),
                    ("oee_score", "REAL NOT NULL DEFAULT 100.0"),
                    ("rework_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("scrap_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("holding_cost", "REAL NOT NULL DEFAULT 0.0"),
                    ("shortage_cost", "REAL NOT NULL DEFAULT 0.0"),
                    ("maintenance_cost", "REAL NOT NULL DEFAULT 0.0"),
                    ("revenue", "REAL NOT NULL DEFAULT 0.0"),
                    ("bottleneck_stage", "TEXT NOT NULL DEFAULT 'Mekanik Montaj'"),
                    ("bottleneck_machine", "TEXT NOT NULL DEFAULT 'MAK-02'"),
                ],
            )
            self._ensure_columns(
                conn,
                "quality_records",
                [
                    ("rework_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("scrap_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("rework_cost", "REAL NOT NULL DEFAULT 0.0"),
                    ("scrap_cost", "REAL NOT NULL DEFAULT 0.0"),
                    ("qc_cost", "REAL NOT NULL DEFAULT 0.0"),
                ],
            )

    def has_saved_state(self) -> bool:
        """Return True if a factory state has already been saved."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM settings").fetchone()
            return bool(row and row["cnt"] > 0)

    def save_extras(self, extras: Dict[str, Any]) -> None:
        """Save extra state (workers, shipments, factory flags) as one JSON document."""
        import json

        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO extras (key, value) VALUES ('state', ?)",
                (json.dumps(extras, ensure_ascii=False),),
            )

    def load_extras(self) -> Optional[Dict[str, Any]]:
        """Return the saved extra state, or None if none exists (old database or fresh start)."""
        import json

        with self._connect() as conn:
            row = conn.execute("SELECT value FROM extras WHERE key = 'state'").fetchone()
        return json.loads(row["value"]) if row else None

    def clear_extras(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM extras")

    def reset_to_initial_state(self) -> Dict[str, Any]:
        """Clear all tables and populate the factory with initial default data."""
        self.clear_extras()
        self.save_full_state(
            settings=create_initial_settings(),
            stages=create_initial_stages(),
            machines=create_initial_machines(),
            materials=create_initial_materials(),
            suppliers=create_initial_suppliers(),
            purchase_orders=[],
            orders=create_initial_orders(),
            incidents=[],
            production_records=[],
            stock_movements=[],
            quality_records=[],
            decision_records=[],
            scenario_results=[],
        )
        return self.load_full_state()

    def save_full_state(
        self,
        settings: SimulationSettings,
        stages: List[ProductionStage],
        machines: List[Machine],
        materials: List[Material],
        orders: List[CustomerOrder],
        incidents: List[Incident],
        production_records: List[HourlyProductionRecord],
        stock_movements: List[StockMovement],
        quality_records: List[QualityRecord],
        decision_records: List[DecisionRecord],
        suppliers: Optional[List[Supplier]] = None,
        purchase_orders: Optional[List[PurchaseOrder]] = None,
        scenario_results: Optional[List[ScenarioResult]] = None,
    ) -> None:
        """Persist the complete simulation state in a single atomic transaction."""
        suppliers_list = suppliers if suppliers is not None else create_initial_suppliers()
        po_list = purchase_orders if purchase_orders is not None else []
        scen_list = scenario_results if scenario_results is not None else []

        with self._connect() as conn:
            for table in (
                "settings",
                "stages",
                "machines",
                "materials",
                "suppliers",
                "purchase_orders",
                "orders",
                "incidents",
                "production_records",
                "stock_movements",
                "quality_records",
                "decision_records",
                "scenario_results",
            ):
                conn.execute(f"DELETE FROM {table}")

            conn.execute(
                """
                INSERT INTO settings (
                    id, factory_name, product_name, current_hour, daily_target,
                    shift_hours, num_shifts, working_days_per_week, num_production_lines,
                    configured_hourly_capacity, initial_production_qty, storage_capacity,
                    speed_multiplier, normal_delivery_time_hours, supplier_delay_hours,
                    supplier_reliability, ordering_cost, min_order_qty, max_order_qty,
                    base_defect_rate, inspection_level, inspection_capacity_per_hour,
                    rework_rate, scrap_rate, defect_unit_cost, rework_unit_cost,
                    qc_hourly_cost, unit_selling_price, simulation_tick_ms, random_seed
                ) VALUES (
                    1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    settings.factory_name,
                    settings.product_name,
                    settings.current_hour,
                    settings.daily_target,
                    settings.shift_hours,
                    settings.num_shifts,
                    settings.working_days_per_week,
                    settings.num_production_lines,
                    settings.configured_hourly_capacity,
                    settings.initial_production_qty,
                    settings.storage_capacity,
                    settings.speed_multiplier,
                    settings.normal_delivery_time_hours,
                    settings.supplier_delay_hours,
                    settings.supplier_reliability,
                    settings.ordering_cost,
                    settings.min_order_qty,
                    settings.max_order_qty,
                    settings.base_defect_rate,
                    settings.inspection_level,
                    settings.inspection_capacity_per_hour,
                    settings.rework_rate,
                    settings.scrap_rate,
                    settings.defect_unit_cost,
                    settings.rework_unit_cost,
                    settings.qc_hourly_cost,
                    settings.unit_selling_price,
                    settings.simulation_tick_ms,
                    settings.random_seed,
                ),
            )

            conn.executemany(
                """
                INSERT INTO stages (
                    stage_id, order_index, name, capacity_per_hour,
                    processing_time_min, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        s.stage_id,
                        s.order_index,
                        s.name,
                        s.capacity_per_hour,
                        s.processing_time_min,
                        s.status,
                    )
                    for s in stages
                ],
            )

            conn.executemany(
                """
                INSERT INTO machines (
                    machine_id, name, stage_id, status, capacity_per_hour,
                    current_utilization, operating_hours, downtime_hours,
                    maintenance_status, scheduled_maintenance_hour, hourly_operating_cost,
                    processing_time_min, operating_speed, failure_probability,
                    avg_repair_hours, maintenance_duration_hours, maintenance_interval_hours,
                    repair_remaining_hours, maintenance_remaining_hours,
                    breakdown_count, maintenance_cost_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        m.machine_id,
                        m.name,
                        m.stage_id,
                        m.status,
                        m.capacity_per_hour,
                        m.current_utilization,
                        m.operating_hours,
                        m.downtime_hours,
                        m.maintenance_status,
                        m.scheduled_maintenance_hour,
                        m.hourly_operating_cost,
                        m.processing_time_min,
                        m.operating_speed,
                        m.failure_probability,
                        m.avg_repair_hours,
                        m.maintenance_duration_hours,
                        m.maintenance_interval_hours,
                        m.repair_remaining_hours,
                        m.maintenance_remaining_hours,
                        m.breakdown_count,
                        m.maintenance_cost_total,
                    )
                    for m in machines
                ],
            )

            conn.executemany(
                """
                INSERT INTO materials (
                    material_id, name, current_stock, min_stock, unit,
                    unit_cost, consumption_per_unit, pending_delivery_qty,
                    delivery_eta_hour, delivery_delayed, safety_stock,
                    reorder_point, max_stock, holding_cost_per_unit_hour,
                    shortage_cost_per_unit
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        mat.material_id,
                        mat.name,
                        mat.current_stock,
                        mat.min_stock,
                        mat.unit,
                        mat.unit_cost,
                        mat.consumption_per_unit,
                        mat.pending_delivery_qty,
                        mat.delivery_eta_hour,
                        int(mat.delivery_delayed),
                        mat.safety_stock,
                        mat.reorder_point,
                        mat.max_stock,
                        mat.holding_cost_per_unit_hour,
                        mat.shortage_cost_per_unit,
                    )
                    for mat in materials
                ],
            )

            conn.executemany(
                """
                INSERT INTO suppliers (
                    supplier_id, name, reliability, normal_lead_time_hours,
                    delay_duration_hours, unit_price_multiplier, total_orders,
                    delivered_orders, on_time_deliveries, total_delivery_hours, total_spend
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        sup.supplier_id,
                        sup.name,
                        sup.reliability,
                        sup.normal_lead_time_hours,
                        sup.delay_duration_hours,
                        sup.unit_price_multiplier,
                        sup.total_orders,
                        sup.delivered_orders,
                        sup.on_time_deliveries,
                        sup.total_delivery_hours,
                        sup.total_spend,
                    )
                    for sup in suppliers_list
                ],
            )

            conn.executemany(
                """
                INSERT INTO purchase_orders (
                    po_id, supplier_id, supplier_name, material_id, material_name,
                    quantity, received_quantity, unit_cost, total_cost, ordering_cost,
                    order_hour, expected_hour, actual_delivery_hour, status, inventory_updated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        po.po_id,
                        po.supplier_id,
                        po.supplier_name,
                        po.material_id,
                        po.material_name,
                        po.quantity,
                        po.received_quantity,
                        po.unit_cost,
                        po.total_cost,
                        po.ordering_cost,
                        po.order_hour,
                        po.expected_hour,
                        po.actual_delivery_hour,
                        po.status,
                        int(po.inventory_updated),
                    )
                    for po in po_list
                ],
            )

            conn.executemany(
                """
                INSERT INTO orders (
                    order_id, customer_name, quantity, completed_quantity,
                    is_urgent, due_hour
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        o.order_id,
                        o.customer_name,
                        o.quantity,
                        o.completed_quantity,
                        int(o.is_urgent),
                        o.due_hour,
                    )
                    for o in orders
                ],
            )

            conn.executemany(
                """
                INSERT INTO incidents (
                    incident_id, title, incident_type, start_hour,
                    affected_stage, status, resolution_hour, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        inc.incident_id,
                        inc.title,
                        inc.incident_type,
                        inc.start_hour,
                        inc.affected_stage,
                        inc.status,
                        inc.resolution_hour,
                        inc.details,
                    )
                    for inc in incidents
                ],
            )

            conn.executemany(
                """
                INSERT INTO production_records (
                    hour, planned_output, actual_output, accepted_output,
                    defective_output, downtime_hours, machine_availability,
                    material_cost, operating_cost, defect_cost, bottleneck_reason,
                    theoretical_capacity, available_capacity, oee_availability,
                    oee_performance, oee_quality, oee_score, rework_count,
                    scrap_count, holding_cost, shortage_cost, maintenance_cost,
                    revenue, bottleneck_stage, bottleneck_machine
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.hour,
                        r.planned_output,
                        r.actual_output,
                        r.accepted_output,
                        r.defective_output,
                        r.downtime_hours,
                        r.machine_availability,
                        r.material_cost,
                        r.operating_cost,
                        r.defect_cost,
                        r.bottleneck_reason,
                        r.theoretical_capacity,
                        r.available_capacity,
                        r.oee_availability,
                        r.oee_performance,
                        r.oee_quality,
                        r.oee_score,
                        r.rework_count,
                        r.scrap_count,
                        r.holding_cost,
                        r.shortage_cost,
                        r.maintenance_cost,
                        r.revenue,
                        r.bottleneck_stage,
                        r.bottleneck_machine,
                    )
                    for r in production_records
                ],
            )

            conn.executemany(
                """
                INSERT INTO stock_movements (
                    hour, material_id, material_name, change_qty, movement_type, note
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        sm.hour,
                        sm.material_id,
                        sm.material_name,
                        sm.change_qty,
                        sm.movement_type,
                        sm.note,
                    )
                    for sm in stock_movements
                ],
            )

            conn.executemany(
                """
                INSERT INTO quality_records (
                    hour, inspected_count, accepted_count, defective_count,
                    defect_breakdown_json, rework_count, scrap_count,
                    rework_cost, scrap_cost, qc_cost
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        qr.hour,
                        qr.inspected_count,
                        qr.accepted_count,
                        qr.defective_count,
                        json.dumps(qr.defect_breakdown, ensure_ascii=False),
                        qr.rework_count,
                        qr.scrap_count,
                        qr.rework_cost,
                        qr.scrap_cost,
                        qr.qc_cost,
                    )
                    for qr in quality_records
                ],
            )

            conn.executemany(
                """
                INSERT INTO decision_records (
                    decision_id, hour, decision_name, description,
                    before_metrics_json, after_metrics_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        dr.decision_id,
                        dr.hour,
                        dr.decision_name,
                        dr.description,
                        json.dumps(dr.before_metrics, ensure_ascii=False),
                        json.dumps(dr.after_metrics, ensure_ascii=False),
                    )
                    for dr in decision_records
                ],
            )

            conn.executemany(
                """
                INSERT INTO scenario_results (
                    scenario_id, name, description, simulation_hours,
                    total_production, good_products, defective_products,
                    total_production_cost, inventory_cost, downtime_hours,
                    on_time_delivery_pct, oee_pct, revenue, contribution_margin,
                    config_summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        sr.scenario_id,
                        sr.name,
                        sr.description,
                        sr.simulation_hours,
                        sr.total_production,
                        sr.good_products,
                        sr.defective_products,
                        sr.total_production_cost,
                        sr.inventory_cost,
                        sr.downtime_hours,
                        sr.on_time_delivery_pct,
                        sr.oee_pct,
                        sr.revenue,
                        sr.contribution_margin,
                        sr.config_summary,
                    )
                    for sr in scen_list
                ],
            )

    def load_full_state(self) -> Dict[str, Any]:
        """Load the full simulation state; initialize defaults if empty."""
        if not self.has_saved_state():
            return self.reset_to_initial_state()

        with self._connect() as conn:
            s_row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
            settings = SimulationSettings(
                factory_name=s_row["factory_name"],
                product_name=s_row["product_name"],
                current_hour=s_row["current_hour"],
                daily_target=s_row["daily_target"],
                shift_hours=s_row["shift_hours"],
                num_shifts=s_row["num_shifts"],
                working_days_per_week=s_row["working_days_per_week"],
                num_production_lines=s_row["num_production_lines"],
                configured_hourly_capacity=s_row["configured_hourly_capacity"],
                initial_production_qty=s_row["initial_production_qty"],
                storage_capacity=s_row["storage_capacity"],
                speed_multiplier=s_row["speed_multiplier"],
                normal_delivery_time_hours=s_row["normal_delivery_time_hours"],
                supplier_delay_hours=s_row["supplier_delay_hours"],
                supplier_reliability=s_row["supplier_reliability"],
                ordering_cost=s_row["ordering_cost"],
                min_order_qty=s_row["min_order_qty"],
                max_order_qty=s_row["max_order_qty"],
                base_defect_rate=s_row["base_defect_rate"],
                inspection_level=s_row["inspection_level"],
                inspection_capacity_per_hour=s_row["inspection_capacity_per_hour"],
                rework_rate=s_row["rework_rate"],
                scrap_rate=s_row["scrap_rate"],
                defect_unit_cost=s_row["defect_unit_cost"],
                rework_unit_cost=s_row["rework_unit_cost"],
                qc_hourly_cost=s_row["qc_hourly_cost"],
                unit_selling_price=s_row["unit_selling_price"],
                simulation_tick_ms=s_row["simulation_tick_ms"],
                random_seed=s_row["random_seed"],
            )

            stages = [
                ProductionStage(
                    stage_id=r["stage_id"],
                    order_index=r["order_index"],
                    name=r["name"],
                    capacity_per_hour=r["capacity_per_hour"],
                    processing_time_min=r["processing_time_min"],
                    status=r["status"],
                )
                for r in conn.execute("SELECT * FROM stages ORDER BY order_index")
            ]

            machines = [
                Machine(
                    machine_id=r["machine_id"],
                    name=r["name"],
                    stage_id=r["stage_id"],
                    status=r["status"],
                    capacity_per_hour=r["capacity_per_hour"],
                    current_utilization=r["current_utilization"],
                    operating_hours=r["operating_hours"],
                    downtime_hours=r["downtime_hours"],
                    maintenance_status=r["maintenance_status"],
                    scheduled_maintenance_hour=r["scheduled_maintenance_hour"],
                    hourly_operating_cost=r["hourly_operating_cost"],
                    processing_time_min=r["processing_time_min"],
                    operating_speed=r["operating_speed"],
                    failure_probability=r["failure_probability"],
                    avg_repair_hours=r["avg_repair_hours"],
                    maintenance_duration_hours=r["maintenance_duration_hours"],
                    maintenance_interval_hours=r["maintenance_interval_hours"],
                    repair_remaining_hours=r["repair_remaining_hours"],
                    maintenance_remaining_hours=r["maintenance_remaining_hours"],
                    breakdown_count=r["breakdown_count"],
                    maintenance_cost_total=r["maintenance_cost_total"],
                )
                for r in conn.execute("SELECT * FROM machines ORDER BY machine_id")
            ]

            materials = [
                Material(
                    material_id=r["material_id"],
                    name=r["name"],
                    current_stock=r["current_stock"],
                    min_stock=r["min_stock"],
                    unit=r["unit"],
                    unit_cost=r["unit_cost"],
                    consumption_per_unit=r["consumption_per_unit"],
                    pending_delivery_qty=r["pending_delivery_qty"],
                    delivery_eta_hour=r["delivery_eta_hour"],
                    delivery_delayed=bool(r["delivery_delayed"]),
                    safety_stock=r["safety_stock"],
                    reorder_point=r["reorder_point"],
                    max_stock=r["max_stock"],
                    holding_cost_per_unit_hour=r["holding_cost_per_unit_hour"],
                    shortage_cost_per_unit=r["shortage_cost_per_unit"],
                )
                for r in conn.execute("SELECT * FROM materials ORDER BY material_id")
            ]

            sup_rows = conn.execute("SELECT * FROM suppliers ORDER BY supplier_id").fetchall()
            suppliers = (
                [
                    Supplier(
                        supplier_id=r["supplier_id"],
                        name=r["name"],
                        reliability=r["reliability"],
                        normal_lead_time_hours=r["normal_lead_time_hours"],
                        delay_duration_hours=r["delay_duration_hours"],
                        unit_price_multiplier=r["unit_price_multiplier"],
                        total_orders=r["total_orders"],
                        delivered_orders=r["delivered_orders"],
                        on_time_deliveries=r["on_time_deliveries"],
                        total_delivery_hours=r["total_delivery_hours"],
                        total_spend=r["total_spend"],
                    )
                    for r in sup_rows
                ]
                if sup_rows
                else create_initial_suppliers()
            )

            purchase_orders = [
                PurchaseOrder(
                    po_id=r["po_id"],
                    supplier_id=r["supplier_id"],
                    supplier_name=r["supplier_name"],
                    material_id=r["material_id"],
                    material_name=r["material_name"],
                    quantity=r["quantity"],
                    received_quantity=r["received_quantity"],
                    unit_cost=r["unit_cost"],
                    total_cost=r["total_cost"],
                    ordering_cost=r["ordering_cost"],
                    order_hour=r["order_hour"],
                    expected_hour=r["expected_hour"],
                    actual_delivery_hour=r["actual_delivery_hour"],
                    status=r["status"],
                    inventory_updated=bool(r["inventory_updated"]),
                )
                for r in conn.execute("SELECT * FROM purchase_orders ORDER BY order_hour, po_id")
            ]

            orders = [
                CustomerOrder(
                    order_id=r["order_id"],
                    customer_name=r["customer_name"],
                    quantity=r["quantity"],
                    completed_quantity=r["completed_quantity"],
                    is_urgent=bool(r["is_urgent"]),
                    due_hour=r["due_hour"],
                )
                for r in conn.execute("SELECT * FROM orders ORDER BY order_id")
            ]

            incidents = [
                Incident(
                    incident_id=r["incident_id"],
                    title=r["title"],
                    incident_type=r["incident_type"],
                    start_hour=r["start_hour"],
                    affected_stage=r["affected_stage"],
                    status=r["status"],
                    resolution_hour=r["resolution_hour"],
                    details=r["details"],
                )
                for r in conn.execute("SELECT * FROM incidents ORDER BY start_hour")
            ]

            production_records = [
                HourlyProductionRecord(
                    hour=r["hour"],
                    planned_output=r["planned_output"],
                    actual_output=r["actual_output"],
                    accepted_output=r["accepted_output"],
                    defective_output=r["defective_output"],
                    downtime_hours=r["downtime_hours"],
                    machine_availability=r["machine_availability"],
                    material_cost=r["material_cost"],
                    operating_cost=r["operating_cost"],
                    defect_cost=r["defect_cost"],
                    bottleneck_reason=r["bottleneck_reason"],
                    theoretical_capacity=r["theoretical_capacity"],
                    available_capacity=r["available_capacity"],
                    oee_availability=r["oee_availability"],
                    oee_performance=r["oee_performance"],
                    oee_quality=r["oee_quality"],
                    oee_score=r["oee_score"],
                    rework_count=r["rework_count"],
                    scrap_count=r["scrap_count"],
                    holding_cost=r["holding_cost"],
                    shortage_cost=r["shortage_cost"],
                    maintenance_cost=r["maintenance_cost"],
                    revenue=r["revenue"],
                    bottleneck_stage=r["bottleneck_stage"],
                    bottleneck_machine=r["bottleneck_machine"],
                )
                for r in conn.execute("SELECT * FROM production_records ORDER BY hour")
            ]

            stock_movements = [
                StockMovement(
                    hour=r["hour"],
                    material_id=r["material_id"],
                    material_name=r["material_name"],
                    change_qty=r["change_qty"],
                    movement_type=r["movement_type"],
                    note=r["note"],
                )
                for r in conn.execute("SELECT * FROM stock_movements ORDER BY id")
            ]

            quality_records = [
                QualityRecord(
                    hour=r["hour"],
                    inspected_count=r["inspected_count"],
                    accepted_count=r["accepted_count"],
                    defective_count=r["defective_count"],
                    defect_breakdown=json.loads(r["defect_breakdown_json"]),
                    rework_count=r["rework_count"],
                    scrap_count=r["scrap_count"],
                    rework_cost=r["rework_cost"],
                    scrap_cost=r["scrap_cost"],
                    qc_cost=r["qc_cost"],
                )
                for r in conn.execute("SELECT * FROM quality_records ORDER BY hour")
            ]

            decision_records = [
                DecisionRecord(
                    decision_id=r["decision_id"],
                    hour=r["hour"],
                    decision_name=r["decision_name"],
                    description=r["description"],
                    before_metrics=json.loads(r["before_metrics_json"]),
                    after_metrics=json.loads(r["after_metrics_json"]),
                )
                for r in conn.execute("SELECT * FROM decision_records ORDER BY hour, decision_id")
            ]

            scenario_results = [
                ScenarioResult(
                    scenario_id=r["scenario_id"],
                    name=r["name"],
                    description=r["description"],
                    simulation_hours=r["simulation_hours"],
                    total_production=r["total_production"],
                    good_products=r["good_products"],
                    defective_products=r["defective_products"],
                    total_production_cost=r["total_production_cost"],
                    inventory_cost=r["inventory_cost"],
                    downtime_hours=r["downtime_hours"],
                    on_time_delivery_pct=r["on_time_delivery_pct"],
                    oee_pct=r["oee_pct"],
                    revenue=r["revenue"],
                    contribution_margin=r["contribution_margin"],
                    config_summary=r["config_summary"],
                )
                for r in conn.execute("SELECT * FROM scenario_results ORDER BY scenario_id")
            ]

        return {
            "settings": settings,
            "stages": stages,
            "machines": machines,
            "materials": materials,
            "suppliers": suppliers,
            "purchase_orders": purchase_orders,
            "orders": orders,
            "incidents": incidents,
            "production_records": production_records,
            "stock_movements": stock_movements,
            "quality_records": quality_records,
            "decision_records": decision_records,
            "scenario_results": scenario_results,
        }
