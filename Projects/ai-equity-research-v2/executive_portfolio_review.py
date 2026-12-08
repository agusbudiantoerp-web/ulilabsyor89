"""Evidence-aware executive portfolio review assembled from existing outputs.

This module summarizes independently calculated portfolio, performance and risk
results. It does not merge currencies, infer missing positions, or issue trades.
"""
from __future__ import annotations

import math
import pandas as pd


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def build_executive_portfolio_review(
    performance_summary: dict | None = None,
    holdings: pd.DataFrame | None = None,
    risk: pd.DataFrame | None = None,
    exposure: pd.DataFrame | None = None,
    twr_result: dict | None = None,
    xirr_result: dict | None = None,
) -> dict:
    """Create a concise executive review without inventing unavailable metrics."""
    summary = performance_summary if isinstance(performance_summary, dict) else {}
    holdings_frame = holdings.copy() if isinstance(holdings, pd.DataFrame) else pd.DataFrame()
    risk_frame = risk.copy() if isinstance(risk, pd.DataFrame) else pd.DataFrame()
    exposure_frame = exposure.copy() if isinstance(exposure, pd.DataFrame) else pd.DataFrame()

    performance_available = bool(summary and summary.get("as_of_date"))
    performance = {}
    for key in (
        "market_value", "open_cost_basis", "unrealized_pnl", "realized_pnl",
        "dividend_income", "fees", "taxes", "total_profit_including_dividends",
        "total_return_on_recorded_cost_basis_pct",
    ):
        performance[key] = _finite(summary.get(key)) if performance_available else None

    holding_count = int(len(holdings_frame)) if not holdings_frame.empty else 0
    priced_holdings = 0
    if not holdings_frame.empty and "market_value" in holdings_frame.columns:
        priced_holdings = int(pd.to_numeric(holdings_frame["market_value"], errors="coerce").notna().sum())

    def _count(value):
        number = _finite(value)
        return int(number) if number is not None and number >= 0 else 0

    risk_rows = []
    if not risk_frame.empty:
        for row in risk_frame.to_dict("records"):
            risk_rows.append({
                "currency": str(row.get("Currency") or ""),
                "annualized_volatility_pct": _finite(row.get("Annualized volatility %")),
                "historical_var_95_1d_pct": _finite(row.get("Historical VaR 95% 1d %")),
                "historical_es_95_1d_pct": _finite(row.get("Historical ES 95% 1d %")),
                "max_drawdown_pct": _finite(row.get("Max drawdown %")),
                "market_value_coverage_pct": _finite(row.get("Market value coverage %")),
                "observations": _count(row.get("Observations")),
                "coverage_status": str(row.get("Coverage status") or "UNKNOWN"),
            })

    exposure_rows = []
    if not exposure_frame.empty:
        required = {"Ticker", "Currency", "Market Value"}
        if required.issubset(exposure_frame.columns):
            for row in exposure_frame.to_dict("records"):
                value = _finite(row.get("Market Value"))
                if value is not None and value >= 0:
                    exposure_rows.append({
                        "ticker": str(row.get("Ticker") or "").strip().upper(),
                        "market": str(row.get("Market") or "").strip().upper(),
                        "sector": str(row.get("Sector") or "").strip(),
                        "currency": str(row.get("Currency") or "").strip().upper(),
                        "market_value": value,
                        "weight_within_currency_pct": _finite(row.get("Weight within currency %")),
                    })

    alerts = []
    if not performance_available:
        alerts.append("Performance attribution belum tersedia; hitung snapshot dari ledger terlebih dahulu.")
    if not risk_rows:
        alerts.append("Risk metrics belum tersedia; jalankan Portfolio & Risk Management.")
    for item in risk_rows:
        coverage = item["market_value_coverage_pct"]
        if coverage is not None and coverage < 99.99:
            alerts.append(f"Coverage return {item['currency']} parsial ({coverage:.1f}%); risk metrics tidak mewakili seluruh posisi.")
        if item["observations"] < 30:
            alerts.append(f"Observasi return {item['currency']} kurang dari 30; interpretasikan risiko secara hati-hati.")
    if not exposure_rows:
        alerts.append("Rincian exposure belum tersedia atau tidak memiliki kolom yang diperlukan.")

    currencies = sorted({
        item["currency"] for item in exposure_rows if item["currency"]
    } | {
        item["currency"] for item in risk_rows if item["currency"]
    })
    twr = _finite(twr_result.get("twr_pct")) if isinstance(twr_result, dict) else None
    xirr = _finite(xirr_result.get("xirr_pct")) if isinstance(xirr_result, dict) else None
    return {
        "as_of_date": summary.get("as_of_date") if performance_available else None,
        "return_metrics": {
            "twr_pct": twr,
            "twr_period_count": _count(twr_result.get("period_count")) if isinstance(twr_result, dict) else 0,
            "xirr_pct": xirr,
        },
        "performance_available": performance_available,
        "performance": performance,
        "holding_count": holding_count,
        "priced_holding_count": priced_holdings,
        "risk_by_currency": risk_rows,
        "position_exposure": exposure_rows,
        "currencies": currencies,
        "alerts": alerts,
        "review_status": "REVIEW AVAILABLE — CHECK COVERAGE AND SOURCE DATES" if (
            performance_available or risk_rows or exposure_rows
        ) else "INSUFFICIENT PORTFOLIO DATA",
        "limitations": [
            "Realized/unrealized P&L uses the existing transaction ledger, selected tax-lot method and analyst-supplied market marks.",
            "Risk statistics are calculated separately by currency and inherit their source coverage and observation limits.",
            "Currency totals are not combined; no FX translation is performed in this executive summary.",
            "Missing holdings, prices, cash balances, fees, taxes or corporate actions are not inferred.",
            "This report is monitoring and governance support, not a buy/sell recommendation, suitability assessment or order instruction.",
        ],
    }
