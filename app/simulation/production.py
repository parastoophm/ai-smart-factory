"""Core production step calculation engine.

Calculates hourly factory throughput from sequential stage capacities,
machine availability, raw material stock constraints, quality defect rates,
operating costs, and customer order fulfillment.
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
from app.simulation.quality import simulate_hourly_quality


def calculate_stage_capacities(
    stages: List[ProductionStage],
    machines: List[Machine],
) -> Tuple[Dict[str, float], List[str]]:
    """Compute effective hourly capacity for each production stage.

    VARSAYIM (Assumption):
    - Tek makineli bir aşamada makine durursa aşama kapasitesi 0 olur.
    - Birden fazla makinenin bulunduğu aşamada (ör. Mekanik Montaj) makinelerden
      biri durursa hat %40 oranında manuel/yedek çalışma kapasitesiyle yavaşlayarak
      devam eder; tüm makineler durursa kapasite 0 olur.
    """
    stage_capacities: Dict[str, float] = {}
    bottleneck_notes: List[str] = []

    for stage in sorted(stages, key=lambda s: s.order_index):
        stage_machines = [m for m in machines if m.stage_id == stage.stage_id]

        if not stage_machines:
            if stage.status == MACHINE_STATUS_RUNNING:
                stage_capacities[stage.stage_id] = stage.capacity_per_hour
            else:
                stage_capacities[stage.stage_id] = 0.0
                bottleneck_notes.append(f"{stage.name} aşaması durduruldu")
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
            min_machine_cap = min(m.capacity_per_hour for m in stage_machines)
            # VARSAYIM: Kısmi makine kaybında yedek/manuel destekle %40 kapasite
            degraded_cap = round(min_machine_cap * (running_count / total_count) * 0.8, 2)
            stage_capacities[stage.stage_id] = degraded_cap
            stopped = [m.name for m in stage_machines if m.status != MACHINE_STATUS_RUNNING]
            bottleneck_notes.append(
                f"{stage.name} yavaşladı ({', '.join(stopped)} çalışmıyor)"
            )
        else:
            min_running_cap = min(m.capacity_per_hour for m in running_machines)
            stage_capacities[stage.stage_id] = min(stage.capacity_per_hour, min_running_cap)

    return stage_capacities, bottleneck_notes


def calculate_max_producible_from_stock(materials: List[Material]) -> Tuple[int, List[str]]:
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

    # 1. Stage capacities and machine bottleneck
    stage_caps, bottleneck_notes = calculate_stage_capacities(stages, machines)
    for stage in stages:
        stage.status = (
            MACHINE_STATUS_RUNNING
            if stage_caps.get(stage.stage_id, 0.0) > 0
            else "Arızalı"
        )

    nominal_hourly_target = max(1, int(round(settings.daily_target / max(1, settings.shift_hours))))
    line_capacity = min(stage_caps.values()) if stage_caps else 0.0
    machine_limited_output = max(0, int(line_capacity * settings.speed_multiplier))

    # 2. Inventory availability constraint
    stock_limit, zero_stock_names = calculate_max_producible_from_stock(materials)
    actual_output = min(machine_limited_output, stock_limit)

    if actual_output < machine_limited_output:
        if zero_stock_names:
            bottleneck_notes.append(
                f"Hammadde tükendi: {', '.join(zero_stock_names)}"
            )
        else:
            bottleneck_notes.append("Yetersiz hammadde stoğu üretimi kısıtladı")

    # 3. Consume raw materials and record movements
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

    # 4. Quality inspection
    accepted_output, defective_output, breakdown = simulate_hourly_quality(
        actual_output=actual_output,
        settings=settings,
        hour=next_hour,
    )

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
            if machine.capacity_per_hour > 0:
                util = (actual_output / machine.capacity_per_hour) * 100.0
                machine.current_utilization = round(min(100.0, max(0.0, util)), 1)
            else:
                machine.current_utilization = 0.0
            operating_cost += machine.hourly_operating_cost
        else:
            machine.downtime_hours = round(machine.downtime_hours + 1.0, 2)
            machine.current_utilization = 0.0

    total_machines = max(1, len(machines))
    machine_availability = round((running_machines_count / total_machines) * 100.0, 1)
    # Line-level downtime reflects lost capacity fraction during this hour
    if machine_limited_output == 0 or actual_output == 0:
        hourly_downtime = 1.0
    elif line_capacity < nominal_hourly_target:
        hourly_downtime = round(
            max(0.0, 1.0 - (actual_output / nominal_hourly_target)), 2
        )
    else:
        hourly_downtime = 0.0

    defect_cost = round(defective_output * settings.defect_unit_cost, 2)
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
    )

    quality_record = QualityRecord(
        hour=next_hour,
        inspected_count=actual_output,
        accepted_count=accepted_output,
        defective_count=defective_output,
        defect_breakdown=breakdown,
    )

    return production_record, quality_record, new_movements
