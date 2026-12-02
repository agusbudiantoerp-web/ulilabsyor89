import unittest

from adapters.pevc_valuation import pevc_dcf_to_snapshot


class PEVCValuationAdapterTests(unittest.TestCase):
    def setUp(self):
        self.result = {"enterprise_value": 1250.5, "equity_value": 1050.5}
        self.kwargs = {
            "owner_id": "issuer|subject",
            "entity_id": "TARGET-001",
            "as_of": "2026-12-02T08:00:00+07:00",
            "snapshot_id": "target-dcf-001",
            "currency": "USD",
            "assumptions": {"wacc": 0.12, "terminal_growth": 0.03, "tax": 0.22},
            "input_payload": {"workbook_sha256": "c" * 64, "rows": 5},
        }

    def test_maps_enterprise_and_equity_totals(self):
        snapshot = pevc_dcf_to_snapshot(self.result, **self.kwargs)
        self.assertEqual(snapshot.market, "PRIVATE")
        self.assertEqual(snapshot.enterprise_value, "1250.5")
        self.assertEqual(snapshot.equity_value, "1050.5")
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

    def test_never_claims_source_verification(self):
        snapshot = pevc_dcf_to_snapshot(self.result, **self.kwargs)
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")
        self.assertTrue(any("verifikasi independen" in x for x in snapshot.warnings))

    def test_requires_complete_model_inputs(self):
        with self.assertRaises(ValueError):
            pevc_dcf_to_snapshot({"enterprise_value": 10}, **self.kwargs)
        with self.assertRaises(ValueError):
            pevc_dcf_to_snapshot(self.result, **dict(self.kwargs, assumptions={}))


if __name__ == "__main__":
    unittest.main()
