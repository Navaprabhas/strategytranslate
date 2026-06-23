"""Tool implementations backing the MCP server.

Each tool is a thin, JSON-in/JSON-out wrapper around :mod:`strategytranslate.core`
so the same logic powers the MCP server, the agents and the tests.
"""
from .data_tool import get_historical_data
from .indicator_tool import compute_indicators
from .backtest_tool import run_backtest

__all__ = ["get_historical_data", "compute_indicators", "run_backtest"]
