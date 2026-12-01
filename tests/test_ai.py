"""Unit tests for Phase 10 AI Assistant context builder and Demo Mode."""

from pathlib import Path

from app.ai.assistant import FactoryAIAssistant
from app.ai.prompts import build_factory_context
from app.data.database import FactoryDatabase
from app.simulation.factory import FactorySimulator


def _make_sim(tmp_path: Path) -> FactorySimulator:
    return FactorySimulator(database=FactoryDatabase(db_path=tmp_path / "ai.db"))


def test_ai_demo_mode_diagnoses_assembly_failure_and_suggests_repair(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify Demo Mode clearly labels itself and recommends repairing failed MAK-02."""
    monkeypatch.setenv("AI_PROVIDER", "demo")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    sim = _make_sim(tmp_path)
    sim.trigger_scenario_machine_failure("MAK-02")
    sim.step_one_hour()

    assistant = FactoryAIAssistant(load_env=False)
    rec = assistant.analyze(
        sim,
        "Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner.",
    )

    assert rec.is_live_ai is False
    assert "Demo Modu" in rec.mode_label
    assert "MAK-02" in rec.problem_identification
    assert rec.suggested_decision_code == "repair_machine"
    assert rec.priority == "Kritik"


def test_ai_context_reflects_stock_and_quality_risks(tmp_path: Path, monkeypatch) -> None:
    """Verify structured context contains live risks and Demo Mode routes stock/quality."""
    monkeypatch.setenv("AI_PROVIDER", "demo")
    sim = _make_sim(tmp_path)
    sim.trigger_scenario_material_shortage("MAT-01", target_stock=20.0)
    sim.trigger_scenario_high_defect_rate(0.20)

    context = build_factory_context(sim)
    assert context["quality_statistics"]["effective_defect_rate_pct"] == 20.0
    assert len(context["active_incidents"]) == 2

    assistant = FactoryAIAssistant(load_env=False)
    stock_rec = assistant.analyze(sim, "Hangi hammaddelerde stok riski var?")
    assert stock_rec.suggested_decision_code == "replenish_stock"

    quality_rec = assistant.analyze(sim, "Hata oranını nasıl azaltabiliriz?")
    assert quality_rec.suggested_decision_code == "increase_inspection"
