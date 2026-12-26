"""Yeni özellikler: fabrikayı kapatma/açma, mamül deposu ve sevkiyat, çalışanlar, paralel makine."""
import os
import random
import tempfile

import pytest

from app.data.database import FactoryDatabase
from app.data.models import ScenarioConfig
from app.data.models_ext import SHIPMENT_CANCELLED, SHIPMENT_DELIVERED, SHIPMENT_IN_TRANSIT
from app.simulation.factory import FactorySimulator


def new_sim(path=None) -> FactorySimulator:
    return FactorySimulator(FactoryDatabase(path or os.path.join(tempfile.mkdtemp(), "t.db")))


def run(sim, hours):
    return [sim.step_one_hour() for _ in range(hours)]


def machine(sim, mid):
    return next(m for m in sim.machines if m.machine_id == mid)


# =============================================================== fabrika aç / kapat
def test_closed_factory_produces_nothing_and_uses_no_materials():
    sim = new_sim()
    run(sim, 3)
    sim.close_factory()
    stock = [m.current_stock for m in sim.materials]
    records = run(sim, 4)
    assert all(r.actual_output == 0 and r.operating_cost == 0 and r.material_cost == 0 for r in records)
    assert [m.current_stock for m in sim.materials] == stock          # hiçbir şey tüketilmedi
    assert sim.settings.current_hour == 7                             # saat işlemeye devam etti


def test_reopening_resumes_production_and_closes_the_incident():
    sim = new_sim()
    sim.close_factory()
    assert any(i.title == "Fabrika Kapatıldı" and i.status == "Aktif" for i in sim.get_incident_log())
    run(sim, 2)
    sim.open_factory()
    assert all(i.status != "Aktif" for i in sim.get_incident_log() if i.title == "Fabrika Kapatıldı")
    assert run(sim, 1)[0].actual_output == 60


def test_closing_twice_or_opening_twice_is_a_clear_error():
    sim = new_sim()
    with pytest.raises(ValueError):
        sim.open_factory()
    sim.close_factory()
    with pytest.raises(ValueError):
        sim.close_factory()


def test_closed_hours_do_not_distort_oee_but_do_count_against_the_target():
    sim = new_sim()
    run(sim, 6)
    before = sim.get_dashboard_summary()
    sim.close_factory()
    run(sim, 6)
    after = sim.get_dashboard_summary()
    assert after["oee_score_pct"] == before["oee_score_pct"]                    # planlı duruş OEE dışı
    assert after["production_efficiency_pct"] < before["production_efficiency_pct"]   # hedefe karşı düşer


def test_supplier_deliveries_still_arrive_while_closed():
    sim = new_sim()
    before = next(m for m in sim.materials if m.material_id == "MAT-01").current_stock
    sim.create_purchase_order("TED-01", "MAT-01", 500)
    sim.close_factory()
    run(sim, 80)
    assert next(m for m in sim.materials if m.material_id == "MAT-01").current_stock >= before + 500


def test_closed_state_survives_reload():
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    sim = new_sim(path)
    sim.close_factory()
    assert new_sim(path).factory_open is False


# =============================================================== mamül deposu + sevkiyat
def test_finished_goods_stock_equals_accepted_production():
    sim = new_sim()
    run(sim, 5)
    assert sim.get_logistics_summary()["finished_goods_stock"] == sim.get_dashboard_summary()["accepted_production"]


def test_shipment_lifecycle_stock_cost_and_delivery():
    sim = new_sim()
    run(sim, 5)
    stock = sim.logistics.stock()
    shipment = sim.create_shipment("HDF-01", 100)                      # 6 saat, 8 TL/adet
    assert shipment.status == SHIPMENT_IN_TRANSIT and shipment.shipping_cost == 800.0
    assert shipment.arrival_hour == sim.settings.current_hour + 6
    assert sim.logistics.stock() == stock - 100
    run(sim, 5)
    assert shipment.status == SHIPMENT_IN_TRANSIT
    run(sim, 1)
    assert shipment.status == SHIPMENT_DELIVERED
    assert sim.get_logistics_summary()["units_delivered"] == 100


def test_cancelled_shipment_returns_goods_to_stock():
    sim = new_sim()
    run(sim, 4)
    stock = sim.logistics.stock()
    shipment = sim.create_shipment("HDF-02", 50)
    sim.cancel_shipment(shipment.shipment_id)
    assert shipment.status == SHIPMENT_CANCELLED and sim.logistics.stock() == stock
    assert sim.get_logistics_summary()["total_logistics_cost"] == 0
    with pytest.raises(ValueError):
        sim.cancel_shipment(shipment.shipment_id)                      # ikinci kez iptal edilemez


