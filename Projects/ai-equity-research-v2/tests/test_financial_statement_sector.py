import pytest

from financial_statement_sector import SECTOR_GUIDANCE, build_sector_quality_context


@pytest.mark.parametrize("sector", list(SECTOR_GUIDANCE))
def test_sector_context_has_focus_metrics_and_explicit_unadjusted_scoring(sector):
    result = build_sector_quality_context(sector)
    assert result["sector"] == sector
    assert result["focus_areas"]
    assert result["recommended_metrics"]
    assert "UNADJUSTED" in result["scoring_status"]
    assert any("No sector-specific numeric threshold" in note for note in result["limitations"])


def test_sector_context_rejects_unknown_sector():
    with pytest.raises(ValueError, match="Unsupported sector"):
        build_sector_quality_context("Crypto")


def test_sector_metric_entry_preserves_source_and_review_status():
    from financial_statement_sector import validate_sector_metric_entry

    entry = validate_sector_metric_entry(
        "Mining", "Cash cost per tonne / unit", 42.5, "USD/tonne",
        12, "Cash cost per tonne was USD 42.5", "a" * 64,
    )
    assert entry["value"] == 42.5
    assert entry["source_page"] == 12
    assert entry["document_sha256"] == "a" * 64
    assert entry["status"] == "REVIEW REQUIRED — NOT VERIFIED"


@pytest.mark.parametrize("kwargs, message", [
    ({"metric": "NPL ratio"}, "not part of the selected sector"),
    ({"value": float("nan")}, "finite number"),
    ({"source_page": 0}, "positive integer"),
    ({"source_page": 13, "page_count": 12}, "cannot exceed"),
    ({"unit": ""}, "unit is required"),
    ({"source_line": ""}, "disclosure reference is required"),
    ({"document_sha256": "bad"}, "SHA-256 is required"),
])
def test_sector_metric_entry_rejects_invalid_or_untraceable_input(kwargs, message):
    from financial_statement_sector import validate_sector_metric_entry

    payload = {
        "sector": "Mining",
        "metric": "Cash cost per tonne / unit",
        "value": 42.5,
        "unit": "USD/tonne",
        "source_page": 12,
        "source_line": "Cash cost per tonne was USD 42.5",
        "document_sha256": "a" * 64,
        "page_count": 12,
    }
    payload.update(kwargs)
    with pytest.raises(ValueError, match=message):
        validate_sector_metric_entry(**payload)
