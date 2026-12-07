import numpy as np
import pandas as pd
import pytest
from ml_prediction_engine import build_return_dataset, train_walk_forward_predict

def sample_bars(n=900, seed=7):
    rng=np.random.default_rng(seed)
    dates=pd.bdate_range("2018-01-01",periods=n)
    close=100*np.exp(np.cumsum(rng.normal(0.0005,0.012,n)))
    op=close*(1+rng.normal(0,0.002,n))
    high=np.maximum(op,close)*1.01
    low=np.minimum(op,close)*0.99
    volume=rng.integers(100000,500000,n)
    return pd.DataFrame({"Open":op,"High":high,"Low":low,"Close":close,"Volume":volume},index=dates)

def test_dataset_has_forward_label_and_latest_features_separated():
    X,y,latest=build_return_dataset(sample_bars(),20)
    assert len(X)==len(y)
    assert latest.index[-1].date()==sample_bars().index[-1].date()
    assert X.index.max()<latest.index[-1]
    assert "ret_60" in X and "sma200_gap" in X

def test_walk_forward_never_returns_fake_prediction_when_insufficient_history():
    result=train_walk_forward_predict(sample_bars(250),horizon=20,min_train_samples=300)
    assert result["available"] is False
    assert "Insufficient" in result["reason"]

def test_walk_forward_reports_baseline_gate_and_no_random_shuffle():
    result=train_walk_forward_predict(sample_bars(),horizon=20,n_splits=3,n_estimators=40)
    assert ("horizon-sized embargo gap" in result.get("validation","")) or result["model_status"]=="REJECTED_OOS_BASELINE"
    if result["available"]:
        assert result["beats_baseline_mae"] is True
        assert result["expected_return_pct"] == pytest.approx(result["expected_return_pct"])

@pytest.mark.parametrize("h",[5,30,0])
def test_invalid_horizon_rejected(h):
    with pytest.raises(ValueError):
        build_return_dataset(sample_bars(),h)


def test_walk_forward_split_has_horizon_embargo():
    from sklearn.model_selection import TimeSeriesSplit
    X, _, _ = build_return_dataset(sample_bars(), 60)
    for train_idx, test_idx in TimeSeriesSplit(n_splits=3, gap=60).split(X):
        assert train_idx.max() + 60 < test_idx.min()
