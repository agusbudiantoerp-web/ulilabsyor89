import pytest

from insurance_financial_quality import INSURANCE_METRICS, assess_insurance_metrics


def _entry(metric, value, unit="%", page=3, sha="b" * 64):
    return {
        "sector": "Insurance", "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": 20,
        "source_line": f"Disclosure: {metric} {value} {unit}",
        "document_sha256": sha,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_insurance_coverage_requires_source_and_expected_units():
    result = assess_insurance_metrics([])
    assert result["coverage_pct"] == 0
    assert result["expected_metric_count"] == len(INSURANCE_METRICS)
    assert all(row["evidence_status"] == "NOT PROVIDED" for row in result["metric_rows"])


def test_combined_ratio_is_checked_against_loss_plus_expense():
    result = assess_insurance_metrics([
        _entry("Incurred loss ratio", 62.0),
        _entry("Expense ratio", 28.0),
        _entry("Combined ratio", 90.2),
    ])
    check = next(x for x in result["consistency_checks"] if x["check"] == "Combined ratio arithmetic")
    assert check["status"] == "CONSISTENT WITHIN ROUNDING"


def test_combined_ratio_mismatch_requires_review():
    result = assess_insurance_metrics([
        _entry("Incurred loss ratio", 62.0),
        _entry("Expense ratio", 28.0),
        _entry("Combined ratio", 105.0),
    ])
    check = next(x for x in result["consistency_checks"] if x["check"] == "Combined ratio arithmetic")
    assert check["status"] == "REVIEW REQUIRED"


def test_combined_ratio_not_compared_when_units_differ():
    result = assess_insurance_metrics([
        _entry("Incurred loss ratio", 62.0, "%"),
        _entry("Expense ratio", 28.0, "bps"),
        _entry("Combined ratio", 90.0, "%"),
    ])
    check = next(x for x in result["consistency_checks"] if x["check"] == "Combined ratio arithmetic")
    assert check["status"] == "NOT ASSESSED"


def test_persistency_out_of_percentage_range_is_flagged():
    result = assess_insurance_metrics([_entry("Policy persistency ratio", 115.0)])
    assert any(x["check"] == "Policy persistency percentage range" for x in result["consistency_checks"])


def test_insurance_source_provenance_and_unknown_metrics_are_preserved_safely():
    result = assess_insurance_metrics([
        _entry("Claims reserve / technical provisions", 125000, "IDR million"),
        _entry("Unknown metric", 42),
    ])
    row = next(x for x in result["metric_rows"] if x["metric"] == "Claims reserve / technical provisions")
    assert row["source_page"] == 3
    assert row["unit"] == "IDR million"
    assert row["evidence_status"] == "REVIEW REQUIRED"
    assert "actuarial methods" in result["limitations"][2]
