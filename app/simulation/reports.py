"""Performance reporting, phase comparison analytics, and CSV export."""

import csv
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List

if TYPE_CHECKING:
    from app.simulation.factory import FactorySimulator


def compute_inventory_consumption(simulator: "FactorySimulator") -> List[Dict[str, Any]]:
    """Aggregate total consumed quantities and costs per raw material."""
    consumed_by_id: Dict[str, float] = {m.material_id: 0.0 for m in simulator.materials}
    for mv in simulator.stock_movements:
        if mv.movement_type == "Üretim Tüketimi" and mv.material_id in consumed_by_id:
            consumed_by_id[mv.material_id] += abs(mv.change_qty)

    rows: List[Dict[str, Any]] = []
    for mat in simulator.materials:
        qty = round(consumed_by_id.get(mat.material_id, 0.0), 2)
        rows.append(
            {
                "material_id": mat.material_id,
                "name": mat.name,
                "unit": mat.unit,
                "consumed_qty": qty,
                "remaining_qty": round(mat.current_stock, 2),
                "consumed_cost": round(qty * mat.unit_cost, 2),
            }
        )
    return rows


def compute_phase_comparison(simulator: "FactorySimulator") -> Dict[str, Dict[str, float]]:
    """Compare factory metrics before a problem, during a problem, and after a decision.

    Uses actual simulated hourly records and decision snapshots (never hardcoded).
    """
    records = simulator.production_records
    incidents = simulator.incidents
    decisions = simulator.decision_records

    def _avg_metrics(subset: list) -> Dict[str, float]:
        if not subset:
            return {
                "hours": 0.0,
                "avg_output": 0.0,
                "avg_accepted": 0.0,
                "avg_availability": 0.0,
                "avg_downtime": 0.0,
            }
        n = len(subset)
        return {
            "hours": float(n),
            "avg_output": round(sum(r.actual_output for r in subset) / n, 1),
            "avg_accepted": round(sum(r.accepted_output for r in subset) / n, 1),
            "avg_availability": round(sum(r.machine_availability for r in subset) / n, 1),
            "avg_downtime": round(sum(r.downtime_hours for r in subset) / n, 2),
        }

    if not incidents:
        return {
            "Problem Öncesi": _avg_metrics(records),
            "Problem Sırasında": _avg_metrics([]),
            "Karar Sonrası": _avg_metrics([]),
        }

    first_incident_hour = min(inc.start_hour for inc in incidents)
    last_decision_hour = max((d.hour for d in decisions), default=None)

    pre_problem = [r for r in records if r.hour <= first_incident_hour]
    if last_decision_hour is not None:
        during_problem = [
            r for r in records if first_incident_hour < r.hour <= last_decision_hour
        ]
        post_decision = [r for r in records if r.hour > last_decision_hour]
    else:
        during_problem = [r for r in records if r.hour > first_incident_hour]
        post_decision = []

    result = {
        "Problem Öncesi": _avg_metrics(pre_problem),
        "Problem Sırasında": _avg_metrics(during_problem),
        "Karar Sonrası": _avg_metrics(post_decision),
    }

    # If a decision was just applied at the current hour before advancing another hour,
    # reflect the latest DecisionRecord's calculated capacity/availability on Karar Sonrası.
    if decisions and not post_decision:
        latest = decisions[-1]
        result["Karar Sonrası"] = {
            "hours": 0.0,
            "avg_output": float(latest.after_metrics["hourly_capacity"]),
            "avg_accepted": round(
                latest.after_metrics["hourly_capacity"]
                * (1.0 - latest.after_metrics["effective_defect_rate_pct"] / 100.0),
                1,
            ),
            "avg_availability": float(latest.after_metrics["machine_availability_pct"]),
            "avg_downtime": 0.0,
        }

    return result


