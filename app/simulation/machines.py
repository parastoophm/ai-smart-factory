"""Machine monitoring, configuration, failures, repairs, and maintenance.

Manages the factory machines with configurable speed/capacity/failure/repair
parameters and validates operational state transitions.
"""

import math
import random
import zlib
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


REPAIR_DISTRIBUTIONS = (
    "Sabit",
    "Üstel",
    "Üçgen",
    "Normal",
    "Log-normal",
    "Gamma",
    "Weibull",
    "Uniform",
    "Beta",
    "Poisson",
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

    def add_parallel_machine(
        self,
        name: str,
        parallel_of: str,
        capacity_per_hour: float,
        hourly_operating_cost: float,
        required_operators: int,
    ) -> Machine:
        """Mevcut bir makineyle PARALEL çalışan yeni makine ekle (aşamanın kapasitesini artırır).

        Arıza olasılığı, tamir ve bakım ayarları örnek alınan makineden kopyalanır;
        sonradan Fabrika Parametreleri sayfasından değiştirilebilir.
        """
        base = self.get_machine(parallel_of)
        if base.parallel_of is not None:
            raise ValueError("Paralel bir makineye paralel makine eklenemez; asıl makineyi seçin.")
        clean = (name or "").strip()
        if not clean or len(clean) > 60:
            raise ValueError("Makine adı boş olamaz ve 60 karakteri geçemez.")
        if not isinstance(capacity_per_hour, (int, float)) or capacity_per_hour != capacity_per_hour \
                or not 0 < capacity_per_hour <= 5000:
            raise ValueError("Kapasite 0 ile 5000 adet/saat arasında olmalıdır.")
        if not isinstance(hourly_operating_cost, (int, float)) or hourly_operating_cost != hourly_operating_cost \
                or not 0 <= hourly_operating_cost <= 100000:
            raise ValueError("Saatlik maliyet 0 ile 100000 TL arasında olmalıdır.")
        if not isinstance(required_operators, int) or isinstance(required_operators, bool) \
                or not 0 <= required_operators <= 50:
            raise ValueError("Gereken operatör sayısı 0 ile 50 arasında tam sayı olmalıdır.")
        used = [int(m.machine_id.split("-")[1]) for m in self.machines
                if m.machine_id.startswith("MAK-") and m.machine_id.split("-")[1].isdigit()]
        machine = Machine(
            machine_id=f"MAK-{max(used, default=0) + 1:02d}",
            name=clean,
            stage_id=base.stage_id,
            status=MACHINE_STATUS_RUNNING,
            capacity_per_hour=float(capacity_per_hour),
            hourly_operating_cost=float(hourly_operating_cost),
            processing_time_min=round(60.0 / float(capacity_per_hour), 2),
            operating_speed=base.operating_speed,
            failure_probability=base.failure_probability,
            avg_repair_hours=base.avg_repair_hours,
            maintenance_duration_hours=base.maintenance_duration_hours,
            maintenance_interval_hours=base.maintenance_interval_hours,
            required_operators=required_operators,
            parallel_of=parallel_of,
        )
        self.machines.append(machine)
        return machine

    def remove_added_machine(self, machine_id: str) -> Machine:
        """Yalnızca sonradan eklenen (paralel) makineler silinebilir."""
        machine = self.get_machine(machine_id)
        if machine.parallel_of is None:
            raise ValueError("Yalnızca sonradan eklenen paralel makineler silinebilir.")
        self.machines.remove(machine)
        return machine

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
        repair_distribution: Optional[str] = None,
    ) -> Machine:
        """Update configurable engineering parameters for an individual machine."""
        machine = self.get_machine(machine_id)
        if repair_distribution is not None and repair_distribution not in REPAIR_DISTRIBUTIONS:
            raise ValueError(
                f"Onarım süresi dağılımı şu değerlerden biri olmalıdır: {', '.join(REPAIR_DISTRIBUTIONS)}."
            )
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Makine adı boş bırakılamaz.")

        capacity_changed = abs(capacity_per_hour - machine.capacity_per_hour) > 1e-9
        time_changed = abs(processing_time_min - machine.processing_time_min) > 1e-9
        if time_changed and not capacity_changed and processing_time_min > 0:
            capacity_per_hour = 60.0 / processing_time_min
        elif capacity_changed and capacity_per_hour > 0:
            processing_time_min = 60.0 / capacity_per_hour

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
        if repair_distribution is not None:
            machine.repair_distribution = repair_distribution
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
        machine.auto_repair_hour = None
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
        machine.auto_repair_hour = None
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

    @staticmethod
    def _sample_gamma(rng: random.Random, shape: float, scale: float) -> float:
        """Knuth/Marsaglia-Tsang gamma sampler via stdlib random."""
        shape = max(0.25, float(shape))
        scale = max(0.05, float(scale))
        if shape < 1.0:
            u = max(1e-12, rng.random())
            return MachineManager._sample_gamma(rng, shape + 1.0, scale) * (u ** (1.0 / shape))
        d = shape - 1.0 / 3.0
        c = 1.0 / math.sqrt(9.0 * d)
        while True:
            x = rng.gauss(0.0, 1.0)
            v = 1.0 + c * x
            if v <= 0.0:
                continue
            v = v * v * v
            u = rng.random()
            if u < 1.0 - 0.0331 * (x ** 4):
                return d * v * scale
            if math.log(max(1e-12, u)) < 0.5 * x * x + d * (1.0 - v + math.log(max(1e-12, v))):
                return d * v * scale

    @staticmethod
    def _sample_poisson(rng: random.Random, lam: float) -> float:
        """Knuth Poisson sampler with normal approximation for large lambda."""
        lam = max(0.1, float(lam))
        if lam > 60.0:
            return max(1.0, rng.gauss(lam, math.sqrt(lam)))
        l_thresh = math.exp(-lam)
        k = 0
        p = 1.0
        while p > l_thresh:
            k += 1
            p *= rng.random()
        return float(max(1, k - 1))

    def sample_repair_hours(self, machine: Machine, seed: int, hour: int) -> int:
        """Rastgele arıza için onarım süresini (saat, en az 1) seçilen dağılımdan çek."""
        mean = float(max(1, machine.avg_repair_hours))
        rng = random.Random(seed * 131 + hour * 17 + zlib.crc32(machine.machine_id.encode()))
        dist = machine.repair_distribution

        if dist == "Üstel":
            value = rng.expovariate(1.0 / mean)
        elif dist == "Üçgen":
            value = rng.triangular(0.5 * mean, 1.5 * mean, mean)
        elif dist == "Normal":
            sigma = max(0.25, 0.25 * mean)
            value = rng.gauss(mean, sigma)
        elif dist == "Log-normal":
            sigma = 0.35
            mu = math.log(mean) - 0.5 * (sigma ** 2)
            value = rng.lognormvariate(mu, sigma)
        elif dist == "Gamma":
            shape = 2.0
            value = self._sample_gamma(rng, shape=shape, scale=mean / shape)
        elif dist == "Weibull":
            shape = 1.5
            scale = mean / math.gamma(1.0 + 1.0 / shape)
            value = scale * ((-math.log(max(1e-12, 1.0 - rng.random()))) ** (1.0 / shape))
        elif dist == "Uniform":
            value = rng.uniform(0.5 * mean, 1.5 * mean)
        elif dist == "Beta":
            # Scaled Beta(2, 2) on [0.5*mean, 1.5*mean] -> mean equals `mean`
            u = self._sample_gamma(rng, 2.0, 1.0)
            v = self._sample_gamma(rng, 2.0, 1.0)
            beta_01 = u / max(1e-12, u + v)
            value = 0.5 * mean + mean * beta_01
        elif dist == "Poisson":
            value = self._sample_poisson(rng, mean)
        else:
            value = mean
        return max(1, int(round(value)))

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
                    hours = self.sample_repair_hours(machine, seed, next_hour)
                    machine.repair_remaining_hours = hours
                    machine.auto_repair_hour = next_hour + hours
                    failed_now.append(machine)
        return failed_now

    def process_auto_repairs(self, next_hour: int) -> List[Machine]:
        """Onarım süresi dolan rastgele arızalı makineleri tekrar çalıştır."""
        repaired: List[Machine] = []
        for machine in self.machines:
            if (
                machine.status == MACHINE_STATUS_FAILED
                and machine.auto_repair_hour is not None
                and next_hour >= machine.auto_repair_hour
            ):
                self.repair_machine(machine.machine_id)
                repaired.append(machine)
        return repaired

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
