"""Quality control simulation, FPY, rework/scrap, COPQ, and Pareto analysis.

Calculates hourly accepted vs. defective items across the 4 defect categories,
rework vs. scrap splits, Cost of Poor Quality (COPQ), and First Pass Yield (FPY).
"""

import random
from typing import Any, Dict, List, Tuple

from app.data.models import DEFECT_TYPES, QualityRecord, SimulationSettings


def compute_effective_defect_rate(settings: SimulationSettings) -> float:
    """Compute effective defect probability from base rate and inspection level."""
    effective_rate = settings.base_defect_rate / max(0.5, settings.inspection_level)
    return min(0.95, max(0.0, effective_rate))


def simulate_hourly_quality(
    actual_output: int,
    settings: SimulationSettings,
    hour: int,
) -> Tuple[int, int, Dict[str, int]]:
    """Simulate defective vs. accepted items deterministically for one hour."""
    breakdown: Dict[str, int] = {defect_type: 0 for defect_type in DEFECT_TYPES}
    if actual_output <= 0:
        return 0, 0, breakdown

    effective_rate = compute_effective_defect_rate(settings)
    rng = random.Random(settings.random_seed + hour * 101)
    defective_count = 0

    for _ in range(actual_output):
        if rng.random() < effective_rate:
            defective_count += 1
            defect_type = rng.choice(DEFECT_TYPES)
            breakdown[defect_type] += 1

    accepted_count = actual_output - defective_count
    return accepted_count, defective_count, breakdown


def split_rework_and_scrap(
    defective_count: int, settings: SimulationSettings
) -> Tuple[int, int, float, float]:
    """Split defective units into rework and scrap quantities and costs."""
    if defective_count <= 0:
        return 0, 0, 0.0, 0.0

    total_share = settings.rework_rate + settings.scrap_rate
    rework_share = (settings.rework_rate / total_share) if total_share > 0 else 0.5
    rework_count = round(defective_count * rework_share)
    scrap_count = max(0, defective_count - rework_count)

    rework_cost = round(rework_count * settings.rework_unit_cost, 2)
    scrap_cost = round(scrap_count * settings.defect_unit_cost, 2)
    return rework_count, scrap_count, rework_cost, scrap_cost


