"""موتور شبیه‌سازی رویداد-گسسته (SimPy) برای صف بافر، Entity و ایستگاه‌های خط تولید."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Sequence

import simpy


@dataclass(frozen=True)
class StationSpec:
    """تعریف یک ایستگاه خط تولید با بافر ورودی و منابع."""

    key: str
    label: str
    servers: int
    service_hours: float
    failure_pct: float = 0.0
    repair_hours: float = 1.0


@dataclass
class StationMetrics:
    """شاخص‌های صف، بافر و بهره‌وری یک ایستگاه."""

    station_key: str
    station_label: str
    avg_queue_len: float
    max_queue_len: int
    avg_wait_hours: float
    max_wait_hours: float
    utilization_pct: float
    processed_entities: int


@dataclass
class LineDesResult:
    """نتیجه تجمیعی یک اجرای DES روی خط تولید."""

    scenario_name: str
    replications: int
    sim_hours: float
    completed_entities: int
    avg_time_in_system_hours: float
    stations: List[StationMetrics]


DEFAULT_CAR_LINE_STATIONS: List[StationSpec] = [
    StationSpec("body_shop", "Gövde / Kaynak", servers=2, service_hours=0.35),
    StationSpec("paint_qc", "Boya ve Kalite Kontrol", servers=2, service_hours=0.30),
    StationSpec("assembly", "Son Montaj", servers=3, service_hours=0.40),
]


def _run_single_replication(
    stations: Sequence[StationSpec],
    interarrival_hours: float,
    sim_hours: float,
    seed: int,
) -> Dict[str, object]:
    rng = random.Random(seed)
    env = simpy.Environment()

    resources: Dict[str, simpy.Resource] = {
        s.key: simpy.Resource(env, capacity=max(1, s.servers)) for s in stations
    }
    queue_samples: Dict[str, List[int]] = {s.key: [] for s in stations}
    wait_times: Dict[str, List[float]] = {s.key: [] for s in stations}
    busy_time: Dict[str, float] = {s.key: 0.0 for s in stations}
    processed: Dict[str, int] = {s.key: 0 for s in stations}

    completed_entities = 0
    system_times: List[float] = []

    def entity_flow(entity_id: int) -> None:
        nonlocal completed_entities
        arrival_t = env.now
        for spec in stations:
            res = resources[spec.key]
            queue_samples[spec.key].append(len(res.queue))
            req_start = env.now
            with res.request() as req:
                yield req
                wait = env.now - req_start
                wait_times[spec.key].append(wait)

                service_t = max(0.01, rng.expovariate(1.0 / max(0.05, spec.service_hours)))
                extra_repair = 0.0
                if spec.failure_pct > 0 and rng.random() * 100.0 < spec.failure_pct:
                    extra_repair = max(0.1, rng.uniform(0.5, 1.5) * spec.repair_hours)

                total_busy = service_t + extra_repair
                busy_time[spec.key] += total_busy
                yield env.timeout(total_busy)
                processed[spec.key] += 1

        completed_entities += 1
        system_times.append(env.now - arrival_t)

    def arrivals() -> None:
        eid = 0
        while env.now < sim_hours:
            eid += 1
            env.process(entity_flow(eid))
            gap = max(0.02, rng.expovariate(1.0 / max(0.05, interarrival_hours)))
            yield env.timeout(gap)

    env.process(arrivals())
    env.run(until=sim_hours)

    return {
        "completed": completed_entities,
        "avg_tis": (sum(system_times) / len(system_times)) if system_times else 0.0,
        "stations": {
            s.key: {
                "q_avg": (sum(queue_samples[s.key]) / len(queue_samples[s.key])) if queue_samples[s.key] else 0.0,
                "q_max": max(queue_samples[s.key]) if queue_samples[s.key] else 0,
                "w_avg": (sum(wait_times[s.key]) / len(wait_times[s.key])) if wait_times[s.key] else 0.0,
                "w_max": max(wait_times[s.key]) if wait_times[s.key] else 0.0,
                "util": min(100.0, (busy_time[s.key] / (max(1, s.servers) * sim_hours)) * 100.0),
                "proc": processed[s.key],
            }
            for s in stations
        },
    }


def run_car_line_des(
    scenario_name: str,
    interarrival_hours: float = 0.22,
    sim_hours: float = 8.0,
    replications: int = 10,
    base_seed: int = 2026,
    failure_pct: float = 5.0,
    repair_hours: float = 1.5,
    extra_workers: int = 0,
) -> LineDesResult:
    """اجرای چندتکراری DES برای خط تولید خودرو و استخراج متریک‌های صف/بافر."""
    stations = [
        StationSpec(
            key=s.key,
            label=s.label,
            servers=max(1, s.servers + (extra_workers if s.key == "assembly" else 0)),
            service_hours=s.service_hours,
            failure_pct=failure_pct,
            repair_hours=repair_hours,
        )
        for s in DEFAULT_CAR_LINE_STATIONS
    ]

    rep_results = [
        _run_single_replication(
            stations=stations,
            interarrival_hours=interarrival_hours,
            sim_hours=sim_hours,
            seed=base_seed + i,
        )
        for i in range(max(1, replications))
    ]

    station_metrics: List[StationMetrics] = []
    for s in stations:
        st_rows = [r["stations"][s.key] for r in rep_results]  # type: ignore[index]
        n = len(st_rows)
        station_metrics.append(
            StationMetrics(
                station_key=s.key,
                station_label=s.label,
                avg_queue_len=round(sum(x["q_avg"] for x in st_rows) / n, 3),
                max_queue_len=max(x["q_max"] for x in st_rows),
                avg_wait_hours=round(sum(x["w_avg"] for x in st_rows) / n, 3),
                max_wait_hours=round(max(x["w_max"] for x in st_rows), 3),
                utilization_pct=round(sum(x["util"] for x in st_rows) / n, 2),
                processed_entities=round(sum(x["proc"] for x in st_rows) / n),
            )
        )

    total_completed = round(sum(r["completed"] for r in rep_results) / len(rep_results))  # type: ignore[arg-type]
    avg_tis = round(sum(r["avg_tis"] for r in rep_results) / len(rep_results), 3)  # type: ignore[arg-type]

    return LineDesResult(
        scenario_name=scenario_name,
        replications=replications,
        sim_hours=sim_hours,
        completed_entities=total_completed,
        avg_time_in_system_hours=avg_tis,
        stations=station_metrics,
    )


def des_metrics_to_rows(result: LineDesResult) -> List[dict]:
    """تبدیل خروجی ایستگاه‌ها به جدول آماده برای Streamlit / CSV."""
    return [
        {
            "Senaryo": result.scenario_name,
            "İstasyon": m.station_label,
            "Ort. Kuyruk (Entity)": m.avg_queue_len,
            "Maks. Kuyruk": m.max_queue_len,
            "Ort. Bekleme (saat)": m.avg_wait_hours,
            "Maks. Bekleme (saat)": m.max_wait_hours,
            "Kullanım (%)": m.utilization_pct,
            "İşlenen Parça": m.processed_entities,
        }
        for m in result.stations
    ]
