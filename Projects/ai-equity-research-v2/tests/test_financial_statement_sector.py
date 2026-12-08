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
