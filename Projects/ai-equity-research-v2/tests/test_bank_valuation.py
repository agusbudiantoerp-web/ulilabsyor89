import unittest
from io import BytesIO
import pandas as pd

from bank_valuation import calculate_bank_valuation
from bank_data_quality import assess_bank_data
from reports import make_excel_report, make_pdf_report
from bank_filing_collector import extract_core_statement_candidates_from_pdf_text


def sample_bank():
    return {
        "ticker": "BBCA.JK",
        "company": "PT Bank Central Asia Tbk",
        "sector": "Financial Services",
        "industry": "Banks - Regional",
        "price": 6000.0,
        "currency": "IDR",
        "quote_currency": "IDR",
        "financial_currency": "IDR",
        "ratios": {
            "Total stockholders equity": 250_000_000_000_000,
            "Shares outstanding": 123_000_000_000,
            "Net income attributable to parent": 50_000_000_000_000,
            "ROE (%)": 20.0,
        },
    }


class BankValuationTests(unittest.TestCase):
    def test_core_statement_candidates_preserve_raw_values_and_never_auto_apply(self):
        source_text = """[[PAGE:12]]
        Total equity attributable to owners of the parent 250,000,000
        Profit for the period attributable to owners of the parent 50,000,000
        Outstanding shares 123,000,000
        Average equity attributable to owners of the parent 245,000,000
        """
        result = extract_core_statement_candidates_from_pdf_text(
            source_text,
            source_url="https://www.bca.co.id/investor/report.pdf",
            source_name="BCA quarterly report",
            period="2026-09-30",
            document_sha256="a" * 64,
        )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertFalse(result["auto_applied_to_rim"])
        self.assertEqual(result["missing_core_candidates"], [])
        self.assertEqual(result["core_candidates"]["equity"]["raw_value"], "250,000,000")
        self.assertIsNone(result["core_candidates"]["equity"]["normalized_value"])
        self.assertEqual(result["core_candidates"]["equity"]["page"], 12)

    def test_core_candidate_does_not_merge_adjacent_comparative_columns(self):
        source_text = """[[PAGE:7]]
        Total equity attributable to owners of the parent 250,000,000 230,000,000
        """
        result = extract_core_statement_candidates_from_pdf_text(
            source_text,
            source_url="https://www.bca.co.id/investor/report.pdf",
            source_name="BCA comparative statements",
            period="2026-09-30",
        )
        candidate = result["core_candidates"]["equity"]
        self.assertEqual(candidate["raw_value"], "250,000,000")
        self.assertIn("230,000,000", candidate["source_line"])
        self.assertIsNone(candidate["normalized_value"])
        self.assertEqual(candidate["confidence"], "REVIEW")

    def test_rim_returns_intrinsic_value_and_outputs(self):
        result = calculate_bank_valuation(
            sample_bank(), expected_roe=0.18, cost_of_equity=0.12,
            stable_growth=0.04, years=5
        )
        self.assertTrue(result["available"])
        self.assertGreater(result["intrinsic_value_per_share"], 0)
        self.assertIsInstance(result["forecast"], pd.DataFrame)
        self.assertEqual(len(result["forecast"]), 5)
        self.assertEqual(len(result["scenarios"]), 3)
        self.assertEqual(result["sensitivity"].shape[0], 3)

    def test_calculated_roe_prefers_net_income_over_average_equity(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 240_000_000_000_000
        result = calculate_bank_valuation(data)
        self.assertTrue(result["available"])
        self.assertAlmostEqual(result["assumptions"]["expected_roe"], 50_000_000_000_000 / 240_000_000_000_000)
        self.assertEqual(result["roe_source"], "Calculated net income / average reported equity")

    def test_bank_quality_requires_official_source_period_and_all_ratios(self):
        data = sample_bank()
        incomplete = assess_bank_data(data)
        self.assertEqual(incomplete["status"], "REVIEW REQUIRED")
        verified = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
            },
            source_name="Official quarterly bank publication",
            source_period="2026-09-30",
        )
        self.assertEqual(verified["status"], "REVIEW REQUIRED")
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30 00:00:00"
        data["latest_financial_period"] = "2026-09-30 00:00:00"
        data["core_fundamentals_official"] = True  # Legacy flag must not confer VERIFIED.
        data["core_fundamentals_attestation"] = {
            "ticker": "BBCA",
            "period": "2026-09-30",
            "currency": "IDR",
            "unit": "IDR",
            "source_name": "BCA official quarterly financial statements",
            "document_sha256": "a" * 64,
            "source_url": "https://www.bca.co.id/investor/quarterly-report.pdf",
            "analyst_confirmed": True,
            "pages": {"equity": 12, "net_income": 8, "shares": 12, "average_equity": 8},
            "values": {
                "equity": 250_000_000_000_000,
                "net_income": 50_000_000_000_000,
                "shares": 123_000_000_000,
                "average_equity": 245_000_000_000_000,
            },
            "equity_basis": "Equity attributable to owners of parent",
            "earnings_basis": "Profit attributable to owners of parent; nine-month period",
            "shares_basis": "Issued and outstanding ordinary shares; treasury shares excluded",
            "average_equity_basis": "Average opening and closing equity attributable to owners of parent",
        }
        verified = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
                "Official reported ROE (%)": 20.41,
            },
            source_name="Official quarterly bank publication",
            source_period="2026-09-30",
            source_url="https://www.bca.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(verified["status"], "VERIFIED")
        self.assertTrue(verified["source_period_matches_financials"])

    def test_bank_valuation_passes_bridge_attestation_into_quality_gate(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        data["core_fundamentals_attestation"] = {
            "ticker": "BBCA", "period": "2026-09-30", "currency": "IDR", "unit": "IDR",
            "source_name": "BCA official quarterly statements",
            "document_sha256": "a" * 64,
            "source_url": "https://www.bca.co.id/investor/report.pdf",
            "analyst_confirmed": True,
            "pages": {"equity": 12, "net_income": 8, "shares": 12, "average_equity": 8},
            "values": {
                "equity": 250_000_000_000_000,
                "net_income": 50_000_000_000_000,
                "shares": 123_000_000_000,
                "average_equity": 245_000_000_000_000,
            },
            "equity_basis": "Equity attributable to owners of parent",
            "earnings_basis": "Profit attributable to owners of parent; nine-month period",
            "shares_basis": "Issued and outstanding ordinary shares",
            "average_equity_basis": "Average parent-attributable equity",
        }
        result = calculate_bank_valuation(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
                "Official reported ROE (%)": 20.41,
            },
            source_name="BCA official quarterly statements",
            source_period="2026-09-30",
            source_url="https://www.bca.co.id/investor/report.pdf",
            source_confirmed=True,
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["data_quality_status"], "VERIFIED")

    def test_legacy_boolean_alone_cannot_mark_core_fundamentals_official(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        data["core_fundamentals_official"] = True
        result = assess_bank_data(data)
        self.assertFalse(result["core_fundamentals_attestation_valid"])
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertTrue(any("Structured core-fundamentals attestation is missing" in note for note in result["notes"]))

    def test_core_attestation_rejects_mismatched_rim_values(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        data["core_fundamentals_attestation"] = {
            "ticker": "BBCA", "period": "2026-09-30", "currency": "IDR", "unit": "IDR",
            "source_name": "BCA filing",
            "document_sha256": "a" * 64, "source_url": "https://www.bca.co.id/report.pdf",
            "analyst_confirmed": True,
            "pages": {"equity": 1, "net_income": 2, "shares": 3, "average_equity": 2},
            "values": {"equity": 1, "net_income": 50_000_000_000_000,
                       "shares": 123_000_000_000, "average_equity": 245_000_000_000_000},
            "equity_basis": "Parent equity", "earnings_basis": "Parent earnings",
            "shares_basis": "Outstanding shares", "average_equity_basis": "Average parent equity",
        }
        result = assess_bank_data(data)
        self.assertFalse(result["core_fundamentals_attestation_valid"])
        self.assertTrue(any("does not reconcile" in reason for reason in result["core_fundamentals_attestation_reasons"]))

    def test_bank_quality_requires_official_roe_even_when_other_fields_are_complete(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
            },
            source_name="Official quarterly bank publication",
            source_period="2026-09-30",
            source_url="https://www.bca.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertTrue(any("Official reported ROE is missing" in note for note in result["notes"]))

    def test_bank_quality_blocks_verified_when_official_roe_conflicts_with_calculated_roe(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
                "Official reported ROE (%)": 28.0,
            },
            source_name="Official quarterly bank publication",
            source_period="2026-09-30",
            source_url="https://www.bca.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertTrue(any(
            row.get("Check") == "Official filing ROE vs calculated ROE"
            and row.get("Status") == "REVIEW REQUIRED"
            for row in result["checks"]
        ))

    def test_bank_quality_blocks_verified_when_filing_period_differs(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30 00:00:00"
        data["latest_financial_period"] = "2026-09-30 00:00:00"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
            },
            source_name="Official quarterly bank publication",
            source_period="2026-06-30",
            source_url="https://www.bca.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertFalse(result["source_period_matches_financials"])
        self.assertTrue(any("period" in note.lower() for note in result["notes"]))

    def test_untrusted_https_domain_cannot_mark_bank_data_verified(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
                "Official reported ROE (%)": 20.41,
            },
            source_name="Claimed official quarterly publication",
            source_period="2026-09-30",
            source_url="https://examplebank.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertTrue(result["source_url_valid_https"])
        self.assertFalse(result["source_url_official"])
        self.assertTrue(any("approved domain" in note for note in result["notes"]))

    def test_official_domain_must_match_the_bank_issuer(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
                "Official reported ROE (%)": 20.41,
            },
            source_name="Issuer filing",
            source_period="2026-09-30",
            source_url="https://www.bri.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertTrue(result["source_url_valid_https"])
        self.assertFalse(result["source_url_official"])
        self.assertEqual(result["status"], "REVIEW REQUIRED")

    def test_bank_quality_rejects_invalid_or_credentialed_source_urls(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
            },
            source_name="Official quarterly bank publication",
            source_period="2026-09-30",
            source_url="https://analyst:secret@examplebank.co.id/report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertFalse(result["source_url_valid_https"])

    def test_stale_fundamentals_are_flagged_against_market_price(self):
        data = sample_bank()
        data["latest_price_date"] = "2026-11-27"
        data["latest_balance_period"] = "2025-12-31"
        data["latest_financial_period"] = "2025-12-31"
        result = assess_bank_data(data)
        self.assertEqual(result["fundamental_freshness_status"], "STALE")
        self.assertGreater(result["price_fundamental_gap_days"], 150)
        self.assertTrue(any(
            row["Check"] == "Market price vs fundamental reporting-period gap"
            and row["Status"] == "REVIEW REQUIRED"
            for row in result["checks"]
        ))

    def test_rim_core_input_provenance_is_explicit_and_requires_review(self):
        data = sample_bank()
        data["data_source"] = "Yahoo Finance"
        data["latest_balance_period"] = "2025-12-31"
        data["latest_financial_period"] = "2025-12-31"
        result = assess_bank_data(data)
        self.assertEqual(result["core_input_provenance"]["provider"], "Yahoo Finance")
        self.assertEqual(result["core_input_provenance"]["balance_sheet_period"], "2025-12-31")
        self.assertTrue(any(
            row["Check"] == "RIM core input provenance"
            and row["Status"] == "REVIEW REQUIRED"
            for row in result["checks"]
        ))

    def test_fundamental_freshness_is_unknown_when_dates_are_missing(self):
        result = assess_bank_data(sample_bank())
        self.assertEqual(result["fundamental_freshness_status"], "UNKNOWN")
        self.assertIsNone(result["price_fundamental_gap_days"])

    def test_official_filing_roe_is_used_and_labeled(self):
        data = sample_bank()
        result = calculate_bank_valuation(
            data,
            manual_metrics={"Official reported ROE (%)": 18.13},
            cost_of_equity=0.12,
            stable_growth=0.04,
        )
        self.assertTrue(result["available"])
        self.assertAlmostEqual(result["assumptions"]["expected_roe"], 0.1813)
        self.assertEqual(
            result["roe_source"],
            "Analyst-entered official filing ROE (not independently verified)",
        )
        self.assertEqual(
            result["data_quality"]["metrics"]["Official reported ROE (%)"],
            18.13,
        )

    def test_invalid_official_filing_roe_is_rejected_from_metrics(self):
        result = assess_bank_data(
            sample_bank(),
            manual_metrics={
                "Official reported ROE (%)": 250,
                "NPL gross (%)": 2.5,
                "CAR (%)": 20,
                "LDR (%)": 80,
                "NIM (%)": 5,
            },
        )
        self.assertIsNone(result["metrics"]["Official reported ROE (%)"])
        self.assertTrue(any(
            row["Check"] == "Official reported ROE (%)"
            and row["Status"] == "INVALID"
            for row in result["checks"]
        ))

    def test_bank_quality_marks_missing_core_fields_insufficient(self):
        data = sample_bank()
        data["ratios"]["Shares outstanding"] = None
        result = assess_bank_data(data)
        self.assertEqual(result["status"], "INSUFFICIENT DATA")
        self.assertIn("Shares outstanding", result["missing_fields"])

    def test_manual_bank_ratios_reject_out_of_range_values(self):
        result = assess_bank_data(
            sample_bank(),
            manual_metrics={
                "NPL gross (%)": 120, "CAR (%)": 20,
                "LDR (%)": 80, "NIM (%)": 5,
            },
        )
        self.assertTrue(any(row["Status"] == "INVALID" for row in result["checks"]))
        self.assertIsNone(result["metrics"]["NPL gross (%)"])

    def test_rejects_missing_book_equity(self):
        data = sample_bank()
        data["ratios"]["Total stockholders equity"] = None
        result = calculate_bank_valuation(data, expected_roe=0.18)
        self.assertFalse(result["available"])
        self.assertIn("equity", result["reason"].lower())

    def test_rejects_cost_of_equity_not_above_growth(self):
        result = calculate_bank_valuation(
            sample_bank(), expected_roe=0.18,
            cost_of_equity=0.04, stable_growth=0.04
        )
        self.assertFalse(result["available"])
        self.assertIn("lebih tinggi", result["reason"])

    def test_requires_fx_when_financial_currency_differs(self):
        data = sample_bank()
        data["financial_currency"] = "USD"
        result = calculate_bank_valuation(data, expected_roe=0.18)
        self.assertFalse(result["available"])
        self.assertIn("kurs FX", result["reason"])

    def test_applies_fx_to_per_share_value(self):
        data = sample_bank()
        data["financial_currency"] = "USD"
        result = calculate_bank_valuation(
            data, expected_roe=0.18, cost_of_equity=0.12,
            stable_growth=0.04, fx_rate=16000,
            fx_source_date="2026-11-06"
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["fx_rate_applied"], 16000)
        self.assertEqual(result["fx_source_date"], "2026-11-06")
        self.assertEqual(result["currency"], "IDR")

    def test_warns_when_expected_roe_equals_cost_of_equity(self):
        result = calculate_bank_valuation(
            sample_bank(), expected_roe=0.12,
            cost_of_equity=0.12, stable_growth=0.04, years=5
        )
        self.assertTrue(result["available"])
        self.assertAlmostEqual(result["roe_spread_pct_points"], 0.0)
        self.assertAlmostEqual(
            result["intrinsic_value_per_share"],
            result["book_value_per_share"],
            places=8,
        )
        self.assertTrue(any(
            "ROE hampir sama dengan cost of equity" in warning
            for warning in result["warnings"]
        ))

    def test_reports_negative_roe_spread(self):
        result = calculate_bank_valuation(
            sample_bank(), expected_roe=0.08,
            cost_of_equity=0.12, stable_growth=0.04, years=5
        )
        self.assertTrue(result["available"])
        self.assertAlmostEqual(result["roe_spread_pct_points"], -4.0)
        self.assertTrue(any(
            "penciptaan nilai ekonomi negatif" in warning
            for warning in result["warnings"]
        ))

    def test_rejects_invalid_years(self):
        result = calculate_bank_valuation(sample_bank(), expected_roe=0.18, years=0)
        self.assertFalse(result["available"])

    def test_bank_valuation_is_in_excel_and_pdf_reports(self):
        data = sample_bank()
        data.update({
            "as_of": "2026-11-27T00:00:00+00:00",
            "latest_price_date": "2026-11-27",
            "latest_financial_period": "2025-12-31",
            "latest_balance_period": "2025-12-31",
            "latest_cashflow_period": "2025-12-31",
            "change_pct": 1.0,
            "period_return_pct": 5.0,
            "trend": "Bullish",
            "rsi14": 55.0,
            "annualized_volatility_pct": 25.0,
            "data_source": "Test fixture",
            "data_quality_note": "Test only",
            "data_quality_warnings": [],
            "disclaimer": "Test only; not investment advice.",
            "history": pd.DataFrame([{
                "Date": "2026-11-27", "Open": 5900, "High": 6050,
                "Low": 5850, "Close": 6000, "Volume": 1000
            }]),
        })
        valuation = calculate_bank_valuation(
            data, expected_roe=0.18, cost_of_equity=0.12,
            stable_growth=0.04, years=5
        )
        workbook = pd.ExcelFile(BytesIO(
            make_excel_report(data, bank_valuation=valuation)
        ))
        self.assertIn("Bank Valuation", workbook.sheet_names)
        self.assertIn("Bank RIM Forecast", workbook.sheet_names)
        self.assertIn("Bank Scenarios", workbook.sheet_names)
        self.assertIn("Bank Ratios", workbook.sheet_names)
        self.assertIn("Bank Data Checks", workbook.sheet_names)
        pdf = make_pdf_report(data, bank_valuation=valuation)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_base_scenario_and_sensitivity_center_reconcile_to_main_rim(self):
        result = calculate_bank_valuation(
            sample_bank(), expected_roe=0.18,
            cost_of_equity=0.12, stable_growth=0.04, years=5
        )
        self.assertTrue(result["available"])
        base_row = result["scenarios"].loc[
            result["scenarios"]["Scenario"] == "Base"
        ].iloc[0]
        self.assertAlmostEqual(
            base_row["Intrinsic value / share"],
            result["intrinsic_value_per_share"],
            places=8,
        )
        center_row = result["sensitivity"].loc[
            (result["sensitivity"]["Cost of equity"] - 0.12).abs() < 1e-12
        ].iloc[0]
        self.assertAlmostEqual(
            center_row["ROE 18.0%"],
            result["intrinsic_value_per_share"],
            places=8,
        )

    def test_scenario_values_are_ordered_for_monotonic_assumptions(self):
        result = calculate_bank_valuation(
            sample_bank(), expected_roe=0.18,
            cost_of_equity=0.12, stable_growth=0.04, years=5
        )
        self.assertTrue(result["available"])
        values = result["scenarios"].set_index("Scenario")["Intrinsic value / share"]
        self.assertLess(values["Bear"], values["Base"])
        self.assertLess(values["Base"], values["Bull"])

    def test_stale_fundamentals_block_verified_even_when_filing_inputs_are_complete(self):
        data = sample_bank()
        data["ratios"]["Average stockholders equity"] = 245_000_000_000_000
        data["latest_price_date"] = "2026-12-01"
        data["latest_balance_period"] = "2025-12-31"
        data["latest_financial_period"] = "2025-12-31"
        result = assess_bank_data(
            data,
            manual_metrics={
                "NPL gross (%)": 2.5, "CAR (%)": 24.0,
                "LDR (%)": 85.0, "NIM (%)": 6.0,
                "Official reported ROE (%)": 20.41,
            },
            source_name="Official quarterly bank publication",
            source_period="2025-12-31",
            source_url="https://www.bca.co.id/investor/quarterly-report.pdf",
            source_confirmed=True,
        )
        self.assertEqual(result["fundamental_freshness_status"], "STALE")
        self.assertEqual(result["status"], "REVIEW REQUIRED")

    def test_future_fundamental_period_is_not_marked_current(self):
        data = sample_bank()
        data["latest_price_date"] = "2026-06-30"
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-09-30"
        result = assess_bank_data(data)
        self.assertEqual(result["fundamental_freshness_status"], "FUTURE")
        self.assertEqual(result["price_fundamental_gap_days"], -92)
        self.assertEqual(result["status"], "REVIEW REQUIRED")

    def test_balance_sheet_and_income_statement_period_mismatch_requires_review(self):
        data = sample_bank()
        data["latest_price_date"] = "2026-11-27"
        data["latest_balance_period"] = "2026-09-30"
        data["latest_financial_period"] = "2026-06-30"
        result = assess_bank_data(data)
        self.assertEqual(result["fundamental_freshness_status"], "PERIOD MISMATCH")
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertTrue(any(
            row["Check"] == "Balance sheet vs income statement reporting period"
            and row["Status"] == "REVIEW REQUIRED"
            for row in result["checks"]
        ))


if __name__ == "__main__":
    unittest.main()
