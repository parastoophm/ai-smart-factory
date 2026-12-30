"""Core production step calculation engine.

Calculates hourly factory throughput from central configuration, sequential stage
capacities, machine speeds and availability, raw material stock constraints,
quality inspection capacity & defect rates, OEE, and full operational costs.
"""

from typing import Dict, List, Tuple

from app.data.models import (
    MACHINE_STATUS_RUNNING,
    CustomerOrder,
    HourlyProductionRecord,
    Machine,
    Material,
    ProductionStage,
    QualityRecord,
    SimulationSettings,
    StockMovement,
)
from app.simulation.quality import simulate_hourly_quality, split_rework_and_scrap


def _parallel_stage_capacity(
    stage: ProductionStage,
    stage_machines: List[Machine],
    num_lines: int,
    cap_ceiling: float | None,
    notes: List[str],
) -> float:
    """Aşamada paralel (sonradan eklenen) makine varsa kapasite hesabı.

    Bir makine ve ona paralel eklenenler bir 'istasyon' oluşturur; istasyon kapasitesi
    çalışan üyelerinin toplamıdır. İstasyonlar birbirinin ardından (seri) çalışır, bu yüzden
    aşama kapasitesi en yavaş istasyondur. Bir istasyon tamamen durursa, eski kuralla
    aynı şekilde %40 yedek/manuel destek varsayılır.
    """
    slots: Dict[str, List[Machine]] = {}
    for m in stage_machines:
        slots.setdefault(m.parallel_of or m.machine_id, []).append(m)
    running_caps = [
        sum(m.effective_capacity for m in members if m.status == MACHINE_STATUS_RUNNING)
        for members in slots.values()
    ]
    nominal_caps = [sum(m.effective_capacity for m in members) for members in slots.values()]
    up_slots = sum(1 for c in running_caps if c > 0)
    total_slots = len(slots)
    if up_slots == 0:
        cap = 0.0
        notes.append(f"{stage.name} durdu")
    elif up_slots < total_slots:
        cap = round(min(nominal_caps) * (up_slots / total_slots) * 0.8 * num_lines, 2)
        notes.append(f"{stage.name} yavaşladı (bir istasyon çalışmıyor)")
    else:
        cap = min(running_caps) * num_lines
    return min(cap, cap_ceiling) if cap_ceiling is not None else cap


def calculate_stage_capacities(
    stages: List[ProductionStage],
    machines: List[Machine],
    settings: SimulationSettings | None = None,
) -> Tuple[Dict[str, float], List[str]]:
    """Compute effective hourly capacity for each production stage.

    Respects individual machine speeds, multi-machine stage behavior, number of
    production lines, and central configured hourly capacity cap.
    """
    stage_capacities: Dict[str, float] = {}
    bottleneck_notes: List[str] = []
    num_lines = max(1, settings.num_production_lines) if settings else 1
    cap_ceiling = (
        settings.configured_hourly_capacity * num_lines
        if settings and settings.configured_hourly_capacity > 0
        else None
    )

    for stage in sorted(stages, key=lambda s: s.order_index):
        stage_machines = [m for m in machines if m.stage_id == stage.stage_id]

        if not stage_machines:
            if stage.status == MACHINE_STATUS_RUNNING:
                eff = stage.capacity_per_hour * num_lines
                stage_capacities[stage.stage_id] = (
                    min(eff, cap_ceiling) if cap_ceiling is not None else eff
                )
            else:
                stage_capacities[stage.stage_id] = 0.0
                bottleneck_notes.append(f"{stage.name} aşaması durduruldu")
            continue

        if any(m.parallel_of for m in stage_machines):
            stage_capacities[stage.stage_id] = _parallel_stage_capacity(
                stage, stage_machines, num_lines, cap_ceiling, bottleneck_notes
            )
            continue

        running_machines = [
            m for m in stage_machines if m.status == MACHINE_STATUS_RUNNING
        ]
        total_count = len(stage_machines)
        running_count = len(running_machines)

        if running_count == 0:
            stage_capacities[stage.stage_id] = 0.0
            stopped_names = ", ".join(m.name for m in stage_machines)
            bottleneck_notes.append(f"{stage.name} durdu ({stopped_names})")
        elif running_count < total_count:
            min_machine_cap = min(m.effective_capacity for m in stage_machines)
            # VARSAYIM: Kısmi makine kaybında yedek/manuel destekle %40 kapasite
            degraded_cap = round(
                min_machine_cap * (running_count / total_count) * 0.8 * num_lines, 2
            )
            stage_capacities[stage.stage_id] = (
                min(degraded_cap, cap_ceiling) if cap_ceiling is not None else degraded_cap
            )
            stopped = [
                m.name for m in stage_machines if m.status != MACHINE_STATUS_RUNNING
            ]
            bottleneck_notes.append(
                f"{stage.name} yavaşladı ({', '.join(stopped)} çalışmıyor)"
            )
        else:
            min_running_cap = min(m.effective_capacity for m in running_machines)
            for m in running_machines:
                if m.staffing_factor < 1.0:
                    bottleneck_notes.append(
                        f"{m.name} personeli eksik (%{m.staffing_factor * 100:.0f} kapasite)"
                    )
            eff = min(stage.capacity_per_hour, min_running_cap) * num_lines
            # When user configures higher hourly capacity in central config while
            # machines remain at baseline, line still cannot exceed real machine capacity.
            stage_capacities[stage.stage_id] = (
                min(eff, cap_ceiling) if cap_ceiling is not None else eff
            )

    return stage_capacities, bottleneck_notes