def test_cannot_ship_or_withdraw_more_than_the_stock():
    sim = new_sim()
    run(sim, 2)
    available = sim.logistics.stock()
    with pytest.raises(ValueError):
        sim.create_shipment("HDF-01", available + 1)
    with pytest.raises(ValueError):
        sim.withdraw_finished_goods(available + 1, "Numune")
    with pytest.raises(ValueError):
        sim.create_shipment("HDF-01", 0)
    with pytest.raises(ValueError):
        sim.create_shipment("YOK", 1)


def test_manual_withdrawal_reduces_stock_and_is_logged():
    sim = new_sim()
    run(sim, 3)
    stock = sim.logistics.stock()
    sim.withdraw_finished_goods(10, "Numune")
    assert sim.logistics.stock() == stock - 10
    assert sim.withdrawals[-1].reason == "Numune"
    with pytest.raises(ValueError):
        sim.withdraw_finished_goods(1, "   ")


def test_shipping_cost_is_added_to_total_cost_but_revenue_is_unchanged():
    base, shipped = new_sim(), new_sim()
    run(base, 5); run(shipped, 5)
    shipped.create_shipment("HDF-03", 100)                              # 12 TL x 100
    b, s = base.get_dashboard_summary(), shipped.get_dashboard_summary()
    assert s["total_revenue"] == b["total_revenue"]
    assert s["total_cost"] == pytest.approx(b["total_cost"] + 1200.0)


def test_destination_management_and_protection():
    sim = new_sim()
    dest = sim.add_destination("Ankara Tesisi", 12, 15.0)
    assert dest.destination_id == "HDF-04"
    sim.edit_destination("HDF-04", "Ankara Tesisi 2", 8, 10.0)
    run(sim, 3)
    sim.create_shipment("HDF-04", 20)
    with pytest.raises(ValueError):
        sim.delete_destination("HDF-04")                                 # yolda sevkiyat var
    for bad in [("", 5, 1.0), ("X", 0, 1.0), ("X", 5, -1.0), ("X", 5, float("nan"))]:
        with pytest.raises(ValueError):
            sim.add_destination(*bad)


def test_logistics_state_survives_reload():
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    sim = new_sim(path)
    run(sim, 4)
    sim.create_shipment("HDF-01", 30)
    sim.withdraw_finished_goods(5, "Fire")
    again = new_sim(path)
    assert again.logistics.stock() == sim.logistics.stock()
    assert len(again.shipments) == 1 and again.shipments[0].quantity == 30
    assert again.withdrawals[0].reason == "Fire"


# =============================================================== çalışanlar
def test_default_staffing_changes_nothing():
    sim = new_sim()
    assert len(sim.workers) == 11
    assert all(m.staffing_factor == 1.0 for m in sim.machines)
    assert sim.workforce.labor_cost_delta_per_hour() == 0.0
    assert sim.get_workforce_summary()["idle_workers"] == 0


def test_understaffed_machine_slows_down_in_proportion():
    sim = new_sim()
    worker = next(w for w in sim.workers if w.machine_id == "MAK-02")        # 3 gerekli, 3 var
    sim.fire_worker(worker.worker_id)                                          # 2 / 3
    assert machine(sim, "MAK-02").staffing_factor == pytest.approx(2 / 3)
    assert sim.get_current_hourly_capacity() == pytest.approx(40.0)
    assert run(sim, 1)[0].actual_output == 40


def test_manual_reassignment_restores_capacity_and_preview_is_truthful():
    sim = new_sim()
    sim.fire_worker(next(w for w in sim.workers if w.machine_id == "MAK-02").worker_id)
    spare = sim.hire_worker("Yedek Çalışan")                                   # havuzda, boşta
    assert spare.worker_id in {w.worker_id for w in sim.workforce.idle_workers()}
    predicted = sim.preview_capacity_if_assignment(spare.worker_id, "MAK-02")
    assert sim.get_current_hourly_capacity() == pytest.approx(40.0)            # önizleme gerçeği değiştirmedi
    sim.assign_worker(spare.worker_id, "MAK-02")
    assert sim.get_current_hourly_capacity() == predicted == 60.0
    assert sim.workforce.idle_workers() == []


def test_workers_of_a_failed_machine_are_idle_and_can_be_sent_elsewhere():
    sim = new_sim()
    sim.trigger_scenario_machine_failure("MAK-05")
    idle_ids = {w.worker_id for w in sim.workforce.idle_workers()}
    crew = {w.worker_id for w in sim.workers if w.machine_id == "MAK-05"}
    assert crew and crew == idle_ids
    sim.assign_worker(sorted(crew)[0], "MAK-01")
    assert len(sim.workforce.idle_workers()) == len(crew) - 1


