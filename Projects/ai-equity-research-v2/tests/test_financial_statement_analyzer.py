from io import BytesIO

import pytest
from pypdf import PdfWriter

from financial_statement_analyzer import (
    _number, _extract_page_values, analyze_financial_statements, extract_financial_statements_pdf,
)


def make_pdf(text: str) -> bytes:
    from reportlab.pdfgen import canvas
    output = BytesIO()
    pdf = canvas.Canvas(output)
    y = 790
    for line in text.splitlines():
        pdf.drawString(35, y, line[:110])
        y -= 18
    pdf.save()
    return output.getvalue()


def test_number_parser_handles_indonesian_and_us_formats():
    assert _number("1,234.56") == 1234.56
    assert _number("1.234,56") == 1234.56
    assert _number("(1.234,56)") == -1234.56
    assert _number("2.500") == 2500.0


def test_extracts_indonesian_statements_with_page_provenance():
    pdf = make_pdf("""Laporan Posisi Keuangan
Kas dan setara kas 1.250
Aset lancar 2.000
Total aset 5.000
Total liabilitas 3.000
Total ekuitas 2.000
Laporan Laba Rugi
Pendapatan usaha 4.000
Laba bruto 1.600
Laba usaha 800
Laba bersih 500
Arus kas dari aktivitas operasi 650
Arus kas dari aktivitas investasi (300)
Arus kas dari aktivitas pendanaan (100)
Perolehan aset tetap 200
""")
    result = extract_financial_statements_pdf(
        pdf, market="IDX", ticker="TEST", reporting_period="2025",
        currency="IDR", unit="Rp juta", enable_ocr=False,
    )
    assert result["status"] == "REVIEW REQUIRED"
    assert result["metrics"]["revenue"]["value"] == 4000
    assert result["metrics"]["total_assets"]["page"] == 1
    assert result["metrics"]["net_income"]["source_line"].lower().startswith("laba bersih")
    assert result["statement_status"]["cash_flow"] == "AVAILABLE"


def test_extracts_us_english_labels_and_computes_ratios_and_balance_check():
    pdf = make_pdf("""Consolidated Statements of Operations
Total revenue 10,000
Gross profit 4,000
Operating income 2,000
Net income 1,000
Consolidated Balance Sheets
Total assets 20,000
Total liabilities 12,000
Total equity 8,000
Current assets 5,000
Current liabilities 2,500
Consolidated Statements of Cash Flows
Net cash from operating activities 1,500
Net cash from investing activities (700)
Net cash from financing activities (200)
Capital expenditures 400
""")
    result = extract_financial_statements_pdf(
        pdf, market="US", ticker="ACME", reporting_period="FY2025",
        currency="USD", unit="USD millions", enable_ocr=False,
    )
    analysis = analyze_financial_statements(result)
    assert result["metrics"]["revenue"]["value"] == 10000
    assert analysis["ratios"]["Gross margin (%)"] == 40
    assert analysis["ratios"]["Net margin (%)"] == 10
    assert analysis["ratios"]["ROE (%)"] == 12.5
    assert analysis["ratios"]["Current ratio (x)"] == 2
    assert result["metrics"]["current_assets"]["value"] == 5000
    assert analysis["accounting_checks"][0]["status"] == "PASS"


def test_missing_values_are_not_silently_zero_and_encrypted_or_invalid_pdf_rejected():
    result = extract_financial_statements_pdf(make_pdf("Revenue 100"), enable_ocr=False)
    assert "net_income" in result["missing_fields"]
    assert result["statement_status"]["balance_sheet"] == "INCOMPLETE"
    with pytest.raises(ValueError):
        extract_financial_statements_pdf(b"not a pdf")
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)
    with pytest.raises(ValueError):
        extract_financial_statements_pdf(buffer.getvalue()[:20])

def test_accepts_reports_up_to_1500_pages():
    writer = PdfWriter()
    for _ in range(1500):
        writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)
    result = extract_financial_statements_pdf(buffer.getvalue(), enable_ocr=False)
    assert result["page_count"] == 1500


def test_rejects_reports_above_1500_page_limit():
    writer = PdfWriter()
    for _ in range(1501):
        writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)
    with pytest.raises(ValueError, match="1500 halaman"):
        extract_financial_statements_pdf(buffer.getvalue(), enable_ocr=False)



def test_year_columns_are_not_mistaken_for_financial_values():
    values = _extract_page_values(
        "Revenue 2025 2024 10,000 9,000", 12, "PDF text / label match", "income_statement"
    )
    assert len(values) == 1
    assert values[0].value == 10000
    assert values[0].section == "income_statement"


def test_primary_statement_page_is_preferred_over_earlier_note_page():
    pdf = make_pdf("""Revenue 999
Net income 888
""")
    from pypdf import PdfReader, PdfWriter
    statement = make_pdf("""Consolidated Statements of Profit or Loss
Revenue 100
Net income 25
""")
    writer = PdfWriter()
    for source in (pdf, statement):
        reader = PdfReader(BytesIO(source))
        writer.add_page(reader.pages[0])
    output = BytesIO()
    writer.write(output)
    result = extract_financial_statements_pdf(output.getvalue(), enable_ocr=False)
    assert result["metrics"]["revenue"]["value"] == 100
    assert result["metrics"]["revenue"]["page"] == 2
    assert result["metrics"]["net_income"]["value"] == 25


def test_cash_flow_parser_recognizes_indonesian_and_us_variants():
    pdf = make_pdf("""Laporan Arus Kas
Arus kas neto dari aktivitas operasi 650
Net cash used in investing activities (300)
Net cash provided by financing activities 100
""")
    result = extract_financial_statements_pdf(pdf, enable_ocr=False)
    assert result["metrics"]["operating_cash_flow"]["value"] == 650
    assert result["metrics"]["investing_cash_flow"]["value"] == -300
    assert result["metrics"]["financing_cash_flow"]["value"] == 100
    assert result["statement_status"]["cash_flow"] == "AVAILABLE"



def test_split_year_header_does_not_block_amounts_on_following_line():
    values = _extract_page_values(
        "Revenue 2025 2024\n10,000 9,000", 15, "PDF text / label match", "income_statement"
    )
    assert values[0].value == 10000



def test_extreme_ratios_are_flagged_and_trace_back_to_pdf_inputs():
    def item(value, page, section, source):
        return {
            "value": value, "page": page, "section": section,
            "source_line": source, "confidence": "CANDIDATE",
        }

    result = {
        "metrics": {
            "revenue": item(100.0, 12, "income_statement", "Revenue 100"),
            "gross_profit": item(0.0035, 12, "income_statement", "Gross profit 0.0035"),
            "operating_income": item(19.9492, 12, "income_statement", "Operating income 19.9492"),
            "net_income": item(10293.1733, 12, "income_statement", "Net income 10293.1733"),
            "total_assets": item(210.0, 14, "balance_sheet", "Total assets 210"),
            "total_equity": item(64.85, 14, "balance_sheet", "Total equity 64.85"),
        }
    }
    analysis = analyze_financial_statements(result)
    assert analysis["ratios"]["Net margin (%)"] == 10293.1733
    assert analysis["ratios"]["ROA (%)"] > 100
    assert analysis["ratio_warnings"]
    by_metric = {row["Metric"]: row for row in analysis["ratio_details"]}
    assert by_metric["Net margin (%)"]["Numerator page"] == 12
    assert by_metric["Net margin (%)"]["Denominator page"] == 12
    assert by_metric["Net margin (%)"]["Status"] == "REVIEW REQUIRED"
    assert any("Operating margin exceeds gross margin" in warning for warning in analysis["ratio_warnings"])
