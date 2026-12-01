"""Data models for the AI Smart Factory Simulator.

All domain entities are defined as simple dataclasses with type hints so they
stay decoupled from the UI and easy to inspect, serialize, and test.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# Machine status constants (Turkish UI values)
MACHINE_STATUS_RUNNING = "Çalışıyor"
MACHINE_STATUS_FAILED = "Arızalı"
MACHINE_STATUS_MAINTENANCE = "Bakımda"
MACHINE_STATUS_IDLE = "Beklemede"

VALID_MACHINE_STATUSES = (
    MACHINE_STATUS_RUNNING,
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_MAINTENANCE,
    MACHINE_STATUS_IDLE,
)

# Stock status constants
STOCK_STATUS_OK = "Yeterli"
STOCK_STATUS_CRITICAL = "Kritik"
STOCK_STATUS_OUT = "Tükendi"

# Defect type constants
DEFECT_TYPES = (
    "Yanlış montaj",
    "Eksik parça",
    "Gevşek bağlantı",
    "Ölçü hatası",
)

# Incident status constants
INCIDENT_ACTIVE = "Aktif"
INCIDENT_RESOLVED = "Çözüldü"


@dataclass
class ProductionStage:
    """Represents one stage of the automotive seat assembly line."""

    stage_id: str
    order_index: int
    name: str
    capacity_per_hour: float
    processing_time_min: float
    status: str = MACHINE_STATUS_RUNNING


@dataclass
class Machine:
    """Represents a physical machine or workstation on the factory floor."""

    machine_id: str
    name: str
    stage_id: str
    status: str
    capacity_per_hour: float
    current_utilization: float = 0.0
    operating_hours: float = 0.0
    downtime_hours: float = 0.0
    maintenance_status: str = "Normal"
    scheduled_maintenance_hour: Optional[int] = None
    hourly_operating_cost: float = 150.0


@dataclass
class Material:
    """Represents a raw material or component in factory inventory."""

    material_id: str
    name: str
    current_stock: float
    min_stock: float
    unit: str
    unit_cost: float
    consumption_per_unit: float
    pending_delivery_qty: float = 0.0
    delivery_eta_hour: Optional[int] = None
    delivery_delayed: bool = False

    @property
    def stock_status(self) -> str:
        """Compute stock status from current and minimum stock thresholds."""
        if self.current_stock <= 0:
            return STOCK_STATUS_OUT
        if self.current_stock <= self.min_stock:
            return STOCK_STATUS_CRITICAL
        return STOCK_STATUS_OK


@dataclass
class CustomerOrder:
    """Represents a customer order for Automotive Seat Assemblies."""

    order_id: str
    customer_name: str
    quantity: int
    completed_quantity: int = 0
    is_urgent: bool = False
    due_hour: int = 8

    @property
    def is_completed(self) -> bool:
        """Return True when the full order quantity has been produced."""
        return self.completed_quantity >= self.quantity


@dataclass
class Incident:
    """Represents an active or resolved factory problem/incident."""

    incident_id: str
    title: str
    incident_type: str
    start_hour: int
    affected_stage: str
    status: str = INCIDENT_ACTIVE
    resolution_hour: Optional[int] = None
    details: str = ""


@dataclass
class HourlyProductionRecord:
    """Stores calculated production, quality, and cost metrics for one hour."""

    hour: int
    planned_output: int
    actual_output: int
    accepted_output: int
    defective_output: int
    downtime_hours: float
    machine_availability: float
    material_cost: float
    operating_cost: float
    defect_cost: float
    bottleneck_reason: str = ""


@dataclass
class StockMovement:
    """Logs every inventory addition, consumption, or supplier delivery."""

    hour: int
    material_id: str
    material_name: str
    change_qty: float
    movement_type: str
    note: str = ""


@dataclass
class QualityRecord:
    """Stores hourly inspection counts and breakdown by defect category."""

    hour: int
    inspected_count: int
    accepted_count: int
    defective_count: int
    defect_breakdown: Dict[str, int] = field(default_factory=dict)


@dataclass
class DecisionRecord:
    """Captures factory KPIs before and after a management decision."""

    decision_id: str
    hour: int
    decision_name: str
    description: str
    before_metrics: Dict[str, float]
    after_metrics: Dict[str, float]


@dataclass
class SimulationSettings:
    """Configurable factory and simulation parameters."""

    factory_name: str = "Akıllı Otomotiv Parça Montaj Fabrikası"
    product_name: str = "Otomobil Koltuk Mekanizması"
    current_hour: int = 0
    daily_target: int = 480
    shift_hours: int = 8
    speed_multiplier: float = 1.0
    base_defect_rate: float = 0.025
    inspection_level: float = 1.0
    defect_unit_cost: float = 180.0
    simulation_tick_ms: int = 1500
    random_seed: int = 42
