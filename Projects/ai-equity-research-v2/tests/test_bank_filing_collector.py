import unittest
from bank_filing_collector import FilingRetrievalError, _validate_official_url, extract_metrics_from_pdf_text, extract_bmri_q3_2026_metrics_from_pdf_text

class BankFilingCollectorTests(unittest.TestCase):
    def test_extracts_bmri_bank_only_9m26_metrics_with_scope_and_pages(self):
        text = """[[PAGE:23]]
Ratios (in %)
RoE – after tax (excl. MI) | 18.4 | 20.8 | 2.38pts | 19.0 | 21.6 | 2.59pts
NIM | 4.78 | 4.43 | -35bps | 4.58 | 4.19 | -38bps
Loan to Deposit Ratio (LDR) - Bank Entity | 92.2 | 90.8 | -1.48pts | 92.6 | 91.2 | -1.35pts
CAR | 20.1 | 18.7 | -1.34pts | 19.0 | 18.4 | -65bps
NPL Ratio | 1.06 | 1.02 | -4bps | 1.03 | 0.98 | -5bps
"""
        result = extract_bmri_q3_2026_metrics_from_pdf_text(
            text, source_url="https://www.bankmandiri.co.id/report.pdf",
            source_name="BMRI 3Q26 Results Presentation",
            period="2026-09-30", document_sha256="bmrihash",
        )
        metrics = result["metrics"]
        self.assertEqual(metrics["Official reported ROE (%)"]["value"], 21.6)
        self.assertEqual(metrics["NIM (%)"]["value"], 4.19)
        self.assertEqual(metrics["LDR (%)"]["value"], 91.2)
        self.assertEqual(metrics["CAR (%)"]["value"], 18.4)
        self.assertEqual(metrics["CAR (%)"]["page"], 23)
        self.assertNotIn("NPL gross (%)", metrics)
        self.assertIn("NPL gross (%)", result["missing_metrics"])
        self.assertTrue(result["analyst_review_required"])

    def test_rejects_non_allowlisted_or_non_https_urls(self):
        for url in ("http://bri.co.id/report.pdf", "https://evil.example/report.pdf", "https://user:pass@bri.co.id/report.pdf"):
            with self.subTest(url=url), self.assertRaises(FilingRetrievalError):
                _validate_official_url(url)

    def test_extracts_values_with_period_and_provenance(self):
        text = "Kewajiban Penyediaan Modal Minimum (KPMM) | 20,62 | 23,01\n5. NPL gross | 3,07 | 3,29\n10. Return on Equity (ROE) 3) | 22,11 | 20,44\n11. Return on Equity (ROE) 4) | 18,13 | 16,48\n12. Net Interest Margin (NIM) | 6,16 | 6,53\n15. Loan to Deposit Ratio (LDR) | 88,22 | 87,05"
        result = extract_metrics_from_pdf_text(text, source_url="https://bri.co.id/report.pdf",
            source_name="BRI Q3 report", period="2026-09-30", document_sha256="abc123", roe_definition_mode="bri_q3_2026")
        metrics = result["metrics"]
        self.assertEqual(metrics["NPL gross (%)"]["value"], 3.07)
        self.assertEqual(metrics["CAR (%)"]["value"], 20.62)
        self.assertEqual(metrics["Official reported ROE (%)"]["value"], 18.13)
        self.assertEqual(metrics["NIM (%)"]["value"], 6.16)
        self.assertEqual(metrics["LDR (%)"]["value"], 88.22)
        self.assertEqual(metrics["LDR (%)"]["page"], 1)
        self.assertEqual(metrics["NPL gross (%)"]["period"], "2026-09-30")
        self.assertEqual(metrics["NPL gross (%)"]["source_url"], "https://bri.co.id/report.pdf")
        self.assertNotIn("LDR (%)", result["missing_metrics"])
        self.assertEqual(result["status"], "REVIEW REQUIRED")


    def test_extracts_values_when_pdf_splits_table_cells_across_lines(self):
        text = "5. NPL gross\n3,07\n3,29\n6. NPL net\n1,00\n1,04"
        result = extract_metrics_from_pdf_text(text, source_url="https://bri.co.id/report.pdf",
            source_name="BRI Q3 report", period="2026-09-30")
        self.assertEqual(result["metrics"]["NPL gross (%)"]["value"], 3.07)

    def test_extracts_values_when_split_cells_include_spaces(self):
        text = "5. NPL gross\n   3,07    3,29   \n6. NPL net\n1,00 1,04"
        result = extract_metrics_from_pdf_text(text, source_url="https://bri.co.id/report.pdf",
            source_name="BRI Q3 report", period="2026-09-30")
        self.assertEqual(result["metrics"]["NPL gross (%)"]["value"], 3.07)

    def test_generic_upload_does_not_assume_bri_roe_footnote_definition(self):
        result = extract_metrics_from_pdf_text(
            "Return on Equity (ROE) 4) | 18,13",
            source_url="https://bank.example/report.pdf", source_name="Other bank report",
            period="2026-09-30")
        self.assertNotIn("Official reported ROE (%)", result["metrics"])

    def test_uploaded_pdf_parser_requires_iso_period_and_valid_pdf(self):
        from bank_filing_collector import extract_uploaded_bank_filing
        with self.assertRaises(FilingRetrievalError):
            extract_uploaded_bank_filing(b"not a pdf", ticker="BBCA", source_name="test",
                period="2026-09-30")
        with self.assertRaises(FilingRetrievalError):
            extract_uploaded_bank_filing(b"%PDF-fake", ticker="BBCA", source_name="test",
                period="30-09-2026")

    def test_ignores_kpmm_heading_and_date_before_ratio_row(self):
        text = "LAPORAN PERHITUNGAN KPMM BANK UMUM KONVENSIONAL\nPT BANK RAKYAT INDONESIA\nTanggal 30 September 2026\nRasio KPMM (%) | 20,62 | 22,99"
        result = extract_metrics_from_pdf_text(text, source_url="https://bri.co.id/report.pdf",
            source_name="BRI Q3 report", period="2026-09-30")
        self.assertEqual(result["metrics"]["CAR (%)"]["value"], 20.62)

    def test_does_not_promote_tier_one_roe(self):
        result = extract_metrics_from_pdf_text("Return on Equity (ROE) 3) 22,11",
            source_url="https://bri.co.id/report.pdf", source_name="BRI report", period="2026-09-30")
        self.assertNotIn("Official reported ROE (%)", result["metrics"])

    def test_scanned_uploaded_pdf_is_flagged_for_ocr_without_inventing_metrics(self):
        from io import BytesIO
        from pypdf import PdfWriter
        from bank_filing_collector import extract_uploaded_bank_filing

        buffer = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.write(buffer)
        result = extract_uploaded_bank_filing(
            buffer.getvalue(), ticker="BMRI", source_name="Scanned quarterly report",
            period="2026-09-30", source_url="https://issuer.example/report.pdf",
        )
        self.assertEqual(result["status"], "OCR REQUIRED")
        self.assertTrue(result["ocr_required"])
        self.assertEqual(result["metrics"], {})
        self.assertEqual(len(result["missing_metrics"]), 5)
        self.assertEqual(result["pages_read"], 1)
        self.assertTrue(result["document_sha256"])
        self.assertTrue(result["notes"])

