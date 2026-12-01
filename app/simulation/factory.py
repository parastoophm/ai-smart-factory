"""Main factory simulator coordinator.

Manages simulation lifecycle (start, pause, resume, reset, step_one_hour,
speed control), aggregates factory KPIs, and coordinates persistence.
"""

from typing import Any, Dict, List, Optional

from app.data.database import FactoryDatabase
from app.data.models import (
    INCIDENT_ACTIVE,
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_RUNNING,
    STOCK_STATUS_CRITICAL,
    STOCK_STATUS_OK,
    STOCK_STATUS_OUT,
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
from app.simulation.decisions import DecisionManager
from app.simulation.incidents import (
    INCIDENT_TYPE_HIGH_DEFECT,
    INCIDENT_TYPE_MACHINE_FAILURE,
    INCIDENT_TYPE_MATERIAL_SHORTAGE,
    INCIDENT_TYPE_SUPPLIER_DELAY,
    IncidentManager,
)
from app.simulation.inventory import InventoryManager
from app.simulation.machines import MachineManager
from app.simulation.production import calculate_stage_capacities, run_production_hour
from app.simulation.quality import QualityManager, compute_effective_defect_rate


class FactorySimulator:
    """Stateful factory simulation controller independent of the UI layer."""

    def __init__(self, database: Optional[FactoryDatabase] = None) -> None:
        self.db = database or FactoryDatabase()
        self.is_running: bool = False
        self.is_paused: bool = False
        self.prioritize_urgent_orders: bool = True

        self.settings: SimulationSettings
        self.stages: List[ProductionStage]
        self.machines: List[Machine]
        self.materials: List[Material]
        self.orders: List[CustomerOrder]
        self.incidents: List[Incident]
        self.production_records: List[HourlyProductionRecord]
        self.stock_movements: List[StockMovement]
        self.quality_records: List[QualityRecord]
        self.decision_records: List[DecisionRecord]

        self._load_state(self.db.load_full_state())

    def _load_state(self, state: Dict[str, Any]) -> None:
        """Unpack state dictionary into instance attributes."""
        self.settings = state["settings"]
        self.stages = state["stages"]
        self.machines = state["machines"]
        self.materials = state["materials"]
        self.orders = state["orders"]
        self.incidents = state["incidents"]
        self.production_records = state["production_records"]
        self.stock_movements = state["stock_movements"]
        self.quality_records = state["quality_records"]
        self.decision_records = state["decision_records"]
        self.machine_manager = MachineManager(self.machines)
        self.inventory_manager = InventoryManager(self.materials, self.stock_movements)
        self.quality_manager = QualityManager(self.settings, self.quality_records)
        self.incident_manager = IncidentManager(self.incidents)
        self.decision_manager = DecisionManager(self)
        self._sync_stage_statuses()

    def _sync_stage_statuses(self) -> None:
        """Keep each production stage's status aligned with its machines."""
        stage_caps, _ = calculate_stage_capacities(self.stages, self.machines)
        for stage in self.stages:
            stage.status = (
                MACHINE_STATUS_RUNNING
                if stage_caps.get(stage.stage_id, 0.0) > 0
                else MACHINE_STATUS_FAILED
            )

    def save(self) -> None:
        """Persist current simulation state to SQLite."""
        self.db.save_full_state(
            settings=self.settings,
            stages=self.stages,
            machines=self.machines,
            materials=self.materials,
            orders=self.orders,
            incidents=self.incidents,
            production_records=self.production_records,
            stock_movements=self.stock_movements,
            quality_records=self.quality_records,
            decision_records=self.decision_records,
        )

    def start(self) -> None:
        """Start automatic simulation playback."""
        self.is_running = True
        self.is_paused = False

    def pause(self) -> None:
        """Pause automatic simulation playback."""
        if self.is_running:
            self.is_paused = True

    def resume(self) -> None:
        """Resume paused simulation playback."""
        if self.is_running:
            self.is_paused = False

    def stop(self) -> None:
        """Stop automatic simulation playback."""
        self.is_running = False
        self.is_paused = False

    def reset(self) -> None:
        """Reset the entire factory to initial baseline values."""
        self.stop()
        self.prioritize_urgent_orders = True
        self._load_state(self.db.reset_to_initial_state())

    def set_simulation_tick_ms(self, tick_ms: int) -> None:
        """Set UI timer interval in milliseconds (clamped between 250ms and 5000ms)."""
        self.settings.simulation_tick_ms = max(250, min(5000, int(tick_ms)))
        self.save()

    def set_speed_multiplier(self, multiplier: float) -> None:
        """Adjust production speed factor (e.g., 0.5 to 1.25)."""
        self.settings.speed_multiplier = round(max(0.25, min(1.25, float(multiplier))), 2)
        self.save()

    def step_one_hour(self) -> HourlyProductionRecord:
        """Advance the factory simulation by exactly one operational hour."""
        next_hour = self.settings.current_hour + 1
        self.machine_manager.apply_pre_step_maintenance(next_hour)
        arrivals = self.inventory_manager.process_arriving_deliveries(next_hour)
        if arrivals and not any(m.delivery_delayed for m in self.materials):
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_SUPPLIER_DELAY, next_hour
            )

        prod_rec, qual_rec, new_movements = run_production_hour(
            settings=self.settings,
            stages=self.stages,
            machines=self.machines,
            materials=self.materials,
            orders=self.orders,
            prioritize_urgent=self.prioritize_urgent_orders,
        )
        self.machine_manager.complete_post_step_maintenance(self.settings.current_hour)
        self._sync_stage_statuses()

        self.production_records.append(prod_rec)
        self.quality_records.append(qual_rec)
        self.stock_movements.extend(new_movements)
        self.save()
        return prod_rec

    # --- Machine Monitoring & Control API ---

    def get_all_machine_details(self) -> List[Dict[str, Any]]:
        """Return structured details for all machines including stage names."""
        return self.machine_manager.list_machine_details(self.stages)

    def get_machine_details(self, machine_id: str) -> Dict[str, Any]:
        """Return structured details for one machine."""
        return self.machine_manager.get_machine_details(machine_id, self.stages)

    def start_machine(self, machine_id: str) -> Machine:
        """Start an idle machine and persist updated factory state."""
        machine = self.machine_manager.start_machine(machine_id)
        self._sync_stage_statuses()
        self.save()
        return machine

    def stop_machine(self, machine_id: str) -> Machine:
        """Put a machine into standby ('Beklemede') and persist state."""
        machine = self.machine_manager.stop_machine(machine_id)
        self._sync_stage_statuses()
        self.save()
        return machine

    def fail_machine(self, machine_id: str) -> Machine:
        """Create a machine failure and update stage & persistence."""
        machine = self.machine_manager.trigger_failure(machine_id)
        self._sync_stage_statuses()
        self.save()
        return machine

    def repair_machine(self, machine_id: str) -> Machine:
        """Repair a failed machine and restore its operational capacity."""
        machine = self.machine_manager.repair_machine(machine_id)
        self._sync_stage_statuses()
        stage_name = self._get_stage_name(machine.stage_id)
        stage_still_failed = any(
            m.stage_id == machine.stage_id and m.status == MACHINE_STATUS_FAILED
            for m in self.machines
        )
        if not stage_still_failed:
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_MACHINE_FAILURE,
                self.settings.current_hour,
                affected_stage=stage_name,
            )
        self.save()
        return machine

    def _get_stage_name(self, stage_id: str) -> str:
        """Return Turkish stage name for a stage ID."""
        for stage in self.stages:
            if stage.stage_id == stage_id:
                return stage.name
        return stage_id

    def schedule_machine_maintenance(
        self, machine_id: str, target_hour: Optional[int] = None
    ) -> Machine:
        """Schedule preventive maintenance immediately or for a future hour."""
        machine = self.machine_manager.schedule_maintenance(
            machine_id=machine_id,
            target_hour=target_hour,
            current_hour=self.settings.current_hour,
        )
        self._sync_stage_statuses()
        self.save()
        return machine

    # --- Inventory Management API ---

    def get_inventory_summary(self) -> List[Dict[str, Any]]:
        """Return all raw materials with current status and delivery details."""
        return self.inventory_manager.list_materials_summary()

    def add_material_stock(
        self, material_id: str, quantity: float, note: str = "Manuel stok girişi"
    ) -> Material:
        """Increase material stock and persist updated state."""
        mat = self.inventory_manager.add_stock(
            material_id=material_id,
            quantity=quantity,
            hour=self.settings.current_hour,
            note=note,
        )
        if all(m.stock_status == STOCK_STATUS_OK for m in self.materials):
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_MATERIAL_SHORTAGE,
                self.settings.current_hour,
            )
        self.save()
        return mat

    def schedule_material_delivery(
        self, material_id: str, quantity: float, eta_hour: int
    ) -> Material:
        """Schedule a supplier delivery for a future hour."""
        mat = self.inventory_manager.schedule_delivery(
            material_id=material_id,
            quantity=quantity,
            eta_hour=eta_hour,
            current_hour=self.settings.current_hour,
        )
        self.save()
        return mat

    def simulate_supplier_delay(
        self, material_id: str, delay_hours: int = 2
    ) -> Material:
        """Simulate a supplier delivery delay on the given material."""
        mat = self.inventory_manager.simulate_supplier_delay(
            material_id=material_id,
            delay_hours=delay_hours,
            current_hour=self.settings.current_hour,
        )
        self.save()
        return mat

    def get_stock_warnings(self) -> List[str]:
        """Return Turkish warning strings for critical/out-of-stock/delayed materials."""
        return self.inventory_manager.get_stock_warnings()

    def get_stock_movements(self, limit: int = 50) -> List[StockMovement]:
        """Return recent stock movements newest first."""
        return self.inventory_manager.get_recent_movements(limit=limit)

    # --- Quality Control API ---

    def get_quality_summary(self) -> Dict[str, Any]:
        """Return quality metrics, defect rate, quality rate, and defect breakdown."""
        return self.quality_manager.get_quality_summary()

    def set_defect_rate(self, rate: float) -> float:
        """Configure base defect rate (0.0 - 0.80) and persist."""
        updated = self.quality_manager.set_defect_rate(rate)
        if compute_effective_defect_rate(self.settings) <= 0.05:
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_HIGH_DEFECT, self.settings.current_hour
            )
        self.save()
        return updated

    def set_inspection_level(self, level: float) -> float:
        """Configure quality inspection strictness (0.5 - 3.0) and persist."""
        updated = self.quality_manager.set_inspection_level(level)
        if compute_effective_defect_rate(self.settings) <= 0.05:
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_HIGH_DEFECT, self.settings.current_hour
            )
        self.save()
        return updated

    # --- Incident & Problem Scenarios API ---

    def trigger_scenario_machine_failure(
        self, machine_id: str = "MAK-02"
    ) -> Incident:
        """Scenario A: Trigger an unexpected failure on the specified machine."""
        machine = self.machine_manager.trigger_failure(machine_id)
        self._sync_stage_statuses()
        stage_name = self._get_stage_name(machine.stage_id)
        incident = self.incident_manager.record_incident(
            title=f"{machine.name} Arızası",
            incident_type=INCIDENT_TYPE_MACHINE_FAILURE,
            start_hour=self.settings.current_hour,
            affected_stage=stage_name,
            details=(
                f"{machine.machine_id} ({machine.name}) ani arıza nedeniyle durdu. "
                f"Etkilenen aşama: {stage_name}."
            ),
        )
        self.save()
        return incident

    def trigger_scenario_material_shortage(
        self, material_id: str = "MAT-01", target_stock: float = 30.0
    ) -> Incident:
        """Scenario B: Drop a raw material to critical/insufficient stock."""
        mat = self.inventory_manager.set_stock_level(
            material_id=material_id,
            new_quantity=target_stock,
            hour=self.settings.current_hour,
            note="Olay simülasyonu: Hammadde darboğazı",
        )
        incident = self.incident_manager.record_incident(
            title=f"{mat.name} Stok Darboğazı",
            incident_type=INCIDENT_TYPE_MATERIAL_SHORTAGE,
            start_hour=self.settings.current_hour,
            affected_stage="Hammadde Kabul",
            details=(
                f"{mat.name} stoğu {mat.current_stock:.0f} {mat.unit} seviyesine düştü "
                f"(Minimum: {mat.min_stock:.0f} {mat.unit})."
            ),
        )
        self.save()
        return incident

    def trigger_scenario_high_defect_rate(self, new_rate: float = 0.18) -> Incident:
        """Scenario C: Spike the production defect rate significantly."""
        updated = self.quality_manager.set_defect_rate(new_rate)
        incident = self.incident_manager.record_incident(
            title="Yüksek Hata Oranı Artışı",
            incident_type=INCIDENT_TYPE_HIGH_DEFECT,
            start_hour=self.settings.current_hour,
            affected_stage="Kalite Kontrol",
            details=(
                f"Temel hata oranı %{updated * 100:.1f} seviyesine yükseldi; "
                "fire ve yeniden işleme maliyetleri artıyor."
            ),
        )
        self.save()
        return incident

    def trigger_scenario_supplier_delay(
        self, material_id: str = "MAT-01", delay_hours: int = 3
    ) -> Incident:
        """Scenario D: Delay incoming supplier replenishment."""
        mat = self.inventory_manager.simulate_supplier_delay(
            material_id=material_id,
            delay_hours=delay_hours,
            current_hour=self.settings.current_hour,
        )
        incident = self.incident_manager.record_incident(
            title=f"{mat.name} Tedarik Gecikmesi",
            incident_type=INCIDENT_TYPE_SUPPLIER_DELAY,
            start_hour=self.settings.current_hour,
            affected_stage="Hammadde Kabul",
            details=(
                f"{mat.name} teslimatı {delay_hours} saat gecikti "
                f"(Yeni varış: Saat {mat.delivery_eta_hour})."
            ),
        )
        self.save()
        return incident

    def trigger_scenario_multiple_problems(self) -> List[Incident]:
        """Scenario E: Activate machine failure, material shortage, and defect surge together."""
        created = [
            self.trigger_scenario_machine_failure("MAK-02"),
            self.trigger_scenario_material_shortage("MAT-01", target_stock=45.0),
            self.trigger_scenario_high_defect_rate(0.15),
        ]
        return created

    def resolve_incident(self, incident_id: str) -> Incident:
        """Manually resolve an incident in the event log."""
        inc = self.incident_manager.resolve_incident(
            incident_id, self.settings.current_hour
        )
        self.save()
        return inc

    def get_active_incidents(self) -> List[Incident]:
        """Return currently active incidents."""
        return self.incident_manager.get_active_incidents()

    def get_incident_log(self) -> List[Incident]:
        """Return all incidents ordered newest first."""
        return self.incident_manager.get_event_log()

    # --- Management Decisions API ---

    def apply_management_decision(
        self,
        decision_code: str,
        machine_id: Optional[str] = None,
        material_id: Optional[str] = None,
        quantity: float = 250.0,
        target_hour: Optional[int] = None,
    ) -> DecisionRecord:
        """Apply an operational decision and record before/after factory KPIs."""
        return self.decision_manager.apply_decision(
            decision_code=decision_code,
            machine_id=machine_id,
            material_id=material_id,
            quantity=quantity,
            target_hour=target_hour,
        )

    def get_decision_history(self) -> List[DecisionRecord]:
        """Return recorded management decisions newest first."""
        return self.decision_manager.get_history()

    def evaluate_decision_impact(self, record: DecisionRecord) -> Dict[str, Any]:
        """Calculate delta metrics and verdict for a recorded decision."""
        return self.decision_manager.evaluate_comparison(record)

    def get_current_hourly_capacity(self) -> float:
        """Return current theoretical hourly line capacity without advancing time."""
        stage_caps, _ = calculate_stage_capacities(self.stages, self.machines)
        base_cap = min(stage_caps.values()) if stage_caps else 0.0
        return round(base_cap * self.settings.speed_multiplier, 1)

    def get_dashboard_summary(self) -> Dict[str, Any]:
        """Compute all KPIs for the dashboard, reports, and AI context."""
        total_actual = sum(r.actual_output for r in self.production_records)
        total_accepted = sum(r.accepted_output for r in self.production_records)
        total_defective = sum(r.defective_output for r in self.production_records)
        total_planned_so_far = sum(r.planned_output for r in self.production_records)
        total_downtime = round(sum(r.downtime_hours for r in self.production_records), 2)

        last_record = self.production_records[-1] if self.production_records else None
        latest_hourly_output = last_record.actual_output if last_record else 0

        if total_planned_so_far > 0:
            efficiency_pct = round((total_accepted / total_planned_so_far) * 100.0, 1)
        else:
            efficiency_pct = 100.0

        completed_orders = sum(1 for o in self.orders if o.is_completed)
        pending_orders = len(self.orders) - completed_orders

        running_machines = sum(
            1 for m in self.machines if m.status == MACHINE_STATUS_RUNNING
        )
        failed_machines = sum(
            1 for m in self.machines if m.status == MACHINE_STATUS_FAILED
        )
        machine_availability = round(
            (running_machines / max(1, len(self.machines))) * 100.0, 1
        )

        if total_actual > 0:
            defect_rate_pct = round((total_defective / total_actual) * 100.0, 2)
            quality_rate_pct = round((total_accepted / total_actual) * 100.0, 2)
        else:
            defect_rate_pct = round(self.settings.base_defect_rate * 100.0, 2)
            quality_rate_pct = round(100.0 - defect_rate_pct, 2)

        total_stock_units = round(sum(m.current_stock for m in self.materials), 1)
        critical_materials = [
            m for m in self.materials if m.stock_status == STOCK_STATUS_CRITICAL
        ]
        out_of_stock_materials = [
            m for m in self.materials if m.stock_status == STOCK_STATUS_OUT
        ]

        total_material_cost = round(sum(r.material_cost for r in self.production_records), 2)
        total_operating_cost = round(sum(r.operating_cost for r in self.production_records), 2)
        total_defect_cost = round(sum(r.defect_cost for r in self.production_records), 2)
        total_cost = round(total_material_cost + total_operating_cost + total_defect_cost, 2)

        active_incidents = [i for i in self.incidents if i.status == INCIDENT_ACTIVE]

        return {
            "current_hour": self.settings.current_hour,
            "daily_target": self.settings.daily_target,
            "actual_production": total_actual,
            "accepted_production": total_accepted,
            "latest_hourly_output": latest_hourly_output,
            "current_hourly_capacity": self.get_current_hourly_capacity(),
            "production_efficiency_pct": efficiency_pct,
            "completed_orders": completed_orders,
            "pending_orders": pending_orders,
            "running_machines": running_machines,
            "failed_machines": failed_machines,
            "total_machines": len(self.machines),
            "machine_availability_pct": machine_availability,
            "total_downtime_hours": total_downtime,
            "total_inspected": total_actual,
            "defective_products": total_defective,
            "defect_rate_pct": defect_rate_pct,
            "quality_rate_pct": quality_rate_pct,
            "total_stock_units": total_stock_units,
            "critical_stock_count": len(critical_materials) + len(out_of_stock_materials),
            "critical_material_names": [m.name for m in critical_materials],
            "out_of_stock_names": [m.name for m in out_of_stock_materials],
            "active_incidents_count": len(active_incidents),
            "total_material_cost": total_material_cost,
            "total_operating_cost": total_operating_cost,
            "total_defect_cost": total_defect_cost,
            "total_cost": total_cost,
        }
