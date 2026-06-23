"""MCP tool: compute_indicators."""
from __future__ import annotations

from ...core import data as _data
from ...core import indicators as _ind


def compute_indicators(ohlcv_data: dict, indicators: list[dict]) -> dict:
    """Compute technical indicators over OHLCV data.

    Args:
        ohlcv_data: Payload produced by ``get_historical_data``.
        indicators: List of specs, e.g.
            ``[{"kind": "SMA", "period": 50}, {"kind": "RSI", "period": 14},
               {"kind": "MACD", "fast": 12, "slow": 26, "signal": 9}]``.

    Returns:
        A dict mapping ``date`` plus one column per indicator series to lists of
        floats (``null`` during warm-up periods). Supports SMA, EMA, RSI, MACD
        and VOLUME averages.
    """
    frame = _data.frame_from_payload(ohlcv_data)
    return _ind.compute_indicators(frame, indicators)
