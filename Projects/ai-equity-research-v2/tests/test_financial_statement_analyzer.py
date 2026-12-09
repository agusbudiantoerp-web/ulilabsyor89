from io import BytesIO

import pytest
from pypdf import PdfWriter

from financial_statement_analyzer import (
    _number, _unit_scale, analyze_financial_statements, extract_financial_statements_pdf,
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


def test_explicit_statement_units_are_normalized_without_overwriting_reported_values():
    assert _unit_scale("Rp juta") == (1_000_000, "NORMALIZED — reported scale only; currency not converted")
    assert _unit_scale("USD millions") == (1_000_000, "NORMALIZED — reported scale only; currency not converted")
    assert _unit_scale("Rp miliar") == (1_000_000_000, "NORMALIZED — reported scale only; currency not converted")
    assert _unit_scale("As stated in report")[0] is None
    assert _unit_scale("Other / not stated")[0] is None


def test_extraction_preserves_reported_value_and_adds_explicit_normalized_value():
    result = extract_financial_statements_pdf(
        make_pdf("Income Statement\nRevenue 125\nNet income 25"),
        currency="IDR", unit="Rp juta", enable_ocr=False,
    )
    revenue = result["metrics"]["revenue"]
    assert revenue["value"] == 125
    assert revenue["reported_value"] == 125
    assert revenue["normalized_value"] == 125_000_000
    assert result["unit_scale_multiplier"] == 1_000_000
    assert "currency not converted" in revenue["normalization_status"]


def test_unknown_or_ambiguous_unit_never_creates_normalized_values():
    result = extract_financial_statements_pdf(
        make_pdf("Income Statement\nRevenue 125"),
        currency="Other / not stated", unit="As stated in report", enable_ocr=False,
    )
    revenue = result["metrics"]["revenue"]
    assert revenue["value"] == 125
    assert revenue["normalized_value"] is None
    assert result["unit_scale_multiplier"] is None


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

def test_scanned_pdf_ocr_extracts_review_only_values_when_system_tools_exist():
    import shutil
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    if not shutil.which("tesseract") or not shutil.which("pdftoppm"):
        pytest.skip("Tesseract and Poppler are required for the scanned-PDF OCR integration test.")

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not __import__("os").path.exists(font_path):
        pytest.skip("DejaVu Sans test font is unavailable.")

    image = Image.new("RGB", (1800, 2400), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(font_path, 58)
    lines = [
        "Consolidated Financial Statements",
        "Total revenue 125000",
        "Net income 18000",
        "Total assets 300000",
        "Total liabilities 190000",
        "Total equity 110000",
    ]
    y = 260
    for line in lines:
        draw.text((130, y), line, fill="black", font=font)
        y += 180

    pdf_output = BytesIO()
    page_width, page_height = A4
    pdf_canvas = canvas.Canvas(pdf_output, pagesize=A4)
    pdf_canvas.drawImage(ImageReader(image), 0, 0, width=page_width, height=page_height)
    pdf_canvas.save()

    result = extract_financial_statements_pdf(
        pdf_output.getvalue(), market="US", ticker="OCRTEST",
        reporting_period="FY2025", currency="USD", enable_ocr=True,
    )

    assert result["metrics"]["revenue"]["value"] == 125000
    assert result["metrics"]["net_income"]["value"] == 18000
    assert result["metrics"]["revenue"]["page"] == 1
    assert result["metrics"]["revenue"]["confidence"] == "REVIEW"
    assert result["metrics"]["revenue"]["extraction_method"].startswith("OCR Tesseract")
    assert result["analyst_review_required"] is True
    assert result["status"] == "REVIEW REQUIRED"

def test_specific_financial_labels_are_not_captured_by_shorter_overlapping_labels():
    pdf = make_pdf("""Income Statement
Revenue 10000
Cost of revenue 6000
Gross profit 4000
Operating income 2000
Net income 1000
Balance Sheet
Total current assets 5000
Total assets 20000
Total current liabilities 2500
Total liabilities 12000
Total equity 8000
""")
    result = extract_financial_statements_pdf(pdf, enable_ocr=False)
    metrics = result["metrics"]
    assert metrics["revenue"]["value"] == 10000
    assert metrics["cost_of_revenue"]["value"] == 6000
    assert metrics["gross_profit"]["value"] == 4000
    assert metrics["operating_income"]["value"] == 2000
    assert metrics["current_assets"]["value"] == 5000
    assert metrics["total_assets"]["value"] == 20000
    assert metrics["current_liabilities"]["value"] == 2500
    assert metrics["total_liabilities"]["value"] == 12000

def test_pdf_page_limit_accepts_1500_pages_and_preserves_last_page_provenance(monkeypatch):
    import financial_statement_analyzer as analyzer

    class FakePage:
        def __init__(self, number):
            self.number = number

        def extract_text(self):
            return "Revenue 98765" if self.number == 1500 else ""

    class FakeReader:
        def __init__(self, _stream):
            self.is_encrypted = False
            self.pages = [FakePage(number) for number in range(1, 1501)]

    monkeypatch.setattr(analyzer, "PdfReader", FakeReader)
    result = analyzer.extract_financial_statements_pdf(
        b"%PDF-test-document", enable_ocr=False
    )

    assert analyzer.MAX_PAGES == 1500
    assert result["page_count"] == 1500
    assert result["pages_read"] == 1500
    assert result["metrics"]["revenue"]["value"] == 98765
    assert result["metrics"]["revenue"]["page"] == 1500


def test_pdf_page_limit_rejects_documents_above_1500_pages(monkeypatch):
    import financial_statement_analyzer as analyzer

    class FakeReader:
        def __init__(self, _stream):
            self.is_encrypted = False
            self.pages = [object() for _ in range(1501)]

    monkeypatch.setattr(analyzer, "PdfReader", FakeReader)
    with pytest.raises(ValueError, match="1500 halaman"):
        analyzer.extract_financial_statements_pdf(
            b"%PDF-test-document", enable_ocr=False
        )

