"""Performance metrics computed from a backtest result.

Includes total return, annualised Sharpe ratio, max drawdown, win rate, trade
statistics, and a buy-and-hold baseline comparison.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import BacktestResult

TRADING_DAYS = 252


def _series_return_pct(curve: pd.Series) -> float:
    if len(curve) < 2 or curve.iloc[0] == 0:
        return 0.0
    return float(curve.iloc[-1] / curve.iloc[0] - 1.0)


def _sharpe(curve: pd.Series, risk_free: float = 0.0) -> float:
    rets = curve.pct_change().dropna()
    if rets.empty or rets.std(ddof=0) == 0:
        return 0.0
    excess = rets - (risk_free / TRADING_DAYS)
    return float(np.sqrt(TRADING_DAYS) * excess.mean() / rets.std(ddof=0))


def _max_drawdown(curve: pd.Series) -> float:
    if curve.empty:
        return 0.0
    running_max = curve.cummax()
    drawdown = curve / running_max - 1.0
    return float(drawdown.min())


def _cagr(curve: pd.Series) -> float:
    if len(curve) < 2 or curve.iloc[0] <= 0:
        return 0.0
    years = max((curve.index[-1] - curve.index[0]).days / 365.25, 1e-9)
    return float((curve.iloc[-1] / curve.iloc[0]) ** (1 / years) - 1.0)


def compute_metrics(result: BacktestResult) -> dict:
    strat = result.equity_curve
    bh = result.buy_hold_curve

    trades = result.trades
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl < 0]
    n = len(trades)

    avg_win = float(np.mean([t.return_pct for t in wins])) if wins else 0.0
    avg_loss = float(np.mean([t.return_pct for t in losses])) if losses else 0.0
    total_pnl = float(sum(t.pnl for t in trades))

    metrics = {
        "total_return_pct": round(_series_return_pct(strat) * 100, 4),
        "cagr_pct": round(_cagr(strat) * 100, 4),
        "sharpe_ratio": round(_sharpe(strat), 4),
        "max_drawdown_pct": round(_max_drawdown(strat) * 100, 4),
        "win_rate_pct": round((len(wins) / n * 100) if n else 0.0, 4),
        "num_trades": n,
        "num_wins": len(wins),
        "num_losses": len(losses),
        "avg_win_pct": round(avg_win * 100, 4),
        "avg_loss_pct": round(avg_loss * 100, 4),
        "total_pnl": round(total_pnl, 4),
        "final_equity": round(float(strat.iloc[-1]) if len(strat) else 0.0, 4),
        "buy_hold": {
            "total_return_pct": round(_series_return_pct(bh) * 100, 4),
            "sharpe_ratio": round(_sharpe(bh), 4),
            "max_drawdown_pct": round(_max_drawdown(bh) * 100, 4),
            "final_equity": round(float(bh.iloc[-1]) if len(bh) else 0.0, 4),
        },
    }
    metrics["vs_buy_hold_pct"] = round(
        metrics["total_return_pct"] - metrics["buy_hold"]["total_return_pct"], 4
    )
    metrics["beat_buy_hold"] = metrics["vs_buy_hold_pct"] > 0
    return metrics
