"""Initial factory configuration and industrial engineering assumptions.

NOT: Bu modüldeki kapasite, işlem süresi, hammadde tüketimi ve maliyet değerleri
gerçek endüstriyel ölçüm değildir; eğitim ve simülasyon amaçlı basitleştirilmiş
Endüstri Mühendisliği varsayımlarıdır (VARSAYIM).
"""

from typing import Dict, List

from app.data.models import (
    MACHINE_STATUS_RUNNING,
    CustomerOrder,
    Machine,
    Material,
    ProductionStage,
    SimulationSettings,
)


# VARSAYIM: Fabrika 8 saatlik tek vardiya düzeninde çalışır ve günlük hedef 480 adettir
# (saatlik nominal hat kapasitesi: 60 adet/saat).
DEFAULT_SETTINGS_CONFIG: Dict[str, object] = {
    "factory_name": "Akıllı Otomotiv Parça Montaj Fabrikası",
    "product_name": "Otomobil Koltuk Mekanizması",
    "current_hour": 0,
    "daily_target": 480,
    "shift_hours": 8,
    "speed_multiplier": 1.0,
    "base_defect_rate": 0.025,  # VARSAYIM: Normal koşullarda %2.5 hata oranı
    "inspection_level": 1.0,
    "defect_unit_cost": 180.0,  # VARSAYIM: Hatalı ürün başına 180 TL ek maliyet
    "simulation_tick_ms": 1500,
    "random_seed": 42,
}


def create_initial_settings() -> SimulationSettings:
    """Create a fresh SimulationSettings instance with default assumptions."""
    return SimulationSettings(**DEFAULT_SETTINGS_CONFIG)  # type: ignore[arg-type]


def create_initial_stages() -> List[ProductionStage]:
    """Create the 6 sequential production stages for seat mechanism assembly."""
    # VARSAYIM: Her istasyon için teorik saatlik kapasite ve parça başı işlem süresi.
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
    # VARSAYIM: Kapasite ve saatlik işletme maliyetleri simülasyon varsayımıdır.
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
        ),
    ]


def create_initial_materials() -> List[Material]:
    """Create initial raw material inventory based on the seat mechanism BOM."""
    # VARSAYIM: 1 adet Otomobil Koltuk Mekanizması için ürün ağacı (BOM) tüketimi
    # ve başlangıç stok miktarları yaklaşık 10 saatlik üretimi karşılayacak şekilde belirlenmiştir.
    return [
        Material(
            material_id="MAT-01",
            name="Metal iskelet",
            current_stock=600.0,
            min_stock=150.0,
            unit="adet",
            unit_cost=450.0,
            consumption_per_unit=1.0,
        ),
        Material(
            material_id="MAT-02",
            name="Ayar mekanizması",
            current_stock=650.0,
            min_stock=150.0,
            unit="adet",
            unit_cost=320.0,
            consumption_per_unit=1.0,
        ),
        Material(
            material_id="MAT-03",
            name="Cıvata ve vidalar",
            current_stock=5500.0,
            min_stock=1200.0,
            unit="adet",
            unit_cost=5.0,
            consumption_per_unit=8.0,
        ),
        Material(
            material_id="MAT-04",
            name="Bağlantı parçaları",
            current_stock=2600.0,
            min_stock=600.0,
            unit="adet",
            unit_cost=25.0,
            consumption_per_unit=4.0,
        ),
        Material(
            material_id="MAT-05",
            name="Ambalaj malzemesi",
            current_stock=700.0,
            min_stock=150.0,
            unit="adet",
            unit_cost=35.0,
            consumption_per_unit=1.0,
        ),
    ]


def create_initial_orders() -> List[CustomerOrder]:
    """Create initial customer orders matching the 480-unit daily target."""
    # VARSAYIM: Vardiya içi örnek müşteri siparişleri.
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
