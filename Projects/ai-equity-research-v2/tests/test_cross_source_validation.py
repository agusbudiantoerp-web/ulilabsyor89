import pandas as pd
import pytest
from cross_source_validation import compare_close_series, normalize_alternate_ohlcv

def test_close_crosscheck_flags_source_disagreement():
    dates=pd.date_range("2026-01-01",periods=3)
    result=compare_close_series(pd.Series([100,100,100],index=dates),pd.Series([100,103,99],index=dates),tolerance_pct=1)
    assert result["matched_dates"]==3
    assert result["flagged_dates"]==1

def test_crosscheck_handles_no_overlap():
    a=pd.Series([100],index=pd.to_datetime(["2026-01-01"]))
    b=pd.Series([100],index=pd.to_datetime(["2026-02-01"]))
    assert compare_close_series(a,b)["available"] is False

def test_alternate_csv_requires_date_and_close():
    with pytest.raises(ValueError):
        normalize_alternate_ohlcv(b"ticker,volume\nBBCA,100\n")
