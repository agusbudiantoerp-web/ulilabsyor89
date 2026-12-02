import unittest

from pevc_persistence import PEVCRepository, _fingerprint, _json


class _FakeTransaction:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, query, params=None):
        sql = " ".join(query.split())
        if sql.startswith("INSERT INTO pevc_source_documents"):
            _, record_id, entity_id, status, _, digest, source, _ = params
            if record_id in self.connection.records:
                self.result = None
            else:
                row = (record_id, entity_id, status, digest, source, "2026-12-03T00:00:00+00:00")
                self.connection.records[record_id] = row
                self.result = (record_id, digest, row[5])
        elif sql.startswith("SELECT record_id, entity_id, status, payload_sha256, source_fingerprint, created_at FROM pevc_source_documents"):
            self.result = self.connection.records.get(params[1])
        elif sql.startswith("INSERT INTO pevc_audit_events"):
            self.connection.audit_events += 1
            self.result = None
        else:
            self.result = None

    def fetchone(self):
        return self.result


class _FakeConnection:
    def __init__(self):
        self.records = {}
        self.audit_events = 0
        self._cursor = _FakeCursor(self)

    def transaction(self):
        return _FakeTransaction()

    def cursor(self):
        return self._cursor

    def close(self):
        pass


class PEVCRepositoryContractTests(unittest.TestCase):
    def test_principal_is_hashed_for_owner_scope(self):
        repo = PEVCRepository("https://issuer.example|subject-123", connect=lambda: None)
        self.assertEqual(len(repo.owner_id), 64)
        self.assertNotIn("subject-123", repo.owner_id)
        self.assertEqual(repo.owner_id, _fingerprint("https://issuer.example|subject-123"))

    def test_empty_principal_rejected(self):
        with self.assertRaises(ValueError):
            PEVCRepository("  ")

    def test_malformed_oidc_principals_rejected(self):
        for principal in ("subject-only", "http://issuer.example|subject",
                          "https://issuer.example|   ", "https://bad issuer|subject"):
            with self.subTest(principal=principal):
                with self.assertRaises(ValueError):
                    PEVCRepository(principal)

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

    def test_non_finite_model_values_are_rejected(self):
        for invalid in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=invalid):
                with self.assertRaises(ValueError):
                    _json({"irr": invalid})

    def test_boolean_payload_values_remain_booleans(self):
        self.assertEqual(_json({"is_verified": True, "is_rejected": False}),
                         '{"is_rejected":false,"is_verified":true}')

    def test_identical_retry_does_not_emit_duplicate_create_audit(self):
        connection = _FakeConnection()
        repo = PEVCRepository(
            "https://issuer.example|subject-123",
            connect=lambda: connection,
        )
        first = repo.save_source_document("doc-1", "target-1", {"amount": 10})
        retry = repo.save_source_document("doc-1", "target-1", {"amount": 10})
        self.assertEqual(first["payload_sha256"], retry["payload_sha256"])
        self.assertEqual(len(connection.records), 1)
        self.assertEqual(connection.audit_events, 1)

    def test_conflicting_retry_is_rejected_without_audit_event(self):
        connection = _FakeConnection()
        repo = PEVCRepository(
            "https://issuer.example|subject-123",
            connect=lambda: connection,
        )
        repo.save_source_document("doc-1", "target-1", {"amount": 10})
        with self.assertRaises(RuntimeError):
            repo.save_source_document("doc-1", "target-1", {"amount": 20})
        self.assertEqual(connection.audit_events, 1)

    def test_identical_payload_with_conflicting_entity_or_status_is_rejected(self):
        connection = _FakeConnection()
        repo = PEVCRepository(
            "https://issuer.example|subject-123",
            connect=lambda: connection,
        )
        repo.save_source_document("doc-1", "target-1", {"amount": 10})
        with self.assertRaises(RuntimeError):
            repo.save_source_document("doc-1", "target-2", {"amount": 10})
        with self.assertRaises(RuntimeError):
            repo.save("source_document", "doc-1", {"amount": 10},
                      entity_id="target-1", status="DRAFT")
        self.assertEqual(connection.audit_events, 1)

    def test_payload_fingerprint_is_deterministic(self):
        self.assertEqual(_json({"b": 2, "a": 1}), _json({"a": 1, "b": 2}))


if __name__ == "__main__":
    unittest.main()
