"""Equity-curve charting. Renders strategy vs. buy-and-hold to a PNG."""
from __future__ import annotations

import base64
import io
import os

import matplotlib

matplotlib.use("Agg")  # headless backend for servers/containers
import matplotlib.pyplot as plt  # noqa: E402

from .backtest import BacktestResult  # noqa: E402


def render_equity_curve(
    result: BacktestResult,
    ticker: str,
    out_path: str | None = None,
    title: str | None = None,
) -> dict:
    """Render the equity curve.

    Returns a dict with the PNG ``path`` (if ``out_path`` given) and a base64
    ``image_base64`` string suitable for embedding in JSON/HTML.
    """
    strat = result.equity_curve
    bh = result.buy_hold_curve

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(strat.index, strat.values, label="Strategy", linewidth=1.8, color="#1f77b4")
    ax.plot(
        bh.index,
        bh.values,
        label="Buy & Hold",
        linewidth=1.4,
        color="#888888",
        linestyle="--",
    )
    ax.set_title(title or f"Equity Curve - {ticker}")
    ax.set_xlabel("Date")
    ax.set_ylabel("Portfolio Value ($)")
    ax.legend(loc="best")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    result_payload: dict = {}
    if out_path:
        parent = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(parent, exist_ok=True)
        fig.savefig(out_path, dpi=110)
        result_payload["path"] = out_path

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110)
    plt.close(fig)
    buf.seek(0)
    result_payload["image_base64"] = base64.b64encode(buf.read()).decode("ascii")
    return result_payload
