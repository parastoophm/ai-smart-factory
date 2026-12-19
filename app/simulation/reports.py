"""Comprehensive factory reporting, phase comparison, and CSV/HTML export."""

import csv
import html
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from app.simulation.factory import FactorySimulator


def filter_production_records(
    simulator: "FactorySimulator",
    start_hour: Optional[int] = None,
    end_hour: Optional[int] = None,
) -> List[Any]:
    """Return hourly production records filtered by inclusive simulation hour range."""
    records = simulator.production_records
    if start_hour is not None:
        records = [r for r in records if r.hour >= start_hour]
    if end_hour is not None:
        records = [r for r in records if r.hour <= end_hour]
    return records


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
                "stock_value": round(mat.current_stock * mat.unit_cost, 2),
            }
        )
    return rows


def compute_phase_comparison(simulator: "FactorySimulator") -> Dict[str, Dict[str, float]]:
    """Compare factory metrics before a problem, during a problem, and after a decision."""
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


def build_periodic_production_summary(
    simulator: "FactorySimulator",
) -> Dict[str, Any]:
    """Summarize daily, weekly, and projected monthly production from live settings."""
    s = simulator.get_dashboard_summary()
    shift_hours = max(1, simulator.settings.shift_hours * simulator.settings.num_shifts)
    days_per_week = max(1, simulator.settings.working_days_per_week)

    records = simulator.production_records
    hourly_avg = (
        sum(r.actual_output for r in records) / len(records)
        if records
        else simulator.get_current_hourly_capacity()
    )
    daily_projected = round(hourly_avg * shift_hours, 1)
    weekly_projected = round(daily_projected * days_per_week, 1)
    monthly_projected = round(weekly_projected * 4.0, 1)
    target_achievement_pct = round(
        (s["actual_production"] / max(1, s["daily_target"])) * 100.0, 1
    )

    return {
        "actual_total": s["actual_production"],
        "daily_target": s["daily_target"],
        "target_achievement_pct": target_achievement_pct,
        "daily_projected": daily_projected,
        "weekly_projected": weekly_projected,
        "monthly_projected": monthly_projected,
        "oee_score_pct": s["oee_score_pct"],
        "oee_availability_pct": s["oee_availability_pct"],
        "oee_performance_pct": s["oee_performance_pct"],
        "oee_quality_pct": s["oee_quality_pct"],
    }


