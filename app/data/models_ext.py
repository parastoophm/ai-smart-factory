"""Yeni modüller için veri modelleri: çalışanlar, sevkiyat hedefleri, sevkiyatlar, depo çıkışları."""

from dataclasses import dataclass
from typing import Optional

SHIPMENT_IN_TRANSIT = "Yolda"
SHIPMENT_DELIVERED = "Teslim Edildi"
SHIPMENT_CANCELLED = "İptal"

FACTORY_CLOSED_REASON = "Fabrika kapalı"      # kapalı saatlerin üretim kaydındaki işareti
FACTORY_CLOSURE_INCIDENT = "Planlı Kapanış"


@dataclass
class Worker:
    """Bir çalışan. machine_id None ise 'boşta' havuzundadır."""

    worker_id: str
    name: str
    machine_id: Optional[str] = None
    hourly_wage: float = 160.0


@dataclass
class Destination:
    """Bitmiş ürünün gönderileceği kâr/müşteri fabrikası."""

    destination_id: str
    name: str
    transit_hours: int = 6
    cost_per_unit: float = 8.0


@dataclass
class Shipment:
    shipment_id: str
    destination_id: str
    destination_name: str
    quantity: int
    created_hour: int
    arrival_hour: int
    status: str = SHIPMENT_IN_TRANSIT
    shipping_cost: float = 0.0


@dataclass
class FinishedGoodsWithdrawal:
    """Mamül deposundan elle yapılan çıkış (numune, fire, düzeltme vb.)."""

    withdrawal_id: str
    hour: int
    quantity: int
    reason: str
