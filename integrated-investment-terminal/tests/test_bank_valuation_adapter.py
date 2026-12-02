import unittest

from adapters.bank_valuation import bank_rim_to_snapshot


class BankValuationAdapterTests(unittest.TestCase):
    def setUp(self):
        self.result = {
            "available": True,
            "method": "Residual Income Model (RIM)",
            "currency": "IDR",
            "current_price": 9500,
            "intrinsic_value_per_share": 11250.5,
            "data_quality_status": "REVIEW REQUIRED",
            "assumptions": {
                "expected_roe": 0.15,
                "cost_of_equity": 0.12,
                "stable_growth": 0.04,
                "years": 5,
            },
            "warnings": ["ROE source requires review"],
        }
        self.kwargs = {
            "owner_id": "issuer|subject",
            "entity_id": "BBCA",
            "as_of": "2026-12-02T08:00:00+07:00",
            "snapshot_id": "bbca-rim-20261202",
            "input_payload": {"book_equity": 1000, "shares": 100, "period": "2026-Q3"},
        }

    def test_maps_per_share_values_without_mislabeling_total_equity(self):
        snapshot = bank_rim_to_snapshot(self.result, **self.kwargs)
        self.assertEqual(snapshot.equity_value, None)
        self.assertEqual(snapshot.enterprise_value, None)
        self.assertEqual(snapshot.equity_value_per_share, "11250.5")
        self.assertEqual(snapshot.current_price_per_share, "9500")
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

    def _verified_quality_evidence(self):
        return {
            "status": "VERIFIED",
            "core_fundamentals_attestation_valid": True,
            "source_url_valid_https": True,
            "source_url_official": True,
            "source_confirmed": True,
            "source_period_matches_financials": True,
            "fundamental_freshness_status": "CURRENT",
            "missing_fields": [],
            "document_provenance": {"sha256": "a" * 64},
            "metrics": {
                "NPL gross (%)": 2.1,
                "CAR (%)": 24.0,
                "LDR (%)": 85.0,
                "NIM (%)": 5.5,
                "Official reported ROE (%)": 18.0,
            },
            "checks": [{"Check": "Core filing reconciliation", "Status": "PASS"}],
        }

    def test_status_label_alone_cannot_produce_verified_snapshot(self):
        result = dict(self.result, data_quality_status="VERIFIED")
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

    def test_verified_snapshot_requires_complete_filing_evidence(self):
        result = dict(
            self.result,
            data_quality_status="VERIFIED",
            data_quality=self._verified_quality_evidence(),
        )
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "VERIFIED")

        result["data_quality"]["core_fundamentals_attestation_valid"] = False
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

        result["data_quality"]["core_fundamentals_attestation_valid"] = True
        result["data_quality"]["fundamental_freshness_status"] = "STALE"
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

        result["data_quality_status"] = "INSUFFICIENT DATA"
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "INSUFFICIENT_DATA")

    def test_preserves_insufficient_data_as_distinct_status(self):
        result = dict(self.result, data_quality_status="INSUFFICIENT DATA")
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "INSUFFICIENT_DATA")

    def test_verified_snapshot_requires_nonempty_passed_checks(self):
        result = dict(
            self.result,
            data_quality_status="VERIFIED",
            data_quality=self._verified_quality_evidence(),
        )
        result["data_quality"]["checks"] = []
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

    def test_verified_snapshot_rejects_non_numeric_required_bank_metrics(self):
        result = dict(
            self.result,
            data_quality_status="VERIFIED",
            data_quality=self._verified_quality_evidence(),
        )
        result["data_quality"]["metrics"]["NIM (%)"] = "not reported"
        snapshot = bank_rim_to_snapshot(result, **self.kwargs)
        self.assertEqual(snapshot.status, "REVIEW_REQUIRED")

    def test_rejects_unavailable_or_wrong_model_results(self):
        with self.assertRaises(ValueError):
            bank_rim_to_snapshot(dict(self.result, available=False), **self.kwargs)
        with self.assertRaises(ValueError):
            bank_rim_to_snapshot(dict(self.result, method="FCFF DCF"), **self.kwargs)

    def test_requires_assumptions_and_input_fingerprint_payload(self):
        with self.assertRaises(ValueError):
            bank_rim_to_snapshot(dict(self.result, assumptions={}), **self.kwargs)
        with self.assertRaises(ValueError):
            bank_rim_to_snapshot(self.result, **dict(self.kwargs, input_payload={}))


if __name__ == "__main__":
    unittest.main()
