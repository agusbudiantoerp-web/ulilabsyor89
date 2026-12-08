import pytest

from financial_statement_bridge import build_equity_review_packet, equity_review_packet_rows


def sample_result():
    return {
        "ticker": "ACME", "company": "Acme Corp", "market": "US",
        "reporting_period": "FY2025", "currency": "USD", "unit": "USD millions",
        "consolidated": True, "document_sha256": "a" * 64, "page_count": 30,
        "metrics": {
            "revenue": {
                "value": 1250.0, "reported_value": 1250.0, "normalized_value": 1_250_000_000,
                "normalization_status": "NORMALIZED — reported scale only; currency not converted",
                "page": 12, "source_line": "Total revenue 1,250",
                "confidence": "CANDIDATE", "extraction_method": "PDF text / label match",
            },
            "net_income": {
                "value": 120.0, "reported_value": 120.0, "normalized_value": 120_000_000,
                "normalization_status": "NORMALIZED — reported scale only; currency not converted",
                "page": 14, "source_line": "Net income 120",
                "confidence": "CANDIDATE", "extraction_method": "PDF text / label match",
            },
        },
    }


def test_packet_contains_only_explicitly_selected_values_and_provenance():
    result = build_equity_review_packet(sample_result(), {"ratios": {"Net margin (%)": 9.6}, "accounting_checks": []}, ["revenue"])
    approved = result["approved_fields"]["revenue"]
    assert list(result["approved_fields"]) == ["revenue"]
    assert approved["value"] == 1250.0
    assert approved["reported_value"] == 1250.0
    assert approved["normalized_value"] == 1_250_000_000
    assert "currency not converted" in approved["normalization_status"]
    assert approved["page"] == 12
    assert result["document_sha256"] == "a" * 64
    assert result["schema_version"] == 2
    assert result["verification_status"] == "REVIEW REQUIRED"
    assert result["review_status"] == "ANALYST-APPROVED FOR REVIEW"
    rows = equity_review_packet_rows(result)
    assert len(rows) == 1
    assert rows[0]["Reported value"] == 1250.0
    assert rows[0]["Normalized value"] == 1_250_000_000


def test_legacy_packet_input_keeps_reported_value_without_inventing_normalization():
    result = sample_result()
    result["metrics"]["revenue"].pop("reported_value")
    result["metrics"]["revenue"].pop("normalized_value")
    result["metrics"]["revenue"].pop("normalization_status")
    approved = build_equity_review_packet(result, {}, ["revenue"])["approved_fields"]["revenue"]
    assert approved["reported_value"] == 1250.0
    assert approved["normalized_value"] is None
    assert approved["normalization_status"].startswith("NOT PROVIDED")


def test_empty_selection_does_not_claim_approval():
    result = build_equity_review_packet(sample_result(), {}, [])
    assert result["review_status"] == "NO FIELDS APPROVED"
    assert result["approved_fields"] == {}


def test_unknown_field_is_rejected():
    with pytest.raises(ValueError, match="tidak ditemukan"):
        build_equity_review_packet(sample_result(), {}, ["total_assets"])


@pytest.mark.parametrize("bad_hash", ["", "abc", "z" * 64])
def test_invalid_document_hash_is_rejected(bad_hash):
    result = sample_result()
    result["document_sha256"] = bad_hash
    with pytest.raises(ValueError, match="SHA-256"):
        build_equity_review_packet(result, {}, ["revenue"])


def test_missing_page_or_source_line_is_rejected():
    result = sample_result()
    result["metrics"]["revenue"]["page"] = 0
    with pytest.raises(ValueError, match="halaman"):
        build_equity_review_packet(result, {}, ["revenue"])
    result = sample_result()
    result["metrics"]["revenue"]["source_line"] = ""
    with pytest.raises(ValueError, match="baris sumber"):
        build_equity_review_packet(result, {}, ["revenue"])
