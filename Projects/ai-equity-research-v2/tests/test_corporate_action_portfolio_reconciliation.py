import pandas as pd
import pytest

from corporate_action_portfolio_reconciliation import (
    build_corporate_action_portfolio_reconciliation,
)


def _events():
    common = {
        "ticker": "BBCA", "status": "CONFIRMED",
        "source": "Issuer filing", "retrieved_at": "2026-12-01T00:00:00Z",
    }
    return [
        {**common, "event_type": "DIVIDEND_DECLARATION", "event_date": "2026-12-01",
         "amount": 100, "currency": "IDR"},
        {**common, "event_type": "EX_DIVIDEND", "event_date": "2026-12-10"},
        {**common, "event_type": "RECORD_DATE", "event_date": "2026-12-12"},
        {**common, "event_type": "PAY_DATE", "event_date": "2026-12-20"},
        {**common, "event_type": "RIGHTS_ISSUE", "event_date": "2026-12-12",
         "rights_ratio": 0.5, "subscription_price": 500, "currency": "IDR"},
    ]


def _portfolio():
    return [
        {"date": "2026-12-01", "event_type": "BUY", "amount": 10000,
         "ticker": "BBCA", "quantity": 100, "price": 100},
    ]


def test_reconciliation_matches_actual_dividend_by_ticker_and_pay_date_only():
    events = _portfolio() + [
        {"date": "2026-12-20", "event_type": "DIVIDEND", "amount": 9000, "ticker": "BBCA"}
    ]
    result = build_corporate_action_portfolio_reconciliation(
        events, _events(), as_of="2026-12-21"
    )
    row = result["dividend_reconciliation"].iloc[0]
    assert row["matching_dividend_events"] == 1
    assert row["ledger_dividend_amount"] == pytest.approx(9000)
    assert row["status"] == "CASH RECEIPT RECORDED — AMOUNT NOT RECONCILED"
    assert row["ledger_currency"] == "NOT STORED PER EVENT"


def test_reconciliation_marks_future_pay_date_without_creating_cash_event():
    result = build_corporate_action_portfolio_reconciliation(
        _portfolio(), _events(), as_of="2026-12-15"
    )
    row = result["dividend_reconciliation"].iloc[0]
    assert row["status"] == "PAYMENT NOT YET DUE"
    assert row["matching_dividend_events"] == 0
    assert result["rights_entitlements"].iloc[0]["reconciliation_status"].startswith("ESTIMATE ONLY")
    assert len(result["rights_entitlements"]) == 1


def test_reconciliation_reports_missing_past_receipt_without_assuming_zero_entitlement():
    result = build_corporate_action_portfolio_reconciliation(
        _portfolio(), _events(), as_of="2026-12-25"
    )
    row = result["dividend_reconciliation"].iloc[0]
    assert row["status"] == "RECEIPT NOT RECORDED IN LEDGER"
    assert row["gross_entitlement_estimate"] == pytest.approx(10000)


def test_reconciliation_rejects_invalid_as_of_date():
    with pytest.raises(ValueError, match="Tanggal as_of"):
        build_corporate_action_portfolio_reconciliation(
            _portfolio(), _events(), as_of="not-a-date"
        )


def test_reconciliation_does_not_infer_dividend_or_rights_without_position_history():
    result = build_corporate_action_portfolio_reconciliation(
        [], _events(), as_of="2026-12-25"
    )
    assert result["dividend_reconciliation"].empty
    assert result["rights_entitlements"].empty
    assert result["status"] == "NO COMPLETE CONFIRMED ENTITLEMENT"
