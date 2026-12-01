"""Phase 11 reporting, CSV export, and full 9-step classroom demo integration tests."""

from pathlib import Path

from app.ai.assistant import FactoryAIAssistant
from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator
from app.simulation.reports import (
    compute_inventory_consumption,
    compute_phase_comparison,
    export_report_to_csv,
)


def test_classroom_9_step_demonstration_flow_and_reports(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify the complete 9-step classroom demo scenario and phase comparison."""
    monkeypatch.setenv("AI_PROVIDER", "demo")
    sim = FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "demo.db"))
    assistant = FactoryAIAssistant(load_env=False)

    # STEP 1 & 2: Normal operations (Hours 1 & 2)
    r1 = sim.step_one_hour()
    r2 = sim.step_one_hour()
    assert r1.actual_output == 60
    assert r2.actual_output == 60

    # STEP 3 & 4: Assembly machine failure -> output decreases, downtime increases
    sim.trigger_scenario_machine_failure("MAK-02")
    r3 = sim.step_one_hour()
    assert r3.actual_output == 24
    assert r3.downtime_hours > 0

    # STEP 5 & 6: AI Assistant analyzes current problem and recommends repair
    rec = assistant.analyze(
        sim,
        "Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner.",
    )
    assert rec.suggested_decision_code == "repair_machine"

    # STEP 7 & 8: Apply recommended decision and observe recovered output
    decision = sim.apply_management_decision(rec.suggested_decision_code)
    assert decision.before_metrics["hourly_capacity"] == 24.0
    assert decision.after_metrics["hourly_capacity"] == 60.0

    r4 = sim.step_one_hour()
    assert r4.actual_output == 60

    # STEP 9: Compare results before, during, and after intervention
    phases = compute_phase_comparison(sim)
    assert phases["Problem Öncesi"]["avg_output"] == 60.0
    assert phases["Problem Sırasında"]["avg_output"] == 24.0
    assert phases["Karar Sonrası"]["avg_output"] == 60.0

    # Verify inventory consumption & CSV export
    consumption = compute_inventory_consumption(sim)
    total_units = 60 + 60 + 24 + 60
    frame_row = next(c for c in consumption if c["material_id"] == "MAT-01")
    assert frame_row["consumed_qty"] == float(total_units)

    csv_path = export_report_to_csv(sim, tmp_path / "rapor.csv")
    assert csv_path.exists()
    content = csv_path.read_text(encoding="utf-8-sig")
    assert "AI AKILLI FABRİKA SİMÜLATÖRÜ" in content
    assert "Problem Sırasında" in content
    assert "Makine Onarımı" in content
