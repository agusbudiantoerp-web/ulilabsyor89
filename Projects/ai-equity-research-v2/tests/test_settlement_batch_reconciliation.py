import pandas as pd

from settlement_batch_reconciliation import reconcile_settlement_batches


def bank_row(amount=-1012, reference="SET-1", date="2026-11-27"):
    return pd.DataFrame([{
        "date": date, "net_amount": amount, "reference": reference,
        "account_id": "ACC-1", "currency": "IDR",
    }])


def broker_rows(basis="GROSS"):
    return pd.DataFrame([
        {"date":"2026-11-25","event_type":"BUY","amount":1000,"ticker":"BBCA",
         "quantity":10,"price":100,"settlement_reference":"SET-1","account_id":"ACC-1",
         "currency":"IDR","settlement_date":"2026-11-27","amount_basis":basis},
        {"date":"2026-11-25","event_type":"FEE","amount":10,"ticker":"",
         "settlement_reference":"SET-1","account_id":"ACC-1","currency":"IDR",
         "settlement_date":"2026-11-27","amount_basis":"UNKNOWN"},
        {"date":"2026-11-25","event_type":"TAX","amount":2,"ticker":"",
         "settlement_reference":"SET-1","account_id":"ACC-1","currency":"IDR",
         "settlement_date":"2026-11-27","amount_basis":"UNKNOWN"},
    ])


def test_gross_trade_adds_explicit_fee_and_tax_once_to_settlement_batch():
    result = reconcile_settlement_batches(bank_row(), broker_rows("GROSS"))
    batch = result["batches"].iloc[0]
    assert batch["expected_net_cash"] == -1012
    assert batch["status"] == "MATCHED_REFERENCE_AMOUNT_DATE"
    assert batch["fee_tax_count"] == 2
    assert batch["event_count"] == 3
    assert result["matched_count"] == 1
    assert result["read_only"] is True


def test_net_trade_does_not_double_count_separate_fee_and_tax_rows():
    result = reconcile_settlement_batches(bank_row(amount=-1000), broker_rows("NET"))
    batch = result["batches"].iloc[0]
    assert batch["expected_net_cash"] == -1012
    assert batch["status"] == "MATCHED_REFERENCE_AMOUNT_DATE"


def test_unknown_or_mixed_trade_amount_basis_is_not_guessed():
    result = reconcile_settlement_batches(bank_row(), broker_rows("UNKNOWN"))
    assert result["batches"].iloc[0]["status"] == "AMOUNT_BASIS_UNVERIFIED"
    assert pd.isna(result["batches"].iloc[0]["expected_net_cash"])


def test_multiple_trades_with_same_settlement_reference_are_aggregated():
    rows = broker_rows("GROSS").iloc[[0]].copy()
    second = rows.copy()
    second["ticker"] = "BBRI"
    second["amount"] = 500
    second["quantity"] = 5
    combined = pd.concat([rows, second], ignore_index=True)
    bank = bank_row(amount=-1500)
    result = reconcile_settlement_batches(bank, combined)
    assert result["batches"].iloc[0]["event_count"] == 2
    assert result["batches"].iloc[0]["expected_net_cash"] == -1500
    assert result["matched_count"] == 1


def test_reference_account_currency_and_settlement_date_must_match():
    rows = broker_rows("GROSS")
    bank = bank_row()
    bank.loc[0, "account_id"] = "ACC-OTHER"
    result = reconcile_settlement_batches(bank, rows)
    assert result["batches"].iloc[0]["status"] == "NO_EXACT_BANK_REFERENCE_MATCH"
    assert result["matched_count"] == 0


def test_settlement_amount_mismatch_is_reported_not_adjusted():
    result = reconcile_settlement_batches(bank_row(amount=-999), broker_rows("GROSS"))
    assert result["batches"].iloc[0]["status"] == "SETTLEMENT_AMOUNT_MISMATCH"
    assert result["matched_count"] == 0


def test_missing_batch_identity_is_not_aggregated_or_matched():
    rows = broker_rows("GROSS")
    rows.loc[:, "settlement_reference"] = ""
    result = reconcile_settlement_batches(bank_row(), rows)
    assert result["batches"].iloc[0]["status"] == "BATCH_IDENTITY_INCOMPLETE"


def test_empty_inputs_are_safe():
    result = reconcile_settlement_batches(pd.DataFrame(), pd.DataFrame())
    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["matched_count"] == 0



def test_one_bank_movement_cannot_match_two_nearby_settlement_batches():
    rows = broker_rows("GROSS").iloc[[0]].copy()
    second = rows.copy()
    second["settlement_reference"] = "SET-1"
    second["settlement_date"] = "2026-11-28"
    second["ticker"] = "BBRI"
    second["amount"] = 1000
    combined = pd.concat([rows, second], ignore_index=True)
    result = reconcile_settlement_batches(
        bank_row(amount=-1000, date="2026-11-27"), combined,
        date_tolerance_days=1,
    )
    assert len(result["batches"]) == 2
    assert set(result["batches"]["status"]) == {"AMBIGUOUS_BATCH"}
    assert result["matched_count"] == 0
    assert result["ambiguous_count"] == 2
    assert result["unmatched_bank_count"] == 1
