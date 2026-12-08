from io import BytesIO
from openpyxl import load_workbook

from financial_statement_page import (
    _export_quality_assessment_excel,
    _export_quality_assessment_pdf,
)


def sample_quality():
    return {
        "ticker": "BBCA",
        "reporting_period": "FY2026",
        "prior_period": "FY2025",
        "score": 82.5,
        "coverage_pct": 100.0,
        "rating": "STRONGER INDICATORS",
        "status": "ANALYTICAL SCREEN — REVIEW REQUIRED",
        "current_document_sha256": "a" * 64,
        "prior_document_sha256": "b" * 64,
        "indicators": [{
            "indicator": "Operating cash flow / net income",
            "value": 1.2,
            "unit": "x",
            "score": 100,
            "weight": 35.0,
            "interpretation": "Strong cash conversion",
            "evidence": [{
                "field": "operating_cash_flow",
                "reported_value": 120,
                "page": 4,
                "source_line": "Net cash from operating activities 120",
                "confidence": "CANDIDATE",
                "extraction_method": "PDF text",
            }],
        }],
        "risk_flags": ["Example risk flag requiring analyst review."],
        "limitations": ["Screening heuristic only; not an audit opinion."],
    }


def test_single_period_quality_excel_export_contains_valid_workbook():
    payload = _export_quality_assessment_excel(sample_quality())
    assert payload.startswith(b"PK")
    assert len(payload) > 1000


def test_single_period_quality_pdf_export_contains_valid_pdf():
    payload = _export_quality_assessment_pdf(sample_quality())
    assert payload.startswith(b"%PDF-")
    assert len(payload) > 1000


def test_sector_metric_review_is_included_in_excel_export():
    quality = sample_quality()
    quality["sector_context"] = {
        "sector": "Mining",
        "scoring_status": "BASE SCORE UNADJUSTED",
        "caution": "Commodity cycles require analyst review.",
    }
    quality["sector_metrics"] = [{
        "sector": "Mining",
        "metric": "Cash cost per tonne / unit",
        "value": 42.5,
        "unit": "USD/tonne",
        "source_page": 12,
        "source_line": "Cash cost per tonne was USD 42.5",
        "document_sha256": "a" * 64,
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }]
    workbook = load_workbook(BytesIO(_export_quality_assessment_excel(quality)), read_only=True)
    assert "Sector Metrics Review" in workbook.sheetnames
    rows = list(workbook["Sector Metrics Review"].values)
    assert rows[1][1] == "Cash cost per tonne / unit"
    assert rows[1][4] == 12
    assert rows[1][8] == "REVIEW REQUIRED — NOT VERIFIED"


def test_sector_metric_review_is_included_in_pdf_export():
    quality = sample_quality()
    quality["sector_context"] = {"sector": "Banking", "scoring_status": "BASE SCORE UNADJUSTED", "caution": "Review bank-specific disclosures."}
    quality["sector_metrics"] = [{
        "metric": "NPL gross/net and coverage (CKPN)",
        "value": 2.1,
        "unit": "%",
        "source_page": 8,
        "source_line": "Gross NPL ratio 2.1%",
        "status": "REVIEW REQUIRED — NOT VERIFIED",
    }]
    payload = _export_quality_assessment_pdf(quality)
    assert payload.startswith(b"%PDF-")
    assert len(payload) > 1000
