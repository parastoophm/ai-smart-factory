"""AI Assistant service integrating OpenAI, Anthropic Claude, and Demo Mode.

Credentials are read strictly from environment variables / local .env files.
Never hardcodes secrets; falls back to clearly labeled rule-based Demo Mode
when no API key is configured or offline.
"""

import json
import os
from typing import TYPE_CHECKING, Optional

from dotenv import load_dotenv

from app.ai.prompts import SYSTEM_PROMPT_TR, build_factory_context, build_user_prompt
from app.ai.recommendations import AIRecommendation, generate_demo_recommendation

if TYPE_CHECKING:
    from app.simulation.factory import FactorySimulator


def _get_config_value(key: str, default: str = "") -> str:
    """Read configuration from environment variables first, then Streamlit secrets."""
    env_val = os.getenv(key, "").strip()
    if env_val:
        return env_val
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


class FactoryAIAssistant:
    """Analyzes live factory state via OpenAI/Anthropic API or Demo Mode."""

    def __init__(self, load_env: bool = True) -> None:
        if load_env:
            load_dotenv()

    def get_active_provider_info(self) -> tuple[str, bool]:
        """Return (human-readable mode label, is_live_api_configured)."""
        provider = _get_config_value("AI_PROVIDER", "demo").lower()
        if provider == "openai" and _get_config_value("OPENAI_API_KEY"):
            model = _get_config_value("OPENAI_MODEL", "gpt-4o-mini")
            return f"Canlı OpenAI API ({model})", True
        if provider == "anthropic" and _get_config_value("ANTHROPIC_API_KEY"):
            model = _get_config_value("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
            return f"Canlı Anthropic Claude API ({model})", True
        return "Demo Modu (Kural Tabanlı — Gerçek AI API Değil)", False

    def analyze(
        self, simulator: "FactorySimulator", question: str
    ) -> AIRecommendation:
        """Analyze current simulation state and return a structured Turkish recommendation."""
        cleaned_question = question.strip() or (
            "Fabrikamızdaki mevcut üretim problemini analiz et ve en uygun çözümü öner."
        )
        context = build_factory_context(simulator)
        provider = _get_config_value("AI_PROVIDER", "demo").lower()

        if provider == "openai" and _get_config_value("OPENAI_API_KEY"):
            live_result = self._query_openai(context, cleaned_question)
            if live_result is not None:
                return live_result

        if provider == "anthropic" and _get_config_value("ANTHROPIC_API_KEY"):
            live_result = self._query_anthropic(context, cleaned_question)
            if live_result is not None:
                return live_result

        return generate_demo_recommendation(context, cleaned_question)

    def _query_openai(
        self, context: dict, question: str
    ) -> Optional[AIRecommendation]:
        """Call OpenAI Chat Completions API and parse structured JSON response."""
        api_key = _get_config_value("OPENAI_API_KEY")
        model = _get_config_value("OPENAI_MODEL", "gpt-4o-mini")
        try:
            from openai import OpenAI

            client = OpenAI(api_key=api_key)
            response = client.chat.completions.create(
                model=model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_TR},
                    {"role": "user", "content": build_user_prompt(context, question)},
                ],
                temperature=0.2,
            )
            raw_text = response.choices[0].message.content or "{}"
            return self._parse_json_recommendation(
                raw_text, mode_label=f"Canlı OpenAI API ({model})"
            )
        except Exception:
            return None

    def _query_anthropic(
        self, context: dict, question: str
    ) -> Optional[AIRecommendation]:
        """Call Anthropic Messages API and parse structured JSON response."""
        api_key = _get_config_value("ANTHROPIC_API_KEY")
        model = _get_config_value("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
        try:
            from anthropic import Anthropic

            client = Anthropic(api_key=api_key)
            response = client.messages.create(
                model=model,
                max_tokens=900,
                system=SYSTEM_PROMPT_TR,
                messages=[
                    {"role": "user", "content": build_user_prompt(context, question)}
                ],
                temperature=0.2,
            )
            raw_text = response.content[0].text if response.content else "{}"
            return self._parse_json_recommendation(
                raw_text, mode_label=f"Canlı Anthropic Claude API ({model})"
            )
        except Exception:
            return None

    @staticmethod
    def _parse_json_recommendation(
        raw_text: str, mode_label: str
    ) -> Optional[AIRecommendation]:
        """Extract JSON object from live LLM response safely."""
        start = raw_text.find("{")
        end = raw_text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        data = json.loads(raw_text[start : end + 1])
        return AIRecommendation(
            problem_identification=str(data.get("problem_identification", "")),
            explanation=str(data.get("explanation", "")),
            recommended_action=str(data.get("recommended_action", "")),
            expected_impact=str(data.get("expected_impact", "")),
            priority=str(data.get("priority", "Orta")),
            suggested_decision_code=str(data.get("suggested_decision_code", "none")),
            mode_label=mode_label,
            is_live_ai=True,
        )
