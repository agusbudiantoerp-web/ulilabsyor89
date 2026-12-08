import pytest

from manufacturing_financial_quality import MANUFACTURING_METRICS, assess_manufacturing_metrics


def _entry(metric, value, unit, page=4, sha="d" * 64):
    return {
        "sector": "Manufacturing", "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": 22,
        "source_line": f"Disclosure: {metric} {value} {unit}",
        "document_sha256": sha,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_manufacturing_zero_coverage_and_expected_indicators():
    result = assess_manufacturing_metrics([])
    assert result["coverage_pct"] == 0
    assert result["expected_metric_count"] == len(MANUFACTURING_METRICS)
    assert result["evidence_count"] == 0


def test_manufacturing_preserves_source_page_and_document_hash():
    result = assess_manufacturing_metrics([
        _entry("Inventory turnover", 5.2, "x")
    ])
    row = next(x for x in result["metric_rows"] if x["metric"] == "Inventory turnover")
    assert row["source_page"] == 4
    assert row["document_sha256"] == "d" * 64
    assert row["unit_status"] == "UNIT OK"


def test_manufacturing_percentage_range_validation():
    result = assess_manufacturing_metrics([
        _entry("Capacity utilization", 120, "%")
    ])
    assert any(x["check"] == "Capacity utilization percentage range" for x in result["consistency_checks"])


def test_cash_conversion_cycle_arithmetic():
    result = assess_manufacturing_metrics([
        _entry("Inventory days and obsolescence", 60, "days"),
        _entry("Receivable days / DSO", 30, "days"),
        _entry("Payable days / DPO", 25, "days"),
        _entry("Cash conversion cycle (CCC)", 65, "days"),
    ])
    check = next(x for x in result["consistency_checks"] if x["check"] == "Cash conversion cycle arithmetic")
    assert check["status"] == "CONSISTENT WITHIN ROUNDING"


def test_cash_conversion_cycle_not_checked_with_incompatible_units():
    result = assess_manufacturing_metrics([
        _entry("Inventory days and obsolescence", 60, "days"),
        _entry("Receivable days / DSO", 30, "weeks"),
        _entry("Payable days / DPO", 25, "days"),
        _entry("Cash conversion cycle (CCC)", 65, "days"),
    ])
    assert not any(x["check"] == "Cash conversion cycle arithmetic" for x in result["consistency_checks"])


def test_negative_working_capital_days_flagged():
    result = assess_manufacturing_metrics([
        _entry("Receivable days / DSO", -2, "days")
    ])
    assert any(x["check"] == "Receivable days / DSO non-negative value" for x in result["consistency_checks"])


def test_other_sector_entries_are_ignored():
    entry = _entry("Capacity utilization", 80, "%")
    entry["sector"] = "Mining"
    result = assess_manufacturing_metrics([entry])
    assert result["evidence_count"] == 0
    assert result["all_observations"] == []
