import pandas as pd

from equity_multi_analysis_page import (
    analyze_broker_flow,
    calculate_technical_indicators,
    build_fundamental_metrics,
)


def test_broker_flow_calculates_net_buy_and_sell():
    result = analyze_broker_flow(pd.DataFrame({
        "broker": ["AA", "BB", "AA"],
        "buy_value": [100, 50, 25],
        "sell_value": [40, 80, 10],
    }))
    assert result["status"] == "AVAILABLE"
    assert result["summary"]["total_buy"] == 175
    assert result["summary"]["total_sell"] == 130
    assert result["summary"]["net_value"] == 45
    assert result["interpretation"] == "Net buy"


def test_broker_flow_rejects_missing_columns():
    result = analyze_broker_flow(pd.DataFrame({"broker": ["AA"], "buy_value": [10]}))
    assert result["status"] == "INVALID_INPUT"


def test_broker_flow_does_not_infer_from_empty_file():
    result = analyze_broker_flow(pd.DataFrame(columns=["broker", "buy_value", "sell_value"]))
    assert result["status"] == "INSUFFICIENT_DATA"


def test_technical_indicators_calculate_rsi_and_moving_averages():
    index = pd.date_range("2025-01-01", periods=240, freq="B")
    close = pd.Series(range(100, 340), index=index, dtype=float)
    history = pd.DataFrame({
        "Open": close - 1,
        "High": close + 2,
        "Low": close - 2,
        "Close": close,
        "Volume": 1000.0,
    }, index=index)
    frame, result = calculate_technical_indicators(history)
    assert result["status"] == "AVAILABLE"
    assert result["sma20"] is not None
    assert result["sma200"] is not None
    assert result["trend"] == "BULLISH"
    assert "RSI14" in frame.columns


def test_fundamental_metrics_keep_missing_values_unavailable():
    rows = build_fundamental_metrics({"trailingPE": 12.5, "returnOnEquity": 0.15})
    values = {row["Metric"]: row["Value"] for row in rows}
    assert values["Trailing P/E"] == "12.50 x"
    assert values["Return on equity"] == "15.00%"
    assert values["Forward P/E"] == "Tidak tersedia"
