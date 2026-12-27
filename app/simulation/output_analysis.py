"""Simülasyon çıktı analizi.

Bu modül, tek bir simülasyon koşusunun sonucuna güvenmek yerine, bağımsız tekrarlarla
(replikasyon) sonucun belirsizliğini ölçer. Adımlar:

  1. Performans ölçütlerini belirle (KPI_DEFINITIONS)
  2. Bitişli (terminating) benzetim: belirli bir ufku (örn. 5 vardiya = 40 saat) simüle et.
     Isınma dönemi yalnızca kararlı durum analizi için gerekir; verilirse ilk W saat atılır.
  3. Her tekrar farklı bir rastgele sayı tohumuyla çalışır (bağımsız tekrarlar)
  4. Her ölçüt için ortalama, standart sapma ve t tabanlı güven aralığı hesapla
  5. Yarı genişlik hedefi tutmuyorsa gereken tekrar sayısını hesapla / tekrar ekle
  6. Alternatif sistemleri AYNI tohumlarla (ortak rastgele sayılar) çalıştırıp
     eşleştirilmiş farkın güven aralığıyla karşılaştır (Bonferroni düzeltmesiyle)

İstatistik kısmı tamamen standart kütüphane ile yazılmıştır (scipy gerekmez).
"""

import math
import os
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator

# =====================================================================================
# İstatistik: t dağılımı, özet, gereken tekrar sayısı, eşleştirilmiş fark
# =====================================================================================


