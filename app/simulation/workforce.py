"""Çalışan yönetimi: işe alma, çıkarma, makineye atama ve ücret farkı.

Temel fikir (basit ve açıklanabilir):
  * Her makinenin gereken operatör sayısı vardır (required_operators).
  * Makineye atanan çalışan sayısı gerekenden azsa makine ORANTILI yavaşlar:
        staffing_factor = min(1, atanan / gereken)      (örn. 2 / 3 -> %66,7)
  * Atama TAMAMEN elle yapılır. Makine arızalansa bile çalışanlar o makinede kalır;
    siz onları başka makineye gönderirsiniz.
  * Standart ekibin ücreti makinenin saatlik maliyetine zaten dahildir.
    Bu yüzden maliyete yalnızca FARK eklenir:
        fark = (tüm çalışanların ücreti) - (gereken operatör sayısı x standart ücret)
    Varsayılan kadroda fark sıfırdır; fazla çalışan maliyeti artırır, eksik çalışan azaltır.
"""

from typing import Dict, List, Optional

from app.data.models import MACHINE_STATUS_RUNNING, Machine
from app.data.models_ext import Worker

STANDARD_HOURLY_WAGE = 160.0
DEFAULT_CREW: Dict[str, int] = {"MAK-01": 2, "MAK-02": 3, "MAK-03": 2, "MAK-04": 2, "MAK-05": 2}
MAX_WAGE = 5000.0


def default_workers(crew: Dict[str, int] = None, wage: float = STANDARD_HOURLY_WAGE) -> List[Worker]:
    """Varsayılan kadro: her makinede tam gereken sayıda çalışan."""
    workers: List[Worker] = []
    for machine_id, count in (crew or DEFAULT_CREW).items():
        for _ in range(count):
            workers.append(Worker(f"CAL-{len(workers) + 1:02d}", f"Çalışan {len(workers) + 1:02d}",
                                  machine_id, wage))
    return workers


class WorkforceManager:
    def __init__(self, workers: List[Worker], machines: List[Machine], standard_wage: float) -> None:
        self.workers = workers
        self.machines = machines
        self.standard_wage = standard_wage

    # ------------------------------------------------------------ sorgular
    def _machine(self, machine_id: str) -> Machine:
        for m in self.machines:
            if m.machine_id == machine_id:
                return m
        raise ValueError(f"Makine bulunamadı: {machine_id}")

    def _worker(self, worker_id: str) -> Worker:
        for w in self.workers:
            if w.worker_id == worker_id:
                return w
        raise ValueError(f"Çalışan bulunamadı: {worker_id}")

    def assigned_count(self, machine_id: str) -> int:
        return sum(1 for w in self.workers if w.machine_id == machine_id)

    def apply_staffing(self) -> None:
        """Her makinenin staffing_factor değerini güncelle (kapasite hesabı bunu kullanır)."""
        for m in self.machines:
            if m.required_operators <= 0:
                m.staffing_factor = 1.0
            else:
                m.staffing_factor = min(1.0, self.assigned_count(m.machine_id) / m.required_operators)

    def idle_workers(self) -> List[Worker]:
        """Üretmeyen çalışanlar: havuzda bekleyenler + çalışmayan makinede duranlar."""
        running = {m.machine_id for m in self.machines if m.status == MACHINE_STATUS_RUNNING}
        return [w for w in self.workers if w.machine_id is None or w.machine_id not in running]

    def labor_cost_delta_per_hour(self) -> float:
        baseline = self.standard_wage * sum(max(0, m.required_operators) for m in self.machines)
        return round(sum(w.hourly_wage for w in self.workers) - baseline, 2)

    def summary(self) -> Dict[str, float]:
        idle = self.idle_workers()
        required = sum(max(0, m.required_operators) for m in self.machines)
        return {
            "total_workers": len(self.workers),
            "required_workers": required,
            "idle_workers": len(idle),
            "unassigned_workers": sum(1 for w in self.workers if w.machine_id is None),
            "labor_cost_delta_per_hour": self.labor_cost_delta_per_hour(),
        }

    # -------------------------------------------------------- işlemler
    @staticmethod
    def _clean_wage(wage: float) -> float:
        if not isinstance(wage, (int, float)) or wage != wage or wage < 0 or wage > MAX_WAGE:
            raise ValueError(f"Saatlik ücret 0 ile {MAX_WAGE:.0f} TL arasında olmalıdır.")
        return float(wage)

    def hire(self, name: str, machine_id: Optional[str] = None, hourly_wage: Optional[float] = None) -> Worker:
        clean = (name or "").strip()
        if not clean or len(clean) > 40:
            raise ValueError("Çalışan adı boş olamaz ve 40 karakteri geçemez.")
        if machine_id is not None:
            self._machine(machine_id)
        wage = self.standard_wage if hourly_wage is None else self._clean_wage(hourly_wage)
        number = 1 + max((int(w.worker_id.split("-")[1]) for w in self.workers
                          if w.worker_id.startswith("CAL-") and w.worker_id.split("-")[1].isdigit()), default=0)
        worker = Worker(f"CAL-{number:02d}", clean, machine_id, wage)
        self.workers.append(worker)
        self.apply_staffing()
        return worker

    def fire(self, worker_id: str) -> Worker:
        worker = self._worker(worker_id)
        self.workers.remove(worker)
        self.apply_staffing()
        return worker

    def assign(self, worker_id: str, machine_id: Optional[str]) -> Worker:
        worker = self._worker(worker_id)
        if machine_id is not None:
            self._machine(machine_id)
        worker.machine_id = machine_id
        self.apply_staffing()
        return worker

    def set_wage(self, worker_id: str, hourly_wage: float) -> Worker:
        worker = self._worker(worker_id)
        worker.hourly_wage = self._clean_wage(hourly_wage)
        return worker

    def set_required_operators(self, machine_id: str, count: int) -> Machine:
        if not isinstance(count, int) or isinstance(count, bool) or count < 0 or count > 50:
            raise ValueError("Gereken operatör sayısı 0 ile 50 arasında tam sayı olmalıdır.")
        machine = self._machine(machine_id)
        machine.required_operators = count
        self.apply_staffing()
        return machine

    def release_machine(self, machine_id: str) -> int:
        """Bir makine silinirken çalışanlarını boşta havuzuna gönder."""
        moved = 0
        for w in self.workers:
            if w.machine_id == machine_id:
                w.machine_id = None
                moved += 1
        return moved
