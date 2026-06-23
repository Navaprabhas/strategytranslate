"""MCP tool: get_historical_data."""
from __future__ import annotations

from ...core import data as _data


def get_historical_data(
    ticker: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """Fetch OHLCV data for a ticker and date range.

    Args:
        ticker: Equity symbol, e.g. "AAPL".
        start_date: ISO date (YYYY-MM-DD). Defaults to ~2 years ago.
        end_date: ISO date (YYYY-MM-DD). Defaults to today.

    Returns:
        A JSON-serialisable dict with ``ticker``, ``source`` ("yfinance" or
        "synthetic"), parallel arrays ``dates``/``open``/``high``/``low``/
        ``close``/``volume``, and a ``rows`` count.
    """
    result = _data.get_historical_data(ticker, start_date, end_date)
    payload = result.to_payload()
    payload["rows"] = len(result.frame)
    return payload
