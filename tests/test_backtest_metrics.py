from strategytranslate.core import metrics as metrics_mod
from strategytranslate.core.backtest import BacktestResult, run_backtest
from strategytranslate.core.schema import (
    Condition,
    IndicatorKind,
    Operand,
    Operator,
    StrategyRules,
)


def _sma_crossover_rules() -> StrategyRules:
    return StrategyRules(
        entry_conditions=[
            Condition(
                left=Operand(kind=IndicatorKind.SMA, period=20),
                op=Operator.CROSSES_ABOVE,
                right=Operand(kind=IndicatorKind.SMA, period=50),
            )
        ],
        exit_conditions=[
            Condition(
                left=Operand(kind=IndicatorKind.SMA, period=20),
                op=Operator.CROSSES_BELOW,
                right=Operand(kind=IndicatorKind.SMA, period=50),
            )
        ],
    )


def test_backtest_generates_trades(trend_frame):
    result = run_backtest(_sma_crossover_rules(), trend_frame, initial_cash=10_000)
    # The synthetic up-then-down trend should trigger at least one round trip.
    assert len(result.trades) >= 1
    assert len(result.equity_curve) == len(trend_frame)
    # Equity stays positive.
    assert (result.equity_curve > 0).all()


def test_no_lookahead_first_bar_flat(trend_frame):
    result = run_backtest(_sma_crossover_rules(), trend_frame)
    # First equity point equals initial cash (no position taken on bar 0).
    assert abs(result.equity_curve.iloc[0] - result.initial_cash) < 1e-6


def test_metrics_keys_and_buy_hold(trend_frame):
    result = run_backtest(_sma_crossover_rules(), trend_frame)
    m = metrics_mod.compute_metrics(result)
    for key in (
        "total_return_pct", "sharpe_ratio", "max_drawdown_pct", "win_rate_pct",
        "num_trades", "avg_win_pct", "avg_loss_pct", "vs_buy_hold_pct", "buy_hold",
    ):
        assert key in m
    assert "total_return_pct" in m["buy_hold"]
    assert m["max_drawdown_pct"] <= 0


def test_result_payload_roundtrip(trend_frame):
    result = run_backtest(_sma_crossover_rules(), trend_frame)
    payload = result.to_payload()
    restored = BacktestResult.from_payload(payload)
    assert len(restored.trades) == len(result.trades)
    assert len(restored.equity_curve) == len(result.equity_curve)
    m1 = metrics_mod.compute_metrics(result)
    m2 = metrics_mod.compute_metrics(restored)
    assert abs(m1["total_return_pct"] - m2["total_return_pct"]) < 1e-6
