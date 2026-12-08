"""PostgreSQL persistence for explicitly shared, privacy-minimized case snapshots.

This store is intentionally separate from portfolio ledgers and broker/bank data.
Database RLS is the final authorization boundary; Python checks provide an
additional fail-closed layer, not a replacement for RLS.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from collections.abc import Mapping
from typing import Any
from uuid import uuid4

from portfolio_casework_access import resolve_portfolio_casework_access
from portfolio_casework_sharing import authorize_shared_case_snapshot


def _database_url() -> str:
    value = os.getenv("DATABASE_URL") or os.getenv("CLOUD_DATABASE_URL")
    if value:
        return str(value).strip()
    try:
        import streamlit as st
        value = st.secrets.get("DATABASE_URL") or st.secrets.get("CLOUD_DATABASE_URL")
        if not value:
            database = st.secrets.get("database", {})
            value = database.get("url") if hasattr(database, "get") else None
        if value:
            return str(value).strip()
    except Exception:
        pass
    raise RuntimeError("DATABASE_URL belum dikonfigurasi untuk casework sharing.")


def _connect(owner_id: str, actor_id: str, actor_role: str):
    from postgres_rls import connect_with_owner_context
    return connect_with_owner_context(
        _database_url(), owner_id, actor_id, actor_role=actor_role
    )


def _validate_snapshot(snapshot: Mapping) -> tuple[str, str, str]:
    if not isinstance(snapshot, Mapping) or snapshot.get("schema_version") != 1:
        raise ValueError("Format snapshot case tidak didukung.")
    owner_id = str(snapshot.get("owner_id") or "").strip()
    reviewer_id = str(snapshot.get("reviewer_id") or "").strip()
    checksum = str(snapshot.get("sha256") or "").strip()
    if not owner_id or not reviewer_id or owner_id == reviewer_id or len(checksum) != 64:
        raise ValueError("Identitas owner/reviewer atau checksum snapshot tidak lengkap.")
    allowed_top_level = {
        "schema_version", "owner_id", "reviewer_id", "reviewer_role",
        "membership_type", "generated_at", "case", "scope", "limitations", "sha256",
    }
    if set(snapshot) != allowed_top_level:
        raise ValueError("Snapshot memuat field tingkat atas yang tidak diizinkan.")
    if snapshot.get("membership_type") != "REVIEWER":
        raise ValueError("Snapshot hanya boleh ditujukan kepada reviewer.")
    if str(snapshot.get("reviewer_role") or "").strip().lower() not in {
        "portfolio_manager", "admin",
    }:
        raise ValueError("Role reviewer snapshot tidak diizinkan.")
    case = snapshot.get("case")
    allowed_case_fields = {
        "case_id", "source", "evidence_layer", "status", "priority", "ticker",
        "reference", "settlement_reference", "date", "settlement_date",
        "currency", "event_id", "fingerprint",
    }
    if not isinstance(case, Mapping) or not set(case).issubset(allowed_case_fields):
        raise ValueError("Snapshot memuat field kasus di luar allowlist privasi.")
    if not isinstance(snapshot.get("limitations"), list):
        raise ValueError("Limitasi snapshot harus berupa daftar.")
    payload = {key: value for key, value in snapshot.items() if key != "sha256"}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    if len(canonical.encode("utf-8")) > 32_000:
        raise ValueError("Snapshot case melebihi batas ukuran 32 KB.")
    expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(checksum, expected):
        raise ValueError("Checksum snapshot tidak valid.")
    if snapshot.get("scope") != "CASE_SNAPSHOT_ONLY":
        raise ValueError("Scope snapshot tidak diizinkan.")
    case_id = str(case.get("case_id") or "").strip()
    if not case_id or len(case_id) > 64:
        raise ValueError("Case ID snapshot tidak tersedia atau melebihi batas.")
    return owner_id, reviewer_id, case_id


def save_shared_case_snapshot(
    snapshot: Mapping, *, identity: Mapping, memberships: Mapping
) -> str:
    """Owner-only insert; a reviewer cannot create or replace a shared snapshot."""
    owner_id, reviewer_id, case_id = _validate_snapshot(snapshot)
    access = resolve_portfolio_casework_access(identity, memberships, selected_owner_id=owner_id)
    if access["membership_type"] != "OWNER" or access["actor_id"] != owner_id:
        raise PermissionError("Hanya owner tenant yang dapat membagikan snapshot.")
    try:
        reviewer_access = resolve_portfolio_casework_access(
            {"subject_id": reviewer_id, "role": snapshot.get("reviewer_role")},
            memberships,
            selected_owner_id=owner_id,
        )
    except PermissionError as exc:
        # A revoked/missing grant is an expected authorization denial at the
        # sharing boundary. Preserve the actionable domain-level reason rather
        # than leaking a lower-level tenant-resolution message to the UI.
        raise PermissionError(
            "Reviewer snapshot tidak lagi memiliki grant aktif; pembagian ditolak."
        ) from exc
    if reviewer_access["membership_type"] != "REVIEWER":
        raise PermissionError("Reviewer snapshot tidak lagi memiliki grant aktif; pembagian ditolak.")
    serialized = json.dumps(dict(snapshot), sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    share_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    with _connect(owner_id, access["actor_id"], access["actor_role"]) as db:
        with db.cursor() as cur:
            cur.execute(
                """INSERT INTO portfolio_casework_shares
                   (share_id, owner_id, case_id, reviewer_id, snapshot, checksum, created_at)
                   VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s)""",
                (share_id, owner_id, case_id, reviewer_id, serialized, snapshot["sha256"], now),
            )
    return share_id


def get_shared_case_snapshot(
    share_id: str, *, identity: Mapping, memberships: Mapping,
    selected_owner_id: str | None = None,
) -> dict:
    """Read only the caller's own tenant snapshot or a snapshot addressed to them."""
    if not str(share_id or "").strip():
        raise ValueError("Share ID wajib diisi.")
    principal = str(identity.get("subject_id") or "").strip()
    if not principal:
        raise PermissionError("Identitas OIDC tidak tersedia.")
    if selected_owner_id:
        owner_hint = selected_owner_id
    else:
        # Resolve without guessing a tenant; the RLS query remains tenant-bound.
        access = resolve_portfolio_casework_access(identity, memberships)
        owner_hint = access["owner_id"]
    access = resolve_portfolio_casework_access(identity, memberships, selected_owner_id=owner_hint)
    with _connect(access["owner_id"], access["actor_id"], access["actor_role"]) as db:
        with db.cursor() as cur:
            cur.execute(
                """SELECT snapshot FROM portfolio_casework_shares
                   WHERE share_id=%s AND owner_id=%s
                     AND (reviewer_id=%s OR owner_id=%s)
                     AND (revoked_at IS NULL OR owner_id=%s)""",
                (share_id, access["owner_id"], access["actor_id"],
                 access["actor_id"], access["actor_id"]),
            )
            row = cur.fetchone()
    if not row:
        raise PermissionError("Snapshot tidak ditemukan, telah dicabut, atau bukan untuk identitas ini.")
    snapshot = row["snapshot"]
    if isinstance(snapshot, str):
        snapshot = json.loads(snapshot)
    authorized = authorize_shared_case_snapshot(
        snapshot, identity=identity, memberships=memberships,
        selected_owner_id=access["owner_id"],
    )
    return {"share_id": share_id, **authorized}


