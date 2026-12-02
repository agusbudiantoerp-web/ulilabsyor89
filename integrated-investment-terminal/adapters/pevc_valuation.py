"""Adapter for PE/VC terminal FCFF DCF outputs."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from contracts import ValuationSnapshot, canonical_fingerprint


def pevc_dcf_to_snapshot(
    result: Mapping[str, Any],
    *,
    owner_id: str,
    entity_id: str,
    as_of: str,
    snapshot_id: str,
    currency: str,
    assumptions: Mapping[str, Any],
    input_payload: Mapping[str, Any],
    model_version: str = "1.0",
) -> ValuationSnapshot:
    """Map PE/VC DCF totals into canonical valuation fields.

    Workbook/source checks in the PE/VC engine are structural and do not
    independently verify financial statements. Therefore this adapter always
    marks the snapshot REVIEW_REQUIRED pending source-level diligence.
    """
    if not isinstance(result, Mapping):
        raise ValueError("Hasil PE/VC DCF harus berupa mapping.")
    if not isinstance(assumptions, Mapping) or not assumptions:
        raise ValueError("Asumsi PE/VC diperlukan.")
    if not isinstance(input_payload, Mapping) or not input_payload:
        raise ValueError("Input PE/VC diperlukan untuk fingerprint.")
    if result.get("enterprise_value") is None or result.get("equity_value") is None:
        raise ValueError("Enterprise value dan equity value DCF wajib tersedia.")
    warnings = [
        "PE/VC workbook quality checks bersifat struktural, bukan verifikasi independen laporan keuangan.",
        "Snapshot berstatus REVIEW_REQUIRED sampai sumber, periode, satuan, dan asumsi diverifikasi.",
    ]
    return ValuationSnapshot(
        snapshot_id=snapshot_id,
        owner_id=owner_id,
        entity_id=entity_id,
        market="PRIVATE",
        model_name="PE/VC FCFF DCF",
        model_version=model_version,
        as_of=as_of,
        currency=str(currency or "").strip().upper(),
        enterprise_value=result["enterprise_value"],
        equity_value=result["equity_value"],
        status="REVIEW_REQUIRED",
        assumptions_hash=canonical_fingerprint(assumptions),
        input_fingerprint=canonical_fingerprint(input_payload),
        warnings=tuple(warnings),
    )