def test_extra_worker_adds_wage_and_fewer_workers_saves_it():
    base, more, fewer = new_sim(), new_sim(), new_sim()
    more.hire_worker("Ek Çalışan", None, 200.0)
    fewer.fire_worker(fewer.workers[-1].worker_id)                              # MAK-05'ten bir kişi
    c = [run(x, 1)[0].operating_cost for x in (base, more, fewer)]
    assert c[1] == pytest.approx(c[0] + 200.0)
    assert c[2] == pytest.approx(c[0] - 160.0)


def test_required_operators_can_be_changed():
    sim = new_sim()
    sim.set_required_operators("MAK-01", 4)                                     # 2 var / 4 gerekli
    assert machine(sim, "MAK-01").staffing_factor == 0.5
    assert sim.workforce.labor_cost_delta_per_hour() == pytest.approx(-2 * 160.0)


def test_workforce_validation():
    sim = new_sim()
    for bad in [lambda: sim.hire_worker(""), lambda: sim.hire_worker("A", "YOK"),
                lambda: sim.hire_worker("A", None, -5.0), lambda: sim.hire_worker("A", None, float("nan")),
                lambda: sim.fire_worker("YOK"), lambda: sim.assign_worker("CAL-01", "YOK"),
                lambda: sim.set_required_operators("MAK-01", -1), lambda: sim.set_required_operators("MAK-01", 99)]:
        with pytest.raises(ValueError):
            bad()


def test_workforce_survives_reload_and_old_database_gets_default_crew():
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    sim = new_sim(path)
    sim.fire_worker(sim.workers[0].worker_id)
    sim.hire_worker("Kalıcı", "MAK-03", 175.0)
    again = new_sim(path)
    assert [(w.worker_id, w.machine_id, w.hourly_wage) for w in again.workers] == \
           [(w.worker_id, w.machine_id, w.hourly_wage) for w in sim.workers]
    again.db.clear_extras()                                                      # "eski veritabanı" gibi
    legacy = new_sim(path)
    assert len(legacy.workers) == 11 and legacy.factory_open is True


def test_what_if_scenario_sees_the_real_staffing():
    sim = new_sim()
    cfg = ScenarioConfig(scenario_id="S", name="t", description="", simulation_hours=8, capacity_multiplier=1.0,
                         consumption_multiplier=1.0, supplier_lead_time_hours=24, defect_rate=0.03,
                         safety_stock_multiplier=1.0, downtime_reduction_factor=0.0)
    full = sim.run_and_save_scenario(cfg).total_production
    sim.fire_worker(next(w for w in sim.workers if w.machine_id == "MAK-02").worker_id)
    reduced = sim.run_and_save_scenario(cfg).total_production
    assert reduced < full


# =============================================================== paralel makine
def raise_line_cap(sim, cap=100.0):
    s = sim.settings
    sim.configure_production_parameters(cap, s.shift_hours, s.num_shifts, s.working_days_per_week,
                                        s.num_production_lines, s.daily_target, s.speed_multiplier)


def test_parallel_machine_raises_stage_capacity_when_staffed():
    sim = new_sim()
    raise_line_cap(sim)
    assert sim.get_current_hourly_capacity() == 60.0                            # MAK-02 gerçek darboğaz
    predicted = sim.preview_capacity_if_machine_added("MAK-02", 60.0, 3, True)
    machine_added = sim.add_machine("Montaj Makinesi 2", "MAK-02", 60.0, 240.0, 3)
    assert machine_added.machine_id == "MAK-06" and machine_added.parallel_of == "MAK-02"
    assert sim.get_current_hourly_capacity() == predicted == 65.0               # yeni darboğaz: MAK-03 (65)
    assert len(sim.workers) == 14 and machine(sim, "MAK-06").staffing_factor == 1.0


def test_unstaffed_new_machine_adds_nothing():
    sim = new_sim()
    raise_line_cap(sim)
    sim.add_machine("Montaj Makinesi 2", "MAK-02", 60.0, 240.0, 3, hire_crew=False)
    assert machine(sim, "MAK-06").staffing_factor == 0.0
    assert sim.get_current_hourly_capacity() == 60.0
    crew = [sim.hire_worker(f"Yeni {i}", "MAK-06") for i in range(3)]
    assert crew and sim.get_current_hourly_capacity() == 65.0