def identify_bottleneck(
    stages: List[ProductionStage],
    machines: List[Machine],
    stage_caps: Dict[str, float],
) -> Tuple[str, str, float]:
    """Identify the bottleneck stage name, machine ID, and effective capacity."""
    if not stage_caps:
        return "Bilinmiyor", "-", 0.0

    def natural_capacity(stage: ProductionStage) -> float:
        """Capacity of the stage before the line-wide cap is applied.

        Used only to break ties: when the configured line capacity clamps several
        stages to the same value, the stage that is naturally slowest is the real
        bottleneck (not simply the first stage in the list).
        """
        stage_machines = [m for m in machines if m.stage_id == stage.stage_id]
        if stage_machines:
            return min(m.capacity_per_hour for m in stage_machines)
        return stage.capacity_per_hour

    bottleneck_stage = min(
        stages,
        key=lambda s: (stage_caps.get(s.stage_id, 0.0), natural_capacity(s), s.order_index),
    )
    cap = stage_caps.get(bottleneck_stage.stage_id, 0.0)
    stage_machines = [m for m in machines if m.stage_id == bottleneck_stage.stage_id]
    if stage_machines:
        slowest_machine = min(
            stage_machines,
            key=lambda m: m.effective_capacity if m.status == MACHINE_STATUS_RUNNING else 0.0,
        )
        machine_label = f"{slowest_machine.machine_id} ({slowest_machine.name})"
    else:
        machine_label = "İstasyon Ekipmanı"
    return bottleneck_stage.name, machine_label, round(cap, 1)


