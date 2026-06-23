"""In-process client for the MCP tool surface.

The agents call tools through this client. It invokes the *exact same* functions
registered on the FastMCP server (and applies the same rate limiting), so local
runs and the standalone MCP server share one implementation. A future remote
transport can be slotted in behind this same interface.
"""
from __future__ import annotations

from .ratelimit import RateLimiter
from .server import _rate
from .tools import backtest_tool, data_tool, indicator_tool

_client_limiter = RateLimiter(rate_per_minute=_rate)


class ToolClient:
    """Synchronous client exposing the three MCP tools."""

    def get_historical_data(
        self, ticker: str, start_date: str | None = None, end_date: str | None = None
    ) -> dict:
        _client_limiter.check("get_historical_data")
        return data_tool.get_historical_data(ticker, start_date, end_date)

    def compute_indicators(self, ohlcv_data: dict, indicators: list[dict]) -> dict:
        _client_limiter.check("compute_indicators")
        return indicator_tool.compute_indicators(ohlcv_data, indicators)

    def run_backtest(
        self, rules: dict, ohlcv_data: dict, initial_cash: float = 10_000.0
    ) -> dict:
        _client_limiter.check("run_backtest")
        return backtest_tool.run_backtest(rules, ohlcv_data, initial_cash)


_default_client: ToolClient | None = None


def get_tool_client() -> ToolClient:
    global _default_client
    if _default_client is None:
        _default_client = ToolClient()
    return _default_client
