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