if __name__ == "__main__":
    unittest.main()



def test_official_filing_document_provenance_is_preserved():
    from bank_data_quality import assess_bank_data

    metadata = {
        "document_sha256": "a" * 64,
        "pages_read": 12,
        "retrieved_at_utc": "2026-11-27T13:00:00+00:00",
        "extraction_method": "PDF text / label match",
        "document_title": "Official bank ratio report",
    }
    result = assess_bank_data({}, source_document_metadata=metadata)
    provenance = result["document_provenance"]
    assert provenance["sha256"] == "a" * 64
    assert provenance["pages_read"] == 12
    assert provenance["retrieved_at_utc"] == "2026-11-27T13:00:00+00:00"
    assert provenance["extraction_method"] == "PDF text / label match"
    assert provenance["document_title"] == "Official bank ratio report"
    assert result["status"] == "INSUFFICIENT DATA"


    def test_scanned_upload_uses_ocr_fallback_and_keeps_review_gate(self):
        from io import BytesIO
        from unittest.mock import patch
        from pypdf import PdfWriter
        from bank_filing_collector import extract_uploaded_bank_filing

        buffer = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.write(buffer)
        ocr_text = (
            "NPL gross 3.07 KPMM 20.62 "
            "Return on Equity ROE average total equity 18.13 "
            "Net Interest Margin NIM 6.16 Loan to Deposit Ratio LDR 88.22 "
            "This OCR output contains enough readable financial statement text."
        )
        with patch("bank_filing_collector._run_pdf_ocr", return_value=(ocr_text, "Tesseract OCR test")):
            result = extract_uploaded_bank_filing(
                buffer.getvalue(), ticker="BBRI", source_name="Scanned ratio report",
                period="2026-09-30", source_url="https://issuer.example/report.pdf",
            )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertEqual(result["extraction_method"], "Tesseract OCR test; extracted candidates require analyst review")
        self.assertTrue(result["analyst_review_required"])
        self.assertTrue(result["metrics"])
        self.assertEqual(result["metrics"]["NPL gross (%)"]["value"], 3.07)


    def test_ocr_can_target_a_later_page_and_preserves_original_page_number(self):
        from io import BytesIO
        from unittest.mock import patch
        from pypdf import PdfWriter
        from bank_filing_collector import _run_pdf_ocr

        buffer = BytesIO()
        writer = PdfWriter()
        for _ in range(25):
            writer.add_blank_page(width=612, height=792)
        writer.write(buffer)
        with patch("pdf2image.convert_from_bytes", return_value=[object()]) as convert:
            with patch("pytesseract.get_tesseract_version", return_value="5.0"):
                with patch("pytesseract.image_to_string", return_value="BMRI ratios table") as ocr:
                    text, method = _run_pdf_ocr(buffer.getvalue(), page_numbers=[23])
        self.assertIn("[[PAGE:23]]", text)
        self.assertIn("BMRI ratios table", text)
        self.assertIn("23", method)
        self.assertIn("English+Indonesian (eng+ind)", method)
        self.assertEqual(convert.call_args.kwargs["first_page"], 23)
        self.assertEqual(convert.call_args.kwargs["last_page"], 23)
        self.assertEqual(ocr.call_args.kwargs["lang"], "eng+ind")


