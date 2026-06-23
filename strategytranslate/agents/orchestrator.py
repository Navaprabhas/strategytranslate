"""Orchestrator Agent.

Receives the raw request (strategy text + ticker + date range) and routes it
sequentially through Guardrail -> Translator -> Backtest -> Metrics -> Report,
merging the outputs into one structured response and handling failures from any
stage gracefully.
"""
from __future__ import annotations

import datetime as dt

from .. import DISCLAIMER
from ..config import get_settings
from .backtest_agent import BacktestAgent
from .guardrail_agent import GuardrailAgent
from .metrics_agent import MetricsAgent
from .report_agent import ReportAgent
from .translator_agent import TranslatorAgent

NAME = "orchestrator"


def _default_range() -> tuple[str, str]:
    end = dt.date.today()
    start = end - dt.timedelta(days=get_settings().default_lookback_days)
    return start.isoformat(), end.isoformat()


class Orchestrator:
    """Deterministic sequential orchestrator used by the CLI and API."""

    name = NAME

    def __init__(self):
        self.guardrail = GuardrailAgent()
        self.translator = TranslatorAgent()
        self.backtester = BacktestAgent()
        self.metrics = MetricsAgent()
        self.reporter = ReportAgent()

    def run(
        self,
        strategy_text: str,
        ticker: str,
        start_date: str | None = None,
        end_date: str | None = None,
        initial_cash: float = 10_000.0,
        chart_path: str | None = None,
    ) -> dict:
        if not start_date or not end_date:
            d_start, d_end = _default_range()
            start_date = start_date or d_start
            end_date = end_date or d_end

        stages: list[dict] = []

        # 1) Guardrail (mandatory, runs first) -------------------------------
        guard = self.guardrail.check(strategy_text)
        stages.append({"agent": guard.agent, "ok": guard.ok})
        if not guard.ok:
            return self._error("guardrail", guard.error, stages)

        # 2) Translator ------------------------------------------------------
        translated = self.translator.translate(strategy_text)
        stages.append({"agent": translated.agent, "ok": translated.ok})
        if not translated.ok:
            # Translator failure usually means clarification is required.
            return self._error(
                "translator", translated.error, stages, needs_clarification=True
            )
        rules = translated.data["rules"]

        # 3) Backtest --------------------------------------------------------
        bt = self.backtester.run(rules, ticker, start_date, end_date, initial_cash)
        stages.append({"agent": bt.agent, "ok": bt.ok})
        if not bt.ok:
            return self._error("backtest", bt.error, stages)
        backtest_payload = bt.data["backtest"]

        # 4) Metrics ---------------------------------------------------------
        met = self.metrics.run(backtest_payload)
        stages.append({"agent": met.agent, "ok": met.ok})
        if not met.ok:
            return self._error("metrics", met.error, stages)
        metrics = met.data["metrics"]

        # 5) Report ----------------------------------------------------------
        rep = self.reporter.run(
            backtest_payload, metrics, ticker, rules=rules, chart_path=chart_path
        )
        stages.append({"agent": rep.agent, "ok": rep.ok})
        if not rep.ok:
            return self._error("report", rep.error, stages)

        return {
            "ok": True,
            "request": {
                "strategy_text": strategy_text,
                "ticker": ticker.upper(),
                "start_date": start_date,
                "end_date": end_date,
                "initial_cash": initial_cash,
            },
            "engine": translated.data.get("engine", "heuristic"),
            "data_source": bt.data["ohlcv_meta"].get("source"),
            "ohlcv_meta": bt.data["ohlcv_meta"],
            "strategy_rules": rules,
            "trade_log": bt.data["trade_log"],
            "metrics": metrics,
            "equity_curve": backtest_payload.get("equity_curve"),
            "chart": rep.data["chart"],
            "summary": rep.data["summary"],
            "pipeline": stages,
            "disclaimer": DISCLAIMER,
        }

    @staticmethod
    def _error(stage: str, message: str, stages: list, needs_clarification: bool = False) -> dict:
        return {
            "ok": False,
            "failed_stage": stage,
            "error": message,
            "needs_clarification": needs_clarification,
            "pipeline": stages,
            "disclaimer": DISCLAIMER,
        }


def build_root_agent():
    """Build the genuine ADK root agent (SequentialAgent of the sub-agents).

    This represents the multi-agent architecture for the ADK runtime (e.g.
    ``adk web``/``adk run``). The CLI/API use :class:`Orchestrator` for a
    deterministic, always-available execution path.
    """
    from google.adk.agents import SequentialAgent

    from . import (
        backtest_agent,
        guardrail_agent,
        metrics_agent,
        report_agent,
        translator_agent,
    )

    return SequentialAgent(
        name="strategytranslate_root",
        description=(
            "Routes a natural-language trading strategy through guardrail, "
            "translation, backtest, metrics and reporting agents."
        ),
        sub_agents=[
            guardrail_agent.build_adk_agent(),
            translator_agent.build_adk_agent(),
            backtest_agent.build_adk_agent(),
            metrics_agent.build_adk_agent(),
            report_agent.build_adk_agent(),
        ],
    )


# ADK convention: a module-level ``root_agent`` discovered by ``adk`` tooling.
# Built lazily so importing this module never requires the ADK SDK.
def __getattr__(name: str):  # pragma: no cover - exercised only under ADK runtime
    if name == "root_agent":
        return build_root_agent()
    raise AttributeError(name)
