"""SQLite persistence layer for the AI Smart Factory Simulator.

Stores factory configuration, machines, inventory, orders, production history,
quality logs, stock movements, incidents, and management decision comparisons.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.data.initial_data import (
    create_initial_machines,
    create_initial_materials,
    create_initial_orders,
    create_initial_settings,
    create_initial_stages,
)
from app.data.models import (
    CustomerOrder,
    DecisionRecord,
    HourlyProductionRecord,
    Incident,
    Machine,
    Material,
    ProductionStage,
    QualityRecord,
    SimulationSettings,
    StockMovement,
)


DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "factory_sim.db"


class FactoryDatabase:
    """Manages SQLite schema creation, state saving/loading, and reset operations."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_schema()

    def _connect(self) -> sqlite3.Connection:
        """Open a SQLite connection with row dictionary access."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize_schema(self) -> None:
        """Create database tables if they do not already exist."""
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
                """
            )

    def has_saved_state(self) -> bool:
        """Return True if a factory state has already been saved."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM settings").fetchone()
            return bool(row and row["cnt"] > 0)

    def reset_to_initial_state(self) -> Dict[str, Any]:
        """Clear all tables and populate the factory with initial default data."""
        settings = create_initial_settings()
        stages = create_initial_stages()
        machines = create_initial_machines()
        materials = create_initial_materials()
        orders = create_initial_orders()

        self.save_full_state(
            settings=settings,
            stages=stages,
            machines=machines,
            materials=materials,
            orders=orders,
            incidents=[],
            production_records=[],
            stock_movements=[],
            quality_records=[],
            decision_records=[],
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
    ) -> None:
        """Persist the complete simulation state in a single atomic transaction."""
        with self._connect() as conn:
            for table in (
                "settings",
                "stages",
                "machines",
                "materials",
                "orders",
                "incidents",
                "production_records",
                "stock_movements",
                "quality_records",
                "decision_records",
            ):
                conn.execute(f"DELETE FROM {table}")

            conn.execute(
                """
                INSERT INTO settings (
                    id, factory_name, product_name, current_hour, daily_target,
                    shift_hours, speed_multiplier, base_defect_rate,
                    inspection_level, defect_unit_cost, simulation_tick_ms, random_seed
                ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    settings.factory_name,
                    settings.product_name,
                    settings.current_hour,
                    settings.daily_target,
                    settings.shift_hours,
                    settings.speed_multiplier,
                    settings.base_defect_rate,
                    settings.inspection_level,
                    settings.defect_unit_cost,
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
                    maintenance_status, scheduled_maintenance_hour, hourly_operating_cost
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    )
                    for m in machines
                ],
            )

            conn.executemany(
                """
                INSERT INTO materials (
                    material_id, name, current_stock, min_stock, unit,
                    unit_cost, consumption_per_unit, pending_delivery_qty,
                    delivery_eta_hour, delivery_delayed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    )
                    for mat in materials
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
                    material_cost, operating_cost, defect_cost, bottleneck_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    defect_breakdown_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        qr.hour,
                        qr.inspected_count,
                        qr.accepted_count,
                        qr.defective_count,
                        json.dumps(qr.defect_breakdown, ensure_ascii=False),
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
                speed_multiplier=s_row["speed_multiplier"],
                base_defect_rate=s_row["base_defect_rate"],
                inspection_level=s_row["inspection_level"],
                defect_unit_cost=s_row["defect_unit_cost"],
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
                )
                for r in conn.execute("SELECT * FROM materials ORDER BY material_id")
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

        return {
            "settings": settings,
            "stages": stages,
            "machines": machines,
            "materials": materials,
            "orders": orders,
            "incidents": incidents,
            "production_records": production_records,
            "stock_movements": stock_movements,
            "quality_records": quality_records,
            "decision_records": decision_records,
        }
