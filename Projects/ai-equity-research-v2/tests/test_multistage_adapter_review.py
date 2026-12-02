import unittest
from unittest.mock import patch

from multistage_adapter import calculate_multistage_dcf


class MultiStageReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "ticker": "ANTM.JK",
            "price": 2730.0,
            "currency": "IDR",
            "quote_currency": "IDR",
            "financial_currency": "IDR",
            "sector": "Basic Materials",
            "industry": "Metals & Mining",
            "ratios": {
                "Revenue": 1000.0,
                "EBITDA": 100.0,
                "Normalized EBITDA": 121.3,
                "Depreciation and amortization": 20.0,
                "EBIT": 80.0,
                "Total debt": 100.0,
                "Cash and equivalents": 50.0,
                "Shares outstanding": 100.0,
                "Capital expenditure": -50.0,
                "Accounts receivable": 100.0,
                "Inventory": 50.0,
                "Accounts payable": 60.0,
                "Tax Rate For Calcs": 0.22,
            },
        }
        self.assumptions = {
            "high_growth": 0.15,
            "transition_growth": 0.08,
            "stable_growth": 0.03,
            "high_growth_years": 2,
            "transition_growth_years": 2,
            "wacc": 0.12,
            "terminal_growth": 0.025,
        }

    @patch("multistage_adapter.project_multistage_dcf")
    def test_material_normalized_ebitda_gap_blocks_valuation_without_override(self, project):
        result = calculate_multistage_dcf(self.data, self.assumptions, years=5)

        self.assertFalse(result["available"])
        self.assertEqual(result["review_status"], "REVIEW REQUIRED")
        self.assertIn("Requires Manual Review", result["reason"])
        self.assertTrue(any("Normalized EBITDA berbeda" in x for x in result["warnings"]))
        project.assert_not_called()

    @patch("multistage_adapter.project_multistage_dcf")
    def test_material_normalized_ebitda_gap_allows_explicit_override(self, project):
        project.return_value = {"available": True, "forecast": []}
        result = calculate_multistage_dcf(
            self.data, self.assumptions, years=5,
            allow_data_quality_override=True,
        )

        self.assertTrue(result["available"])
        self.assertTrue(result["ebitda_review_required"])
        self.assertTrue(result["data_quality_override"])
        self.assertEqual(result["review_status"], "REVIEW REQUIRED")
        project.assert_called_once()

    @patch("multistage_adapter.project_multistage_dcf")
    def test_critical_financial_period_warning_still_blocks_without_override(self, project):
        self.data["data_quality_warnings"] = [
            "Periode laporan laba rugi dan neraca berbeda."
        ]
        result = calculate_multistage_dcf(self.data, self.assumptions, years=5)

        self.assertFalse(result["available"])
        self.assertEqual(result["review_status"], "REVIEW REQUIRED")
        project.assert_not_called()

    @patch("multistage_adapter.project_multistage_dcf")
    def test_critical_warning_requires_explicit_override(self, project):
        self.data["data_quality_warnings"] = [
            "Periode laporan laba rugi dan neraca berbeda."
        ]
        project.return_value = {"available": True, "forecast": []}
        result = calculate_multistage_dcf(
            self.data, self.assumptions, years=5,
            allow_data_quality_override=True,
        )

        self.assertTrue(result["available"])
        self.assertTrue(result["data_quality_override"])
        self.assertEqual(result["review_status"], "REVIEW REQUIRED")


if __name__ == "__main__":
    unittest.main()
