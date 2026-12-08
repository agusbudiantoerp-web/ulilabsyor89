"""Explicit analyst-review bridge from PDF extraction to Equity Research.

The bridge never overwrites provider data or promotes extracted values to VERIFIED.
Only fields explicitly selected by an analyst are carried into a review packet.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any


PACKET_SCHEMA_VERSION = 2


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def build_equity_review_packet(result: dict[str, Any], analysis: dict[str, Any], approved_fields: list[str] | tuple[str, ...]) -> dict[str, Any]:
    """Build a provenance-preserving, analyst-approved review packet."""
    if not isinstance(result, dict) or not isinstance(analysis, dict):
        raise ValueError("Hasil PDF dan analisis harus berupa objek yang valid.")
    document_hash = str(result.get("document_sha256") or "").strip().lower()
    if len(document_hash) != 64 or any(ch not in "0123456789abcdef" for ch in document_hash):
        raise ValueError("SHA-256 dokumen tidak valid; packet tidak dapat dibuat.")
    metrics = result.get("metrics")
    if not isinstance(metrics, dict):
        raise ValueError("Tidak ada data ekstraksi PDF yang dapat ditinjau.")
    selected = {str(field) for field in approved_fields}
    unknown = selected.difference(metrics)
    if unknown:
        raise ValueError("Field yang dipilih tidak ditemukan dalam hasil PDF: " + ", ".join(sorted(unknown)))
    approved = {}
    for field in sorted(selected):
        item = metrics.get(field)
        if not isinstance(item, dict):
            raise ValueError(f"Bukti ekstraksi untuk {field} tidak valid.")
        value = _finite_number(item.get("value"))
        page = item.get("page")
        if value is None:
            raise ValueError(f"Nilai kandidat {field} bukan angka finite.")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            raise ValueError(f"Nomor halaman sumber {field} tidak valid.")
        source_line = str(item.get("source_line") or "").strip()
        if not source_line:
            raise ValueError(f"baris sumber {field} kosong; bukti tidak cukup.")
        reported_value = _finite_number(item.get("reported_value", value))
        normalized_value = _finite_number(item.get("normalized_value"))
        if reported_value is None:
            raise ValueError(f"Nilai reported {field} bukan angka finite.")
        approved[field] = {
            "value": value,
            "reported_value": reported_value,
            "normalized_value": normalized_value,
            "normalization_status": str(item.get("normalization_status") or "NOT PROVIDED — reported value only"),
            "page": page,
            "source_line": source_line[:500],
            "confidence": str(item.get("confidence") or "REVIEW"),
            "extraction_method": str(item.get("extraction_method") or "Unknown"),
            "analyst_selected": True,
        }
    return {
        "schema_version": PACKET_SCHEMA_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "ticker": str(result.get("ticker") or "").strip().upper(),
        "company": str(result.get("company") or "").strip(),
        "market": str(result.get("market") or "").strip().upper(),
        "reporting_period": str(result.get("reporting_period") or "").strip(),
        "currency": str(result.get("currency") or "").strip(),
        "unit": str(result.get("unit") or "").strip(),
        "consolidated": bool(result.get("consolidated", False)),
        "document_sha256": document_hash,
        "page_count": result.get("page_count"),
        "review_status": "ANALYST-APPROVED FOR REVIEW" if approved else "NO FIELDS APPROVED",
        "verification_status": "REVIEW REQUIRED",
        "approved_fields": approved,
        "ratios_snapshot": dict(analysis.get("ratios") or {}),
        "accounting_checks_snapshot": list(analysis.get("accounting_checks") or []),
        "limitations": [
            "Analyst selection records review intent; it does not independently verify the source or accounting definition.",
            "Reported values retain the PDF number. A normalized value is included only when an explicit recognized scale was supplied during extraction.",
            "No currency conversion is performed. Do not automatically overwrite Yahoo Finance or other provider data with this packet.",
            "Confirm consolidation scope, parent attribution, reporting column, restatements and units against the original PDF page.",
        ],
    }


def equity_review_packet_rows(packet: dict[str, Any]) -> list[dict[str, Any]]:
    """Return display rows while retaining source-page and normalization evidence."""
    rows = []
    for field, item in (packet.get("approved_fields") or {}).items():
        rows.append({
            "Financial field": field,
            "PDF value": item.get("value"),
            "Reported value": item.get("reported_value", item.get("value")),
            "Normalized value": item.get("normalized_value"),
            "Normalization": item.get("normalization_status"),
            "Page": item.get("page"),
            "Source line": item.get("source_line"),
            "Confidence": item.get("confidence"),
            "Method": item.get("extraction_method"),
        })
    return rows
