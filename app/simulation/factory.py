"""Main factory simulator coordinator.

Manages central factory configuration, simulation lifecycle, hourly calculations,
inventory CRUD, formal procurement, machine/quality/incident/decision managers,
isolated scenario analysis, and SQLite persistence.
"""

import copy
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from app.data.database import FactoryDatabase
from app.data.models_ext import (
    FACTORY_CLOSED_REASON, FACTORY_CLOSURE_INCIDENT, Destination,
    FinishedGoodsWithdrawal, Shipment, Worker,
)
from app.simulation.logistics import LogisticsManager, default_destinations
from app.simulation.workforce import (
    DEFAULT_CREW, STANDARD_HOURLY_WAGE, WorkforceManager, default_workers,
)
from app.data.models import (
    INCIDENT_ACTIVE,
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_RUNNING,
    PO_STATUS_ORDERED,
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
    PurchaseOrder,
    QualityRecord,
    ScenarioConfig,
    ScenarioResult,
    SimulationSettings,
    StockMovement,
    Supplier,
)
from app.simulation.decisions import DecisionManager
from app.simulation.incidents import (
    INCIDENT_TYPE_HIGH_DEFECT,
    INCIDENT_TYPE_MACHINE_FAILURE,
    INCIDENT_TYPE_MATERIAL_SHORTAGE,
    INCIDENT_TYPE_SUPPLIER_DELAY,
    IncidentManager,
)
from app.simulation.inventory import InventoryManager, calculate_reorder_point
from app.simulation.machines import MachineManager
from app.simulation.procurement import ProcurementManager
from app.simulation.production import (
    calculate_stage_capacities,
    identify_bottleneck,
    run_production_hour,
)
from app.simulation.quality import QualityManager, compute_effective_defect_rate
from app.simulation.scenarios import run_isolated_scenario


DEFAULT_FG_CAPACITY = 5000.0


PROBLEM_FACTORS = {
    "Elektrik kesintisi (hat tamamen durur)": 0.0,
    "Voltaj düşüklüğü (hat yarı hızda)": 0.5,
    "Konveyör bant arızası (hat tamamen durur)": 0.0,
    "Yangın alarmı / tahliye (hat tamamen durur)": 0.0,
    "Hasta / devamsız personel (hat %80 hızda)": 0.8,
}


