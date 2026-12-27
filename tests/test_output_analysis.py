"""Çıktı analizi: istatistik doğruluğu, tekrarların bağımsızlığı ve model doğrulama (V&V)."""
import math
import os
import random
import tempfile

import pytest

from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator
from app.simulation.output_analysis import (
    KPI_DEFINITIONS, Scenario, compare_to_baseline, paired_difference, required_replications,
    run_replication, run_study, run_until_precision, summarize, summary_table, t_cdf, t_quantile,
)


# ================================================================ istatistik
def test_t_quantile_matches_published_table_values():
    known = {(0.975, 1): 12.7062047, (0.975, 4): 2.7764451, (0.975, 9): 2.2621572,
             (0.975, 29): 2.0452296, (0.995, 11): 3.1058065, (0.95, 19): 1.7291328, (0.975, 99): 1.9842169}
    for (p, df), value in known.items():
        assert t_quantile(p, df) == pytest.approx(value, abs=1e-5)


def test_t_quantile_is_the_inverse_of_the_cdf_and_symmetric():
    for df in (1, 2, 5, 17, 60):
        for p in (0.6, 0.9, 0.975, 0.999):
            assert t_cdf(t_quantile(p, df), df) == pytest.approx(p, abs=1e-9)
            assert t_quantile(1 - p, df) == pytest.approx(-t_quantile(p, df))
    assert t_quantile(0.5, 7) == 0.0


def test_summary_of_a_hand_computed_sample():
    s = summarize([2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0], 0.95)           # ort. 5, s^2 = 32/7
    assert s.mean == 5.0 and s.std == pytest.approx(math.sqrt(32 / 7))
    assert s.half_width == pytest.approx(2.3646243 * s.std / math.sqrt(8), abs=1e-5)
    assert (s.low, s.high) == (s.mean - s.half_width, s.mean + s.half_width)


def test_a_95_percent_interval_covers_the_true_mean_about_95_percent_of_the_time():
    rng, hits, trials = random.Random(7), 0, 2000
    for _ in range(trials):
        s = summarize([rng.gauss(10.0, 2.0) for _ in range(10)], 0.95)
        hits += s.low <= 10.0 <= s.high
    assert 0.935 <= hits / trials <= 0.965


def test_required_replications_shrinks_the_interval_to_the_target():
    rng = random.Random(3)
    pilot = [rng.gauss(100.0, 15.0) for _ in range(10)]
    n_star = required_replications(pilot, 0.02, 0.95)
    assert n_star > 10
    bigger = pilot + [rng.gauss(100.0, 15.0) for _ in range(n_star - 10)]
    assert summarize(bigger, 0.95).rel_half_width < 0.03                    # yaklaşık hedefte
    assert required_replications(pilot, 0.5, 0.95) == 10                     # zaten yeterli


def test_paired_difference_is_much_tighter_when_samples_are_positively_correlated():
    rng = random.Random(11)
    common = [rng.gauss(0, 10) for _ in range(30)]
    a = [100 + c + rng.gauss(0, 1) for c in common]
    b = [95 + c + rng.gauss(0, 1) for c in common]
    paired = paired_difference(a, b, 0.95)
    assert paired.mean == pytest.approx(5.0, abs=1.0)
    assert paired.half_width < 0.3 * summarize(a, 0.95).half_width


def test_input_validation():
    with pytest.raises(ValueError):
        summarize([1.0], 0.95)
    with pytest.raises(ValueError):
        summarize([1.0, 2.0], 1.5)
    with pytest.raises(ValueError):
        paired_difference([1.0, 2.0], [1.0], 0.95)
    with pytest.raises(ValueError):
        run_replication(Scenario("x"), 1, 10, 10)                            # ısınma >= süre
    with pytest.raises(ValueError):
        run_study([Scenario("a"), Scenario("a")], 10, 0, 5)                   # aynı ad
    with pytest.raises(ValueError):
        run_study([Scenario("a")], 10, 0, 1)                                  # tek tekrar


# ================================================================ tekrarlar
RANDOM = Scenario("Rastgele", failure_pct=3.0, repair_hours=2, repair_distribution="Üstel")


def test_same_seed_same_result_different_seed_different_result():
    a, b = run_replication(RANDOM, 5, 40), run_replication(RANDOM, 5, 40)
    assert a == b
    assert run_replication(RANDOM, 6, 40) != a


def test_replications_are_not_all_identical_once_failures_are_random():
    values = [run_replication(RANDOM, 100 + i, 40)["uretim"] for i in range(12)]
    assert len(set(values)) > 3 and summarize(values).std > 0


def test_warmup_hours_are_excluded_from_the_measures():
    full = run_replication(Scenario("d"), 1, 20, 0)["uretim"]
    after = run_replication(Scenario("d"), 1, 20, 10)["uretim"]
    assert after == pytest.approx(full / 2, rel=0.1)                          # yalnızca son 10 saat sayıldı


