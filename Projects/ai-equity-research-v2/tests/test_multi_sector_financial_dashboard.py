from multi_sector_financial_dashboard import build_multi_sector_financial_dashboard


def _entry(sector, metric, value, unit, page=2):
    return {
        "sector": sector, "metric": metric, "value": value, "unit": unit,
        "source_page": page, "page_count": 20,
        "source_line": f"Disclosure: {metric} {value} {unit}",
        "document_sha256": (str(ord(sector[0]) % 10) * 64),
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }


def test_dashboard_returns_all_supported_sector_panels():
    result = build_multi_sector_financial_dashboard({})
    assert set(result["sector_results"]) == {
        "Banking", "Insurance", "Mining", "Energy", "Property", "Manufacturing"
    }
    assert len(result["summary_rows"]) == 6
    assert result["overall_coverage_pct"] == 0


def test_dashboard_summarizes_evidence_without_sector_ranking():
    result = build_multi_sector_financial_dashboard({
        "Energy": [_entry("Energy", "Capacity factor", 80, "%")],
        "Property": [_entry("Property", "Recurring rental occupancy", 92, "%")],
    })
    energy = next(row for row in result["summary_rows"] if row["sector"] == "Energy")
    property_row = next(row for row in result["summary_rows"] if row["sector"] == "Property")
    assert energy["evidence-backed metrics"] == 1
    assert property_row["evidence-backed metrics"] == 1
    assert "NOT A SECTOR RATING" in energy["interpretation"]
    assert "no cross-sector ranking" in result["limitations"][1].lower()


def test_dashboard_keeps_sector_specific_detail():
    result = build_multi_sector_financial_dashboard({
        "Manufacturing": [_entry("Manufacturing", "Capacity utilization", 85, "%")]
    })
    manufacturing = result["sector_results"]["Manufacturing"]
    row = next(x for x in manufacturing["metric_rows"] if x["metric"] == "Capacity utilization")
    assert row["value"] == 85
    assert row["source_page"] == 2
