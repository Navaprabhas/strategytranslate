"""Shared pytest fixtures and environment setup.

Force synthetic data + no LLM so the suite is deterministic and offline.
"""
import os

os.environ.setdefault("ALLOW_SYNTHETIC_DATA", "true")
os.environ.setdefault("GOOGLE_API_KEY", "")

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def trend_frame() -> pd.DataFrame:
    """A deterministic down-then-up price series so a golden cross (SMA20 crossing
    above SMA50) occurs *after* the indicator warm-up window."""
    idx = pd.bdate_range("2021-01-01", periods=400)
    down = np.linspace(200, 120, 200)
    up = np.linspace(120, 230, 200)
    close = np.concatenate([down, up])
    frame = pd.DataFrame(
        {
            "open": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": np.full(len(close), 1_000_000.0),
        },
        index=idx,
    )
    frame.index.name = "date"
    return frame
