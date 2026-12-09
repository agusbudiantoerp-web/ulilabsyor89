import hashlib
import unittest

from tsfa_object_storage import (
    build_tsfa_manifest,
    owner_fingerprint,
    tsfa_object_key,
    NeonS3TSFAObjectStore,
    TSFAObjectRepository,
)

PRINCIPAL_A = "https://accounts.example.com|subject-a"
PRINCIPAL_B = "https://accounts.example.com|subject-b"
STAMP = "2026-12-02T08:00:00+07:00"



class FakeS3Error(Exception):
    def __init__(self, code, status):
        self.response = {
            "Error": {"Code": code},
            "ResponseMetadata": {"HTTPStatusCode": status},
        }


class FakeBody:
    def __init__(self, value):
        self.value = value

    def read(self):
        return self.value


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, **kwargs):
        key = kwargs["Key"]
        if key in self.objects:
            raise FakeS3Error("PreconditionFailed", 412)
        self.objects[key] = {
            "Body": kwargs["Body"],
            "Metadata": kwargs["Metadata"],
            "ContentType": kwargs["ContentType"],
        }

    def head_object(self, **kwargs):
        item = self.objects.get(kwargs["Key"])
        if item is None:
            raise FakeS3Error("NotFound", 404)
        return {"Metadata": item["Metadata"]}

    def list_objects_v2(self, **kwargs):
        prefix = kwargs["Prefix"]
        keys = sorted(key for key in self.objects if key.startswith(prefix))
        start = int(kwargs.get("ContinuationToken", "0"))
        page = keys[start:start + 2]
        next_index = start + len(page)
        return {
            "Contents": [{"Key": key} for key in page],
            "IsTruncated": next_index < len(keys),
            "NextContinuationToken": str(next_index) if next_index < len(keys) else None,
        }

    def get_object(self, **kwargs):
        item = self.objects.get(kwargs["Key"])
        if item is None:
            raise FakeS3Error("NoSuchKey", 404)
        return {"Body": FakeBody(item["Body"]), "Metadata": item["Metadata"]}


