"""Proje analizi: vardiya değişimi, maliyet / başabaş ve girdi analizi.

Tüm parasal ve zaman değerleri VARSAYIM'dır.
"""
import os
import tempfile
from dataclasses import dataclass

import numpy as np
from scipy import stats

from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator
from app.simulation.output_analysis import Scenario, apply_scenario

SHIFT_HOURS = 8
SHIFTS_PER_DAY = 2
HOURLY_TARGET = 60
PRICE = 1450.0                 # satış fiyatı (TL/adet)
WAGE = 160.0                   # saatlik ücret (TL)
MACHINE_PRICE = 750_000.0      # yeni montaj makinesi (TL)
MACHINE_LIFE_DAYS = 5 * 300    # 5 yıl, yılda 300 gün


@dataclass
class Plan:
    name: str
    break_min: int = 30        # her vardiyanın 5. saatinde yemek molası
    handover_min: int = 15     # her vardiyanın 1. saatinde devir kaybı
    overlap: bool = False      # örtüşmeli devir: kayıp yok, fazla mesai ödenir
    parallel: bool = False     # MAK-02'ye paralel makine satın alınır
    technician: bool = False   # ek bakım teknisyeni: ortalama onarım 2 saat yerine 1 saat
    failure_pct: float = 2.0
    repair_hours: int = 2


def available_fraction(hour: int, plan: Plan) -> float:
    """Simülasyon saatinin (1'den başlar) üretime açık bölümü."""
    in_shift = (hour - 1) % SHIFT_HOURS + 1
    lost = 0
    if in_shift == 1 and not plan.overlap:
        lost = plan.handover_min
    if in_shift == 5:
        lost = plan.break_min
    return (60 - lost) / 60


def run_once(plan: Plan, seed: int, days: int = 5) -> dict:
    """Bir bağımsız tekrar; sonuçlar gün başına ortalamadır."""
    hours = days * SHIFTS_PER_DAY * SHIFT_HOURS
    repair = 1 if plan.technician else plan.repair_hours
    sc = Scenario(plan.name, failure_pct=plan.failure_pct, repair_hours=repair,
                  repair_distribution="Üstel",
                  line_capacity=100 if plan.parallel else None,
                  parallel_machine_of="MAK-02" if plan.parallel else None)
    with tempfile.TemporaryDirectory() as folder:
        sim = FactorySimulator(FactoryDatabase(os.path.join(folder, "p.db")))
        sim.save = lambda: None
        sim.settings.random_seed = seed
        apply_scenario(sim, sc, hours)
        crew = len(sim.workers)
        for hour in range(1, hours + 1):
            sim.settings.speed_multiplier = available_fraction(hour, plan)
            sim.step_one_hour()
        rec = sim.production_records
    made = sum(r.actual_output for r in rec) / days
    good = sum(r.accepted_output for r in rec) / days
    running = sum(r.material_cost + r.operating_cost + r.defect_cost for r in rec) / days
    extra = 0.0
    if plan.parallel:
        extra += MACHINE_PRICE / MACHINE_LIFE_DAYS
    if plan.technician:
        extra += WAGE * SHIFT_HOURS * SHIFTS_PER_DAY
    if plan.overlap:
        extra += crew * WAGE * (plan.handover_min / 60) * SHIFTS_PER_DAY
    cost = running + extra
    return {"made": made, "good": good, "cost": cost, "extra": extra,
            "unit_cost": cost / good, "profit": good * PRICE - cost,
            "service": good / (HOURLY_TARGET * SHIFT_HOURS * SHIFTS_PER_DAY) * 100}


def summarize_runs(plan: Plan, reps: int = 30, days: int = 5, seed: int = 1000) -> dict:
    """Ortalama, standart sapma ve %95 güven aralığı yarı genişliği."""
    runs = [run_once(plan, seed + i, days) for i in range(reps)]
    t = stats.t.ppf(0.975, reps - 1)
    out = {}
    for key in runs[0]:
        v = np.array([r[key] for r in runs])
        out[key] = {"mean": float(v.mean()), "std": float(v.std(ddof=1)),
                    "hw": float(t * v.std(ddof=1) / reps ** 0.5), "values": v.tolist()}
    return out


def breakeven(base: dict, alt: dict, investment: float = 0.0) -> dict:
    """Alternatifin günlük kâr farkı ve (yatırım varsa) geri ödeme süresi."""
    gain = alt["profit"]["mean"] - base["profit"]["mean"]
    days = None
    if investment and gain > 0:
        # amortisman nakit çıkışı değildir; geri ödeme nakit kazançla hesaplanır
        days = investment / (gain + investment / MACHINE_LIFE_DAYS)
    return {"daily_gain": gain, "payback_days": days}


def synthetic_repair_times(n: int = 100, mean: float = 2.0, seed: int = 42) -> np.ndarray:
    """Gerçek veri olmadığı için üretilen SAHTE onarım süreleri (saat)."""
    return np.round(np.random.default_rng(seed).exponential(mean, n), 3)


def fit_distributions(data) -> list:
    """Üstel, Normal, Log-normal, Gamma ve Uniform için ki-kare ve K-S testi."""
    x = np.asarray(data, dtype=float)
    if len(x) < 30 or np.any(x <= 0):
        raise ValueError("En az 30 pozitif gözlem gerekir.")
    fits = {
        "Üstel": (stats.expon, (0, x.mean()), 1),
        "Normal": (stats.norm, (x.mean(), x.std(ddof=1)), 2),
        "Log-normal": (stats.lognorm, stats.lognorm.fit(x, floc=0), 2),
        "Gamma": (stats.gamma, stats.gamma.fit(x, floc=0), 2),
        "Uniform": (stats.uniform, (x.min(), x.max() - x.min()), 2),
    }
    bins = 8
    rows = []
    for name, (dist, params, k) in fits.items():
        edges = dist.ppf(np.linspace(0, 1, bins + 1), *params)
        edges[0], edges[-1] = -np.inf, np.inf
        observed = np.histogram(x, edges)[0]
        expected = len(x) / bins
        chi2 = float(((observed - expected) ** 2 / expected).sum())
        ks = stats.kstest(x, dist.cdf, args=params)
        rows.append({"dist": name, "chi2": chi2, "chi2_p": float(stats.chi2.sf(chi2, bins - 1 - k)),
                     "ks": float(ks.statistic), "ks_p": float(ks.pvalue), "params": params})
    return sorted(rows, key=lambda r: r["ks"])
