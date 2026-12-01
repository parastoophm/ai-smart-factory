"""Machine monitoring, status transitions, failures, repairs, and maintenance.

Manages the 5 virtual assembly-line machines and validates operational state
transitions (Çalışıyor, Arızalı, Bakımda, Beklemede).
"""

from typing import Any, Dict, List, Optional

from app.data.models import (
    MACHINE_STATUS_FAILED,
    MACHINE_STATUS_IDLE,
    MACHINE_STATUS_MAINTENANCE,
    MACHINE_STATUS_RUNNING,
    Machine,
    ProductionStage,
)


class MachineManager:
    """Provides validated monitoring and control operations for factory machines."""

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
        return [
            {
                "machine_id": m.machine_id,
                "name": m.name,
                "stage_id": m.stage_id,
                "stage_name": stage_names.get(m.stage_id, m.stage_id),
                "status": m.status,
                "capacity_per_hour": m.capacity_per_hour,
                "current_utilization": m.current_utilization,
                "operating_hours": m.operating_hours,
                "downtime_hours": m.downtime_hours,
                "maintenance_status": m.maintenance_status,
                "scheduled_maintenance_hour": m.scheduled_maintenance_hour,
                "hourly_operating_cost": m.hourly_operating_cost,
            }
            for m in self.machines
        ]

    def get_machine_details(
        self, machine_id: str, stages: Optional[List[ProductionStage]] = None
    ) -> Dict[str, Any]:
        """Return structured details for a single machine."""
        for item in self.list_machine_details(stages):
            if item["machine_id"] == machine_id:
                return item
        raise ValueError(f"Makine bulunamadı: {machine_id}")

    def start_machine(self, machine_id: str) -> Machine:
        """Start an idle machine. Failed machines must be repaired first."""
        machine = self.get_machine(machine_id)
        if machine.status == MACHINE_STATUS_FAILED:
            raise ValueError(
                f"{machine.name} arızalı durumda. Başlatmadan önce onarılmalıdır."
            )
        machine.status = MACHINE_STATUS_RUNNING
        if machine.maintenance_status in ("Bakımda", "Durduruldu"):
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

    def trigger_failure(self, machine_id: str) -> Machine:
        """Simulate a sudden breakdown on the selected machine."""
        machine = self.get_machine(machine_id)
        machine.status = MACHINE_STATUS_FAILED
        machine.current_utilization = 0.0
        machine.maintenance_status = "Onarım Gerekli"
        return machine

    def repair_machine(self, machine_id: str) -> Machine:
        """Repair a failed or under-maintenance machine and restore capacity."""
        machine = self.get_machine(machine_id)
        if machine.status == MACHINE_STATUS_RUNNING:
            return machine
        machine.status = MACHINE_STATUS_RUNNING
        machine.maintenance_status = "Normal"
        machine.scheduled_maintenance_hour = None
        return machine

    def schedule_maintenance(
        self,
        machine_id: str,
        target_hour: Optional[int] = None,
        current_hour: int = 0,
    ) -> Machine:
        """Schedule preventive maintenance immediately or at a future hour."""
        machine = self.get_machine(machine_id)
        if target_hour is not None and target_hour <= 0:
            raise ValueError("Bakım saati 0'dan büyük olmalıdır.")

        if target_hour is None or target_hour <= current_hour:
            if machine.status == MACHINE_STATUS_FAILED:
                raise ValueError(
                    f"{machine.name} arızalı durumda; önce arıza onarımı yapılmalıdır."
                )
            machine.status = MACHINE_STATUS_MAINTENANCE
            machine.current_utilization = 0.0
            machine.maintenance_status = "Bakımda"
            machine.scheduled_maintenance_hour = current_hour + 1
        else:
            machine.scheduled_maintenance_hour = target_hour
            machine.maintenance_status = f"Saat {target_hour} Bakım Planlı"
        return machine

    def apply_pre_step_maintenance(self, next_hour: int) -> List[str]:
        """Activate any preventive maintenance scheduled for `next_hour`."""
        events: List[str] = []
        for machine in self.machines:
            if (
                machine.scheduled_maintenance_hour == next_hour
                and machine.status == MACHINE_STATUS_RUNNING
            ):
                machine.status = MACHINE_STATUS_MAINTENANCE
                machine.current_utilization = 0.0
                machine.maintenance_status = "Bakımda"
                events.append(f"{machine.name} planlı bakıma alındı.")
        return events

    def complete_post_step_maintenance(self, completed_hour: int) -> List[str]:
        """Return machines from 1-hour preventive maintenance back to running."""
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
                events.append(f"{machine.name} bakımdan çıktı ve çalışıyor.")
        return events
