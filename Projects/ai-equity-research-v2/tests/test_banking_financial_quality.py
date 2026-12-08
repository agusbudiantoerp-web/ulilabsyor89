import pytest

from banking_financial_quality import BANK_METRICS, assess_banking_metrics


def _entry(metric, value, page=2, unit="%", sha="a" * 64):
    return {
        "sector": "Banking", "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": 10,
        "source_line": f"Disclosed {metric}: {value}{unit}",
        "document_sha256": sha,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_banking_metrics_report_zero_coverage_when_no_evidence():
    result = assess_banking_metrics([])
    assert result["coverage_pct"] == 0
    assert result["expected_metric_count"] == len(BANK_METRICS)
    assert all(row["evidence_status"] == "NOT PROVIDED" for row in result["metric_rows"])


def test_banking_metrics_count_only_source_backed_values_with_expected_units():
    result = assess_banking_metrics([
        _entry("Gross NPL ratio", 2.1),
        _entry("Net NPL ratio", 0.8),
        _entry("Net interest margin (NIM)", 4.2, unit="bps"),
    ])
    assert result["evidence_count"] == 2
    assert result["coverage_pct"] == pytest.approx(2 / len(BANK_METRICS) * 100)
    nim = next(row for row in result["metric_rows"] if row["metric"] == "Net interest margin (NIM)")
    assert nim["unit_status"] == "CHECK UNIT"


def test_banking_npl_and_capital_relationships_are_checked_without_regulatory_rating():
    result = assess_banking_metrics([
        _entry("Gross NPL ratio", 2.0),
        _entry("Net NPL ratio", 2.5),
        _entry("Capital adequacy ratio (CAR)", 20.0),
        _entry("Common Equity Tier 1 (CET1)", 22.0),
    ])
    statuses = {item["check"]: item["status"] for item in result["consistency_checks"]}
    assert statuses["Net NPL should generally not exceed gross NPL"] == "REVIEW REQUIRED"
    assert statuses["CET1 should not exceed total CAR on the same basis"] == "REVIEW REQUIRED"
    assert "not a bank health score" in result["limitations"][0]


def test_banking_checks_do_not_compare_different_units():
    result = assess_banking_metrics([
        _entry("Gross NPL ratio", 2.0, unit="%"),
        _entry("Net NPL ratio", 1.0, unit="bps"),
    ])
    check = next(item for item in result["consistency_checks"] if item["check"].startswith("Net NPL"))
    assert check["status"] == "NOT ASSESSED"


def test_non_banking_entries_are_ignored():
    result = assess_banking_metrics([{**_entry("Gross NPL ratio", 2.0), "sector": "Mining"}])
    assert result["evidence_count"] == 0
