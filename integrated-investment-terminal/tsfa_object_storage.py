"""Tenant-scoped, content-addressed TSFA object-storage boundary.

This module intentionally defines the storage contract only. It does not create
buckets, read credentials, or perform remote writes. The authenticated server
must supply the issuer|sub principal; never accept owner_id from a UI or file.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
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
        if isinstance(self.byte_length, bool) or self.byte_length < 0:
            raise ValueError("byte_length tidak valid.")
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
