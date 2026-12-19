"""Machine monitoring, configuration, failures, repairs, and maintenance.

Manages the factory machines with configurable speed/capacity/failure/repair
parameters and validates operational state transitions.
"""

import random
from typing import Any, Dict, List, Optional

from app.data.models import (
    MACHINE_STATUS_EMPTY,
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_IDLE,
    MACHINE_STATUS_MAINTENANCE,
    MACHINE_STATUS_RUNNING,
    Machine,
    ProductionStage,
)


class MachineManager:
    """Provides validated monitoring, configuration, and control for machines."""

    def __init__(self, machines: List[Machine]) -> None:
        self.machines = machines

    def get_machine(self, machine_id: str) -> Machine:
        """Find a machine by ID or raise ValueError if unknown."""
        for machine in self.machines:
            if machine.machine_id == machine_id:
                return machine
        raise ValueError(f"Makine bulunamadı: {machine_id}")

    def list_machine_details(
        self, stages: Optional[List[ProductionStage]] = None
    ) -> List[Dict[str, Any]]:
        """Return structured display details for all machines."""
        stage_names = {s.stage_id: s.name for s in stages} if stages else {}
        rows: List[Dict[str, Any]] = []
        for m in self.machines:
            total_hrs = m.operating_hours + m.downtime_hours
            availability_pct = (
                round((m.operating_hours / total_hrs) * 100.0, 1)
                if total_hrs > 0
                else (100.0 if m.status == MACHINE_STATUS_RUNNING else 0.0)
            )
            rows.append(
                {
                    "machine_id": m.machine_id,
                    "name": m.name,
                    "stage_id": m.stage_id,
                    "stage_name": stage_names.get(m.stage_id, m.stage_id),
                    "status": m.status,
                    "capacity_per_hour": m.capacity_per_hour,
                    "effective_capacity": m.effective_capacity,
                    "processing_time_min": m.processing_time_min,
                    "operating_speed": m.operating_speed,
                    "failure_probability": m.failure_probability,
                    "avg_repair_hours": m.avg_repair_hours,
                    "maintenance_duration_hours": m.maintenance_duration_hours,
                    "maintenance_interval_hours": m.maintenance_interval_hours,
                    "current_utilization": m.current_utilization,
                    "operating_hours": m.operating_hours,
                    "downtime_hours": m.downtime_hours,
                    "availability_pct": availability_pct,
                    "breakdown_count": m.breakdown_count,
                    "maintenance_cost_total": round(m.maintenance_cost_total, 2),
                    "maintenance_status": m.maintenance_status,
                    "scheduled_maintenance_hour": m.scheduled_maintenance_hour,
                    "hourly_operating_cost": m.hourly_operating_cost,
                }
            )
        return rows

    def get_machine_details(
        self, machine_id: str, stages: Optional[List[ProductionStage]] = None
    ) -> Dict[str, Any]:
        """Return structured details for a single machine."""
        for item in self.list_machine_details(stages):
            if item["machine_id"] == machine_id:
                return item
        raise ValueError(f"Makine bulunamadı: {machine_id}")

    def configure_machine(
        self,
        machine_id: str,
        name: str,
        capacity_per_hour: float,
        processing_time_min: float,
        operating_speed: float,
        failure_probability: float,
        avg_repair_hours: int,
        maintenance_duration_hours: int,
        maintenance_interval_hours: int,
        hourly_operating_cost: float,
    ) -> Machine:
        """Update configurable engineering parameters for an individual machine."""
        machine = self.get_machine(machine_id)
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Makine adı boş bırakılamaz.")
        if capacity_per_hour <= 0 or capacity_per_hour > 5000:
            raise ValueError("Makine kapasitesi 1 ile 5.000 arasında olmalıdır.")
        if processing_time_min <= 0 or processing_time_min > 600:
            raise ValueError("İşlem süresi 0'dan büyük ve 600 dk altında olmalıdır.")
        if not (0.2 <= operating_speed <= 2.5):
            raise ValueError("Çalışma hızı çarpanı 0.2 ile 2.5 arasında olmalıdır.")
        if not (0.0 <= failure_probability <= 0.5):
            raise ValueError("Arıza olasılığı %0 ile %50 (0.0 - 0.5) arasında olmalıdır.")
        if not (1 <= avg_repair_hours <= 48):
            raise ValueError("Ortalama onarım süresi 1 ile 48 saat arasında olmalıdır.")
        if not (1 <= maintenance_duration_hours <= 24):
            raise ValueError("Bakım süresi 1 ile 24 saat arasında olmalıdır.")
        if not (0 <= maintenance_interval_hours <= 500):
            raise ValueError("Bakım aralığı 0 ile 500 saat arasında olmalıdır.")
        if hourly_operating_cost < 0:
            raise ValueError("Saatlik işletme maliyeti negatif olamaz.")

        machine.name = clean_name
        machine.capacity_per_hour = round(float(capacity_per_hour), 2)
        machine.processing_time_min = round(float(processing_time_min), 2)
        machine.operating_speed = round(float(operating_speed), 2)
        machine.failure_probability = round(float(failure_probability), 4)
        machine.avg_repair_hours = int(avg_repair_hours)
        machine.maintenance_duration_hours = int(maintenance_duration_hours)
        machine.maintenance_interval_hours = int(maintenance_interval_hours)
        machine.hourly_operating_cost = round(float(hourly_operating_cost), 2)
        return machine

    def start_machine(self, machine_id: str) -> Machine:
        """Start an idle/empty machine. Failed machines must be repaired first."""
        machine = self.get_machine(machine_id)
        if machine.status == MACHINE_STATUS_FAILED:
            raise ValueError(
                f"{machine.name} arızalı durumda. Başlatmadan önce onarılmalıdır."
            )
        machine.status = MACHINE_STATUS_RUNNING
        if machine.maintenance_status in ("Bakımda", "Durduruldu", "Boşta"):
            machine.maintenance_status = "Normal"
        return machine

    def stop_machine(self, machine_id: str) -> Machine:
        """Put a machine into standby/idle mode ('Beklemede')."""
        machine = self.get_machine(machine_id)
        if machine.status == MACHINE_STATUS_FAILED:
            raise ValueError(
                f"{machine.name} zaten arızalı; durdurma yerine onarım gereklidir."
            )
        machine.status = MACHINE_STATUS_IDLE
        machine.current_utilization = 0.0
        machine.maintenance_status = "Durduruldu"
        return machine

    def set_machine_empty(self, machine_id: str) -> Machine:
        """Mark a machine as 'Boşta' (available but awaiting work)."""
        machine = self.get_machine(machine_id)
        if machine.status == MACHINE_STATUS_FAILED:
            raise ValueError(f"{machine.name} arızalı durumda.")
        machine.status = MACHINE_STATUS_EMPTY
        machine.current_utilization = 0.0
        machine.maintenance_status = "Boşta"
        return machine

    def trigger_failure(self, machine_id: str) -> Machine:
        """Simulate a sudden breakdown on the selected machine."""
        machine = self.get_machine(machine_id)
        if machine.status != MACHINE_STATUS_FAILED:
            machine.breakdown_count += 1
        machine.status = MACHINE_STATUS_FAILED
        machine.current_utilization = 0.0
        machine.maintenance_status = "Onarım Gerekli (Arızi)"
        machine.repair_remaining_hours = max(1, machine.avg_repair_hours)
        return machine

    def repair_machine(self, machine_id: str) -> Machine:
        """Repair a failed or under-maintenance machine and restore capacity."""
        machine = self.get_machine(machine_id)
        if machine.status == MACHINE_STATUS_RUNNING:
            return machine
        if machine.status == MACHINE_STATUS_FAILED:
            machine.maintenance_cost_total = round(
                machine.maintenance_cost_total + machine.hourly_operating_cost * 0.75, 2
            )
        machine.status = MACHINE_STATUS_RUNNING
        machine.maintenance_status = "Normal"
        machine.scheduled_maintenance_hour = None
        machine.repair_remaining_hours = 0
        machine.maintenance_remaining_hours = 0
        return machine

    def schedule_maintenance(
        self,
        machine_id: str,
        target_hour: Optional[int] = None,
        current_hour: int = 0,
        maintenance_type: str = "Önleyici Bakım",
    ) -> Machine:
        """Schedule preventive/corrective maintenance immediately or at a future hour."""
        machine = self.get_machine(machine_id)
        if target_hour is not None and target_hour <= 0:
            raise ValueError("Bakım saati 0'dan büyük olmalıdır.")

        duration = max(1, machine.maintenance_duration_hours)
        if target_hour is None or target_hour <= current_hour:
            if machine.status == MACHINE_STATUS_FAILED and maintenance_type != "Arızi Bakım":
                raise ValueError(
                    f"{machine.name} arızalı durumda; önce arıza onarımı yapılmalıdır."
                )
            machine.status = MACHINE_STATUS_MAINTENANCE
            machine.current_utilization = 0.0
            machine.maintenance_status = f"Bakımda ({maintenance_type})"
            machine.maintenance_remaining_hours = duration
            machine.scheduled_maintenance_hour = current_hour + duration
            machine.maintenance_cost_total = round(
                machine.maintenance_cost_total + machine.hourly_operating_cost * 0.5, 2
            )
        else:
            machine.scheduled_maintenance_hour = target_hour
            machine.maintenance_status = f"Saat {target_hour} Bakım Planlı"
        return machine

    def process_stochastic_breakdowns(
        self, next_hour: int, seed: int
    ) -> List[Machine]:
        """Trigger seeded random machine breakdowns based on failure_probability."""
        failed_now: List[Machine] = []
        rng = random.Random(seed * 97 + next_hour * 313)
        for machine in self.machines:
            if (
                machine.status == MACHINE_STATUS_RUNNING
                and machine.failure_probability > 0.0
            ):
                if rng.random() < machine.failure_probability:
                    self.trigger_failure(machine.machine_id)
                    failed_now.append(machine)
        return failed_now

    def apply_pre_step_maintenance(self, next_hour: int) -> List[str]:
        """Activate scheduled or periodic preventive maintenance at `next_hour`."""
        events: List[str] = []
        for machine in self.machines:
            periodic_due = (
                machine.maintenance_interval_hours > 0
                and next_hour > 0
                and next_hour % machine.maintenance_interval_hours == 0
                and machine.status == MACHINE_STATUS_RUNNING
            )
            if (
                machine.scheduled_maintenance_hour == next_hour or periodic_due
            ) and machine.status == MACHINE_STATUS_RUNNING:
                duration = max(1, machine.maintenance_duration_hours)
                machine.status = MACHINE_STATUS_MAINTENANCE
                machine.current_utilization = 0.0
                machine.maintenance_status = "Bakımda (Önleyici)"
                machine.maintenance_remaining_hours = duration
                machine.scheduled_maintenance_hour = next_hour + duration - 1
                machine.maintenance_cost_total = round(
                    machine.maintenance_cost_total + machine.hourly_operating_cost * 0.5, 2
                )
                events.append(f"{machine.name} planlı bakıma alındı.")
        return events

    def complete_post_step_maintenance(self, completed_hour: int) -> List[str]:
        """Return machines from completed preventive maintenance back to running."""
        events: List[str] = []
        for machine in self.machines:
            if (
                machine.status == MACHINE_STATUS_MAINTENANCE
                and machine.scheduled_maintenance_hour is not None
                and completed_hour >= machine.scheduled_maintenance_hour
            ):
                machine.status = MACHINE_STATUS_RUNNING
                machine.maintenance_status = "Bakım Tamamlandı"
                machine.scheduled_maintenance_hour = None
                machine.maintenance_remaining_hours = 0
                events.append(f"{machine.name} bakımdan çıktı ve çalışıyor.")
        return events
