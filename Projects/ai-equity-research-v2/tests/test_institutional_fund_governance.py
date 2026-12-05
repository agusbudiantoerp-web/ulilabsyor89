import pandas as pd
import pytest

from institutional_fund_governance import (
    calculate_performance_attribution,
    evaluate_capital_allocation,
    evaluate_institutional_report,
    evaluate_operational_controls,
    evaluate_portfolio_limits,
    evaluate_walk_forward,
    reconcile_nav,
)


def test_position_and_sector_limits_fail_closed():
    result = evaluate_portfolio_limits(
        [{"ticker": "AAA", "sector": "BANK", "market_value": 30},
         {"ticker": "BBB", "sector": "BANK", "market_value": 20},
         {"ticker": "CASH", "sector": "CASH", "asset_type": "CASH", "market_value": 10}],
        100, {"max_position_pct": 25, "max_sector_pct": 40, "min_cash_pct": 10},
    )
    assert result["status"] == "LIMIT_BREACH"
    assert result["breach_count"] == 2
    assert result["trade_authorized"] is False


def test_position_limits_accept_existing_engine_dataframe_without_mutation():
    frame = pd.DataFrame([
        {"ticker": "AAA", "sector": "TECH", "market_value": 10},
        {"ticker": "CASH", "sector": "CASH", "asset_type": "CASH", "market_value": 90},
    ])
    before = frame.copy(deep=True)
    result = evaluate_portfolio_limits(frame, 100)
    assert result["status"] == "WITHIN_CONFIGURED_LIMITS"
    pd.testing.assert_frame_equal(frame, before)


def test_empty_capital_allocation_is_insufficient_data():
    result = evaluate_capital_allocation([], 100)
    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["unallocated_capital"] == 100
    assert result["trade_authorized"] is False


def test_capital_allocation_budget_and_single_name_limit():
    result = evaluate_capital_allocation(
        [{"ticker": "AAA", "amount": 60}, {"ticker": "BBB", "amount": 50}],
        100, max_single_allocation_pct=55,
    )
    assert result["status"] == "REVIEW_REQUIRED"
    assert {item["type"] for item in result["breaches"]} == {"SINGLE_ALLOCATION_LIMIT", "BUDGET_OVERALLOCATION"}


def test_nav_reconciliation_matches_only_with_complete_sources():
    args = dict(opening_nav=1000, contributions=100, withdrawals=20, realized_pnl=10,
                unrealized_pnl=5, income=5, fees=2, taxes=3, reported_closing_nav=1095,
                currency="IDR", source_complete=True)
    assert reconcile_nav(**args)["status"] == "RECONCILED"
    args["source_complete"] = False
    assert reconcile_nav(**args)["status"] == "INSUFFICIENT_SOURCE_DATA"


def test_negative_calculated_nav_cannot_reconcile_within_tolerance():
    result = reconcile_nav(
        opening_nav=1, contributions=0, withdrawals=0, realized_pnl=-1.5,
        unrealized_pnl=0, income=0, fees=0, taxes=0,
        reported_closing_nav=0, currency="IDR", tolerance_amount=1,
    )
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["bridge_nonnegative"] is False


def test_nav_difference_requires_review():
    result = reconcile_nav(opening_nav=100, contributions=0, withdrawals=0,
        realized_pnl=0, unrealized_pnl=0, income=0, fees=0, taxes=0,
        reported_closing_nav=105, currency="IDR", tolerance_amount=1)
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["nav_reconciled"] is False


def _fold(i, start, end, ret):
    return {"train_end": start, "test_start": end, "test_end": end, "oos_observations": 25,
            "oos_return_pct": ret, "transaction_costs_included": True,
            "point_in_time_data": True, "universe_bias_reviewed": True}


def test_walk_forward_requires_non_overlapping_folds_and_evidence():
    folds = [_fold(1, "2024-01-31", "2024-02-01", 2),
             _fold(2, "2024-04-30", "2024-05-01", 1),
             _fold(3, "2024-07-31", "2024-08-01", -1)]
    assert evaluate_walk_forward(folds)["status"] == "VALIDATION_EVIDENCE_COMPLETE"
    folds[1]["train_end"] = "2024-05-02"
    assert evaluate_walk_forward(folds)["status"] == "REVIEW_REQUIRED"


