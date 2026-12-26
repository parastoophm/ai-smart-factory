"""Mamül deposu ve sevkiyat.

Depo stoğu HER ZAMAN kayıtlardan hesaplanır (ayrı bir sayaç tutulmaz), böylece
tablolar arasında tutarsızlık olamaz:

    stok = başlangıç stoğu + (şimdiye kadar KABUL edilen üretim)
           - (iptal edilmemiş sevkiyatlar) - (elle yapılan depo çıkışları)

Gelir hesabı eskisi gibi ÜRETİM anında yapılır; sevkiyat yalnızca stok hareketi ve
ek bir nakliye maliyeti oluşturur.
"""

from typing import Dict, List

from app.data.models_ext import (
    SHIPMENT_CANCELLED, SHIPMENT_DELIVERED, SHIPMENT_IN_TRANSIT,
    Destination, FinishedGoodsWithdrawal, Shipment,
)

MAX_QUANTITY = 1_000_000
MAX_TRANSIT_HOURS = 240
MAX_COST_PER_UNIT = 100_000.0


def default_destinations() -> List[Destination]:
    return [
        Destination("HDF-01", "Bursa Montaj Fabrikası", 6, 8.0),
        Destination("HDF-02", "Kocaeli Otomotiv Tesisi", 4, 6.0),
        Destination("HDF-03", "İzmir Yedek Parça Merkezi", 10, 12.0),
    ]


