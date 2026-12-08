"""Append-only, owner-scoped workflow for reconciliation exceptions.

Case updates are written to the existing hash-chained security audit store.
This module never writes to or changes portfolio/broker/bank transaction ledgers.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

import pandas as pd

from security_controls import list_audit_events, record_audit_event


CASE_STATUSES = (
    "OPEN",
    "IN_REVIEW",
    "WAITING_FOR_EVIDENCE",
    "RESOLVED",
    "ACCEPTED_RISK",
)
_CASE_RESOURCE = "portfolio_reconciliation_case"
_CASE_ACTION = "PORTFOLIO_RECONCILIATION_CASE_UPDATE"
_IDENTITY_FIELDS = (
    "source", "evidence_layer", "status", "ticker", "reference",
    "settlement_reference", "bank_reference", "account_id",
    "bank_account_id", "broker_account_id", "currency", "bank_currency",
    "broker_currency", "settlement_date", "date", "bank_date", "pay_date",
    "ledger_as_of_date", "broker_as_of_date", "event_id", "fingerprint",
    "source_evidence",
)


def _text(value, label, *, required=False, max_length=1000):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        result = ""
    else:
        result = str(value).strip()
    if required and not result:
        raise ValueError(f"{label} wajib diisi.")
    if len(result) > max_length:
        raise ValueError(f"{label} melebihi batas {max_length} karakter.")
    return result


def build_reconciliation_case_catalog(register: pd.DataFrame) -> pd.DataFrame:
    """Create reproducible case IDs from source identity/evidence, not row amounts."""
    columns = [
        "case_id", "source", "evidence_layer", "status", "priority",
        "ticker", "reference", "settlement_reference", "date",
        "settlement_date", "account_id", "currency", "source_evidence",
        "event_id", "fingerprint",
    ]
    if register is None or not isinstance(register, pd.DataFrame) or register.empty:
        return pd.DataFrame(columns=columns)
    result = []
    occurrences = Counter()
    for row in register.to_dict("records"):
        if str(row.get("priority", "")).upper() == "MATCHED":
            continue
        identity = {
            field: (None if pd.isna(row.get(field)) else str(row.get(field)).strip())
            for field in _IDENTITY_FIELDS
            if field in row and not pd.isna(row.get(field))
        }
        canonical = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        occurrence = occurrences[canonical]
        occurrences[canonical] += 1
        digest = hashlib.sha256(f"{canonical}|{occurrence}".encode("utf-8")).hexdigest()
        item = {"case_id": digest[:24]}
        for field in columns:
            if field == "case_id":
                continue
            value = row.get(field)
            item[field] = None if value is None or pd.isna(value) else value
        result.append(item)
    return pd.DataFrame(result, columns=columns)


def record_reconciliation_case_update(
    owner_id: str,
    actor_role: str,
    case: dict,
    case_status: str,
    *,
    assignee: str = "",
    note: str,
    evidence_refs=(),
) -> int:
    """Append a case state transition to the existing immutable audit chain."""
    owner = _text(owner_id, "Owner", required=True, max_length=512)
    if not isinstance(case, dict):
        raise ValueError("Data case tidak valid.")
    case_id = _text(case.get("case_id"), "Case ID", required=True, max_length=64)
    next_status = _text(case_status, "Status", required=True, max_length=40).upper()
    if next_status not in CASE_STATUSES:
        raise ValueError("Status tindak lanjut tidak dikenal.")
    assigned = _text(assignee, "Penanggung jawab", max_length=160)
    comment = _text(note, "Catatan review", required=True, max_length=2000)
    refs = []
    if evidence_refs is None:
        evidence_refs = ()
    for value in evidence_refs:
        reference = _text(value, "Referensi bukti", required=True, max_length=500)
        if reference not in refs:
            refs.append(reference)
    if len(refs) > 20:
        raise ValueError("Maksimal 20 referensi bukti per pembaruan.")
    if next_status == "RESOLVED" and not refs:
        raise ValueError("Status RESOLVED memerlukan minimal satu referensi bukti.")
    if next_status == "ACCEPTED_RISK" and str(actor_role).lower() not in {
        "portfolio_manager", "admin",
    }:
        raise PermissionError("Hanya portfolio_manager atau admin yang dapat menerima risiko.")
    details = {
        "case_id": case_id,
        "case_status": next_status,
        "assignee": assigned,
        "note": comment,
        "evidence_refs": refs,
        "source": _text(case.get("source"), "Source", max_length=80),
        "evidence_layer": _text(case.get("evidence_layer"), "Evidence layer", max_length=80),
        "source_status": _text(case.get("status"), "Source status", max_length=160),
        "priority": _text(case.get("priority"), "Priority", max_length=32),
        "ticker": _text(case.get("ticker"), "Ticker", max_length=40),
        "account_scope_fingerprint": (
            hashlib.sha256(
                _text(case.get("account_id"), "Account ID", max_length=160).encode("utf-8")
            ).hexdigest()[:16]
            if _text(case.get("account_id"), "Account ID", max_length=160) else ""
        ),
        "currency": _text(case.get("currency"), "Currency", max_length=16),
    }
    return record_audit_event(
        owner, actor_role, _CASE_ACTION, _CASE_RESOURCE, case_id, details=details,
    )


def list_reconciliation_casework(
    owner_id: str,
    actor_role: str,
    *,
    limit: int = 1000,
) -> dict:
    """Read only the authenticated owner's case events from the shared audit store."""
    owner = _text(owner_id, "Owner", required=True, max_length=512)
    events = list_audit_events(
        limit=limit, actor_id=owner, actor_role=actor_role,
    )
    history = []
    for event in events:
        if str(event.get("actor_id") or "") != owner:
            continue
        if event.get("resource_type") != _CASE_RESOURCE or event.get("action") != _CASE_ACTION:
            continue
        try:
            details = json.loads(event.get("details_json") or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(details, dict) or not details.get("case_id"):
            continue
        history.append({
            "audit_event_id": int(event.get("id") or 0),
            "occurred_at": str(event.get("occurred_at") or ""),
            "actor_id": owner,
            **details,
        })
    history.sort(key=lambda row: (row["audit_event_id"], row["occurred_at"]))
    latest = {}
    for event in history:
        latest[event["case_id"]] = event
    current = pd.DataFrame(list(latest.values()))
    history_frame = pd.DataFrame(history)
    return {
        "cases": current,
        "history": history_frame,
        "case_count": int(len(current)),
        "history_event_count": int(len(history)),
        "append_only": True,
        "owner_scoped": True,
        "limitations": [
            "Riwayat case menggunakan hash-chained audit store yang sama; tidak membuat tabel atau ledger transaksi baru.",
            "Status tindak lanjut adalah catatan reviewer, bukan bukti bahwa broker/bank telah menyelesaikan transaksi.",
            "Resolusi memerlukan referensi bukti yang diisi reviewer; file tidak otomatis diunggah atau diverifikasi.",
            "Case ID deterministik dari identitas bukti; perubahan sumber atau evidence key dapat menghasilkan case baru.",
            "Riwayat ditampilkan dari maksimum 1.000 audit event terbaru yang dapat dibaca oleh identitas aktif.",
        ],
    }