def test_performance_attribution_calculates_active_return_and_tracking_error():
    result = calculate_performance_attribution([
        {"period": "P1", "portfolio_return_pct": 3, "benchmark_return_pct": 2},
        {"period": "P2", "portfolio_return_pct": 1, "benchmark_return_pct": 2},
    ])
    assert result["status"] == "CALCULATED_INDICATIVE"
    assert result["average_active_return_pct"] == 0
    assert result["annualized_tracking_error_pct"] > 0


def test_report_requires_reconciled_nav_valid_audit_and_complete_sections():
    sections = ["executive_summary", "portfolio", "valuation", "risk", "performance",
                "nav_reconciliation", "data_quality", "audit_trail", "disclosures"]
    result = evaluate_institutional_report(
        sections=sections, as_of_date="2026-12-05", currency="IDR",
        source_lineage=["market-feed-1"], nav_result={"status": "RECONCILED"},
        risk_result={"status": "READY_FOR_HUMAN_REVIEW"}, audit_result={"valid": True, "checked_events": 1},
    )
    assert result["status"] == "READY_FOR_HUMAN_REVIEW"
    assert result["report_release_authorized"] is False


def test_empty_audit_chain_is_not_operationally_complete():
    result = evaluate_operational_controls(
        audit_result={"valid": True, "checked_events": 0},
        maker_checker_complete=True, data_freshness_ok=True,
        backup_verified=True, access_review_complete=True, unresolved_incidents=0,
    )
    assert result["status"] == "CONTROL_GAPS"
    assert result["privileged_actions_authorized"] is False


def test_operational_controls_fail_closed():
    result = evaluate_operational_controls(
        audit_result={"valid": True, "checked_events": 1}, maker_checker_complete=True,
        data_freshness_ok=True, backup_verified=False,
        access_review_complete=True, unresolved_incidents=0,
    )
    assert result["status"] == "CONTROL_GAPS"
    assert result["privileged_actions_authorized"] is False


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, True])
def test_invalid_nav_tolerance_rejected(bad):
    with pytest.raises(ValueError):
        reconcile_nav(opening_nav=100, contributions=0, withdrawals=0, realized_pnl=0,
            unrealized_pnl=0, income=0, fees=0, taxes=0,
            reported_closing_nav=100, tolerance_amount=bad, currency="IDR")


def test_portfolio_limits_reject_empty_snapshot():
    with pytest.raises(ValueError, match="posisi kosong"):
        evaluate_portfolio_limits([], 100)


def test_portfolio_limits_flag_assets_above_nav():
    result = evaluate_portfolio_limits(
        [{"ticker": "AAA", "sector": "TECH", "market_value": 120}], 100
    )
    assert result["status"] == "LIMIT_BREACH"
    assert any(item["type"] == "ASSET_VALUE_EXCEEDS_NAV" for item in result["breaches"])


def test_nav_source_complete_requires_explicit_boolean_true():
    result = reconcile_nav(
        opening_nav=100, contributions=0, withdrawals=0, realized_pnl=0,
        unrealized_pnl=0, income=0, fees=0, taxes=0,
        reported_closing_nav=100, currency="IDR", source_complete="false",
    )
    assert result["status"] == "INSUFFICIENT_SOURCE_DATA"


def test_report_does_not_treat_portfolio_limit_pass_as_risk_governance():
    sections = ["executive_summary", "portfolio", "valuation", "risk", "performance",
                "nav_reconciliation", "data_quality", "audit_trail", "disclosures"]
    result = evaluate_institutional_report(
        sections=sections, as_of_date="2026-12-05", currency="IDR",
        source_lineage=["market-feed-1"], nav_result={"status": "RECONCILED"},
        risk_result={"status": "WITHIN_CONFIGURED_LIMITS"}, audit_result={"valid": True, "checked_events": 1},
    )
    assert result["status"] == "REVIEW_REQUIRED"
    assert "risk_review" in result["missing_requirements"]


def test_walk_forward_rejects_overlapping_oos_test_windows():
    folds = [_fold(1, "2024-01-31", "2024-02-01", 2),
             _fold(2, "2024-03-31", "2024-04-01", 1),
             _fold(3, "2024-05-31", "2024-06-01", -1)]
    folds[0]["test_end"] = "2024-02-20"
    folds[0]["test_end"] = "2024-03-01"
    folds[1]["train_end"] = "2024-02-14"
    folds[1]["test_start"] = "2024-02-15"
    assert evaluate_walk_forward(folds)["status"] == "REVIEW_REQUIRED"
