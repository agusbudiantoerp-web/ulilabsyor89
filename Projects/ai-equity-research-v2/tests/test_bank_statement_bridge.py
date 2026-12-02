import unittest

from bank_statement_bridge import (
    BankStatementBridgeError,
    validate_and_apply_official_statement,
)


def sample():
    data = {
        "ticker": "BBRI.JK",
        "latest_balance_period": "2026-09-30",
        "latest_financial_period": "2026-09-30",
        "ratios": {},
    }
    fields = {}
    for name, value, unit, basis in (
        ("equity", 300_000_000, "IDR_MILLION", "Equity attributable to owners of parent"),
        ("net_income", 42_000_000, "IDR_MILLION", "9M net profit attributable to parent"),
        ("shares", 151_000, "SHARES_MILLION", "Issued and outstanding ordinary shares"),
        ("average_equity", 280_000_000, "IDR_MILLION", "Average parent equity for 9M period"),
    ):
        fields[name] = {
            "value": value, "unit": unit, "page": 12,
            "basis": basis, "period": "2026-09-30",
        }
    packet = {
        "ticker": "BBRI", "period": "2026-09-30", "currency": "IDR",
        "source_name": "BRI Q3 2026 financial statements",
        "source_url": "https://bri.co.id/investor/financial-report.pdf",
        "document_sha256": "a" * 64, "analyst_confirmed": True,
        "fields": fields,
    }
    return data, packet


class BankStatementBridgeTests(unittest.TestCase):
    def test_valid_packet_normalizes_and_applies_rim_inputs(self):
        data, packet = sample()
        result = validate_and_apply_official_statement(data, packet)
        self.assertEqual(result["ratios"]["Total stockholders equity"], 300_000_000_000_000)
        self.assertEqual(result["ratios"]["Net income attributable to parent"], 42_000_000_000_000)
        self.assertEqual(result["ratios"]["Shares outstanding"], 151_000_000_000)
        self.assertAlmostEqual(result["ratios"]["Calculated ROE (%)"], 15.0)
        self.assertTrue(result["core_fundamentals_official"])
        self.assertEqual(result["core_fundamentals_attestation"]["ticker"], "BBRI")
        self.assertEqual(data["ratios"], {})

    def test_interim_net_income_is_annualized_before_roe_calculation(self):
        data, packet = sample()
        packet["net_income_annualization_factor"] = 4 / 3
        result = validate_and_apply_official_statement(data, packet)
        self.assertAlmostEqual(
            result["ratios"]["Net income attributable to parent"],
            56_000_000_000_000,
        )
        self.assertAlmostEqual(result["ratios"]["Calculated ROE (%)"], 20.0)
        self.assertAlmostEqual(
            result["core_fundamentals_attestation"]["net_income_annualization_factor"],
            4 / 3,
        )

    def test_official_filing_replaces_older_provider_statement_periods(self):
        data, packet = sample()
        data["latest_balance_period"] = "2025-12-31"
        data["latest_financial_period"] = "2025-12-31"
        result = validate_and_apply_official_statement(data, packet)
        self.assertEqual(result["latest_balance_period"], "2026-09-30")
        self.assertEqual(result["latest_financial_period"], "2026-09-30")

    def test_rejects_malformed_document_hash(self):
        data, packet = sample()
        packet["document_sha256"] = "not-a-sha256"
        with self.assertRaises(BankStatementBridgeError):
            validate_and_apply_official_statement(data, packet)

    def test_rejects_wrong_issuer_domain(self):
        data, packet = sample()
        packet["source_url"] = "https://example.com/report.pdf"
        with self.assertRaises(BankStatementBridgeError):
            validate_and_apply_official_statement(data, packet)

    def test_rejects_period_mismatch(self):
        data, packet = sample()
        packet["fields"]["net_income"]["period"] = "2026-06-30"
        with self.assertRaises(BankStatementBridgeError):
            validate_and_apply_official_statement(data, packet)

    def test_rejects_missing_analyst_confirmation(self):
        data, packet = sample()
        packet["analyst_confirmed"] = False
        with self.assertRaises(BankStatementBridgeError):
            validate_and_apply_official_statement(data, packet)

    def test_rejects_wrong_unit_for_shares(self):
        data, packet = sample()
        packet["fields"]["shares"]["unit"] = "IDR_MILLION"
        with self.assertRaises(BankStatementBridgeError):
            validate_and_apply_official_statement(data, packet)

    def test_negative_net_income_is_preserved(self):
        data, packet = sample()
        packet["fields"]["net_income"]["value"] = -2_500_000
        result = validate_and_apply_official_statement(data, packet)
        self.assertEqual(result["ratios"]["Net income attributable to parent"], -2_500_000_000_000)


if __name__ == "__main__":
    unittest.main()
