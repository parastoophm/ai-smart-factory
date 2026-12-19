"""Management Decision System and Before/After Performance Comparison.

Applies operational decisions directly to the simulation engine and records
calculated pre-decision vs. post-decision KPIs without hardcoded results.
"""

from typing import TYPE_CHECKING, Any, Dict, List, Optional

from app.data.models import (
    MACHINE_STATUS_FAILED,
    STOCK_STATUS_CRITICAL,
    STOCK_STATUS_OUT,
    DecisionRecord,
)
from app.simulation.quality import compute_effective_defect_rate

if TYPE_CHECKING:
    from app.simulation.factory import FactorySimulator


DECISION_CATALOG = [
    ("repair_machine", "Arızalı Makineyi Onar"),
    ("replenish_stock", "Kritik Hammadde Stoğunu Artır"),
    ("increase_inspection", "Kalite Denetimini Artır (2.0x)"),
    ("reduce_speed", "Üretim Hızını Düşür (0.75x)"),
    ("restore_speed", "Üretim Hızını Normale Döndür (1.0x)"),
    ("schedule_maintenance", "Önleyici Bakım Planla"),
    ("prioritize_urgent_orders", "Acil Siparişleri Önceliklendir"),
    ("reallocate_capacity", "Darboğaz Kapasite Dağılımını Dengele"),
]


