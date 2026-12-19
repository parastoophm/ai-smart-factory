"""Structured AI recommendation model and offline rule-based Demo Mode."""

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class AIRecommendation:
    """Structured industrial engineering recommendation."""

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

    cfg = context.get("factory_configuration", {})
    prod = context["production_kpis"]
    machines = context["machine_statuses"]
    materials = context["inventory_levels"]
    suppliers = context.get("supplier_performance", [])
    quality = context["quality_statistics"]
    incidents = context["active_incidents"]

    nominal_cap = prod.get("theoretical_capacity", cfg.get("configured_hourly_capacity", 60.0))
    daily_target = prod.get("daily_target", 480)
    current_cap = prod["current_hourly_capacity"]
    eff_defect = quality["effective_defect_rate_pct"]
    speed_mult = cfg.get("speed_multiplier", 1.0)

    failed_machines = [m for m in machines if m["status"] == "Arızalı"]
    maintenance_machines = [m for m in machines if m["status"] == "Bakımda"]
    idle_machines = [m for m in machines if m["status"] in ("Beklemede", "Boşta")]
    out_materials = [m for m in materials if m["stock_status"] == "Tükendi"]
    critical_materials = [
        m for m in materials if m["stock_status"] in ("Kritik", "Düşük Stok")
    ]
    delayed_materials = [m for m in materials if m["delivery_delayed"]]

    # Calculate which material has fewest remaining hours of coverage
    most_critical_mat = None
    min_hours_left = float("inf")
    for mat in materials:
        hourly_use = max(0.01, current_cap * max(0.0, mat.get("consumption_per_unit", 0.0)))
        if mat.get("consumption_per_unit", 0.0) > 0:
            hrs = mat["current_stock"] / hourly_use
            if hrs < min_hours_left:
                min_hours_left = hrs
                most_critical_mat = mat

    # 1. Supplier performance question
    if "tedarik" in q_lower and ("zayıf" in q_lower or "kötü" in q_lower or "performans" in q_lower):
        weakest = min(
            suppliers,
            key=lambda s: (s["on_time_rate_pct"], s["reliability_pct"]),
            default=None,
        )
        if weakest:
            return AIRecommendation(
                problem_identification=f"En Düşük Performanslı Tedarikçi: {weakest['name']}",
                explanation=(
                    f"[Gerçek Veri] {weakest['name']} güvenilirliği %{weakest['reliability_pct']:.1f}, "
                    f"zamanında teslimat oranı %{weakest['on_time_rate_pct']:.1f}. "
                    f"[Hesaplanan] Ortalama teslimat süresi {weakest['avg_delivery_time']:.1f} saat. "
                    f"[Tahmin] Gecikmeler sürerse emniyet stoğu baskılanır."
                ),
                recommended_action="Düşük performanslı tedarikçi için siparişleri emniyet stoğu yüksek alternatif tedarikçiye bölün.",
                expected_impact="Hammadde tedarik sürekliliği artar ve stok tükenme riski azalır.",
                priority="Yüksek",
                suggested_decision_code="replenish_stock",
                mode_label=mode_label,
                is_live_ai=False,
            )

    # 2. +20% capacity what-if question
    if "%20" in q_lower or "yüzde 20" in q_lower:
        new_cap = round(current_cap * 1.2, 1)
        hours_cov = (
            round(most_critical_mat["current_stock"] / max(1.0, new_cap * most_critical_mat["consumption_per_unit"]), 1)
            if most_critical_mat
            else 0.0
        )
        return AIRecommendation(
            problem_identification=f"Kapasite +%20 Senaryo Analizi ({current_cap:.0f} → {new_cap:.0f} ad/sa)",
            explanation=(
                f"[Gerçek Veri] Anlık kapasite {current_cap:.0f} ad/sa, darboğaz: {prod.get('bottleneck_stage')}. "
                f"[Hesaplanan] +%20 artışla saatlik çıkış {new_cap:.0f} ad/sa olur. "
                f"[Tahmin] En kısıtlı malzeme ({most_critical_mat['name'] if most_critical_mat else '-'}) "
                f"yaklaşık {hours_cov:.1f} saat içinde tükenir."
            ),
            recommended_action="Kapasite artışıyla eşzamanlı olarak emniyet stoğunu ve tedarik sıklığını artırın.",
            expected_impact="Günlük üretim artarken hammadde kaynaklı ani duruş yaşanmaz.",
            priority="Orta",
            suggested_decision_code="reallocate_capacity",
            mode_label=mode_label,
            is_live_ai=False,
        )

    # 3. Bottleneck question
    if "darboğaz" in q_lower or ("hangi makine" in q_lower and not failed_machines):
        return AIRecommendation(
            problem_identification=f"Ana Darboğaz: {prod.get('bottleneck_stage')} — {prod.get('bottleneck_machine')}",
            explanation=(
                f"[Gerçek Veri] Teorik hat kapasitesi {nominal_cap:.0f} ad/sa, anlık etkin kapasite {current_cap:.0f} ad/sa. "
                f"[Hesaplanan] OEE Skoru %{prod.get('oee_score_pct', 100.0):.1f}. "
                f"[Tahmin] Darboğaz iyileştirilmeden üst aşamalardaki kapasite artışı çıktıya yansımaz."
            ),
            recommended_action=f"{prod.get('bottleneck_stage')} aşamasına destek kapasite kaydırın veya darboğaz makine hızını optimize edin.",
            expected_impact="Hat dengelenir ve saatlik üretim kapasitesi yukarı taşınır.",
            priority="Yüksek" if current_cap < nominal_cap else "Orta",
            suggested_decision_code="reallocate_capacity",
            mode_label=mode_label,
            is_live_ai=False,
        )

    # 4. Raw material most likely to stop production
    if any(k in q_lower for k in ("stok", "hammadde", "malzeme", "durdur")) and (
        out_materials or critical_materials or delayed_materials or most_critical_mat
    ):
        risky_names = [m["name"] for m in out_materials + critical_materials]
        delayed_names = [
            f"{m['name']} (Varış: Saat {m['delivery_eta_hour']})"
            for m in delayed_materials
        ]
        crit_label = (
            f"{most_critical_mat['name']} (~{min_hours_left:.1f} sa dayanım)"
            if most_critical_mat and min_hours_left < float("inf")
            else "Yok"
        )
        return AIRecommendation(
            problem_identification="Hammadde Stok ve Tedarik Riski Tespit Edildi",
            explanation=(
                f"[Gerçek Veri] Riskli malzemeler: {', '.join(risky_names) or 'Yok'}. "
                f"Gecikmeli sevkiyatlar: {', '.join(delayed_names) or 'Yok'}. "
                f"[Hesaplanan] Üretimi durdurmaya en yakın malzeme: {crit_label}."
            ),
            recommended_action="Kritik ve yeniden sipariş noktası altındaki malzemeler için satın alma / stok takviyesi yapın.",
            expected_impact="Hammadde kaynaklı hat duruş riski ortadan kalkar ve vardiya hedefi korunur.",
            priority="Kritik" if out_materials else "Yüksek",
            suggested_decision_code="replenish_stock",
            mode_label=mode_label,
            is_live_ai=False,
        )

    # 5. Quality / cost reduction question
    if any(k in q_lower for k in ("hata", "kalite", "fire")) and eff_defect > 5.0:
        return AIRecommendation(
            problem_identification=f"Yüksek Kalite Hata Oranı (%{eff_defect:.2f})",
            explanation=(
                f"[Gerçek Veri] Hatalı ürün sayısı: {quality['defective_products']} adet, FPY: %{quality.get('fpy_pct', 97.5):.1f}. "
                f"[Hesaplanan] Kalitesizlik maliyeti (COPQ): {quality.get('cost_of_poor_quality', 0):,.0f} TL. "
                f"[Tahmin] Müdahale edilmezse her saat ekstra hurda ve yeniden işleme maliyeti oluşur."
            ),
            recommended_action="Kalite kontrol denetim seviyesini 2.0x düzeyine çıkarın.",
            expected_impact="Etkin hata oranı yarı yarıya azalır, FPY ve katkı marjı yükselir.",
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
        issues.append("Tükenen hammadde: " + ", ".join(m["name"] for m in out_materials))
    if critical_materials:
        issues.append("Kritik/Düşük stok: " + ", ".join(m["name"] for m in critical_materials))
    if eff_defect > 5.0:
        issues.append(f"Yüksek hata oranı: %{eff_defect:.2f}")
    if speed_mult < 1.0:
        issues.append(f"Düşürülmüş hat hızı: {speed_mult:.2f}x")

    if failed_machines:
        primary = failed_machines[0]
        return AIRecommendation(
            problem_identification=f"{primary['name']} ({primary['machine_id']}) Arızası Üretimi Düşürüyor",
            explanation=(
                f"[Gerçek Veri] {primary['machine_id']} arızalı, duruş süresi: {primary['downtime_hours']:.1f} sa. "
                f"[Hesaplanan] Saatlik kapasite {current_cap:.0f} ad/sa seviyesine geriledi (teorik: {nominal_cap:.0f} ad/sa), "
                f"OEE: %{prod.get('oee_score_pct', 0):.1f}. Tespitler: {'; '.join(issues)}."
            ),
            recommended_action=f"Öncelikli olarak {primary['machine_id']} ({primary['name']}) makinesini onarın.",
            expected_impact=f"Saatlik hat kapasitesi ve makine kullanılabilirliği tam kapasiteye ({nominal_cap:.0f} ad/sa) geri döner.",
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
                f"[Gerçek Veri] Riskli stoklar: {names}. "
                f"[Hesaplanan] En yakın tükenme: {most_critical_mat['name'] if most_critical_mat else '-'} (~{min_hours_left:.1f} sa). "
                f"[Tahmin] Tedarik sağlanmazsa hat durabilir."
            ),
            recommended_action="Kritik stoktaki hammaddeler için acil stok takviyesi veya satın alma siparişi oluşturun.",
            expected_impact=f"Üretim kesintisi önlenir ve saatlik {nominal_cap:.0f} ad/sa akış sürdürülür.",
            priority="Kritik" if out_materials else "Yüksek",
            suggested_decision_code="replenish_stock",
            mode_label=mode_label,
            is_live_ai=False,
        )

    if eff_defect > 5.0:
        return AIRecommendation(
            problem_identification=f"Kalite Kaybı — Etkin Hata Oranı %{eff_defect:.2f}",
            explanation=(
                f"[Gerçek Veri] Net kalite başarı oranı %{quality['quality_rate_pct']:.1f}. "
                f"[Hesaplanan] COPQ maliyeti {quality.get('cost_of_poor_quality', 0):,.0f} TL."
            ),
            recommended_action="Kalite denetim seviyesini artırarak (2.0x) hatalı çıkışları azaltın.",
            expected_impact="Hatalı ürün oranı yarıya iner ve kârlılık artar.",
            priority="Yüksek",
            suggested_decision_code="increase_inspection",
            mode_label=mode_label,
            is_live_ai=False,
        )

    if maintenance_machines or idle_machines or speed_mult < 1.0:
        return AIRecommendation(
            problem_identification="Kapasite Kısıtı / Yavaşlatılmış Hat Operasyonu",
            explanation=(
                f"[Gerçek Veri] Anlık kapasite {current_cap:.0f} ad/sa, hız çarpanı {speed_mult:.2f}x. "
                f"[Hesaplanan] Teorik kapasiteye ({nominal_cap:.0f} ad/sa) göre kapasite kaybı mevcut."
            ),
            recommended_action="Hat hızını 1.0x normal seviyeye döndürün veya bekleyen makineleri devreye alın.",
            expected_impact=f"Saatlik üretim hızı nominal {nominal_cap:.0f} ad/sa değerine yükselir.",
            priority="Orta",
            suggested_decision_code="restore_speed" if speed_mult < 1.0 else "reallocate_capacity",
            mode_label=mode_label,
            is_live_ai=False,
        )

    # Healthy baseline factory status
    return AIRecommendation(
        problem_identification="Kritik Üretim Problemi Tespit Edilmedi",
        explanation=(
            f"[Gerçek Veri] Saat {context['current_hour']}, üretim: {prod['actual_production']}/{daily_target} adet, "
            f"aktif olay: {len(incidents)}. "
            f"[Hesaplanan] OEE: %{prod.get('oee_score_pct', 100.0):.1f}, Verimlilik: %{prod['production_efficiency_pct']:.1f}, "
            f"Darboğaz: {prod.get('bottleneck_stage')}."
        ),
        recommended_action="Mevcut tempoyu koruyun; darboğaz istasyonunda kapasite dengelemesi değerlendirilebilir.",
        expected_impact=f"Günlük {daily_target} adet hedefi vardiya sonunda güvenle karşılanır.",
        priority="Düşük",
        suggested_decision_code="reallocate_capacity",
        mode_label=mode_label,
        is_live_ai=False,
    )
