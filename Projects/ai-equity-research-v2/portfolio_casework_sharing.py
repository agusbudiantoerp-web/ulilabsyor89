"""Privacy-minimized case snapshots for explicitly assigned portfolio reviewers.

This module prepares and authorizes a bounded case snapshot. It deliberately
does not grant access to portfolio ledgers, broker statements, bank statements,
or the shared audit chain. Persistence and database RLS remain a separate gate.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from collections.abc import Mapping

from portfolio_casework_access import resolve_portfolio_casework_access


_SHARED_FIELDS = (
    "case_id", "source", "evidence_layer", "status", "priority", "ticker",
    "reference", "settlement_reference", "date", "settlement_date",
    "currency", "event_id", "fingerprint",
)
_MAX_SNAPSHOT_BYTES = 32_000


def _canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def build_shared_case_snapshot(
    *,
    owner_id: str,
    reviewer_id: str,
    reviewer_role: str,
    case: Mapping,
    memberships: Mapping,
    generated_at: str | None = None,
) -> dict:
    """Build a minimal case snapshot for one explicitly authorized reviewer."""
    if not isinstance(case, Mapping):
        raise ValueError("Data case harus berupa mapping.")
    raw_case_size = len(_canonical(dict(case)).encode("utf-8"))
    if raw_case_size > _MAX_SNAPSHOT_BYTES:
        raise ValueError("Evidence case melebihi batas ukuran 32 KB sebelum sanitasi.")
    access = resolve_portfolio_casework_access(
        {"subject_id": reviewer_id, "role": reviewer_role},
        memberships,
        selected_owner_id=owner_id,
    )
    if access["membership_type"] != "REVIEWER":
        raise PermissionError("Snapshot sharing hanya untuk reviewer yang diberi grant aktif.")
    case_id = str(case.get("case_id") or "").strip()
    if not case_id or len(case_id) > 64:
        raise ValueError("Case ID wajib diisi dan maksimal 64 karakter.")

    evidence = {
        field: case.get(field)
        for field in _SHARED_FIELDS
        if field in case and case.get(field) is not None
    }
    evidence["case_id"] = case_id
    payload = {
        "schema_version": 1,
        "owner_id": access["owner_id"],
        "reviewer_id": access["actor_id"],
        "reviewer_role": access["actor_role"],
        "membership_type": "REVIEWER",
        "generated_at": str(generated_at or datetime.now(timezone.utc).isoformat()),
        "case": evidence,
        "scope": "CASE_SNAPSHOT_ONLY",
        "limitations": [
            "Snapshot tidak memberikan akses ke portfolio ledger, bank/broker statement, atau audit chain.",
            "Snapshot adalah salinan evidence saat dibagikan dan tidak otomatis mengikuti perubahan sumber.",
            "Fingerprint/checksum bukan tanda tangan digital atau bukti autentisitas dokumen sumber.",
            "Penyimpanan dan pembacaan lintas akun tetap harus dilindungi database RLS sebelum dipakai di aplikasi.",
        ],
    }
    canonical = _canonical(payload)
    if len(canonical.encode("utf-8")) > _MAX_SNAPSHOT_BYTES:
        raise ValueError("Snapshot case melebihi batas ukuran 32 KB.")
    payload["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def authorize_shared_case_snapshot(
    snapshot: Mapping,
    *,
    identity: Mapping,
    memberships: Mapping,
    selected_owner_id: str | None = None,
) -> dict:
    """Authorize owner or assigned reviewer against a prepared snapshot."""
    if not isinstance(snapshot, Mapping) or snapshot.get("schema_version") != 1:
        raise PermissionError("Format snapshot case tidak dikenal.")
    owner_id = str(snapshot.get("owner_id") or "").strip()
    reviewer_id = str(snapshot.get("reviewer_id") or "").strip()
    if not owner_id or not reviewer_id:
        raise PermissionError("Identitas owner/reviewer pada snapshot tidak lengkap.")
    access = resolve_portfolio_casework_access(
        identity, memberships, selected_owner_id=selected_owner_id or owner_id,
    )
    if access["owner_id"] != owner_id:
        raise PermissionError("Snapshot bukan milik tenant yang dipilih.")
    if access["membership_type"] == "REVIEWER" and access["actor_id"] != reviewer_id:
        raise PermissionError("Snapshot hanya tersedia untuk reviewer yang ditugaskan.")
    if access["membership_type"] not in {"OWNER", "REVIEWER"}:
        raise PermissionError("Membership tidak berwenang membaca snapshot.")
    payload = {key: value for key, value in snapshot.items() if key != "sha256"}
    expected = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
    if str(snapshot.get("sha256") or "") != expected:
        raise PermissionError("Checksum snapshot tidak cocok; akses ditolak.")
    return {
        "authorized": True,
        "owner_id": owner_id,
        "actor_id": access["actor_id"],
        "membership_type": access["membership_type"],
        "scope": "CASE_SNAPSHOT_ONLY",
        "case": dict(snapshot.get("case") or {}),
    }
