from strategytranslate.mcp_server.client import get_tool_client
from strategytranslate.mcp_server.tools import (
    backtest_tool,
    data_tool,
    indicator_tool,
)


def test_data_tool_returns_payload():
    payload = data_tool.get_historical_data("AAPL", "2022-01-01", "2023-01-01")
    assert payload["ticker"] == "AAPL"
    assert payload["source"] in ("yfinance", "synthetic")
    assert payload["rows"] == len(payload["dates"]) > 0
    for col in ("open", "high", "low", "close", "volume"):
        assert len(payload[col]) == payload["rows"]


def test_indicator_tool_over_payload():
    payload = data_tool.get_historical_data("MSFT", "2022-01-01", "2023-06-01")
    out = indicator_tool.compute_indicators(payload, [{"kind": "SMA", "period": 10}])
    assert "SMA_10" in out
    assert len(out["SMA_10"]) == payload["rows"]


def test_backtest_tool_end_to_end():
    payload = data_tool.get_historical_data("NVDA", "2021-01-01", "2023-01-01")
    rules = {
        "entry_conditions": [
            {"left": {"kind": "SMA", "period": 20}, "op": "crosses_above",
             "right": {"kind": "SMA", "period": 50}}
        ],
        "exit_conditions": [
            {"left": {"kind": "RSI", "period": 14}, "op": "greater_than",
             "right": {"value": 70}}
        ],
    }
    result = backtest_tool.run_backtest(rules, payload, initial_cash=5000)
    assert result["initial_cash"] == 5000
    assert "equity_curve" in result
    assert "trades" in result


def test_tool_client_matches_tools():
    client = get_tool_client()
    payload = client.get_historical_data("AAPL", "2022-01-01", "2022-06-01")
    assert payload["rows"] > 0
