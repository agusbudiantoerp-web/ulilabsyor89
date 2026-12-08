import pytest

from financial_statement_quality import assess_earnings_quality


def statement(period, digest, values, *, ticker="BBCA", currency="IDR", unit="Rp juta", consolidated=True):
    metrics = {}
    for index, (field, value) in enumerate(values.items(), start=1):
        metrics[field] = {
            "value": value, "reported_value": value, "page": index,
            "source_line": f"{field} {value}", "confidence": "CANDIDATE",
            "extraction_method": "PDF text / label match",
        }
    return {
        "ticker": ticker, "market": "IDX", "reporting_period": period,
        "currency": currency, "unit": unit, "consolidated": consolidated,
        "document_sha256": digest * 64, "metrics": metrics,
    }


def full_values(revenue=1000, net_income=100, ocf=120, assets=1000, liabilities=600, equity=400):
    return {
        "revenue": revenue, "net_income": net_income, "operating_cash_flow": ocf,
        "total_assets": assets, "total_liabilities": liabilities, "total_equity": equity,
    }


def test_score_uses_available_weighted_indicators_and_retains_source_evidence():
    current = statement("FY2026", "b", full_values())
    prior = statement("FY2025", "a", full_values(revenue=900, net_income=80, ocf=100))
    result = assess_earnings_quality(current, prior)
    assert result["score"] is not None
    assert result["coverage_pct"] == 100
    assert result["rating"] == "STRONGER INDICATORS"
    assert len(result["indicators"]) == 4
    cash = next(item for item in result["indicators"] if item["key"] == "cash_conversion")
    assert cash["value"] == 1.2
    assert cash["evidence"][0]["page"] == 3
    assert result["status"] == "ANALYTICAL SCREEN — REVIEW REQUIRED"


def test_negative_cash_flow_and_high_accrual_proxy_raise_explicit_flags():
    current = statement("FY2026", "c", full_values(net_income=200, ocf=-20, assets=1000))
    result = assess_earnings_quality(current)
    assert "Operating cash flow is negative while net income is positive." in result["risk_flags"]
    assert any("exceeds 10%" in flag for flag in result["risk_flags"])
    accrual = next(item for item in result["indicators"] if item["key"] == "accrual_intensity")
    assert accrual["value"] == 0.22
    assert accrual["score"] == 0


def test_margin_decline_is_scored_only_with_comparable_positive_revenue():
    current = statement("FY2026", "d", full_values(revenue=1000, net_income=50))
    prior = statement("FY2025", "e", full_values(revenue=1000, net_income=100))
    result = assess_earnings_quality(current, prior)
    margin = next(item for item in result["indicators"] if item["key"] == "net_margin_trend")
    assert margin["value"] == -5
    assert margin["score"] == 0
    assert any("Net margin declined" in flag for flag in result["risk_flags"])


def test_missing_data_is_not_treated_as_zero_and_coverage_is_reduced():
    current = statement("FY2026", "f", {"revenue": 100, "net_income": 10})
    result = assess_earnings_quality(current)
    assert result["score"] is None
    assert result["coverage_pct"] == 0
    assert result["rating"] == "INSUFFICIENT DATA"
    assert all(item["score"] is None for item in result["indicators"])


@pytest.mark.parametrize("kwargs", [
    {"ticker": "BBRI"}, {"currency": "USD"}, {"unit": "USD millions"}, {"consolidated": False},
])
def test_prior_statement_must_match_identity_currency_unit_and_consolidation(kwargs):
    current = statement("FY2026", "g", full_values())
    prior = statement("FY2025", "h", full_values(), **kwargs)
    with pytest.raises(ValueError):
        assess_earnings_quality(current, prior)


def test_same_pdf_cannot_be_used_as_prior_period():
    current = statement("FY2026", "i", full_values())
    with pytest.raises(ValueError, match="different PDF"):
        assess_earnings_quality(current, current)


def test_balance_sheet_mismatch_is_flagged_and_reduces_indicator_score():
    current = statement("FY2026", "j", full_values(assets=1000, liabilities=700, equity=400))
    result = assess_earnings_quality(current)
    balance = next(item for item in result["indicators"] if item["key"] == "balance_sheet_consistency")
    assert balance["score"] == 0
    assert any("do not reconcile" in flag for flag in result["risk_flags"])


def test_invalid_input_is_rejected():
    with pytest.raises(ValueError):
        assess_earnings_quality({})


from financial_statement_quality import analyze_earnings_quality_history


def test_multi_period_history_preserves_analyst_order_and_period_evidence():
    oldest = statement("FY2024", "k", full_values(revenue=800, net_income=64, ocf=70))
    middle = statement("FY2025", "l", full_values(revenue=900, net_income=81, ocf=85))
    newest = statement("FY2026", "m", full_values(revenue=1000, net_income=100, ocf=120))
    result = analyze_earnings_quality_history([oldest, middle, newest])
    assert result["period_count"] == 3
    assert result["ordering"] == "ANALYST-SUPPLIED OLDEST TO NEWEST"
    assert [row["Period"] for row in result["rows"]] == ["FY2024", "FY2025", "FY2026"]
    assert result["rows"][0]["Net margin change (pp)"] is None
    assert result["rows"][1]["Net margin change (pp)"] == pytest.approx(1.0)
    assert result["rows"][2]["Net margin change (pp)"] == pytest.approx(1.0)
    assert result["rows"][2]["Document SHA-256"] == newest["document_sha256"]


def test_multi_period_history_requires_at_least_two_distinct_documents():
    with pytest.raises(ValueError, match="(?i)at least two"):
        analyze_earnings_quality_history([statement("FY2026", "n", full_values())])
    duplicate = statement("FY2026", "o", full_values())
    with pytest.raises(ValueError, match="distinct PDF"):
        analyze_earnings_quality_history([duplicate, duplicate])


def test_multi_period_history_rejects_mismatched_units_or_ticker():
    first = statement("FY2025", "p", full_values())
    second = statement("FY2026", "q", full_values(), unit="Rp miliar")
    with pytest.raises(ValueError, match="unit"):
        analyze_earnings_quality_history([first, second])
