"""Investment thesis evidence gates and portfolio decision-support context.

This module checks completeness and identity consistency only. It never creates
buy/sell decisions, allocation sizes, or price targets.
"""
from __future__ import annotations

import math


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _symbol(value):
    return str(value or "").strip().upper().replace(".JK", "").replace("-", ".")


def build_thesis_decision_support(
    thesis: dict | None,
    financial_linkage: dict | None = None,
    portfolio_context: dict | None = None,
) -> dict:
    """Build auditable thesis and portfolio-review gates from existing evidence."""
    record = thesis if isinstance(thesis, dict) else {}
    content = record.get("content") if isinstance(record.get("content"), dict) else {}
    linkage = financial_linkage if isinstance(financial_linkage, dict) else {}
    portfolio = portfolio_context if isinstance(portfolio_context, dict) else {}

    ticker = _symbol(record.get("ticker"))
    market = str(record.get("market") or "").strip().upper()
    linkage_ticker = _symbol(linkage.get("ticker"))
    linkage_market = str(linkage.get("market") or "").strip().upper()
    identity_match = bool(
        ticker and market and linkage.get("identity_available")
        and ticker == linkage_ticker and market == linkage_market
    )

    bull = str(content.get("bull_case") or "").strip()
    base = str(content.get("base_case") or "").strip()
    bear = str(content.get("bear_case") or "").strip()
    catalysts = content.get("catalysts") if isinstance(content.get("catalysts"), list) else []
    risks = content.get("risks") if isinstance(content.get("risks"), list) else []
    invalidation = str(content.get("invalidation") or "").strip()
    target = _finite(content.get("target_price"))
    target_currency = str(content.get("currency") or "").strip().upper()
    valuation = linkage.get("valuation_summary") if isinstance(linkage.get("valuation_summary"), dict) else {}
    valuation_currency = str(valuation.get("quote_currency") or "").strip().upper()
    target_currency_match = bool(target_currency and valuation_currency and target_currency == valuation_currency)

    scenario_complete = bool(bull and base and bear)
    governance_complete = bool(catalysts and risks and invalidation)
    target_available = target is not None and target > 0
    status = str(record.get("status") or "DRAFT").upper()
    current_version = record.get("current_version")
    approved_review = bool(
        isinstance(current_version, int) and not isinstance(current_version, bool)
        and any(
            isinstance(item, dict)
            and str(item.get("status") or "").upper() == "APPROVED"
            and item.get("version") == current_version
            for item in (record.get("reviews") or [])
        )
    ) if isinstance(record.get("reviews"), list) else False

    gates = [
        {"gate": "Thesis / financial evidence identity", "status": "MATCHED" if identity_match else "NOT MATCHED", "detail": "Ticker and market must match the linked financial statement evidence."},
        {"gate": "Bull / base / bear scenarios", "status": "COMPLETE" if scenario_complete else "INCOMPLETE", "detail": "All three scenarios must contain analyst-authored reasoning."},
        {"gate": "Catalysts, risks and invalidation", "status": "COMPLETE" if governance_complete else "INCOMPLETE", "detail": "Catalysts, downside risks and thesis invalidation criteria are required."},
        {"gate": "Target price and currency", "status": "AVAILABLE" if target_available else "MISSING / INVALID", "detail": "Target is analyst-entered; it is not generated or validated by this engine."},
        {"gate": "Thesis target / valuation quote currency", "status": "MATCHED" if target_currency_match else ("NOT AVAILABLE" if not valuation_currency else "CURRENCY DIFFERENCE"), "detail": "No automatic currency conversion is applied."},
        {"gate": "Earnings quality evidence", "status": "LINKED" if identity_match and linkage.get("quality_linked") else "NOT LINKED", "detail": "Quality evidence must belong to the same PDF and company."},
        {"gate": "DCF valuation evidence", "status": "MATCHED" if identity_match and linkage.get("valuation_identity_match") else "NOT MATCHED", "detail": "Existing DCF output is informational and remains assumption-dependent."},
        {"gate": "Peer valuation evidence", "status": "LINKED" if identity_match and linkage.get("peer_comparison_linked") else "NOT LINKED", "detail": "Peer data is optional and must pass ticker and currency checks."},
        {"gate": "Independent thesis review", "status": "APPROVED" if approved_review else "NOT APPROVED", "detail": "A thesis status of ACTIVE is not a substitute for reviewer approval."},
    ]

    portfolio_rows = []
    for key, label in (
        ("ticker_weight_pct", "Existing ticker weight (%)"),
        ("sector_weight_pct", "Sector weight (%)"),
        ("currency_weight_pct", "Currency exposure (%)"),
    ):
        value = _finite(portfolio.get(key))
        if value is not None and 0 <= value <= 100:
            portfolio_rows.append({"measure": label, "value_pct": value, "status": "CONTEXT ONLY"})
        # Invalid, non-finite and out-of-range values are excluded entirely.
        # They must not make an otherwise empty portfolio context appear usable.
    portfolio_available = bool(portfolio_rows)

    completed = sum(
        row["status"] in {"MATCHED", "COMPLETE", "AVAILABLE", "LINKED", "APPROVED"}
        for row in gates
    )
    return {
        "ticker": ticker or None, "market": market or None,
        "thesis_status": status,
        "thesis_completeness_pct": round(
            (int(bool(bull)) + int(bool(base)) + int(bool(bear))
             + int(bool(catalysts)) + int(bool(risks)) + int(bool(invalidation))) / 6 * 100, 1
        ),
        "gate_count": len(gates), "passed_gate_count": completed,
        "gates": gates,
        "portfolio_context_available": portfolio_available,
        "portfolio_context": portfolio_rows,
        "portfolio_review_status": "CONTEXT AVAILABLE — REVIEW REQUIRED" if portfolio_available else "PORTFOLIO CONTEXT NOT PROVIDED",
        "decision_status": "READY FOR GOVERNANCE REVIEW" if (
            identity_match and scenario_complete and governance_complete
            and target_available and target_currency_match and approved_review
        ) else "INFORMATION INCOMPLETE — NO PORTFOLIO DECISION",
        "interpretation": (
            "This is an evidence and governance checklist, not an investment recommendation. "
            "No buy/sell/hold instruction, allocation, expected return or risk limit is generated."
        ),
        "limitations": [
            "A passed checklist does not establish intrinsic value, suitability, liquidity or investment merit.",
            "Analyst-authored scenarios, catalysts, risks, target price and invalidation criteria require independent review.",
            "Financial quality and DCF evidence are linked only when company identity and document provenance match.",
            "Portfolio exposures are displayed only when explicitly supplied; no missing exposure is inferred.",
            "Reviewer approval records governance workflow only and does not certify source data or guarantee investment outcomes.",
        ],
    }
