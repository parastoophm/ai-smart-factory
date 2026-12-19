"""Initial factory configuration and industrial engineering assumptions.

NOT: Bu modüldeki kapasite, işlem süresi, hammadde tüketimi, tedarik süresi ve
maliyet değerleri gerçek endüstriyel ölçüm değildir; eğitim ve simülasyon
amaçlı basitleştirilmiş Endüstri Mühendisliği varsayımlarıdır (VARSAYIM).
"""

from typing import Dict, List

from app.data.models import (
    MACHINE_STATUS_RUNNING,
    CustomerOrder,
    Machine,
    Material,
    ProductionStage,
    SimulationSettings,
    Supplier,
)


# VARSAYIM: Fabrika 8 saatlik tek vardiya düzeninde, haftada 6 gün, 1 montaj hattıyla
# çalışır ve günlük hedef 480 adettir (saatlik nominal hat kapasitesi: 60 adet/saat).
DEFAULT_SETTINGS_CONFIG: Dict[str, object] = {
    "factory_name": "Akıllı Otomotiv Parça Montaj Fabrikası",
    "product_name": "Otomobil Koltuk Mekanizması",
    "current_hour": 0,
    "daily_target": 480,
    "shift_hours": 8,
    "num_shifts": 1,
    "working_days_per_week": 6,
    "num_production_lines": 1,
    "configured_hourly_capacity": 60.0,
    "initial_production_qty": 0,
    "storage_capacity": 15000.0,
    "speed_multiplier": 1.0,
    "normal_delivery_time_hours": 2,
    "supplier_delay_hours": 3,
    "supplier_reliability": 0.92,
    "ordering_cost": 500.0,
    "min_order_qty": 50.0,
    "max_order_qty": 2500.0,
    "base_defect_rate": 0.025,  # VARSAYIM: Normal koşullarda %2.5 hata oranı
    "inspection_level": 1.0,
    "inspection_capacity_per_hour": 80.0,
    "rework_rate": 0.60,
    "scrap_rate": 0.40,
    "defect_unit_cost": 180.0,  # VARSAYIM: Hurda/hatalı ürün başına 180 TL ek maliyet
    "rework_unit_cost": 95.0,   # VARSAYIM: Yeniden işleme birim maliyeti 95 TL
    "qc_hourly_cost": 250.0,    # VARSAYIM: Saatlik kalite kontrol sabit maliyeti
    "unit_selling_price": 1450.0,  # VARSAYIM: Ürün başı satış geliri (marj hesabı için)
    "simulation_tick_ms": 1500,
    "random_seed": 42,
}


def create_initial_settings() -> SimulationSettings:
    """Create a fresh SimulationSettings instance with default assumptions."""
    return SimulationSettings(**DEFAULT_SETTINGS_CONFIG)  # type: ignore[arg-type]


def create_initial_stages() -> List[ProductionStage]:
    """Create the 6 sequential production stages for seat mechanism assembly."""
    return [
        ProductionStage(
            stage_id="STG-01",
            order_index=1,
            name="Hammadde Kabul",
            capacity_per_hour=90.0,
            processing_time_min=0.67,
            status=MACHINE_STATUS_RUNNING,
        ),
        ProductionStage(
            stage_id="STG-02",
            order_index=2,
            name="Parça Hazırlama",
            capacity_per_hour=70.0,
            processing_time_min=0.86,
            status=MACHINE_STATUS_RUNNING,
        ),
        ProductionStage(
            stage_id="STG-03",
            order_index=3,
            name="Mekanik Montaj",
            capacity_per_hour=60.0,  # VARSAYIM: Darboğaz istasyon (60 adet/saat)
            processing_time_min=1.00,
            status=MACHINE_STATUS_RUNNING,
        ),
        ProductionStage(
            stage_id="STG-04",
            order_index=4,
            name="Kalite Kontrol",
            capacity_per_hour=65.0,
            processing_time_min=0.92,
            status=MACHINE_STATUS_RUNNING,
        ),
        ProductionStage(
            stage_id="STG-05",
            order_index=5,
            name="Paketleme",
            capacity_per_hour=75.0,
            processing_time_min=0.80,
            status=MACHINE_STATUS_RUNNING,
        ),
        ProductionStage(
            stage_id="STG-06",
            order_index=6,
            name="Mamül Deposu",
            capacity_per_hour=100.0,
            processing_time_min=0.60,
            status=MACHINE_STATUS_RUNNING,
        ),
    ]


