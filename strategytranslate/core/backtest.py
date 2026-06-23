"""Rules-driven backtest engine.

A vectorised, long-only, all-in/all-out simulator that consumes the
:class:`StrategyRules` contract. We implement the engine directly on pandas/numpy
rather than driving backtrader from dynamically generated Strategy classes,
because the rule set is data-derived and a transparent engine is far more robust
and testable. (See README "Backtest engine" for the tradeoff discussion.)

Conventions:
* Signals are evaluated on each bar's close; the resulting position is applied
  on the *next* bar's open to avoid look-ahead bias.
* When both sides of a condition are ``MACD``, the left resolves to the MACD
  line and the right to its signal line (the natural MACD crossover).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import indicators as ind
from .schema import Condition, IndicatorKind, Operand, Operator, StrategyRules


@dataclass
class Trade:
    entry_date: str
    entry_price: float
    exit_date: str
    exit_price: float
    shares: float
    pnl: float
    return_pct: float

    def to_dict(self) -> dict:
        return {
            "entry_date": self.entry_date,
            "entry_price": round(self.entry_price, 4),
            "exit_date": self.exit_date,
            "exit_price": round(self.exit_price, 4),
            "shares": round(self.shares, 6),
            "pnl": round(self.pnl, 4),
            "return_pct": round(self.return_pct, 6),
        }


@dataclass
class BacktestResult:
    trades: list[Trade]
    equity_curve: pd.Series  # strategy equity indexed by date
    buy_hold_curve: pd.Series
    initial_cash: float
    position_series: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))

    def to_payload(self) -> dict:
        return {
            "initial_cash": self.initial_cash,
            "trades": [t.to_dict() for t in self.trades],
            "equity_curve": {
                "dates": [d.strftime("%Y-%m-%d") for d in self.equity_curve.index],
                "strategy": [round(float(v), 4) for v in self.equity_curve.values],
                "buy_hold": [round(float(v), 4) for v in self.buy_hold_curve.values],
            },
        }

    @classmethod
    def from_payload(cls, payload: dict) -> "BacktestResult":
        """Reconstruct a result from the JSON produced by :meth:`to_payload`.

        Lets downstream agents (Metrics, Report) operate purely on the MCP tool
        output without re-running the simulation.
        """
        ec = payload["equity_curve"]
        idx = pd.to_datetime(ec["dates"])
        strat = pd.Series(ec["strategy"], index=idx, name="strategy")
        bh = pd.Series(ec["buy_hold"], index=idx, name="buy_hold")
        trades = [
            Trade(
                entry_date=t["entry_date"],
                entry_price=float(t["entry_price"]),
                exit_date=t["exit_date"],
                exit_price=float(t["exit_price"]),
                shares=float(t["shares"]),
                pnl=float(t["pnl"]),
                return_pct=float(t["return_pct"]),
            )
            for t in payload.get("trades", [])
        ]
        return cls(
            trades=trades,
            equity_curve=strat,
            buy_hold_curve=bh,
            initial_cash=float(payload.get("initial_cash", 10_000.0)),
        )


# --- Operand / condition evaluation --------------------------------------

def _operand_series(op: Operand, frame: pd.DataFrame, is_right_macd_pair: bool) -> pd.Series:
    close = frame["close"]
    kind = op.kind
    if kind is None:
        if op.value is not None:
            return pd.Series(op.value, index=frame.index)
        return close
    if kind == IndicatorKind.PRICE:
        return close
    if kind == IndicatorKind.SMA:
        return ind.sma(close, op.period or 20)
    if kind == IndicatorKind.EMA:
        return ind.ema(close, op.period or 20)
    if kind == IndicatorKind.RSI:
        return ind.rsi(close, op.period or 14)
    if kind == IndicatorKind.MACD:
        frame_macd = ind.macd(close, op.fast or 12, op.slow or 26, op.signal or 9)
        return frame_macd["signal"] if is_right_macd_pair else frame_macd["macd"]
    if kind == IndicatorKind.VOLUME:
        vol = frame.get("volume")
        if vol is None:
            return pd.Series(0.0, index=frame.index)
        if op.period:
            return ind.average_volume(vol, op.period)
        return vol
    return close


def evaluate_condition(cond: Condition, frame: pd.DataFrame) -> pd.Series:
    """Return a boolean Series that is True where the condition holds."""
    macd_pair = (
        cond.left.kind == IndicatorKind.MACD and cond.right.kind == IndicatorKind.MACD
    )
    left = _operand_series(cond.left, frame, is_right_macd_pair=False)
    right = _operand_series(cond.right, frame, is_right_macd_pair=macd_pair)

    aligned = pd.concat([left, right], axis=1)
    aligned.columns = ["l", "r"]
    l, r = aligned["l"], aligned["r"]

    if cond.op == Operator.GREATER_THAN:
        sig = l > r
    elif cond.op == Operator.LESS_THAN:
        sig = l < r
    elif cond.op == Operator.CROSSES_ABOVE:
        prev = l.shift(1) <= r.shift(1)
        now = l > r
        sig = prev & now
    elif cond.op == Operator.CROSSES_BELOW:
        prev = l.shift(1) >= r.shift(1)
        now = l < r
        sig = prev & now
    else:  # pragma: no cover - schema constrains operators
        sig = pd.Series(False, index=frame.index)

    valid = l.notna() & r.notna()
    return (sig & valid).fillna(False)


def _combine(signals: list[pd.Series], logic: str, index: pd.Index) -> pd.Series:
    if not signals:
        return pd.Series(False, index=index)
    combined = signals[0].copy()
    for s in signals[1:]:
        combined = (combined & s) if logic == "all" else (combined | s)
    return combined.fillna(False)


# --- Engine ---------------------------------------------------------------

def run_backtest(
    rules: StrategyRules,
    frame: pd.DataFrame,
    initial_cash: float = 10_000.0,
) -> BacktestResult:
    """Simulate ``rules`` over OHLCV ``frame`` and return trades + equity curve."""
    if frame.empty:
        raise ValueError("Cannot backtest on empty OHLCV data.")

    frame = frame.sort_index()
    entry_sigs = [evaluate_condition(c, frame) for c in rules.entry_conditions]
    exit_sigs = [evaluate_condition(c, frame) for c in rules.exit_conditions]
    entry = _combine(entry_sigs, rules.entry_logic, frame.index)
    exit_ = _combine(exit_sigs, rules.exit_logic, frame.index)

    close = frame["close"]
    open_ = frame["open"] if "open" in frame.columns else close

    in_pos = False
    cash = initial_cash
    shares = 0.0
    entry_price = 0.0
    entry_date = None
    trades: list[Trade] = []
    equity = []

    dates = list(frame.index)
    for i, date in enumerate(dates):
        # Decide action based on the *previous* bar's signal (no look-ahead).
        # Execute at this bar's open price.
        exec_price = float(open_.iloc[i]) if i > 0 else float(close.iloc[i])

        if i > 0:
            prev_entry = bool(entry.iloc[i - 1])
            prev_exit = bool(exit_.iloc[i - 1])

            if not in_pos and prev_entry:
                shares = cash / exec_price if exec_price > 0 else 0.0
                entry_price = exec_price
                entry_date = date
                cash = 0.0
                in_pos = True
            elif in_pos and prev_exit:
                proceeds = shares * exec_price
                pnl = proceeds - (shares * entry_price)
                ret = (exec_price / entry_price - 1.0) if entry_price else 0.0
                trades.append(
                    Trade(
                        entry_date=entry_date.strftime("%Y-%m-%d"),
                        entry_price=entry_price,
                        exit_date=date.strftime("%Y-%m-%d"),
                        exit_price=exec_price,
                        shares=shares,
                        pnl=pnl,
                        return_pct=ret,
                    )
                )
                cash = proceeds
                shares = 0.0
                in_pos = False

        mark = cash + shares * float(close.iloc[i])
        equity.append(mark)

    # Close any open position at the final close for accounting completeness.
    if in_pos:
        last_price = float(close.iloc[-1])
        proceeds = shares * last_price
        pnl = proceeds - (shares * entry_price)
        ret = (last_price / entry_price - 1.0) if entry_price else 0.0
        trades.append(
            Trade(
                entry_date=entry_date.strftime("%Y-%m-%d"),
                entry_price=entry_price,
                exit_date=dates[-1].strftime("%Y-%m-%d"),
                exit_price=last_price,
                shares=shares,
                pnl=pnl,
                return_pct=ret,
            )
        )

    equity_curve = pd.Series(equity, index=frame.index, name="strategy")
    bh_shares = initial_cash / float(close.iloc[0]) if float(close.iloc[0]) else 0.0
    buy_hold_curve = (close * bh_shares).rename("buy_hold")

    return BacktestResult(
        trades=trades,
        equity_curve=equity_curve,
        buy_hold_curve=buy_hold_curve,
        initial_cash=initial_cash,
    )
