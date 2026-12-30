from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator, PROBLEM_FACTORS


def test_sorun_enerji_sinir_ve_isim(tmp_path):
    sim = FactorySimulator(FactoryDatabase(tmp_path / "e.db"))
    sim.disruptions[list(PROBLEM_FACTORS)[0]] = 1  # elektrik kesintisi
    assert sim.step_one_hour().actual_output == 0
    assert not sim.disruptions and sim.energy_log[-1]["kwh"] == 0
    assert sim.step_one_hour().actual_output == 60 and sim.energy_log[-1]["kwh"] == 70
    sim.run_limit_hours = 2
    assert sim.limit_reached()
    sim.rename_worker(sim.workers[0].worker_id, "Ayşe Yılmaz")
    assert sim.workers[0].name == "Ayşe Yılmaz"
    sim.reset()
    assert not sim.energy_log and not sim.limit_reached()
