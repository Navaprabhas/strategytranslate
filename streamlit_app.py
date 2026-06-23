"""Streamlit front end for StrategyTranslate.

A single-page app that wraps the multi-agent pipeline directly (no separate API
needed). Deployable as-is to Streamlit Community Cloud.

Run locally:
    streamlit run streamlit_app.py

The optional GOOGLE_API_KEY (Gemini) can be supplied via:
  * Streamlit secrets  (st.secrets["GOOGLE_API_KEY"])
  * the sidebar field
  * the GOOGLE_API_KEY environment variable
Without it, the app uses the deterministic rule-based agents.
"""
from __future__ import annotations

import base64
import datetime as dt
import os

import streamlit as st

from strategytranslate import DISCLAIMER, __version__

st.set_page_config(
    page_title="StrategyTranslate",
    page_icon="📈",
    layout="centered",
)


def _apply_api_key(key: str | None) -> None:
    """Set the Gemini key for this run and reset cached settings if it changed."""
    if not key:
        return
    if os.environ.get("GOOGLE_API_KEY") != key:
        os.environ["GOOGLE_API_KEY"] = key
        try:
            from strategytranslate.config import get_settings

            get_settings.cache_clear()  # type: ignore[attr-defined]
        except Exception:
            pass


# Pull a key from secrets if present (never hardcode).
_secret_key = ""
try:
    _secret_key = st.secrets.get("GOOGLE_API_KEY", "")  # type: ignore[attr-defined]
except Exception:
    _secret_key = ""
_apply_api_key(_secret_key or os.environ.get("GOOGLE_API_KEY"))


# --- Sidebar ---------------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    user_key = st.text_input(
        "Gemini API key (optional)",
        type="password",
        help="Enables LLM-backed agents. Leave blank to use the rule-based engine.",
    )
    if user_key:
        _apply_api_key(user_key)

    os.environ.setdefault("ALLOW_SYNTHETIC_DATA", "true")

    from strategytranslate.agents.llm import llm_available

    mode = "LLM (Gemini)" if llm_available() else "Deterministic (rule-based)"
    st.caption(f"Engine mode: **{mode}**")
    st.caption(f"Version {__version__}")
    st.markdown("---")
    st.caption(DISCLAIMER)


# --- Main form -------------------------------------------------------------
st.title("📈 StrategyTranslate")
st.write(
    "Describe a trading strategy in plain English. A pipeline of agents translates "
    "it, backtests it against historical data, and reports how it performed."
)

example = (
    "Buy when the 50-day moving average crosses above the 200-day moving average. "
    "Sell when RSI goes above 70."
)

with st.form("backtest_form"):
    strategy = st.text_area("Strategy", value=example, height=110)
    col1, col2, col3 = st.columns(3)
    with col1:
        ticker = st.text_input("Ticker", value="AAPL")
    with col2:
        start = st.date_input("Start date", value=dt.date(2022, 1, 1))
    with col3:
        end = st.date_input("End date", value=dt.date(2024, 1, 1))
    cash = st.number_input("Initial capital ($)", min_value=100.0, value=10_000.0, step=1000.0)
    submitted = st.form_submit_button("Run backtest", width="stretch")


def _render(result: dict) -> None:
    if not result.get("ok"):
        if result.get("needs_clarification"):
            st.warning(f"Clarification needed: {result.get('error')}")
        else:
            st.error(f"Request blocked ({result.get('failed_stage')}): {result.get('error')}")
        st.caption(result.get("disclaimer", DISCLAIMER))
        return

    req = result["request"]
    st.success(
        f"**{req['ticker']}** · {req['start_date']} → {req['end_date']} · "
        f"engine: {result['engine']} · data: {result['data_source']}"
    )

    m = result["metrics"]
    bh = m.get("buy_hold", {})

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total return", f"{m['total_return_pct']:.2f}%",
              delta=f"{m.get('vs_buy_hold_pct', 0):.2f}% vs B&H")
    c2.metric("Sharpe", f"{m['sharpe_ratio']:.2f}")
    c3.metric("Max drawdown", f"{m['max_drawdown_pct']:.2f}%")
    c4.metric("Trades", f"{m['num_trades']}")

    # Equity-curve chart from the Report agent's PNG.
    img_b64 = result.get("chart", {}).get("image_base64")
    if img_b64:
        st.image(base64.b64decode(img_b64), width="stretch")

    st.subheader("Summary")
    st.write(result["summary"])

    st.subheader("Performance vs. buy-and-hold")
    st.table(
        {
            "Metric": ["Total return %", "Sharpe", "Max drawdown %", "Final equity $"],
            "Strategy": [
                m["total_return_pct"], m["sharpe_ratio"],
                m["max_drawdown_pct"], m["final_equity"],
            ],
            "Buy & Hold": [
                bh.get("total_return_pct", 0), bh.get("sharpe_ratio", 0),
                bh.get("max_drawdown_pct", 0), bh.get("final_equity", 0),
            ],
        }
    )

    trades = result.get("trade_log", [])
    if trades:
        st.subheader(f"Trade log ({len(trades)})")
        st.dataframe(trades, width="stretch")
    else:
        st.info("No completed trades in this period.")

    with st.expander("Structured strategy rules (Translator output)"):
        st.json(result["strategy_rules"])
    with st.expander("Agent pipeline"):
        st.json(result["pipeline"])

    st.caption(result["disclaimer"])


if submitted:
    from strategytranslate.pipeline import run_pipeline

    with st.spinner("Running the multi-agent pipeline..."):
        try:
            result = run_pipeline(
                strategy_text=strategy,
                ticker=ticker,
                start_date=str(start),
                end_date=str(end),
                initial_cash=float(cash),
            )
        except Exception as exc:  # surface unexpected errors gracefully
            st.error(f"Unexpected error: {exc}")
            result = None
    if result is not None:
        _render(result)
