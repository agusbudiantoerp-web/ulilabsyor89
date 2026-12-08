"""Fail-closed OIDC tenant membership resolution for portfolio casework.

Memberships are server-managed configuration, never user-editable form input.
This module resolves authorization only; persistence must still enforce the
same tenant/reviewer boundary in its database RLS policies.
"""
from __future__ import annotations

from collections.abc import Mapping


_CASEWORK_ROLES = {"portfolio_manager", "admin"}


def _principal(value: object, label: str) -> str:
    principal = str(value or "").strip()
    if "|" not in principal:
        raise PermissionError(f"{label} bukan principal OIDC issuer|sub yang valid.")
    issuer, subject = principal.split("|", 1)
    if (
        not issuer.startswith("https://")
        or not subject.strip()
        or "|" in subject
        or len(principal) > 1024
    ):
        raise PermissionError(f"{label} bukan principal OIDC issuer|sub yang valid.")
    return principal


def resolve_portfolio_casework_access(
    identity: Mapping,
    memberships: Mapping | None = None,
    *,
    selected_owner_id: str | None = None,
) -> dict:
    """Resolve an authenticated principal to exactly one authorized portfolio tenant.

    Configuration shape:
        {
            "https://issuer|owner-sub": {
                "https://issuer|reviewer-sub": {
                    "status": "ACTIVE",
                    "roles": ["portfolio_manager"]
                }
            }
        }

    The role is still taken from the verified OIDC role resolver. A membership
    cannot elevate a viewer/analyst into a portfolio manager or administrator.
    """
    if not isinstance(identity, Mapping):
        raise PermissionError("Identitas OIDC terverifikasi tidak tersedia.")
    principal = _principal(identity.get("subject_id"), "Identitas pengguna")
    actual_role = str(identity.get("role") or "").strip().lower()
    if actual_role not in {"viewer", "analyst", "portfolio_manager", "admin"}:
        raise PermissionError("Role OIDC tidak dikenal; akses casework ditolak.")

    config = {} if memberships is None else memberships
    if not isinstance(config, Mapping):
        raise PermissionError("Konfigurasi keanggotaan portofolio tidak valid.")

    candidates = []
    # A tenant owner is recognized only by an exact match to its configured key.
    if principal in config:
        candidates.append({
            "owner_id": principal,
            "membership_type": "OWNER",
            "granted_roles": [actual_role],
        })

    for raw_owner, raw_members in config.items():
        owner_id = _principal(raw_owner, "Tenant owner")
        if not isinstance(raw_members, Mapping):
            raise PermissionError("Daftar reviewer tenant harus berupa mapping.")
        if principal not in raw_members:
            continue
        grant = raw_members[principal]
        if not isinstance(grant, Mapping):
            raise PermissionError("Grant reviewer harus berupa mapping terstruktur.")
        if str(grant.get("status") or "").strip().upper() != "ACTIVE":
            continue
        raw_roles = grant.get("roles")
        if isinstance(raw_roles, str):
            raw_roles = [raw_roles]
        if not isinstance(raw_roles, (list, tuple, set)) or not raw_roles:
            raise PermissionError("Grant reviewer harus menyebutkan role yang diizinkan.")
        granted_roles = {str(role).strip().lower() for role in raw_roles}
        if not granted_roles.issubset(_CASEWORK_ROLES):
            raise PermissionError("Grant reviewer berisi role casework yang tidak diizinkan.")
        if actual_role not in granted_roles:
            continue
        if actual_role not in _CASEWORK_ROLES:
            continue
        candidates.append({
            "owner_id": owner_id,
            "membership_type": "REVIEWER",
            "granted_roles": sorted(granted_roles),
        })

    # Deduplicate exact owner/member overlap without silently choosing a tenant.
    unique = {item["owner_id"]: item for item in candidates}
    candidates = list(unique.values())
    if selected_owner_id is not None:
        selected = _principal(selected_owner_id, "Tenant yang dipilih")
        candidates = [item for item in candidates if item["owner_id"] == selected]
    if len(candidates) != 1:
        if not candidates:
            raise PermissionError("Tidak ada keanggotaan casework aktif untuk identitas ini.")
        raise PermissionError("Identitas memiliki lebih dari satu tenant; tenant harus dipilih secara eksplisit.")

    result = candidates[0]
    return {
        "owner_id": result["owner_id"],
        "actor_id": principal,
        "actor_role": actual_role,
        "membership_type": result["membership_type"],
        "granted_roles": result["granted_roles"],
        "oidc_verified": True,
        "membership_source": "SERVER_MANAGED_CONFIGURATION",
        "read_only_authorization": True,
        "limitations": [
            "Keanggotaan hanya sah bila konfigurasi dikelola administrator di server secrets.",
            "Role grant tidak dapat menaikkan role OIDC aktual pengguna.",
            "Database RLS dan penyimpanan event harus memvalidasi owner_id serta actor_id secara terpisah sebelum kolaborasi lintas pengguna diaktifkan.",
        ],
    }