def _betacf(a: float, b: float, x: float) -> float:
    """Tamamlanmamış beta fonksiyonu için sürekli kesir (Lentz yöntemi)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Düzenlenmiş tamamlanmamış beta fonksiyonu I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_cdf(t: float, df: float) -> float:
    """Student t dağılımının birikimli dağılım fonksiyonu."""
    tail = 0.5 * _betainc(df / 2.0, 0.5, df / (df + t * t))
    return 1.0 - tail if t > 0 else tail


def t_quantile(p: float, df: float) -> float:
    """Student t dağılımının p. kuantili (örn. p=0,975 ve df=9 için 2,262)."""
    if not 0.0 < p < 1.0:
        raise ValueError("p, 0 ile 1 arasında olmalıdır.")
    if df < 1:
        raise ValueError("Serbestlik derecesi en az 1 olmalıdır.")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_quantile(1.0 - p, df)
    lo, hi = 0.0, 1.0
    while t_cdf(hi, df) < p:
        hi *= 2.0
        if hi > 1e8:
            break
    for _ in range(200):                      # ikiye bölme
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return 0.5 * (lo + hi)


@dataclass(frozen=True)
class Summary:
    n: int
    mean: float
    std: float
    half_width: float
    low: float
    high: float

    @property
    def rel_half_width(self) -> float:
        """Yarı genişliğin ortalamaya oranı (ortalama 0 ise sonsuz)."""
        return abs(self.half_width / self.mean) if self.mean else (0.0 if self.half_width == 0 else math.inf)


def summarize(values: Sequence[float], confidence: float = 0.95) -> Summary:
    """Ortalama, örneklem standart sapması ve t tabanlı güven aralığı."""
    n = len(values)
    if n < 2:
        raise ValueError("Güven aralığı için en az 2 tekrar gerekir.")
    if not 0.0 < confidence < 1.0:
        raise ValueError("Güven düzeyi 0 ile 1 arasında olmalıdır.")
    mean = math.fsum(values) / n
    var = math.fsum((v - mean) ** 2 for v in values) / (n - 1)
    std = math.sqrt(var)
    half = t_quantile(1.0 - (1.0 - confidence) / 2.0, n - 1) * std / math.sqrt(n)
    return Summary(n, mean, std, half, mean - half, mean + half)


def required_replications(values: Sequence[float], target_rel_half_width: float,
                          confidence: float = 0.95, max_n: int = 100_000) -> int:
    """Göreli yarı genişliği hedefin altına indirmek için gereken toplam tekrar sayısı.

    n* = (t(1-a/2, n-1) * s / e)^2 ,  e = hedef * |ortalama|   (t, n'ye bağlı olduğundan döngüyle)
    """
    s = summarize(values, confidence)
    if s.std == 0.0:
        return s.n
    if s.mean == 0.0:
        raise ValueError("Ortalama 0 olduğundan göreli hassasiyet tanımsızdır.")
    if target_rel_half_width <= 0:
        raise ValueError("Hedef göreli yarı genişlik pozitif olmalıdır.")
    eps = target_rel_half_width * abs(s.mean)
    n = max(2, s.n)
    while n < max_n:
        needed = math.ceil((t_quantile(1.0 - (1.0 - confidence) / 2.0, n - 1) * s.std / eps) ** 2)
        if needed <= n:
            return max(s.n, n)
        n = needed
    return max_n


def paired_difference(a: Sequence[float], b: Sequence[float], confidence: float = 0.95) -> Summary:
    """Eşleştirilmiş fark (a - b) için güven aralığı. İkisi de aynı tohumlarla üretilmiş olmalı."""
    if len(a) != len(b):
        raise ValueError("Eşleştirilmiş karşılaştırma için iki alternatifin tekrar sayısı eşit olmalıdır.")
    return summarize([x - y for x, y in zip(a, b)], confidence)


# =====================================================================================
# Performans ölçütleri
# =====================================================================================


@dataclass(frozen=True)
class Kpi:
    key: str
    label: str
    unit: str
    higher_is_better: bool
    compute: Callable[[list], float]


def _sum(records, attr: str) -> float:
    return float(sum(getattr(r, attr) for r in records))


def _ratio(num: float, den: float) -> float:
    return num / den if den else 0.0


def _total_cost(records) -> float:
    return sum(r.material_cost + r.operating_cost + r.defect_cost + r.holding_cost for r in records)


KPI_DEFINITIONS: Dict[str, Kpi] = {k.key: k for k in [
    Kpi("uretim", "Kabul Edilen Üretim", "adet", True, lambda r: _sum(r, "accepted_output")),
    Kpi("hedef", "Hedefe Ulaşma", "%", True,
        lambda r: 100.0 * _ratio(_sum(r, "accepted_output"), _sum(r, "planned_output"))),
    Kpi("hata", "Hata Oranı", "%", False,
        lambda r: 100.0 * _ratio(_sum(r, "defective_output"), _sum(r, "actual_output"))),
    Kpi("kullanilabilirlik", "Makine Kullanılabilirliği", "%", True,
        lambda r: _ratio(_sum(r, "machine_availability"), len(r))),      # kayıtta zaten yüzde
    Kpi("durus", "Toplam Duruş", "makine·saat", False, lambda r: _sum(r, "downtime_hours")),
    Kpi("oee", "OEE", "%", True, lambda r: _ratio(_sum(r, "oee_score"), len(r))),
    Kpi("birim_maliyet", "Birim Maliyet", "TL/adet", False,
        lambda r: _ratio(_total_cost(r), _sum(r, "accepted_output"))),
    Kpi("marj", "Katkı Marjı", "TL", True, lambda r: _sum(r, "revenue") - _total_cost(r)),
]}


# =====================================================================================
# Senaryo tanımı ve tek bir tekrarın çalıştırılması
# =====================================================================================


@dataclass(frozen=True)
class Scenario:
    """Bir alternatif sistem. Boş bırakılan alan, fabrikanın varsayılan değerini korur."""

    name: str
    failure_pct: float = 0.0                       # her makine için saatlik arıza olasılığı (%)
    repair_hours: int = 2                          # ortalama onarım süresi (saat)
    repair_distribution: str = "Sabit"             # Sabit / Üstel / Üçgen
    defect_rate_pct: Optional[float] = None        # temel hata oranı (%)
    line_capacity: Optional[float] = None          # merkezi hat kapasitesi (adet/saat)
    parallel_machine_of: Optional[str] = None      # bu makineyle paralel yeni makine (+ ekibi)
    ensure_material_cover: bool = True             # stok, ufuk boyunca yetecek kadar tamamlansın
    description: str = ""


def _ensure_material_cover(sim: FactorySimulator, hours: int) -> None:
    """Hammadde yetersizliği sonuçları bozmasın: stoğu ufuk boyunca yetecek seviyeye çıkar."""
    capacity = max(sim.settings.configured_hourly_capacity, sim.get_current_hourly_capacity())
    for m in list(sim.materials):
        need = m.consumption_per_unit * capacity * hours * 1.1
        if m.current_stock < need:
            sim.edit_material(
                original_material_id=m.material_id, new_material_id=m.material_id, name=m.name,
                current_stock=need, min_stock=m.min_stock, safety_stock=m.safety_stock,
                reorder_point=m.reorder_point, max_stock=max(m.max_stock, need * 1.2), unit=m.unit,
                unit_cost=m.unit_cost, consumption_per_unit=m.consumption_per_unit,
            )


def apply_scenario(sim: FactorySimulator, sc: Scenario, hours: int) -> None:
    """Senaryo parametrelerini yeni kurulmuş bir fabrikaya uygula."""
    for m in list(sim.machines):
        sim.configure_machine(
            m.machine_id, name=m.name, capacity_per_hour=m.capacity_per_hour,
            processing_time_min=m.processing_time_min, operating_speed=m.operating_speed,
            failure_probability=sc.failure_pct / 100.0, avg_repair_hours=sc.repair_hours,
            maintenance_duration_hours=m.maintenance_duration_hours,
            maintenance_interval_hours=m.maintenance_interval_hours,
            hourly_operating_cost=m.hourly_operating_cost, repair_distribution=sc.repair_distribution,
        )
    if sc.defect_rate_pct is not None:
        sim.set_defect_rate(sc.defect_rate_pct / 100.0)
    if sc.line_capacity is not None:
        s = sim.settings
        sim.configure_production_parameters(
            sc.line_capacity, s.shift_hours, s.num_shifts, s.working_days_per_week,
            s.num_production_lines, s.daily_target, s.speed_multiplier)
    if sc.parallel_machine_of:
        base = next(m for m in sim.machines if m.machine_id == sc.parallel_machine_of)
        sim.add_machine(f"{base.name} (Paralel)", base.machine_id, base.capacity_per_hour,
                        base.hourly_operating_cost, base.required_operators, hire_crew=True)
    if sc.ensure_material_cover:
        _ensure_material_cover(sim, hours)


def run_replication(sc: Scenario, seed: int, hours: int, warmup: int = 0) -> Dict[str, float]:
    """Tek bağımsız tekrar: yeni fabrika kur, senaryoyu uygula, `hours` saat çalıştır, KPI'ları ver.

    Veritabanına yazma kapatılır (tekrarlar için gerekmez ve çok yavaşlatır).
    İlk `warmup` saatin kayıtları ölçütlerden çıkarılır.
    """
    if hours < 1 or warmup < 0 or warmup >= hours:
        raise ValueError("Simülasyon süresi en az 1 saat olmalı ve ısınma süresi bundan kısa olmalıdır.")
    with tempfile.TemporaryDirectory() as folder:
        sim = FactorySimulator(FactoryDatabase(os.path.join(folder, "rep.db")))
        sim.save = lambda: None                              # type: ignore[method-assign]
        sim.settings.random_seed = seed
        apply_scenario(sim, sc, hours)
        for _ in range(hours):
            sim.step_one_hour()
        records = [r for r in sim.production_records if r.hour > warmup]
        return {key: kpi.compute(records) for key, kpi in KPI_DEFINITIONS.items()}


# =====================================================================================
# Çalışma (study): birden fazla senaryo x birden fazla tekrar
# =====================================================================================


@dataclass
class StudyResult:
    scenarios: List[Scenario]
    hours: int
    warmup: int
    base_seed: int
    # samples[senaryo adı][kpi anahtarı] = tekrar başına değerler (tohum sırasıyla)
    samples: Dict[str, Dict[str, List[float]]] = field(default_factory=dict)

    @property
    def replications(self) -> int:
        first = next(iter(self.samples.values()), {})
        return len(next(iter(first.values()), []))


def run_study(scenarios: Sequence[Scenario], hours: int, warmup: int, replications: int,
              base_seed: int = 1000, progress: Optional[Callable[[float], None]] = None) -> StudyResult:
    """Her senaryoyu AYNI tohumlarla (base_seed + i) çalıştır: ortak rastgele sayılar."""
    names = [s.name for s in scenarios]
    if len(set(names)) != len(names):
        raise ValueError("Senaryo adları benzersiz olmalıdır.")
    if replications < 2:
        raise ValueError("En az 2 tekrar gerekir.")
    result = StudyResult(list(scenarios), hours, warmup, base_seed,
                         {s.name: {k: [] for k in KPI_DEFINITIONS} for s in scenarios})
    total = len(scenarios) * replications
    done = 0
    for sc in scenarios:
        for i in range(replications):
            values = run_replication(sc, base_seed + i, hours, warmup)
            for key, v in values.items():
                result.samples[sc.name][key].append(v)
            done += 1
            if progress:
                progress(done / total)
    return result


def run_until_precision(sc: Scenario, kpi_key: str, hours: int, warmup: int, target_rel_half_width: float,
                        confidence: float = 0.95, base_seed: int = 1000, initial: int = 10,
                        max_reps: int = 300) -> List[float]:
    """Seçilen ölçütün göreli yarı genişliği hedefe inene kadar tekrar ekle (ardışık yöntem)."""
    values = [run_replication(sc, base_seed + i, hours, warmup)[kpi_key] for i in range(initial)]
    while len(values) < max_reps:
        s = summarize(values, confidence)
        if s.std == 0 or s.rel_half_width <= target_rel_half_width:
            break
        need = required_replications(values, target_rel_half_width, confidence, max_n=max_reps)
        target_n = min(max_reps, max(len(values) + 1, need))
        values += [run_replication(sc, base_seed + i, hours, warmup)[kpi_key]
                   for i in range(len(values), target_n)]
    return values


def summary_table(result: StudyResult, confidence: float = 0.95) -> List[dict]:
    """Her senaryo ve ölçüt için özet satırları."""
    rows = []
    for sc in result.scenarios:
        for key, kpi in KPI_DEFINITIONS.items():
            s = summarize(result.samples[sc.name][key], confidence)
            rows.append({"senaryo": sc.name, "kpi": key, "ölçüt": f"{kpi.label} ({kpi.unit})", "n": s.n,
                         "ortalama": s.mean, "std": s.std, "yarı genişlik": s.half_width,
                         "alt": s.low, "üst": s.high, "göreli yarı genişlik %": 100 * s.rel_half_width})
    return rows


def compare_to_baseline(result: StudyResult, baseline: str, confidence: float = 0.95) -> List[dict]:
    """Her alternatifi baz sistemle, eşleştirilmiş farkla karşılaştır (Bonferroni düzeltmeli)."""
    others = [s.name for s in result.scenarios if s.name != baseline]
    if baseline not in result.samples:
        raise ValueError("Baz senaryo bulunamadı.")
    if not others:
        return []
    adjusted = 1.0 - (1.0 - confidence) / len(others)        # k karşılaştırma için Bonferroni
    rows = []
    for name in others:
        for key, kpi in KPI_DEFINITIONS.items():
            d = paired_difference(result.samples[name][key], result.samples[baseline][key], adjusted)
            significant = d.low > 0 or d.high < 0
            if not significant:
                verdict = "Fark anlamlı değil"
            elif (d.mean > 0) == kpi.higher_is_better:
                verdict = "Baz sistemden daha iyi"
            else:
                verdict = "Baz sistemden daha kötü"
            rows.append({"senaryo": name, "kpi": key, "ölçüt": f"{kpi.label} ({kpi.unit})",
                         "fark (alt. − baz)": d.mean, "alt": d.low, "üst": d.high,
                         "anlamlı": significant, "karar": verdict, "güven düzeyi": adjusted})
    return rows