class QualityManager:
    """Manages quality control configuration, FPY, COPQ, and Pareto statistics."""

    def __init__(
        self, settings: SimulationSettings, quality_records: List[QualityRecord]
    ) -> None:
        self.settings = settings
        self.quality_records = quality_records

    def set_defect_rate(self, rate: float) -> float:
        """Set base defect rate as a decimal fraction (e.g. 0.15 for 15%)."""
        if not 0.0 <= rate <= 0.80:
            raise ValueError("Hata oranı %0 ile %80 (0.0 - 0.80) arasında olmalıdır.")
        self.settings.base_defect_rate = round(float(rate), 4)
        return self.settings.base_defect_rate

    def set_inspection_level(self, level: float) -> float:
        """Set inspection strictness multiplier (0.5 = relaxed, 3.0 = strict)."""
        if not 0.5 <= level <= 3.0:
            raise ValueError("Kalite denetim seviyesi 0.5 ile 3.0 arasında olmalıdır.")
        self.settings.inspection_level = round(float(level), 2)
        return self.settings.inspection_level

    def configure_quality_parameters(
        self,
        base_defect_rate: float,
        inspection_level: float,
        inspection_capacity_per_hour: float,
        rework_rate: float,
        scrap_rate: float,
        rework_unit_cost: float,
        scrap_unit_cost: float,
        qc_hourly_cost: float,
    ) -> None:
        """Validate and apply all configurable quality parameters."""
        if not 0.0 <= base_defect_rate <= 0.80:
            raise ValueError("Temel hata oranı %0 ile %80 arasında olmalıdır.")
        if not 0.5 <= inspection_level <= 3.0:
            raise ValueError("Denetim seviyesi 0.5 ile 3.0 arasında olmalıdır.")
        if inspection_capacity_per_hour <= 0 or inspection_capacity_per_hour > 10000:
            raise ValueError("Denetim kapasitesi 1 ile 10.000 arasında olmalıdır.")
        if rework_rate < 0 or scrap_rate < 0 or (rework_rate + scrap_rate) <= 0:
            raise ValueError("Yeniden işleme ve hurda oranları toplamı 0'dan büyük olmalıdır.")
        if rework_unit_cost < 0 or scrap_unit_cost < 0 or qc_hourly_cost < 0:
            raise ValueError("Kalite maliyetleri negatif olamaz.")

        total = rework_rate + scrap_rate
        self.settings.base_defect_rate = round(float(base_defect_rate), 4)
        self.settings.inspection_level = round(float(inspection_level), 2)
        self.settings.inspection_capacity_per_hour = round(float(inspection_capacity_per_hour), 1)
        self.settings.rework_rate = round(float(rework_rate / total), 3)
        self.settings.scrap_rate = round(float(scrap_rate / total), 3)
        self.settings.rework_unit_cost = round(float(rework_unit_cost), 2)
        self.settings.defect_unit_cost = round(float(scrap_unit_cost), 2)
        self.settings.qc_hourly_cost = round(float(qc_hourly_cost), 2)

    def get_defect_breakdown(self) -> Dict[str, int]:
        """Aggregate defective item counts by defect type across all hours."""
        totals: Dict[str, int] = {defect_type: 0 for defect_type in DEFECT_TYPES}
        for record in self.quality_records:
            for defect_type in DEFECT_TYPES:
                totals[defect_type] += record.defect_breakdown.get(defect_type, 0)
        return totals

    def get_pareto_analysis(self) -> List[Dict[str, Any]]:
        """Return defect categories sorted descending with cumulative percentage."""
        breakdown = self.get_defect_breakdown()
        total = sum(breakdown.values())
        sorted_items = sorted(breakdown.items(), key=lambda x: x[1], reverse=True)
        rows: List[Dict[str, Any]] = []
        cumulative = 0
        for dtype, count in sorted_items:
            cumulative += count
            share_pct = round((count / total) * 100.0, 1) if total > 0 else 0.0
            cum_pct = round((cumulative / total) * 100.0, 1) if total > 0 else 0.0
            rows.append(
                {
                    "defect_type": dtype,
                    "count": count,
                    "share_pct": share_pct,
                    "cumulative_pct": cum_pct,
                }
            )
        return rows

    def get_quality_summary(self) -> Dict[str, Any]:
        """Return FPY, rework/scrap metrics, COPQ, and defect breakdown."""
        total_inspected = sum(r.inspected_count for r in self.quality_records)
        accepted_products = sum(r.accepted_count for r in self.quality_records)
        defective_products = sum(r.defective_count for r in self.quality_records)
        total_rework = sum(r.rework_count for r in self.quality_records)
        total_scrap = sum(r.scrap_count for r in self.quality_records)
        total_rework_cost = round(sum(r.rework_cost for r in self.quality_records), 2)
        total_scrap_cost = round(sum(r.scrap_cost for r in self.quality_records), 2)
        total_qc_cost = round(sum(r.qc_cost for r in self.quality_records), 2)

        if total_inspected > 0:
            defect_rate_pct = round((defective_products / total_inspected) * 100.0, 2)
            quality_rate_pct = round((accepted_products / total_inspected) * 100.0, 2)
            fpy_pct = quality_rate_pct
            rework_pct = round((total_rework / total_inspected) * 100.0, 2)
            scrap_pct = round((total_scrap / total_inspected) * 100.0, 2)
        else:
            effective_pct = round(compute_effective_defect_rate(self.settings) * 100.0, 2)
            defect_rate_pct = effective_pct
            quality_rate_pct = round(100.0 - effective_pct, 2)
            fpy_pct = quality_rate_pct
            rework_pct = round(effective_pct * self.settings.rework_rate, 2)
            scrap_pct = round(effective_pct * self.settings.scrap_rate, 2)

        copq = round(total_rework_cost + total_scrap_cost + total_qc_cost, 2)

        return {
            "total_inspected": total_inspected,
            "accepted_products": accepted_products,
            "defective_products": defective_products,
            "rework_count": total_rework,
            "scrap_count": total_scrap,
            "defect_rate_pct": defect_rate_pct,
            "quality_rate_pct": quality_rate_pct,
            "fpy_pct": fpy_pct,
            "rework_rate_pct": rework_pct,
            "scrap_rate_pct": scrap_pct,
            "base_defect_rate_pct": round(self.settings.base_defect_rate * 100.0, 2),
            "effective_defect_rate_pct": round(
                compute_effective_defect_rate(self.settings) * 100.0, 2
            ),
            "inspection_level": self.settings.inspection_level,
            "inspection_capacity_per_hour": self.settings.inspection_capacity_per_hour,
            "defect_unit_cost": self.settings.defect_unit_cost,
            "total_defect_cost": round(
                defective_products * self.settings.defect_unit_cost, 2
            ),
            "total_rework_cost": total_rework_cost,
            "total_scrap_cost": total_scrap_cost,
            "total_qc_cost": total_qc_cost,
            "cost_of_poor_quality": copq,
            "defect_breakdown": self.get_defect_breakdown(),
            "pareto": self.get_pareto_analysis(),
        }
