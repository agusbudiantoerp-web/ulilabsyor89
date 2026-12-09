import unittest
from datetime import datetime, timezone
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
            self._row = None if self.connection.conflict else (params[3],)
        elif "SELECT object_key, content_sha256, byte_length, content_type" in sql:
            inserted = self.connection.manifest_insert_params
            values = (
                inserted[4], inserted[5], inserted[6], inserted[7],
                int(inserted[8]), datetime.fromisoformat(inserted[9]).astimezone(timezone.utc), __import__("json").loads(inserted[10]),
            )
            self._row = self.connection.existing_override or values
        elif "SELECT object_key FROM tsfa_dataset_manifests" in sql:
            self._row = ("tsfa/object-key",)
        elif "SELECT m.version_id" in sql:
            self._row = None
        else:
            self._row = None

    def fetchone(self): return self._row


class FakeConnection:
    def __init__(self):
        self.statements=[]; self.closed=False; self.manifest_insert_params=None
        self.conflict=False; self.existing_override=None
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
        head_upserts = [s for s, _ in statements if "INSERT INTO tsfa_dataset_heads" in s]
        self.assertEqual(len(head_upserts), 1)
        self.assertIn(
            "WHERE substring(tsfa_dataset_heads.active_version FROM 2)::numeric < substring(EXCLUDED.active_version FROM 2)::numeric",
            head_upserts[0],
        )
        self.assertTrue(any("INSERT INTO tsfa_dataset_events" in s for s,p in statements))
        self.assertTrue(self.connections[0].closed)

    def test_publish_idempotent_retry_does_not_append_duplicate_event(self):
        content=b"date,close\n2026-01-01,100\n"
        manifest=build_tsfa_manifest(authenticated_principal=PRINCIPAL,
            market="Indonesia",ticker="BBCA",content=content,
            content_type="text/csv",created_at=STAMP)
        key=f"tsfa/v1/owners/{manifest.owner_fingerprint}/datasets/indonesia/BBCA/{manifest.content_sha256}.csv"
        connection=FakeConnection()
        connection.conflict=True
        connection.existing_override=(
            key, manifest.content_sha256, manifest.byte_length, manifest.content_type,
            int(manifest.schema_version), datetime.fromisoformat(manifest.created_at).astimezone(timezone.utc), {}
        )
        self.repo._connect=lambda: connection
        self.repo.publish(manifest,key,"V0001",{})
        self.assertFalse(any("INSERT INTO tsfa_dataset_events" in sql for sql, _ in connection.statements))

    def test_publish_rejects_conflicting_immutable_metadata(self):
        content=b"date,close\n2026-01-01,100\n"
        manifest=build_tsfa_manifest(authenticated_principal=PRINCIPAL,
            market="Indonesia",ticker="BBCA",content=content,
            content_type="text/csv",created_at=STAMP)
        key=f"tsfa/v1/owners/{manifest.owner_fingerprint}/datasets/indonesia/BBCA/{manifest.content_sha256}.csv"
        connection=FakeConnection()
        connection.conflict=True
        connection.existing_override=(
            key, manifest.content_sha256, manifest.byte_length, "application/json",
            manifest.schema_version, manifest.created_at, {}
        )
        self.repo._connect=lambda: connection
        with self.assertRaises(RuntimeError):
            self.repo.publish(manifest,key,"V0001",{})

    def test_publish_rejects_noncanonical_object_key_for_same_tenant(self):
        content=b"date,close\n2026-01-01,100\n"
        manifest=build_tsfa_manifest(authenticated_principal=PRINCIPAL,
            market="Indonesia",ticker="BBCA",content=content,
            content_type="text/csv",created_at=STAMP)
        with self.assertRaises(ValueError):
            self.repo.publish(manifest,"tsfa/v1/owners/"+manifest.owner_fingerprint+"/arbitrary","V0001")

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