class DecisionManager:
    """Executes management decisions and measures before/after factory KPIs."""

    def __init__(self, simulator: "FactorySimulator") -> None:
        self.simulator = simulator

    def capture_snapshot(self) -> Dict[str, float]:
        """Capture live calculated factory performance metrics."""
        summary = self.simulator.get_dashboard_summary()
        return {
            "hourly_capacity": float(summary["current_hourly_capacity"]),
            "machine_availability_pct": float(summary["machine_availability_pct"]),
            "effective_defect_rate_pct": round(
                compute_effective_defect_rate(self.simulator.settings) * 100.0, 2
            ),
            "production_efficiency_pct": float(summary["production_efficiency_pct"]),
            "critical_stock_count": float(summary["critical_stock_count"]),
            "active_incidents_count": float(summary["active_incidents_count"]),
            "actual_production": float(summary["actual_production"]),
            "total_downtime_hours": float(summary["total_downtime_hours"]),
        }

    def apply_decision(
        self,
        decision_code: str,
        machine_id: Optional[str] = None,
        material_id: Optional[str] = None,
        quantity: float = 250.0,
        target_hour: Optional[int] = None,
    ) -> DecisionRecord:
        """Apply a named management decision and record before/after metrics."""
        before = self.capture_snapshot()
        decision_name, description = self._execute_action(
            decision_code=decision_code,
            machine_id=machine_id,
            material_id=material_id,
            quantity=quantity,
            target_hour=target_hour,
        )
        after = self.capture_snapshot()

        record = DecisionRecord(
            decision_id=f"KARAR-{len(self.simulator.decision_records) + 1:03d}",
            hour=self.simulator.settings.current_hour,
            decision_name=decision_name,
            description=description,
            before_metrics=before,
            after_metrics=after,
        )
        self.simulator.decision_records.append(record)
        self.simulator.save()
        return record

    def _execute_action(
        self,
        decision_code: str,
        machine_id: Optional[str],
        material_id: Optional[str],
        quantity: float,
        target_hour: Optional[int],
    ) -> tuple[str, str]:
        sim = self.simulator

        if decision_code == "repair_machine":
            failed = [m for m in sim.machines if m.status == MACHINE_STATUS_FAILED]
            target_id = machine_id or (failed[0].machine_id if failed else "MAK-02")
            repaired = sim.repair_machine(target_id)
            return (
                "Makine Onarımı",
                f"{repaired.machine_id} ({repaired.name}) onarıldı ve tekrar devreye alındı.",
            )

        if decision_code == "replenish_stock":
            if material_id:
                mat = sim.add_material_stock(
                    material_id, quantity, note="Yönetim kararı: Acil stok takviyesi"
                )
                return (
                    "Hammadde Stok Takviyesi",
                    f"{mat.name} stoğuna +{quantity:.0f} {mat.unit} eklendi.",
                )
            risky = [
                m
                for m in sim.materials
                if m.stock_status in (STOCK_STATUS_CRITICAL, STOCK_STATUS_OUT)
            ]
            targets = risky if risky else [sim.materials[0]]
            names = []
            for mat in targets:
                sim.add_material_stock(
                    mat.material_id,
                    quantity,
                    note="Yönetim kararı: Kritik stok takviyesi",
                )
                names.append(mat.name)
            return (
                "Hammadde Stok Takviyesi",
                f"{', '.join(names)} için +{quantity:.0f} birim stok eklendi.",
            )

        if decision_code == "increase_inspection":
            new_level = sim.set_inspection_level(2.0)
            return (
                "Kalite Denetimini Artırma",
                f"Kalite denetim seviyesi {new_level:.1f}x seviyesine çıkarıldı.",
            )

        if decision_code == "reduce_speed":
            sim.set_speed_multiplier(0.75)
            return (
                "Üretim Hızını Düşürme",
                "Hat hızı çarpanı ekipman koruması için 0.75x seviyesine düşürüldü.",
            )

        if decision_code == "restore_speed":
            sim.set_speed_multiplier(1.0)
            return (
                "Üretim Hızını Normale Döndürme",
                "Hat hızı çarpanı 1.0x nominal seviyeye getirildi.",
            )

        if decision_code == "schedule_maintenance":
            target_id = machine_id or "MAK-02"
            planned_hr = target_hour or (sim.settings.current_hour + 1)
            m = sim.schedule_machine_maintenance(target_id, target_hour=planned_hr)
            return (
                "Önleyici Bakım Planlama",
                f"{m.machine_id} ({m.name}) için Saat {planned_hr} önleyici bakım planlandı.",
            )

        if decision_code == "prioritize_urgent_orders":
            sim.prioritize_urgent_orders = True
            sim.save()
            return (
                "Acil Sipariş Önceliklendirme",
                "Üretim çıktısının öncelikle acil müşteri siparişlerine yönlendirilmesi aktif edildi.",
            )

        if decision_code == "reallocate_capacity":
            # VARSAYIM: Darboğaz Mekanik Montaj aşamasına operatör ve yardımcı ekipman
            # kaydırılarak istasyon kapasitesi %15 artırılır (max 70 ad/sa).
            for stage in sim.stages:
                if stage.stage_id == "STG-03":
                    stage.capacity_per_hour = min(70.0, round(stage.capacity_per_hour * 1.15, 1))
            for m in sim.machines:
                if m.stage_id == "STG-03":
                    m.capacity_per_hour = min(70.0, round(m.capacity_per_hour * 1.15, 1))
            sim.settings.configured_hourly_capacity = min(
                70.0, round(sim.settings.configured_hourly_capacity * 1.15, 1)
            )
            sim._sync_stage_statuses()
            sim.save()
            return (
                "Kapasite Yeniden Dağılımı",
                "Mekanik Montaj darboğazına destek ekipman kaydırılarak hat kapasitesi artırıldı.",
            )

        raise ValueError(f"Bilinmeyen yönetim kararı: {decision_code}")

    @staticmethod
    def evaluate_comparison(record: DecisionRecord) -> Dict[str, Any]:
        """Compute KPI deltas and overall impact verdict for a DecisionRecord."""
        b = record.before_metrics
        a = record.after_metrics

        cap_delta = round(a["hourly_capacity"] - b["hourly_capacity"], 1)
        avail_delta = round(
            a["machine_availability_pct"] - b["machine_availability_pct"], 1
        )
        defect_delta = round(
            a["effective_defect_rate_pct"] - b["effective_defect_rate_pct"], 2
        )
        stock_delta = int(a["critical_stock_count"] - b["critical_stock_count"])
        incident_delta = int(a["active_incidents_count"] - b["active_incidents_count"])

        score = 0
        if cap_delta > 0:
            score += 1
        elif cap_delta < 0:
            score -= 1
        if avail_delta > 0:
            score += 1
        elif avail_delta < 0:
            score -= 1
        if defect_delta < 0:
            score += 1
        elif defect_delta > 0:
            score -= 1
        if stock_delta < 0:
            score += 1
        if incident_delta < 0:
            score += 1

        if score > 0:
            verdict = "İyileşti"
        elif score < 0:
            verdict = "Kapasite / Performans Azaldı"
        else:
            verdict = "Dengeli / Operasyonel Düzenleme"

        return {
            "capacity_delta": cap_delta,
            "availability_delta": avail_delta,
            "defect_rate_delta": defect_delta,
            "critical_stock_delta": stock_delta,
            "incident_delta": incident_delta,
            "verdict": verdict,
        }

    def get_history(self) -> List[DecisionRecord]:
        """Return applied management decisions newest first."""
        return list(reversed(self.simulator.decision_records))
