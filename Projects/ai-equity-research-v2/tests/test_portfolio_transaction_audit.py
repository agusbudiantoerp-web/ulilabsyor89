import pandas as pd
import pytest

from portfolio_transaction_audit import build_transaction_lifecycle_audit


def _events():
    return [
        {"id": "evt-buy-pending", "created_at": "2026-01-02T08:00:00Z",
         "date": "2026-01-02", "event_type": "BUY", "amount": 600,
         "ticker": "BBCA", "quantity": 6, "price": 100,
         "settlement_date": "2026-01-05"},
        {"id": "evt-sell-undated", "created_at": "2026-01-03T08:00:00Z",
         "date": "2026-01-03", "event_type": "SELL", "amount": 300,
         "ticker": "BBCA", "quantity": 3, "price": 100},
        {"id": "evt-dividend", "created_at": "2026-01-04T08:00:00Z",
         "date": "2026-01-04", "event_type": "DIVIDEND", "amount": 25,
         "ticker": "BBCA"},
        {"id": "evt-future", "created_at": "2026-01-10T08:00:00Z",
         "date": "2026-01-10", "event_type": "DEPOSIT", "amount": 1000},
    ]


def test_transaction_audit_distinguishes_pending_undated_and_future_rows():
    result = build_transaction_lifecycle_audit(_events(), as_of_date="2026-01-04")
    records = result["records"].set_index("event_id")
    assert records.loc["evt-buy-pending", "lifecycle_status"] == "PENDING SETTLEMENT"
    assert records.loc["evt-buy-pending", "days_to_settlement"] == 1
    assert records.loc["evt-sell-undated", "lifecycle_status"] == "SETTLEMENT DATE NOT RECORDED"
    assert records.loc["evt-dividend", "lifecycle_status"] == "LEDGER EVENT — NOT BROKER VERIFIED"
    assert records.loc["evt-future", "lifecycle_status"] == "FUTURE EVENT — EXCLUDED"
    assert result["event_count"] == 4
    assert result["read_only"] is True


def test_transaction_fingerprint_is_stable_and_sensitive_to_source_content():
    first = build_transaction_lifecycle_audit(_events(), as_of_date="2026-01-04")["records"]
    second = build_transaction_lifecycle_audit(_events(), as_of_date="2026-01-04")["records"]
    assert first["source_fingerprint"].tolist() == second["source_fingerprint"].tolist()
    changed = _events()
    changed[0]["amount"] = 601
    third = build_transaction_lifecycle_audit(changed, as_of_date="2026-01-04")["records"]
    assert first.iloc[0]["source_fingerprint"] != third.iloc[0]["source_fingerprint"]


def test_identical_rows_are_flagged_as_potential_duplicates_but_not_removed():
    row = _events()[0].copy()
    result = build_transaction_lifecycle_audit(
        [row, {**row, "id": "evt-copy"}], as_of_date="2026-01-04"
    )
    assert result["event_count"] == 2
    assert result["potential_duplicate_count"] == 2
    assert result["records"]["potential_duplicate"].all()


def test_audit_accepts_dataframe_from_owner_scoped_event_store():
    frame = pd.DataFrame(_events())
    result = build_transaction_lifecycle_audit(frame, as_of_date="2026-01-04")
    assert set(result["records"]["event_id"]) == {
        "evt-buy-pending", "evt-sell-undated", "evt-dividend", "evt-future",
    }


@pytest.mark.parametrize("bad_date", [None, True, 12345, "invalid"])
def test_transaction_audit_rejects_invalid_as_of_date(bad_date):
    with pytest.raises(ValueError, match="As-of date"):
        build_transaction_lifecycle_audit([], as_of_date=bad_date)


def test_empty_audit_register_is_safe_and_read_only():
    result = build_transaction_lifecycle_audit([], as_of_date="2026-01-04")
    assert result["records"].empty
    assert result["event_count"] == 0
    assert result["read_only"] is True
