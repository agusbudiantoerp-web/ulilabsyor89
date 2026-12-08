import pandas as pd

from corporate_action_position_bridge import explain_split_related_position_differences


def snapshot(*, comparable=True, account_verified=True, broker_shares=200):
    return {
        "comparable": comparable,
        "account_verified": account_verified,
        "ledger_as_of_date": "2026-11-30",
        "broker_as_of_date": "2026-12-10",
        "details": pd.DataFrame([{
            "item_type": "HOLDING", "ticker": "BBCA",
            "ledger_balance": 100.0, "broker_balance": broker_shares,
            "difference": broker_shares - 100.0, "status": "QUANTITY_MISMATCH",
        }]),
    }


def split_event(*, status="CONFIRMED", ratio=2.0, retrieved_at="2026-12-09", source="Issuer filing"):
    return [{
        "ticker": "BBCA", "event_type": "STOCK_SPLIT", "event_date": "2026-12-05",
        "status": status, "source": source, "retrieved_at": retrieved_at,
        "split_ratio": ratio,
    }]


def test_confirmed_split_explains_snapshot_quantity_difference():
    result = explain_split_related_position_differences(snapshot(), split_event())
    row = result["details"].iloc[0]
    assert row["combined_split_ratio"] == 2.0
    assert row["theoretical_shares_after_split"] == 200.0
    assert row["residual_shares_difference"] == 0.0
    assert row["status"] == "SPLIT_QUANTITY_EXPLAINS_DIFFERENCE"
    assert result["explained_count"] == 1
    assert result["read_only"] is True


def test_split_ratio_does_not_hide_residual_quantity_difference():
    result = explain_split_related_position_differences(
        snapshot(broker_shares=205), split_event()
    )
    row = result["details"].iloc[0]
    assert row["residual_shares_difference"] == 5.0
    assert row["status"] == "SPLIT_PRESENT — RESIDUAL DIFFERENCE"
    assert result["review_count"] == 1


def test_unconfirmed_split_is_not_used_as_explanation():
    result = explain_split_related_position_differences(
        snapshot(), split_event(status="ESTIMATED")
    )
    assert result["details"].iloc[0]["status"] == "SPLIT_EVENT NOT VERIFIED"
    assert pd.isna(result["details"].iloc[0]["combined_split_ratio"])


def test_split_outside_snapshot_window_is_not_used():
    events = split_event()
    events[0]["event_date"] = "2026-11-20"
    result = explain_split_related_position_differences(snapshot(), events)
    assert result["details"].iloc[0]["status"] == "NO_CONFIRMED_SPLIT_IN_DATE_WINDOW"


def test_account_identity_must_be_verified_before_split_bridge():
    result = explain_split_related_position_differences(
        snapshot(account_verified=False), split_event()
    )
    assert result["status"] == "BLOCKED — SNAPSHOT IDENTITY NOT VERIFIED"
    assert result["details"].empty


def test_snapshot_must_be_comparable_before_split_bridge():
    result = explain_split_related_position_differences(
        snapshot(comparable=False), split_event()
    )
    assert result["status"] == "BLOCKED — SNAPSHOT IDENTITY NOT VERIFIED"


def test_conflicting_duplicate_split_is_not_used():
    events = split_event() + [dict(split_event()[0], split_ratio=3.0, source="Second issuer source")]
    result = explain_split_related_position_differences(snapshot(), events)
    assert result["details"].iloc[0]["status"] == "SPLIT_EVENT NOT VERIFIED"


def test_same_snapshot_date_has_no_intervening_split_window():
    data = snapshot()
    data["broker_as_of_date"] = data["ledger_as_of_date"]
    result = explain_split_related_position_differences(data, split_event())
    assert result["status"] == "NO INTERVENING CORPORATE ACTION WINDOW"



def test_empty_corporate_action_calendar_is_a_safe_no_evidence_result():
    result = explain_split_related_position_differences(snapshot(), [])
    assert result["status"] == "NO CORPORATE ACTION EVIDENCE"
    assert result["details"].empty
    assert result["explained_count"] == 0