def test_parallel_machine_gives_redundancy_when_the_original_fails():
    plain, redundant = new_sim(), new_sim()
    redundant.add_machine("Montaj Makinesi 2", "MAK-02", 60.0, 240.0, 3)
    for sim in (plain, redundant):
        sim.trigger_scenario_machine_failure("MAK-02")
    assert plain.get_current_hourly_capacity() == 24.0
    assert redundant.get_current_hourly_capacity() == 60.0                     # yedek makine devrede


def test_added_machine_can_be_removed_but_original_cannot():
    sim = new_sim()
    sim.add_machine("Montaj Makinesi 2", "MAK-02", 60.0, 240.0, 3)
    sim.remove_machine("MAK-06")
    assert all(m.machine_id != "MAK-06" for m in sim.machines)
    assert len(sim.workers) == 14 and len(sim.workforce.idle_workers()) == 3   # ekip havuza döndü
    with pytest.raises(ValueError):
        sim.remove_machine("MAK-02")
    assert sim.add_machine("Yeni", "MAK-02", 60.0, 240.0, 0).machine_id == "MAK-06"


def test_new_machine_validation():
    sim = new_sim()
    sim.add_machine("Paralel", "MAK-02", 60.0, 240.0, 1)
    for args in [("", "MAK-02", 60.0, 1.0, 1), ("X", "YOK", 60.0, 1.0, 1), ("X", "MAK-06", 60.0, 1.0, 1),
                 ("X", "MAK-02", 0.0, 1.0, 1), ("X", "MAK-02", float("nan"), 1.0, 1),
                 ("X", "MAK-02", 6000.0, 1.0, 1), ("X", "MAK-02", 60.0, -1.0, 1), ("X", "MAK-02", 60.0, 1.0, 99)]:
        with pytest.raises(ValueError):
            sim.add_machine(*args)


def test_added_machine_survives_reload_and_runs_in_production():
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    sim = new_sim(path)
    raise_line_cap(sim)
    sim.add_machine("Montaj Makinesi 2", "MAK-02", 60.0, 240.0, 3)
    again = new_sim(path)
    m6 = machine(again, "MAK-06")
    assert m6.parallel_of == "MAK-02" and m6.required_operators == 3 and m6.staffing_factor == 1.0
    assert run(again, 1)[0].actual_output == 65


# =============================================================== rastgele uzun koşu
def test_random_long_runs_keep_every_new_invariant():
    for seed in range(25):
        rng = random.Random(seed)
        sim = new_sim()
        for _ in range(45):
            a = rng.random()
            try:
                if a < .06: sim.close_factory()
                elif a < .12: sim.open_factory()
                elif a < .20: sim.create_shipment(rng.choice(["HDF-01", "HDF-02", "HDF-03"]), rng.randint(1, 80))
                elif a < .24 and sim.shipments: sim.cancel_shipment(rng.choice(sim.shipments).shipment_id)
                elif a < .28: sim.withdraw_finished_goods(rng.randint(1, 30), "Test")
                elif a < .34: sim.hire_worker(f"W{rng.randint(1, 99)}", rng.choice([None, "MAK-01", "MAK-04"]))
                elif a < .40 and sim.workers: sim.fire_worker(rng.choice(sim.workers).worker_id)
                elif a < .48 and sim.workers:
                    sim.assign_worker(rng.choice(sim.workers).worker_id, rng.choice([None] + [m.machine_id for m in sim.machines]))
                elif a < .52: sim.add_machine("P", rng.choice(["MAK-01", "MAK-02", "MAK-04"]), 60.0, 100.0, rng.randint(0, 3), rng.random() < .5)
                elif a < .56:
                    added = [m.machine_id for m in sim.machines if m.parallel_of]
                    if added: sim.remove_machine(rng.choice(added))
                elif a < .62: sim.trigger_scenario_machine_failure(rng.choice([m.machine_id for m in sim.machines]))
                elif a < .68: sim.repair_machine(rng.choice([m.machine_id for m in sim.machines]))
            except ValueError:
                pass
            rec = sim.step_one_hour()
            d = sim.get_dashboard_summary()
            assert sim.logistics.stock() >= 0
            assert d["finished_goods_stock"] == sim.logistics.stock()
            assert all(0.0 <= m.staffing_factor <= 1.0 for m in sim.machines)
            assert all(w.machine_id is None or w.machine_id in {m.machine_id for m in sim.machines} for w in sim.workers)
            assert d["total_cost"] >= 0 and rec.operating_cost >= 0
            assert 0 <= d["oee_score_pct"] <= 100.0001
            if not sim.factory_open:
                assert rec.actual_output == 0
            assert rec.accepted_output + rec.defective_output == rec.actual_output
            assert all(m.current_stock >= -1e-6 for m in sim.materials)
