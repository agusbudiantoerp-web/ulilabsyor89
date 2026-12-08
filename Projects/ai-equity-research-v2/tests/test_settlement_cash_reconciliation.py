import pandas as pd
import pytest

from settlement_cash_reconciliation import reconcile_settlement_cash


def test_buy_changes_trade_date_positions_and_reserves_cash_until_settlement():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-02", "event_type": "BUY", "amount": 600, "ticker": "BBCA",
             "quantity": 6, "price": 100, "settlement_date": "2026-01-04"},
        ],
        as_of_date="2026-01-03",
    )
    assert result["settled_cash"] == pytest.approx(1000)
    assert result["available_cash"] == pytest.approx(400)
    assert result["unsettled_payables"] == pytest.approx(600)
    assert result["unsettled_receivables"] == pytest.approx(0)
    assert result["positions"]["BBCA"] == pytest.approx(6)
    assert len(result["pending_settlements"]) == 1
    assert result["status"] == "PENDING SETTLEMENTS — REVIEW REQUIRED"


def test_buy_settlement_reduces_settled_cash_and_clears_payable():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-02", "event_type": "BUY", "amount": 600, "ticker": "BBCA",
             "quantity": 6, "price": 100, "settlement_date": "2026-01-03"},
        ],
        as_of_date="2026-01-03",
    )
    assert result["settled_cash"] == pytest.approx(400)
    assert result["available_cash"] == pytest.approx(400)
    assert result["unsettled_payables"] == pytest.approx(0)
    assert result["pending_settlements"].empty
    assert result["status"] == "SETTLED — NO PENDING TRADES"


def test_sell_proceeds_remain_receivable_until_explicit_settlement_date():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "SELL", "amount": 500, "ticker": "BBCA",
             "quantity": 5, "price": 100, "settlement_date": "2026-01-04"},
        ],
        as_of_date="2026-01-02",
        initial_positions={"BBCA": 5},
    )
    assert result["settled_cash"] == pytest.approx(0)
    assert result["available_cash"] == pytest.approx(0)
    assert result["unsettled_receivables"] == pytest.approx(500)
    assert result["positions"] == {}
    assert result["net_cash_including_pending"] == pytest.approx(500)
    assert result["pending_settlements"].iloc[0]["event_type"] == "SELL"


def test_sell_receivable_becomes_settled_cash_on_due_date():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "SELL", "amount": 500, "ticker": "BBCA",
             "quantity": 5, "price": 100, "settlement_date": "2026-01-03"},
        ],
        as_of_date="2026-01-03",
        initial_positions={"BBCA": 5},
    )
    assert result["settled_cash"] == pytest.approx(500)
    assert result["unsettled_receivables"] == pytest.approx(0)
    assert result["pending_settlements"].empty


def test_cash_fees_taxes_and_dividend_follow_recorded_event_dates():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-02", "event_type": "DIVIDEND", "amount": 50, "ticker": "BBCA"},
            {"date": "2026-01-02", "event_type": "FEE", "amount": 10},
            {"date": "2026-01-02", "event_type": "TAX", "amount": 5},
        ],
        as_of_date="2026-01-02",
    )
    assert result["settled_cash"] == pytest.approx(1035)
    assert result["available_cash"] == pytest.approx(1035)


def test_as_of_date_keeps_future_events_out_of_reconstruction():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-04", "event_type": "DEPOSIT", "amount": 500},
        ],
        as_of_date="2026-01-02",
    )
    assert result["settled_cash"] == pytest.approx(1000)
    assert result["event_count"] == 1


def test_pending_settlement_is_not_assumed_paid_when_as_of_before_due_date():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-02", "event_type": "BUY", "amount": 600, "ticker": "BBCA",
             "quantity": 6, "price": 100, "settlement_date": "2026-01-10"},
        ],
        as_of_date="2026-01-05",
    )
    assert result["unsettled_payables"] == pytest.approx(600)
    assert result["settled_cash"] == pytest.approx(1000)
    assert result["pending_settlements"].iloc[0]["settlement_date"] == pd.Timestamp("2026-01-10")


@pytest.mark.parametrize("bad_date", ["not-a-date", 12345, True, None])
def test_invalid_as_of_date_is_rejected(bad_date):
    with pytest.raises(ValueError, match="As-of date"):
        reconcile_settlement_cash([], as_of_date=bad_date)


def test_invalid_settlement_date_and_cash_shortfall_are_rejected():
    with pytest.raises(ValueError, match="Settlement date"):
        reconcile_settlement_cash(
            [{"date": "2026-01-01", "event_type": "BUY", "amount": 100, "ticker": "BBCA",
              "quantity": 1, "price": 100, "settlement_date": "bad"}],
            as_of_date="2026-01-02", initial_cash=100,
        )
    with pytest.raises(ValueError, match="Cash tersedia tidak cukup"):
        reconcile_settlement_cash(
            [{"date": "2026-01-01", "event_type": "BUY", "amount": 100, "ticker": "BBCA",
              "quantity": 1, "price": 100, "settlement_date": "2026-01-03"}],
            as_of_date="2026-01-02", initial_cash=50,
        )


def test_opening_only_and_read_only_contract():
    result = reconcile_settlement_cash([], as_of_date="2026-01-02", initial_cash=250,
                                       initial_positions={"BBCA": 2})
    assert result["settled_cash"] == pytest.approx(250)
    assert result["positions"] == {"BBCA": 2}
    assert result["read_only"] is True



def test_missing_buy_settlement_date_remains_reserved_and_unverified():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-02", "event_type": "BUY", "amount": 600, "ticker": "BBCA",
             "quantity": 6, "price": 100},
        ],
        as_of_date="2026-01-03",
    )
    assert result["settled_cash"] == pytest.approx(1000)
    assert result["available_cash"] == pytest.approx(400)
    assert result["unsettled_payables"] == pytest.approx(600)
    assert result["pending_settlements"].iloc[0]["settlement_date"] is pd.NaT or pd.isna(
        result["pending_settlements"].iloc[0]["settlement_date"]
    )
    assert result["pending_settlements"].iloc[0]["settlement_status"] == "SETTLEMENT DATE NOT RECORDED"
    assert result["status"] == "SETTLEMENT DATE NOT RECORDED — REVIEW REQUIRED"


def test_missing_sell_settlement_date_does_not_inflate_available_cash():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "SELL", "amount": 500, "ticker": "BBCA",
             "quantity": 5, "price": 100},
        ],
        as_of_date="2026-01-02",
        initial_positions={"BBCA": 5},
    )
    assert result["settled_cash"] == pytest.approx(0)
    assert result["available_cash"] == pytest.approx(0)
    assert result["unsettled_receivables"] == pytest.approx(500)
    assert result["net_cash_including_pending"] == pytest.approx(500)
    assert result["pending_settlements"].iloc[0]["settlement_status"] == "SETTLEMENT DATE NOT RECORDED"


def test_explicit_same_day_settlement_is_counted_as_settled():
    result = reconcile_settlement_cash(
        [
            {"date": "2026-01-01", "event_type": "DEPOSIT", "amount": 1000},
            {"date": "2026-01-02", "event_type": "BUY", "amount": 600, "ticker": "BBCA",
             "quantity": 6, "price": 100, "settlement_date": "2026-01-02"},
        ],
        as_of_date="2026-01-02",
    )
    assert result["settled_cash"] == pytest.approx(400)
    assert result["available_cash"] == pytest.approx(400)
    assert result["pending_settlements"].empty
    assert result["status"] == "SETTLED — NO PENDING TRADES"