def create_initial_machines() -> List[Machine]:
    """Create the 5 core virtual machines on the assembly line."""
    return [
        Machine(
            machine_id="MAK-01",
            name="Parça Hazırlama Makinesi",
            stage_id="STG-02",
            status=MACHINE_STATUS_RUNNING,
            capacity_per_hour=70.0,
            current_utilization=85.7,
            operating_hours=0.0,
            downtime_hours=0.0,
            maintenance_status="Normal",
            hourly_operating_cost=180.0,
            processing_time_min=0.86,
            operating_speed=1.0,
            failure_probability=0.0,
            avg_repair_hours=2,
            maintenance_duration_hours=1,
            maintenance_interval_hours=0,
        ),
        Machine(
            machine_id="MAK-02",
            name="Montaj Makinesi",
            stage_id="STG-03",
            status=MACHINE_STATUS_RUNNING,
            capacity_per_hour=60.0,
            current_utilization=100.0,
            operating_hours=0.0,
            downtime_hours=0.0,
            maintenance_status="Normal",
            hourly_operating_cost=240.0,
            processing_time_min=1.00,
            operating_speed=1.0,
            failure_probability=0.0,
            avg_repair_hours=2,
            maintenance_duration_hours=1,
            maintenance_interval_hours=0,
        ),
        Machine(
            machine_id="MAK-03",
            name="Sıkma ve Sabitleme Makinesi",
            stage_id="STG-03",
            status=MACHINE_STATUS_RUNNING,
            capacity_per_hour=65.0,
            current_utilization=92.3,
            operating_hours=0.0,
            downtime_hours=0.0,
            maintenance_status="Normal",
            hourly_operating_cost=190.0,
            processing_time_min=0.92,
            operating_speed=1.0,
            failure_probability=0.0,
            avg_repair_hours=2,
            maintenance_duration_hours=1,
            maintenance_interval_hours=0,
        ),
        Machine(
            machine_id="MAK-04",
            name="Kalite Kontrol İstasyonu",
            stage_id="STG-04",
            status=MACHINE_STATUS_RUNNING,
            capacity_per_hour=65.0,
            current_utilization=92.3,
            operating_hours=0.0,
            downtime_hours=0.0,
            maintenance_status="Normal",
            hourly_operating_cost=140.0,
            processing_time_min=0.92,
            operating_speed=1.0,
            failure_probability=0.0,
            avg_repair_hours=1,
            maintenance_duration_hours=1,
            maintenance_interval_hours=0,
        ),
        Machine(
            machine_id="MAK-05",
            name="Paketleme Makinesi",
            stage_id="STG-05",
            status=MACHINE_STATUS_RUNNING,
            capacity_per_hour=75.0,
            current_utilization=80.0,
            operating_hours=0.0,
            downtime_hours=0.0,
            maintenance_status="Normal",
            hourly_operating_cost=120.0,
            processing_time_min=0.80,
            operating_speed=1.0,
            failure_probability=0.0,
            avg_repair_hours=1,
            maintenance_duration_hours=1,
            maintenance_interval_hours=0,
        ),
    ]


def create_initial_materials() -> List[Material]:
    """Create initial raw material inventory based on the seat mechanism BOM."""
    return [
        Material(
            material_id="MAT-01",
            name="Metal iskelet",
            current_stock=600.0,
            min_stock=150.0,
            unit="adet",
            unit_cost=450.0,
            consumption_per_unit=1.0,
            safety_stock=120.0,
            reorder_point=240.0,
            max_stock=2500.0,
            holding_cost_per_unit_hour=0.25,
            shortage_cost_per_unit=150.0,
        ),
        Material(
            material_id="MAT-02",
            name="Ayar mekanizması",
            current_stock=650.0,
            min_stock=150.0,
            unit="adet",
            unit_cost=320.0,
            consumption_per_unit=1.0,
            safety_stock=120.0,
            reorder_point=240.0,
            max_stock=2500.0,
            holding_cost_per_unit_hour=0.20,
            shortage_cost_per_unit=130.0,
        ),
        Material(
            material_id="MAT-03",
            name="Cıvata ve vidalar",
            current_stock=5500.0,
            min_stock=1200.0,
            unit="adet",
            unit_cost=5.0,
            consumption_per_unit=8.0,
            safety_stock=960.0,
            reorder_point=1920.0,
            max_stock=15000.0,
            holding_cost_per_unit_hour=0.01,
            shortage_cost_per_unit=25.0,
        ),
        Material(
            material_id="MAT-04",
            name="Bağlantı parçaları",
            current_stock=2600.0,
            min_stock=600.0,
            unit="adet",
            unit_cost=25.0,
            consumption_per_unit=4.0,
            safety_stock=480.0,
            reorder_point=960.0,
            max_stock=8000.0,
            holding_cost_per_unit_hour=0.03,
            shortage_cost_per_unit=60.0,
        ),
        Material(
            material_id="MAT-05",
            name="Ambalaj malzemesi",
            current_stock=700.0,
            min_stock=150.0,
            unit="adet",
            unit_cost=35.0,
            consumption_per_unit=1.0,
            safety_stock=120.0,
            reorder_point=240.0,
            max_stock=3000.0,
            holding_cost_per_unit_hour=0.04,
            shortage_cost_per_unit=40.0,
        ),
    ]


def create_initial_suppliers() -> List[Supplier]:
    """Create default automotive raw material suppliers."""
    return [
        Supplier(
            supplier_id="TED-01",
            name="Anadolu Metal ve İskelet A.Ş.",
            reliability=0.95,
            normal_lead_time_hours=2,
            delay_duration_hours=2,
            unit_price_multiplier=1.0,
        ),
        Supplier(
            supplier_id="TED-02",
            name="Marmara Mekanik Parça Ltd.",
            reliability=0.88,
            normal_lead_time_hours=2,
            delay_duration_hours=3,
            unit_price_multiplier=0.96,
        ),
        Supplier(
            supplier_id="TED-03",
            name="Ege Bağlantı ve Ambalaj San.",
            reliability=0.92,
            normal_lead_time_hours=1,
            delay_duration_hours=2,
            unit_price_multiplier=1.02,
        ),
    ]


def create_initial_orders() -> List[CustomerOrder]:
    """Create initial customer orders matching the 480-unit daily target."""
    return [
        CustomerOrder(
            order_id="SIP-101",
            customer_name="Anadolu Otomotiv A.Ş.",
            quantity=180,
            completed_quantity=0,
            is_urgent=True,
            due_hour=4,
        ),
        CustomerOrder(
            order_id="SIP-102",
            customer_name="Marmara Taşıt Koltuk Ltd.",
            quantity=160,
            completed_quantity=0,
            is_urgent=False,
            due_hour=6,
        ),
        CustomerOrder(
            order_id="SIP-103",
            customer_name="Bursa Yan Sanayi A.Ş.",
            quantity=140,
            completed_quantity=0,
            is_urgent=False,
            due_hour=8,
        ),
    ]
