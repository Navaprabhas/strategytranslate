"""High-level entry point used by the CLI and API.

Thin wrapper around :class:`~strategytranslate.agents.orchestrator.Orchestrator`
that also sanitises inputs before they reach any agent.
"""
from __future__ import annotations

import re

from .agents.orchestrator import Orchestrator

_orchestrator = Orchestrator()

# Strip control characters; never eval/exec user-provided text.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_text(text: str) -> str:
    if text is None:
        return ""
    cleaned = _CONTROL_CHARS.sub("", str(text))
    return cleaned.strip()[:4000]


def sanitize_ticker(ticker: str) -> str:
    t = re.sub(r"[^A-Za-z0-9.\-]", "", str(ticker or "")).upper()
    return t[:12]


def run_pipeline(
    strategy_text: str,
    ticker: str,
    start_date: str | None = None,
    end_date: str | None = None,
    initial_cash: float = 10_000.0,
    chart_path: str | None = None,
) -> dict:
    """Run the full multi-agent backtest pipeline and return a structured dict."""
    return _orchestrator.run(
        strategy_text=sanitize_text(strategy_text),
        ticker=sanitize_ticker(ticker),
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        chart_path=chart_path,
    )
