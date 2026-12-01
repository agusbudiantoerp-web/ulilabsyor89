import numpy as np
import pandas as pd

from technical_intelligence import add_indicators, confirmed_pivots, normalize_symbol


def sample_ohlcv(n=260):
    idx = pd.date_range("2025-01-01", periods=n, freq="B")
    close = pd.Series(np.linspace(100, 160, n) + np.sin(np.arange(n) / 5), index=idx)
    return pd.DataFrame({
        "Open": close - 0.5,
        "High": close + 1.0,
        "Low": close - 1.0,
        "Close": close,
        "Volume": 100_000,
    }, index=idx)


def test_market_symbol_normalization():
    assert normalize_symbol("bbca", "IDX") == "BBCA.JK"
    assert normalize_symbol("BBCA.JK", "IDX") == "BBCA.JK"
    assert normalize_symbol("aapl", "US") == "AAPL"


def test_indicators_are_added_without_changing_row_count():
    frame = sample_ohlcv()
    result = add_indicators(frame)
    assert len(result) == len(frame)
    assert {"RSI14", "MACD", "ATR14", "SMA50", "SMA200", "VWAP_CUM"}.issubset(result.columns)
    assert result["RSI14"].dropna().between(0, 100).all()


def test_pivot_is_not_visible_until_confirmation_bar():
    idx = pd.date_range("2025-01-01", periods=9, freq="B")
    frame = pd.DataFrame({
        "High": [1, 2, 3, 9, 4, 3, 2, 1, 1],
        "Low": [0, 0, 0, 1, 1, 1, 0, 0, 0],
        "Close": [1, 2, 3, 8, 4, 3, 2, 1, 1],
        "Open": [1, 2, 3, 8, 4, 3, 2, 1, 1],
        "Volume": [100] * 9,
    }, index=idx)
    result = confirmed_pivots(frame, left=2, right=2)
    assert pd.isna(result.iloc[3]["PIVOT_HIGH_CONFIRMED"])
    assert result.iloc[5]["PIVOT_HIGH_CONFIRMED"] == 9
