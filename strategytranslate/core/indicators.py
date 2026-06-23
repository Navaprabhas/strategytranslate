"""Technical indicator calculations (SMA, EMA, RSI, MACD).

Pure pandas/numpy implementations so the project has no hard dependency on a
TA-Lib native build. Each function takes/returns pandas Series aligned to the
input index.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(series: pd.Series, period: int = 20) -> pd.Series:
    return series.rolling(window=period, min_periods=period).mean()


def ema(series: pd.Series, period: int = 20) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    # Wilder smoothing == EMA with alpha = 1/period
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    out = 100 - (100 / (1 + rs))
    # When avg_loss is 0 the asset only rose -> RSI 100.
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(~((avg_gain == 0) & (avg_loss == 0)), 50.0)
    return out


def macd(
    series: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    """Return a DataFrame with columns: macd, signal, hist."""
    ema_fast = series.ewm(span=fast, adjust=False, min_periods=fast).mean()
    ema_slow = series.ewm(span=slow, adjust=False, min_periods=slow).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    hist = macd_line - signal_line
    return pd.DataFrame(
        {"macd": macd_line, "signal": signal_line, "hist": hist}
    )


def average_volume(volume: pd.Series, period: int = 20) -> pd.Series:
    return volume.rolling(window=period, min_periods=period).mean()


# Mapping used by compute_indicators tool ---------------------------------

def compute_indicators(ohlcv: pd.DataFrame, indicators: list[dict]) -> dict[str, list]:
    """Compute a list of indicator specs against OHLCV data.

    ``indicators`` is a list of dicts like ``{"kind": "SMA", "period": 50}``.
    Returns a JSON-serialisable mapping of indicator-label -> list of values.
    """
    close = ohlcv["close"]
    volume = ohlcv.get("volume")
    out: dict[str, list] = {"date": [d.strftime("%Y-%m-%d") for d in ohlcv.index]}

    for spec in indicators:
        kind = str(spec.get("kind", "")).upper()
        if kind == "SMA":
            p = int(spec.get("period", 20))
            out[f"SMA_{p}"] = _to_list(sma(close, p))
        elif kind == "EMA":
            p = int(spec.get("period", 20))
            out[f"EMA_{p}"] = _to_list(ema(close, p))
        elif kind == "RSI":
            p = int(spec.get("period", 14))
            out[f"RSI_{p}"] = _to_list(rsi(close, p))
        elif kind == "MACD":
            f = int(spec.get("fast", 12))
            s = int(spec.get("slow", 26))
            sig = int(spec.get("signal", 9))
            frame = macd(close, f, s, sig)
            out[f"MACD_{f}_{s}_{sig}"] = _to_list(frame["macd"])
            out[f"MACDsignal_{f}_{s}_{sig}"] = _to_list(frame["signal"])
            out[f"MACDhist_{f}_{s}_{sig}"] = _to_list(frame["hist"])
        elif kind == "VOLUME" and volume is not None:
            p = int(spec.get("period", 20))
            out[f"VOLavg_{p}"] = _to_list(average_volume(volume, p))
    return out


def _to_list(series: pd.Series) -> list:
    return [None if pd.isna(v) else float(v) for v in series]
