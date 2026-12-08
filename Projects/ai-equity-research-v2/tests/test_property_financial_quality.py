import pytest

from property_financial_quality import PROPERTY_METRICS, assess_property_metrics


def _entry(metric, value, unit="%", page=2, sha="c" * 64):
    return {
        "sector": "Property", "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": 18,
        "source_line": f"Disclosure: {metric} {value} {unit}",
        "document_sha256": sha,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_property_zero_coverage_is_not_a_health_score():
    result = assess_property_metrics([])
    assert result["coverage_pct"] == 0
    assert result["expected_metric_count"] == len(PROPERTY_METRICS)
    assert result["evidence_count"] == 0


def test_property_evidence_preserves_source_provenance():
    result = assess_property_metrics([
        _entry("Pre-sales / marketing sales", 250000, "IDR million")
    ])
    row = next(x for x in result["metric_rows"] if x["metric"] == "Pre-sales / marketing sales")
    assert row["source_page"] == 2
    assert row["document_sha256"] == "c" * 64
    assert row["evidence_status"] == "REVIEW REQUIRED"


def test_property_percentage_out_of_range_is_flagged():
    result = assess_property_metrics([
        _entry("Recurring rental occupancy", 125)
    ])
    assert any(
        x["check"] == "Recurring rental occupancy percentage range"
        for x in result["consistency_checks"]
    )


def test_cash_collection_percentage_is_checked():
    result = assess_property_metrics([
        _entry("Cash collection vs pre-sales", -5)
    ])
    assert any(
        x["check"] == "Cash collection vs pre-sales percentage range"
        for x in result["consistency_checks"]
    )


def test_negative_net_gearing_is_flagged_for_definition_review():
    result = assess_property_metrics([
        _entry("Net gearing", -0.2, "x")
    ])
    assert any(x["check"] == "Net gearing sign" for x in result["consistency_checks"])


def test_non_property_entries_are_ignored():
    entry = _entry("Net gearing", 0.5, "x")
    entry["sector"] = "Banking"
    result = assess_property_metrics([entry])
    assert result["evidence_count"] == 0
    assert result["all_observations"] == []
