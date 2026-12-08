import pandas as pd
import pytest

from bank_cash_statement_reconciliation import normalize_bank_statement, reconcile_bank_cash_statement


def bank_rows():
    return pd.DataFrame([
        {"date":"2026-11-25","debit":100,"credit":0,"net_amount":-100,"reported_balance":900,
         "reference":"TRX-1","account_id":"ACC-1","currency":"IDR"},
        {"date":"2026-11-26","debit":0,"credit":250,"net_amount":250,"reported_balance":1150,
         "reference":"TRX-2","account_id":"ACC-1","currency":"IDR"},
    ])


def test_normalizes_indonesian_bank_statement_and_preserves_references():
    raw=("Tanggal;Keterangan;Debit;Kredit;Saldo;No Referensi;Nomor Rekening;Mata Uang\n"
         "25/11/2026;Pembelian;100,00;;900,00;TRX-1;ACC-1;IDR\n"
         "26/11/2026;Setoran;;250,00;1.150,00;TRX-2;ACC-1;IDR\n")
    result=normalize_bank_statement(raw,locale="id")
    assert result["row_count"]==2
    assert result["account_id"]=="ACC-1"
    assert result["currency"]=="IDR"
    assert result["rows"].iloc[0]["net_amount"]==-100
    assert result["rows"].iloc[1]["reported_balance"]==1150


def test_rejects_debit_and_credit_on_same_row():
    raw="date,debit,credit\n2026-11-25,100,200\n"
    with pytest.raises(ValueError,match="sama-sama"):
        normalize_bank_statement(raw,locale="en")


def test_rejects_duplicate_bank_references():
    raw=("date,debit,credit,reference\n"
         "2026-11-25,10,0,R1\n2026-11-26,0,10,R1\n")
    with pytest.raises(ValueError,match="duplikat"):
        normalize_bank_statement(raw,locale="en")


def test_bank_cash_reconciliation_checks_opening_running_and_closing_balances():
    events=[
        {"date":"2026-11-25","event_type":"BUY","amount":100,"ticker":"BBCA","quantity":1,"price":100},
        {"date":"2026-11-26","event_type":"DEPOSIT","amount":250},
    ]
    result=reconcile_bank_cash_statement(events,bank_rows(),opening_balance=1000,
        reported_closing_balance=1150,ledger_account_id="ACC-1",bank_account_id="ACC-1",
        ledger_currency="IDR",bank_currency="IDR")
    assert result["status"]=="COMPARABLE"
    assert result["account_verified"] is True
    assert result["calculated_closing_balance"]==1150
    assert result["closing_status"]=="MATCH"
    assert result["matched_count"]==2
    assert result["unmatched_bank_count"]==0
    assert result["read_only"] is True


def test_account_mismatch_blocks_matching():
    result=reconcile_bank_cash_statement([],bank_rows(),opening_balance=1000,
        ledger_account_id="ACC-1",bank_account_id="ACC-2",
        ledger_currency="IDR",bank_currency="IDR")
    assert result["status"]=="ACCOUNT_MISMATCH"
    assert result["matched_count"]==0
    assert result["unmatched_bank_count"]==0


def test_one_sided_account_identity_also_blocks_matching():
    result=reconcile_bank_cash_statement([],bank_rows(),opening_balance=1000,
        ledger_account_id="ACC-1",bank_account_id="",
        ledger_currency="IDR",bank_currency="IDR")
    assert result["status"]=="ACCOUNT_ID_UNVERIFIED"


def test_currency_mismatch_blocks_matching():
    result=reconcile_bank_cash_statement([],bank_rows(),opening_balance=1000,
        ledger_account_id="ACC-1",bank_account_id="ACC-1",
        ledger_currency="IDR",bank_currency="USD")
    assert result["status"]=="CURRENCY_MISMATCH"
    assert result["matched_count"]==0


def test_detects_running_and_closing_balance_exceptions():
    rows=bank_rows()
    rows.loc[1,"reported_balance"]=1200
    result=reconcile_bank_cash_statement([],rows,opening_balance=1000,reported_closing_balance=1200)
    assert result["running_balance_exception_count"]==1
    assert result["closing_status"]=="CLOSING_BALANCE_MISMATCH"
    assert result["closing_difference"]==50


@pytest.mark.parametrize("value",[-1,float("nan"),float("inf"),True])
def test_rejects_invalid_opening_balance(value):
    with pytest.raises(ValueError):
        reconcile_bank_cash_statement([],bank_rows(),opening_balance=value)


def test_rejects_invalid_date_tolerance():
    with pytest.raises(ValueError,match="date_tolerance_days"):
        reconcile_bank_cash_statement([],bank_rows(),opening_balance=0,date_tolerance_days=1.5)


def test_statement_with_multiple_accounts_or_currencies_is_rejected():
    rows=bank_rows()
    rows.loc[1,"account_id"]="ACC-2"
    with pytest.raises(ValueError,match="satu rekening"):
        normalize_bank_statement(rows)


def test_ambiguous_bank_candidates_are_not_matched_arbitrarily():
    rows = pd.DataFrame([
        {"date":"2026-11-25","debit":100,"credit":0,"net_amount":-100,"reference":"R1"},
        {"date":"2026-11-25","debit":100,"credit":0,"net_amount":-100,"reference":"R2"},
    ])
    events = [{"date":"2026-11-25","event_type":"BUY","amount":100,"ticker":"BBCA","quantity":1,"price":100}]
    rows["account_id"] = "ACC-1"
    rows["currency"] = "IDR"
    result = reconcile_bank_cash_statement(events, rows, opening_balance=1000,
                                           date_tolerance_days=0, ledger_account_id="ACC-1",
                                           bank_account_id="ACC-1", ledger_currency="IDR",
                                           bank_currency="IDR")
    assert result["matched_count"] == 0
    assert result["ambiguous_match_count"] == 1
    assert result["unmatched_bank_count"] == 2
    assert result["matches"].iloc[0]["status"] == "AMBIGUOUS_MATCH"


def test_multiple_ledger_events_competing_for_one_bank_row_are_ambiguous():
    events = [
        {"date":"2026-11-25","event_type":"BUY","amount":100,"ticker":"BBCA","quantity":1,"price":100},
        {"date":"2026-11-25","event_type":"FEE","amount":100,"ticker":"BBRI"},
    ]
    rows = pd.DataFrame([
        {"date":"2026-11-25","debit":100,"credit":0,"net_amount":-100,"reference":"R1"},
    ])
    rows["account_id"] = "ACC-1"
    rows["currency"] = "IDR"
    result = reconcile_bank_cash_statement(events, rows, opening_balance=1000,
                                           date_tolerance_days=0, ledger_account_id="ACC-1",
                                           bank_account_id="ACC-1", ledger_currency="IDR",
                                           bank_currency="IDR")
    assert result["matched_count"] == 0
    assert result["ambiguous_match_count"] == 2
    assert set(result["matches"]["status"]) == {"AMBIGUOUS_MATCH"}


def test_one_sided_currency_identity_blocks_cash_matching():
    result = reconcile_bank_cash_statement([], bank_rows(), opening_balance=1000,
                                           ledger_account_id="ACC-1", bank_account_id="ACC-1",
                                           bank_currency="IDR")
    assert result["status"] == "CURRENCY_UNVERIFIED"
    assert result["currency_verified"] is False
    assert result["matched_count"] == 0


def test_empty_generator_and_iso_date_parse_without_dayfirst_warning():
    events = (item for item in [])
    result = reconcile_bank_cash_statement(events, bank_rows(), opening_balance=1000,
                                           date_tolerance_days=0)
    assert result["matched_count"] == 0
