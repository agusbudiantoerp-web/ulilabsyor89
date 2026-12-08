"""Portfolio reconciliation audit governance metrics (read-only).

The module measures workflow coverage, evidence references and case ageing.
It deliberately avoids an overall score, monetary arithmetic or ledger mutation.
"""
from __future__ import annotations

from datetime import date

import pandas as pd


_WORKFLOW_STATES = {
    "OPEN", "IN_REVIEW", "WAITING_FOR_EVIDENCE", "RESOLVED", "ACCEPTED_RISK",
}
_OPEN_STATES = {"OPEN", "IN_REVIEW", "WAITING_FOR_EVIDENCE"}


def _as_date(value, label: str) -> date:
    if isinstance(value, bool):
        raise ValueError(f"{label} harus berupa tanggal valid.")
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"{label} harus berupa tanggal valid.")
    stamp = pd.Timestamp(parsed)
    if stamp.tzinfo is not None:
        raise ValueError(f"{label} harus berupa tanggal tanpa timezone.")
    return stamp.date()


def _records(value, label: str) -> list[dict]:
    if value is None:
        return []
    if isinstance(value, pd.DataFrame):
        return value.to_dict("records")
    if isinstance(value, (list, tuple)):
        return [row for row in value if isinstance(row, dict)]
    if isinstance(value, dict):
        return [value]
    raise ValueError(f"{label} harus berupa DataFrame, daftar, atau None.")


def _refs(value) -> list[str]:
    if value is None:
        return []
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, (list, tuple, set)):
        return []
    result = []
    for item in values:
        text = str(item or "").strip()
        if text and text not in result:
            result.append(text)
    return result


