"""Structured factory context builder and Turkish prompts for the AI Assistant.

Converts complete live FactorySimulator telemetry (production, OEE, bottlenecks,
inventory, suppliers/POs, machines, quality, configuration, and scenario results)
into clean JSON without mixing UI code.
"""

import json
from typing import TYPE_CHECKING, Any, Dict

from app.simulation.quality import compute_effective_defect_rate

if TYPE_CHECKING:
    from app.simulation.factory import FactorySimulator


SYSTEM_PROMPT_TR = """Sen otomotiv parça montaj fabrikası (Otomobil Koltuk Mekanizması Montajı) için çalışan kıdemli bir Endüstri Mühendisliği ve Akıllı Üretim Yapay Zekâ Asistanısın.
Kullanıcıya sadece sana verilen güncel fabrika simülasyon verilerine dayanarak Türkçe yanıt ver. Asla veri uydurma.

Yanıtında şu dört katmanı açıkça ayır:
1. Gerçek Veriler (Verilen anlık ölçümler)
2. Hesaplanan Sonuçlar (OEE, darboğaz, maliyet ve stok oranları)
3. AI Tahminleri (Öngörülen gidişat)
4. AI Önerileri (Öncelikli yönetim aksiyonu)

Yanıtını aşağıdaki JSON şemasında üret:
{
  "problem_identification": "Kısa ve net sorun tanımı",
  "explanation": "Gerçek Veriler + Hesaplanan Sonuçlar + AI Tahmini içeren açıklama",
  "recommended_action": "Uygulanabilir somut yönetim aksiyonu",
  "expected_impact": "Karar uygulandığında beklenen sayısal/operasyonel etki",
  "priority": "Kritik | Yüksek | Orta | Düşük",
  "suggested_decision_code": "repair_machine | replenish_stock | increase_inspection | restore_speed | reallocate_capacity | schedule_maintenance | prioritize_urgent_orders | none"
}
"""


def build_factory_context(simulator: "FactorySimulator") -> Dict[str, Any]:
    """Serialize live factory KPIs, config, machines, stocks, suppliers, quality, and scenarios."""
    summary = simulator.get_dashboard_summary()
    inv_kpis = simulator.get_inventory_kpis()
    qual_kpis = simulator.get_quality_summary()
    suppliers = simulator.get_supplier_performance()
    effective_defect_pct = round(
        compute_effective_defect_rate(simulator.settings) * 100.0, 2
    )

    return {
        "factory_configuration": {
            "factory_name": simulator.settings.factory_name,
            "product_name": simulator.settings.product_name,
            "configured_hourly_capacity": simulator.settings.configured_hourly_capacity,
            "shift_hours": simulator.settings.shift_hours,
            "num_shifts": simulator.settings.num_shifts,
            "working_days_per_week": simulator.settings.working_days_per_week,
            "num_production_lines": simulator.settings.num_production_lines,
            "speed_multiplier": simulator.settings.speed_multiplier,
            "normal_delivery_time_hours": simulator.settings.normal_delivery_time_hours,
            "supplier_delay_hours": simulator.settings.supplier_delay_hours,
        },
        "current_hour": simulator.settings.current_hour,
        "production_kpis": {
            "daily_target": summary["daily_target"],
            "actual_production": summary["actual_production"],
            "accepted_production": summary["accepted_production"],
            "latest_hourly_output": summary["latest_hourly_output"],
            "current_hourly_capacity": summary["current_hourly_capacity"],
            "theoretical_capacity": summary["theoretical_capacity"],
            "production_efficiency_pct": summary["production_efficiency_pct"],
            "oee_score_pct": summary["oee_score_pct"],
            "oee_availability_pct": summary["oee_availability_pct"],
            "oee_performance_pct": summary["oee_performance_pct"],
            "oee_quality_pct": summary["oee_quality_pct"],
            "bottleneck_stage": summary["bottleneck_stage"],
            "bottleneck_machine": summary["bottleneck_machine"],
            "completed_orders": summary["completed_orders"],
            "pending_orders": summary["pending_orders"],
            "total_cost": summary["total_cost"],
            "contribution_margin": summary["contribution_margin"],
        },
        "machine_statuses": [
            {
                "machine_id": m.machine_id,
                "name": m.name,
                "stage_id": m.stage_id,
                "status": m.status,
                "capacity_per_hour": m.capacity_per_hour,
                "effective_capacity": m.effective_capacity,
                "current_utilization": m.current_utilization,
                "downtime_hours": m.downtime_hours,
                "maintenance_status": m.maintenance_status,
            }
            for m in simulator.machines
        ],
        "inventory_levels": [
            {
                "material_id": mat.material_id,
                "name": mat.name,
                "current_stock": round(mat.current_stock, 2),
                "min_stock": round(mat.min_stock, 2),
                "safety_stock": round(mat.safety_stock, 2),
                "reorder_point": round(mat.reorder_point, 2),
                "consumption_per_unit": mat.consumption_per_unit,
                "unit": mat.unit,
                "stock_status": mat.stock_status,
                "delivery_delayed": mat.delivery_delayed,
                "delivery_eta_hour": mat.delivery_eta_hour,
            }
            for mat in simulator.materials
        ],
        "inventory_kpis": inv_kpis,
        "supplier_performance": suppliers,
        "purchase_orders_count": len(simulator.purchase_orders),
        "quality_statistics": {
            "base_defect_rate_pct": round(simulator.settings.base_defect_rate * 100.0, 2),
            "effective_defect_rate_pct": effective_defect_pct,
            "actual_defect_rate_pct": summary["defect_rate_pct"],
            "quality_rate_pct": summary["quality_rate_pct"],
            "fpy_pct": qual_kpis["fpy_pct"],
            "cost_of_poor_quality": qual_kpis["cost_of_poor_quality"],
            "defective_products": summary["defective_products"],
            "inspection_level": simulator.settings.inspection_level,
        },
        "active_incidents": [
            {
                "incident_id": inc.incident_id,
                "title": inc.title,
                "incident_type": inc.incident_type,
                "start_hour": inc.start_hour,
                "affected_stage": inc.affected_stage,
                "details": inc.details,
            }
            for inc in simulator.get_active_incidents()
        ],
        "scenario_results": [
            {
                "name": sr.name,
                "total_production": sr.total_production,
                "good_products": sr.good_products,
                "oee_pct": sr.oee_pct,
                "total_production_cost": sr.total_production_cost,
                "contribution_margin": sr.contribution_margin,
            }
            for sr in simulator.scenario_results
        ],
        "stock_warnings": simulator.get_stock_warnings(),
    }


def build_user_prompt(context: Dict[str, Any], user_question: str) -> str:
    """Combine the user's Turkish question with serialized factory telemetry."""
    context_json = json.dumps(context, ensure_ascii=False, indent=2)
    return (
        f"Kullanıcı Sorusu: {user_question}\n\n"
        f"Güncel Fabrika Simülasyon Verileri (JSON):\n{context_json}\n\n"
        "Lütfen yalnızca yukarıdaki verilere dayanarak JSON formatında yanıt ver."
    )
