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
