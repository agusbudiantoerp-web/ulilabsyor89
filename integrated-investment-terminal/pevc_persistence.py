"""Tenant-scoped PE/VC persistence on Neon PostgreSQL.

Records are append-only and provenance-first. Owner/actor fingerprints are
derived from the verified OIDC principal; callers cannot supply owner IDs.
All reads and writes run with transaction-local RLS context.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import numbers
import os
import re
from typing import Callable, Mapping

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_KINDS = {
    "source_document": "pevc_source_documents",
    "diligence_check": "pevc_diligence_checks",
    "model_assumption": "pevc_model_assumptions",
    "model_run": "pevc_model_runs",
    "valuation_output": "pevc_valuation_outputs",
    "investment_memo": "pevc_investment_memo_versions",
}


def _fingerprint(value: str) -> str:
    raw = str(value or "").strip()
    if "|" not in raw:
        raise ValueError("Principal OIDC issuer|sub wajib tersedia.")
    issuer, subject = raw.split("|", 1)
    if (
        not issuer.startswith("https://")
        or any(char.isspace() for char in issuer)
        or not subject.strip()
    ):
        raise ValueError("Principal OIDC tidak valid.")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _json(value: Mapping) -> str:
    if not isinstance(value, Mapping):
        raise TypeError("Payload PE/VC harus berupa mapping.")

    def normalize(item):
        if isinstance(item, Mapping):
            return {str(key): normalize(nested) for key, nested in item.items()}
        if isinstance(item, (list, tuple)):
            return [normalize(nested) for nested in item]
        if isinstance(item, bool):
            return item
        if isinstance(item, numbers.Real):
            number = float(item)
            if not math.isfinite(number):
                raise ValueError("Payload PE/VC mengandung nilai numerik non-finite.")
            return int(item) if isinstance(item, numbers.Integral) else number
        return item

    return json.dumps(normalize(value), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False, default=str)


def source_document_record_id(entity_id: str, source_sha256: str) -> str:
    """Return a stable source ID scoped to both deal and full source content hash."""
    entity = str(entity_id or "").strip()
    digest = str(source_sha256 or "").strip().lower()
    if not _ID_RE.fullmatch(entity) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Entity ID dan source SHA-256 wajib valid.")
    entity_key = hashlib.sha256(entity.encode("utf-8")).hexdigest()[:20]
    return f"source-{entity_key}-{digest}"


def review_package_fingerprint(entity_id: str, records: Mapping[str, Mapping]) -> str:
    """Return a stable full SHA-256 for a package's persisted content, excluding record IDs.

    Source-document identity is intentionally independent and should remain tied
    to the full source-file SHA-256. All other records can use this fingerprint
    so changed assumptions or diligence create a new immutable model version.
    """
    entity = str(entity_id or "").strip()
    if not _ID_RE.fullmatch(entity) or not isinstance(records, Mapping) or not records:
        raise ValueError("Entity ID dan paket review PE/VC wajib valid.")
    canonical = {}
    for kind, record in sorted(records.items(), key=lambda item: str(item[0])):
        if kind not in _KINDS or not isinstance(record, Mapping):
            raise ValueError("Jenis atau struktur record PE/VC tidak valid.")
        status = str(record.get("status") or "REVIEW_REQUIRED").strip().upper()
        if status not in {"DRAFT", "REVIEW_REQUIRED", "REJECTED"}:
            raise ValueError("Status VERIFIED memerlukan workflow review terotorisasi.")
        payload = record.get("payload", {})
        payload_json = _json(payload)
        source = str(record.get("source_fingerprint") or hashlib.sha256(payload_json.encode("utf-8")).hexdigest())
        if not re.fullmatch(r"[0-9a-f]{64}", source):
            raise ValueError("source_fingerprint harus SHA-256.")
        canonical[str(kind)] = {"status": status, "payload": json.loads(payload_json),
                                "source_fingerprint": source}
    encoded = _json({"entity_id": entity, "records": canonical})
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class PEVCRepository:
    """Append-only PE/VC records with owner isolation enforced by PostgreSQL RLS."""

    def __init__(self, authenticated_principal: str, *, connect: Callable | None = None):
        self.owner_id = _fingerprint(authenticated_principal)
        self.actor_id = self.owner_id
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
            raise RuntimeError("Install psycopg untuk PE/VC persistence.") from exc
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
                        (self.owner_id, self.actor_id),
                    )
                yield conn
        finally:
            conn.close()

    def save(self, kind: str, record_id: str, payload: Mapping, *,
             entity_id: str, status: str = "REVIEW_REQUIRED",
             source_fingerprint: str | None = None) -> dict:
        table = _KINDS.get(str(kind))
        if table is None:
            raise ValueError("Jenis record PE/VC tidak dikenal.")
        rid = str(record_id or "").strip()
        entity = str(entity_id or "").strip()
        if not _ID_RE.fullmatch(rid) or not _ID_RE.fullmatch(entity):
            raise ValueError("record_id dan entity_id harus identifier valid.")
        status_value = str(status or "").strip().upper()
        if status_value not in {"DRAFT", "REVIEW_REQUIRED", "REJECTED"}:
            raise ValueError("Status hanya dapat disimpan sebagai DRAFT, REVIEW_REQUIRED, atau REJECTED; VERIFIED memerlukan workflow review terotorisasi.")
        payload_json = _json(payload)
        digest = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        source = source_fingerprint or digest
        if not re.fullmatch(r"[0-9a-f]{64}", str(source)):
            raise ValueError("source_fingerprint harus SHA-256.")
        with self._transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""INSERT INTO {table}
                    (owner_id, record_id, entity_id, status, payload, payload_sha256, source_fingerprint, created_by)
                    VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
                    ON CONFLICT (owner_id, record_id) DO NOTHING
                    RETURNING record_id, payload_sha256, created_at""",
                    (self.owner_id, rid, entity, status_value, payload_json, digest, source, self.actor_id),
                )
                row = cur.fetchone()
                created = row is not None
                if not created:
                    cur.execute(
                        f"SELECT record_id, entity_id, status, payload_sha256, source_fingerprint, created_at FROM {table} WHERE owner_id=%s AND record_id=%s",
                        (self.owner_id, rid),
                    )
                    row = cur.fetchone()
                    if not row or (row[1] != entity or row[2] != status_value
                                      or row[3] != digest or row[4] != source):
                        raise RuntimeError("ID record PE/VC sudah digunakan untuk payload atau metadata berbeda.")
                if created:
                    cur.execute(
                        """INSERT INTO pevc_audit_events
                        (owner_id, actor_id, entity_id, record_kind, record_id, operation,
                         payload_sha256, outcome, created_at)
                        VALUES (%s,%s,%s,%s,%s,'CREATE',%s,'SUCCESS',now())""",
                        (self.owner_id, self.actor_id, entity, kind, rid, digest),
                    )
        created_at_value = row[2] if created else row[5]
        return {"record_id": rid, "entity_id": entity, "kind": kind,
                "status": status_value, "payload_sha256": digest,
                "created_at": created_at_value.isoformat() if hasattr(created_at_value, "isoformat") else str(created_at_value)}

    def save_review_package(self, entity_id: str, records: Mapping[str, Mapping]) -> list[dict]:
        """Persist a complete PE/VC review package atomically with audit events."""
        entity = str(entity_id or "").strip()
        if not _ID_RE.fullmatch(entity) or not isinstance(records, Mapping) or not records:
            raise ValueError("Entity ID dan paket review PE/VC wajib valid.")
        prepared = []
        for kind, record in records.items():
            table = _KINDS.get(str(kind))
            if table is None or not isinstance(record, Mapping):
                raise ValueError("Jenis atau struktur record PE/VC tidak valid.")
            rid = str(record.get("record_id") or "").strip()
            if not _ID_RE.fullmatch(rid):
                raise ValueError("record_id PE/VC tidak valid.")
            status = str(record.get("status") or "REVIEW_REQUIRED").strip().upper()
            if status not in {"DRAFT", "REVIEW_REQUIRED", "REJECTED"}:
                raise ValueError("Status VERIFIED memerlukan workflow review terotorisasi.")
            payload_json = _json(record.get("payload", {}))
            digest = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
            source = str(record.get("source_fingerprint") or digest)
            if not re.fullmatch(r"[0-9a-f]{64}", source):
                raise ValueError("source_fingerprint harus SHA-256.")
            prepared.append((str(kind), table, rid, status, payload_json, digest, source))

        results = []
        with self._transaction() as conn:
            with conn.cursor() as cur:
                for kind, table, rid, status, payload_json, digest, source in prepared:
                    cur.execute(
                        f"""INSERT INTO {table}
                        (owner_id, record_id, entity_id, status, payload, payload_sha256, source_fingerprint, created_by)
                        VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s)
                        ON CONFLICT (owner_id, record_id) DO NOTHING
                        RETURNING record_id, payload_sha256, created_at""",
                        (self.owner_id, rid, entity, status, payload_json, digest, source, self.actor_id),
                    )
                    row = cur.fetchone()
                    created = row is not None
                    if not created:
                        cur.execute(
                            f"SELECT entity_id, status, payload_sha256, source_fingerprint, created_at FROM {table} WHERE owner_id=%s AND record_id=%s",
                            (self.owner_id, rid),
                        )
                        existing = cur.fetchone()
                        if not existing or (existing[0] != entity or existing[1] != status
                                              or existing[2] != digest or existing[3] != source):
                            raise RuntimeError("ID record PE/VC sudah digunakan untuk payload atau metadata berbeda.")
                        row = (rid, existing[2], existing[4])
                    if created:
                        cur.execute(
                            """INSERT INTO pevc_audit_events
                            (owner_id, actor_id, entity_id, record_kind, record_id, operation,
                             payload_sha256, outcome, created_at)
                            VALUES (%s,%s,%s,%s,%s,'CREATE',%s,'SUCCESS',now())""",
                            (self.owner_id, self.actor_id, entity, kind, rid, digest),
                        )
                    results.append({"record_id": rid, "kind": kind, "status": status,
                                    "payload_sha256": digest,
                                    "created_at": row[2].isoformat() if hasattr(row[2], "isoformat") else str(row[2])})
        return results

    def save_source_document(self, record_id: str, entity_id: str, payload: Mapping, *, status="REVIEW_REQUIRED"):
        return self.save("source_document", record_id, payload, entity_id=entity_id, status=status)

    def save_diligence_check(self, record_id: str, entity_id: str, payload: Mapping, *, status="REVIEW_REQUIRED"):
        return self.save("diligence_check", record_id, payload, entity_id=entity_id, status=status)

    def save_model_assumption(self, record_id: str, entity_id: str, payload: Mapping, *, status="REVIEW_REQUIRED"):
        return self.save("model_assumption", record_id, payload, entity_id=entity_id, status=status)

    def save_model_run(self, record_id: str, entity_id: str, payload: Mapping, *, status="REVIEW_REQUIRED"):
        return self.save("model_run", record_id, payload, entity_id=entity_id, status=status)

    def save_valuation_output(self, record_id: str, entity_id: str, payload: Mapping, *, status="REVIEW_REQUIRED"):
        return self.save("valuation_output", record_id, payload, entity_id=entity_id, status=status)

    def save_investment_memo_version(self, record_id: str, entity_id: str, payload: Mapping, *, status="DRAFT"):
        return self.save("investment_memo", record_id, payload, entity_id=entity_id, status=status)

    def list_records(self, kind: str, entity_id: str, *, limit: int = 100) -> list[dict]:
        table = _KINDS.get(str(kind))
        if table is None:
            raise ValueError("Jenis record PE/VC tidak dikenal.")
        entity = str(entity_id or "").strip()
        if not _ID_RE.fullmatch(entity):
            raise ValueError("entity_id tidak valid.")
        size = max(1, min(int(limit), 500))
        with self._transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""SELECT record_id, entity_id, status, payload, payload_sha256,
                    source_fingerprint, created_by, created_at
                    FROM {table} WHERE owner_id=%s AND entity_id=%s
                    ORDER BY created_at DESC, record_id DESC LIMIT %s""",
                    (self.owner_id, entity, size),
                )
                rows = cur.fetchall()
        keys = ("record_id","entity_id","status","payload","payload_sha256",
                "source_fingerprint","created_by","created_at")
        return [dict(zip(keys, row)) for row in rows]
