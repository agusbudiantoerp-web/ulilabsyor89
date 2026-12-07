"""Transparent valuation-derived target-price calculations.

Target price is kept distinct from DCF intrinsic value. The engine combines
explicitly selected valuation methods; it never fabricates missing inputs.
"""
from __future__ import annotations
import math
from typing import Iterable

def _finite(value, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric.") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite.")
    return number

def _positive(value, field: str) -> float:
    number = _finite(value, field)
    if number <= 0:
        raise ValueError(f"{field} must be greater than zero.")
    return number

def per_target_price(forward_eps: float, target_pe: float) -> float:
    return _positive(forward_eps, "forward_eps") * _positive(target_pe, "target_pe")

def pbv_target_price(forward_bvps: float, target_pbv: float) -> float:
    return _positive(forward_bvps, "forward_bvps") * _positive(target_pbv, "target_pbv")

def ev_ebitda_target_price(forward_ebitda: float, target_ev_ebitda: float, net_debt: float, diluted_shares: float, fx_rate_quote_per_model: float = 1.0) -> float:
    ebitda = _positive(forward_ebitda, "forward_ebitda")
    multiple = _positive(target_ev_ebitda, "target_ev_ebitda")
    shares = _positive(diluted_shares, "diluted_shares")
    fx = _positive(fx_rate_quote_per_model, "fx_rate_quote_per_model")
    debt = _finite(net_debt, "net_debt")
    equity_value = ebitda * multiple - debt
    if not math.isfinite(equity_value) or equity_value <= 0:
        raise ValueError("EV/EBITDA method must produce positive equity value.")
    return equity_value / shares * fx

def build_target_price(components: Iterable[dict], current_price: float, horizon_months: int = 12) -> dict:
    """Weighted valuation-derived target price; unavailable methods are excluded."""
    price = _positive(current_price, "current_price")
    if isinstance(horizon_months, bool) or not isinstance(horizon_months, int):
        raise ValueError("horizon_months must be an integer.")
    if not 1 <= horizon_months <= 60:
        raise ValueError("horizon_months must be between 1 and 60.")
    included, excluded = [], []
    for index, item in enumerate(components or []):
        if not isinstance(item, dict):
            raise ValueError(f"component {index + 1} must be a mapping.")
        if not item.get("available", True):
            excluded.append({"name": str(item.get("name") or f"Method {index + 1}"), "reason": str(item.get("reason") or "Input unavailable")})
            continue
        name, method = str(item.get("name") or "").strip(), str(item.get("method") or "").strip()
        if not name or not method:
            raise ValueError("Every available component requires name and method.")
        included.append({
            "name": name, "method": method,
            "value": _positive(item.get("value"), f"{name}.value"),
            "weight": _positive(item.get("weight"), f"{name}.weight"),
            "source": str(item.get("source") or "User-supplied assumption"),
        })
    if len(included) < 2:
        return {
            "available": False,
            "reason": "At least two independent valuation methods are required for a blended Target Price. A single DCF result must remain labelled DCF Intrinsic Value, not Target Price.",
            "excluded_methods": excluded,
        }
    total_weight = sum(item["weight"] for item in included)
    target = sum(item["value"] * item["weight"] for item in included) / total_weight
    if not math.isfinite(target) or target <= 0:
        return {"available": False, "reason": "Weighted target price is not valid."}
    rows = []
    for item in included:
        normalized_weight = item["weight"] / total_weight
        rows.append({**item, "normalized_weight_pct": normalized_weight * 100, "weighted_contribution": item["value"] * normalized_weight})
    return {
        "available": True, "target_price": target, "current_price": price,
        "upside_downside_pct": (target / price - 1.0) * 100.0,
        "horizon_months": horizon_months, "method_count": len(included),
        "components": rows, "excluded_methods": excluded,
        "methodology": "Weighted average of explicitly selected valuation-derived per-share values; weights normalized across available methods.",
        "classification": "VALUATION_DERIVED_TARGET_PRICE",
        "warning": "Target price is an assumption-driven valuation estimate, not a guaranteed future market price. It is distinct from any single DCF intrinsic value and is not an ML forecast.",
    }
