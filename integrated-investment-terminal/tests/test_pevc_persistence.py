import unittest

from pevc_persistence import PEVCRepository, _fingerprint, _json


class PEVCRepositoryContractTests(unittest.TestCase):
    def test_principal_is_hashed_for_owner_scope(self):
        repo = PEVCRepository("https://issuer.example|subject-123", connect=lambda: None)
        self.assertEqual(len(repo.owner_id), 64)
        self.assertNotIn("subject-123", repo.owner_id)
        self.assertEqual(repo.owner_id, _fingerprint("https://issuer.example|subject-123"))

    def test_empty_principal_rejected(self):
        with self.assertRaises(ValueError):
            PEVCRepository("  ")

    def test_unknown_kind_rejected_before_database_access(self):
        repo = PEVCRepository("https://issuer.example|subject-123", connect=lambda: self.fail("DB must not be called"))
        with self.assertRaises(ValueError):
            repo.save("arbitrary_table", "record-1", {}, entity_id="target-1")

    def test_invalid_identifiers_rejected(self):
        repo = PEVCRepository("https://issuer.example|subject-123", connect=lambda: self.fail("DB must not be called"))
        with self.assertRaises(ValueError):
            repo.save_source_document("../escape", "target-1", {})

    def test_atomic_package_validates_all_records_before_connecting(self):
        repo = PEVCRepository("https://issuer.example|subject-123", connect=lambda: self.fail("DB must not be called"))
        with self.assertRaises(ValueError):
            repo.save_review_package("target-1", {
                "source_document": {"record_id": "source-1", "payload": {"sha": "a"}},
                "investment_memo": {"record_id": "../invalid", "payload": {"memo": "x"}},
            })

    def test_verified_status_cannot_be_self_asserted(self):
        repo = PEVCRepository("https://issuer.example|subject-123", connect=lambda: self.fail("DB must not be called"))
        with self.assertRaises(ValueError):
            repo.save_source_document("doc-1", "target-1", {"source": "example"}, status="VERIFIED")

    def test_non_finite_payload_rejected(self):
        with self.assertRaises(ValueError):
            _json({"irr": float("nan")})

    def test_non_finite_model_values_normalize_to_null(self):
        self.assertEqual(_json({"irr": float("nan")}), '{"irr":null}')

    def test_payload_fingerprint_is_deterministic(self):
        self.assertEqual(_json({"b": 2, "a": 1}), _json({"a": 1, "b": 2}))


if __name__ == "__main__":
    unittest.main()
