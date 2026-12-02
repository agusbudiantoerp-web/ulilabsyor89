import unittest
from contextlib import contextmanager

from tsfa_manifest_repository import TSFAManifestRepository
from tsfa_object_storage import build_tsfa_manifest

PRINCIPAL = "https://accounts.example.com|tsfa-owner"
STAMP = "2026-12-02T08:00:00+07:00"


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.last = None

    def __enter__(self): return self
    def __exit__(self, *args): return False

    def execute(self, sql, params=None):
        self.last = (sql, params)
        self.connection.statements.append(self.last)
        if "INSERT INTO tsfa_dataset_manifests" in sql:
            self.connection.manifest_insert_params = params
        if "SELECT object_key, content_sha256, byte_length" in sql:
            inserted = self.connection.manifest_insert_params
            self._row = (inserted[4], inserted[5], inserted[6])
        elif "SELECT object_key FROM tsfa_dataset_manifests" in sql:
            self._row = ("tsfa/object-key",)
        elif "SELECT m.version_id" in sql:
            self._row = None
        else:
            self._row = None

    def fetchone(self): return self._row


class FakeConnection:
    def __init__(self): self.statements=[]; self.closed=False; self.manifest_insert_params=None
    @contextmanager
    def transaction(self): yield self
    def cursor(self): return FakeCursor(self)
    def close(self): self.closed=True


class TSFAManifestRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.connections=[]
        def connect():
            c=FakeConnection(); self.connections.append(c); return c
        self.repo=TSFAManifestRepository(PRINCIPAL, connect=connect)

    def test_publish_sets_transaction_local_tenant_and_writes_head_atomically(self):
        content=b"date,close\n2026-01-01,100\n"
        manifest=build_tsfa_manifest(authenticated_principal=PRINCIPAL,
            market="Indonesia",ticker="BBCA",content=content,
            content_type="text/csv",created_at=STAMP)
        key=f"tsfa/v1/owners/{manifest.owner_fingerprint}/datasets/indonesia/BBCA/{manifest.content_sha256}.csv"
        self.repo.publish(manifest,key,"V0001",{"source":"unit-test"})
        statements=self.connections[0].statements
        self.assertIn("set_config('app.current_owner_id'",statements[0][0])
        self.assertTrue(any("INSERT INTO tsfa_dataset_manifests" in s for s,p in statements))
        self.assertTrue(any("INSERT INTO tsfa_dataset_heads" in s for s,p in statements))
        self.assertTrue(any("INSERT INTO tsfa_dataset_events" in s for s,p in statements))
        self.assertTrue(self.connections[0].closed)

    def test_publish_rejects_cross_tenant_manifest_and_wrong_key(self):
        other="https://accounts.example.com|other-owner"
        manifest=build_tsfa_manifest(authenticated_principal=other,market="us",
            ticker="AAPL",content=b"x",content_type="text/csv",created_at=STAMP)
        with self.assertRaises(PermissionError):
            self.repo.publish(manifest,"tsfa/invalid","V0001")

    def test_rollback_pointer_only_accepts_existing_tenant_version(self):
        self.repo.activate_version("indonesia","BBCA","V0001")
        statements=self.connections[0].statements
        self.assertTrue(any("SELECT object_key FROM tsfa_dataset_manifests" in s for s,p in statements))
        self.assertTrue(any("'ROLLBACK'" in s for s,p in statements))
        self.assertTrue(any("INSERT INTO tsfa_dataset_heads" in s for s,p in statements))


if __name__ == "__main__":
    unittest.main()