def export_report_to_csv(simulator: "FactorySimulator", file_path: Path) -> Path:
    """Export all 6 report categories and phase comparisons to UTF-8 BOM CSV."""
    target = Path(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    summary = simulator.get_dashboard_summary()
    inv_kpis = simulator.get_inventory_kpis()
    qual_kpis = simulator.get_quality_summary()
    consumption = compute_inventory_consumption(simulator)
    phases = compute_phase_comparison(simulator)
    suppliers = simulator.get_supplier_performance()
    machines = simulator.get_all_machine_details()

    with target.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")

        writer.writerow(["AI AKILLI FABRİKA SİMÜLATÖRÜ - KAPSAMLI YÖNETİM RAPORU"])
        writer.writerow(["Fabrika", simulator.settings.factory_name])
        writer.writerow(["Ürün", simulator.settings.product_name])
        writer.writerow(["Simülasyon Saati", summary["current_hour"]])
        writer.writerow(["Toplam Üretim (adet)", summary["actual_production"]])
        writer.writerow(["Sağlam Ürün (adet)", summary["accepted_production"]])
        writer.writerow(["Hatalı Ürün (adet)", summary["defective_products"]])
        writer.writerow(["Üretim Verimliliği (%)", summary["production_efficiency_pct"]])
        writer.writerow(["OEE Skoru (%)", summary["oee_score_pct"]])
        writer.writerow(["FPY - İlk Geçiş Verimi (%)", qual_kpis["fpy_pct"]])
        writer.writerow(["Makine Kullanılabilirliği (%)", summary["machine_availability_pct"]])
        writer.writerow(["Toplam Duruş Süresi (saat)", summary["total_downtime_hours"]])
        writer.writerow(["Stok Devir Hızı", inv_kpis["inventory_turnover"]])
        writer.writerow(["Hammadde Maliyeti (TL)", summary["total_material_cost"]])
        writer.writerow(["İşletme Maliyeti (TL)", summary["total_operating_cost"]])
        writer.writerow(["Stok Bulundurma Maliyeti (TL)", summary["total_holding_cost"]])
        writer.writerow(["Stok Kıtlığı Maliyeti (TL)", summary["total_shortage_cost"]])
        writer.writerow(["Kalite (COPQ) Maliyeti (TL)", qual_kpis["cost_of_poor_quality"]])
        writer.writerow(["Bakım Maliyeti (TL)", summary["total_maintenance_cost"]])
        writer.writerow(["Toplam Maliyet (TL)", summary["total_cost"]])
        writer.writerow(["Tahmini Gelir (TL)", summary["total_revenue"]])
        writer.writerow(["Katkı Marjı (TL)", summary["contribution_margin"]])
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

        writer.writerow(["SAATLİK ÜRETİM, OEE VE MALİYET KAYITLARI"])
        writer.writerow(["Saat", "Planlanan", "Üretilen", "Sağlam", "Hatalı", "OEE (%)", "Duruş (sa)", "Hammadde (TL)", "İşletme (TL)", "Hata (TL)", "Gelir (TL)", "Not"])
        for r in simulator.production_records:
            writer.writerow(
                [
                    r.hour,
                    r.planned_output,
                    r.actual_output,
                    r.accepted_output,
                    r.defective_output,
                    r.oee_score,
                    r.downtime_hours,
                    r.material_cost,
                    r.operating_cost,
                    r.defect_cost,
                    r.revenue,
                    r.bottleneck_reason,
                ]
            )
        writer.writerow([])

        writer.writerow(["HAMMADDE TÜKETİM ÖZETİ"])
        writer.writerow(["Kod", "Malzeme", "Tüketilen", "Kalan", "Birim", "Tüketim Maliyeti (TL)", "Stok Değeri (TL)"])
        for item in consumption:
            writer.writerow(
                [
                    item["material_id"],
                    item["name"],
                    item["consumed_qty"],
                    item["remaining_qty"],
                    item["unit"],
                    item["consumed_cost"],
                    item["stock_value"],
                ]
            )
        writer.writerow([])

        writer.writerow(["MAKİNE PERFORMANS ÖZETİ"])
        writer.writerow(["ID", "Makine Adı", "Durum", "Kullanılabilirlik (%)", "Çalışma (sa)", "Duruş (sa)", "Arıza Sayısı", "Bakım Maliyeti (TL)"])
        for m in machines:
            writer.writerow(
                [
                    m["machine_id"],
                    m["name"],
                    m["status"],
                    m["availability_pct"],
                    m["operating_hours"],
                    m["downtime_hours"],
                    m["breakdown_count"],
                    m["maintenance_cost_total"],
                ]
            )
        writer.writerow([])

        writer.writerow(["TEDARİKÇİ PERFORMANS ÖZETİ"])
        writer.writerow(["ID", "Tedarikçi", "Toplam Sipariş", "Teslim Edilen", "Zamanında (%)", "Ort. Teslimat (sa)", "Toplam Harcama (TL)"])
        for s in suppliers:
            writer.writerow(
                [
                    s["supplier_id"],
                    s["name"],
                    s["total_orders"],
                    s["delivered_orders"],
                    s["on_time_rate_pct"],
                    s["avg_delivery_time"],
                    s["total_spend"],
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


def build_printable_html_report(simulator: "FactorySimulator") -> str:
    """Generate a clean printable Turkish HTML summary report."""
    s = simulator.get_dashboard_summary()
    qual = simulator.get_quality_summary()
    inv = simulator.get_inventory_kpis()
    phases = compute_phase_comparison(simulator)

    phase_rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{v['hours']:.0f}</td>"
        f"<td>{v['avg_output']:.1f}</td><td>%{v['avg_availability']:.1f}</td>"
        f"<td>{v['avg_downtime']:.2f}</td></tr>"
        for k, v in phases.items()
    )

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<title>{html.escape(simulator.settings.factory_name)} - Rapor</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 28px; color: #0f172a; }}
  h1, h2 {{ color: #1e3a8a; }}
  table {{ border-collapse: collapse; width: 100%; margin: 12px 0 20px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
  th {{ background: #e2e8f0; }}
</style>
</head>
<body>
  <h1>{html.escape(simulator.settings.factory_name)} — Yönetici Raporu</h1>
  <p><strong>Ürün:</strong> {html.escape(simulator.settings.product_name)} |
     <strong>Toplam Simülasyon Saati:</strong> {s['current_hour']}</p>
  <h2>1. Üretim ve OEE Özeti</h2>
  <table>
    <tr><th>Toplam Üretim</th><th>Sağlam Ürün</th><th>Hatalı Ürün</th><th>OEE (%)</th><th>FPY (%)</th><th>Darboğaz</th></tr>
    <tr><td>{s['actual_production']} adet</td><td>{s['accepted_production']} adet</td><td>{s['defective_products']} adet</td>
        <td>%{s['oee_score_pct']:.1f}</td><td>%{qual['fpy_pct']:.1f}</td><td>{html.escape(s['bottleneck_stage'])}</td></tr>
  </table>
  <h2>2. Finansal ve Stok Özeti</h2>
  <table>
    <tr><th>Toplam Maliyet</th><th>Tahmini Gelir</th><th>Katkı Marjı</th><th>Toplam Stok Değeri</th><th>COPQ (Kalite Maliyeti)</th></tr>
    <tr><td>{s['total_cost']:,.0f} TL</td><td>{s['total_revenue']:,.0f} TL</td><td>{s['contribution_margin']:,.0f} TL</td>
        <td>{inv['total_stock_value']:,.0f} TL</td><td>{qual['cost_of_poor_quality']:,.0f} TL</td></tr>
  </table>
  <h2>3. Müdahale Karşılaştırması</h2>
  <table>
    <tr><th>Dönem</th><th>Saat</th><th>Ort. Üretim</th><th>Kullanılabilirlik (%)</th><th>Ort. Duruş</th></tr>
    {phase_rows}
  </table>
</body>
</html>"""
