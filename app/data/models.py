"""Data models for the AI Smart Factory Simulator.

All domain entities are defined as simple dataclasses with type hints so they
stay decoupled from the UI and easy to inspect, serialize, and test.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# Machine status constants (Turkish UI values)
MACHINE_STATUS_RUNNING = "Çalışıyor"
MACHINE_STATUS_EMPTY = "Boşta"
MACHINE_STATUS_FAILED = "Arızalı"
MACHINE_STATUS_MAINTENANCE = "Bakımda"
MACHINE_STATUS_IDLE = "Beklemede"

VALID_MACHINE_STATUSES = (
    MACHINE_STATUS_RUNNING,
    MACHINE_STATUS_EMPTY,
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_MAINTENANCE,
    MACHINE_STATUS_IDLE,
)

# Stock status constants
STOCK_STATUS_OK = "Yeterli"
STOCK_STATUS_LOW = "Düşük Stok"
STOCK_STATUS_CRITICAL = "Kritik"
STOCK_STATUS_OUT = "Tükendi"
STOCK_STATUS_ORDERED = "Sipariş Verildi"

# Purchase Order status constants
PO_STATUS_DRAFT = "Taslak"
PO_STATUS_PENDING = "Onay Bekliyor"
PO_STATUS_ORDERED = "Sipariş Verildi"
PO_STATUS_IN_TRANSIT = "Yolda"
PO_STATUS_PARTIAL = "Kısmi Teslimat"
PO_STATUS_DELIVERED = "Teslim Edildi"
PO_STATUS_DELAYED = "Gecikti"
PO_STATUS_CANCELLED = "İptal Edildi"

VALID_PO_STATUSES = (
    PO_STATUS_DRAFT,
    PO_STATUS_PENDING,
    PO_STATUS_ORDERED,
    PO_STATUS_IN_TRANSIT,
    PO_STATUS_PARTIAL,
    PO_STATUS_DELIVERED,
    PO_STATUS_DELAYED,
    PO_STATUS_CANCELLED,
)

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
    processing_time_min: float = 1.0
    operating_speed: float = 1.0
    failure_probability: float = 0.0
    avg_repair_hours: int = 2
    maintenance_duration_hours: int = 1
    maintenance_interval_hours: int = 0
    repair_remaining_hours: int = 0
    maintenance_remaining_hours: int = 0
    breakdown_count: int = 0
    maintenance_cost_total: float = 0.0
    # Çalışan ve paralel makine desteği (ek durum, ayrı tabloda saklanır)
    required_operators: int = 0            # 0 = operatör şartı yok
    staffing_factor: float = 1.0           # atanan / gereken (en çok 1.0); çalışan modülü günceller
    parallel_of: Optional[str] = None      # doluysa: bu makine, adı geçen makineyle PARALEL çalışır
    repair_distribution: str = "Sabit"      # rastgele arızada onarım süresi dağılımı: Sabit / Üstel / Üçgen
    auto_repair_hour: Optional[int] = None  # rastgele arıza sonrası otomatik onarımın bitiş saati

    @property
    def effective_capacity(self) -> float:
        """Compute individual machine hourly capacity adjusted by operating speed and staffing."""
        return round(
            self.capacity_per_hour * max(0.1, self.operating_speed) * self.staffing_factor, 2
        )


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
    safety_stock: float = 100.0
    reorder_point: float = 220.0
    max_stock: float = 2000.0
    holding_cost_per_unit_hour: float = 0.15
    shortage_cost_per_unit: float = 120.0

    @property
    def stock_status(self) -> str:
        """Compute stock status from current stock, thresholds, and pending orders."""
        if self.current_stock <= 0:
            return STOCK_STATUS_OUT
        if self.current_stock <= self.min_stock:
            if self.pending_delivery_qty > 0:
                return STOCK_STATUS_ORDERED
            return STOCK_STATUS_CRITICAL
        if self.current_stock <= self.reorder_point:
            if self.pending_delivery_qty > 0:
                return STOCK_STATUS_ORDERED
            return STOCK_STATUS_LOW
        return STOCK_STATUS_OK


@dataclass
class Supplier:
    """Represents a raw material supplier with delivery performance metrics."""

    supplier_id: str
    name: str
    reliability: float = 0.92
    normal_lead_time_hours: int = 2
    delay_duration_hours: int = 2
    unit_price_multiplier: float = 1.0
    total_orders: int = 0
    delivered_orders: int = 0
    on_time_deliveries: int = 0
    total_delivery_hours: float = 0.0
    total_spend: float = 0.0

    @property
    def avg_delivery_time(self) -> float:
        """Average actual delivery lead time in hours."""
        if self.delivered_orders <= 0:
            return float(self.normal_lead_time_hours)
        return round(self.total_delivery_hours / self.delivered_orders, 2)

    @property
    def on_time_rate_pct(self) -> float:
        """On-time delivery percentage across completed purchase orders."""
        if self.delivered_orders <= 0:
            return round(self.reliability * 100.0, 1)
        return round((self.on_time_deliveries / self.delivered_orders) * 100.0, 1)

    @property
    def avg_purchase_cost(self) -> float:
        """Average order spend in TL."""
        if self.delivered_orders <= 0:
            return 0.0
        return round(self.total_spend / self.delivered_orders, 2)


@dataclass
class PurchaseOrder:
    """Represents a formal procurement purchase order."""

    po_id: str
    supplier_id: str
    supplier_name: str
    material_id: str
    material_name: str
    quantity: float
    received_quantity: float = 0.0
    unit_cost: float = 0.0
    total_cost: float = 0.0
    ordering_cost: float = 0.0
    order_hour: int = 0
    expected_hour: int = 2
    actual_delivery_hour: Optional[int] = None
    status: str = PO_STATUS_ORDERED
    inventory_updated: bool = False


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
    """Stores calculated production, quality, OEE, and cost metrics for one hour."""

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
    theoretical_capacity: float = 60.0
    available_capacity: float = 60.0
    oee_availability: float = 100.0
    oee_performance: float = 100.0
    oee_quality: float = 100.0
    oee_score: float = 100.0
    rework_count: int = 0
    scrap_count: int = 0
    holding_cost: float = 0.0
    shortage_cost: float = 0.0
    maintenance_cost: float = 0.0
    revenue: float = 0.0
    bottleneck_stage: str = "Mekanik Montaj"
    bottleneck_machine: str = "MAK-02"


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
    rework_count: int = 0
    scrap_count: int = 0
    rework_cost: float = 0.0
    scrap_cost: float = 0.0
    qc_cost: float = 0.0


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
class ScenarioConfig:
    """Parameter overrides for an isolated what-if scenario run."""

    scenario_id: str
    name: str
    description: str = ""
    simulation_hours: int = 8
    capacity_multiplier: float = 1.0
    consumption_multiplier: float = 1.0
    supplier_lead_time_hours: int = 2
    defect_rate: float = 0.025
    safety_stock_multiplier: float = 1.0
    downtime_reduction_factor: float = 0.0


@dataclass
class ScenarioResult:
    """Saved outputs from running an isolated scenario simulation."""

    scenario_id: str
    name: str
    description: str
    simulation_hours: int
    total_production: int
    good_products: int
    defective_products: int
    total_production_cost: float
    inventory_cost: float
    downtime_hours: float
    on_time_delivery_pct: float
    oee_pct: float
    revenue: float
    contribution_margin: float
    config_summary: str = ""


@dataclass
class SimulationSettings:
    """Configurable central factory and simulation parameters (Single Source of Truth)."""

    factory_name: str = "Akıllı Otomotiv Parça Montaj Fabrikası"
    product_name: str = "Otomobil Koltuk Mekanizması"
    current_hour: int = 0
    daily_target: int = 480
    shift_hours: int = 8
    num_shifts: int = 1
    working_days_per_week: int = 6
    num_production_lines: int = 1
    configured_hourly_capacity: float = 60.0
    initial_production_qty: int = 0
    storage_capacity: float = 15000.0
    speed_multiplier: float = 1.0
    # Supplier global configuration
    normal_delivery_time_hours: int = 2
    supplier_delay_hours: int = 3
    supplier_reliability: float = 0.92
    ordering_cost: float = 500.0
    min_order_qty: float = 50.0
    max_order_qty: float = 2500.0
    # Quality configuration
    base_defect_rate: float = 0.025
    inspection_level: float = 1.0
    inspection_capacity_per_hour: float = 80.0
    rework_rate: float = 0.60
    scrap_rate: float = 0.40
    defect_unit_cost: float = 180.0
    rework_unit_cost: float = 95.0
    qc_hourly_cost: float = 250.0
    # Financial & timing assumptions
    unit_selling_price: float = 1450.0
    simulation_tick_ms: int = 1500
    random_seed: int = 42
