"""Adapter from AI Equity Research bank RIM output to canonical contracts.

This is a pure mapping boundary: it does not persist data or alter either engine.
"""
from __future__ import annotations

from collections.abc import Mapping
import math
import re
from typing import Any

from contracts import ValuationSnapshot, canonical_fingerprint


def _verified_bank_provenance(result: Mapping[str, Any]) -> bool:
    """Require the bank engine's full verification evidence, not a status label."""
    quality = result.get("data_quality")
    if not isinstance(quality, Mapping) or quality.get("status") != "VERIFIED":
        return False
    required_flags = (
        "core_fundamentals_attestation_valid",
        "source_url_valid_https",
        "source_url_official",
        "source_confirmed",
        "source_period_matches_financials",
    )
    if any(quality.get(flag) is not True for flag in required_flags):
        return False
    if quality.get("fundamental_freshness_status") != "CURRENT":
        return False
    if quality.get("missing_fields"):
        return False
    provenance = quality.get("document_provenance")
    if not isinstance(provenance, Mapping) or not re.fullmatch(
        r"[0-9a-fA-F]{64}", str(provenance.get("sha256") or "")
    ):
        return False
    metrics = quality.get("metrics")
    required_metrics = (
        "NPL gross (%)", "CAR (%)", "LDR (%)", "NIM (%)",
        "Official reported ROE (%)",
    )
    if not isinstance(metrics, Mapping):
        return False
    for field in required_metrics:
        try:
            metric = float(metrics.get(field))
        except (TypeError, ValueError):
            return False
        if not math.isfinite(metric):
            return False
    checks = quality.get("checks")
    if not isinstance(checks, (list, tuple)) or not checks:
        return False
    if any(
        not isinstance(check, Mapping)
        or check.get("Status") not in {"PASS", "CALCULATED"}
        for check in checks
    ):
        return False
    return True


def bank_rim_to_snapshot(
    result: Mapping[str, Any],
    *,
    owner_id: str,
    entity_id: str,
    as_of: str,
    snapshot_id: str,
    input_payload: Mapping[str, Any],
    model_version: str = "1.0",
) -> ValuationSnapshot:
    """Convert a completed bank RIM result into a provenance-aware snapshot.

    Per-share outputs remain explicitly per-share; they are never mislabeled as
    total equity value. Non-verified source quality can never become VERIFIED.
    """
    if not isinstance(result, Mapping) or result.get("available") is not True:
        raise ValueError("Hanya hasil valuasi bank yang available dapat dipetakan.")
    method = str(result.get("method") or "").strip()
    if method != "Residual Income Model (RIM)":
        raise ValueError("Adapter ini hanya menerima Residual Income Model (RIM).")
    currency = str(result.get("currency") or "").strip().upper()
    assumptions = result.get("assumptions")
    if not isinstance(assumptions, Mapping) or not assumptions:
        raise ValueError("Asumsi RIM tidak tersedia; snapshot tidak dibuat.")
    if not isinstance(input_payload, Mapping) or not input_payload:
        raise ValueError("Input model diperlukan untuk membuat fingerprint.")
    quality = str(result.get("data_quality_status") or "").strip().upper()
    if quality == "VERIFIED" and _verified_bank_provenance(result):
        status = "VERIFIED"
    elif quality in {"INSUFFICIENT DATA", "INSUFFICIENT_DATA"}:
        status = "INSUFFICIENT_DATA"
    else:
        status = "REVIEW_REQUIRED"
    warnings = [str(item) for item in (result.get("warnings") or [])]
    if status != "VERIFIED":
        warnings.append(
            f"Data quality evidence is incomplete or not verified (source status: {quality or 'UNKNOWN'}); snapshot ditahan untuk review."
        )
    warnings.append(
        "Nilai intrinsik dan harga pasar disimpan sebagai nilai per saham, bukan total equity value."
    )
    return ValuationSnapshot(
        snapshot_id=snapshot_id,
        owner_id=owner_id,
        entity_id=entity_id,
        market="IDX",
        model_name=method,
        model_version=model_version,
        as_of=as_of,
        currency=currency,
        enterprise_value=None,
        equity_value=None,
        status=status,
        assumptions_hash=canonical_fingerprint(assumptions),
        input_fingerprint=canonical_fingerprint(input_payload),
        warnings=tuple(warnings),
        equity_value_per_share=result.get("intrinsic_value_per_share"),
        current_price_per_share=result.get("current_price"),
    )
