"""Translator Agent. Converts plain English into structured StrategyRules JSON.

Uses the LLM when available (validating its output against the strict
:class:`StrategyRules` schema) and always falls back to the deterministic
heuristic parser. If the strategy is too ambiguous it returns a
:class:`ClarificationNeeded` instead of guessing.
"""
from __future__ import annotations

import json

from ..core.schema import ClarificationNeeded, StrategyRules
from ..core.translate import translate as heuristic_translate
from . import llm
from .base import AgentResult

NAME = "translator_agent"

_SCHEMA_HINT = {
    "entry_conditions": [
        {
            "left": {"kind": "SMA|EMA|RSI|MACD|PRICE|VOLUME", "period": "int?",
                      "fast": "int?", "slow": "int?", "signal": "int?", "value": "float?"},
            "op": "crosses_above|crosses_below|greater_than|less_than",
            "right": {"kind": "...", "value": "float?"},
        }
    ],
    "exit_conditions": ["<same shape as entry_conditions>"],
    "indicators_required": [{"kind": "SMA", "period": 50}],
    "entry_logic": "all|any",
    "exit_logic": "all|any",
}

_SYSTEM = (
    "You translate a plain-English stock trading strategy into STRICT JSON for a "
    "backtest engine. Supported indicators: SMA, EMA, RSI, MACD, price crossovers, "
    "volume conditions. For a MACD signal-line crossover, set both sides' kind to "
    "MACD. For numeric thresholds (e.g. RSI 70) put the number in right.value. "
    "Output ONLY a JSON object matching this shape (no prose):\n"
    + json.dumps(_SCHEMA_HINT, indent=2)
    + "\nIf the strategy is too ambiguous to express, output instead: "
    '{"needs_clarification": true, "question": "...", "reason": "..."}'
)


class TranslatorAgent:
    name = NAME

    def translate(self, text: str) -> AgentResult:
        # 1) Try the LLM (validated against the schema).
        llm_rules = self._llm_translate(text)
        if isinstance(llm_rules, StrategyRules) and not llm_rules.is_empty():
            return AgentResult.success(
                NAME, rules=llm_rules.model_dump(mode="json"), engine="llm"
            )
        if isinstance(llm_rules, ClarificationNeeded):
            return AgentResult.failure(NAME, llm_rules.question)

        # 2) Deterministic heuristic fallback.
        result = heuristic_translate(text)
        if isinstance(result, ClarificationNeeded):
            return AgentResult.failure(NAME, result.question)
        return AgentResult.success(
            NAME, rules=result.model_dump(mode="json"), engine="heuristic"
        )

    def _llm_translate(self, text: str):
        if not llm.llm_available():
            return None
        data = llm.complete_json(f"Strategy:\n{text}", system=_SYSTEM)
        if not data:
            return None
        if data.get("needs_clarification"):
            return ClarificationNeeded(
                question=data.get("question", "Could you clarify the strategy?"),
                reason=data.get("reason", ""),
            )
        try:
            return StrategyRules.model_validate(data)
        except Exception:
            return None


def build_adk_agent():
    from google.adk.agents import LlmAgent

    from ..config import get_settings

    return LlmAgent(
        name=NAME,
        model=get_settings().adk_model,
        description="Translates plain-English strategies into structured JSON rules.",
        instruction=_SYSTEM,
        output_key="strategy_rules",
    )
