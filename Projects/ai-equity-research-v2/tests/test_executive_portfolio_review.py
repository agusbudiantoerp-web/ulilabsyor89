import pandas as pd

from executive_portfolio_review import build_executive_portfolio_review


def test_review_combines_existing_performance_risk_and_exposure_without_fx_merge():
    summary = {
        "as_of_date": "2026-12-08", "market_value": 1000,
        "open_cost_basis": 900, "unrealized_pnl": 100,
        "realized_pnl": 20, "dividend_income": 5, "fees": 2, "taxes": 3,
        "total_profit_including_dividends": 120,
        "total_return_on_recorded_cost_basis_pct": 13.33,
    }
    holdings = pd.DataFrame([{"ticker": "BBRI", "market_value": 1000}])
    risk = pd.DataFrame([{
        "Currency": "IDR", "Annualized volatility %": 22,
        "Historical VaR 95% 1d %": 3, "Historical ES 95% 1d %": 4,
        "Max drawdown %": -12, "Market value coverage %": 100,
        "Observations": 80, "Coverage status": "Complete",
    }])
    exposure = pd.DataFrame([{
        "Ticker": "BBRI", "Currency": "IDR", "Market Value": 1000,
        "Weight within currency %": 100,
    }])
    result = build_executive_portfolio_review(summary, holdings, risk, exposure)
    assert result["review_status"].startswith("REVIEW AVAILABLE")
    assert result["performance"]["total_profit_including_dividends"] == 120
    assert result["risk_by_currency"][0]["currency"] == "IDR"
    assert result["currencies"] == ["IDR"]
    assert result["holding_count"] == result["priced_holding_count"] == 1
    assert result["alerts"] == []


def test_review_keeps_currencies_separate_and_flags_partial_coverage():
    risk = pd.DataFrame([
        {"Currency": "IDR", "Market value coverage %": 75, "Observations": 20,
         "Coverage status": "Partial"},
        {"Currency": "USD", "Market value coverage %": 100, "Observations": 90,
         "Coverage status": "Complete"},
    ])
    exposure = pd.DataFrame([
        {"Ticker": "BBCA", "Currency": "IDR", "Market Value": 100},
        {"Ticker": "AAPL", "Currency": "USD", "Market Value": 200},
    ])
    result = build_executive_portfolio_review(risk=risk, exposure=exposure)
    assert result["currencies"] == ["IDR", "USD"]
    assert result["performance_available"] is False
    assert any("parsial" in alert for alert in result["alerts"])
    assert any("kurang dari 30" in alert for alert in result["alerts"])


def test_review_does_not_infer_or_accept_non_finite_performance_values():
    summary = {"as_of_date": "2026-12-08", "market_value": float("inf")}
    result = build_executive_portfolio_review(summary)
    assert result["performance_available"] is True
    assert result["performance"]["market_value"] is None
    assert result["risk_by_currency"] == []
    assert result["position_exposure"] == []
    assert result["review_status"].startswith("REVIEW AVAILABLE")


def test_review_rejects_exposure_rows_with_negative_or_non_finite_values():
    exposure = pd.DataFrame([
        {"Ticker": "BAD", "Currency": "IDR", "Market Value": float("inf")},
        {"Ticker": "NEG", "Currency": "IDR", "Market Value": -10},
    ])
    result = build_executive_portfolio_review(exposure=exposure)
    assert result["position_exposure"] == []
    assert any("Rincian exposure belum tersedia" in alert for alert in result["alerts"])


def test_review_includes_only_supplied_twr_and_xirr_results():
    result = build_executive_portfolio_review(
        twr_result={"twr_pct": 12.5, "period_count": 4},
        xirr_result={"xirr_pct": 10.25, "cash_flow_count": 5},
    )
    assert result["return_metrics"] == {
        "twr_pct": 12.5, "twr_period_count": 4, "xirr_pct": 10.25,
    }


def test_review_safely_handles_missing_or_invalid_observation_count():
    risk = pd.DataFrame([
        {"Currency": "IDR", "Observations": float("nan"), "Market value coverage %": 100},
    ])
    result = build_executive_portfolio_review(risk=risk)
    assert result["risk_by_currency"][0]["observations"] == 0
