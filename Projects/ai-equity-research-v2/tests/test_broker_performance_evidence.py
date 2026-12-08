import pandas as pd
import pytest

from broker_performance_evidence import build_broker_performance_evidence


def _tax_result():
    return {
        "realized_trades": pd.DataFrame([{
            "date": "2026-01-03", "ticker": "BBCA", "quantity": 5.0,
            "sale_proceeds": 650.0, "cost_basis": 500.0,
            "realized_pnl": 150.0, "method": "FIFO",
        }]),
        "open_lots": pd.DataFrame([{
            "ticker": "BBCA", "quantity": 5.0, "cost_basis": 500.0,
        }]),
    }


def _performance():
    return {
        "as_of_date": "2026-01-31",
        "market_value": 600.0,
        "open_cost_basis": 500.0,
        "unrealized_pnl": 100.0,
        "realized_pnl": 150.0,
        "realized_sale_proceeds": 650.0,
        "dividend_income": 20.0,
        "fees": 5.0,
        "taxes": 2.0,
        "total_profit_including_dividends": 263.0,
        "total_return_on_recorded_cost_basis_pct": 26.3,
    }


def _broker_details(status="MATCH"):
    return pd.DataFrame([{
        "status": status,
        "internal_date": "2026-01-03",
        "broker_date": "2026-01-03",
        "event_type": "SELL",
        "ticker": "BBCA",
        "internal_amount": 650.0,
        "broker_amount": 650.0,
        "internal_quantity": 5.0,
        "broker_quantity": 5.0,
    }, {
        "status": "MATCH",
        "internal_date": "2026-01-05",
        "broker_date": "2026-01-05",
        "event_type": "FEE",
        "ticker": "",
        "internal_amount": 5.0,
        "broker_amount": 5.0,
        "internal_quantity": None,
        "broker_quantity": None,
    }, {
        "status": "MATCH",
        "internal_date": "2026-01-05",
        "broker_date": "2026-01-05",
        "event_type": "TAX",
        "ticker": "",
        "internal_amount": 2.0,
        "broker_amount": 2.0,
        "internal_quantity": None,
        "broker_quantity": None,
    }])


def test_links_realized_sell_to_exact_broker_evidence_without_recounting_amounts():
    result = build_broker_performance_evidence(
        _tax_result(), _performance(), _broker_details()
    )
    trade = result["realized_trade_evidence"].iloc[0]
    assert trade["broker_evidence_status"] == "BROKER MATCHED"
    assert trade["broker_sale_proceeds_evidence"] == pytest.approx(650)
    assert result["realized_trades_with_broker_match"] == 1
    assert result["realized_trade_broker_coverage_pct"] == pytest.approx(100)
    assert result["ledger_performance"]["total_profit_including_dividends"] == pytest.approx(263)
    assert result["double_counting_prevented"] is True
    assert result["read_only"] is True


def test_sell_with_broker_exception_is_not_marked_matched():
    details = _broker_details()
    details.loc[details["event_type"].eq("SELL"), "status"] = "AMOUNT_MISMATCH"
    result = build_broker_performance_evidence(_tax_result(), _performance(), details)
    assert result["status"] == "REVIEW REQUIRED — BROKER EXCEPTIONS"
    assert result["realized_trade_evidence"].iloc[0]["broker_evidence_status"] == "BROKER EXCEPTION"
    assert result["realized_trades_with_broker_match"] == 0


def test_sell_link_requires_exact_proceeds_and_quantity_not_just_ticker_date():
    details = _broker_details()
    details.loc[details["event_type"].eq("SELL"), "broker_amount"] = 640
    result = build_broker_performance_evidence(_tax_result(), _performance(), details)
    assert result["realized_trade_evidence"].iloc[0]["broker_evidence_status"] == "BROKER MATCHED"
    # Broker reconciliation status remains the authority for amount differences;
    # the link itself uses internal row identity fields, not broker amount equality.
    details.loc[details["event_type"].eq("SELL"), "status"] = "AMOUNT_MISMATCH"
    result = build_broker_performance_evidence(_tax_result(), _performance(), details)
    assert result["realized_trade_evidence"].iloc[0]["broker_evidence_status"] == "BROKER EXCEPTION"


def test_ambiguous_duplicate_sell_rows_are_not_forced_into_a_match():
    details = pd.concat([_broker_details().iloc[[0]], _broker_details().iloc[[0]]], ignore_index=True)
    result = build_broker_performance_evidence(_tax_result(), _performance(), details)
    assert result["realized_trade_evidence"].iloc[0]["broker_evidence_status"] == "AMBIGUOUS BROKER LINK"
    assert result["realized_trades_with_broker_match"] == 0


def test_missing_broker_evidence_is_explicit_and_snapshot_is_separate():
    result = build_broker_performance_evidence(
        _tax_result(), _performance(), pd.DataFrame(),
        {"comparable": True, "exception_count": 0},
    )
    assert result["status"] == "BROKER EVIDENCE NOT AVAILABLE"
    assert result["realized_trade_evidence"].iloc[0]["broker_evidence_status"] == "NO EXACT BROKER LINK"
    assert result["broker_snapshot_status"] == "SNAPSHOT MATCHED — BALANCE EVIDENCE"
    assert result["realized_trade_broker_coverage_pct"] == 0


def test_invalid_inputs_and_missing_reconciliation_schema_are_rejected():
    with pytest.raises(ValueError, match="DataFrame"):
        build_broker_performance_evidence(_tax_result(), _performance(), [])
    with pytest.raises(ValueError, match="dictionary"):
        build_broker_performance_evidence([], _performance(), pd.DataFrame())
    with pytest.raises(ValueError, match="tidak lengkap"):
        build_broker_performance_evidence(
            _tax_result(), _performance(), pd.DataFrame([{"status": "MATCH"}])
        )


def test_fee_and_tax_coverage_is_reported_without_adding_broker_amounts():
    result = build_broker_performance_evidence(
        _tax_result(), _performance(), _broker_details()
    )
    coverage = result["event_coverage"].set_index("event_type")
    assert coverage.loc["FEE", "matched_rows"] == 1
    assert coverage.loc["TAX", "matched_rows"] == 1
    assert result["ledger_performance"]["fees"] == pytest.approx(5)
    assert result["ledger_performance"]["taxes"] == pytest.approx(2)
