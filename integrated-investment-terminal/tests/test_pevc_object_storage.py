import hashlib
import unittest

from pevc_object_storage import PEVCSourceObjectStore


PRINCIPAL_A = "https://issuer.example|subject-a"
PRINCIPAL_B = "https://issuer.example|subject-b"


class FakeS3Error(Exception):
    def __init__(self, code, status):
        self.response = {"Error": {"Code": code},
                         "ResponseMetadata": {"HTTPStatusCode": status}}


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
        self.objects[key] = {"Body": kwargs["Body"], "Metadata": kwargs["Metadata"],
                             "ContentType": kwargs["ContentType"]}

    def head_object(self, **kwargs):
        item = self.objects.get(kwargs["Key"])
        if not item:
            raise FakeS3Error("NotFound", 404)
        return {"Metadata": item["Metadata"]}

    def get_object(self, **kwargs):
        item = self.objects.get(kwargs["Key"])
        if not item:
            raise FakeS3Error("NoSuchKey", 404)
        return {"Body": FakeBody(item["Body"]), "Metadata": item["Metadata"]}


class PEVCSourceObjectStorageTests(unittest.TestCase):
    def test_upload_is_content_addressed_and_idempotent(self):
        client = FakeS3()
        store = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=client)
        content = b"workbook bytes"
        first = store.put_source(entity_id="deal-1", filename="financials.xlsx", content=content)
        second = store.put_source(entity_id="deal-1", filename="financials.xlsx", content=content)
        self.assertEqual(first["object_key"], second["object_key"])
        self.assertEqual(first["sha256"], hashlib.sha256(content).hexdigest())
        self.assertEqual(len(client.objects), 1)

    def test_download_verifies_hash_and_denies_other_tenant(self):
        client = FakeS3()
        owner = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=client)
        other = PEVCSourceObjectStore(PRINCIPAL_B, bucket="private", client=client)
        saved = owner.put_source(entity_id="deal-1", filename="memo.pdf", content=b"memo")
        self.assertEqual(owner.get_source(saved["object_key"]), b"memo")
        with self.assertRaises(PermissionError):
            other.get_source(saved["object_key"])

    def test_idempotent_retry_rejects_entity_metadata_mismatch(self):
        client = FakeS3()
        store = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=client)
        saved = store.put_source(entity_id="deal-1", filename="memo.pdf", content=b"memo")
        client.objects[saved["object_key"]]["Metadata"]["entity"] = "0" * 64
        with self.assertRaises(RuntimeError):
            store.put_source(entity_id="deal-1", filename="memo.pdf", content=b"memo")

    def test_download_rejects_owner_or_entity_metadata_mismatch(self):
        client = FakeS3()
        store = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=client)
        saved = store.put_source(entity_id="deal-1", filename="memo.pdf", content=b"memo")
        client.objects[saved["object_key"]]["Metadata"]["entity"] = "0" * 64
        with self.assertRaises(IOError):
            store.get_source(saved["object_key"])

    def test_download_rejects_content_hash_mismatch_even_if_metadata_is_stale(self):
        client = FakeS3()
        store = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=client)
        saved = store.put_source(entity_id="deal-1", filename="memo.pdf", content=b"memo")
        client.objects[saved["object_key"]]["Body"] = b"tampered"
        with self.assertRaises(IOError):
            store.get_source(saved["object_key"])

    def test_rejects_missing_entity_id(self):
        store = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=FakeS3())
        with self.assertRaises(ValueError):
            store.put_source(entity_id=" ", filename="memo.pdf", content=b"memo")

    def test_rejects_unsupported_empty_and_oversized_documents(self):
        store = PEVCSourceObjectStore(PRINCIPAL_A, bucket="private", client=FakeS3())
        with self.assertRaises(ValueError):
            store.put_source(entity_id="deal-1", filename="../../secret.exe", content=b"x")
        with self.assertRaises(ValueError):
            store.put_source(entity_id="deal-1", filename="empty.xlsx", content=b"")
        with self.assertRaises(ValueError):
            store.put_source(entity_id="deal-1", filename="large.xlsx", content=b"x" * (25 * 1024 * 1024 + 1))

    def test_identity_and_bucket_are_required(self):
        for principal in (
            "subject-only",
            "http://issuer.example|subject",
            "https://issuer.example|   ",
            "https://bad issuer|subject",
        ):
            with self.subTest(principal=principal):
                with self.assertRaises(ValueError):
                    PEVCSourceObjectStore(principal, bucket="private", client=FakeS3())
        with self.assertRaises(RuntimeError):
            PEVCSourceObjectStore(PRINCIPAL_A, bucket="", client=FakeS3())


if __name__ == "__main__":
    unittest.main()
