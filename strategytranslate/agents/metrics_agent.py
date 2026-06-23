"""Metrics Agent. Computes performance metrics from the trade log / equity curve.

Reconstructs the backtest result from the MCP tool payload (no re-simulation) and
computes total return, Sharpe, max drawdown, win rate, trade stats, and a
buy-and-hold comparison.
"""
from __future__ import annotations

from ..core.backtest import BacktestResult
from ..core.metrics import compute_metrics
from .base import AgentResult

NAME = "metrics_agent"


class MetricsAgent:
    name = NAME

    def run(self, backtest_payload: dict) -> AgentResult:
        try:
            result = BacktestResult.from_payload(backtest_payload)
            metrics = compute_metrics(result)
        except Exception as exc:
            return AgentResult.failure(NAME, f"Metrics computation failed: {exc}")
        return AgentResult.success(NAME, metrics=metrics)


def build_adk_agent():
    from google.adk.agents import LlmAgent

    from ..config import get_settings

    return LlmAgent(
        name=NAME,
        model=get_settings().adk_model,
        description="Computes performance metrics and a buy-and-hold comparison.",
        instruction=(
            "From the trade log and equity curve, report total return %, Sharpe "
            "ratio, max drawdown, win rate, number of trades and average win/loss, "
            "and compare against a buy-and-hold baseline for the same period."
        ),
        output_key="metrics",
    )
