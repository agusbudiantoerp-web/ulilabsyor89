"""Append-only, owner-scoped workflow for reconciliation exceptions.

Case updates are written to the existing hash-chained security audit store.
This module never writes to or changes portfolio/broker/bank transaction ledgers.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timezone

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
    "source", "evidence_layer", "ticker", "reference",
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


def _verified_oidc_principal(value: str) -> bool:
    """Recognize the issuer|subject form emitted by the verified OIDC resolver."""
    principal = str(value or "").strip()
    if "|" not in principal:
        return False
    issuer, subject = principal.split("|", 1)
    return issuer.startswith("https://") and bool(subject.strip()) and "|" not in subject


def record_reconciliation_case_update(
    owner_id: str,
    actor_role: str,
    case: dict,
    case_status: str,
    *,
    assignee: str = "",
    note: str,
    evidence_refs=(),
    reviewer_principal_id: str | None = None,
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
    reviewer = _text(reviewer_principal_id, "Reviewer principal", max_length=1024)
    reviewer_verified = bool(
        reviewer and reviewer == owner and _verified_oidc_principal(reviewer)
    )
    details = {
        "case_id": case_id,
        "reviewer_identity_verified": reviewer_verified,
        "reviewer_principal_fingerprint": (
            hashlib.sha256(reviewer.encode("utf-8")).hexdigest()[:16]
            if reviewer_verified else ""
        ),
        "reviewer_identity_source": "VERIFIED_STREAMLIT_OIDC_ISS_SUB" if reviewer_verified else "NOT_CAPTURED",
        "reviewer_role": str(actor_role or "").strip().lower(),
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
            "actor_role": str(event.get("actor_role") or ""),
            "reviewer_identity_verified": bool(
                details.get("reviewer_identity_verified") is True
                and _verified_oidc_principal(owner)
                and details.get("reviewer_principal_fingerprint") == hashlib.sha256(owner.encode("utf-8")).hexdigest()[:16]
            ),
            "reviewer_principal_fingerprint": details.get("reviewer_principal_fingerprint") or "",
            "reviewer_identity_source": details.get("reviewer_identity_source", "NOT_CAPTURED"),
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



_EVIDENCE_PACK_CASE_FIELDS = (
    "case_id", "source", "evidence_layer", "status", "priority", "ticker",
    "reference", "settlement_reference", "date", "settlement_date",
    "currency", "source_evidence", "event_id", "fingerprint",
    "account_scope_fingerprint", "case_status", "assignee", "note",
)
_EVIDENCE_PACK_EVENT_FIELDS = (
    "audit_event_id", "occurred_at", "case_status", "assignee",
    "note", "evidence_refs", "source", "evidence_layer", "source_status",
    "priority", "ticker", "account_scope_fingerprint", "currency",
)


def _pack_safe(value):
    """Convert pandas/numpy values to stable JSON primitives."""
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(key): _pack_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_pack_safe(item) for item in value]
    if hasattr(value, "item") and callable(value.item):
        try:
            value = value.item()
        except (TypeError, ValueError):
            pass
    if pd.isna(value):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def build_reconciliation_evidence_pack(
    case: dict,
    history,
    *,
    owner_id: str,
    generated_at: str | None = None,
) -> dict:
    """Build a read-only, owner-scoped case evidence pack with a SHA-256 checksum."""
    owner = _text(owner_id, "Owner", required=True, max_length=512)
    if not isinstance(case, dict):
        raise ValueError("Data case tidak valid.")
    case_id = _text(case.get("case_id"), "Case ID", required=True, max_length=64)
    if isinstance(history, pd.DataFrame):
        history_rows = history.to_dict("records")
    elif history is None:
        history_rows = []
    elif isinstance(history, (list, tuple)):
        history_rows = list(history)
    else:
        raise ValueError("Riwayat case harus berupa DataFrame atau daftar event.")

    chronology = []
    for event in history_rows:
        if not isinstance(event, dict):
            continue
        if str(event.get("case_id") or "") != case_id:
            continue
        if str(event.get("actor_id") or "") != owner:
            continue
        event_payload = {
            field: _pack_safe(event.get(field))
            for field in _EVIDENCE_PACK_EVENT_FIELDS
            if field in event
        }
        event_payload["actor_scope_fingerprint"] = hashlib.sha256(
            owner.encode("utf-8")
        ).hexdigest()[:16]
        chronology.append(event_payload)
    chronology.sort(key=lambda row: (
        str(row.get("occurred_at") or ""),
        int(row.get("audit_event_id") or 0),
    ))
    case_snapshot = {
        field: _pack_safe(case.get(field))
        for field in _EVIDENCE_PACK_CASE_FIELDS
        if field in case
    }
    if not case_snapshot.get("account_scope_fingerprint") and case.get("account_id"):
        case_snapshot["account_scope_fingerprint"] = hashlib.sha256(
            _text(case.get("account_id"), "Account ID", max_length=160).encode("utf-8")
        ).hexdigest()[:16]
    references = []
    raw_case_refs = case.get("evidence_refs") or []
    if isinstance(raw_case_refs, str):
        raw_case_refs = [raw_case_refs]
    for reference in list(raw_case_refs):
        normalized = _text(reference, "Referensi bukti", required=True, max_length=500)
        if normalized not in references:
            references.append(normalized)
    for event in chronology:
        event_refs = event.get("evidence_refs") or []
        if isinstance(event_refs, str):
            event_refs = [event_refs]
        for reference in event_refs:
            normalized = _text(reference, "Referensi bukti", required=True, max_length=500)
            if normalized not in references:
                references.append(normalized)
    latest_status = (
        chronology[-1].get("case_status")
        if chronology else case_snapshot.get("case_status", "NOT YET ASSIGNED")
    )
    timestamp = generated_at or datetime.now(timezone.utc).isoformat()
    payload = {
        "schema": "portfolio-reconciliation-evidence-pack/v1",
        "generated_at_utc": _text(timestamp, "Generated at", required=True, max_length=80),
        "owner_scope": hashlib.sha256(owner.encode("utf-8")).hexdigest()[:16],
        "case": case_snapshot,
        "decision_summary": {
            "latest_status": latest_status,
            "review_event_count": len(chronology),
            "evidence_reference_count": len(references),
            "assignee": chronology[-1].get("assignee") if chronology else case_snapshot.get("assignee"),
        },
        "evidence_references": references,
        "chronology": chronology,
        "limitations": [
            "Paket ini merupakan ekspor catatan review; bukan konfirmasi penyelesaian dari broker, bank, kustodian, atau regulator.",
            "Referensi bukti dicatat sebagaimana dimasukkan reviewer dan tidak otomatis diunggah atau diverifikasi.",
            "SHA-256 adalah checksum integritas file, bukan tanda tangan digital atau bukti identitas penerbit.",
            "Nominal transaksi dan nomor rekening mentah tidak disertakan; mata uang dan fingerprint scope hanya konteks identitas.",
            "Paket hanya mencakup riwayat audit yang tersedia pada hasil pembacaan pemilik saat ekspor.",
        ],
    }
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    payload["integrity"] = {
        "algorithm": "SHA-256",
        "digest": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "scope": "canonical JSON payload excluding integrity field",
    }
    return payload


def verify_reconciliation_evidence_pack(pack: dict) -> bool:
    """Verify pack checksum; this does not authenticate the issuer or evidence files."""
    if not isinstance(pack, dict) or not isinstance(pack.get("integrity"), dict):
        return False
    integrity = pack.get("integrity") or {}
    if integrity.get("algorithm") != "SHA-256":
        return False
    digest = integrity.get("digest")
    if not isinstance(digest, str) or len(digest) != 64:
        return False
    payload = {key: value for key, value in pack.items() if key != "integrity"}
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest() == digest


def verify_reconciliation_evidence_pack_attestation(
    pack: dict,
    *,
    owner_id: str,
    actor_role: str,
    case_id: str,
    audit_events=None,
) -> dict:
    """Check whether this exact pack checksum has an owner-scoped export audit event.

    This verifies a matching audit-store record only; it does not authenticate
    the source documents or prove that the exported bytes reached a recipient.
    """
    owner = _text(owner_id, "Owner", required=True, max_length=512)
    case_key = _text(case_id, "Case ID", required=True, max_length=64)
    if not verify_reconciliation_evidence_pack(pack):
        return {
            "status": "PACK CHECKSUM INVALID",
            "attested": False,
            "matching_event_count": 0,
            "latest_audit_event_id": None,
        }
    if audit_events is None:
        audit_events = list_audit_events(
            limit=1000, actor_id=owner, actor_role=actor_role,
        )
    if not isinstance(audit_events, (list, tuple, pd.DataFrame)):
        raise ValueError("Audit events harus berupa daftar atau DataFrame.")
    rows = audit_events.to_dict("records") if isinstance(audit_events, pd.DataFrame) else list(audit_events)
    expected_digest = pack["integrity"]["digest"]
    matches = []
    for event in rows:
        if not isinstance(event, dict):
            continue
        if str(event.get("actor_id") or "") != owner:
            continue
        if event.get("action") != "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT":
            continue
        if event.get("resource_type") != "portfolio_reconciliation_evidence_pack":
            continue
        if str(event.get("resource_id") or "") != case_key:
            continue
        try:
            details = json.loads(event.get("details_json") or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(details, dict):
            continue
        if (
            details.get("checksum_algorithm") == "SHA-256"
            and details.get("checksum") == expected_digest
            and details.get("format") == "json"
        ):
            matches.append(event)
    latest = max(matches, key=lambda row: int(row.get("id") or 0)) if matches else None
    return {
        "status": "EXPORT CHECKSUM ATTESTED IN AUDIT LOG" if latest else "NO MATCHING EXPORT AUDIT EVENT",
        "attested": bool(latest),
        "matching_event_count": len(matches),
        "latest_audit_event_id": int(latest.get("id")) if latest and latest.get("id") is not None else None,
    }
