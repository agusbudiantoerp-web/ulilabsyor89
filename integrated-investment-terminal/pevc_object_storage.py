"""Private, tenant-scoped PE/VC source-document object storage.

Uses the server-side Neon S3-compatible bucket configured for the integrated
workspace. Keys are content-addressed and immutable; raw names and OIDC claims
are never embedded in object paths.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import PurePosixPath

_ALLOWED = {".xlsx", ".xls", ".csv", ".pdf", ".docx", ".doc", ".pptx"}
_MAX_BYTES = 25 * 1024 * 1024
_KEY = re.compile(r"pevc/v1/owners/[0-9a-f]{64}/entities/[0-9a-f]{64}/sources/[0-9a-f]{64}\.(?:xlsx|xls|csv|pdf|docx|doc|pptx)")


def _owner(principal: str) -> str:
    value = str(principal or "").strip()
    if "|" not in value:
        raise ValueError("Principal OIDC issuer|sub wajib tersedia.")
    issuer, subject = value.split("|", 1)
    if (
        not issuer.startswith("https://")
        or any(char.isspace() for char in issuer)
        or not subject.strip()
    ):
        raise ValueError("Principal OIDC tidak valid.")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _s3_client():
    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:
        raise RuntimeError("Install boto3 untuk private source storage.") from exc
    endpoint = os.environ.get("AWS_ENDPOINT_URL_S3", "")
    region = os.environ.get("AWS_REGION", "")
    if not endpoint.startswith("https://") or not region:
        raise RuntimeError("Neon S3 endpoint HTTPS dan AWS_REGION wajib dikonfigurasi.")
    return boto3.client("s3", endpoint_url=endpoint, region_name=region,
                        config=Config(s3={"addressing_style": "path"}))


class PEVCSourceObjectStore:
    def __init__(self, authenticated_principal: str, *, bucket: str | None = None, client=None):
        self.owner = _owner(authenticated_principal)
        self.bucket = str(bucket or os.environ.get("TSFA_OBJECT_STORAGE_BUCKET", "")).strip()
        if not self.bucket:
            raise RuntimeError("Private investment object-storage bucket belum dikonfigurasi.")
        self.client = client

    def _client(self):
        if self.client is None:
            self.client = _s3_client()
        return self.client

    def put_source(self, *, entity_id: str, filename: str, content: bytes,
                   content_type: str = "application/octet-stream") -> dict:
        normalized_entity_id = str(entity_id or "").strip()
        if not normalized_entity_id:
            raise ValueError("Entity ID PE/VC wajib diisi.")
        entity = hashlib.sha256(normalized_entity_id.encode("utf-8")).hexdigest()
        suffix = PurePosixPath(str(filename or "").replace("\\", "/")).suffix.lower()
        if suffix not in _ALLOWED:
            raise ValueError("Format dokumen sumber tidak didukung.")
        if not isinstance(content, bytes) or not content or len(content) > _MAX_BYTES:
            raise ValueError("Dokumen kosong atau melebihi batas 25 MB.")
        digest = hashlib.sha256(content).hexdigest()
        key = f"pevc/v1/owners/{self.owner}/entities/{entity}/sources/{digest}{suffix}"
        if not _KEY.fullmatch(key):
            raise ValueError("Object key PE/VC tidak valid.")
        client = self._client()
        try:
            client.put_object(Bucket=self.bucket, Key=key, Body=content,
                              ContentType=str(content_type or "application/octet-stream"),
                              Metadata={"sha256": digest, "owner": self.owner, "entity": entity},
                              IfNoneMatch="*")
        except Exception as exc:
            response = getattr(exc, "response", {}) or {}
            code = str(response.get("Error", {}).get("Code", ""))
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code not in {"PreconditionFailed", "412", "ConditionalRequestConflict"} and status != 412:
                raise
            head = client.head_object(Bucket=self.bucket, Key=key)
            metadata = head.get("Metadata") or {}
            if (
                metadata.get("sha256") != digest
                or metadata.get("owner") != self.owner
                or metadata.get("entity") != entity
            ):
                raise RuntimeError("Object immutable sudah ada dengan metadata berbeda.") from exc
        return {"object_key": key, "sha256": digest, "byte_length": len(content),
                "content_type": str(content_type or "application/octet-stream"),
                "filename": PurePosixPath(str(filename or "source")).name[:255]}

    def get_source(self, object_key: str) -> bytes:
        key = str(object_key or "")
        if not _KEY.fullmatch(key) or f"/owners/{self.owner}/" not in key:
            raise PermissionError("Akses object lintas-tenant ditolak.")
        parts = key.split("/")
        expected_entity = parts[5]
        expected_digest = parts[7].split(".", 1)[0]
        response = self._client().get_object(Bucket=self.bucket, Key=key)
        content = response["Body"].read()
        metadata = response.get("Metadata") or {}
        actual_digest = hashlib.sha256(content).hexdigest()
        if (
            metadata.get("owner") != self.owner
            or metadata.get("entity") != expected_entity
            or metadata.get("sha256") != expected_digest
            or actual_digest != expected_digest
        ):
            raise IOError("Integritas atau metadata kepemilikan dokumen sumber tidak cocok.")
        return content