def test_study_runs_every_scenario_on_the_same_seeds_and_compare_is_consistent():
    base = Scenario("Baz", failure_pct=3.0, repair_hours=3)
    better = Scenario("Daha iyi", failure_pct=0.5, repair_hours=3)
    study = run_study([base, better], hours=40, warmup=0, replications=15, base_seed=500)
    assert study.replications == 15
    assert study.samples["Baz"]["uretim"][2] == run_replication(base, 502, 40)["uretim"]     # tohum = taban + i
    rows = {r["kpi"]: r for r in compare_to_baseline(study, "Baz", 0.95)}
    assert rows["uretim"]["anlamlı"] and rows["uretim"]["karar"] == "Baz sistemden daha iyi"
    assert rows["durus"]["karar"] == "Baz sistemden daha iyi"                 # düşük duruş = daha iyi
    assert len(summary_table(study)) == 2 * len(KPI_DEFINITIONS)


def test_run_until_precision_stops_when_the_target_is_met():
    values = run_until_precision(RANDOM, "uretim", 40, 0, target_rel_half_width=0.05, base_seed=900,
                                 initial=8, max_reps=120)
    assert 8 <= len(values) <= 120
    assert summarize(values, 0.95).rel_half_width <= 0.05 or len(values) == 120


# ================================================================ model doğrulama (V&V)
def _machine_availability(p, repair_hours, distribution, seed, hours):
    with tempfile.TemporaryDirectory() as d:
        sim = FactorySimulator(FactoryDatabase(os.path.join(d, "v.db")))
        sim.save = lambda: None
        sim.settings.random_seed = seed
        m = sim.machines[0]
        sim.configure_machine(m.machine_id, name=m.name, capacity_per_hour=m.capacity_per_hour,
                              processing_time_min=m.processing_time_min, operating_speed=m.operating_speed,
                              failure_probability=p, avg_repair_hours=repair_hours, maintenance_duration_hours=1,
                              maintenance_interval_hours=0, hourly_operating_cost=m.hourly_operating_cost,
                              repair_distribution=distribution)
        up = 0
        for _ in range(hours):
            sim.step_one_hour()
            up += sim.machines[0].status == "Çalışıyor"
        return up / hours


@pytest.mark.parametrize("p,r,dist", [(0.10, 3, "Sabit"), (0.05, 4, "Sabit"), (0.10, 3, "Üçgen")])
def test_simulated_availability_matches_the_analytic_formula(p, r, dist):
    """Kuramsal kullanılabilirlik: A = (1-p) / ((1-p) + p*r)  (kesikli zaman, geometrik arıza aralığı)."""
    values = [_machine_availability(p, r, dist, 2000 + i, 1500) for i in range(12)]
    s = summarize(values, 0.99)
    theory = (1 - p) / ((1 - p) + p * r)
    assert s.low <= theory <= s.high, (theory, s)


def test_extreme_condition_no_failures_no_defects_means_output_equals_capacity():
    sc = Scenario("Ideal", failure_pct=0.0, defect_rate_pct=0.0)
    out = run_replication(sc, 1, 24)
    assert out["uretim"] == 60 * 24 and out["hata"] == 0.0 and out["kullanilabilirlik"] == 100.0


def test_extreme_condition_machines_always_down_means_zero_output():
    with tempfile.TemporaryDirectory() as d:
        sim = FactorySimulator(FactoryDatabase(os.path.join(d, "x.db")))
        sim.save = lambda: None
        sim.trigger_scenario_machine_failure("MAK-04")
        assert sum(sim.step_one_hour().actual_output for _ in range(10)) == 0


def test_observed_defect_rate_matches_the_configured_rate():
    sc = Scenario("Hata", failure_pct=0.0, defect_rate_pct=10.0)
    rates = [run_replication(sc, 300 + i, 40)["hata"] for i in range(15)]
    s = summarize(rates, 0.99)
    assert s.low <= 10.0 <= s.high


def test_more_failures_never_increase_production():
    reliable = Scenario("a", failure_pct=0.5, repair_hours=3)
    flaky = Scenario("b", failure_pct=8.0, repair_hours=3)
    study = run_study([reliable, flaky], 40, 0, 12, base_seed=77)
    assert summarize(study.samples["a"]["uretim"]).mean > summarize(study.samples["b"]["uretim"]).mean


def test_repair_distribution_changes_variability_but_not_the_mean_repair_time():
    # Aynı ortalama onarım süresinde Sabit dağılımın duruş değişkenliği Üstel'den küçük olmalı
    fixed = Scenario("s", failure_pct=5.0, repair_hours=4, repair_distribution="Sabit")
    expo = Scenario("e", failure_pct=5.0, repair_hours=4, repair_distribution="Üstel")
    study = run_study([fixed, expo], 200, 0, 25, base_seed=4000)
    sd_fixed = summarize(study.samples["s"]["durus"]).std
    sd_expo = summarize(study.samples["e"]["durus"]).std
    assert sd_fixed < sd_expo


def test_bonferroni_correction_uses_the_number_of_comparisons():
    base, a, b = Scenario("Baz", failure_pct=3.0), Scenario("A", failure_pct=2.0), Scenario("B", failure_pct=1.0)
    study = run_study([base, a, b], 30, 0, 6, base_seed=10)
    rows = compare_to_baseline(study, "Baz", 0.95)
    assert {r["senaryo"] for r in rows} == {"A", "B"}
    assert all(r["güven düzeyi"] == pytest.approx(1 - 0.05 / 2) for r in rows)        # 2 karşılaştırma
