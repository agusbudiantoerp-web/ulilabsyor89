"""Tenant-scoped PostgreSQL manifest/head repository for TSFA object storage.

All methods establish transaction-local owner and actor context. Object bytes
remain in private Neon Object Storage; Postgres stores immutable metadata and
the active-version pointer only.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
import re
from contextlib import contextmanager
from typing import Callable

_OWNER_RE = re.compile(r"[0-9a-f]{64}")
_VERSION_RE = re.compile(r"V[0-9]{4,}")
_MARKETS = {"indonesia", "us"}


def _validate(owner_id: str, market: str, ticker: str, version_id: str) -> tuple[str, str, str, str]:
    owner = str(owner_id or "").strip()
    market_value = str(market or "").strip().lower()
    ticker_value = str(ticker or "").strip().upper()
    version = str(version_id or "").strip()
    if not _OWNER_RE.fullmatch(owner):
        raise ValueError("Owner fingerprint tidak valid.")
    if market_value not in _MARKETS:
        raise ValueError("Market TSFA tidak valid.")
    if not re.fullmatch(r"[A-Z0-9.^_-]{1,32}", ticker_value):
        raise ValueError("Ticker TSFA tidak valid.")
    if not _VERSION_RE.fullmatch(version):
        raise ValueError("Version ID TSFA tidak valid.")
    return owner, market_value, ticker_value, version


class TSFAManifestRepository:
    """Postgres manifest and active-head repository using transaction-local RLS."""

    def __init__(self, authenticated_principal: str, *, connect: Callable | None = None):
        from tsfa_object_storage import owner_fingerprint
        self.owner_id = owner_fingerprint(authenticated_principal)
        self._connect = connect

    def _connection(self):
        if self._connect is not None:
            return self._connect()
        dsn = os.environ.get("DATABASE_URL")
        if not dsn:
            raise RuntimeError("DATABASE_URL belum dikonfigurasi.")
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("Install psycopg untuk TSFA manifest repository.") from exc
        return psycopg.connect(dsn)

    @contextmanager
    def _transaction(self):
        conn = self._connection()
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT set_config('app.current_owner_id', %s, true), "
                        "set_config('app.current_actor_id', %s, true)",
                        (self.owner_id, self.owner_id),
                    )
                yield conn
        finally:
            conn.close()

    def publish(self, manifest, object_key: str, version_id: str, metadata: dict | None = None) -> None:
        owner, market, ticker, version = _validate(
            self.owner_id, manifest.market, manifest.ticker, version_id
        )
        if manifest.owner_fingerprint != owner:
            raise PermissionError("Manifest TSFA lintas-tenant ditolak.")
        from tsfa_object_storage import tsfa_object_key
        if not isinstance(object_key, str) or object_key != tsfa_object_key(manifest):
            raise ValueError("Object key tidak sesuai tenant/manifest.")
        payload = json.dumps(metadata or {}, sort_keys=True, separators=(",", ":"), default=str)
        with self._transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO tsfa_dataset_manifests
                    (owner_id, market, ticker, version_id, object_key, content_sha256,
                     byte_length, content_type, schema_version, created_at, metadata)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
                    ON CONFLICT (owner_id, market, ticker, version_id) DO NOTHING
                    RETURNING version_id""",
                    (owner, market, ticker, version, object_key, manifest.content_sha256,
                     manifest.byte_length, manifest.content_type, manifest.schema_version,
                     manifest.created_at, payload),
                )
                inserted = cur.fetchone() is not None
                cur.execute(
                    """SELECT object_key, content_sha256, byte_length, content_type,
                    schema_version, created_at, metadata
                    FROM tsfa_dataset_manifests
                    WHERE owner_id=%s AND market=%s AND ticker=%s AND version_id=%s""",
                    (owner, market, ticker, version),
                )
                existing = cur.fetchone()
                expected_metadata = json.loads(payload)
                if not existing:
                    raise RuntimeError("Manifest TSFA tidak ditemukan setelah publikasi.")
                actual_metadata = existing[6]
                if isinstance(actual_metadata, str):
                    actual_metadata = json.loads(actual_metadata)
                expected_created_at = datetime.fromisoformat(
                    str(manifest.created_at).replace("Z", "+00:00")
                )
                existing_created_at = existing[5]
                if isinstance(existing_created_at, str):
                    existing_created_at = datetime.fromisoformat(
                        existing_created_at.replace("Z", "+00:00")
                    )
                # PostgreSQL timestamptz compares instants, not the original
                # textual offset supplied by the caller. Normalize both sides
                # to UTC so an identical retry remains idempotent across DB
                # session time zones.
                from datetime import timezone
                if expected_created_at.tzinfo is None or existing_created_at.tzinfo is None:
                    raise RuntimeError("Timestamp manifest TSFA harus memiliki timezone.")
                expected_created_at = expected_created_at.astimezone(timezone.utc)
                existing_created_at = existing_created_at.astimezone(timezone.utc)
                if (
                    existing[0] != object_key
                    or existing[1] != manifest.content_sha256
                    or existing[2] != manifest.byte_length
                    or existing[3] != manifest.content_type
                    or existing[4] != int(manifest.schema_version)
                    or existing_created_at != expected_created_at
                    or actual_metadata != expected_metadata
                ):
                    raise RuntimeError("Versi TSFA immutable sudah ada dengan metadata berbeda.")
                cur.execute(
                    """INSERT INTO tsfa_dataset_heads
                    (owner_id, market, ticker, active_version, updated_at)
                    VALUES (%s,%s,%s,%s,now())
                    ON CONFLICT (owner_id, market, ticker) DO UPDATE
                    SET active_version=EXCLUDED.active_version, updated_at=now()
                    WHERE substring(tsfa_dataset_heads.active_version FROM 2)::numeric < substring(EXCLUDED.active_version FROM 2)::numeric""",
                    (owner, market, ticker, version),
                )
                if inserted:
                    cur.execute(
                        """INSERT INTO tsfa_dataset_events
                        (owner_id, market, ticker, version_id, event_type, object_key, content_sha256)
                        VALUES (%s,%s,%s,%s,'PUBLISH',%s,%s)""",
                        (owner, market, ticker, version, object_key, manifest.content_sha256),
                    )

    def activate_version(self, market: str, ticker: str, version_id: str) -> None:
        owner, market_value, ticker_value, version = _validate(
            self.owner_id, market, ticker, version_id
        )
        with self._transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT object_key FROM tsfa_dataset_manifests
                    WHERE owner_id=%s AND market=%s AND ticker=%s AND version_id=%s""",
                    (owner, market_value, ticker_value, version),
                )
                row = cur.fetchone()
                if not row:
                    raise FileNotFoundError("Versi TSFA tidak ditemukan untuk tenant ini.")
                cur.execute(
                    """INSERT INTO tsfa_dataset_heads
                    (owner_id, market, ticker, active_version, updated_at)
                    VALUES (%s,%s,%s,%s,now())
                    ON CONFLICT (owner_id, market, ticker) DO UPDATE
                    SET active_version=EXCLUDED.active_version, updated_at=now()""",
                    (owner, market_value, ticker_value, version),
                )
                cur.execute(
                    """INSERT INTO tsfa_dataset_events
                    (owner_id, market, ticker, version_id, event_type, object_key)
                    VALUES (%s,%s,%s,%s,'ROLLBACK',%s)""",
                    (owner, market_value, ticker_value, version, row[0]),
                )

    def get_active(self, market: str, ticker: str) -> dict | None:
        owner, market_value, ticker_value, _ = _validate(
            self.owner_id, market, ticker, "V0001"
        )
        with self._transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT m.version_id, m.object_key, m.content_sha256,
                    m.byte_length, m.content_type, m.schema_version, m.created_at, m.metadata
                    FROM tsfa_dataset_heads h
                    JOIN tsfa_dataset_manifests m
                      ON (m.owner_id,m.market,m.ticker,m.version_id)=
                         (h.owner_id,h.market,h.ticker,h.active_version)
                    WHERE h.owner_id=%s AND h.market=%s AND h.ticker=%s""",
                    (owner, market_value, ticker_value),
                )
                row = cur.fetchone()
                if not row:
                    return None
                keys = ("version_id","object_key","content_sha256","byte_length",
                        "content_type","schema_version","created_at","metadata")
                return dict(zip(keys, row))

    def list_versions(self, market: str, ticker: str) -> list[dict]:
        owner, market_value, ticker_value, _ = _validate(
            self.owner_id, market, ticker, "V0001"
        )
        with self._transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT m.version_id, m.object_key, m.content_sha256,
                    m.byte_length, m.content_type, m.schema_version, m.created_at,
                    m.metadata, (h.active_version = m.version_id) AS is_active
                    FROM tsfa_dataset_manifests m
                    LEFT JOIN tsfa_dataset_heads h
                      ON (h.owner_id,h.market,h.ticker)=
                         (m.owner_id,m.market,m.ticker)
                    WHERE m.owner_id=%s AND m.market=%s AND m.ticker=%s
                    ORDER BY m.created_at DESC, m.version_id DESC""",
                    (owner, market_value, ticker_value),
                )
                rows = cur.fetchall()
                keys = ("version_id","object_key","content_sha256","byte_length",
                        "content_type","schema_version","created_at","metadata","is_active")
                return [dict(zip(keys, row)) for row in rows]

