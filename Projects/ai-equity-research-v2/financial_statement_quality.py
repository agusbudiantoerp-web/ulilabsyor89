"""Evidence-linked earnings-quality indicators for extracted financial statements.

This is a screening aid, not an audit opinion or investment recommendation.
All calculations use reported values in the same statement unit and retain source evidence.
"""
from __future__ import annotations

from typing import Any

WEIGHTS = {
    "cash_conversion": 35.0,
    "accrual_intensity": 30.0,
    "net_margin_trend": 20.0,
    "balance_sheet_consistency": 15.0,
}


def _value(result: dict[str, Any], field: str) -> float | None:
    item = (result.get("metrics") or {}).get(field)
    if not isinstance(item, dict):
        return None
    raw = item.get("reported_value", item.get("value"))
    try:
        number = float(raw)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _evidence(result: dict[str, Any], fields: tuple[str, ...]) -> list[dict[str, Any]]:
    evidence = []
    for field in fields:
        item = (result.get("metrics") or {}).get(field)
        if isinstance(item, dict):
            evidence.append({
                "field": field,
                "reported_value": item.get("reported_value", item.get("value")),
                "page": item.get("page"),
                "source_line": item.get("source_line"),
                "confidence": item.get("confidence", "UNKNOWN"),
                "extraction_method": item.get("extraction_method", "UNKNOWN"),
            })
    return evidence


