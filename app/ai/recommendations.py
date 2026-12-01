"""Structured AI recommendation model and offline rule-based Demo Mode."""

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class AIRecommendation:
    """Structured 5-part industrial engineering recommendation."""

    problem_identification: str
    explanation: str
    recommended_action: str
    expected_impact: str
    priority: str
    suggested_decision_code: str
    mode_label: str
    is_live_ai: bool


def generate_demo_recommendation(
    context: Dict[str, Any], question: str
) -> AIRecommendation:
    """Generate transparent rule-based Turkish diagnostics when no live AI API is active.

    NOT: Bu fonksiyon üretken bir yapay zekâ modeli değildir; canlı API anahtarı
    olmadığında sınıf sunumları için kural tabanlı Demo Modu önerisi üretir.
    """
    q_lower = question.lower()
    mode_label = "Demo Modu (Kural Tabanlı Analiz — Gerçek AI API Değil)"

    prod = context["production_kpis"]
    machines = context["machine_statuses"]
    materials = context["inventory_levels"]
    quality = context["quality_statistics"]
    incidents = context["active_incidents"]

    failed_machines = [m for m in machines if m["status"] == "Arızalı"]
    maintenance_machines = [m for m in machines if m["status"] == "Bakımda"]
    idle_machines = [m for m in machines if m["status"] == "Beklemede"]
    out_materials = [m for m in materials if m["stock_status"] == "Tükendi"]
    critical_materials = [m for m in materials if m["stock_status"] == "Kritik"]
    delayed_materials = [m for m in materials if m["delivery_delayed"]]

    eff_defect = quality["effective_defect_rate_pct"]
    current_cap = prod["current_hourly_capacity"]
    speed_mult = context["speed_multiplier"]

    # Topic-specific query routing when user asks about a specific subsystem
    if any(k in q_lower for k in ("stok", "hammadde", "malzeme")) and (
        out_materials or critical_materials or delayed_materials
    ):
        risky_names = [m["name"] for m in out_materials + critical_materials]
        delayed_names = [
            f"{m['name']} (Varış: Saat {m['delivery_eta_hour']})"
            for m in delayed_materials
        ]
        return AIRecommendation(
            problem_identification="Hammadde Stok ve Tedarik Riski Tespit Edildi",
            explanation=(
                f"Riskli malzemeler: {', '.join(risky_names) or 'Yok'}. "
                f"Gecikmeli sevkiyatlar: {', '.join(delayed_names) or 'Yok'}."
            ),
            recommended_action="Kritik seviyedeki hammaddeler için acil stok takviyesi uygulayın.",
            expected_impact="Hammadde kaynaklı hat duruş riski ortadan kalkar ve vardiya hedefi korunur.",
            priority="Kritik" if out_materials else "Yüksek",
            suggested_decision_code="replenish_stock",
            mode_label=mode_label,
            is_live_ai=False,
        )

    if any(k in q_lower for k in ("hata", "kalite", "fire")) and eff_defect > 5.0:
        return AIRecommendation(
            problem_identification=f"Yüksek Kalite Hata Oranı (%{eff_defect:.2f})",
            explanation=(
                f"Etkin hata oranı normal %2.50 eşiğinin üzerinde (%{eff_defect:.2f}). "
                f"Bugüne kadar {quality['defective_products']} adet hatalı ürün oluştu."
            ),
            recommended_action="Kalite kontrol denetim seviyesini 2.0x düzeyine çıkarın ve montaj istasyonunu kontrol edin.",
            expected_impact="Etkin hata oranı yarı yarıya azalır, kabul edilen sağlam ürün oranı ve kârlılık artar.",
            priority="Yüksek",
            suggested_decision_code="increase_inspection",
            mode_label=mode_label,
            is_live_ai=False,
        )

    # Priority-ordered holistic factory diagnosis
    issues: List[str] = []
    if failed_machines:
        names = ", ".join(f"{m['machine_id']} ({m['name']})" for m in failed_machines)
        issues.append(f"Arızalı makine: {names}")
    if out_materials:
        issues.append(
            "Tükenen hammadde: " + ", ".join(m["name"] for m in out_materials)
        )
    if critical_materials:
        issues.append(
            "Kritik stok: " + ", ".join(m["name"] for m in critical_materials)
        )
    if eff_defect > 5.0:
        issues.append(f"Yüksek hata oranı: %{eff_defect:.2f}")
    if speed_mult < 1.0:
        issues.append(f"Düşürülmüş hat hızı: {speed_mult:.2f}x")

    if failed_machines:
        primary = failed_machines[0]
        return AIRecommendation(
            problem_identification=f"{primary['name']} ({primary['machine_id']}) Arızası Üretimi Düşürüyor",
            explanation=(
                f"Mevcut saatlik kapasite {current_cap:.0f} ad/sa seviyesine geriledi "
                f"(nominal: 60 ad/sa). Tespit edilen sorunlar: {'; '.join(issues)}. "
                f"Makine duruş süresi: {primary['downtime_hours']:.1f} saat."
            ),
            recommended_action=f"Öncelikli olarak {primary['machine_id']} ({primary['name']}) makinesini onarın.",
            expected_impact="Saatlik hat kapasitesi ve makine kullanılabilirliği tam kapasiteye (%100) geri döner.",
            priority="Kritik",
            suggested_decision_code="repair_machine",
            mode_label=mode_label,
            is_live_ai=False,
        )

    if out_materials or critical_materials:
        names = ", ".join(m["name"] for m in out_materials + critical_materials)
        return AIRecommendation(
            problem_identification=f"Hammadde Darboğazı Riski ({names})",
            explanation=(
                f"Mevcut stok seviyeleri güvenli sınırın altında. "
                f"Aktif sorunlar: {'; '.join(issues)}."
            ),
            recommended_action="Kritik stoktaki hammaddeler için acil stok takviyesi yapın.",
            expected_impact="Üretim kesintisi önlenir ve saatlik 60 ad/sa üretim akışı sürdürülür.",
            priority="Kritik" if out_materials else "Yüksek",
            suggested_decision_code="replenish_stock",
            mode_label=mode_label,
            is_live_ai=False,
        )

    if eff_defect > 5.0:
        return AIRecommendation(
            problem_identification=f"Kalite Kaybı — Etkin Hata Oranı %{eff_defect:.2f}",
            explanation=(
                f"Üretim hızı korunmasına rağmen yüksek fire oranı nedeniyle net sağlam ürün çıkışı "
                f"%{quality['quality_rate_pct']:.1f} seviyesine düştü."
            ),
            recommended_action="Kalite denetim seviyesini artırarak (2.0x) hatalı çıkışları azaltın.",
            expected_impact="Hatalı ürün oranı yarıya iner ve hurda/yeniden işleme maliyeti düşer.",
            priority="Yüksek",
            suggested_decision_code="increase_inspection",
            mode_label=mode_label,
            is_live_ai=False,
        )

    if maintenance_machines or idle_machines or speed_mult < 1.0:
        return AIRecommendation(
            problem_identification="Kapasite Kısıtı / Yavaşlatılmış Hat Operasyonu",
            explanation=(
                f"Anlık hat kapasitesi {current_cap:.0f} ad/sa, hız çarpanı {speed_mult:.2f}x. "
                f"Bakım/bekleme durumundaki makineler kapasiteyi sınırlandırıyor."
            ),
            recommended_action=(
                "Hat hızını 1.0x normal seviyeye döndürün veya bekleyen makineleri devreye alın."
            ),
            expected_impact="Saatlik üretim hızı nominal 60 ad/sa değerine yükselir.",
            priority="Orta",
            suggested_decision_code="restore_speed" if speed_mult < 1.0 else "reallocate_capacity",
            mode_label=mode_label,
            is_live_ai=False,
        )

    # Healthy baseline factory status
    return AIRecommendation(
        problem_identification="Kritik Üretim Problemi Tespit Edilmedi",
        explanation=(
            f"Fabrika normal koşullarda çalışıyor (Saat {context['current_hour']}/{context['shift_hours']}). "
            f"Gerçekleşen üretim: {prod['actual_production']}/{prod['daily_target']} adet, "
            f"verimlilik %{prod['production_efficiency_pct']:.1f}, aktif olay sayısı: {len(incidents)}."
        ),
        recommended_action="Mevcut tempoyu koruyun; darboğaz Mekanik Montaj için kapasite dengelemesi değerlendirilebilir.",
        expected_impact="Günlük 480 adet hedefi vardiya sonunda güvenle karşılanır.",
        priority="Düşük",
        suggested_decision_code="reallocate_capacity",
        mode_label=mode_label,
        is_live_ai=False,
    )
