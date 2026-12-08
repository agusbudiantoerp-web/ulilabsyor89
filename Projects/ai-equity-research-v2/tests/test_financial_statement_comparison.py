import pytest

from financial_statement_comparison import compare_financial_statement_periods


def statement(period, hash_char, *, ticker="BBCA", currency="IDR", unit="Rp juta", consolidated=True):
    return {
        "ticker": ticker, "market": "IDX", "reporting_period": period,
        "currency": currency, "unit": unit, "consolidated": consolidated,
        "document_sha256": hash_char * 64,
        "metrics": {
            "revenue": {"value": 1000 if period == "FY2025" else 1200, "reported_value": 1000 if period == "FY2025" else 1200, "page": 10},
            "net_income": {"value": 100 if period == "FY2025" else 150, "reported_value": 100 if period == "FY2025" else 150, "page": 12},
            "total_assets": {"value": 5000 if period == "FY2025" else 6000, "reported_value": 5000 if period == "FY2025" else 6000, "page": 20},
            "total_equity": {"value": 2000 if period == "FY2025" else 2500, "reported_value": 2000 if period == "FY2025" else 2500, "page": 21},
        },
    }


def test_comparison_calculates_growth_and_common_size_from_reported_values():
    result = compare_financial_statement_periods(statement("FY2026", "b"), statement("FY2025", "a"), confirm_comparable=True)
    assert result["comparison_status"].startswith("ANALYST-CONFIRMED")
    revenue = next(row for row in result["change_rows"] if row["Financial field"] == "revenue")
    assert revenue["Change"] == 200
    assert revenue["Change (%)"] == 20
    income = next(row for row in result["common_size_rows"] if row["Financial field"] == "net_income")
    assert income["Current (%)"] == 12.5
    assert income["Prior (%)"] == 10
    equity = next(row for row in result["common_size_rows"] if row["Financial field"] == "total_equity")
    assert equity["Current (%)"] == pytest.approx(41.6667)


@pytest.mark.parametrize("kwargs", [
    {"ticker": "BBRI"}, {"currency": "USD"}, {"unit": "USD millions"}, {"consolidated": False},
])
def test_incompatible_identity_currency_unit_or_consolidation_is_rejected(kwargs):
    current = statement("FY2026", "b")
    prior = statement("FY2025", "a", **kwargs)
    with pytest.raises(ValueError):
        compare_financial_statement_periods(current, prior, confirm_comparable=True)


def test_analyst_must_confirm_period_comparability():
    with pytest.raises(ValueError, match="Konfirmasi"):
        compare_financial_statement_periods(statement("FY2026", "b"), statement("FY2025", "a"))


def test_same_pdf_cannot_be_compared_to_itself():
    current = statement("FY2026", "b")
    with pytest.raises(ValueError, match="dokumen PDF yang sama"):
        compare_financial_statement_periods(current, current, confirm_comparable=True)


def test_missing_or_zero_prior_value_does_not_create_growth():
    current = statement("FY2026", "b")
    prior = statement("FY2025", "a")
    prior["metrics"]["net_income"]["reported_value"] = 0
    result = compare_financial_statement_periods(current, prior, confirm_comparable=True)
    row = next(row for row in result["change_rows"] if row["Financial field"] == "net_income")
    assert row["Change"] == 150
    assert row["Change (%)"] is None
    prior["metrics"].pop("total_equity")
    result = compare_financial_statement_periods(current, prior, confirm_comparable=True)
    equity = next(row for row in result["change_rows"] if row["Financial field"] == "total_equity")
    assert equity["Availability"] == "MISSING IN ONE PERIOD"
    assert equity["Change"] is None
