import pytest

from mining_energy_financial_quality import SECTOR_METRICS, assess_mining_energy_metrics


def _entry(sector, metric, value, unit="USD/tonne", page=2):
    return {
        "sector": sector, "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": 12,
        "source_line": f"Disclosure: {metric} {value} {unit}",
        "document_sha256": "f" * 64,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_mining_coverage_is_evidence_based_and_not_a_score():
    result = assess_mining_energy_metrics([], "Mining")
    assert result["coverage_pct"] == 0
    assert result["expected_metric_count"] == len(SECTOR_METRICS["Mining"])
    assert "not an operating or financial health score" in result["limitations"][0]


def test_mining_price_cash_cost_spread_requires_same_units():
    result = assess_mining_energy_metrics([
        _entry("Mining", "Realized commodity price", 95),
        _entry("Mining", "Cash cost per tonne / unit", 62),
    ], "Mining")
    spread = next(x for x in result["consistency_checks"] if x["check"] == "Realized price less cash cost")
    assert spread["status"] == "INDICATIVE SPREAD — REVIEW REQUIRED"
    assert "33" in spread["detail"]


def test_mining_spread_is_not_calculated_for_different_units():
    result = assess_mining_energy_metrics([
        _entry("Mining", "Realized commodity price", 95, "USD/bbl"),
        _entry("Mining", "Cash cost per tonne / unit", 62, "USD/tonne"),
    ], "Mining")
    spread = next(x for x in result["consistency_checks"] if x["check"] == "Realized price less cash cost")
    assert spread["status"] == "NOT ASSESSED"


def test_energy_metrics_preserve_source_and_expose_missing_values():
    result = assess_mining_energy_metrics([
        _entry("Energy", "Net debt / EBITDA", 2.4, "x"),
        _entry("Energy", "Availability / utilization", 91, "%"),
    ], "Energy")
    debt = next(x for x in result["metric_rows"] if x["metric"] == "Net debt / EBITDA")
    assert debt["value"] == pytest.approx(2.4)
    assert debt["source_page"] == 2
    assert debt["evidence_status"] == "REVIEW REQUIRED"
    assert any(x["evidence_status"] == "NOT PROVIDED" for x in result["metric_rows"])


def test_other_sectors_are_rejected():
    with pytest.raises(ValueError, match="Only Mining and Energy"):
        assess_mining_energy_metrics([], "Banking")
