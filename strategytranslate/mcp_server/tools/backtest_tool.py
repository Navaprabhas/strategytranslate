"""MCP tool: run_backtest."""
from __future__ import annotations

from ...core import data as _data
from ...core.backtest import run_backtest as _run_backtest
from ...core.schema import StrategyRules


def run_backtest(rules: dict, ohlcv_data: dict, initial_cash: float = 10_000.0) -> dict:
    """Run a backtest of structured strategy rules over OHLCV data.

    Args:
        rules: A ``StrategyRules`` dict with ``entry_conditions``,
            ``exit_conditions``, ``indicators_required`` and optional
            ``entry_logic``/``exit_logic`` ("all"|"any").
        ohlcv_data: Payload produced by ``get_historical_data``.
        initial_cash: Starting capital for the simulation.

    Returns:
        A dict with ``initial_cash``, a ``trades`` list (entry/exit dates,
        prices, shares, pnl, return_pct) and an ``equity_curve`` (dates plus
        ``strategy`` and ``buy_hold`` series).
    """
    parsed = StrategyRules.model_validate(rules)
    frame = _data.frame_from_payload(ohlcv_data)
    result = _run_backtest(parsed, frame, initial_cash=initial_cash)
    return result.to_payload()
