"""Cross-domain executive intelligence: portfolio, valuation and thesis governance.

This module links existing evidence by ticker/market and exposes readiness gates.
It deliberately does not create blended scores, recommendations or allocations.
"""
from __future__ import annotations


def _symbol(value):
    return str(value or "").strip().upper().replace(".JK", "").replace("-", ".")


def build_executive_investment_intelligence(
    portfolio_review: dict | None = None,
    valuation_linkage: dict | None = None,
    thesis_record: dict | None = None,
    thesis_support: dict | None = None,
    corporate_action_review: dict | None = None,
    broker_statement_review: dict | None = None,
    broker_snapshot_review: dict | None = None,
) -> dict:
    portfolio = portfolio_review if isinstance(portfolio_review, dict) else {}
    valuation = valuation_linkage if isinstance(valuation_linkage, dict) else {}
    thesis = thesis_record if isinstance(thesis_record, dict) else {}
    support = thesis_support if isinstance(thesis_support, dict) else {}
    corporate = corporate_action_review if isinstance(corporate_action_review, dict) else {}
    broker_review = broker_statement_review if isinstance(broker_statement_review, dict) else {}
    snapshot_review = broker_snapshot_review if isinstance(broker_snapshot_review, dict) else {}

    ticker = _symbol(thesis.get("ticker") or support.get("ticker"))
    market = str(thesis.get("market") or support.get("market") or "").strip().upper()
    valuation_ticker = _symbol(valuation.get("ticker"))
    valuation_market = str(valuation.get("market") or "").strip().upper()
    thesis_identity = bool(ticker and market)
    valuation_identity = bool(
        thesis_identity and valuation.get("identity_available")
        and ticker == valuation_ticker and market == valuation_market
    )
    support_identity = bool(
        thesis_identity and _symbol(support.get("ticker")) == ticker
        and str(support.get("market") or "").strip().upper() == market
    )

    exposures = portfolio.get("position_exposure")
    exposures = exposures if isinstance(exposures, list) else []
    matched_positions = [
        row for row in exposures
        if isinstance(row, dict)
        and _symbol(row.get("ticker")) == ticker
        and str(row.get("market") or "").strip().upper() == market
        and ticker and market
    ]
    portfolio_match = bool(matched_positions)

    quality_linked = bool(valuation_identity and valuation.get("quality_linked"))
    dcf_linked = bool(valuation_identity and valuation.get("valuation_identity_match"))
    peer_linked = bool(valuation_identity and valuation.get("peer_comparison_linked"))
    thesis_approved = any(
        isinstance(row, dict) and row.get("gate") == "Independent thesis review"
        and str(row.get("status") or "").upper() == "APPROVED"
        for row in (support.get("gates") or [])
    ) if isinstance(support.get("gates"), list) else False

    gates = [
        {"gate": "Thesis identity", "status": "AVAILABLE" if thesis_identity else "MISSING",
         "detail": "Ticker and market are required for cross-module matching."},
        {"gate": "Financial statement / valuation identity", "status": "MATCHED" if valuation_identity else ("NOT AVAILABLE" if not valuation else "IDENTITY MISMATCH"),
         "detail": "Valuation linkage must carry the same ticker and market as the active thesis."},
        {"gate": "Earnings quality evidence", "status": "LINKED" if quality_linked else "NOT LINKED",
         "detail": "Existing quality assessment is accepted only when the financial linkage passed identity and PDF-hash checks."},
        {"gate": "DCF valuation evidence", "status": "MATCHED" if dcf_linked else "NOT MATCHED",
         "detail": "Existing reverse DCF identity check is reused; no target price is generated."},
        {"gate": "Peer valuation evidence", "status": "LINKED" if peer_linked else "NOT LINKED",
         "detail": "Existing selected-ticker and reporting-currency checks are reused."},
        {"gate": "Investment thesis governance", "status": "APPROVED" if thesis_approved else ("REVIEW REQUIRED" if support_identity else "NOT AVAILABLE"),
         "detail": "Only reviewer approval of the current thesis version counts as approved."},
        {"gate": "Portfolio holding match", "status": "MATCHED" if portfolio_match else "NOT MATCHED",
         "detail": "An exact ticker and market match is required in the current portfolio exposure snapshot."},
        {"gate": "Corporate actions / cash-flow reconciliation",
         "status": corporate.get("status", "NOT AVAILABLE"),
         "detail": "Confirmed dividend and rights estimates are compared with recorded cash events without auto-posting or inferring currency/tax reconciliation."},
        {"gate": "Broker statement / portfolio ledger",
         "status": broker_review.get("status", "NOT AVAILABLE"),
         "detail": "One-to-one statement matching; fees and taxes count only when explicitly recorded as FEE/TAX events. No automatic ledger adjustment."},
        {"gate": "Broker cash & holdings snapshot",
         "status": snapshot_review.get("status", "NOT AVAILABLE"),
         "detail": "Cash and share balances are compared only for compatible currency and cut-off dates; no FX aggregation or automatic adjustment."},
    ]

    if not thesis_identity:
        status = "INSUFFICIENT IDENTITY DATA"
    elif valuation and not valuation_identity:
        status = "IDENTITY MISMATCH — REVIEW REQUIRED"
    elif valuation_identity and support_identity and thesis_approved and portfolio_match:
        status = "ALL LINKS AVAILABLE — GOVERNANCE MONITORING"
    elif valuation_identity or portfolio_match or support_identity:
        status = "PARTIAL LINKS — REVIEW REQUIRED"
    else:
        status = "INSUFFICIENT LINKED DATA"

    return {
        "ticker": ticker or None,
        "market": market or None,
        "status": status,
        "portfolio_review_status": portfolio.get("review_status") or "NOT AVAILABLE",
        "portfolio_as_of_date": portfolio.get("as_of_date"),
        "valuation_identity_match": valuation_identity,
        "quality_linked": quality_linked,
        "dcf_linked": dcf_linked,
        "peer_linked": peer_linked,
        "thesis_support_available": support_identity,
        "thesis_approved": thesis_approved,
        "portfolio_position_match": portfolio_match,
        "matched_positions": matched_positions,
        "corporate_action_review": corporate,
        "broker_statement_review": broker_review,
        "broker_snapshot_review": snapshot_review,
        "gates": gates,
        "interpretation": (
            "Cross-module evidence and governance monitoring only. No blended score, "
            "buy/sell/hold recommendation, expected return, target price or portfolio allocation is produced."
        ),
        "limitations": [
            "The active thesis, valuation linkage and portfolio snapshot must refer to the same ticker and market.",
            "Portfolio positions are matched only when market identity is present; currency totals remain separate.",
            "Financial quality is linked only through the existing document SHA-256 validation.",
            "Reviewer approval is governance evidence, not certification of financial data or investment merit.",
            "Missing or stale session outputs are reported as unavailable and are never inferred.",
        ],
    }
