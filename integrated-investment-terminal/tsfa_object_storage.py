"""Tenant-scoped, content-addressed TSFA object-storage boundary.

The Neon adapter uses server-side AWS_* credentials and a private bucket.
The authenticated server must supply issuer|sub; never accept owner_id from UI.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
import os
import re
from typing import Protocol, runtime_checkable


_MARKETS = {"indonesia", "us"}
_TICKER_RE = re.compile(r"[A-Z0-9.^_-]{1,32}")


def owner_fingerprint(authenticated_principal: str) -> str:
    """Return a non-reversible tenant namespace for a trusted OIDC principal."""
    principal = str(authenticated_principal or "").strip()
    if "|" not in principal:
        raise ValueError("Principal harus berasal dari OIDC issuer|sub.")
    issuer, subject = principal.split("|", 1)
    if not issuer.startswith("https://") or not subject.strip():
        raise ValueError("OIDC issuer|sub tidak valid.")
    return hashlib.sha256(principal.encode("utf-8")).hexdigest()


def _utc_timestamp(value: str) -> str:
    raw = str(value or "").strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("created_at harus ISO-8601.") from exc
    if parsed.tzinfo is None:
        raise ValueError("created_at wajib menyertakan timezone.")
    return parsed.isoformat()


@dataclass(frozen=True)
class TSFAObjectManifest:
    owner_fingerprint: str
    market: str
    ticker: str
    content_sha256: str
    byte_length: int
    content_type: str
    created_at: str
    schema_version: str = "1"

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", self.owner_fingerprint):
            raise ValueError("owner_fingerprint tidak valid.")
        if self.market not in _MARKETS:
            raise ValueError("Market TSFA tidak didukung.")
        if not _TICKER_RE.fullmatch(str(self.ticker or "")):
            raise ValueError("Ticker tidak valid.")
        if not re.fullmatch(r"[0-9a-f]{64}", self.content_sha256):
            raise ValueError("content_sha256 harus SHA-256.")
        if isinstance(self.byte_length, bool) or not isinstance(self.byte_length, int) or self.byte_length < 0:
            raise ValueError("byte_length tidak valid.")
        if not re.fullmatch(r"[1-9][0-9]*", str(self.schema_version)):
            raise ValueError("schema_version harus versi integer positif.")
        if not str(self.content_type or "").strip():
            raise ValueError("content_type wajib diisi.")
        object.__setattr__(self, "created_at", _utc_timestamp(self.created_at))

    def to_json_bytes(self) -> bytes:
        return json.dumps(
            asdict(self), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")


def build_tsfa_manifest(
    *,
    authenticated_principal: str,
    market: str,
    ticker: str,
    content: bytes,
    content_type: str,
    created_at: str,
) -> TSFAObjectManifest:
    """Build validated metadata from trusted auth context and exact object bytes."""
    if not isinstance(content, bytes):
        raise TypeError("content harus bytes.")
    normalized_market = str(market or "").strip().lower()
    normalized_ticker = str(ticker or "").strip().upper()
    return TSFAObjectManifest(
        owner_fingerprint=owner_fingerprint(authenticated_principal),
        market=normalized_market,
        ticker=normalized_ticker,
        content_sha256=hashlib.sha256(content).hexdigest(),
        byte_length=len(content),
        content_type=content_type,
        created_at=created_at,
    )


def tsfa_object_key(manifest: TSFAObjectManifest) -> str:
    """Content-addressed key; raw principal, email and user-supplied paths never appear."""
    return (
        f"tsfa/v{manifest.schema_version}/owners/{manifest.owner_fingerprint}"
        f"/datasets/{manifest.market}/{manifest.ticker}/{manifest.content_sha256}.csv"
    )


@runtime_checkable
class TSFAObjectStore(Protocol):
    """Minimal private-object port; implementations must enforce no-overwrite."""

    def put_immutable(
        self, key: str, content: bytes, *, content_type: str, sha256: str
    ) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def list_keys(self, prefix: str) -> list[str]: ...



_KEY_RE = re.compile(
    r"tsfa/v[1-9][0-9]*/owners/[0-9a-f]{64}/datasets/"
    r"(?:indonesia|us)/[A-Z0-9.^_-]{1,32}/[0-9a-f]{64}\.csv"
)
_PREFIX_RE = re.compile(
    r"tsfa/v[1-9][0-9]*/owners/[0-9a-f]{64}/datasets/"
    r"(?:indonesia|us)/[A-Z0-9.^_-]{1,32}/"
)


class NeonS3TSFAObjectStore:
    """Private Neon S3-compatible object store.

    Credentials are resolved by boto3 from AWS_* environment variables. The
    client is injectable for deterministic tests. This adapter never creates
    buckets and never accepts an owner path from the caller.
    """

    def __init__(self, bucket: str, *, client=None):
        self.bucket = str(bucket or "").strip()
        if not self.bucket:
            raise ValueError("Nama bucket Neon wajib diisi.")
        self._client = client

    def _s3(self):
        if self._client is None:
            try:
                import boto3
                from botocore.config import Config
            except ImportError as exc:
                raise RuntimeError(
                    "Install boto3 untuk mengaktifkan Neon Object Storage."
                ) from exc
            endpoint = os.environ.get("AWS_ENDPOINT_URL_S3")
            region = os.environ.get("AWS_REGION")
            if not endpoint or not region:
                raise RuntimeError(
                    "AWS_ENDPOINT_URL_S3 dan AWS_REGION belum dikonfigurasi."
                )
            if not endpoint.startswith("https://"):
                raise RuntimeError("Endpoint Neon S3 harus menggunakan HTTPS.")
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                region_name=region,
                config=Config(s3={"addressing_style": "path"}),
            )
        return self._client

    @staticmethod
    def _validate_key(key: str) -> str:
        value = str(key or "")
        if not _KEY_RE.fullmatch(value):
            raise ValueError("Object key TSFA tidak valid atau tidak tenant-scoped.")
        return value

    def put_immutable(
        self, key: str, content: bytes, *, content_type: str, sha256: str
    ) -> None:
        key = self._validate_key(key)
        if not isinstance(content, bytes):
            raise TypeError("Object content harus bytes.")
        actual_hash = hashlib.sha256(content).hexdigest()
        if not re.fullmatch(r"[0-9a-f]{64}", str(sha256 or "")):
            raise ValueError("SHA-256 tidak valid.")
        if actual_hash != sha256:
            raise ValueError("Hash konten tidak cocok dengan manifest.")
        if not str(content_type or "").strip():
            raise ValueError("Content-Type wajib diisi.")

        client = self._s3()
        try:
            client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=content,
                ContentType=content_type,
                Metadata={"sha256": actual_hash},
                IfNoneMatch="*",
            )
        except Exception as exc:
            # A retry of the same content-addressed write is idempotent.
            response = getattr(exc, "response", {}) or {}
            code = str(response.get("Error", {}).get("Code", ""))
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code not in {"PreconditionFailed", "412", "ConditionalRequestConflict"} and status != 412:
                raise
            head = client.head_object(Bucket=self.bucket, Key=key)
            metadata = head.get("Metadata", {}) or {}
            if metadata.get("sha256") != actual_hash:
                raise RuntimeError("Object immutable sudah ada dengan hash berbeda.") from exc

    def get(self, key: str) -> bytes:
        key = self._validate_key(key)
        response = self._s3().get_object(Bucket=self.bucket, Key=key)
        body = response.get("Body")
        if body is None:
            raise IOError("Neon tidak mengembalikan body object.")
        content = body.read()
        if not isinstance(content, bytes):
            content = bytes(content)
        expected = key.rsplit("/", 1)[-1].removesuffix(".csv")
        metadata_hash = (response.get("Metadata") or {}).get("sha256")
        actual_hash = hashlib.sha256(content).hexdigest()
        if not metadata_hash or metadata_hash != expected or actual_hash != expected:
            raise IOError("Hash object hasil unduhan tidak cocok dengan key dan metadata.")
        return content

    def exists(self, key: str) -> bool:
        key = self._validate_key(key)
        try:
            self._s3().head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception as exc:
            response = getattr(exc, "response", {}) or {}
            code = str(response.get("Error", {}).get("Code", ""))
            status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"404", "NoSuchKey", "NotFound"} or status == 404:
                return False
            raise
 
    @staticmethod
    def _validate_prefix(prefix: str) -> str:
        value = str(prefix or "")
        if not _PREFIX_RE.fullmatch(value):
            raise ValueError("Object prefix TSFA tidak valid atau tidak tenant-scoped.")
        return value

    def list_keys(self, prefix: str) -> list[str]:
        prefix = self._validate_prefix(prefix)
        client = self._s3()
        keys = []
        token = None
        while True:
            request = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                request["ContinuationToken"] = token
            response = client.list_objects_v2(**request)
            keys.extend(
                item["Key"] for item in response.get("Contents", [])
                if isinstance(item, dict) and isinstance(item.get("Key"), str)
            )
            if not response.get("IsTruncated"):
                break
            token = response.get("NextContinuationToken")
            if not token:
                raise IOError("Neon S3 menyatakan hasil terpotong tanpa continuation token.")
        return sorted(keys)



class TSFAObjectRepository:
    """Owner-bound repository facade; construct only from verified OIDC claims."""

    def __init__(self, store: TSFAObjectStore, *, authenticated_principal: str):
        self._store = store
        self._owner = owner_fingerprint(authenticated_principal)

    def _owned_key(self, manifest: TSFAObjectManifest) -> str:
        if not isinstance(manifest, TSFAObjectManifest):
            raise TypeError("Manifest TSFA tidak valid.")
        if manifest.owner_fingerprint != self._owner:
            raise PermissionError("Akses lintas-tenant TSFA ditolak.")
        return tsfa_object_key(manifest)

    def save(self, manifest: TSFAObjectManifest, content: bytes) -> str:
        key = self._owned_key(manifest)
        if not isinstance(content, bytes):
            raise TypeError("Dataset TSFA harus berupa bytes.")
        if len(content) != manifest.byte_length:
            raise ValueError("Ukuran dataset tidak cocok dengan manifest.")
        digest = hashlib.sha256(content).hexdigest()
        if digest != manifest.content_sha256:
            raise ValueError("Hash dataset tidak cocok dengan manifest.")
        self._store.put_immutable(
            key, content, content_type=manifest.content_type, sha256=digest
        )
        return key

    def load(self, manifest: TSFAObjectManifest) -> bytes:
        key = self._owned_key(manifest)
        content = self._store.get(key)
        if len(content) != manifest.byte_length:
            raise IOError("Ukuran dataset TSFA hasil unduhan tidak cocok.")
        if hashlib.sha256(content).hexdigest() != manifest.content_sha256:
            raise IOError("Hash dataset TSFA hasil unduhan tidak cocok.")
        return content

    def exists(self, manifest: TSFAObjectManifest) -> bool:
        return self._store.exists(self._owned_key(manifest))

    def list_keys(self, prefix: str) -> list[str]:
        """List keys only under this authenticated tenant's exact dataset prefix."""
        value = str(prefix or "")
        marker = f"/owners/{self._owner}/datasets/"
        if marker not in value:
            raise PermissionError("Inventaris lintas-tenant TSFA ditolak.")
        return self._store.list_keys(value)
