"""Quality control simulation, defect breakdown tracking, and quality KPIs.

Calculates hourly accepted vs. defective items across the 4 defect categories
and exposes configurable quality parameters (defect rate and inspection level).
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


class QualityManager:
    """Manages quality control configuration and aggregate inspection statistics."""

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
        """Set inspection strictness multiplier (0.5 = relaxed, 2.0 = strict)."""
        if not 0.5 <= level <= 3.0:
            raise ValueError("Kalite denetim seviyesi 0.5 ile 3.0 arasında olmalıdır.")
        self.settings.inspection_level = round(float(level), 2)
        return self.settings.inspection_level

    def get_defect_breakdown(self) -> Dict[str, int]:
        """Aggregate defective item counts by defect type across all hours."""
        totals: Dict[str, int] = {defect_type: 0 for defect_type in DEFECT_TYPES}
        for record in self.quality_records:
            for defect_type in DEFECT_TYPES:
                totals[defect_type] += record.defect_breakdown.get(defect_type, 0)
        return totals

    def get_quality_summary(self) -> Dict[str, Any]:
        """Return overall quality metrics and category breakdown."""
        total_inspected = sum(r.inspected_count for r in self.quality_records)
        accepted_products = sum(r.accepted_count for r in self.quality_records)
        defective_products = sum(r.defective_count for r in self.quality_records)

        if total_inspected > 0:
            defect_rate_pct = round((defective_products / total_inspected) * 100.0, 2)
            quality_rate_pct = round((accepted_products / total_inspected) * 100.0, 2)
        else:
            effective_pct = round(compute_effective_defect_rate(self.settings) * 100.0, 2)
            defect_rate_pct = effective_pct
            quality_rate_pct = round(100.0 - effective_pct, 2)

        return {
            "total_inspected": total_inspected,
            "accepted_products": accepted_products,
            "defective_products": defective_products,
            "defect_rate_pct": defect_rate_pct,
            "quality_rate_pct": quality_rate_pct,
            "base_defect_rate_pct": round(self.settings.base_defect_rate * 100.0, 2),
            "effective_defect_rate_pct": round(
                compute_effective_defect_rate(self.settings) * 100.0, 2
            ),
            "inspection_level": self.settings.inspection_level,
            "defect_unit_cost": self.settings.defect_unit_cost,
            "total_defect_cost": round(
                defective_products * self.settings.defect_unit_cost, 2
            ),
            "defect_breakdown": self.get_defect_breakdown(),
        }
