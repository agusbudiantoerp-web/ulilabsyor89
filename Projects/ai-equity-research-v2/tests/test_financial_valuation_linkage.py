import pytest

from financial_valuation_linkage import build_financial_valuation_linkage


HASH = "a" * 64


def packet(**overrides):
    base = {
        "document_sha256": HASH, "ticker": "BBRI", "market": "IDX",
        "currency": "IDR", "unit": "millions",
        "verification_status": "REVIEW REQUIRED",
        "approved_fields": {"revenue": {"reported_value": 100}},
    }
    return base | overrides


def quality(**overrides):
    return {
        "current_document_sha256": HASH, "score": 82.5,
        "coverage_pct": 75, "rating": "GOOD",
    } | overrides


def reverse(**overrides):
    return {
        "symbol": "BBRI", "market": "IDX",
        "model_currency": "IDR", "quote_currency": "IDR",
        "fx_rate_quote_per_model": 1,
        "implied_price": 5000, "market_price": 4500,
        "enterprise_value": 100000, "target_equity_value": 90000,
        "implied_fcf_growth_pct": 8.2,
    } | overrides


def test_linkage_requires_document_identity_and_preserves_review_status():
    result = build_financial_valuation_linkage(packet(), quality())
    assert result["identity_available"] is True
    assert result["quality_linked"] is True
    assert result["quality_score"] == 82.5
    assert result["verification_status"] == "REVIEW REQUIRED"
    assert result["selected_pdf_field_count"] == 1


def test_stale_quality_assessment_is_not_reused():
    result = build_financial_valuation_linkage(packet(), quality(current_document_sha256="b" * 64))
    assert result["quality_linked"] is False
    assert result["quality_score"] is None


def test_valuation_is_linked_only_for_matching_ticker_and_market():
    result = build_financial_valuation_linkage(packet(), quality(), reverse())
    assert result["valuation_identity_match"] is True
    assert result["valuation_summary"]["implied_price"] == 5000
    mismatch = build_financial_valuation_linkage(packet(), quality(), reverse(symbol="BBCA"))
    assert mismatch["valuation_identity_match"] is False
    assert mismatch["valuation_summary"] is None


def test_currency_difference_is_flagged_without_conversion():
    result = build_financial_valuation_linkage(
        packet(currency="USD"), quality(), reverse(model_currency="IDR", quote_currency="IDR")
    )
    gate = next(x for x in result["gates"] if x["gate"] == "Financial statement / DCF model currency")
    assert gate["status"] == "CURRENCY DIFFERENCE"
    assert result["valuation_summary"]["currency_match_with_statement"] is False


def test_fx_bridge_requires_positive_rate_or_one_for_same_currency():
    bad = build_financial_valuation_linkage(packet(), quality(), reverse(fx_rate_quote_per_model=0))
    assert bad["valuation_summary"]["fx_bridge_available"] is False
    good = build_financial_valuation_linkage(
        packet(currency="USD"), quality(),
        reverse(model_currency="USD", quote_currency="IDR", fx_rate_quote_per_model=16000),
    )
    assert good["valuation_summary"]["fx_bridge_available"] is True


def test_dcf_reconciliation_requires_both_company_models():
    multistage = {"available": True, "ticker": "BBRI", "market": "IDX"}
    reconciliation = {"enterprise_value_gap_pct": 4.2}
    result = build_financial_valuation_linkage(
        packet(), quality(), reverse(), multistage, reconciliation
    )
    assert result["multistage_identity_match"] is True
    assert result["dcf_reconciliation_available"] is True
    assert result["dcf_reconciliation"]["enterprise_value_gap_pct"] == 4.2


def test_invalid_packet_hash_blocks_linkage():
    result = build_financial_valuation_linkage(packet(document_sha256="invalid"), quality())
    assert result["identity_available"] is False
    assert result["quality_linked"] is False


def test_boolean_numeric_valuation_is_not_exposed():
    result = build_financial_valuation_linkage(packet(), quality(), reverse(implied_price=True))
    assert result["valuation_summary"]["implied_price"] is None


def test_peer_valuation_links_only_when_ticker_and_currency_match():
    peers = {
        "industry": "Banks", "currency": "IDR",
        "records": [
            {"ticker": "BBRI", "pe_ttm": 10, "pb": 1.2},
            {"ticker": "BBCA", "pe_ttm": 15, "pb": 2.0},
        ],
        "metrics": {
            "pe_ttm": {"median": 12.5},
            "pb": {"median": 1.6},
        },
    }
    linked = build_financial_valuation_linkage(
        packet(), quality(), peer_comparison=peers, peer_selected_ticker="BBRI"
    )
    assert linked["peer_comparison_linked"] is True
    assert linked["peer_comparison_summary"]["ticker"] == "BBRI"
    not_linked = build_financial_valuation_linkage(
        packet(), quality(), peer_comparison=peers, peer_selected_ticker="BBCA"
    )
    assert not_linked["peer_comparison_linked"] is False


def test_peer_valuation_currency_mismatch_is_not_linked():
    peers = {
        "industry": "Banks", "currency": "USD",
        "records": [{"ticker": "BBRI", "pe_ttm": 10}],
        "metrics": {"pe_ttm": {"median": 10}},
    }
    result = build_financial_valuation_linkage(
        packet(), quality(), peer_comparison=peers, peer_selected_ticker="BBRI"
    )
    assert result["peer_comparison_linked"] is False
    gate = next(x for x in result["gates"] if x["gate"] == "Peer valuation identity and reporting currency")
    assert gate["status"] == "CURRENCY DIFFERENCE"