class FactorySimulator:
    """Stateful factory simulation controller independent of the UI layer."""

    def __init__(self, database: Optional[FactoryDatabase] = None) -> None:
        self.db = database or FactoryDatabase()
        self.is_running: bool = False
        self.is_paused: bool = False
        self.prioritize_urgent_orders: bool = True
        # (mola dk, devir dk) veya None: canlı hatta vardiya değişimi ve mola
        self.shift_plan: Optional[tuple] = None
        self.shift_log: list = []
        self._reset_live_extras()

        self.settings: SimulationSettings
        self.stages: List[ProductionStage]
        self.machines: List[Machine]
        self.materials: List[Material]
        self.suppliers: List[Supplier]
        self.purchase_orders: List[PurchaseOrder]
        self.orders: List[CustomerOrder]
        self.incidents: List[Incident]
        self.production_records: List[HourlyProductionRecord]
        self.stock_movements: List[StockMovement]
        self.quality_records: List[QualityRecord]
        self.decision_records: List[DecisionRecord]
        self.scenario_results: List[ScenarioResult]

        # Ek durum (ayrı tabloda saklanır): fabrika açık/kapalı, çalışanlar, sevkiyatlar
        self.factory_open: bool = True
        self.standard_hourly_wage: float = STANDARD_HOURLY_WAGE
        self.fg_capacity: float = DEFAULT_FG_CAPACITY
        self.workers: List[Worker] = []
        self.destinations: List[Destination] = []
        self.shipments: List[Shipment] = []
        self.withdrawals: List[FinishedGoodsWithdrawal] = []

        self._load_state(self.db.load_full_state())

    def _load_state(self, state: Dict[str, Any]) -> None:
        """Unpack state dictionary into instance attributes."""
        self.settings = state["settings"]
        self.stages = state["stages"]
        self.machines = state["machines"]
        self.materials = state["materials"]
        self.suppliers = state.get("suppliers", [])
        self.purchase_orders = state.get("purchase_orders", [])
        self.orders = state["orders"]
        self.incidents = state["incidents"]
        self.production_records = state["production_records"]
        self.stock_movements = state["stock_movements"]
        self.quality_records = state["quality_records"]
        self.decision_records = state["decision_records"]
        self.scenario_results = state.get("scenario_results", [])
        self._apply_extras(self.db.load_extras())
        self._rebuild_managers()
        self._sync_stage_statuses()

    def _rebuild_managers(self) -> None:
        """Bind domain manager helpers to current mutable state lists."""
        self.machine_manager = MachineManager(self.machines)
        self.inventory_manager = InventoryManager(self.materials, self.stock_movements)
        self.procurement_manager = ProcurementManager(
            self.suppliers,
            self.purchase_orders,
            self.materials,
            self.stock_movements,
            self.settings,
        )
        self.quality_manager = QualityManager(self.settings, self.quality_records)
        self.incident_manager = IncidentManager(self.incidents)
        self.decision_manager = DecisionManager(self)
        self.workforce = WorkforceManager(self.workers, self.machines, self.standard_hourly_wage)
        self.logistics = LogisticsManager(
            self.destinations, self.shipments, self.withdrawals,
            self.production_records, self.settings,
        )
        self.workforce.apply_staffing()

    def _sync_stage_statuses(self) -> None:
        """Keep each production stage's status aligned with its machines."""
        stage_caps, _ = calculate_stage_capacities(
            self.stages, self.machines, self.settings
        )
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
            suppliers=self.suppliers,
            purchase_orders=self.purchase_orders,
            scenario_results=self.scenario_results,
        )
        self.db.save_extras(self._extras_to_dict())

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
        self._reset_live_extras()
        self._load_state(self.db.reset_to_initial_state())

    def set_simulation_tick_ms(self, tick_ms: int) -> None:
        """Set UI timer interval in milliseconds (clamped between 250ms and 5000ms)."""
        self.settings.simulation_tick_ms = max(250, min(5000, int(tick_ms)))
        self.save()

    def set_speed_multiplier(self, multiplier: float) -> None:
        """Adjust production speed factor (e.g., 0.5 to 1.5)."""
        self.settings.speed_multiplier = round(max(0.25, min(1.5, float(multiplier))), 2)
        self.save()

    # --- Central Factory Configuration API (Single Source of Truth) ---

    def configure_production_parameters(
        self,
        configured_hourly_capacity: float,
        shift_hours: int,
        num_shifts: int,
        working_days_per_week: int,
        num_production_lines: int,
        daily_target: int,
        speed_multiplier: float,
        initial_production_qty: int = 0,
        storage_capacity: float = 15000.0,
    ) -> None:
        """Validate and update central production configuration parameters."""
        if configured_hourly_capacity <= 0 or configured_hourly_capacity > 5000:
            raise ValueError("Saatlik üretim kapasitesi 1 ile 5.000 arasında olmalıdır.")
        if not (1 <= shift_hours <= 24):
            raise ValueError("Günlük çalışma süresi 1 ile 24 saat arasında olmalıdır.")
        if not (1 <= num_shifts <= 3):
            raise ValueError("Vardiya sayısı 1 ile 3 arasında olmalıdır.")
        if not (1 <= working_days_per_week <= 7):
            raise ValueError("Haftalık çalışma günü 1 ile 7 arasında olmalıdır.")
        if not (1 <= num_production_lines <= 10):
            raise ValueError("Üretim hattı sayısı 1 ile 10 arasında olmalıdır.")
        if daily_target <= 0 or daily_target > 500_000:
            raise ValueError("Günlük üretim hedefi 1 ile 500.000 arasında olmalıdır.")
        if not (0.25 <= speed_multiplier <= 1.5):
            raise ValueError("Üretim hızı çarpanı 0.25 ile 1.5 arasında olmalıdır.")
        if initial_production_qty < 0 or storage_capacity <= 0:
            raise ValueError("Başlangıç üretimi negatif olamaz, depo kapasitesi pozitif olmalıdır.")

        self.settings.configured_hourly_capacity = round(float(configured_hourly_capacity), 1)
        self.settings.shift_hours = int(shift_hours)
        self.settings.num_shifts = int(num_shifts)
        self.settings.working_days_per_week = int(working_days_per_week)
        self.settings.num_production_lines = int(num_production_lines)
        self.settings.daily_target = int(daily_target)
        self.settings.speed_multiplier = round(float(speed_multiplier), 2)
        self.settings.initial_production_qty = int(initial_production_qty)
        self.settings.storage_capacity = round(float(storage_capacity), 1)
        self._sync_stage_statuses()
        self.save()

    def configure_supplier_parameters(
        self,
        normal_delivery_time_hours: int,
        supplier_delay_hours: int,
        supplier_reliability: float,
        ordering_cost: float,
        min_order_qty: float,
        max_order_qty: float,
    ) -> None:
        """Validate and update global supplier/procurement parameters."""
        if not (1 <= normal_delivery_time_hours <= 72):
            raise ValueError("Normal teslimat süresi 1 ile 72 saat arasında olmalıdır.")
        if not (1 <= supplier_delay_hours <= 72):
            raise ValueError("Gecikme süresi 1 ile 72 saat arasında olmalıdır.")
        if not (0.1 <= supplier_reliability <= 1.0):
            raise ValueError("Tedarikçi güvenilirliği %10 ile %100 (0.1 - 1.0) arasında olmalıdır.")
        if ordering_cost < 0 or min_order_qty <= 0 or max_order_qty < min_order_qty:
            raise ValueError("Sipariş maliyetleri ve miktar aralıkları tutarlı olmalıdır.")

        self.settings.normal_delivery_time_hours = int(normal_delivery_time_hours)
        self.settings.supplier_delay_hours = int(supplier_delay_hours)
        self.settings.supplier_reliability = round(float(supplier_reliability), 2)
        self.settings.ordering_cost = round(float(ordering_cost), 2)
        self.settings.min_order_qty = round(float(min_order_qty), 1)
        self.settings.max_order_qty = round(float(max_order_qty), 1)
        for sup in self.suppliers:
            sup.normal_lead_time_hours = int(normal_delivery_time_hours)
            sup.delay_duration_hours = int(supplier_delay_hours)
            sup.reliability = round(float(supplier_reliability), 2)
        self.save()

    POWER_KW = {"MAK-01": 15, "MAK-02": 12, "MAK-03": 10, "MAK-04": 5, "MAK-05": 8}

    def _reset_live_extras(self) -> None:
        """Kaydedilmeyen canlı ekler: sorunlar, süre sınırı, enerji kaydı."""
        self.disruptions: dict = {}
        self.run_limit_hours: int = 0
        self.energy_log: list = []
        self.power_price: float = 3.0
        self.shift_log = []

    def limit_reached(self) -> bool:
        return bool(self.run_limit_hours) and self.settings.current_hour >= self.run_limit_hours

    def rename_worker(self, worker_id: str, name: str) -> None:
        worker = next(w for w in self.workers if w.worker_id == worker_id)
        worker.name = name.strip() or worker.name
        self.save()

    def shift_state(self) -> tuple:
        """Sıradaki saatin durumu: (etiket, üretime açık oran)."""
        if self.shift_plan is None:
            return "Normal", 1.0
        break_min, handover_min = self.shift_plan
        in_shift = self.settings.current_hour % 8 + 1
        if in_shift == 1 and handover_min:
            return f"Vardiya devri ({handover_min} dk)", (60 - handover_min) / 60
        if in_shift == 5 and break_min:
            return f"Mola ({break_min} dk)", (60 - break_min) / 60
        return "Normal", 1.0

    def step_one_hour(self) -> HourlyProductionRecord:
        label, factor = self.shift_state()
        if self.disruptions:
            factor *= min(PROBLEM_FACTORS.get(name, 1.0) for name in self.disruptions)
        self.settings.shift_factor = factor
        record = self._step_one_hour()
        self._log_energy(record)
        for name in list(self.disruptions):
            self.disruptions[name] -= 1
            if self.disruptions[name] <= 0:
                del self.disruptions[name]
        self.settings.shift_factor = 1.0
        if self.shift_plan is not None:
            number = len(self.shift_log) + 1
            self.shift_log.append({"Sıra": number, "Durum": label, "Üretim (adet)": record.actual_output,
                                   "Sağlam (adet)": record.accepted_output})
        return record

    def _log_energy(self, record) -> None:
        machines = sum(self.POWER_KW.get(m.machine_id, 10) for m in self.machines
                       if m.status == MACHINE_STATUS_RUNNING)
        power_cut = any(name.startswith("Elektrik") for name in self.disruptions)
        # hat dururken makineler boşta: gücün %15'i
        kwh = 0 if power_cut else 20 + machines * (1.0 if record.actual_output else 0.15)
        wage = sum(w.hourly_wage for w in self.workers) if self.factory_open else 0
        self.energy_log.append({"kwh": kwh, "wage": wage})

    def _step_one_hour(self) -> HourlyProductionRecord:
        """Advance the factory simulation by exactly one operational hour."""
        next_hour = self.settings.current_hour + 1
        if not self.factory_open:
            return self._run_closed_hour(next_hour)

        # 1. Scheduled & periodic maintenance + probabilistic breakdowns
        self.machine_manager.apply_pre_step_maintenance(next_hour)
        for repaired in self.machine_manager.process_auto_repairs(next_hour):
            self._close_failure_incident_if_stage_recovered(repaired, next_hour)
        self._sync_stage_statuses()
        broken_now = self.machine_manager.process_stochastic_breakdowns(
            next_hour, self.settings.random_seed
        )
        for mac in broken_now:
            stage_name = self._get_stage_name(mac.stage_id)
            self.incident_manager.record_incident(
                title=f"{mac.name} Rastgele Arızası",
                incident_type=INCIDENT_TYPE_MACHINE_FAILURE,
                start_hour=next_hour,
                affected_stage=stage_name,
                details=f"{mac.machine_id} arıza olasılığı nedeniyle Saat {next_hour}'de durdu.",
            )

        # 2. Arriving standalone deliveries and formal purchase orders
        arrivals_inv = self.inventory_manager.process_arriving_deliveries(next_hour)
        arrivals_po = self.procurement_manager.process_hourly_procurement(next_hour)
        if (arrivals_inv or arrivals_po) and not any(
            m.delivery_delayed for m in self.materials
        ):
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_SUPPLIER_DELAY, next_hour
            )

        # 3. Core production calculation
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

        # Standart ekip ücreti makine maliyetine dahildir; fazla/eksik çalışanın FARKI eklenir.
        prod_rec.operating_cost = round(
            max(0.0, prod_rec.operating_cost + self.workforce.labor_cost_delta_per_hour()), 2
        )
        self.logistics.process_arrivals(self.settings.current_hour)

        self.production_records.append(prod_rec)
        self.quality_records.append(qual_rec)
        self.stock_movements.extend(new_movements)
        self.save()
        return prod_rec

    # --- Ek durumun saklanması (çalışanlar, sevkiyatlar, fabrika açık/kapalı) ---

    def _extras_to_dict(self) -> Dict[str, Any]:
        return {
            "factory_open": self.factory_open,
            "standard_hourly_wage": self.standard_hourly_wage,
            "fg_capacity": self.fg_capacity,
            "workers": [asdict(w) for w in self.workers],
            "destinations": [asdict(d) for d in self.destinations],
            "shipments": [asdict(x) for x in self.shipments],
            "withdrawals": [asdict(x) for x in self.withdrawals],
            "machine_extras": {
                m.machine_id: {
                    "required_operators": m.required_operators, "parallel_of": m.parallel_of,
                    "repair_distribution": m.repair_distribution, "auto_repair_hour": m.auto_repair_hour,
                }
                for m in self.machines
            },
        }

    def _apply_extras(self, extras: Optional[Dict[str, Any]]) -> None:
        """Kayıtlı ek durumu uygula. Kayıt yoksa (eski veritabanı) varsayılanları kur."""
        data = extras or {}
        self.factory_open = bool(data.get("factory_open", True))
        self.standard_hourly_wage = float(data.get("standard_hourly_wage", STANDARD_HOURLY_WAGE))
        self.fg_capacity = float(data.get("fg_capacity", DEFAULT_FG_CAPACITY))
        machine_extras = data.get("machine_extras", {})
        for m in self.machines:
            info = machine_extras.get(m.machine_id, {})
            m.required_operators = int(info.get("required_operators", DEFAULT_CREW.get(m.machine_id, 0)))
            m.parallel_of = info.get("parallel_of")
            m.repair_distribution = info.get("repair_distribution", "Sabit")
            m.auto_repair_hour = info.get("auto_repair_hour")
            m.staffing_factor = 1.0
        if "workers" in data:
            self.workers = [Worker(**w) for w in data["workers"]]
        else:
            crew = {m.machine_id: m.required_operators for m in self.machines if m.required_operators > 0}
            self.workers = default_workers(crew, self.standard_hourly_wage)
        self.destinations = ([Destination(**d) for d in data["destinations"]]
                             if "destinations" in data else default_destinations())
        self.shipments = [Shipment(**x) for x in data.get("shipments", [])]
        self.withdrawals = [FinishedGoodsWithdrawal(**x) for x in data.get("withdrawals", [])]

    # --- Fabrikayı kapatma / açma ---

    def close_factory(self) -> None:
        """Fabrikayı kapat: üretim durur, saat işlemeye devam eder. Olay kaydına işlenir."""
        if not self.factory_open:
            raise ValueError("Fabrika zaten kapalı.")
        self.factory_open = False
        self.incident_manager.record_incident(
            title="Fabrika Kapatıldı", incident_type=FACTORY_CLOSURE_INCIDENT,
            start_hour=self.settings.current_hour, affected_stage="Tüm Hat",
            details="Planlı kapanış: üretim, hammadde tüketimi ve işletme maliyeti durdu.",
        )
        self.save()

    def open_factory(self) -> None:
        if self.factory_open:
            raise ValueError("Fabrika zaten açık.")
        self.factory_open = True
        self.incident_manager.resolve_matching_incidents(FACTORY_CLOSURE_INCIDENT, self.settings.current_hour)
        self.save()

    def _run_closed_hour(self, next_hour: int) -> HourlyProductionRecord:
        """Kapalı bir saat: üretim yok, ama zaman geçer, teslimatlar ve sevkiyatlar ilerler."""
        arrivals_inv = self.inventory_manager.process_arriving_deliveries(next_hour)
        arrivals_po = self.procurement_manager.process_hourly_procurement(next_hour)
        if (arrivals_inv or arrivals_po) and not any(m.delivery_delayed for m in self.materials):
            self.incident_manager.resolve_matching_incidents(INCIDENT_TYPE_SUPPLIER_DELAY, next_hour)
        self.settings.current_hour = next_hour
        planned = int(round(self.settings.daily_target / max(1, self.settings.shift_hours * self.settings.num_shifts)))
        holding = round(sum(max(0.0, m.current_stock) * m.holding_cost_per_unit_hour for m in self.materials), 2)
        record = HourlyProductionRecord(
            hour=next_hour, planned_output=planned, actual_output=0, accepted_output=0, defective_output=0,
            downtime_hours=0.0, machine_availability=0.0, material_cost=0.0, operating_cost=0.0,
            defect_cost=0.0, bottleneck_reason=FACTORY_CLOSED_REASON, theoretical_capacity=0.0,
            available_capacity=0.0, oee_availability=0.0, oee_performance=0.0, oee_quality=100.0,
            oee_score=0.0, holding_cost=holding,
        )
        quality = QualityRecord(hour=next_hour, inspected_count=0, accepted_count=0, defective_count=0)
        self.logistics.process_arrivals(next_hour)
        self.production_records.append(record)
        self.quality_records.append(quality)
        self.save()
        return record

    # --- Çalışanlar ---

    def hire_worker(self, name: str, machine_id: Optional[str] = None, hourly_wage: Optional[float] = None) -> Worker:
        worker = self.workforce.hire(name, machine_id, hourly_wage)
        self.save()
        return worker

    def fire_worker(self, worker_id: str) -> Worker:
        worker = self.workforce.fire(worker_id)
        self.save()
        return worker

    def assign_worker(self, worker_id: str, machine_id: Optional[str]) -> Worker:
        worker = self.workforce.assign(worker_id, machine_id)
        self.save()
        return worker

    def set_worker_wage(self, worker_id: str, hourly_wage: float) -> Worker:
        worker = self.workforce.set_wage(worker_id, hourly_wage)
        self.save()
        return worker

    def set_required_operators(self, machine_id: str, count: int) -> Machine:
        machine = self.workforce.set_required_operators(machine_id, count)
        self.save()
        return machine

    def get_workforce_summary(self) -> Dict[str, float]:
        return self.workforce.summary()

    def preview_capacity_if_assignment(self, worker_id: str, machine_id: Optional[str]) -> float:
        """What-if: bir çalışanı başka makineye gönderirsek hat kapasitesi ne olur? (Gerçek durum değişmez.)"""
        machines, workers = copy.deepcopy(self.machines), copy.deepcopy(self.workers)
        WorkforceManager(workers, machines, self.standard_hourly_wage).assign(worker_id, machine_id)
        return self._hourly_capacity_for(machines)

    def preview_capacity_if_fired(self, worker_id: str) -> float:
        machines, workers = copy.deepcopy(self.machines), copy.deepcopy(self.workers)
        WorkforceManager(workers, machines, self.standard_hourly_wage).fire(worker_id)
        return self._hourly_capacity_for(machines)

    def preview_capacity_if_hired(self, machine_id: str) -> float:
        machines, workers = copy.deepcopy(self.machines), copy.deepcopy(self.workers)
        WorkforceManager(workers, machines, self.standard_hourly_wage).hire("Önizleme", machine_id)
        return self._hourly_capacity_for(machines)

    # --- Yeni (paralel) makine ---

    def add_machine(self, name: str, parallel_of: str, capacity_per_hour: float,
                    hourly_operating_cost: float, required_operators: int, hire_crew: bool = True) -> Machine:
        """Mevcut bir makineyle paralel çalışan yeni makine ekle. İsterseniz ekibini de işe alır."""
        machine = self.machine_manager.add_parallel_machine(
            name, parallel_of, capacity_per_hour, hourly_operating_cost, required_operators)
        if hire_crew:
            for i in range(required_operators):
                self.workforce.hire(f"{machine.machine_id} Operatörü {i + 1}", machine.machine_id)
        self.workforce.apply_staffing()
        self._sync_stage_statuses()
        self.save()
        return machine

    def remove_machine(self, machine_id: str) -> Machine:
        machine = self.machine_manager.remove_added_machine(machine_id)
        self.workforce.release_machine(machine_id)
        self.workforce.apply_staffing()
        self._sync_stage_statuses()
        self.save()
        return machine

    def preview_capacity_if_machine_added(self, parallel_of: str, capacity_per_hour: float,
                                          required_operators: int, with_crew: bool) -> float:
        machines = copy.deepcopy(self.machines)
        manager = MachineManager(machines)
        new = manager.add_parallel_machine("Önizleme", parallel_of, capacity_per_hour, 0.0, required_operators)
        new.staffing_factor = 1.0 if (with_crew or required_operators == 0) else 0.0
        return self._hourly_capacity_for(machines)

    # --- Mamül deposu ve sevkiyat ---

    def get_logistics_summary(self) -> Dict[str, float]:
        return self.logistics.summary(self.fg_capacity)

    def add_destination(self, name: str, transit_hours: int, cost_per_unit: float) -> Destination:
        dest = self.logistics.add_destination(name, transit_hours, cost_per_unit)
        self.save()
        return dest

    def edit_destination(self, destination_id: str, name: str, transit_hours: int, cost_per_unit: float) -> Destination:
        dest = self.logistics.edit_destination(destination_id, name, transit_hours, cost_per_unit)
        self.save()
        return dest

    def delete_destination(self, destination_id: str) -> None:
        self.logistics.delete_destination(destination_id)
        self.save()

    def create_shipment(self, destination_id: str, quantity: int) -> Shipment:
        shipment = self.logistics.create_shipment(destination_id, quantity, self.settings.current_hour)
        self.save()
        return shipment

    def cancel_shipment(self, shipment_id: str) -> Shipment:
        shipment = self.logistics.cancel_shipment(shipment_id)
        self.save()
        return shipment

    def withdraw_finished_goods(self, quantity: int, reason: str) -> FinishedGoodsWithdrawal:
        record = self.logistics.withdraw(quantity, reason, self.settings.current_hour)
        self.save()
        return record

    # --- Machine Monitoring & Configuration API ---

    def get_all_machine_details(self) -> List[Dict[str, Any]]:
        """Return structured details for all machines including stage names."""
        return self.machine_manager.list_machine_details(self.stages)

    def get_machine_details(self, machine_id: str) -> Dict[str, Any]:
        """Return structured details for one machine."""
        return self.machine_manager.get_machine_details(machine_id, self.stages)

    def configure_machine(self, machine_id: str, **kwargs: Any) -> Machine:
        """Configure individual machine engineering parameters and persist."""
        machine = self.machine_manager.configure_machine(machine_id=machine_id, **kwargs)
        self._sync_stage_statuses()
        self.save()
        return machine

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

    def _close_failure_incident_if_stage_recovered(self, machine: Machine, hour: int) -> None:
        """Aşamada başka arızalı makine kalmadıysa o aşamanın arıza olayını kapat."""
        stage_name = self._get_stage_name(machine.stage_id)
        stage_still_failed = any(
            m.stage_id == machine.stage_id and m.status == MACHINE_STATUS_FAILED
            for m in self.machines
        )
        if not stage_still_failed:
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_MACHINE_FAILURE, hour, affected_stage=stage_name,
            )

    def repair_machine(self, machine_id: str) -> Machine:
        """Repair a failed machine and restore its operational capacity."""
        machine = self.machine_manager.repair_machine(machine_id)
        self._sync_stage_statuses()
        self._close_failure_incident_if_stage_recovered(machine, self.settings.current_hour)
        self.save()
        return machine

    def _get_stage_name(self, stage_id: str) -> str:
        """Return Turkish stage name for a stage ID."""
        for stage in self.stages:
            if stage.stage_id == stage_id:
                return stage.name
        return stage_id

    def schedule_machine_maintenance(
        self,
        machine_id: str,
        target_hour: Optional[int] = None,
        maintenance_type: str = "Önleyici Bakım",
    ) -> Machine:
        """Schedule preventive/corrective maintenance immediately or at a future hour."""
        machine = self.machine_manager.schedule_maintenance(
            machine_id=machine_id,
            target_hour=target_hour,
            current_hour=self.settings.current_hour,
            maintenance_type=maintenance_type,
        )
        self._sync_stage_statuses()
        self.save()
        return machine

    # --- Inventory Management & CRUD API ---

    def get_inventory_summary(self) -> List[Dict[str, Any]]:
        """Return all raw materials with current status and delivery details."""
        return self.inventory_manager.list_materials_summary()

    def get_inventory_kpis(self) -> Dict[str, Any]:
        """Return inventory value, turnover, holding/shortage costs, and counts."""
        return self.inventory_manager.calculate_inventory_kpis(
            self.production_records, self.settings.storage_capacity
        )

    def add_new_material(self, **kwargs: Any) -> Material:
        """Create a new raw material dynamically and persist."""
        mat = self.inventory_manager.add_material(
            hour=self.settings.current_hour, **kwargs
        )
        self.save()
        return mat

    def edit_material(self, original_material_id: str, **kwargs: Any) -> Material:
        """Edit an existing material's parameters and persist."""
        mat = self.inventory_manager.edit_material(
            original_material_id=original_material_id,
            hour=self.settings.current_hour,
            **kwargs,
        )
        self.save()
        return mat

    def delete_material(self, material_id: str) -> str:
        """Safely delete a material when not blocked by active orders."""
        name = self.inventory_manager.delete_material(
            material_id=material_id,
            orders=self.orders,
            hour=self.settings.current_hour,
        )
        self.save()
        return name

    def recalculate_material_rop(self, material_id: str) -> float:
        """Recalculate material ROP from current hourly capacity and supplier lead time."""
        mat = self.inventory_manager.get_material(material_id)
        hourly_cap = max(1.0, self.settings.configured_hourly_capacity * self.settings.num_production_lines)
        mat.reorder_point = calculate_reorder_point(
            avg_hourly_demand=hourly_cap * mat.consumption_per_unit,
            lead_time_hours=self.settings.normal_delivery_time_hours,
            safety_stock=mat.safety_stock,
        )
        self.save()
        return mat.reorder_point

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
        self, material_id: str, delay_hours: Optional[int] = None
    ) -> Material:
        """Simulate a supplier delivery delay using configurable delay duration."""
        applied_delay = (
            int(delay_hours)
            if delay_hours is not None
            else max(1, self.settings.supplier_delay_hours)
        )
        mat = self.inventory_manager.simulate_supplier_delay(
            material_id=material_id,
            delay_hours=applied_delay,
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

    # --- Procurement & Suppliers API ---

    def create_purchase_order(
        self,
        supplier_id: str,
        material_id: str,
        quantity: float,
        initial_status: str = PO_STATUS_ORDERED,
        custom_lead_time_hours: Optional[int] = None,
    ) -> PurchaseOrder:
        """Create a formal purchase order and persist."""
        po = self.procurement_manager.create_purchase_order(
            supplier_id=supplier_id,
            material_id=material_id,
            quantity=quantity,
            current_hour=self.settings.current_hour,
            initial_status=initial_status,
            custom_lead_time_hours=custom_lead_time_hours,
        )
        self.save()
        return po

    def approve_purchase_order(self, po_id: str) -> PurchaseOrder:
        """Approve a pending/draft purchase order and persist."""
        po = self.procurement_manager.approve_or_send_order(
            po_id=po_id, current_hour=self.settings.current_hour
        )
        self.save()
        return po

    def cancel_purchase_order(self, po_id: str) -> PurchaseOrder:
        """Cancel a non-delivered purchase order and persist."""
        po = self.procurement_manager.cancel_order(
            po_id=po_id, current_hour=self.settings.current_hour
        )
        self.save()
        return po

    def receive_purchase_order(
        self, po_id: str, receive_quantity: Optional[float] = None
    ) -> PurchaseOrder:
        """Receive a purchase order into inventory once (prevents duplicates)."""
        po = self.procurement_manager.receive_order(
            po_id=po_id,
            current_hour=self.settings.current_hour,
            receive_quantity=receive_quantity,
        )
        if all(m.stock_status == STOCK_STATUS_OK for m in self.materials):
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_MATERIAL_SHORTAGE, self.settings.current_hour
            )
        self.save()
        return po

    def simulate_purchase_order_delay(
        self, po_id: str, delay_hours: Optional[int] = None
    ) -> PurchaseOrder:
        """Simulate a delivery delay on a specific purchase order."""
        po = self.procurement_manager.simulate_delay_on_order(
            po_id=po_id,
            current_hour=self.settings.current_hour,
            delay_hours=delay_hours,
        )
        self.save()
        return po

    def get_supplier_performance(self) -> List[Dict[str, Any]]:
        """Return supplier KPI performance summaries."""
        return self.procurement_manager.get_supplier_performance()

    # --- Quality Control API ---

    def get_quality_summary(self) -> Dict[str, Any]:
        """Return FPY, defect rate, rework/scrap, COPQ, and Pareto breakdown."""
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

    def configure_quality_parameters(self, **kwargs: Any) -> None:
        """Validate and update all central quality parameters."""
        self.quality_manager.configure_quality_parameters(**kwargs)
        if compute_effective_defect_rate(self.settings) <= 0.05:
            self.incident_manager.resolve_matching_incidents(
                INCIDENT_TYPE_HIGH_DEFECT, self.settings.current_hour
            )
        self.save()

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
        self, material_id: str = "MAT-01", delay_hours: Optional[int] = None
    ) -> Incident:
        """Scenario D: Delay incoming supplier replenishment."""
        applied_delay = (
            int(delay_hours)
            if delay_hours is not None
            else max(1, self.settings.supplier_delay_hours)
        )
        mat = self.inventory_manager.simulate_supplier_delay(
            material_id=material_id,
            delay_hours=applied_delay,
            current_hour=self.settings.current_hour,
        )
        incident = self.incident_manager.record_incident(
            title=f"{mat.name} Tedarik Gecikmesi",
            incident_type=INCIDENT_TYPE_SUPPLIER_DELAY,
            start_hour=self.settings.current_hour,
            affected_stage="Hammadde Kabul",
            details=(
                f"{mat.name} teslimatı {applied_delay} saat gecikti "
                f"(Yeni varış: Saat {mat.delivery_eta_hour})."
            ),
        )
        self.save()
        return incident

    def trigger_scenario_multiple_problems(self) -> List[Incident]:
        """Scenario E: Activate machine failure, material shortage, and defect surge together."""
        return [
            self.trigger_scenario_machine_failure("MAK-02"),
            self.trigger_scenario_material_shortage("MAT-01", target_stock=45.0),
            self.trigger_scenario_high_defect_rate(0.15),
        ]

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

    # --- Management Decisions & Scenario Analysis API ---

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

    def run_and_save_scenario(self, config: ScenarioConfig) -> ScenarioResult:
        """Run an isolated what-if scenario and save its result without mutating live state."""
        result = run_isolated_scenario(self, config)
        self.scenario_results = [
            r for r in self.scenario_results if r.scenario_id != result.scenario_id
        ]
        self.scenario_results.append(result)
        self.save()
        return result

    def clear_scenario_results(self) -> None:
        """Clear saved what-if scenario comparison results."""
        self.scenario_results = []
        self.save()

    # --- Capacity, Bottleneck & Summary KPIs ---

    def get_bottleneck_info(self) -> Dict[str, Any]:
        """Return current bottleneck stage, machine, and effective hourly capacity."""
        stage_caps, _ = calculate_stage_capacities(
            self.stages, self.machines, self.settings
        )
        stage_name, machine_label, cap = identify_bottleneck(
            self.stages, self.machines, stage_caps
        )
        return {
            "stage_name": stage_name,
            "machine_label": machine_label,
            "capacity_per_hour": round(cap * self.settings.speed_multiplier, 1),
        }

    def _hourly_capacity_for(self, machines: List[Machine]) -> float:
        """Line capacity (units/hour) for a given list of machines. Never changes any state."""
        stage_caps, _ = calculate_stage_capacities(self.stages, machines, self.settings)
        base_cap = min(stage_caps.values()) if stage_caps else 0.0
        base_cap = min(
            base_cap,
            self.settings.inspection_capacity_per_hour
            * max(1, self.settings.num_production_lines),
        )
        return round(base_cap * self.settings.speed_multiplier, 1)

    def get_current_hourly_capacity(self) -> float:
        """Return current theoretical hourly line capacity without advancing time."""
        return self._hourly_capacity_for(self.machines)

    def preview_capacity_if_machine_status(self, machine_id: str, status: str) -> float:
        """What-if: line capacity if one machine had `status`. The real factory is not changed."""
        machines = copy.deepcopy(self.machines)
        target = next((m for m in machines if m.machine_id == machine_id), None)
        if target is None:
            raise ValueError(f"Makine bulunamadı: {machine_id}")
        target.status = status
        return self._hourly_capacity_for(machines)

    def get_dashboard_summary(self) -> Dict[str, Any]:
        """Compute all KPIs for the dashboard, OEE, finances, reports, and AI context."""
        total_actual = (
            sum(r.actual_output for r in self.production_records)
            + self.settings.initial_production_qty
        )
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

        inspected_total = sum(r.actual_output for r in self.production_records)
        if inspected_total > 0:
            defect_rate_pct = round((total_defective / inspected_total) * 100.0, 2)
            quality_rate_pct = round((total_accepted / inspected_total) * 100.0, 2)
        else:
            defect_rate_pct = round(self.settings.base_defect_rate * 100.0, 2)
            quality_rate_pct = round(100.0 - defect_rate_pct, 2)

        total_stock_units = round(sum(m.current_stock for m in self.materials), 1)
        total_stock_value = round(
            sum(m.current_stock * m.unit_cost for m in self.materials), 2
        )
        critical_materials = [
            m for m in self.materials if m.stock_status == STOCK_STATUS_CRITICAL
        ]
        out_of_stock_materials = [
            m for m in self.materials if m.stock_status == STOCK_STATUS_OUT
        ]

        total_material_cost = round(sum(r.material_cost for r in self.production_records), 2)
        total_operating_cost = round(sum(r.operating_cost for r in self.production_records), 2)
        total_defect_cost = round(sum(r.defect_cost for r in self.production_records), 2)
        total_holding_cost = round(sum(r.holding_cost for r in self.production_records), 2)
        total_shortage_cost = round(sum(r.shortage_cost for r in self.production_records), 2)
        total_qc_cost = round(sum(q.qc_cost for q in self.quality_records), 2)
        total_maintenance_cost = round(sum(m.maintenance_cost_total for m in self.machines), 2)
        total_revenue = round(sum(r.revenue for r in self.production_records), 2)
        logistics = self.logistics.summary(self.fg_capacity)
        total_cost = round(
            total_material_cost
            + logistics["total_logistics_cost"]
            + total_operating_cost
            + total_defect_cost
            + total_holding_cost
            + total_shortage_cost
            + total_qc_cost
            + total_maintenance_cost,
            2,
        )
        contribution_margin = round(total_revenue - total_cost, 2)

        # OEE Components
        # Planlı kapanış saatleri OEE'ye dahil edilmez (planlı duruş OEE dışıdır).
        oee_records = [r for r in self.production_records if r.bottleneck_reason != FACTORY_CLOSED_REASON]
        if oee_records:
            n_rec = len(oee_records)
            oee_avail = round(sum(r.oee_availability for r in oee_records) / n_rec, 1)
            oee_perf = round(sum(r.oee_performance for r in oee_records) / n_rec, 1)
            oee_qual = round(sum(r.oee_quality for r in oee_records) / n_rec, 1)
            oee_score = round((oee_avail / 100.0) * (oee_perf / 100.0) * (oee_qual / 100.0) * 100.0, 1)
        else:
            oee_avail = machine_availability
            oee_perf = 100.0
            oee_qual = quality_rate_pct
            oee_score = round((oee_avail / 100.0) * (oee_qual / 100.0) * 100.0, 1)

        active_incidents = [i for i in self.incidents if i.status == INCIDENT_ACTIVE]
        bottleneck = self.get_bottleneck_info()

        return {
            "current_hour": self.settings.current_hour,
            "daily_target": self.settings.daily_target,
            "actual_production": total_actual,
            "accepted_production": total_accepted,
            "latest_hourly_output": latest_hourly_output,
            "current_hourly_capacity": self.get_current_hourly_capacity(),
            "theoretical_capacity": round(
                self.settings.configured_hourly_capacity
                * max(1, self.settings.num_production_lines),
                1,
            ),
            "production_efficiency_pct": efficiency_pct,
            "completed_orders": completed_orders,
            "pending_orders": pending_orders,
            "running_machines": running_machines,
            "failed_machines": failed_machines,
            "total_machines": len(self.machines),
            "machine_availability_pct": machine_availability,
            "total_downtime_hours": total_downtime,
            "total_inspected": inspected_total,
            "defective_products": total_defective,
            "defect_rate_pct": defect_rate_pct,
            "quality_rate_pct": quality_rate_pct,
            "total_stock_units": total_stock_units,
            "total_stock_value": total_stock_value,
            "critical_stock_count": len(critical_materials) + len(out_of_stock_materials),
            "critical_material_names": [m.name for m in critical_materials],
            "out_of_stock_names": [m.name for m in out_of_stock_materials],
            "active_incidents_count": len(active_incidents),
            "total_material_cost": total_material_cost,
            "total_operating_cost": total_operating_cost,
            "total_defect_cost": total_defect_cost,
            "total_holding_cost": total_holding_cost,
            "total_shortage_cost": total_shortage_cost,
            "total_qc_cost": total_qc_cost,
            "total_maintenance_cost": total_maintenance_cost,
            "total_cost": total_cost,
            "factory_open": self.factory_open,
            "total_workers": len(self.workers),
            "idle_workers": len(self.workforce.idle_workers()),
            **logistics,
            "total_revenue": total_revenue,
            "contribution_margin": contribution_margin,
            "oee_availability_pct": oee_avail,
            "oee_performance_pct": oee_perf,
            "oee_quality_pct": oee_qual,
            "oee_score_pct": oee_score,
            "bottleneck_stage": bottleneck["stage_name"],
            "bottleneck_machine": bottleneck["machine_label"],
        }
