import numpy as np
import pandas as pd

from strategytranslate.core import indicators as ind


def test_sma_matches_rolling_mean():
    s = pd.Series(range(1, 11), dtype=float)
    result = ind.sma(s, 3)
    assert np.isnan(result.iloc[0])
    assert result.iloc[2] == 2.0  # mean(1,2,3)
    assert result.iloc[-1] == 9.0  # mean(8,9,10)


def test_rsi_all_gains_is_100():
    s = pd.Series(np.arange(1, 50, dtype=float))
    r = ind.rsi(s, 14)
    assert r.dropna().iloc[-1] == 100.0


def test_rsi_bounded_0_100():
    rng = np.random.default_rng(0)
    s = pd.Series(100 + np.cumsum(rng.normal(0, 1, 200)))
    r = ind.rsi(s, 14).dropna()
    assert (r >= 0).all() and (r <= 100).all()


def test_macd_columns():
    s = pd.Series(100 + np.cumsum(np.random.default_rng(1).normal(0, 1, 100)))
    frame = ind.macd(s)
    assert list(frame.columns) == ["macd", "signal", "hist"]
    # hist == macd - signal where both defined
    valid = frame.dropna()
    assert np.allclose(valid["hist"], valid["macd"] - valid["signal"])


def test_compute_indicators_tool_shape(trend_frame):
    out = ind.compute_indicators(
        trend_frame,
        [{"kind": "SMA", "period": 50}, {"kind": "RSI", "period": 14},
         {"kind": "MACD", "fast": 12, "slow": 26, "signal": 9}],
    )
    assert "date" in out
    assert "SMA_50" in out
    assert "RSI_14" in out
    assert "MACD_12_26_9" in out
    assert len(out["SMA_50"]) == len(trend_frame)
