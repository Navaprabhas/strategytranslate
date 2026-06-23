"""Backtest Agent.

Fetches OHLCV data and runs the simulation strictly through the MCP tool surface
(``get_historical_data`` then ``run_backtest``); it never touches data/backtest
code directly.
"""
from __future__ import annotations

from ..mcp_server.client import ToolClient, get_tool_client
from .base import AgentResult

NAME = "backtest_agent"


class BacktestAgent:
    name = NAME

    def __init__(self, tools: ToolClient | None = None):
        self.tools = tools or get_tool_client()

    def run(
        self,
        rules: dict,
        ticker: str,
        start_date: str | None,
        end_date: str | None,
        initial_cash: float = 10_000.0,
    ) -> AgentResult:
        try:
            ohlcv = self.tools.get_historical_data(ticker, start_date, end_date)
        except Exception as exc:  # invalid ticker, no data, etc.
            return AgentResult.failure(NAME, f"Data fetch failed: {exc}")

        if not ohlcv.get("dates"):
            return AgentResult.failure(NAME, f"No price data available for {ticker}.")

        try:
            backtest = self.tools.run_backtest(rules, ohlcv, initial_cash)
        except Exception as exc:
            return AgentResult.failure(NAME, f"Backtest failed: {exc}")

        return AgentResult.success(
            NAME,
            ohlcv_meta={
                "ticker": ohlcv.get("ticker"),
                "source": ohlcv.get("source"),
                "rows": ohlcv.get("rows", len(ohlcv.get("dates", []))),
                "start_date": ohlcv.get("start_date"),
                "end_date": ohlcv.get("end_date"),
            },
            backtest=backtest,
            trade_log=backtest.get("trades", []),
        )


def build_adk_agent():
    """ADK agent wired to the MCP tools for data + backtest execution."""
    from google.adk.agents import LlmAgent
    from google.adk.tools import FunctionTool

    from ..config import get_settings
    from ..mcp_server.tools import data_tool, backtest_tool

    return LlmAgent(
        name=NAME,
        model=get_settings().adk_model,
        description="Fetches market data and runs the backtest via MCP tools.",
        instruction=(
            "Given structured strategy rules plus a ticker and date range, call "
            "get_historical_data then run_backtest. Return the raw trade log and "
            "equity curve. Do not fabricate data."
        ),
        tools=[
            FunctionTool(data_tool.get_historical_data),
            FunctionTool(backtest_tool.run_backtest),
        ],
        output_key="backtest_result",
    )