def calculate_max_producible_from_stock(
    materials: List[Material],
) -> Tuple[int, List[str]]:
    """Return the maximum number of finished units allowed by current stock."""
    if not materials:
        return 0, ["Hammadde tanımı yok"]

    limiting_counts: List[int] = []
    shortage_names: List[str] = []

    for mat in materials:
        if mat.consumption_per_unit <= 0:
            continue
        possible_units = int(max(0.0, mat.current_stock) // mat.consumption_per_unit)
        limiting_counts.append(possible_units)
        if possible_units == 0:
            shortage_names.append(mat.name)

    if not limiting_counts:
        return 0, []

    return min(limiting_counts), shortage_names


def allocate_production_to_orders(
    accepted_output: int,
    orders: List[CustomerOrder],
    prioritize_urgent: bool = True,
) -> None:
    """Distribute accepted units across open customer orders."""
    remaining = accepted_output
    if remaining <= 0:
        return

    if prioritize_urgent:
        ordered_list = sorted(
            orders, key=lambda o: (not o.is_urgent, o.due_hour, o.order_id)
        )
    else:
        ordered_list = sorted(orders, key=lambda o: (o.due_hour, o.order_id))

    for order in ordered_list:
        if remaining <= 0:
            break
        needed = max(0, order.quantity - order.completed_quantity)
        if needed <= 0:
            continue
        allocated = min(needed, remaining)
        order.completed_quantity += allocated
        remaining -= allocated


def run_production_hour(
    settings: SimulationSettings,
    stages: List[ProductionStage],
    machines: List[Machine],
    materials: List[Material],
    orders: List[CustomerOrder],
    prioritize_urgent: bool = True,
) -> Tuple[HourlyProductionRecord, QualityRecord, List[StockMovement]]:
    """Execute one full simulation hour and return generated records."""
    next_hour = settings.current_hour + 1
    settings.current_hour = next_hour

    # 1. Stage capacities, inspection capacity, and bottleneck
    stage_caps, bottleneck_notes = calculate_stage_capacities(stages, machines, settings)
    for stage in stages:
        stage.status = (
            MACHINE_STATUS_RUNNING
            if stage_caps.get(stage.stage_id, 0.0) > 0
            else "Arızalı"
        )

    total_daily_hours = max(1, settings.shift_hours * settings.num_shifts)
    nominal_hourly_target = max(1, int(round(settings.daily_target / total_daily_hours)))

    theoretical_capacity = round(
        settings.configured_hourly_capacity * max(1, settings.num_production_lines), 1
    )
    line_capacity = min(stage_caps.values()) if stage_caps else 0.0
    # Respect configured QC inspection capacity ceiling
    line_capacity = min(line_capacity, settings.inspection_capacity_per_hour * max(1, settings.num_production_lines))
    available_capacity = round(line_capacity * settings.speed_multiplier * getattr(settings, "shift_factor", 1.0), 1)
    machine_limited_output = max(0, int(available_capacity))

    bottleneck_stage_name, bottleneck_machine_label, _ = identify_bottleneck(
        stages, machines, stage_caps
    )

    # 2. Inventory availability constraint
    stock_limit, zero_stock_names = calculate_max_producible_from_stock(materials)
    actual_output = min(machine_limited_output, stock_limit)

    shortage_cost = 0.0
    if actual_output < machine_limited_output:
        lost_units = machine_limited_output - actual_output
        limiting_mat = min(
            (m for m in materials if m.consumption_per_unit > 0),
            key=lambda m: m.current_stock / m.consumption_per_unit,
            default=None,
        )
        if limiting_mat is not None:
            shortage_cost = round(lost_units * limiting_mat.shortage_cost_per_unit, 2)
        if zero_stock_names:
            bottleneck_notes.append(
                f"Hammadde tükendi: {', '.join(zero_stock_names)}"
            )
        else:
            bottleneck_notes.append("Yetersiz hammadde stoğu üretimi kısıtladı")

    # 3. Consume raw materials, calculate holding cost, and record movements
    new_movements: List[StockMovement] = []
    material_cost = 0.0
    if actual_output > 0:
        for mat in materials:
            consumed = round(actual_output * mat.consumption_per_unit, 2)
            mat.current_stock = max(0.0, round(mat.current_stock - consumed, 2))
            material_cost += consumed * mat.unit_cost
            new_movements.append(
                StockMovement(
                    hour=next_hour,
                    material_id=mat.material_id,
                    material_name=mat.name,
                    change_qty=-consumed,
                    movement_type="Üretim Tüketimi",
                    note=f"Saat {next_hour}: {actual_output} adet üretim tüketimi",
                )
            )

    holding_cost = round(
        sum(max(0.0, m.current_stock) * m.holding_cost_per_unit_hour for m in materials),
        2,
    )

    # 4. Quality inspection (rework + scrap split + COPQ)
    accepted_output, defective_output, breakdown = simulate_hourly_quality(
        actual_output=actual_output,
        settings=settings,
        hour=next_hour,
    )
    rework_count, scrap_count, rework_cost, scrap_cost = split_rework_and_scrap(
        defective_output, settings
    )
    qc_cost = round(settings.qc_hourly_cost, 2) if actual_output > 0 else 0.0
    defect_cost = round(defective_output * settings.defect_unit_cost, 2)

    # 5. Order fulfillment
    allocate_production_to_orders(
        accepted_output=accepted_output,
        orders=orders,
        prioritize_urgent=prioritize_urgent,
    )

    # 6. Machine utilization, operating hours, downtime, and operating cost
    running_machines_count = 0
    operating_cost = 0.0
    for machine in machines:
        if machine.status == MACHINE_STATUS_RUNNING:
            running_machines_count += 1
            machine.operating_hours = round(machine.operating_hours + 1.0, 2)
            eff_cap = machine.effective_capacity * max(1, settings.num_production_lines)
            if eff_cap > 0:
                util = (actual_output / eff_cap) * 100.0
                machine.current_utilization = round(min(100.0, max(0.0, util)), 1)
            else:
                machine.current_utilization = 0.0
            operating_cost += machine.hourly_operating_cost * max(
                1, settings.num_production_lines
            )
        else:
            machine.downtime_hours = round(machine.downtime_hours + 1.0, 2)
            machine.current_utilization = 0.0

    total_machines = max(1, len(machines))
    machine_availability = round((running_machines_count / total_machines) * 100.0, 1)

    if machine_limited_output == 0 or actual_output == 0:
        hourly_downtime = 1.0
    elif line_capacity < nominal_hourly_target:
        hourly_downtime = round(
            max(0.0, 1.0 - (actual_output / nominal_hourly_target)), 2
        )
    else:
        hourly_downtime = 0.0

    # 7. OEE = Availability * Performance * Quality
    oee_avail = machine_availability
    oee_perf = (
        round(min(100.0, (actual_output / max(1.0, theoretical_capacity)) * 100.0), 1)
        if actual_output > 0
        else 0.0
    )
    oee_qual = (
        round((accepted_output / actual_output) * 100.0, 1)
        if actual_output > 0
        else 100.0
    )
    oee_score = round((oee_avail / 100.0) * (oee_perf / 100.0) * (oee_qual / 100.0) * 100.0, 1)

    revenue = round(accepted_output * settings.unit_selling_price, 2)
    reason_text = "; ".join(bottleneck_notes) if bottleneck_notes else "Normal operasyon"

    production_record = HourlyProductionRecord(
        hour=next_hour,
        planned_output=nominal_hourly_target,
        actual_output=actual_output,
        accepted_output=accepted_output,
        defective_output=defective_output,
        downtime_hours=hourly_downtime,
        machine_availability=machine_availability,
        material_cost=round(material_cost, 2),
        operating_cost=round(operating_cost, 2),
        defect_cost=defect_cost,
        bottleneck_reason=reason_text,
        theoretical_capacity=theoretical_capacity,
        available_capacity=available_capacity,
        oee_availability=oee_avail,
        oee_performance=oee_perf,
        oee_quality=oee_qual,
        oee_score=oee_score,
        rework_count=rework_count,
        scrap_count=scrap_count,
        holding_cost=holding_cost,
        shortage_cost=shortage_cost,
        maintenance_cost=0.0,
        revenue=revenue,
        bottleneck_stage=bottleneck_stage_name,
        bottleneck_machine=bottleneck_machine_label,
    )

    quality_record = QualityRecord(
        hour=next_hour,
        inspected_count=actual_output,
        accepted_count=accepted_output,
        defective_count=defective_output,
        defect_breakdown=breakdown,
        rework_count=rework_count,
        scrap_count=scrap_count,
        rework_cost=rework_cost,
        scrap_cost=scrap_cost,
        qc_cost=qc_cost,
    )

    return production_record, quality_record, new_movements
