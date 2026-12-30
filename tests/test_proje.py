from app.simulation import proje


def test_vardiya_devri_ve_mola():
    plan = proje.Plan("x")
    assert proje.available_fraction(1, plan) == 0.75
    assert proje.available_fraction(5, plan) == 0.5
    assert proje.available_fraction(9, plan) == 0.75
    assert proje.available_fraction(1, proje.Plan("x", overlap=True)) == 1.0


def test_arizasiz_gun_elle_hesapla_ayni():
    # 2 vardiya x 60 adet x (8 - 0.25 - 0.5) saat = 870 adet
    assert proje.run_once(proje.Plan("x", failure_pct=0), seed=1, days=1)["made"] == 870


def test_dagilim_uydurma():
    rows = proje.fit_distributions(proje.synthetic_repair_times())
    assert {r["dist"] for r in rows} >= {"Üstel", "Normal", "Gamma"}


def test_canli_hatta_vardiya(tmp_path):
    from app.data.database import FactoryDatabase
    from app.simulation.factory import FactorySimulator
    sim = FactorySimulator(FactoryDatabase(tmp_path / "v.db"))
    sim.shift_plan = (30, 15)
    made = [sim.step_one_hour().actual_output for _ in range(9)]
    assert made[0] == 45 and made[4] == 30 and made[1] == 60 and made[8] == 45
    assert sim.settings.speed_multiplier == 1.0
