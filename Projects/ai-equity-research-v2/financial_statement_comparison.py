"""Comparative analysis for two analyst-reviewed financial statement PDFs."""
from __future__ import annotations

from typing import Any

INCOME_FIELDS = {
    "revenue", "cost_of_revenue", "gross_profit", "operating_income",
    "operating_expenses", "finance_costs", "pretax_income", "income_tax",
    "net_income", "operating_cash_flow", "investing_cash_flow",
    "financing_cash_flow", "capital_expenditure", "depreciation_amortization",
}
BALANCE_FIELDS = {
    "cash_and_equivalents", "receivables", "inventories", "current_assets",
    "total_assets", "current_liabilities", "total_liabilities", "total_equity",
    "total_liabilities_equity",
}


def _number(item: Any) -> float | None:
    if not isinstance(item, dict):
        return None
    value = item.get("reported_value", item.get("value"))
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def compare_financial_statement_periods(current: dict[str, Any], prior: dict[str, Any], *, confirm_comparable: bool = False) -> dict[str, Any]:
    """Compare two PDFs only after strict identity, currency and unit checks."""
    if not isinstance(current, dict) or not isinstance(prior, dict):
        raise ValueError("Dua hasil laporan keuangan wajib tersedia.")
    for key, label in (("ticker", "ticker"), ("market", "market"), ("currency", "mata uang"), ("unit", "unit"), ("consolidated", "basis konsolidasi")):
        left, right = current.get(key), prior.get(key)
        if key == "consolidated":
            compatible = bool(left) == bool(right)
        else:
            compatible = str(left or "").strip().casefold() == str(right or "").strip().casefold()
        if not compatible:
            raise ValueError(f"{label.title()} kedua laporan tidak sama; perbandingan dibatalkan.")
    if not str(current.get("ticker") or "").strip():
        raise ValueError("Ticker wajib diisi pada kedua laporan.")
    if current.get("document_sha256") and current.get("document_sha256") == prior.get("document_sha256"):
        raise ValueError("Kedua periode menggunakan dokumen PDF yang sama.")
    if not confirm_comparable:
        raise ValueError("Konfirmasi bahwa kedua periode benar-benar sebanding sebelum menghitung perubahan.")
    current_metrics = current.get("metrics") or {}
    prior_metrics = prior.get("metrics") or {}
    rows = []
    common_size = []
    current_revenue = _number(current_metrics.get("revenue"))
    prior_revenue = _number(prior_metrics.get("revenue"))
    current_assets = _number(current_metrics.get("total_assets"))
    prior_assets = _number(prior_metrics.get("total_assets"))
    for field in sorted(set(current_metrics) | set(prior_metrics)):
        new_value = _number(current_metrics.get(field))
        old_value = _number(prior_metrics.get(field))
        delta = new_value - old_value if new_value is not None and old_value is not None else None
        growth = (delta / abs(old_value) * 100.0) if delta is not None and old_value != 0 else None
        rows.append({
            "Financial field": field,
            "Current reported": new_value,
            "Prior reported": old_value,
            "Change": delta,
            "Change (%)": round(growth, 4) if growth is not None else None,
            "Current page": (current_metrics.get(field) or {}).get("page"),
            "Prior page": (prior_metrics.get(field) or {}).get("page"),
            "Availability": "BOTH PERIODS" if new_value is not None and old_value is not None else "MISSING IN ONE PERIOD",
        })
        if field in INCOME_FIELDS:
            current_base, prior_base = current_revenue, prior_revenue
            base_label = "Revenue"
        elif field in BALANCE_FIELDS:
            current_base, prior_base = current_assets, prior_assets
            base_label = "Total assets"
        else:
            continue
        common_size.append({
            "Financial field": field,
            "Common-size basis": base_label,
            "Current (%)": round(new_value / current_base * 100.0, 4) if new_value is not None and current_base not in (None, 0) else None,
            "Prior (%)": round(old_value / prior_base * 100.0, 4) if old_value is not None and prior_base not in (None, 0) else None,
        })
    return {
        "ticker": str(current.get("ticker") or "").upper(),
        "current_period": str(current.get("reporting_period") or "Current period"),
        "prior_period": str(prior.get("reporting_period") or "Prior period"),
        "currency": current.get("currency"),
        "unit": current.get("unit"),
        "consolidated": bool(current.get("consolidated")) ,
        "comparison_status": "ANALYST-CONFIRMED COMPARISON · REVIEW REQUIRED",
        "current_document_sha256": current.get("document_sha256"),
        "prior_document_sha256": prior.get("document_sha256"),
        "change_rows": rows,
        "common_size_rows": common_size,
        "limitations": [
            "The analyst must confirm equivalent fiscal duration, reporting basis, restatement status and accounting definitions; matching labels alone do not prove comparability.",
            "Growth is calculated from reported values in the same stated currency and unit. No currency conversion or annualization is performed.",
            "A zero or missing prior value produces no percentage growth. Missing line items are not treated as zero.",
            "Common-size income items use revenue; balance-sheet items use total assets. Cash-flow ratios are not presented as margins.",
            "This is a document comparison aid, not an audit opinion or investment recommendation.",
        ],
    }
