from executive_investment_intelligence import build_executive_investment_intelligence


def _portfolio():
    return {
        "review_status": "REVIEW AVAILABLE",
        "as_of_date": "2026-12-08",
        "position_exposure": [
            {"ticker": "BBRI", "market": "IDX", "currency": "IDR",
             "market_value": 250, "weight_within_currency_pct": 25},
            {"ticker": "AAPL", "market": "US", "currency": "USD",
             "market_value": 1000, "weight_within_currency_pct": 100},
        ],
    }


def _valuation(**overrides):
    return {
        "ticker": "BBRI", "market": "IDX", "identity_available": True,
        "quality_linked": True, "valuation_identity_match": True,
        "peer_comparison_linked": True,
    } | overrides


def _thesis(**overrides):
    return {"ticker": "BBRI", "market": "IDX", "status": "ACTIVE"} | overrides


def _support(**overrides):
    return {
        "ticker": "BBRI", "market": "IDX",
        "decision_status": "READY FOR GOVERNANCE REVIEW",
        "gates": [{"gate": "Independent thesis review", "status": "APPROVED"}],
    } | overrides


def test_executive_intelligence_links_same_company_across_all_domains():
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(), _thesis(), _support()
    )
    assert result["status"] == "ALL LINKS AVAILABLE — GOVERNANCE MONITORING"
    assert result["valuation_identity_match"] is True
    assert result["quality_linked"] is True
    assert result["dcf_linked"] is True
    assert result["peer_linked"] is True
    assert result["thesis_approved"] is True
    assert result["portfolio_position_match"] is True
    assert result["matched_positions"][0]["currency"] == "IDR"


def test_executive_intelligence_rejects_valuation_identity_mismatch():
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(ticker="BBCA"), _thesis(), _support()
    )
    assert result["status"] == "IDENTITY MISMATCH — REVIEW REQUIRED"
    assert result["valuation_identity_match"] is False
    assert result["quality_linked"] is False
    assert result["dcf_linked"] is False
    assert result["peer_linked"] is False


def test_executive_intelligence_requires_current_thesis_review_approval():
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(), _thesis(), _support(
            gates=[{"gate": "Independent thesis review", "status": "NOT APPROVED"}]
        )
    )
    assert result["thesis_approved"] is False
    assert result["status"] == "PARTIAL LINKS — REVIEW REQUIRED"


def test_executive_intelligence_does_not_match_ticker_without_market_identity():
    portfolio = {"position_exposure": [
        {"ticker": "BBRI", "currency": "IDR", "market_value": 100}
    ]}
    result = build_executive_investment_intelligence(
        portfolio, _valuation(), _thesis(), _support()
    )
    assert result["portfolio_position_match"] is False


def test_executive_intelligence_reports_missing_inputs_without_inference():
    result = build_executive_investment_intelligence()
    assert result["status"] == "INSUFFICIENT IDENTITY DATA"
    assert result["ticker"] is None
    assert result["matched_positions"] == []
    assert result["valuation_identity_match"] is False



def test_executive_intelligence_includes_corporate_action_reconciliation_gate():
    corporate = {
        "status": "CORPORATE ACTIONS REVIEW AVAILABLE",
        "estimated_dividend_count": 2,
        "dividend_receipt_recorded_count": 1,
        "rights_estimate_count": 1,
    }
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(), _thesis(), _support(), corporate
    )
    gate = next(
        item for item in result["gates"]
        if item["gate"] == "Corporate actions / cash-flow reconciliation"
    )
    assert gate["status"] == "CORPORATE ACTIONS REVIEW AVAILABLE"
    assert result["corporate_action_review"]["rights_estimate_count"] == 1



def test_executive_intelligence_includes_broker_statement_reconciliation_gate():
    broker_review = {
        "status": "MATCHED — BROKER STATEMENT",
        "matched_count": 8,
        "mismatch_count": 0,
        "missing_in_broker_count": 0,
        "unexpected_in_broker_count": 0,
        "fee_event_count": 2,
        "tax_event_count": 1,
    }
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(), _thesis(), _support(), {},
        broker_review,
    )
    gate = next(
        item for item in result["gates"]
        if item["gate"] == "Broker statement / portfolio ledger"
    )
    assert gate["status"] == "MATCHED — BROKER STATEMENT"
    assert result["broker_statement_review"]["fee_event_count"] == 2
    assert result["broker_statement_review"]["tax_event_count"] == 1


def test_executive_intelligence_does_not_infer_broker_statement_match():
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(), _thesis(), _support(), {},
        {"status": "REVIEW REQUIRED — BROKER DIFFERENCES"},
    )
    gate = next(
        item for item in result["gates"]
        if item["gate"] == "Broker statement / portfolio ledger"
    )
    assert gate["status"] == "REVIEW REQUIRED — BROKER DIFFERENCES"



def test_executive_intelligence_includes_broker_cash_and_holdings_snapshot_gate():
    snapshot = {
        "status": "RECONCILED WITH EXCEPTIONS",
        "comparable": True,
        "ledger_currency": "IDR",
        "broker_currency": "IDR",
        "cash_difference": -12500,
        "exception_count": 1,
    }
    result = build_executive_investment_intelligence(
        _portfolio(), _valuation(), _thesis(), _support(), {},
        {}, snapshot,
    )
    gate = next(
        item for item in result["gates"]
        if item["gate"] == "Broker cash & holdings snapshot"
    )
    assert gate["status"] == "RECONCILED WITH EXCEPTIONS"
    assert result["broker_snapshot_review"]["cash_difference"] == -12500
    assert result["broker_snapshot_review"]["ledger_currency"] == "IDR"