class BCAOfficialFilingTests(unittest.TestCase):
    def test_bcca_official_registry_uses_allowlisted_https_source(self):
        from bank_filing_collector import BANK_FILING_REGISTRY
        config = BANK_FILING_REGISTRY["BBCA"]
        self.assertEqual(config["period"], "2026-09-30")
        self.assertIn("bca.co.id", config["url"])
        _validate_official_url(config["url"])

    def test_extracts_bca_published_bank_ratios_without_promoting_roe(self):
        text = """[[PAGE:4]]
        CAPITAL ADEQUACY RATIO | 27.51 | 29.94
        Gross NPL | 1.79 | 2.10
        Return on Equity (ROE) | 23.90 | 24.08
        Net Interest Margin (NIM) | 5.41 | 5.76
        Loan to Deposit Ratio (LDR) | 79.82 | 75.59
        """
        result = extract_metrics_from_pdf_text(
            text,
            source_url="https://pustaka.bca.co.id/official-report.pdf",
            source_name="BCA September 2026 Financial Ratios",
            period="2026-09-30",
            roe_definition_mode="bca_q3_2026",
        )
        metrics = result["metrics"]
        self.assertEqual(metrics["CAR (%)"]["value"], 27.51)
        self.assertEqual(metrics["NPL gross (%)"]["value"], 1.79)
        self.assertEqual(metrics["NIM (%)"]["value"], 5.41)
        self.assertEqual(metrics["LDR (%)"]["value"], 79.82)
        # The report's ROE is not silently mapped to the model's average-equity
        # definition; analyst review / explicit source confirmation remains required.
        self.assertEqual(metrics["Official reported ROE (%)"]["value"], 23.90)
        self.assertTrue(result["analyst_review_required"])
        self.assertEqual(result["status"], "REVIEW REQUIRED")


def test_bmri_extractor_uses_continuation_lines_relative_to_ratio_table():
    text = """Cover page
    Company overview
    Business highlights
    Financial summary
    Ratios (in %)
    RoE – after tax (excl. MI)
    18.4 | 20.8 | 2.38 | 19.0 | 21.6 | 2.59
    """
    result = extract_bmri_q3_2026_metrics_from_pdf_text(
        text,
        source_url="https://www.bankmandiri.co.id/report.pdf",
        source_name="BMRI 3Q26 Results Presentation",
        period="2026-09-30",
    )
    assert result["metrics"]["Official reported ROE (%)"]["value"] == 21.6
    assert result["metrics"]["Official reported ROE (%)"]["page"] == 1
