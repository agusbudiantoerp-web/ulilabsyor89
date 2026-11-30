"""Server-side role permissions and tamper-evident audit event storage.

OIDC identity verification and immutable issuer-bound principal resolution live in
auth.py. This module enforces the server-managed role map supplied by that layer
and provides the shared audit log; it is not an identity provider.
"""
from __future__ import annotations

import hashlib
import json
import numbers
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from collections.abc import Mapping


ROLE_PERMISSIONS = {
    "viewer": {"view_dashboard", "view_reports"},
    "analyst": {"view_dashboard", "view_reports", "run_analysis", "export_reports", "manage_thesis"},
    "portfolio_manager": {
        "view_dashboard", "view_reports", "run_analysis", "export_reports",
        "manage_portfolio", "manage_thesis", "approve_thesis",
    },
    "admin": {
        "view_dashboard", "view_reports", "run_analysis", "export_reports",
        "manage_portfolio", "manage_thesis", "approve_thesis", "manage_users", "manage_model_config", "view_audit",
    },
}


def normalize_role(role: str | None) -> str:
    value = str(role or "").strip().lower()
    if value not in ROLE_PERMISSIONS:
        raise ValueError("Role tidak dikenal; akses ditolak.")
    return value


def resolve_role_for_subject(subject_id: str | None, role_mapping: Mapping) -> str:
    """Resolve a verified immutable identity subject through server-managed role mapping."""
    subject = str(subject_id or "").strip()
    if not subject or not isinstance(role_mapping, Mapping):
        raise PermissionError("Identitas terverifikasi atau pemetaan role tidak tersedia.")
    role = role_mapping.get(subject)
    if role is None:
        raise PermissionError("Identitas belum diberi role; akses ditolak.")
    try:
        return normalize_role(role)
    except ValueError as exc:
        raise PermissionError("Role identitas tidak valid; akses ditolak.") from exc


def has_permission(role: str | None, permission: str) -> bool:
    normalized = normalize_role(role)
    return permission in ROLE_PERMISSIONS[normalized]


def require_permission(role: str | None, permission: str) -> None:
    if not has_permission(role, permission):
        raise PermissionError(f"Akses ditolak: role tidak memiliki izin {permission}.")


def _database_url() -> str | None:
    value = os.getenv("DATABASE_URL") or os.getenv("CLOUD_DATABASE_URL")
    if value:
        return value.strip()
    try:
        import streamlit as st
        value = st.secrets.get("DATABASE_URL") or st.secrets.get("CLOUD_DATABASE_URL")
        if not value:
            database = st.secrets.get("database", {})
            value = database.get("url") if hasattr(database, "get") else None
        return str(value).strip() if value else None
    except Exception:
        return None


def _connect_sqlite(path: str | None = None) -> sqlite3.Connection:
    target = path or os.getenv("AUDIT_DB_PATH", "data/audit_log.sqlite3")
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(target, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            occurred_at TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id TEXT NOT NULL,
            details_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        )
    """)
    return db


def _connect_postgres(actor_id: str, actor_role: str):
    url = _database_url()
    if not url:
        raise RuntimeError("DATABASE_URL belum dikonfigurasi.")
    from postgres_rls import connect_with_owner_context
    # Audit access is scoped to the authenticated actor; admin visibility is
    # granted by the database policy only when this trusted role context is set.
    return connect_with_owner_context(
        url, owner_id=actor_id, actor_id=actor_id, actor_role=actor_role,
    )


def initialize_postgres_audit_schema() -> None:
    """Create audit tables using the explicitly enabled administrator migration only."""
    if os.getenv("AI_EQUITY_RESEARCH_ALLOW_SCHEMA_INIT") != "YES":
        raise RuntimeError("Audit schema initialization is restricted to the explicit migration command.")
    url = _database_url()
    if not url:
        raise RuntimeError("DATABASE_URL belum dikonfigurasi.")
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Driver PostgreSQL belum terpasang. Instal psycopg[binary].") from exc
    with psycopg.connect(url, connect_timeout=15) as db:
        with db.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    id BIGSERIAL PRIMARY KEY,
                    occurred_at TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS audit_chain_lock (
                    id INTEGER PRIMARY KEY CHECK (id=1)
                )
            """)
            cur.execute("INSERT INTO audit_chain_lock(id) VALUES(1) ON CONFLICT(id) DO NOTHING")
            cur.execute("ALTER TABLE audit_chain_lock ADD COLUMN IF NOT EXISTS last_hash TEXT NOT NULL DEFAULT 'GENESIS'")
            cur.execute("UPDATE audit_chain_lock SET last_hash=COALESCE((SELECT event_hash FROM audit_events ORDER BY id DESC LIMIT 1), 'GENESIS') WHERE id=1")


