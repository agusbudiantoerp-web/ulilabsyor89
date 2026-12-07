"""Leakage-aware Random Forest return prediction with chronological OOS validation."""
from __future__ import annotations
import math
from typing import Any
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import TimeSeriesSplit

REQUIRED = ("Open", "High", "Low", "Close", "Volume")
FEATURES = (
    "ret_1", "ret_5", "ret_20", "ret_60", "volatility_20", "volatility_60",
    "sma20_gap", "sma50_gap", "sma200_gap", "rsi14", "volume_ratio20",
    "range_pct", "atr_pct",
)

def _clean_bars(bars: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(bars, pd.DataFrame) or bars.empty:
        raise ValueError("OHLCV history is empty.")
    missing = [c for c in REQUIRED if c not in bars.columns]
    if missing:
        raise ValueError("Missing OHLCV columns: " + ", ".join(missing))
    frame = bars.loc[:, REQUIRED].copy()
    frame.index = pd.to_datetime(frame.index, errors="coerce", utc=True)
    if frame.index.isna().any():
        raise ValueError("OHLCV index contains invalid timestamps.")
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    for col in REQUIRED:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    if frame.empty or (frame[["Open","High","Low","Close"]] <= 0).any().any() or (frame.Volume < 0).any():
        raise ValueError("OHLCV values are invalid or non-positive.")
    if (frame.High < frame[["Open","Close","Low"]].max(axis=1)).any() or (frame.Low > frame[["Open","Close","High"]].min(axis=1)).any():
        raise ValueError("OHLCV high/low relationships are invalid.")
    return frame

def build_return_dataset(bars: pd.DataFrame, horizon: int = 20) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """Create point-in-time price/volume features and forward simple-return labels."""
    if isinstance(horizon, bool) or int(horizon) not in (20, 60, 120):
        raise ValueError("horizon must be 20, 60, or 120 trading sessions.")
    frame = _clean_bars(bars)
    close, volume = frame.Close, frame.Volume
    returns = close.pct_change()
    delta = close.diff()
    gain, loss = delta.clip(lower=0), -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    true_range = pd.concat([
        frame.High-frame.Low, (frame.High-close.shift()).abs(),
        (frame.Low-close.shift()).abs()
    ], axis=1).max(axis=1)
    features = pd.DataFrame(index=frame.index)
    features["ret_1"] = close.pct_change(1)
    features["ret_5"] = close.pct_change(5)
    features["ret_20"] = close.pct_change(20)
    features["ret_60"] = close.pct_change(60)
    features["volatility_20"] = returns.rolling(20).std() * math.sqrt(252)
    features["volatility_60"] = returns.rolling(60).std() * math.sqrt(252)
    for window in (20, 50, 200):
        features[f"sma{window}_gap"] = close / close.rolling(window).mean() - 1
    features["rsi14"] = rsi
    features["volume_ratio20"] = volume / volume.rolling(20).mean().replace(0, np.nan)
    features["range_pct"] = (frame.High-frame.Low) / close
    features["atr_pct"] = true_range.rolling(14).mean() / close
    labels = close.shift(-int(horizon)) / close - 1
    valid_x = features.replace([np.inf,-np.inf], np.nan).dropna()
    valid_y = labels.reindex(valid_x.index)
    labeled = valid_y.notna()
    return valid_x.loc[labeled, list(FEATURES)], valid_y.loc[labeled].astype(float), valid_x.iloc[[-1]][list(FEATURES)]

def _metrics(actual, predicted) -> dict[str, float]:
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(math.sqrt(mean_squared_error(actual, predicted))),
        "directional_accuracy_pct": float(np.mean(np.sign(actual) == np.sign(predicted)) * 100),
        "mean_actual_return_pct": float(np.mean(actual) * 100),
        "mean_predicted_return_pct": float(np.mean(predicted) * 100),
    }

def train_walk_forward_predict(
    bars: pd.DataFrame, *, horizon: int = 20, min_train_samples: int = 200,
    n_splits: int = 5, n_estimators: int = 300, random_state: int = 42,
) -> dict[str, Any]:
    """Evaluate expanding chronological folds, compare to fold-mean baseline, then fit latest model."""
    X, y, latest = build_return_dataset(bars, horizon)
    if len(X) < max(int(min_train_samples), 80):
        return {"available": False, "reason": f"Insufficient labelled history: {len(X)} samples; minimum {max(int(min_train_samples),80)}.", "sample_count": int(len(X)), "horizon_sessions": int(horizon)}
    if isinstance(n_splits, bool) or int(n_splits) < 3 or int(n_splits) > 10:
        raise ValueError("n_splits must be between 3 and 10.")
    splitter = TimeSeriesSplit(n_splits=int(n_splits), gap=int(horizon))
    oos_actual, oos_pred, baseline_pred, folds = [], [], [], []
    for fold_no, (train_idx, test_idx) in enumerate(splitter.split(X), start=1):
        if len(train_idx) < 60:
            continue
        x_train, x_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        model = RandomForestRegressor(
            n_estimators=int(n_estimators), max_features=0.8, min_samples_leaf=3,
            random_state=int(random_state), n_jobs=-1,
        )
        model.fit(x_train, y_train)
        pred = model.predict(x_test)
        base = np.full(len(y_test), float(y_train.mean()))
        oos_actual.extend(y_test.tolist()); oos_pred.extend(pred.tolist()); baseline_pred.extend(base.tolist())
        folds.append({"fold": fold_no, "train_samples": len(train_idx), "test_samples": len(test_idx), **_metrics(y_test, pred)})
    if len(folds) < 3 or not oos_actual:
        return {"available": False, "reason": "Not enough valid chronological folds for out-of-sample validation.", "sample_count": int(len(X)), "horizon_sessions": int(horizon)}
    model_metrics = _metrics(oos_actual, oos_pred)
    baseline_metrics = _metrics(oos_actual, baseline_pred)
    beats_baseline = model_metrics["mae"] < baseline_metrics["mae"]
    # A model is publishable only if it improves on a training-mean baseline.
    if not beats_baseline:
        return {
            "available": False, "reason": "Random Forest failed the out-of-sample MAE baseline gate; prediction suppressed.",
            "sample_count": int(len(X)), "horizon_sessions": int(horizon),
            "model_metrics": model_metrics, "baseline_metrics": baseline_metrics,
            "folds": folds, "model_status": "REJECTED_OOS_BASELINE",
        }
    final_model = RandomForestRegressor(
        n_estimators=int(n_estimators), max_features=0.8, min_samples_leaf=3,
        random_state=int(random_state), n_jobs=-1,
    )
    final_model.fit(X, y)
    prediction = float(final_model.predict(latest)[0])
    importance = sorted(
        [{"feature": name, "importance": float(value)} for name, value in zip(FEATURES, final_model.feature_importances_)],
        key=lambda row: row["importance"], reverse=True,
    )
    return {
        "available": True, "model": "RandomForestRegressor", "model_status": "PASSED_OOS_BASELINE",
        "horizon_sessions": int(horizon), "sample_count": int(len(X)),
        "prediction_as_of": str(latest.index[-1].date()),
        "expected_return_pct": prediction * 100,
        "model_metrics": model_metrics, "baseline_metrics": baseline_metrics,
        "beats_baseline_mae": True, "folds": folds, "feature_importance": importance,
        "validation": "Expanding-window TimeSeriesSplit with a horizon-sized embargo gap; no random shuffling; features use only current/past OHLCV.",
        "warning": "Out-of-sample historical model estimate, not a guaranteed return or a valuation-derived Target Price. Refit and validate regularly; market regimes can change.",
    }
