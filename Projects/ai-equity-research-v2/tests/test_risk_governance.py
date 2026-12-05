import pandas as pd
import pytest

from risk_governance import evaluate_risk_governance


def _complete_result():
    return {
        "risk": pd.DataFrame([{
            "Currency": "IDR",
            "Coverage %": 100.0,
            "Observations": 100,
            "Status": "COMPLETE",
            "Historical VaR %": 2.0,
            "Historical ES %": 3.0,
            "Parametric VaR %": 2.5,
            "Annualized volatility %": 18.0,
            "Max drawdown %": -12.0,
        }]),
        "limit_breaches": pd.DataFrame(columns=["Currency", "Metric", "Observed", "Limit"]),
    }


def test_complete_risk_metrics_without_breaches_are_ready_for_human_review_only():
    result = evaluate_risk_governance(_complete_result())
    assert result["status"] == "READY_FOR_HUMAN_REVIEW"
    assert result["eligible_for_human_review"] is True
    assert result["risk_clearance"] is False
    assert result["trade_authorized"] is False


def test_partial_coverage_fails_closed_even_when_no_breach_is_reported():
    data = _complete_result()
    data["risk"].loc[0, "Coverage %"] = 75.0
    data["risk"].loc[0, "Status"] = "PARTIAL COVERAGE"
    result = evaluate_risk_governance(data)
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["eligible_for_human_review"] is False


def test_insufficient_history_fails_closed():
    data = _complete_result()
    data["risk"].loc[0, "Observations"] = 30
    result = evaluate_risk_governance(data, minimum_observations=60)
    assert result["status"] == "REVIEW_REQUIRED"


def test_missing_or_non_finite_core_metric_fails_closed():
    data = _complete_result()
    data["risk"].loc[0, "Historical ES %"] = float("nan")
    result = evaluate_risk_governance(data)
    assert result["status"] == "REVIEW_REQUIRED"
    assert any("Historical ES" in reason for reason in result["reasons"])


def test_reported_risk_limit_breach_prevents_human_review_ready_status():
    data = _complete_result()
    data["limit_breaches"] = pd.DataFrame([{
        "Currency": "IDR", "Metric": "Largest position", "Observed": 35.0, "Limit": 20.0
    }])
    result = evaluate_risk_governance(data)
    assert result["status"] == "RISK_LIMIT_BREACH"
    assert result["eligible_for_human_review"] is False
    assert result["breach_count"] == 1


def test_missing_risk_tables_are_not_assessed():
    result = evaluate_risk_governance({})
    assert result["status"] == "NOT_ASSESSED"
    assert result["trade_authorized"] is False


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0, -1, 101])
def test_invalid_coverage_threshold_is_rejected(value):
    with pytest.raises(ValueError):
        evaluate_risk_governance(_complete_result(), minimum_coverage_pct=value)


@pytest.mark.parametrize("value", [True, 1, 0, -5])
def test_invalid_minimum_observations_is_rejected(value):
    with pytest.raises(ValueError):
        evaluate_risk_governance(_complete_result(), minimum_observations=value)