def resolve_audit_storage_path(configured_path: str | None = None) -> str | None:
    """Prefer the configured PostgreSQL audit store over a legacy SQLite path."""
    if _database_url():
        return None
    return str(configured_path) if configured_path else None


def _connect(
    path: str | None = None, *, actor_id: str | None = None,
    actor_role: str | None = None,
):
    if path is not None or not _database_url():
        return _connect_sqlite(path)
    if not actor_id:
        raise PermissionError("Identitas pengguna diperlukan untuk koneksi audit PostgreSQL.")
    return _connect_postgres(str(actor_id), str(actor_role or ""))


def _canonical_event(event: dict[str, Any]) -> str:
    return json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _contains_secret_key(value: Any) -> bool:
    """Reject credential-like keys recursively, including common naming variants."""
    forbidden_fragments = (
        "password", "token", "secret", "apikey", "databaseurl",
        "authorization", "privatekey", "clientsecret",
    )
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = "".join(ch for ch in str(key).lower() if ch.isalnum())
            if any(fragment in normalized for fragment in forbidden_fragments):
                return True
            if _contains_secret_key(child):
                return True
    elif isinstance(value, (list, tuple)):
        return any(_contains_secret_key(item) for item in value)
    return False


def record_audit_event(
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str = "",
    details: dict | None = None,
    path: str | None = None,
) -> int:
    """Append an event; actor identity must come from trusted authentication."""
    actor = str(actor_id or "").strip()
    action_value = str(action or "").strip()
    resource = str(resource_type or "").strip()
    if not actor or not action_value or not resource:
        raise ValueError("Actor, action, dan resource_type wajib diisi.")
    role = normalize_role(actor_role)
    payload = details or {}
    if not isinstance(payload, dict):
        raise ValueError("details harus berupa dictionary.")
    # Do not store likely credentials/secrets in audit payloads, including nested values.
    if _contains_secret_key(payload):
        raise ValueError("Audit details tidak boleh memuat kredensial atau secret.")

    if path is None and _database_url():
        with _connect_postgres(actor, role) as db:
            with db.cursor() as cur:
                # The global head is stored separately so tenant-scoped readers
                # never need unrestricted SELECT access to other audit events.
                cur.execute("SELECT last_hash FROM audit_chain_lock WHERE id=1 FOR UPDATE")
                lock_row = cur.fetchone()
                if not lock_row:
                    raise RuntimeError("Audit chain lock is not provisioned.")
                previous_hash = str(lock_row["last_hash"] or "GENESIS")
                event = {
                    "occurred_at": datetime.now(timezone.utc).isoformat(),
                    "actor_id": actor, "actor_role": role, "action": action_value,
                    "resource_type": resource, "resource_id": str(resource_id or ""),
                    "details_json": _canonical_event(payload), "previous_hash": previous_hash,
                }
                event_hash = hashlib.sha256(_canonical_event(event).encode("utf-8")).hexdigest()
                cur.execute("""
                    INSERT INTO audit_events(
                        occurred_at,actor_id,actor_role,action,resource_type,
                        resource_id,details_json,previous_hash,event_hash
                    ) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
                """, (
                    event["occurred_at"], actor, role, action_value, resource,
                    event["resource_id"], event["details_json"], previous_hash, event_hash,
                ))
                event_id = int(cur.fetchone()["id"])
                cur.execute("UPDATE audit_chain_lock SET last_hash=%s WHERE id=1", (event_hash,))
                return event_id

    with _connect_sqlite(path) as db:
        # Serialize local appends so concurrent writers cannot fork the hash chain.
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute(
            "SELECT event_hash FROM audit_events ORDER BY id DESC LIMIT 1"
        ).fetchone()
        previous_hash = str(previous["event_hash"]) if previous else "GENESIS"
        event = {
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor,
            "actor_role": role,
            "action": action_value,
            "resource_type": resource,
            "resource_id": str(resource_id or ""),
            "details_json": _canonical_event(payload),
            "previous_hash": previous_hash,
        }
        event_hash = hashlib.sha256(_canonical_event(event).encode("utf-8")).hexdigest()
        cur = db.execute("""
            INSERT INTO audit_events(
                occurred_at, actor_id, actor_role, action, resource_type,
                resource_id, details_json, previous_hash, event_hash
            ) VALUES(?,?,?,?,?,?,?,?,?)
        """, (
            event["occurred_at"], actor, role, action_value, resource,
            event["resource_id"], event["details_json"], previous_hash, event_hash,
        ))
        return int(cur.lastrowid)


