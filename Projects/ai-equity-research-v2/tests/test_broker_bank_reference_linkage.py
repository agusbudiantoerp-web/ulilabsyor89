import pandas as pd

from broker_bank_reference_linkage import link_bank_references_to_broker


def test_exact_bank_reference_links_to_broker_settlement_reference():
    bank = pd.DataFrame([{
        "date": "2026-11-25", "description": "Settlement BBCA", "net_amount": -100,
        "reference": "SET-001", "account_id": "ACC-1", "currency": "IDR",
    }])
    broker = pd.DataFrame([{
        "event_type": "BUY", "ticker": "BBCA", "broker_broker_order_id": "ORD-9",
        "broker_settlement_reference": "SET-001", "broker_account_id": "ACC-1",
        "broker_currency": "IDR",
    }])
    result = link_bank_references_to_broker(bank, broker)
    assert result["linked_count"] == 1
    assert result["details"].iloc[0]["status"] == "REFERENCE_LINKED — NOT BROKER CONFIRMED"


def test_duplicate_broker_reference_is_ambiguous():
    bank = pd.DataFrame([{"reference": "SET-001", "net_amount": -100}])
    broker = pd.DataFrame([
        {"broker_settlement_reference": "SET-001", "broker_ticker": "BBCA"},
        {"broker_broker_order_id": "SET-001", "broker_ticker": "BBRI"},
    ])
    result = link_bank_references_to_broker(bank, broker)
    assert result["ambiguous_count"] == 1
    assert result["linked_count"] == 0


def test_reference_link_is_blocked_when_account_or_currency_identity_is_one_sided():
    bank = pd.DataFrame([{"reference": "SET-001", "account_id": "ACC-1",
                          "currency": "IDR", "net_amount": -100}])
    broker = pd.DataFrame([{"broker_settlement_reference": "SET-001",
                            "broker_account_id": "", "broker_currency": "IDR"}])
    result = link_bank_references_to_broker(bank, broker)
    assert result["details"].iloc[0]["status"] == "IDENTITY_UNVERIFIED"
    assert result["linked_count"] == 0


def test_reference_link_rejects_account_and_currency_mismatch():
    bank = pd.DataFrame([{"reference": "SET-001", "account_id": "ACC-1",
                          "currency": "IDR", "net_amount": -100}])
    broker = pd.DataFrame([{"broker_settlement_reference": "SET-001",
                            "broker_account_id": "ACC-2", "broker_currency": "USD"}])
    result = link_bank_references_to_broker(bank, broker)
    assert result["details"].iloc[0]["status"] == "IDENTITY_MISMATCH"
    assert result["linked_count"] == 0


def test_missing_or_nonshared_references_are_not_linked():
    bank = pd.DataFrame([
        {"reference": "", "net_amount": -10},
        {"reference": "BANK-ONLY", "net_amount": -20},
    ])
    result = link_bank_references_to_broker(bank, pd.DataFrame())
    assert result["unlinked_count"] == 2
    assert set(result["details"]["status"]) == {"BANK_REFERENCE_MISSING", "NO_SHARED_REFERENCE"}


def test_empty_bank_rows_are_safe():
    result = link_bank_references_to_broker(pd.DataFrame(), pd.DataFrame())
    assert result["status"] == "NO_BANK_ROWS"
    assert result["linked_count"] == 0

def test_reference_match_without_bilateral_account_and_currency_is_unverified():
    bank = pd.DataFrame([{"reference": "SET-001", "net_amount": -100}])
    broker = pd.DataFrame([{"broker_settlement_reference": "SET-001"}])
    result = link_bank_references_to_broker(bank, broker)
    assert result["details"].iloc[0]["status"] == "IDENTITY_UNVERIFIED"
    assert result["linked_count"] == 0
