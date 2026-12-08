import pandas as pd

from portfolio_reconciliation_intelligence import (
    build_portfolio_reconciliation_intelligence,
)


def frame(statuses, **extra):
    data = {"status": statuses}
    for key, values in extra.items():
        data[key] = values
    return pd.DataFrame(data)


def test_empty_and_missing_sources_are_safe_and_explicit():
    result = build_portfolio_reconciliation_intelligence()
    assert result["status"] == "NO RECONCILIATION EVIDENCE PROVIDED"
    assert result["evidence_row_count"] == 0
    assert result["exception_count"] == 0
    assert set(result["source_summary"]["status"]) == {"NOT PROVIDED"}
    assert result["read_only"] is True


def test_all_empty_source_frames_are_safe():
    result = build_portfolio_reconciliation_intelligence(
        broker_statement={"details": pd.DataFrame()},
        bank_cash={"matches": pd.DataFrame()},
        settlement_batches={"batches": pd.DataFrame()},
    )
    assert result["evidence_row_count"] == 0
    assert result["source_count"] == 3


def test_identity_and_comparability_failures_are_blockers():
    result = build_portfolio_reconciliation_intelligence(
        bank_cash=frame(["ACCOUNT_ID_UNVERIFIED", "CURRENCY_UNVERIFIED"]),
        snapshot=frame(["NOT_COMPARABLE"]),
    )
    assert result["priority_counts"]["BLOCKER"] == 3
    assert result["status"] == "BLOCKED — IDENTITY OR COMPARABILITY REVIEW"


def test_ambiguous_duplicate_and_mismatch_rows_are_prioritized():
    result = build_portfolio_reconciliation_intelligence(
        broker_bank_linkage=frame(["AMBIGUOUS_REFERENCE", "IDENTITY_MISMATCH"]),
        settlement_batches=frame(["SETTLEMENT_AMOUNT_MISMATCH"]),
    )
    assert result["priority_counts"]["CRITICAL"] == 1
    assert result["priority_counts"]["BLOCKER"] == 1
    assert result["priority_counts"]["WARNING"] == 1
    assert result["exception_count"] == 3


def test_matched_rows_are_not_counted_as_open_exceptions():
    result = build_portfolio_reconciliation_intelligence(
        settlement_batches=frame(["MATCHED_REFERENCE_AMOUNT_DATE"]),
        broker_bank_linkage=frame(["REFERENCE_LINKED — NOT BROKER CONFIRMED"]),
    )
    assert result["priority_counts"]["MATCHED"] == 2
    assert result["exception_count"] == 0
    assert result["status"] == "EVIDENCE AVAILABLE — NO OPEN EXCEPTIONS IN PROVIDED ROWS"


def test_mixed_currency_rows_remain_separate_without_fx_or_amount_sum():
    source = pd.DataFrame([
        {"status": "MATCH", "currency": "IDR", "account_id": "A-1", "amount": 1000},
        {"status": "MATCH", "currency": "USD", "account_id": "A-2", "amount": 10},
    ])
    result = build_portfolio_reconciliation_intelligence(bank_cash=source)
    register = result["exception_register"]
    assert set(register["currency"]) == {"IDR", "USD"}
    assert "amount" not in register.columns
    assert result["cross_currency_arithmetic"] is False


def test_source_layers_are_not_deduplicated_or_claimed_as_unique_transactions():
    detail = frame(["MATCH", "MATCH"])
    result = build_portfolio_reconciliation_intelligence(
        broker_statement={"details": detail},
        bank_cash={"matches": detail.copy()},
    )
    assert result["evidence_row_count"] == 4
    assert result["exception_count"] == 0
    assert any("jumlah baris bukan jumlah transaksi unik" in note for note in result["limitations"])


def test_result_preserves_identity_and_source_evidence_fields():
    detail = pd.DataFrame([{
        "status": "IDENTITY_UNVERIFIED",
        "ticker": "BBRI",
        "account_id": "ACC-1",
        "currency": "IDR",
        "settlement_reference": "SET-9",
        "source_evidence": "broker-statement.csv row 4",
    }])
    result = build_portfolio_reconciliation_intelligence(settlement_batches={"batches": detail})
    row = result["exception_register"].iloc[0]
    assert row["ticker"] == "BBRI"
    assert row["account_id"] == "ACC-1"
    assert row["currency"] == "IDR"
    assert row["settlement_reference"] == "SET-9"
    assert row["source_evidence"] == "broker-statement.csv row 4"
    assert result["automatic_ledger_mutation"] is False