def assess_reconciliation_governance(
    exception_catalog,
    casework_state,
    *,
    as_of_date,
    review_sla_days: int = 5,
) -> dict:
    """Assess exception workflow coverage, ageing and evidence completeness.

    SLA age starts at the first recorded case review event. Source ingestion
    timestamps are not inferred; cases without an audit event have unknown age.
    """
    as_of = _as_date(as_of_date, "As-of date")
    if isinstance(review_sla_days, bool) or not isinstance(review_sla_days, int):
        raise ValueError("Review SLA harus berupa bilangan bulat.")
    if not 1 <= review_sla_days <= 90:
        raise ValueError("Review SLA harus antara 1 dan 90 hari.")

    catalog = _records(exception_catalog, "Exception catalog")
    state = casework_state if isinstance(casework_state, dict) else {}
    latest_rows = _records(state.get("cases"), "Case state")
    history_rows = _records(state.get("history"), "Case history")

    latest_by_id = {}
    for row in latest_rows:
        case_id = str(row.get("case_id") or "").strip()
        if case_id:
            latest_by_id[case_id] = row

    history_by_id = {}
    for row in history_rows:
        case_id = str(row.get("case_id") or "").strip()
        if case_id:
            history_by_id.setdefault(case_id, []).append(row)

    rows = []
    for case in catalog:
        case_id = str(case.get("case_id") or "").strip()
        latest = latest_by_id.get(case_id, {})
        status = str(latest.get("case_status") or "NOT YET ASSIGNED").strip().upper()
        if status not in _WORKFLOW_STATES:
            status = "NOT YET ASSIGNED"
        refs = _refs(latest.get("evidence_refs"))
        history = history_by_id.get(case_id, [])
        timestamps = []
        for event in history:
            raw = event.get("occurred_at")
            parsed = pd.to_datetime(raw, errors="coerce", utc=True)
            if not pd.isna(parsed):
                timestamps.append(parsed.date())
        first_review = min(timestamps) if timestamps else None
        age_days = (as_of - first_review).days if first_review else None
        future_event = age_days is not None and age_days < 0
        overdue = (
            age_days is not None and age_days > review_sla_days
            and status in _OPEN_STATES
        )
        resolved_without_evidence = status == "RESOLVED" and not refs
        if future_event:
            ageing_status = "INVALID_FUTURE_AUDIT_TIMESTAMP"
        elif age_days is None:
            ageing_status = "AGE UNKNOWN — NO REVIEW TIMESTAMP"
        elif overdue:
            ageing_status = "OVER SLA — REVIEW REQUIRED"
        else:
            ageing_status = "WITHIN REVIEW SLA"
        rows.append({
            "case_id": case_id,
            "source": case.get("source"),
            "evidence_layer": case.get("evidence_layer"),
            "priority": case.get("priority"),
            "source_status": case.get("status"),
            "ticker": case.get("ticker"),
            "currency": case.get("currency"),
            "case_status": status,
            "assignee": latest.get("assignee"),
            "review_event_count": len(history),
            "first_review_at": first_review.isoformat() if first_review else None,
            "age_since_first_review_days": age_days,
            "ageing_status": ageing_status,
            "evidence_reference_count": len(refs),
            "evidence_complete_for_resolution": status != "RESOLVED" or bool(refs),
            "resolved_without_evidence": bool(resolved_without_evidence),
            "overdue": bool(overdue),
        })

    detail = pd.DataFrame(rows, columns=[
        "case_id", "source", "evidence_layer", "priority", "source_status",
        "ticker", "currency", "case_status", "assignee", "review_event_count",
        "first_review_at", "age_since_first_review_days", "ageing_status",
        "evidence_reference_count", "evidence_complete_for_resolution",
        "resolved_without_evidence", "overdue",
    ])
    total = len(detail)
    covered = int(detail["case_status"].ne("NOT YET ASSIGNED").sum()) if total else 0
    unresolved = int(detail["case_status"].isin(_OPEN_STATES | {"NOT YET ASSIGNED"}).sum()) if total else 0
    resolved = int(detail["case_status"].eq("RESOLVED").sum()) if total else 0
    accepted = int(detail["case_status"].eq("ACCEPTED_RISK").sum()) if total else 0
    overdue_count = int(detail["overdue"].sum()) if total else 0
    unknown_age = int(detail["ageing_status"].eq("AGE UNKNOWN — NO REVIEW TIMESTAMP").sum()) if total else 0
    missing_resolution_evidence = int(detail["resolved_without_evidence"].sum()) if total else 0
    evidence_refs = int(detail["evidence_reference_count"].sum()) if total else 0
    coverage_pct = round(covered / total * 100, 2) if total else None

    if not total:
        status = "NO OPEN SOURCE EXCEPTIONS"
    elif missing_resolution_evidence or overdue_count:
        status = "GOVERNANCE ACTION REQUIRED"
    elif unresolved or unknown_age:
        status = "GOVERNANCE TRACKING INCOMPLETE"
    else:
        status = "GOVERNANCE TRACKING AVAILABLE"

    return {
        "status": status,
        "as_of_date": as_of.isoformat(),
        "review_sla_days": review_sla_days,
        "exception_count": total,
        "workflow_covered_count": covered,
        "workflow_coverage_pct": coverage_pct,
        "unresolved_count": unresolved,
        "resolved_count": resolved,
        "accepted_risk_count": accepted,
        "overdue_count": overdue_count,
        "unknown_age_count": unknown_age,
        "resolved_without_evidence_count": missing_resolution_evidence,
        "evidence_reference_count": evidence_refs,
        "case_detail": detail,
        "read_only": True,
        "overall_score": None,
        "limitations": [
            "Umur SLA dihitung sejak audit event review pertama, bukan sejak transaksi atau exception pertama kali muncul.",
            "Case tanpa timestamp audit memiliki umur UNKNOWN dan tidak dianggap memenuhi SLA.",
            "ACCEPTED_RISK adalah keputusan governance yang berbeda dari RESOLVED; keduanya tidak digabung.",
            "Referensi bukti adalah input reviewer dan tidak membuktikan keaslian atau kecukupan dokumen.",
            "Dashboard tidak membuat skor kesehatan portfolio, tidak menjumlahkan nominal, dan tidak mengubah ledger.",
        ],
    }


def summarize_audit_chain_verification(verification_result=None) -> dict:
    """Normalize an explicit audit-chain verification result without running it."""
    if verification_result is None:
        return {
            "status": "NOT CHECKED",
            "valid": None,
            "checked_events": 0,
            "failed_event_id": None,
        }
    if not isinstance(verification_result, dict):
        raise ValueError("Hasil verifikasi audit chain harus berupa dictionary.")
    valid = verification_result.get("valid")
    checked = verification_result.get("checked_events")
    failed = verification_result.get("failed_event_id")
    if not isinstance(valid, bool):
        raise ValueError("Hasil verifikasi audit chain tidak memiliki status valid.")
    if isinstance(checked, bool) or not isinstance(checked, int) or checked < 0:
        raise ValueError("Jumlah event terverifikasi tidak valid.")
    if valid and failed is not None:
        raise ValueError("Hasil valid tidak boleh memiliki failed_event_id.")
    if not valid and failed is None:
        raise ValueError("Hasil tidak valid harus menunjukkan failed_event_id.")
    return {
        "status": "CHAIN VALID FOR CHECKED SCOPE" if valid else "CHAIN INTEGRITY FAILURE",
        "valid": valid,
        "checked_events": checked,
        "failed_event_id": failed,
    }
