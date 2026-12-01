"""Inventory management, stock movements, critical alerts, and supplier deliveries.

Handles raw material stock updates, replenishment orders, supplier delivery
delays, and critical/out-of-stock warnings.
"""

from typing import Any, Dict, List, Optional

from app.data.models import (
    STOCK_STATUS_CRITICAL,
    STOCK_STATUS_OUT,
    Material,
    StockMovement,
)


class InventoryManager:
    """Manages factory raw material inventory and supplier deliveries."""

    def __init__(
        self, materials: List[Material], movements: List[StockMovement]
    ) -> None:
        self.materials = materials
        self.movements = movements

    def get_material(self, material_id: str) -> Material:
        """Return a material by ID or raise ValueError if missing."""
        for mat in self.materials:
            if mat.material_id == material_id:
                return mat
        raise ValueError(f"Malzeme bulunamadı: {material_id}")

    def list_materials_summary(self) -> List[Dict[str, Any]]:
        """Return structured inventory rows for UI tables and reports."""
        return [
            {
                "material_id": m.material_id,
                "name": m.name,
                "current_stock": round(m.current_stock, 2),
                "min_stock": round(m.min_stock, 2),
                "unit": m.unit,
                "unit_cost": m.unit_cost,
                "consumption_per_unit": m.consumption_per_unit,
                "stock_status": m.stock_status,
                "pending_delivery_qty": round(m.pending_delivery_qty, 2),
                "delivery_eta_hour": m.delivery_eta_hour,
                "delivery_delayed": m.delivery_delayed,
            }
            for m in self.materials
        ]

    def add_stock(
        self,
        material_id: str,
        quantity: float,
        hour: int,
        note: str = "Manuel stok girişi",
    ) -> Material:
        """Increase material stock immediately and log a stock movement."""
        if quantity <= 0:
            raise ValueError("Eklenecek stok miktarı 0'dan büyük olmalıdır.")

        mat = self.get_material(material_id)
        mat.current_stock = round(mat.current_stock + float(quantity), 2)
        self.movements.append(
            StockMovement(
                hour=hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=round(float(quantity), 2),
                movement_type="Stok Ekleme",
                note=note,
            )
        )
        return mat

    def set_stock_level(
        self,
        material_id: str,
        new_quantity: float,
        hour: int,
        note: str = "Stok seviyesi güncellemesi",
    ) -> Material:
        """Set exact stock quantity (e.g., for shortage simulation) and log delta."""
        if new_quantity < 0:
            raise ValueError("Stok miktarı negatif olamaz.")

        mat = self.get_material(material_id)
        delta = round(float(new_quantity) - mat.current_stock, 2)
        mat.current_stock = round(float(new_quantity), 2)
        self.movements.append(
            StockMovement(
                hour=hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=delta,
                movement_type="Stok Düzeltme",
                note=note,
            )
        )
        return mat

    def get_critical_materials(self) -> List[Material]:
        """Return all materials at or below minimum stock (including out-of-stock)."""
        return [
            m
            for m in self.materials
            if m.stock_status in (STOCK_STATUS_CRITICAL, STOCK_STATUS_OUT)
        ]

    def get_stock_warnings(self) -> List[str]:
        """Return human-readable Turkish warning messages for risky materials."""
        warnings: List[str] = []
        for mat in self.materials:
            if mat.stock_status == STOCK_STATUS_OUT:
                warnings.append(
                    f"TÜKENDİ: {mat.name} stoğu sıfırlandı! Üretim durabilir."
                )
            elif mat.stock_status == STOCK_STATUS_CRITICAL:
                warnings.append(
                    f"KRİTİK STOK: {mat.name} ({mat.current_stock:.0f} {mat.unit} / Min: {mat.min_stock:.0f})."
                )
            if mat.delivery_delayed and mat.delivery_eta_hour is not None:
                warnings.append(
                    f"TESLİMAT GECİKMESİ: {mat.name} ({mat.pending_delivery_qty:.0f} {mat.unit}) "
                    f"yeni tahmini varış: Saat {mat.delivery_eta_hour}."
                )
        return warnings

    def schedule_delivery(
        self,
        material_id: str,
        quantity: float,
        eta_hour: int,
        current_hour: int,
    ) -> Material:
        """Schedule an incoming supplier delivery for a future simulation hour."""
        if quantity <= 0:
            raise ValueError("Sipariş miktarı 0'dan büyük olmalıdır.")
        if eta_hour <= current_hour:
            raise ValueError("Teslimat saati mevcut saatten büyük olmalıdır.")

        mat = self.get_material(material_id)
        mat.pending_delivery_qty = round(mat.pending_delivery_qty + float(quantity), 2)
        mat.delivery_eta_hour = eta_hour
        mat.delivery_delayed = False
        return mat

    def simulate_supplier_delay(
        self,
        material_id: str,
        delay_hours: int,
        current_hour: int,
        default_order_qty: Optional[float] = None,
    ) -> Material:
        """Postpone an expected supplier delivery (or create a delayed pending order)."""
        if delay_hours <= 0:
            raise ValueError("Gecikme süresi en az 1 saat olmalıdır.")

        mat = self.get_material(material_id)
        if mat.pending_delivery_qty <= 0 or mat.delivery_eta_hour is None:
            qty = (
                float(default_order_qty)
                if default_order_qty is not None
                else round(max(120.0, mat.min_stock * 2.0), 2)
            )
            mat.pending_delivery_qty = qty
            # Expected next hour originally, now pushed out by delay_hours
            mat.delivery_eta_hour = current_hour + 1 + int(delay_hours)
        else:
            mat.delivery_eta_hour += int(delay_hours)

        mat.delivery_delayed = True
        self.movements.append(
            StockMovement(
                hour=current_hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=0.0,
                movement_type="Teslimat Gecikmesi",
                note=(
                    f"{mat.pending_delivery_qty:.0f} {mat.unit} teslimat "
                    f"{delay_hours} saat gecikti (Yeni varış: Saat {mat.delivery_eta_hour})"
                ),
            )
        )
        return mat

    def process_arriving_deliveries(self, current_hour: int) -> List[str]:
        """Receive any pending supplier deliveries whose ETA has been reached."""
        arrivals: List[str] = []
        for mat in self.materials:
            if (
                mat.pending_delivery_qty > 0
                and mat.delivery_eta_hour is not None
                and current_hour >= mat.delivery_eta_hour
            ):
                received = mat.pending_delivery_qty
                mat.current_stock = round(mat.current_stock + received, 2)
                mat.pending_delivery_qty = 0.0
                mat.delivery_eta_hour = None
                mat.delivery_delayed = False
                self.movements.append(
                    StockMovement(
                        hour=current_hour,
                        material_id=mat.material_id,
                        material_name=mat.name,
                        change_qty=received,
                        movement_type="Tedarik Teslimatı",
                        note=f"Saat {current_hour}: Tedarikçi teslimatı stoğa alındı",
                    )
                )
                arrivals.append(f"{mat.name}: +{received:.0f} {mat.unit} teslim alındı.")
        return arrivals

    def get_recent_movements(self, limit: int = 50) -> List[StockMovement]:
        """Return recent stock movements ordered newest first."""
        return list(reversed(self.movements[-limit:]))
