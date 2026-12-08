import pandas as pd
import pytest

from thesis_decision_support import (
    build_portfolio_context_from_exposure,
    build_thesis_decision_support,
)


def _thesis(**overrides):
    return {
        "ticker": "BBRI", "market": "IDX", "status": "ACTIVE", "current_version": 1,
        "content": {
            "bull_case": "Growth improves", "base_case": "Margins stable",
            "bear_case": "Credit cost rises", "catalysts": ["New capacity"],
            "risks": ["NPL increase"], "invalidation": "FCF deteriorates",
            "target_price": 5000, "currency": "IDR",
        },
        "reviews": [{"status": "APPROVED", "version": 1}],
    } | overrides


def _linkage(**overrides):
    return {
        "ticker": "BBRI", "market": "IDX", "identity_available": True,
        "quality_linked": True, "valuation_identity_match": True,
        "peer_comparison_linked": True,
        "valuation_summary": {"quote_currency": "IDR"},
    } | overrides


def test_complete_thesis_and_matched_evidence_ready_for_governance_review():
    result = build_thesis_decision_support(_thesis(), _linkage())
    assert result["decision_status"] == "READY FOR GOVERNANCE REVIEW"
    assert result["thesis_completeness_pct"] == 100
    assert result["passed_gate_count"] == result["gate_count"]


def test_ticker_or_market_mismatch_blocks_readiness():
    result = build_thesis_decision_support(_thesis(), _linkage(ticker="BBCA"))
    assert result["decision_status"] == "INFORMATION INCOMPLETE — NO PORTFOLIO DECISION"
    assert result["gates"][0]["status"] == "NOT MATCHED"


def test_missing_bear_case_or_invalidation_blocks_readiness():
    content = _thesis()["content"] | {"bear_case": "", "invalidation": ""}
    result = build_thesis_decision_support(_thesis(content=content), _linkage())
    assert result["decision_status"] == "INFORMATION INCOMPLETE — NO PORTFOLIO DECISION"
    assert result["thesis_completeness_pct"] < 100


def test_currency_mismatch_blocks_readiness_without_conversion():
    result = build_thesis_decision_support(_thesis(), _linkage(
        valuation_summary={"quote_currency": "USD"}
    ))
    gate = next(x for x in result["gates"] if x["gate"] == "Thesis target / valuation quote currency")
    assert gate["status"] == "CURRENCY DIFFERENCE"


def test_active_thesis_without_reviewer_approval_is_not_ready():
    result = build_thesis_decision_support(_thesis(reviews=[]), _linkage())
    assert result["decision_status"] == "INFORMATION INCOMPLETE — NO PORTFOLIO DECISION"
    assert next(x for x in result["gates"] if x["gate"] == "Independent thesis review")["status"] == "NOT APPROVED"


def test_quality_and_peer_evidence_are_optional_but_not_assumed():
    result = build_thesis_decision_support(
        _thesis(), _linkage(quality_linked=False, peer_comparison_linked=False)
    )
    assert next(x for x in result["gates"] if x["gate"] == "Earnings quality evidence")["status"] == "NOT LINKED"
    assert next(x for x in result["gates"] if x["gate"] == "Peer valuation evidence")["status"] == "NOT LINKED"


def test_portfolio_context_is_displayed_only_when_explicitly_supplied():
    result = build_thesis_decision_support(
        _thesis(), _linkage(),
        {"ticker_weight_pct": 12.5, "sector_weight_pct": 28, "currency_weight_pct": 65},
    )
    assert result["portfolio_context_available"] is True
    assert len(result["portfolio_context"]) == 3
    assert all(x["status"] == "CONTEXT ONLY" for x in result["portfolio_context"])


def test_invalid_portfolio_context_is_not_used():
    result = build_thesis_decision_support(
        _thesis(), _linkage(), {"ticker_weight_pct": float("inf"), "sector_weight_pct": 150}
    )
    assert result["portfolio_context_available"] is False
    assert result["portfolio_context"] == []


def test_approval_of_older_version_does_not_approve_current_version():
    result = build_thesis_decision_support(
        _thesis(current_version=2, reviews=[{"status": "APPROVED", "version": 1}]),
        _linkage(),
    )
    assert result["decision_status"] == "INFORMATION INCOMPLETE — NO PORTFOLIO DECISION"
    assert next(x for x in result["gates"] if x["gate"] == "Independent thesis review")["status"] == "NOT APPROVED"


def test_portfolio_snapshot_derives_ticker_and_sector_weights_in_currency():
    exposure = pd.DataFrame([
        {"Ticker": "BBRI", "Market": "IDX", "Sector": "Banking", "Currency": "IDR", "Market Value": 250, "Weight within currency %": 25},
        {"Ticker": "BBCA", "Market": "IDX", "Sector": "Banking", "Currency": "IDR", "Market Value": 250, "Weight within currency %": 25},
        {"Ticker": "TLKM", "Market": "IDX", "Sector": "Telecom", "Currency": "IDR", "Market Value": 500, "Weight within currency %": 50},
        {"Ticker": "AAPL", "Market": "US", "Sector": "Technology", "Currency": "USD", "Market Value": 1000, "Weight within currency %": 100},
    ])
    sectors = pd.DataFrame([
        {"Currency": "IDR", "Sector": "Banking", "Market Value": 500},
        {"Currency": "IDR", "Sector": "Telecom", "Market Value": 500},
        {"Currency": "USD", "Sector": "Technology", "Market Value": 1000},
    ])
    result = build_portfolio_context_from_exposure("BBRI.JK", "IDX", exposure, sectors)
    assert result["available"] is True
    assert result["ticker_weight_pct"] == 25
    assert result["sector_weight_pct"] == 50
    assert result["currency"] == "IDR"
    assert result["currency_weight_pct"] is None
    assert result["portfolio_currencies"] == ["IDR", "USD"]


def test_portfolio_snapshot_returns_unavailable_for_ticker_market_mismatch():
    exposure = pd.DataFrame([
        {"Ticker": "BBRI", "Market": "IDX", "Sector": "Banking", "Currency": "IDR", "Market Value": 100},
    ])
    result = build_portfolio_context_from_exposure("BBRI", "US", exposure)
    assert result["available"] is False


def test_portfolio_snapshot_ignores_invalid_values_and_never_merges_currency():
    exposure = pd.DataFrame([
        {"Ticker": "BBRI", "Market": "IDX", "Sector": "Banking", "Currency": "IDR", "Market Value": 100},
        {"Ticker": "BAD", "Market": "IDX", "Sector": "Banking", "Currency": "IDR", "Market Value": float("inf")},
        {"Ticker": "AAPL", "Market": "US", "Sector": "Technology", "Currency": "USD", "Market Value": 500},
    ])
    result = build_portfolio_context_from_exposure("BBRI", "IDX", exposure)
    assert result["available"] is True
    assert result["ticker_weight_pct"] == 100
    assert result["currency_weight_pct"] is None
    assert result["currency_portfolio_value"] == 100