def assess_earnings_quality(
    current: dict[str, Any],
    prior: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a weighted, coverage-aware indicator score and transparent evidence."""
    if not isinstance(current, dict) or not isinstance(current.get("metrics"), dict):
        raise ValueError("Current financial statement result is required.")
    if prior is not None:
        if not isinstance(prior, dict) or not isinstance(prior.get("metrics"), dict):
            raise ValueError("Prior financial statement result is invalid.")
        for key, label in (
            ("ticker", "ticker"), ("market", "market"), ("currency", "currency"),
            ("unit", "unit"), ("consolidated", "consolidation basis"),
        ):
            left, right = current.get(key), prior.get(key)
            if str(left or "").strip().casefold() != str(right or "").strip().casefold():
                raise ValueError(f"Current and prior {label} must match.")
        if current.get("document_sha256") and current.get("document_sha256") == prior.get("document_sha256"):
            raise ValueError("Current and prior periods must use different PDF documents.")

    indicators: list[dict[str, Any]] = []
    risk_flags: list[str] = []

    net_income = _value(current, "net_income")
    ocf = _value(current, "operating_cash_flow")
    assets = _value(current, "total_assets")

    # Cash conversion is meaningful here only for positive reported net income.
    if net_income is not None and net_income > 0 and ocf is not None:
        cash_ratio = ocf / net_income
        score = 100 if cash_ratio >= 1.0 else 75 if cash_ratio >= 0.5 else 50 if cash_ratio >= 0 else 0
        indicators.append({
            "indicator": "Operating cash flow / net income",
            "key": "cash_conversion", "value": round(cash_ratio, 4), "unit": "x",
            "score": score, "weight": WEIGHTS["cash_conversion"],
            "interpretation": "Strong cash conversion" if score >= 75 else "Cash conversion needs review",
            "evidence": _evidence(current, ("operating_cash_flow", "net_income")),
        })
        if ocf < 0:
            risk_flags.append("Operating cash flow is negative while net income is positive.")
    else:
        indicators.append({
            "indicator": "Operating cash flow / net income",
            "key": "cash_conversion", "value": None, "unit": "x",
            "score": None, "weight": WEIGHTS["cash_conversion"],
            "interpretation": "Not assessed: positive net income and operating cash flow are both required.",
            "evidence": _evidence(current, ("operating_cash_flow", "net_income")),
        })

    # Balance-sheet accrual proxy: (net income - OCF) / period-end total assets.
    if net_income is not None and ocf is not None and assets not in (None, 0):
        accrual_ratio = (net_income - ocf) / abs(assets)
        score = 100 if accrual_ratio <= 0 else 75 if accrual_ratio <= 0.05 else 50 if accrual_ratio <= 0.10 else 0
        indicators.append({
            "indicator": "Accrual intensity proxy",
            "key": "accrual_intensity", "value": round(accrual_ratio, 6), "unit": "ratio of period-end assets",
            "score": score, "weight": WEIGHTS["accrual_intensity"],
            "interpretation": "Elevated accrual proxy; investigate earnings-to-cash divergence" if score <= 50 else "No elevated accrual proxy identified by this screen",
            "evidence": _evidence(current, ("net_income", "operating_cash_flow", "total_assets")),
        })
        if accrual_ratio > 0.10:
            risk_flags.append("Accrual intensity proxy exceeds 10% of period-end assets.")
    else:
        indicators.append({
            "indicator": "Accrual intensity proxy",
            "key": "accrual_intensity", "value": None, "unit": "ratio of period-end assets",
            "score": None, "weight": WEIGHTS["accrual_intensity"],
            "interpretation": "Not assessed: net income, operating cash flow and non-zero total assets are required.",
            "evidence": _evidence(current, ("net_income", "operating_cash_flow", "total_assets")),
        })

    # Trend is only scored when comparable revenue and net income exist in both periods.
    if prior is not None:
        current_revenue, prior_revenue = _value(current, "revenue"), _value(prior, "revenue")
        prior_income = _value(prior, "net_income")
        current_margin = net_income / current_revenue if net_income is not None and current_revenue not in (None, 0) else None
        prior_margin = prior_income / prior_revenue if prior_income is not None and prior_revenue not in (None, 0) else None
        compatible = (
            current_margin is not None and prior_margin is not None
            and current_revenue is not None and prior_revenue is not None
            and current_revenue > 0 and prior_revenue > 0
        )
        if compatible:
            change_pp = (current_margin - prior_margin) * 100
            score = 100 if change_pp > 0.5 else 75 if change_pp >= -0.5 else 50 if change_pp >= -2.0 else 0
            indicators.append({
                "indicator": "Net margin trend",
                "key": "net_margin_trend", "value": round(change_pp, 4), "unit": "percentage-point change",
                "score": score, "weight": WEIGHTS["net_margin_trend"],
                "interpretation": "Net margin improved" if change_pp > 0.5 else "Net margin broadly stable" if change_pp >= -0.5 else "Net margin declined; review pricing, costs and mix",
                "evidence": _evidence(current, ("net_income", "revenue")) + _evidence(prior, ("net_income", "revenue")),
            })
            if change_pp < -2.0:
                risk_flags.append("Net margin declined by more than 2 percentage points versus the comparison period.")
        else:
            indicators.append({
                "indicator": "Net margin trend",
                "key": "net_margin_trend", "value": None, "unit": "percentage-point change",
                "score": None, "weight": WEIGHTS["net_margin_trend"],
                "interpretation": "Not assessed: positive revenue and net income/revenue are required in both periods.",
                "evidence": _evidence(current, ("net_income", "revenue")) + _evidence(prior, ("net_income", "revenue")),
            })
    else:
        indicators.append({
            "indicator": "Net margin trend", "key": "net_margin_trend",
            "value": None, "unit": "percentage-point change", "score": None,
            "weight": WEIGHTS["net_margin_trend"],
            "interpretation": "Not assessed: upload a distinct comparable-period statement.",
            "evidence": _evidence(current, ("net_income", "revenue")),
        })

    # Recompute the basic accounting equation from extracted statement values.
    liabilities, equity = _value(current, "total_liabilities"), _value(current, "total_equity")
    if assets is not None and liabilities is not None and equity is not None:
        difference = assets - liabilities - equity
        tolerance = max(abs(assets) * 0.01, 1.0)
        passed = abs(difference) <= tolerance
        score = 100 if passed else 0
        indicators.append({
            "indicator": "Balance-sheet equation consistency",
            "key": "balance_sheet_consistency", "value": round(difference, 4), "unit": "reported units difference",
            "score": score, "weight": WEIGHTS["balance_sheet_consistency"],
            "interpretation": "Assets = liabilities + equity within 1% tolerance" if passed else "Balance-sheet equation mismatch; verify extracted lines and statement basis",
            "evidence": _evidence(current, ("total_assets", "total_liabilities", "total_equity")),
        })
        if not passed:
            risk_flags.append("Assets do not reconcile to liabilities plus equity within the 1% screening tolerance.")
    else:
        indicators.append({
            "indicator": "Balance-sheet equation consistency",
            "key": "balance_sheet_consistency", "value": None, "unit": "reported units difference",
            "score": None, "weight": WEIGHTS["balance_sheet_consistency"],
            "interpretation": "Not assessed: total assets, liabilities and equity are all required.",
            "evidence": _evidence(current, ("total_assets", "total_liabilities", "total_equity")),
        })

    available = [item for item in indicators if item["score"] is not None]
    available_weight = sum(item["weight"] for item in available)
    score = (
        round(sum(item["score"] * item["weight"] for item in available) / available_weight, 2)
        if available_weight else None
    )
    coverage = round(available_weight / sum(WEIGHTS.values()) * 100, 2)
    if score is None:
        rating = "INSUFFICIENT DATA"
    elif coverage < 50:
        rating = "LOW COVERAGE — INDICATIVE ONLY"
    elif score >= 80:
        rating = "STRONGER INDICATORS"
    elif score >= 60:
        rating = "MIXED INDICATORS"
    else:
        rating = "WEAK INDICATORS"

    return {
        "ticker": str(current.get("ticker") or "").upper(),
        "reporting_period": current.get("reporting_period"),
        "prior_period": prior.get("reporting_period") if prior else None,
        "score": score, "coverage_pct": coverage, "rating": rating,
        "indicators": indicators, "risk_flags": risk_flags,
        "status": "ANALYTICAL SCREEN — REVIEW REQUIRED",
        "current_document_sha256": current.get("document_sha256"),
        "prior_document_sha256": prior.get("document_sha256") if prior else None,
        "limitations": [
            "This weighted score is an analytical screening heuristic, not a validated prediction model, audit opinion, credit rating or investment recommendation.",
            "The accrual measure is a simplified proxy using period-end assets, not a full accruals model (for example, modified Jones); investigate working-capital movements, non-cash items and accounting policy changes.",
            "Cash conversion and accrual indicators can be distorted by seasonality, working-capital cycles, acquisitions, disposals, tax timing and sector-specific accounting.",
            "Net margin trend is only assessed when both periods have positive revenue and matching ticker, market, currency, unit and consolidation basis; fiscal duration and restatements still require analyst confirmation.",
            "Bank, insurer, property, commodity and other sector-specific business models may require different thresholds and metrics.",
            "All inputs remain extracted candidates. Confirm source pages, period columns, signs, units and accounting classifications before relying on any indicator.",
        ],
    }


def analyze_earnings_quality_history(statements: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze 2+ statements supplied oldest-to-newest by the analyst.

    The function deliberately does not infer fiscal chronology or annualize periods.
    """
    if not isinstance(statements, list) or len(statements) < 2:
        raise ValueError("At least two financial statement periods are required.")
    for index, statement in enumerate(statements):
        if not isinstance(statement, dict) or not isinstance(statement.get("metrics"), dict):
            raise ValueError(f"Statement at position {index + 1} is invalid.")
    identity_fields = ("ticker", "market", "currency", "unit", "consolidated")
    reference = statements[0]
    for index, statement in enumerate(statements[1:], start=2):
        for field in identity_fields:
            left, right = reference.get(field), statement.get(field)
            if str(left or "").strip().casefold() != str(right or "").strip().casefold():
                raise ValueError(f"All history periods must have matching {field}. Mismatch at position {index}.")
    hashes = [item.get("document_sha256") for item in statements]
    nonempty_hashes = [value for value in hashes if value]
    if len(nonempty_hashes) != len(set(nonempty_hashes)):
        raise ValueError("Each history period must come from a distinct PDF document.")

    rows = []
    assessments = []
    for index, statement in enumerate(statements):
        prior = statements[index - 1] if index else None
        assessment = assess_earnings_quality(statement, prior)
        assessments.append(assessment)
        by_key = {item["key"]: item for item in assessment["indicators"]}
        cash = by_key["cash_conversion"]
        accrual = by_key["accrual_intensity"]
        margin = by_key["net_margin_trend"]
        rows.append({
            "Period": statement.get("reporting_period") or f"Period {index + 1}",
            "Quality score": assessment.get("score"),
            "Coverage (%)": assessment.get("coverage_pct"),
            "Rating": assessment.get("rating"),
            "Operating cash flow / net income (x)": cash.get("value"),
            "Accrual intensity proxy": accrual.get("value"),
            "Net margin change (pp)": margin.get("value"),
            "Risk flags": " | ".join(assessment.get("risk_flags") or []),
            "Document SHA-256": statement.get("document_sha256"),
        })
    return {
        "ticker": str(reference.get("ticker") or "").upper(),
        "period_count": len(statements),
        "ordering": "ANALYST-SUPPLIED OLDEST TO NEWEST",
        "rows": rows,
        "assessments": assessments,
        "document_hashes": hashes,
        "limitations": [
            "The analyst supplied the period order. The engine does not parse dates, infer fiscal duration, or annualize quarterly/annual statements.",
            "Every period must use the same ticker, market, currency, unit and consolidation basis and a distinct source PDF.",
            "Scores are calculated period by period with available-data coverage; missing fields are not zero.",
            "The first period has no prior-period margin trend. Later trends compare each period with the immediately preceding uploaded period.",
            "This history view is a screening aid, not a validated prediction model, audit opinion or investment recommendation.",
        ],
    }
