"""Trusted identity context shared by integrated investment engines.

Only call this module with claims obtained from the authenticated OIDC session.
Never construct a tenant context from browser input, workbook metadata, or URLs.
"""
from __future__ import annotations


def build_integrated_identity(*, issuer: str, subject_id: str, role: str) -> dict:
    """Build the minimal server-side identity context for downstream engines."""
    trusted_issuer = str(issuer or "").strip().rstrip("/")
    trusted_subject = str(subject_id or "").strip()
    trusted_role = str(role or "").strip().lower()

    if not trusted_issuer.startswith("https://"):
        raise ValueError("OIDC issuer harus menggunakan HTTPS.")
    if not trusted_subject:
        raise ValueError("OIDC subject wajib tersedia.")
    if not trusted_role:
        raise ValueError("Role hasil pemetaan server wajib tersedia.")

    return {
        "issuer": trusted_issuer,
        "subject_id": trusted_subject,
        "role": trusted_role,
        "principal": f"{trusted_issuer}|{trusted_subject}",
    }



def build_integrated_identity_from_resolved_identity(identity: dict) -> dict:
    """Build engine context from the verified auth resolver result.

    subject_id in resolve_streamlit_identity is already the canonical
    issuer|sub role-mapping key. Use provider_subject here to avoid
    accidentally prefixing the issuer twice.
    """
    if not isinstance(identity, dict):
        raise TypeError("Identitas hasil autentikasi harus berupa mapping.")
    issuer = identity.get("issuer", "")
    provider_subject = identity.get("provider_subject", "")
    role = identity.get("role", "")
    if not provider_subject:
        raise ValueError("OIDC provider_subject wajib tersedia.")
    return build_integrated_identity(
        issuer=issuer,
        subject_id=provider_subject,
        role=role,
    )


def configure_neon_storage_environment(secrets, environ=None) -> bool:
    """Copy server-side Streamlit secrets into boto3's standard env chain.

    Values are never returned, logged, or written to disk. Returns True only
    when the complete S3 configuration is available.
    """
    import os

    target = os.environ if environ is None else environ
    keys = (
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_ENDPOINT_URL_S3",
        "AWS_REGION",
        "TSFA_OBJECT_STORAGE_BUCKET",
    )
    values = {}
    for key in keys:
        try:
            value = secrets.get(key)
        except Exception:
            value = None
        if value is not None and str(value).strip():
            values[key] = str(value).strip()

    configured = (
        len(values) == len(keys)
        and values.get("AWS_ENDPOINT_URL_S3", "").startswith("https://")
        and bool(values.get("TSFA_OBJECT_STORAGE_BUCKET"))
    )
    if not configured:
        # Do not leave inherited or partially supplied credentials available
        # to boto3 when the complete server-side configuration is invalid.
        for key in keys:
            target.pop(key, None)
        return False

    target.update(values)
    return True



def configure_neon_database_environment(secrets, environ=None) -> bool:
    """Accept only the restricted Preview runtime role's server-side DSN."""
    import os
    from urllib.parse import unquote, urlsplit

    target = os.environ if environ is None else environ
    value = None
    try:
        database = secrets.get("database", {})
        if hasattr(database, "get"):
            value = database.get("url") or database.get("DATABASE_URL")
    except Exception:
        value = None
    if not value:
        try:
            value = secrets.get("DATABASE_URL")
        except Exception:
            value = None
    if not value:
        value = target.get("DATABASE_URL")

    raw = str(value or "").strip()
    try:
        parsed = urlsplit(raw)
        username = unquote(parsed.username or "")
        valid = (
            parsed.scheme in {"postgres", "postgresql"}
            and username == "ai_equity_preview_runtime"
            and bool(parsed.hostname)
            and bool(parsed.path.strip("/"))
        )
    except Exception:
        valid = False

    if valid:
        target["DATABASE_URL"] = raw
        return True
    target.pop("DATABASE_URL", None)
    return False
