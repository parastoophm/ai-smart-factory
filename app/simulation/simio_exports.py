"""Simio-tarzı dışa aktarma, duyarlılık (Tornado) ve model yönetişimi yardımcıları."""

from __future__ import annotations

import csv
import io
from dataclasses import replace
from typing import Dict, List, Sequence

from app.simulation.output_analysis import (
    KPI_DEFINITIONS,
    Scenario,
    StudyResult,
    compare_to_baseline,
    run_study,
    summarize,
    summary_table,
)


def build_pivot_rows(result: StudyResult, confidence: float = 0.95) -> List[dict]:
    """StudyResult verisinden Pivot Grid benzeri düz tablo üretir."""
    rows: List[dict] = []
    for row in summary_table(result, confidence=confidence):
        kpi_key = row["kpi"]
        kpi = KPI_DEFINITIONS[kpi_key]
        rows.append({
            "ObjectType": "SystemKPI",
            "ObjectName": kpi.label,
            "Scenario": row["senaryo"],
            "Unit": kpi.unit,
            "Observations": row["n"],
            "Average": round(row["ortalama"], 4),
            "StdDev": round(row["std"], 4),
            "HalfWidth": round(row["yarı genişlik"], 4),
            "CI_Low": round(row["alt"], 4),
            "CI_High": round(row["üst"], 4),
            "RelHalfWidth_Pct": round(row["göreli yarı genişlik %"], 2),
        })
    return rows


def replications_to_csv(result: StudyResult) -> str:
    """Tekrar bazlı ham örnekleri CSV metnine çevirir."""
    buf = io.StringIO()
    kpi_keys = list(KPI_DEFINITIONS.keys())
    writer = csv.writer(buf)
    writer.writerow(["scenario", "replication", "seed", *kpi_keys])
    reps = result.replications
    for sc in result.scenarios:
        for i in range(reps):
            vals = [result.samples[sc.name][k][i] for k in kpi_keys]
            writer.writerow([sc.name, i + 1, result.base_seed + i, *vals])
    return buf.getvalue()


def pivot_to_csv(result: StudyResult, confidence: float = 0.95) -> str:
    """Pivot özet tablosunu CSV metnine çevirir."""
    rows = build_pivot_rows(result, confidence=confidence)
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def run_tornado_sensitivity(
    base_scenario: Scenario,
    kpi_key: str,
    hours: int,
    warmup: int,
    replications: int,
    base_seed: int = 1000,
    pct_delta: float = 0.20,
) -> List[dict]:
    """Seçili parametreleri ±pct_delta değiştirerek Tornado duyarlılık tablosu üretir."""
    base_study = run_study([base_scenario], hours, warmup, replications, base_seed=base_seed)
    base_mean = summarize(base_study.samples[base_scenario.name][kpi_key]).mean

    perturbations = [
        (
            "Saatlik Arıza (%)",
            replace(base_scenario, name="__low_fail", failure_pct=max(0.0, base_scenario.failure_pct * (1 - pct_delta))),
            replace(base_scenario, name="__high_fail", failure_pct=base_scenario.failure_pct * (1 + pct_delta) if base_scenario.failure_pct > 0 else pct_delta * 10),
        ),
        (
            "Onarım Süresi (saat)",
            replace(base_scenario, name="__low_rep", repair_hours=max(1, int(round(base_scenario.repair_hours * (1 - pct_delta))))),
            replace(base_scenario, name="__high_rep", repair_hours=max(1, int(round(base_scenario.repair_hours * (1 + pct_delta))))),
        ),
    ]

    if base_scenario.defect_rate_pct is not None:
        perturbations.append((
            "Hata Oranı (%)",
            replace(base_scenario, name="__low_def", defect_rate_pct=max(0.0, base_scenario.defect_rate_pct * (1 - pct_delta))),
            replace(base_scenario, name="__high_def", defect_rate_pct=base_scenario.defect_rate_pct * (1 + pct_delta)),
        ))

    results: List[dict] = []
    for param_name, low_sc, high_sc in perturbations:
        low_study = run_study([low_sc], hours, warmup, replications, base_seed=base_seed)
        high_study = run_study([high_sc], hours, warmup, replications, base_seed=base_seed)
        low_mean = summarize(low_study.samples[low_sc.name][kpi_key]).mean
        high_mean = summarize(high_study.samples[high_sc.name][kpi_key]).mean
        swing = abs(high_mean - low_mean)
        results.append({
            "parametre": param_name,
            "düşük_etki": low_mean - base_mean,
            "yüksek_etki": high_mean - base_mean,
            "salınım_genişliği": swing,
        })

    results.sort(key=lambda r: r["salınım_genişliği"], reverse=True)
    return results


def governance_report(scenarios: Sequence[Scenario]) -> Dict[str, object]:
    """Modelin gerçek sınırlarını ve Simio farklarını dürüstçe özetler."""
    return {
        "stochastic_elements": [
            "Makine arıza oluşumu (failure_pct)",
            "Onarım süresi örnekleme akışı (Sabit / Üstel / Üçgen) ve periyodik/planlı bakım",
            "Hata/kusur oranı (motor tarafında)",
        ],
        "deterministic_or_missing_elements": [
            "İşlem süreleri ve talep deterministik/sabit",
            "supplier_reliability hesaplamaya dahil değil (yalnızca arayüzde görünür)",
            "Entity bazlı TimeInSystem ve istasyon kuyruk tamponu metrikleri üretilmiyor",
        ],
        "scenario_count": len(scenarios),
        "comparison_method": "CRN (ortak rastgele sayılar) + eşleştirilmiş t-GA + Bonferroni",
    }


def comparison_summary(result: StudyResult, baseline: str, confidence: float = 0.95) -> List[dict]:
    """Mevcut compare_to_baseline çıktısını raporlamaya hazır hale getirir."""
    return compare_to_baseline(result, baseline=baseline, confidence=confidence)
