"""Inventory management, CRUD, ROP/safety stock KPIs, and movements.

Handles raw material editing, creation, safe deletion, reorder point (ROP)
calculations, holding/shortage costs, and critical/low-stock warnings.
"""

from typing import Any, Dict, List, Optional

from app.data.models import (
    STOCK_STATUS_CRITICAL,
    STOCK_STATUS_LOW,
    STOCK_STATUS_ORDERED,
    STOCK_STATUS_OUT,
    CustomerOrder,
    HourlyProductionRecord,
    Material,
    StockMovement,
)


def calculate_reorder_point(
    avg_hourly_demand: float, lead_time_hours: int, safety_stock: float
) -> float:
    """Calculate Reorder Point: ROP = Average Demand * Lead Time + Safety Stock."""
    return round(max(0.0, avg_hourly_demand * max(0, lead_time_hours) + safety_stock), 2)


class InventoryManager:
    """Manages factory raw material inventory, CRUD, KPIs, and supplier deliveries."""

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
                "safety_stock": round(m.safety_stock, 2),
                "reorder_point": round(m.reorder_point, 2),
                "max_stock": round(m.max_stock, 2),
                "unit": m.unit,
                "unit_cost": m.unit_cost,
                "stock_value": round(m.current_stock * m.unit_cost, 2),
                "consumption_per_unit": m.consumption_per_unit,
                "holding_cost_per_unit_hour": m.holding_cost_per_unit_hour,
                "shortage_cost_per_unit": m.shortage_cost_per_unit,
                "stock_status": m.stock_status,
                "pending_delivery_qty": round(m.pending_delivery_qty, 2),
                "delivery_eta_hour": m.delivery_eta_hour,
                "delivery_delayed": m.delivery_delayed,
            }
            for m in self.materials
        ]

    def add_material(
        self,
        material_id: str,
        name: str,
        current_stock: float,
        min_stock: float,
        safety_stock: float,
        reorder_point: float,
        max_stock: float,
        unit: str,
        unit_cost: float,
        consumption_per_unit: float,
        hour: int = 0,
        holding_cost_per_unit_hour: float = 0.10,
        shortage_cost_per_unit: float = 100.0,
    ) -> Material:
        """Create a new raw material and log its initial stock entry."""
        code = material_id.strip().upper()
        clean_name = name.strip()
        clean_unit = unit.strip() or "adet"
        if not code:
            raise ValueError("Malzeme kodu boş olamaz.")
        if any(m.material_id == code for m in self.materials):
            raise ValueError(f"Bu malzeme kodu zaten mevcut: {code}")
        if not clean_name:
            raise ValueError("Malzeme adı boş olamaz.")
        if current_stock < 0 or min_stock < 0 or safety_stock < 0 or reorder_point < 0:
            raise ValueError("Stok değerleri negatif olamaz.")
        if max_stock < max(current_stock, min_stock, 1.0):
            raise ValueError("Maksimum stok, mevcut ve minimum stoktan küçük olamaz.")
        if unit_cost < 0 or consumption_per_unit < 0:
            raise ValueError("Birim maliyet ve tüketim katsayısı negatif olamaz.")

        mat = Material(
            material_id=code,
            name=clean_name,
            current_stock=round(float(current_stock), 2),
            min_stock=round(float(min_stock), 2),
            unit=clean_unit,
            unit_cost=round(float(unit_cost), 2),
            consumption_per_unit=round(float(consumption_per_unit), 3),
            safety_stock=round(float(safety_stock), 2),
            reorder_point=round(float(reorder_point), 2),
            max_stock=round(float(max_stock), 2),
            holding_cost_per_unit_hour=round(float(holding_cost_per_unit_hour), 4),
            shortage_cost_per_unit=round(float(shortage_cost_per_unit), 2),
        )
        self.materials.append(mat)
        self.movements.append(
            StockMovement(
                hour=hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=mat.current_stock,
                movement_type="Yeni Malzeme Tanımı",
                note=f"Yeni malzeme eklendi ({mat.current_stock:.0f} {mat.unit})",
            )
        )
        return mat

    def edit_material(
        self,
        original_material_id: str,
        new_material_id: str,
        name: str,
        current_stock: float,
        min_stock: float,
        safety_stock: float,
        reorder_point: float,
        max_stock: float,
        unit: str,
        unit_cost: float,
        consumption_per_unit: float,
        hour: int = 0,
    ) -> Material:
        """Edit an existing raw material's properties and log any stock delta."""
        mat = self.get_material(original_material_id)
        new_code = new_material_id.strip().upper()
        clean_name = name.strip()
        if not new_code or not clean_name:
            raise ValueError("Malzeme kodu ve adı boş olamaz.")
        if new_code != original_material_id and any(
            m.material_id == new_code for m in self.materials
        ):
            raise ValueError(f"Malzeme kodu çakışıyor: {new_code}")
        if current_stock < 0 or min_stock < 0 or safety_stock < 0 or reorder_point < 0:
            raise ValueError("Stok değerleri negatif olamaz.")
        if max_stock < max(min_stock, 1.0):
            raise ValueError("Maksimum stok geçersiz.")
        if unit_cost < 0 or consumption_per_unit < 0:
            raise ValueError("Maliyet ve tüketim negatif olamaz.")

        delta = round(float(current_stock) - mat.current_stock, 2)
        mat.material_id = new_code
        mat.name = clean_name
        mat.current_stock = round(float(current_stock), 2)
        mat.min_stock = round(float(min_stock), 2)
        mat.safety_stock = round(float(safety_stock), 2)
        mat.reorder_point = round(float(reorder_point), 2)
        mat.max_stock = round(float(max_stock), 2)
        mat.unit = unit.strip() or "adet"
        mat.unit_cost = round(float(unit_cost), 2)
        mat.consumption_per_unit = round(float(consumption_per_unit), 3)

        if abs(delta) > 0.001:
            self.movements.append(
                StockMovement(
                    hour=hour,
                    material_id=mat.material_id,
                    material_name=mat.name,
                    change_qty=delta,
                    movement_type="Stok Düzeltme",
                    note=f"Malzeme düzenleme ile stok güncellendi ({mat.current_stock:.0f} {mat.unit})",
                )
            )
        return mat

    def delete_material(
        self,
        material_id: str,
        orders: Optional[List[CustomerOrder]] = None,
        hour: int = 0,
    ) -> str:
        """Delete a material safely; block deletion if required by active orders."""
        mat = self.get_material(material_id)
        has_open_orders = any(not o.is_completed for o in (orders or []))
        if has_open_orders and mat.consumption_per_unit > 0:
            raise ValueError(
                f"{mat.name} ({mat.material_id}) aktif üretim siparişlerinde kullanılıyor. "
                "Silmek için önce tüketim katsayısını 0 yapın veya siparişleri tamamlayın."
            )
        self.materials.remove(mat)
        self.movements.append(
            StockMovement(
                hour=hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=-mat.current_stock,
                movement_type="Malzeme Silme",
                note=f"{mat.name} envanterden kaldırıldı.",
            )
        )
        return mat.name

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
        """Return all materials at or below minimum/low-stock thresholds."""
        return [
            m
            for m in self.materials
            if m.stock_status
            in (STOCK_STATUS_CRITICAL, STOCK_STATUS_OUT, STOCK_STATUS_LOW, STOCK_STATUS_ORDERED)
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
            elif mat.stock_status == STOCK_STATUS_LOW:
                warnings.append(
                    f"DÜŞÜK STOK (ROP): {mat.name} yeniden sipariş noktasına ({mat.reorder_point:.0f}) ulaştı."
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
        """Receive any pending standalone deliveries whose ETA has been reached."""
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

    def calculate_inventory_kpis(
        self,
        production_records: List[HourlyProductionRecord],
        storage_capacity: float,
    ) -> Dict[str, Any]:
        """Compute inventory valuation, turnover, holding & shortage costs."""
        total_value = round(sum(m.current_stock * m.unit_cost for m in self.materials), 2)
        total_units = round(sum(m.current_stock for m in self.materials), 1)
        avg_stock_level = round(total_units / max(1, len(self.materials)), 1)
        consumed_cost = sum(r.material_cost for r in production_records)
        turnover = round(consumed_cost / max(1.0, total_value), 2) if total_value > 0 else 0.0
        total_holding_cost = round(sum(r.holding_cost for r in production_records), 2)
        total_shortage_cost = round(sum(r.shortage_cost for r in production_records), 2)
        total_consumed_units = round(
            sum(
                abs(mv.change_qty)
                for mv in self.movements
                if mv.movement_type == "Üretim Tüketimi"
            ),
            1,
        )
        storage_pct = round(min(100.0, (total_units / max(1.0, storage_capacity)) * 100.0), 1)

        return {
            "total_stock_value": total_value,
            "critical_count": len(
                [
                    m
                    for m in self.materials
                    if m.stock_status in (STOCK_STATUS_CRITICAL, STOCK_STATUS_OUT)
                ]
            ),
            "low_count": len(
                [m for m in self.materials if m.stock_status == STOCK_STATUS_LOW]
            ),
            "total_materials_count": len(self.materials),
            "total_consumed_units": total_consumed_units,
            "avg_stock_level": avg_stock_level,
            "inventory_turnover": turnover,
            "total_holding_cost": total_holding_cost,
            "total_shortage_cost": total_shortage_cost,
            "storage_utilization_pct": storage_pct,
        }

    def get_recent_movements(self, limit: int = 50) -> List[StockMovement]:
        """Return recent stock movements ordered newest first."""
        return list(reversed(self.movements[-limit:]))
