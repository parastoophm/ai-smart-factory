"""İşlem süresi artık gerçek: kapasite = 60 / süre ve üretimi gerçekten değiştirir."""
import os
import tempfile

import pytest

from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator


def _sim() -> FactorySimulator:
    return FactorySimulator(FactoryDatabase(os.path.join(tempfile.mkdtemp(), "t.db")))


def _config(sim, mid="MAK-02", **changes):
    m = next(x for x in sim.machines if x.machine_id == mid)
    values = dict(name=m.name, capacity_per_hour=m.capacity_per_hour, processing_time_min=m.processing_time_min,
                  operating_speed=m.operating_speed, failure_probability=0.0, avg_repair_hours=m.avg_repair_hours,
                  maintenance_duration_hours=m.maintenance_duration_hours, maintenance_interval_hours=0,
                  hourly_operating_cost=m.hourly_operating_cost)
    values.update(changes)
    return sim.configure_machine(mid, **values)


def test_changing_time_changes_capacity_and_production():
    sim = _sim()
    _config(sim, processing_time_min=2.0)                 # slower machine: 2 min per unit
    m = next(x for x in sim.machines if x.machine_id == "MAK-02")
    assert m.capacity_per_hour == 30.0
    assert sim.get_current_hourly_capacity() == 30.0
    assert sum(sim.step_one_hour().actual_output for _ in range(5)) == 150


def test_changing_capacity_updates_the_time():
    sim = _sim()
    _config(sim, "MAK-01", capacity_per_hour=120.0)
    m = next(x for x in sim.machines if x.machine_id == "MAK-01")
    assert m.processing_time_min == 0.5


def test_faster_time_cannot_exceed_the_next_bottleneck():
    sim = _sim()
    _config(sim, processing_time_min=0.5)                 # MAK-02 now 120/h, but the line is limited elsewhere
    assert sim.get_current_hourly_capacity() == 60.0      # configured line capacity / other stages still limit


def test_both_changed_at_once_capacity_wins():
    sim = _sim()
    _config(sim, capacity_per_hour=40.0, processing_time_min=5.0)
    m = next(x for x in sim.machines if x.machine_id == "MAK-02")
    assert m.capacity_per_hour == 40.0 and m.processing_time_min == 1.5


def test_saving_unchanged_values_changes_nothing():
    sim = _sim()
    before = [(m.capacity_per_hour, m.processing_time_min) for m in sim.machines]
    for m in list(sim.machines):
        _config(sim, m.machine_id)
    assert [(m.capacity_per_hour, m.processing_time_min) for m in sim.machines] == before


def test_impossible_time_gives_a_clear_error_not_a_crash():
    sim = _sim()
    with pytest.raises(ValueError):
        _config(sim, processing_time_min=0.001)            # would mean 60000 units/hour