class TSFAObjectStorageContractTests(unittest.TestCase):
    def manifest(self, principal=PRINCIPAL_A, content=b"date,close\n2026-01-01,100\n"):
        return build_tsfa_manifest(
            authenticated_principal=principal,
            market="Indonesia",
            ticker="BBCA",
            content=content,
            content_type="text/csv",
            created_at=STAMP,
        )

    def test_owner_namespace_is_hashed_and_separated(self):
        a = owner_fingerprint(PRINCIPAL_A)
        b = owner_fingerprint(PRINCIPAL_B)
        self.assertNotEqual(a, b)
        self.assertNotIn("subject-a", a)

    def test_object_key_is_tenant_scoped_and_content_addressed(self):
        a = self.manifest()
        b = self.manifest(principal=PRINCIPAL_B)
        changed = self.manifest(content=b"different bytes")
        self.assertIn(a.owner_fingerprint, tsfa_object_key(a))
        self.assertNotEqual(tsfa_object_key(a), tsfa_object_key(b))
        self.assertNotEqual(tsfa_object_key(a), tsfa_object_key(changed))
        self.assertEqual(a.content_sha256, hashlib.sha256(b"date,close\n2026-01-01,100\n").hexdigest())

    def test_neon_s3_adapter_put_get_exists_and_idempotent_retry(self):
        manifest = self.manifest()
        key = tsfa_object_key(manifest)
        client = FakeS3()
        store = NeonS3TSFAObjectStore("uploads", client=client)
        content = b"date,close\n2026-01-01,100\n"
        store.put_immutable(
            key, content, content_type="text/csv",
            sha256=manifest.content_sha256,
        )
        store.put_immutable(
            key, content, content_type="text/csv",
            sha256=manifest.content_sha256,
        )
        self.assertTrue(store.exists(key))
        self.assertEqual(store.get(key), content)

    def test_owner_bound_repository_round_trip_and_cross_tenant_denial(self):
        manifest = self.manifest()
        content = b"date,close\n2026-01-01,100\n"
        store = NeonS3TSFAObjectStore("tsfa-datasets", client=FakeS3())
        owner_repo = TSFAObjectRepository(
            store, authenticated_principal=PRINCIPAL_A
        )
        key = owner_repo.save(manifest, content)
        self.assertTrue(owner_repo.exists(manifest))
        self.assertEqual(owner_repo.load(manifest), content)
        self.assertIn(manifest.owner_fingerprint, key)

        other_repo = TSFAObjectRepository(
            store, authenticated_principal=PRINCIPAL_B
        )
        with self.assertRaises(PermissionError):
            other_repo.load(manifest)
        with self.assertRaises(PermissionError):
            other_repo.exists(manifest)

    def test_neon_s3_adapter_rejects_missing_or_mismatched_read_hash_metadata(self):
        manifest = self.manifest()
        key = tsfa_object_key(manifest)
        client = FakeS3()
        store = NeonS3TSFAObjectStore("tsfa-datasets", client=client)
        content = b"date,close\n2026-01-01,100\n"
        store.put_immutable(key, content, content_type="text/csv", sha256=manifest.content_sha256)
        del client.objects[key]["Metadata"]["sha256"]
        with self.assertRaises(IOError):
            store.get(key)
        client.objects[key]["Metadata"]["sha256"] = "0" * 64
        with self.assertRaises(IOError):
            store.get(key)

    def test_list_keys_is_prefix_scoped_and_paginates(self):
        client = FakeS3()
        store = NeonS3TSFAObjectStore("tsfa-datasets", client=client)
        keys = []
        for content in (b"one", b"two", b"three"):
            manifest = self.manifest(content=content)
            key = tsfa_object_key(manifest)
            client.objects[key] = {"Body": content, "Metadata": {"sha256": manifest.content_sha256}}
            keys.append(key)
        prefix = keys[0].rsplit("/", 1)[0] + "/"
        self.assertEqual(store.list_keys(prefix), sorted(keys))
        with self.assertRaises(ValueError):
            store.list_keys("tsfa/../../")

    def test_owner_bound_list_keys_rejects_other_tenant_prefix(self):
        store = NeonS3TSFAObjectStore("tsfa-datasets", client=FakeS3())
        repo = TSFAObjectRepository(store, authenticated_principal=PRINCIPAL_A)
        other = owner_fingerprint(PRINCIPAL_B)
        prefix = f"tsfa/v1/owners/{other}/datasets/indonesia/BBCA/"
        with self.assertRaises(PermissionError):
            repo.list_keys(prefix)

    def test_neon_s3_adapter_rejects_bad_key_and_content_hash(self):
        store = NeonS3TSFAObjectStore("uploads", client=FakeS3())
        with self.assertRaises(ValueError):
            store.exists("tsfa/../../production.csv")
        manifest = self.manifest()
        with self.assertRaises(ValueError):
            store.put_immutable(
                tsfa_object_key(manifest), b"tampered",
                content_type="text/csv", sha256=manifest.content_sha256,
            )

    def test_rejects_untrusted_or_malformed_identity_and_market(self):
        with self.assertRaises(ValueError):
            self.manifest(principal="subject-only")
        with self.assertRaises(ValueError):
            build_tsfa_manifest(
                authenticated_principal=PRINCIPAL_A,
                market="../../production",
                ticker="BBCA",
                content=b"x",
                content_type="text/csv",
                created_at=STAMP,
            )

    def test_rejects_ticker_path_traversal_and_naive_timestamp(self):
        with self.assertRaises(ValueError):
            build_tsfa_manifest(
                authenticated_principal=PRINCIPAL_A,
                market="us",
                ticker="../BBCA",
                content=b"x",
                content_type="text/csv",
                created_at=STAMP,
            )
        with self.assertRaises(ValueError):
            self.manifest().__class__(
                owner_fingerprint=self.manifest().owner_fingerprint,
                market="indonesia",
                ticker="BBCA",
                content_sha256="a" * 64,
                byte_length=1,
                content_type="text/csv",
                created_at="2026-12-02T08:00:00",
            )


if __name__ == "__main__":
    unittest.main()