def export_report_to_csv(simulator: "FactorySimulator", file_path: Path) -> Path:
    """Export factory KPIs, hourly history, material consumption, and decisions to CSV."""
    target = Path(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    summary = simulator.get_dashboard_summary()
    consumption = compute_inventory_consumption(simulator)
    phases = compute_phase_comparison(simulator)

    # utf-8-sig ensures Excel on Windows displays Turkish characters accurately.
    with target.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")

        writer.writerow(["AI AKILLI FABRİKA SİMÜLATÖRÜ - PERFORMANS RAPORU"])
        writer.writerow(["Fabrika", simulator.settings.factory_name])
        writer.writerow(["Ürün", simulator.settings.product_name])
        writer.writerow(["Simülasyon Saati", summary["current_hour"]])
        writer.writerow(["Toplam Üretim (adet)", summary["actual_production"]])
        writer.writerow(["Sağlam Ürün (adet)", summary["accepted_production"]])
        writer.writerow(["Hatalı Ürün (adet)", summary["defective_products"]])
        writer.writerow(["Üretim Verimliliği (%)", summary["production_efficiency_pct"]])
        writer.writerow(["Makine Kullanılabilirliği (%)", summary["machine_availability_pct"]])
        writer.writerow(["Toplam Duruş Süresi (saat)", summary["total_downtime_hours"]])
        writer.writerow(["Hammadde Maliyeti (TL)", summary["total_material_cost"]])
        writer.writerow(["İşletme Maliyeti (TL)", summary["total_operating_cost"]])
        writer.writerow(["Hata Maliyeti (TL)", summary["total_defect_cost"]])
        writer.writerow(["Toplam Maliyet (TL)", summary["total_cost"]])
        writer.writerow([])

        writer.writerow(["FAZ KARŞILAŞTIRMASI", "Saat", "Ort. Üretim", "Ort. Sağlam", "Ort. Kullanılabilirlik (%)", "Ort. Duruş (sa)"])
        for phase_name, metrics in phases.items():
            writer.writerow(
                [
                    phase_name,
                    metrics["hours"],
                    metrics["avg_output"],
                    metrics["avg_accepted"],
                    metrics["avg_availability"],
                    metrics["avg_downtime"],
                ]
            )
        writer.writerow([])

        writer.writerow(["SAATLİK ÜRETİM VE MALİYET KAYITLARI"])
        writer.writerow(["Saat", "Planlanan", "Üretilen", "Sağlam", "Hatalı", "Duruş (sa)", "Kullanılabilirlik (%)", "Hammadde (TL)", "İşletme (TL)", "Hata (TL)", "Not"])
        for r in simulator.production_records:
            writer.writerow(
                [
                    r.hour,
                    r.planned_output,
                    r.actual_output,
                    r.accepted_output,
                    r.defective_output,
                    r.downtime_hours,
                    r.machine_availability,
                    r.material_cost,
                    r.operating_cost,
                    r.defect_cost,
                    r.bottleneck_reason,
                ]
            )
        writer.writerow([])

        writer.writerow(["HAMMADDE TÜKETİM ÖZETİ"])
        writer.writerow(["Kod", "Malzeme", "Tüketilen", "Kalan", "Birim", "Tüketim Maliyeti (TL)"])
        for item in consumption:
            writer.writerow(
                [
                    item["material_id"],
                    item["name"],
                    item["consumed_qty"],
                    item["remaining_qty"],
                    item["unit"],
                    item["consumed_cost"],
                ]
            )
        writer.writerow([])

        writer.writerow(["YÖNETİM KARARLARI (ÖNCE / SONRA)"])
        writer.writerow(["Karar ID", "Saat", "Karar", "Önce Kapasite", "Sonra Kapasite", "Önce Kullanılabilirlik (%)", "Sonra Kullanılabilirlik (%)", "Açıklama"])
        for d in simulator.decision_records:
            writer.writerow(
                [
                    d.decision_id,
                    d.hour,
                    d.decision_name,
                    d.before_metrics["hourly_capacity"],
                    d.after_metrics["hourly_capacity"],
                    d.before_metrics["machine_availability_pct"],
                    d.after_metrics["machine_availability_pct"],
                    d.description,
                ]
            )

    return target
