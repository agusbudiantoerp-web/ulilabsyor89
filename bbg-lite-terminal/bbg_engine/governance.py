"""Data freshness, provenance and cross-provider reconciliation utilities."""
from __future__ import annotations
import pandas as pd

FRESHNESS_DAYS = {"intraday": 1, "daily": 3, "weekly": 10, "monthly": 45, "quarterly": 120, "annual": 500}

def assess_freshness(frame: pd.DataFrame, as_of=None) -> pd.DataFrame:
    cols = ["indicator", "period", "provider", "source_url", "unit", "observed_at", "frequency", "classification", "value"]
    if frame is None or frame.empty:
        return pd.DataFrame(columns=cols + ["age_days", "limit_days", "status"])
    x = frame.copy()
    for col in cols:
        if col not in x: x[col] = None
    now = pd.Timestamp(as_of or pd.Timestamp.now(tz="UTC"))
    observed = pd.to_datetime(x["observed_at"], errors="coerce", utc=True)
    x["age_days"] = (now - observed).dt.total_seconds() / 86400
    x["limit_days"] = x["frequency"].astype(str).str.lower().map(FRESHNESS_DAYS).fillna(45)
    x["status"] = "CURRENT"
    x.loc[observed.isna(), "status"] = "DATE MISSING"
    x.loc[x["age_days"] > x["limit_days"], "status"] = "STALE"
    x.loc[x["age_days"] < -1, "status"] = "FUTURE DATE"
    return x[cols + ["age_days", "limit_days", "status"]]

def reconcile(frame: pd.DataFrame, tolerance_pct: float = 2.0) -> pd.DataFrame:
    required = {"indicator", "period", "provider", "value"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        return pd.DataFrame(columns=["indicator", "period", "providers", "min_value", "max_value", "difference_pct", "status"])
    x = frame.copy()
    x["value"] = pd.to_numeric(x["value"], errors="coerce")
    rows = []
    for (indicator, period), g in x.dropna(subset=["value"]).groupby(["indicator", "period"]):
        if g["provider"].nunique() < 2:
            continue
        lo, hi = float(g["value"].min()), float(g["value"].max())
        base = max(abs(lo), abs(hi), 1e-12)
        diff = abs(hi - lo) / base * 100
        rows.append({"indicator": indicator, "period": str(period), "providers": ", ".join(sorted(g["provider"].astype(str).unique())),
                     "min_value": lo, "max_value": hi, "difference_pct": diff,
                     "status": "MATCH" if diff <= float(tolerance_pct) else "REVIEW"})
    return pd.DataFrame(rows, columns=["indicator", "period", "providers", "min_value", "max_value", "difference_pct", "status"])

def classify_observation(value_type: str) -> str:
    value = str(value_type).strip().lower()
    mapping = {"actual": "ACTUAL", "estimate": "ESTIMATE", "forecast": "FORECAST", "model": "MODEL OUTPUT", "proxy": "PROXY", "manual": "MANUAL INPUT"}
    return mapping.get(value, "UNCLASSIFIED")