def record_shared_case_snapshot_view(
    share_id: str, *, owner_id: str, reviewer_id: str, reviewer_role: str,
) -> int:
    """Record a reviewer-attributed read event in the existing actor-scoped audit chain.

    This is intentionally called only after get_shared_case_snapshot has
    re-authorized and returned the snapshot. The audit actor remains the
    authenticated reviewer; it is never rewritten as the tenant owner.
    """
    share = str(share_id or "").strip()
    owner = str(owner_id or "").strip()
    reviewer = str(reviewer_id or "").strip()
    if not share or len(share) > 128 or not owner or not reviewer or owner == reviewer:
        raise ValueError("Identitas share, owner, atau reviewer tidak valid.")
    role = str(reviewer_role or "").strip().lower()
    if role not in {"portfolio_manager", "admin"}:
        raise PermissionError("Role reviewer tidak diizinkan mencatat akses snapshot.")
    from security_controls import record_audit_event

    owner_fingerprint = hashlib.sha256(owner.encode("utf-8")).hexdigest()[:16]
    return record_audit_event(
        reviewer, role,
        "PORTFOLIO_CASE_SNAPSHOT_VIEWED",
        "portfolio_casework_share",
        share,
        details={
            "owner_fingerprint": owner_fingerprint,
            "scope": "CASE_SNAPSHOT_ONLY",
            "read_only": True,
            "actor_attribution": "AUTHENTICATED_REVIEWER",
        },
    )


def revoke_shared_case_snapshot(
    share_id: str, *, identity: Mapping, memberships: Mapping,
    selected_owner_id: str | None = None,
) -> bool:
    """Owner-only soft revoke; reviewer access ends immediately after commit."""
    access = resolve_portfolio_casework_access(
        identity, memberships, selected_owner_id=selected_owner_id
    )
    if access["membership_type"] != "OWNER" or access["actor_id"] != access["owner_id"]:
        raise PermissionError("Hanya owner tenant yang dapat mencabut snapshot.")
    now = datetime.now(timezone.utc).isoformat()
    with _connect(access["owner_id"], access["actor_id"], access["actor_role"]) as db:
        with db.cursor() as cur:
            cur.execute(
                """UPDATE portfolio_casework_shares SET revoked_at=%s
                   WHERE share_id=%s AND owner_id=%s AND revoked_at IS NULL
                   RETURNING share_id""",
                (now, share_id, access["owner_id"]),
            )
            return cur.fetchone() is not None



def list_shared_case_snapshots(
    *, identity: Mapping, memberships: Mapping,
    selected_owner_id: str | None = None,
) -> list[dict]:
    """Owner-only inventory; returns metadata, never the snapshot payload."""
    access = resolve_portfolio_casework_access(
        identity, memberships, selected_owner_id=selected_owner_id
    )
    if access["membership_type"] != "OWNER" or access["actor_id"] != access["owner_id"]:
        raise PermissionError("Inventaris berbagi hanya tersedia bagi owner tenant.")
    with _connect(access["owner_id"], access["actor_id"], access["actor_role"]) as db:
        with db.cursor() as cur:
            cur.execute(
                """SELECT share_id, case_id, reviewer_id, checksum, created_at, revoked_at
                   FROM portfolio_casework_shares
                   WHERE owner_id=%s ORDER BY created_at DESC""",
                (access["owner_id"],),
            )
            rows = cur.fetchall()
    return [dict(row) for row in rows]