class LogisticsManager:
    def __init__(self, destinations: List[Destination], shipments: List[Shipment],
                 withdrawals: List[FinishedGoodsWithdrawal], production_records: list, settings) -> None:
        self.destinations = destinations
        self.shipments = shipments
        self.withdrawals = withdrawals
        self.production_records = production_records
        self.settings = settings

    # ------------------------------------------------------------ stok
    def shipped_units(self) -> int:
        return sum(s.quantity for s in self.shipments if s.status != SHIPMENT_CANCELLED)

    def withdrawn_units(self) -> int:
        return sum(w.quantity for w in self.withdrawals)

    def produced_good_units(self) -> int:
        return sum(r.accepted_output for r in self.production_records)

    def stock(self) -> int:
        return (int(self.settings.initial_production_qty) + self.produced_good_units()
                - self.shipped_units() - self.withdrawn_units())

    def total_shipping_cost(self) -> float:
        return round(sum(s.shipping_cost for s in self.shipments if s.status != SHIPMENT_CANCELLED), 2)

    def summary(self, capacity: float) -> Dict[str, float]:
        in_transit = [s for s in self.shipments if s.status == SHIPMENT_IN_TRANSIT]
        stock = self.stock()
        return {
            "finished_goods_stock": stock,
            "finished_goods_capacity": capacity,
            "finished_goods_fill_pct": round(100.0 * stock / capacity, 1) if capacity > 0 else 0.0,
            "units_in_transit": sum(s.quantity for s in in_transit),
            "shipments_in_transit": len(in_transit),
            "units_delivered": sum(s.quantity for s in self.shipments if s.status == SHIPMENT_DELIVERED),
            "units_withdrawn": self.withdrawn_units(),
            "total_logistics_cost": self.total_shipping_cost(),
        }

    # -------------------------------------------------------- hedefler
    def _destination(self, destination_id: str) -> Destination:
        for d in self.destinations:
            if d.destination_id == destination_id:
                return d
        raise ValueError(f"Hedef bulunamadı: {destination_id}")

    @staticmethod
    def _check_destination_values(name: str, transit_hours: int, cost_per_unit: float) -> str:
        clean = (name or "").strip()
        if not clean or len(clean) > 60:
            raise ValueError("Hedef adı boş olamaz ve 60 karakteri geçemez.")
        if not isinstance(transit_hours, int) or isinstance(transit_hours, bool) or not 1 <= transit_hours <= MAX_TRANSIT_HOURS:
            raise ValueError(f"Taşıma süresi 1 ile {MAX_TRANSIT_HOURS} saat arasında tam sayı olmalıdır.")
        if (not isinstance(cost_per_unit, (int, float)) or cost_per_unit != cost_per_unit
                or not 0 <= cost_per_unit <= MAX_COST_PER_UNIT):
            raise ValueError("Birim nakliye maliyeti 0 ile 100000 TL arasında olmalıdır.")
        return clean

    def add_destination(self, name: str, transit_hours: int, cost_per_unit: float) -> Destination:
        clean = self._check_destination_values(name, transit_hours, cost_per_unit)
        number = 1 + max((int(d.destination_id.split("-")[1]) for d in self.destinations
                          if d.destination_id.startswith("HDF-") and d.destination_id.split("-")[1].isdigit()), default=0)
        dest = Destination(f"HDF-{number:02d}", clean, transit_hours, float(cost_per_unit))
        self.destinations.append(dest)
        return dest

    def edit_destination(self, destination_id: str, name: str, transit_hours: int, cost_per_unit: float) -> Destination:
        dest = self._destination(destination_id)
        dest.name = self._check_destination_values(name, transit_hours, cost_per_unit)
        dest.transit_hours = transit_hours
        dest.cost_per_unit = float(cost_per_unit)
        return dest

    def delete_destination(self, destination_id: str) -> None:
        dest = self._destination(destination_id)
        if any(s.destination_id == destination_id and s.status == SHIPMENT_IN_TRANSIT for s in self.shipments):
            raise ValueError("Bu hedefe yolda sevkiyat var; önce teslim olmasını bekleyin veya iptal edin.")
        self.destinations.remove(dest)

    # ------------------------------------------------------- sevkiyat
    def create_shipment(self, destination_id: str, quantity: int, current_hour: int) -> Shipment:
        dest = self._destination(destination_id)
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0 or quantity > MAX_QUANTITY:
            raise ValueError("Sevkiyat miktarı pozitif bir tam sayı olmalıdır.")
        available = self.stock()
        if quantity > available:
            raise ValueError(f"Depoda yeterli ürün yok. Mevcut stok: {available} adet.")
        number = 1 + len(self.shipments)
        shipment = Shipment(
            shipment_id=f"SVK-{number:03d}", destination_id=dest.destination_id, destination_name=dest.name,
            quantity=quantity, created_hour=current_hour, arrival_hour=current_hour + dest.transit_hours,
            status=SHIPMENT_IN_TRANSIT, shipping_cost=round(quantity * dest.cost_per_unit, 2),
        )
        self.shipments.append(shipment)
        return shipment

    def cancel_shipment(self, shipment_id: str) -> Shipment:
        for s in self.shipments:
            if s.shipment_id == shipment_id:
                if s.status != SHIPMENT_IN_TRANSIT:
                    raise ValueError("Yalnızca yoldaki sevkiyat iptal edilebilir.")
                s.status = SHIPMENT_CANCELLED
                return s
        raise ValueError(f"Sevkiyat bulunamadı: {shipment_id}")

    def process_arrivals(self, current_hour: int) -> List[Shipment]:
        delivered = []
        for s in self.shipments:
            if s.status == SHIPMENT_IN_TRANSIT and current_hour >= s.arrival_hour:
                s.status = SHIPMENT_DELIVERED
                delivered.append(s)
        return delivered

    # ------------------------------------------------------ depo çıkışı
    def withdraw(self, quantity: int, reason: str, current_hour: int) -> FinishedGoodsWithdrawal:
        clean = (reason or "").strip()
        if not clean or len(clean) > 80:
            raise ValueError("Çıkış nedeni boş olamaz ve 80 karakteri geçemez.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0 or quantity > MAX_QUANTITY:
            raise ValueError("Çıkış miktarı pozitif bir tam sayı olmalıdır.")
        available = self.stock()
        if quantity > available:
            raise ValueError(f"Depoda yeterli ürün yok. Mevcut stok: {available} adet.")
        record = FinishedGoodsWithdrawal(f"CKS-{len(self.withdrawals) + 1:03d}", current_hour, quantity, clean)
        self.withdrawals.append(record)
        return record
