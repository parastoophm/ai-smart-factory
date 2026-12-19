"""Procurement management: suppliers, purchase orders, delays, and receipts.

Prevents duplicate inventory receipts via explicit `inventory_updated` flags
and tracks supplier lead time, on-time rate, reliability, and purchase spend.
"""

from typing import Any, Dict, List, Optional

from app.data.models import (
    PO_STATUS_CANCELLED,
    PO_STATUS_DELAYED,
    PO_STATUS_DELIVERED,
    PO_STATUS_DRAFT,
    PO_STATUS_IN_TRANSIT,
    PO_STATUS_ORDERED,
    PO_STATUS_PARTIAL,
    PO_STATUS_PENDING,
    Material,
    PurchaseOrder,
    SimulationSettings,
    StockMovement,
    Supplier,
)


class ProcurementManager:
    """Coordinates formal purchase orders and supplier KPI monitoring."""

    def __init__(
        self,
        suppliers: List[Supplier],
        purchase_orders: List[PurchaseOrder],
        materials: List[Material],
        movements: List[StockMovement],
        settings: SimulationSettings,
    ) -> None:
        self.suppliers = suppliers
        self.purchase_orders = purchase_orders
        self.materials = materials
        self.movements = movements
        self.settings = settings

    def get_supplier(self, supplier_id: str) -> Supplier:
        """Find a supplier by ID or raise ValueError."""
        for sup in self.suppliers:
            if sup.supplier_id == supplier_id:
                return sup
        raise ValueError(f"Tedarikçi bulunamadı: {supplier_id}")

    def get_material(self, material_id: str) -> Material:
        """Find a material by ID or raise ValueError."""
        for mat in self.materials:
            if mat.material_id == material_id:
                return mat
        raise ValueError(f"Malzeme bulunamadı: {material_id}")

    def get_order(self, po_id: str) -> PurchaseOrder:
        """Find a purchase order by ID or raise ValueError."""
        for po in self.purchase_orders:
            if po.po_id == po_id:
                return po
        raise ValueError(f"Satın alma siparişi bulunamadı: {po_id}")

    def create_purchase_order(
        self,
        supplier_id: str,
        material_id: str,
        quantity: float,
        current_hour: int,
        initial_status: str = PO_STATUS_ORDERED,
        custom_lead_time_hours: Optional[int] = None,
    ) -> PurchaseOrder:
        """Create a validated purchase order and update pending material info."""
        if quantity < self.settings.min_order_qty or quantity > self.settings.max_order_qty:
            raise ValueError(
                f"Sipariş miktarı {self.settings.min_order_qty:.0f} ile "
                f"{self.settings.max_order_qty:.0f} arasında olmalıdır."
            )
        sup = self.get_supplier(supplier_id)
        mat = self.get_material(material_id)

        lead_time = (
            int(custom_lead_time_hours)
            if custom_lead_time_hours is not None
            else max(1, sup.normal_lead_time_hours or self.settings.normal_delivery_time_hours)
        )
        unit_cost = round(mat.unit_cost * sup.unit_price_multiplier, 2)
        total_cost = round(quantity * unit_cost + self.settings.ordering_cost, 2)
        expected_hour = current_hour + lead_time

        po = PurchaseOrder(
            po_id=f"SAS-{len(self.purchase_orders) + 1:03d}",
            supplier_id=sup.supplier_id,
            supplier_name=sup.name,
            material_id=mat.material_id,
            material_name=mat.name,
            quantity=round(float(quantity), 2),
            received_quantity=0.0,
            unit_cost=unit_cost,
            total_cost=total_cost,
            ordering_cost=self.settings.ordering_cost,
            order_hour=current_hour,
            expected_hour=expected_hour,
            actual_delivery_hour=None,
            status=initial_status,
            inventory_updated=False,
        )
        self.purchase_orders.append(po)
        sup.total_orders += 1

        if initial_status in (PO_STATUS_ORDERED, PO_STATUS_IN_TRANSIT):
            mat.pending_delivery_qty = round(mat.pending_delivery_qty + po.quantity, 2)
            mat.delivery_eta_hour = expected_hour
            mat.delivery_delayed = False
            self.movements.append(
                StockMovement(
                    hour=current_hour,
                    material_id=mat.material_id,
                    material_name=mat.name,
                    change_qty=0.0,
                    movement_type="Satın Alma Siparişi",
                    note=f"[{po.po_id}] {sup.name} üzerinden {po.quantity:.0f} {mat.unit} sipariş verildi (Varış: Saat {expected_hour}).",
                )
            )
        return po

    def approve_or_send_order(self, po_id: str, current_hour: int) -> PurchaseOrder:
        """Move a Taslak/Onay Bekliyor order into Sipariş Verildi."""
        po = self.get_order(po_id)
        if po.status not in (PO_STATUS_DRAFT, PO_STATUS_PENDING):
            raise ValueError(f"{po.po_id} zaten aktif veya tamamlanmış durumda ({po.status}).")
        mat = self.get_material(po.material_id)
        po.status = PO_STATUS_ORDERED
        mat.pending_delivery_qty = round(mat.pending_delivery_qty + po.quantity, 2)
        mat.delivery_eta_hour = po.expected_hour
        self.movements.append(
            StockMovement(
                hour=current_hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=0.0,
                movement_type="Satın Alma Siparişi",
                note=f"[{po.po_id}] Onaylandı ve tedarikçiye iletildi (Varış: Saat {po.expected_hour}).",
            )
        )
        return po

    def cancel_order(self, po_id: str, current_hour: int) -> PurchaseOrder:
        """Cancel a non-delivered purchase order and clear pending quantities."""
        po = self.get_order(po_id)
        if po.status in (PO_STATUS_DELIVERED, PO_STATUS_CANCELLED):
            raise ValueError(f"{po.po_id} iptal edilemez (Durum: {po.status}).")
        mat = self.get_material(po.material_id)
        unreceived = max(0.0, po.quantity - po.received_quantity)
        if po.status in (PO_STATUS_ORDERED, PO_STATUS_IN_TRANSIT, PO_STATUS_DELAYED, PO_STATUS_PARTIAL):
            mat.pending_delivery_qty = max(0.0, round(mat.pending_delivery_qty - unreceived, 2))
            if mat.pending_delivery_qty <= 0:
                mat.delivery_eta_hour = None
                mat.delivery_delayed = False
        po.status = PO_STATUS_CANCELLED
        self.movements.append(
            StockMovement(
                hour=current_hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=0.0,
                movement_type="Sipariş İptali",
                note=f"[{po.po_id}] Satın alma siparişi iptal edildi.",
            )
        )
        return po

    def simulate_delay_on_order(
        self, po_id: str, current_hour: int, delay_hours: Optional[int] = None
    ) -> PurchaseOrder:
        """Delay an active purchase order using configurable delay duration."""
        po = self.get_order(po_id)
        if po.status in (PO_STATUS_DELIVERED, PO_STATUS_CANCELLED):
            raise ValueError(f"{po.po_id} için gecikme simüle edilemez ({po.status}).")
        sup = self.get_supplier(po.supplier_id)
        applied_delay = (
            int(delay_hours)
            if delay_hours is not None
            else max(1, self.settings.supplier_delay_hours or sup.delay_duration_hours)
        )
        if applied_delay <= 0:
            raise ValueError("Gecikme süresi en az 1 saat olmalıdır.")

        po.expected_hour += applied_delay
        po.status = PO_STATUS_DELAYED
        mat = self.get_material(po.material_id)
        mat.delivery_eta_hour = po.expected_hour
        mat.delivery_delayed = True
        self.movements.append(
            StockMovement(
                hour=current_hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=0.0,
                movement_type="Teslimat Gecikmesi",
                note=f"[{po.po_id}] {sup.name} teslimatı {applied_delay} saat gecikti (Yeni varış: Saat {po.expected_hour}).",
            )
        )
        return po

    def receive_order(
        self,
        po_id: str,
        current_hour: int,
        receive_quantity: Optional[float] = None,
    ) -> PurchaseOrder:
        """Receive full or partial PO into inventory with duplicate-receipt protection."""
        po = self.get_order(po_id)
        if po.inventory_updated or po.status == PO_STATUS_DELIVERED:
            raise ValueError(
                f"{po.po_id} daha önce stoğa alınmıştır; mükerrer teslimat engellendi."
            )
        if po.status == PO_STATUS_CANCELLED:
            raise ValueError(f"{po.po_id} iptal edilmiş durumda.")

        remaining = round(max(0.0, po.quantity - po.received_quantity), 2)
        if remaining <= 0:
            po.inventory_updated = True
            po.status = PO_STATUS_DELIVERED
            return po

        qty_now = remaining if receive_quantity is None else float(receive_quantity)
        if qty_now <= 0 or qty_now > remaining:
            raise ValueError(
                f"Teslim alınan miktar 0'dan büyük ve kalan ({remaining:.0f}) miktardan küçük/eşit olmalıdır."
            )

        mat = self.get_material(po.material_id)
        sup = self.get_supplier(po.supplier_id)

        was_delayed = po.status == PO_STATUS_DELAYED or current_hour > po.expected_hour
        mat.current_stock = round(mat.current_stock + qty_now, 2)
        mat.pending_delivery_qty = max(0.0, round(mat.pending_delivery_qty - qty_now, 2))
        if mat.pending_delivery_qty <= 0:
            mat.delivery_eta_hour = None
            mat.delivery_delayed = False

        po.received_quantity = round(po.received_quantity + qty_now, 2)
        if po.received_quantity >= po.quantity - 0.001:
            po.status = PO_STATUS_DELIVERED
            po.inventory_updated = True
            po.actual_delivery_hour = current_hour
            sup.delivered_orders += 1
            if not was_delayed:
                sup.on_time_deliveries += 1
            sup.total_delivery_hours += max(1, current_hour - po.order_hour)
            sup.total_spend = round(sup.total_spend + po.total_cost, 2)
        else:
            po.status = PO_STATUS_PARTIAL

        self.movements.append(
            StockMovement(
                hour=current_hour,
                material_id=mat.material_id,
                material_name=mat.name,
                change_qty=qty_now,
                movement_type="Satın Alma Teslimatı",
                note=f"[{po.po_id}] {sup.name}: +{qty_now:.0f} {mat.unit} teslim alındı ({po.status}).",
            )
        )
        return po

    def process_hourly_procurement(self, current_hour: int) -> List[str]:
        """Advance PO transit states and auto-receive orders reaching expected_hour."""
        events: List[str] = []
        for po in self.purchase_orders:
            if po.inventory_updated or po.status in (
                PO_STATUS_DELIVERED,
                PO_STATUS_CANCELLED,
                PO_STATUS_DRAFT,
                PO_STATUS_PENDING,
            ):
                continue
            if current_hour >= po.expected_hour:
                self.receive_order(po.po_id, current_hour)
                events.append(f"[{po.po_id}] {po.material_name} teslim alındı.")
            elif po.status == PO_STATUS_ORDERED and current_hour > po.order_hour:
                po.status = PO_STATUS_IN_TRANSIT
        return events

    def get_supplier_performance(self) -> List[Dict[str, Any]]:
        """Return computed performance KPIs for each supplier."""
        return [
            {
                "supplier_id": s.supplier_id,
                "name": s.name,
                "reliability_pct": round(s.reliability * 100.0, 1),
                "normal_lead_time_hours": s.normal_lead_time_hours,
                "delay_duration_hours": s.delay_duration_hours,
                "total_orders": s.total_orders,
                "delivered_orders": s.delivered_orders,
                "avg_delivery_time": s.avg_delivery_time,
                "on_time_rate_pct": s.on_time_rate_pct,
                "avg_purchase_cost": s.avg_purchase_cost,
                "total_spend": round(s.total_spend, 2),
            }
            for s in self.suppliers
        ]
