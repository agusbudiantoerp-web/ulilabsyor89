"""Transparent investment and portfolio analytics; calculations require explicit user inputs."""
from __future__ import annotations
import numpy as np
import pandas as pd

def dcf_sensitivity(fcf0: float, shares: float, net_debt: float = 0.0, years: int = 5,
                    discount_rates=None, growth_rates=None, terminal_growth: float = 0.025) -> pd.DataFrame:
    discount_rates = list(discount_rates or [0.08, 0.09, 0.10, 0.11, 0.12])
    growth_rates = list(growth_rates or [0.02, 0.04, 0.06, 0.08, 0.10])
    if shares <= 0 or years < 1: raise ValueError("Shares must be positive and forecast years >= 1.")
    rows = []
    for g in growth_rates:
        row = {"FCF growth": g}
        for r in discount_rates:
            if r <= terminal_growth: row[f"WACC {r:.1%}"] = np.nan; continue
            flows = [fcf0 * (1 + g) ** y for y in range(1, years + 1)]
            pv = sum(cf / (1 + r) ** y for y, cf in enumerate(flows, 1))
            tv = flows[-1] * (1 + terminal_growth) / (r - terminal_growth)
            ev = pv + tv / (1 + r) ** years
            row[f"WACC {r:.1%}"] = (ev - net_debt) / shares
        rows.append(row)
    return pd.DataFrame(rows).set_index("FCF growth")

def scenario_valuation(revenue: float, growth: float, ebitda_margin: float, ev_ebitda: float,
                       shares: float, net_debt: float = 0.0) -> dict:
    if shares <= 0: raise ValueError("Shares must be positive.")
    projected_revenue = revenue * (1 + growth)
    ebitda = projected_revenue * ebitda_margin
    ev = ebitda * ev_ebitda
    equity = ev - net_debt
    return {"revenue": projected_revenue, "ebitda": ebitda, "enterprise_value": ev,
            "equity_value": equity, "value_per_share": equity / shares}

def forecast_accuracy(frame: pd.DataFrame) -> dict:
    required = {"actual", "forecast"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("Input must contain numeric actual and forecast columns.")
    x = frame.copy()
    x["actual"] = pd.to_numeric(x["actual"], errors="coerce")
    x["forecast"] = pd.to_numeric(x["forecast"], errors="coerce")
    x = x.dropna(subset=["actual", "forecast"])
    if x.empty: raise ValueError("No valid numeric actual/forecast pairs.")
    err = x["forecast"] - x["actual"]
    nonzero = x["actual"].abs() > 1e-12
    return {"observations": int(len(x)), "MAE": float(err.abs().mean()), "RMSE": float(np.sqrt((err ** 2).mean())),
            "Bias": float(err.mean()), "MAPE_pct": float((err[nonzero].abs() / x.loc[nonzero, "actual"].abs()).mean() * 100) if nonzero.any() else np.nan}

def compare_models(frame: pd.DataFrame) -> pd.DataFrame:
    if not {"actual", "model", "forecast"}.issubset(frame.columns):
        raise ValueError("Input must contain actual, model, forecast columns.")
    rows = []
    for name, g in frame.groupby("model"):
        m = forecast_accuracy(g[["actual", "forecast"]])
        rows.append({"model": name, **m})
    return pd.DataFrame(rows).sort_values("RMSE")

def portfolio_exposure(positions: pd.DataFrame):
    required = {"ticker", "market_value"}
    if positions is None or positions.empty or not required.issubset(positions.columns):
        raise ValueError("Positions need ticker and market_value columns.")
    x = positions.copy()
    x["market_value"] = pd.to_numeric(x["market_value"], errors="coerce").fillna(0)
    total = x["market_value"].sum()
    if total == 0: raise ValueError("Portfolio market value cannot be zero.")
    x["weight_pct"] = x["market_value"] / total * 100
    hhi = float(((x["weight_pct"] / 100) ** 2).sum())
    if "sector" not in x: x["sector"] = "Unclassified"
    x["sector"] = x["sector"].fillna("Unclassified")
    sector = x.groupby("sector", as_index=False)["market_value"].sum()
    sector["weight_pct"] = sector["market_value"] / total * 100
    return x.sort_values("weight_pct", ascending=False), sector.sort_values("weight_pct", ascending=False), hhi

def drawdown_stats(returns: pd.DataFrame) -> tuple[pd.Series, dict]:
    if returns is None or returns.empty: raise ValueError("Historical returns matrix is empty.")
    r = returns.apply(pd.to_numeric, errors="coerce").fillna(0)
    weights = pd.Series(1 / max(len(r.columns), 1), index=r.columns)
    portfolio = (r * weights).sum(axis=1)
    wealth = (1 + portfolio).cumprod()
    dd = wealth / wealth.cummax() - 1
    return dd, {"max_drawdown_pct": float(dd.min() * 100), "periods": int(len(dd)), "portfolio_return_pct": float((wealth.iloc[-1] - 1) * 100)}

def stress_test(positions: pd.DataFrame, shocks: dict) -> pd.DataFrame:
    x = positions.copy()
    x["market_value"] = pd.to_numeric(x["market_value"], errors="coerce").fillna(0)
    if "sector" not in x: x["sector"] = "Unclassified"
    x["shock_pct"] = x["sector"].map(shocks).fillna(shocks.get("DEFAULT", 0.0))
    x["pnl_stress"] = x["market_value"] * x["shock_pct"] / 100
    x["stressed_value"] = x["market_value"] + x["pnl_stress"]
    return x

def risk_attribution(returns: pd.DataFrame, weights=None) -> pd.DataFrame:
    """Covariance-based component contribution to annualized portfolio volatility."""
    r = returns.apply(pd.to_numeric, errors="coerce").dropna(how="all").fillna(0)
    if r.empty or len(r.columns) == 0: raise ValueError("Returns matrix is empty.")
    w = pd.Series(weights, index=r.columns, dtype=float) if weights is not None else pd.Series(1 / len(r.columns), index=r.columns)
    w = w.reindex(r.columns).fillna(0)
    if w.abs().sum() == 0: raise ValueError("Portfolio weights sum to zero.")
    w = w / w.sum()
    cov = r.cov() * 252
    cov_w = cov.dot(w)
    variance = float(w.dot(cov_w))
    if variance <= 0: raise ValueError("Portfolio variance is not positive.")
    vol = variance ** 0.5
    component = w * cov_w / vol
    out = pd.DataFrame({"ticker": r.columns, "weight_pct": w.values * 100,
                        "risk_contribution_pct": component.values / vol * 100})
    return out.sort_values("risk_contribution_pct", ascending=False)