def verify_audit_chain(
    path: str | None = None, *, actor_id: str | None = None,
    actor_role: str | None = None,
) -> dict:
    if path is None and _database_url():
        if not actor_id or normalize_role(actor_role) != "admin":
            raise PermissionError("Verifikasi seluruh hash chain hanya tersedia untuk administrator.")
        db_context = _connect_postgres(str(actor_id), str(actor_role))
    else:
        db_context = _connect(path)
    with db_context as db:
        rows = db.execute("SELECT * FROM audit_events ORDER BY id").fetchall()
    previous_hash = "GENESIS"
    for row in rows:
        event = {
            "occurred_at": row["occurred_at"],
            "actor_id": row["actor_id"],
            "actor_role": row["actor_role"],
            "action": row["action"],
            "resource_type": row["resource_type"],
            "resource_id": row["resource_id"],
            "details_json": row["details_json"],
            "previous_hash": row["previous_hash"],
        }
        expected = hashlib.sha256(_canonical_event(event).encode("utf-8")).hexdigest()
        if row["previous_hash"] != previous_hash or row["event_hash"] != expected:
            return {"valid": False, "checked_events": int(row["id"]), "failed_event_id": int(row["id"])}
        previous_hash = row["event_hash"]
    return {"valid": True, "checked_events": len(rows), "failed_event_id": None}


def list_audit_events(
    limit: int = 100, path: str | None = None, *,
    actor_id: str | None = None, actor_role: str | None = None,
) -> list[dict]:
    if isinstance(limit, bool) or not isinstance(limit, numbers.Integral) or int(limit) < 1:
        raise ValueError("Limit harus berupa bilangan bulat positif.")
    bounded = min(int(limit), 1000)
    query = (
        "SELECT id, occurred_at, actor_id, actor_role, action, resource_type, "
        "resource_id, details_json, previous_hash, event_hash "
        "FROM audit_events ORDER BY id DESC LIMIT "
    )
    if path is None and _database_url():
        if not actor_id:
            raise PermissionError("Identitas pengguna diperlukan untuk membaca audit log.")
        with _connect_postgres(str(actor_id), str(actor_role or "")) as db:
            return [dict(row) for row in db.execute(query + "%s", (bounded,)).fetchall()]
    with _connect_sqlite(path) as db:
        rows = db.execute(query + "?", (bounded,)).fetchall()
    return [dict(row) for row in rows]
