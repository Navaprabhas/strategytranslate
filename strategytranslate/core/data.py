"""Historical market data access.

Primary source is :mod:`yfinance`. When the network/yfinance is unavailable and
``ALLOW_SYNTHETIC_DATA`` is enabled, a deterministic synthetic OHLCV series is
generated so the full pipeline remains demonstrable offline (clearly flagged in
the payload via ``source="synthetic"``).
"""
from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import get_settings

_COLUMNS = ["open", "high", "low", "close", "volume"]


@dataclass
class OHLCVResult:
    ticker: str
    start_date: str
    end_date: str
    source: str  # "yfinance" | "synthetic"
    frame: pd.DataFrame

    def to_payload(self) -> dict:
        """JSON-serialisable representation used by MCP tools / API."""
        return {
            "ticker": self.ticker,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "source": self.source,
            "dates": [d.strftime("%Y-%m-%d") for d in self.frame.index],
            "open": _col(self.frame, "open"),
            "high": _col(self.frame, "high"),
            "low": _col(self.frame, "low"),
            "close": _col(self.frame, "close"),
            "volume": _col(self.frame, "volume"),
        }


def _col(frame: pd.DataFrame, name: str) -> list[float]:
    return [float(v) for v in frame[name].tolist()]


def frame_from_payload(payload: dict) -> pd.DataFrame:
    """Reconstruct an OHLCV DataFrame from a JSON payload (inverse of to_payload)."""
    idx = pd.to_datetime(payload["dates"])
    data = {c: payload[c] for c in _COLUMNS if c in payload}
    frame = pd.DataFrame(data, index=idx)
    frame.index.name = "date"
    return frame


def _default_range() -> tuple[str, str]:
    end = dt.date.today()
    start = end - dt.timedelta(days=get_settings().default_lookback_days)
    return start.isoformat(), end.isoformat()


def get_historical_data(
    ticker: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> OHLCVResult:
    """Fetch OHLCV data for ``ticker`` between the given dates.

    Dates default to the configured lookback window (last 2 years by default).
    """
    ticker = (ticker or "").strip().upper()
    if not ticker or not ticker.replace(".", "").replace("-", "").isalnum():
        raise ValueError(f"Invalid ticker symbol: {ticker!r}")

    if not start_date or not end_date:
        d_start, d_end = _default_range()
        start_date = start_date or d_start
        end_date = end_date or d_end

    frame = _try_yfinance(ticker, start_date, end_date)
    if frame is not None and not frame.empty:
        return OHLCVResult(ticker, start_date, end_date, "yfinance", frame)

    if get_settings().allow_synthetic_data:
        frame = _synthetic(ticker, start_date, end_date)
        return OHLCVResult(ticker, start_date, end_date, "synthetic", frame)

    raise RuntimeError(
        f"No data returned for {ticker} ({start_date}..{end_date}) and synthetic "
        "fallback is disabled."
    )


def _try_yfinance(ticker: str, start: str, end: str) -> pd.DataFrame | None:
    try:
        import yfinance as yf  # local import keeps offline test runs fast
    except Exception:
        return None
    try:
        raw = yf.download(
            ticker,
            start=start,
            end=end,
            progress=False,
            auto_adjust=True,
            threads=False,
        )
    except Exception:
        return None
    if raw is None or raw.empty:
        return None
    # yfinance may return a MultiIndex column frame for single tickers.
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw = raw.rename(columns=str.lower)
    cols = {c: c for c in _COLUMNS if c in raw.columns}
    if "close" not in cols:
        return None
    frame = raw[list(cols)].copy()
    for c in _COLUMNS:
        if c not in frame.columns:
            frame[c] = frame["close"] if c != "volume" else 0.0
    frame = frame[_COLUMNS].dropna(subset=["close"])
    frame.index = pd.to_datetime(frame.index)
    frame.index.name = "date"
    return frame


def _synthetic(ticker: str, start: str, end: str) -> pd.DataFrame:
    """Deterministic geometric-Brownian-motion-like series seeded by ticker."""
    idx = pd.bdate_range(start=start, end=end)
    n = len(idx)
    if n == 0:
        idx = pd.bdate_range(end=end, periods=252)
        n = len(idx)

    seed = int(hashlib.sha256(ticker.encode()).hexdigest(), 16) % (2**32)
    rng = np.random.default_rng(seed)

    mu, sigma = 0.0004, 0.015  # daily drift / vol
    returns = rng.normal(mu, sigma, n)
    price = 100.0 * np.exp(np.cumsum(returns))

    close = pd.Series(price, index=idx)
    daily_range = np.abs(rng.normal(0, sigma, n)) * close.values
    high = close.values + daily_range
    low = close.values - daily_range
    open_ = close.shift(1).fillna(close.iloc[0]).values
    volume = rng.integers(1_000_000, 5_000_000, n).astype(float)

    frame = pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum.reduce([high, open_, close.values]),
            "low": np.minimum.reduce([low, open_, close.values]),
            "close": close.values,
            "volume": volume,
        },
        index=idx,
    )
    frame.index.name = "date"
    return frame
