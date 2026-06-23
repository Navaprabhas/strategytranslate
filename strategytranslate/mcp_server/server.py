"""MCP server exposing market-data, indicator and backtest tools.

Run directly:  ``python -m strategytranslate.mcp_server.server``

Tools (all JSON-in/JSON-out, rate-limited):
* ``get_historical_data(ticker, start_date, end_date)``
* ``compute_indicators(ohlcv_data, indicators)``
* ``run_backtest(rules, ohlcv_data, initial_cash)``

The agents talk to these tools rather than calling data/backtest code directly,
keeping a single audited surface for all external/compute operations.
"""
from __future__ import annotations

from ..config import get_settings
from .ratelimit import RateLimiter, RateLimitExceeded
from .tools import backtest_tool, data_tool, indicator_tool

_settings = get_settings()
# Parse "N/minute" style limit from API config; default 60/min for tools.
try:
    _rate = float(_settings.api_rate_limit.split("/")[0])
except Exception:
    _rate = 60.0
_limiter = RateLimiter(rate_per_minute=_rate)


def _build_server():
    """Construct the FastMCP server and register tools. Imported lazily so the
    package works for tests/CLI even when the ``mcp`` SDK is not installed."""
    from mcp.server.fastmcp import FastMCP

    mcp = FastMCP("strategytranslate")

    @mcp.tool()
    def get_historical_data(
        ticker: str, start_date: str | None = None, end_date: str | None = None
    ) -> dict:
        """Fetch OHLCV data for a ticker/date range (yfinance, synthetic fallback)."""
        _limiter.check("get_historical_data")
        return data_tool.get_historical_data(ticker, start_date, end_date)

    @mcp.tool()
    def compute_indicators(ohlcv_data: dict, indicators: list[dict]) -> dict:
        """Compute SMA/EMA/RSI/MACD/VOLUME series over OHLCV data."""
        _limiter.check("compute_indicators")
        return indicator_tool.compute_indicators(ohlcv_data, indicators)

    @mcp.tool()
    def run_backtest(
        rules: dict, ohlcv_data: dict, initial_cash: float = 10_000.0
    ) -> dict:
        """Backtest structured strategy rules over OHLCV data; returns trade log + equity."""
        _limiter.check("run_backtest")
        return backtest_tool.run_backtest(rules, ohlcv_data, initial_cash)

    return mcp


def main() -> None:
    server = _build_server()
    transport = get_settings().mcp_transport or "stdio"
    server.run(transport=transport)


if __name__ == "__main__":
    main()
