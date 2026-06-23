"""Report Agent. Builds the equity-curve chart and a plain-language summary."""
from __future__ import annotations

from .. import DISCLAIMER
from ..core.backtest import BacktestResult
from ..core.charting import render_equity_curve
from ..core.schema import StrategyRules
from . import llm
from .base import AgentResult

NAME = "report_agent"


class ReportAgent:
    name = NAME

    def run(
        self,
        backtest_payload: dict,
        metrics: dict,
        ticker: str,
        rules: dict | None = None,
        chart_path: str | None = None,
    ) -> AgentResult:
        try:
            result = BacktestResult.from_payload(backtest_payload)
            chart = render_equity_curve(result, ticker, out_path=chart_path)
        except Exception as exc:
            return AgentResult.failure(NAME, f"Chart generation failed: {exc}")

        summary = self._summary(ticker, metrics, rules)
        return AgentResult.success(
            NAME,
            chart=chart,
            summary=summary,
            disclaimer=DISCLAIMER,
        )

    # --- summary generation -------------------------------------------------

    def _summary(self, ticker: str, metrics: dict, rules: dict | None) -> str:
        llm_text = self._llm_summary(ticker, metrics, rules)
        if llm_text:
            return llm_text.strip()
        return self._deterministic_summary(ticker, metrics)

    def _llm_summary(self, ticker: str, metrics: dict, rules: dict | None) -> str | None:
        if not llm.llm_available():
            return None
        import json

        prompt = (
            f"Ticker: {ticker}\nMetrics: {json.dumps(metrics)}\n"
            f"Rules: {json.dumps(rules) if rules else 'n/a'}\n\n"
            "Write a neutral, 3-5 sentence plain-language summary of how this "
            "backtested strategy performed versus buy-and-hold and why (referencing "
            "the metrics). Do NOT give financial advice."
        )
        return llm.complete(prompt)

    def _deterministic_summary(self, ticker: str, metrics: dict) -> str:
        bh = metrics.get("buy_hold", {})
        verb = "outperformed" if metrics.get("beat_buy_hold") else "underperformed"
        n = metrics.get("num_trades", 0)
        parts = [
            f"Over the tested period, the strategy on {ticker} produced a total "
            f"return of {metrics.get('total_return_pct', 0):.2f}% across {n} "
            f"trade(s), {verb} a buy-and-hold baseline of "
            f"{bh.get('total_return_pct', 0):.2f}%.",
            f"Its risk-adjusted return (Sharpe) was "
            f"{metrics.get('sharpe_ratio', 0):.2f} with a maximum drawdown of "
            f"{metrics.get('max_drawdown_pct', 0):.2f}%.",
        ]
        if n:
            parts.append(
                f"The win rate was {metrics.get('win_rate_pct', 0):.1f}% "
                f"(avg win {metrics.get('avg_win_pct', 0):.2f}%, avg loss "
                f"{metrics.get('avg_loss_pct', 0):.2f}%)."
            )
        else:
            parts.append(
                "The strategy generated no completed trades over this period, so "
                "its signals may be too restrictive for the chosen window."
            )
        parts.append(DISCLAIMER)
        return " ".join(parts)


def build_adk_agent():
    from google.adk.agents import LlmAgent

    from ..config import get_settings

    return LlmAgent(
        name=NAME,
        model=get_settings().adk_model,
        description="Generates the equity-curve chart and a plain-language summary.",
        instruction=(
            "Summarise the backtest in 3-5 plain-language sentences comparing the "
            "strategy to buy-and-hold using the provided metrics. Never give "
            f"financial advice. Always end with the disclaimer: '{DISCLAIMER}'."
        ),
        output_key="report",
    )
