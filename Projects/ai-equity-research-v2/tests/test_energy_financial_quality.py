import pytest

from energy_financial_quality import ENERGY_METRICS, assess_energy_metrics


def _entry(metric, value, unit="%", page=5, page_count=30, sha="e" * 64):
    return {
        "sector": "Energy", "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": page_count,
        "source_line": f"Disclosure: {metric} {value} {unit}",
        "document_sha256": sha,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_energy_zero_coverage_is_not_a_score():
    result = assess_energy_metrics([])
    assert result["coverage_pct"] == 0
    assert result["expected_metric_count"] == len(ENERGY_METRICS)
    assert result["evidence_count"] == 0


def test_energy_metrics_keep_source_provenance():
    result = assess_energy_metrics([_entry("Net debt / EBITDA", 2.8, "x")])
    row = next(x for x in result["metric_rows"] if x["metric"] == "Net debt / EBITDA")
    assert row["source_page"] == 5
    assert row["page_count"] == 30
    assert row["document_sha256"] == "e" * 64
    assert row["unit_status"] == "UNIT OK"


def test_energy_percentage_range_is_checked():
    result = assess_energy_metrics([_entry("Contracted revenue share", 125)])
    assert any(x["check"] == "Contracted revenue share percentage range" for x in result["consistency_checks"])


def test_capacity_factor_above_availability_is_flagged():
    result = assess_energy_metrics([
        _entry("Availability / utilization", 90),
        _entry("Capacity factor", 95),
    ])
    assert any(x["check"] == "Capacity factor vs availability" for x in result["consistency_checks"])


def test_negative_net_debt_ebitda_requires_review():
    result = assess_energy_metrics([_entry("Net debt / EBITDA", -1.2, "x")])
    assert any(x["check"] == "Net debt / EBITDA sign" for x in result["consistency_checks"])


def test_source_page_cannot_exceed_document_page_count():
    result = assess_energy_metrics([
        _entry("Production / generation volume", 1000, "MWh", page=31, page_count=30)
    ])
    row = next(x for x in result["metric_rows"] if x["metric"] == "Production / generation volume")
    assert row["evidence_status"] == "SOURCE EVIDENCE INCOMPLETE"


def test_other_sector_entries_are_ignored():
    entry = _entry("Capacity factor", 80)
    entry["sector"] = "Mining"
    result = assess_energy_metrics([entry])
    assert result["evidence_count"] == 0
    assert result["all_observations"] == []
