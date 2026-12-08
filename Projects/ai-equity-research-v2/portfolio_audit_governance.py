"""Portfolio reconciliation audit governance metrics (read-only).

The module measures workflow coverage, evidence references and case ageing.
It deliberately avoids an overall score, monetary arithmetic or ledger mutation.
"""
from __future__ import annotations

from datetime import date
import hashlib
import json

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


def build_governance_action_plan(governance_result: dict) -> dict:
    """Create a deterministic, read-only next-action queue from governance findings.

    Actions are workflow guidance only. The function never assigns reviewers,
    changes case status, changes evidence, or writes to any store.
    """
    if not isinstance(governance_result, dict):
        raise ValueError("Hasil governance harus berupa dictionary.")
    detail = governance_result.get("case_detail")
    if not isinstance(detail, pd.DataFrame):
        raise ValueError("Case detail governance harus berupa DataFrame.")

    columns = [
        "case_id", "priority", "case_status", "assignee",
        "age_since_first_review_days", "ageing_status",
        "evidence_reference_count", "action_urgency", "recommended_action",
        "action_reason", "due_date",
    ]
    if detail.empty:
        return {
            "status": "NO ACTIONS REQUIRED",
            "action_count": 0,
            "urgent_count": 0,
            "action_queue": pd.DataFrame(columns=columns),
            "read_only": True,
            "limitations": [
                "Action plan hanya rekomendasi alur kerja; tidak mengubah case atau audit store.",
            ],
        }

    rows = []
    for case in detail.to_dict("records"):
        status = str(case.get("case_status") or "NOT YET ASSIGNED").upper()
        priority = str(case.get("priority") or "REVIEW").upper()
        ageing = str(case.get("ageing_status") or "")
        evidence_count = int(case.get("evidence_reference_count") or 0)
        age = case.get("age_since_first_review_days")
        first_review = case.get("first_review_at")
        due_date = None
        if first_review:
            try:
                due_date = (_as_date(first_review, "First review date") +
                            pd.Timedelta(days=int(governance_result.get("review_sla_days", 5)))).isoformat()
            except (ValueError, TypeError, OverflowError):
                due_date = None

        if status == "RESOLVED" and evidence_count == 0:
            urgency, action, reason = (
                "URGENT", "REQUEST CLOSURE EVIDENCE",
                "Case berstatus RESOLVED tetapi belum memiliki referensi bukti.",
            )
        elif status == "ACCEPTED_RISK":
            urgency, action, reason = (
                "MONITOR", "SCHEDULE RISK ACCEPTANCE REVIEW",
                "Accepted risk dipertahankan terpisah dari resolved dan perlu ditinjau berkala.",
            )
        elif ageing == "INVALID_FUTURE_AUDIT_TIMESTAMP":
            urgency, action, reason = (
                "URGENT", "VERIFY AUDIT TIMESTAMP",
                "Timestamp audit berada setelah tanggal as-of; umur SLA tidak dapat dipercaya.",
            )
        elif ageing == "OVER SLA — REVIEW REQUIRED":
            urgency, action, reason = (
                "URGENT", "ESCALATE OVERDUE CASE",
                "Umur sejak review pertama melampaui target SLA internal.",
            )
        elif priority in {"BLOCKER", "CRITICAL"} and status in _OPEN_STATES | {"NOT YET ASSIGNED"}:
            urgency, action, reason = (
                "HIGH", "PRIORITIZE SENIOR REVIEW",
                "Prioritas sumber adalah blocker/critical dan kasus belum ditutup.",
            )
        elif status == "WAITING_FOR_EVIDENCE":
            urgency, action, reason = (
                "HIGH", "FOLLOW UP MISSING EVIDENCE",
                "Kasus menunggu bukti; minta referensi dokumen kepada pemilik sumber.",
            )
        elif status == "NOT YET ASSIGNED":
            urgency, action, reason = (
                "HIGH" if priority in {"WARNING", "REVIEW"} else "NORMAL",
                "ASSIGN CASE OWNER",
                "Belum ada workflow case; tetapkan penanggung jawab melalui proses resmi.",
            )
        elif status == "OPEN":
            urgency, action, reason = (
                "NORMAL", "START REVIEW",
                "Kasus terbuka dan belum masuk tahap pemeriksaan.",
            )
        elif status == "IN_REVIEW":
            urgency, action, reason = (
                "NORMAL", "CONTINUE EVIDENCE REVIEW",
                "Lanjutkan pemeriksaan dan catat hasil pada audit history.",
            )
        elif status == "RESOLVED":
            urgency, action, reason = (
                "MONITOR", "RETAIN RESOLUTION EVIDENCE",
                "Resolusi memiliki referensi bukti; pastikan dokumen sumber tetap tersedia.",
            )
        else:
            urgency, action, reason = (
                "NORMAL", "MANUAL GOVERNANCE REVIEW",
                "Status memerlukan pemeriksaan manual sebelum tindakan berikutnya.",
            )

        rows.append({
            "case_id": case.get("case_id"),
            "priority": priority,
            "case_status": status,
            "assignee": case.get("assignee"),
            "age_since_first_review_days": age,
            "ageing_status": ageing,
            "evidence_reference_count": evidence_count,
            "action_urgency": urgency,
            "recommended_action": action,
            "action_reason": reason,
            "due_date": due_date,
        })

    rank = {"URGENT": 0, "HIGH": 1, "NORMAL": 2, "MONITOR": 3}
    queue = pd.DataFrame(rows, columns=columns)
    queue["_rank"] = queue["action_urgency"].map(rank).fillna(4)
    queue = queue.sort_values(
        ["_rank", "priority", "case_id"], kind="stable"
    ).drop(columns="_rank").reset_index(drop=True)
    urgent = int(queue["action_urgency"].isin(["URGENT", "HIGH"]).sum())
    return {
        "status": "ACTION REQUIRED" if urgent else "ROUTINE GOVERNANCE FOLLOW-UP",
        "action_count": int(len(queue)),
        "urgent_count": urgent,
        "action_queue": queue,
        "read_only": True,
        "limitations": [
            "Urutan tindakan adalah aturan operasional transparan, bukan skor risiko atau nasihat investasi.",
            "Due date dihitung dari timestamp review pertama + SLA internal; bukan tenggat kontraktual atau regulasi.",
            "Action plan tidak menetapkan assignee, tidak mengubah status, dan tidak menulis audit event.",
            "Accepted risk tetap merupakan keputusan governance, bukan penyelesaian exception.",
        ],
    }


def build_audit_review_dashboard(
    governance_result: dict,
    action_plan: dict,
    casework_state: dict | None = None,
    *,
    owner_id: str,
    evidence_pack_export_events=None,
    chain_verification=None,
) -> dict:
    """Assemble read-only audit-review indicators from owner-scoped evidence.

    Export audit events are counted as recorded actions, not proof of delivery
    or continuing availability of the exported file. Chain status is shown
    only when an explicit verification result is supplied.
    """
    owner = str(owner_id or "").strip()
    if not owner:
        raise ValueError("Owner audit review wajib diisi.")
    if not isinstance(governance_result, dict) or not isinstance(action_plan, dict):
        raise ValueError("Governance result dan action plan harus berupa dictionary.")
    case_detail = governance_result.get("case_detail")
    action_queue = action_plan.get("action_queue")
    if not isinstance(case_detail, pd.DataFrame) or not isinstance(action_queue, pd.DataFrame):
        raise ValueError("Case detail dan action queue harus berupa DataFrame.")
    state = casework_state if isinstance(casework_state, dict) else {}
    latest_cases = _records(state.get("cases"), "Casework cases")
    statuses = {key: 0 for key in (
        "OPEN", "IN_REVIEW", "WAITING_FOR_EVIDENCE", "RESOLVED",
        "ACCEPTED_RISK", "NOT YET ASSIGNED",
    )}
    assigned = 0
    catalog_ids = {
        str(value).strip()
        for value in case_detail.get("case_id", pd.Series(dtype=str)).tolist()
        if str(value or "").strip()
    }
    latest_cases = [
        row for row in latest_cases
        if str(row.get("case_id") or "").strip() in catalog_ids
    ]
    for row in latest_cases:
        status = str(row.get("case_status") or "NOT YET ASSIGNED").strip().upper()
        if status not in statuses:
            status = "NOT YET ASSIGNED"
        statuses[status] += 1
        if str(row.get("assignee") or "").strip():
            assigned += 1
    # Catalog entries without a casework record remain visible as unassigned.
    catalog_count = int(governance_result.get("exception_count") or 0)
    recorded_count = len(latest_cases)
    statuses["NOT YET ASSIGNED"] += max(0, catalog_count - recorded_count)

    export_rows = _records(evidence_pack_export_events, "Evidence Pack export events")
    valid_exports = []
    for event in export_rows:
        if str(event.get("actor_id") or "") != owner:
            continue
        if event.get("action") != "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT":
            continue
        if event.get("resource_type") != "portfolio_reconciliation_evidence_pack":
            continue
        details = {}
        try:
            details = json.loads(event.get("details_json") or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(details, dict) or details.get("format") != "json":
            continue
        valid_exports.append(event)
    latest_export = max(
        valid_exports,
        key=lambda item: (str(item.get("occurred_at") or ""), int(item.get("id") or 0)),
        default=None,
    )
    chain = summarize_audit_chain_verification(chain_verification)
    overdue_count = int(governance_result.get("overdue_count") or 0)
    unresolved_count = int(governance_result.get("unresolved_count") or 0)
    missing_evidence = int(governance_result.get("resolved_without_evidence_count") or 0)
    if chain["valid"] is False:
        status = "AUDIT CHAIN INTEGRITY FAILURE"
    elif overdue_count or missing_evidence:
        status = "REVIEW ACTION REQUIRED"
    elif chain["valid"] is None:
        status = "AUDIT CHAIN NOT VERIFIED"
    elif unresolved_count:
        status = "OPEN CASES REQUIRE MONITORING"
    else:
        status = "AUDIT REVIEW AVAILABLE"
    return {
        "status": status,
        "owner_scoped": True,
        "case_status_counts": statuses,
        "case_count": catalog_count,
        "assigned_case_count": min(assigned, catalog_count),
        "unassigned_case_count": max(0, catalog_count - min(assigned, catalog_count)),
        "overdue_case_count": overdue_count,
        "unresolved_case_count": unresolved_count,
        "resolved_without_evidence_count": missing_evidence,
        "action_count": int(len(action_queue)),
        "urgent_action_count": int(action_plan.get("urgent_count") or 0),
        "evidence_pack_export_event_count": len(valid_exports),
        "evidence_pack_export_case_count": len({
            str(item.get("resource_id") or "").strip()
            for item in valid_exports if str(item.get("resource_id") or "").strip()
        }),
        "latest_evidence_pack_export_at": (
            latest_export.get("occurred_at") if latest_export else None
        ),
        "audit_chain": chain,
        "read_only": True,
        "limitations": [
            "Dashboard hanya merangkum event audit dan workflow yang tersedia dalam scope owner saat ini.",
            "Export event membuktikan pencatatan tindakan export, bukan penerimaan file atau keaslian dokumen sumber.",
            "Hash chain berstatus NOT CHECKED sampai administrator menjalankan verifikasi eksplisit.",
            "Status dan action queue tidak mengubah case, transaksi, saldo, atau audit store.",
        ],
    }


def build_case_review_effectiveness(casework_state: dict | None, *, owner_id: str) -> dict:
    """Summarize case workflow throughput without attributing performance to people.

    Current casework events store the owner principal as actor_id; assignee is a
    free-text responsibility field. Neither is reliable reviewer identity.
    """
    owner = str(owner_id or "").strip()
    if not owner:
        raise ValueError("Owner review effectiveness wajib diisi.")
    state = casework_state if isinstance(casework_state, dict) else {}
    history = state.get("history")
    if isinstance(history, pd.DataFrame):
        rows = history.to_dict("records")
    elif history is None:
        rows = []
    elif isinstance(history, (list, tuple)):
        rows = [row for row in history if isinstance(row, dict)]
    else:
        raise ValueError("Casework history harus berupa DataFrame atau daftar event.")
    accepted = []
    for row in rows:
        if str(row.get("actor_id") or "") != owner:
            continue
        case_id = str(row.get("case_id") or "").strip()
        if not case_id:
            continue
        timestamp = pd.to_datetime(row.get("occurred_at"), errors="coerce", utc=True)
        if pd.isna(timestamp):
            continue
        refs = row.get("evidence_refs")
        if not isinstance(refs, (list, tuple, set)):
            refs = []
        accepted.append({
            "case_id": case_id,
            "occurred_at": timestamp,
            "case_status": str(row.get("case_status") or "").strip().upper(),
            "evidence_reference_count": len([item for item in refs if str(item).strip()]),
        })
    accepted.sort(key=lambda row: row["occurred_at"])
    by_case = {}
    for row in accepted:
        by_case.setdefault(row["case_id"], []).append(row)
    durations = []
    resolved_cases = 0
    evidence_transitions = 0
    for events in by_case.values():
        evidence_transitions += sum(
            item["evidence_reference_count"] > 0 for item in events
        )
        first = events[0]["occurred_at"]
        resolved = next(
            (item["occurred_at"] for item in events if item["case_status"] == "RESOLVED"),
            None,
        )
        if resolved is not None:
            resolved_cases += 1
            elapsed = (resolved - first).total_seconds() / 86400
            if elapsed >= 0:
                durations.append(elapsed)
    median_days = float(pd.Series(durations).median()) if durations else None
    return {
        "status": "WORKFLOW METRICS AVAILABLE" if accepted else "NO CASE HISTORY",
        "recorded_transition_count": len(accepted),
        "cases_touched": len(by_case),
        "resolved_case_count": resolved_cases,
        "evidence_bearing_transition_count": int(evidence_transitions),
        "median_days_to_recorded_resolution": median_days,
        "resolution_cycle_sample_count": len(durations),
        "reviewer_performance_available": False,
        "reviewer_identity_status": "NOT CAPTURED IN CASEWORK AUDIT EVENTS",
        "limitations": [
            "Metrik mengukur jejak workflow yang tercatat, bukan produktivitas atau kualitas reviewer.",
            "Actor ID saat ini adalah owner principal; assignee berupa teks bebas dan bukan identitas terautentikasi.",
            "Durasi dihitung dari event case pertama sampai event RESOLVED pertama; bukan waktu penyelesaian operasional eksternal.",
            "Case tanpa timestamp valid dikecualikan; tidak dilakukan imputasi tanggal.",
        ],
    }



def build_reviewer_accountability(casework_state: dict | None, *, owner_id: str) -> dict:
    """Summarize only reviewer identities explicitly bound to verified OIDC principals."""
    owner = str(owner_id or "").strip()
    if not owner:
        raise ValueError("Owner reviewer accountability wajib diisi.")
    state = casework_state if isinstance(casework_state, dict) else {}
    history = state.get("history")
    if isinstance(history, pd.DataFrame):
        rows = history.to_dict("records")
    elif history is None:
        rows = []
    elif isinstance(history, (list, tuple)):
        rows = [row for row in history if isinstance(row, dict)]
    else:
        raise ValueError("Casework history harus berupa DataFrame atau daftar event.")

    verified = []
    unverified = 0
    for row in rows:
        principal = str(row.get("actor_id") or "").strip()
        if principal != owner:
            continue
        if "|" not in principal:
            unverified += 1
            continue
        issuer, subject = principal.split("|", 1)
        expected_fingerprint = hashlib.sha256(principal.encode("utf-8")).hexdigest()[:16]
        is_verified = (
            issuer.startswith("https://")
            and bool(subject.strip())
            and row.get("reviewer_identity_verified") is True
            and row.get("reviewer_principal_fingerprint") == expected_fingerprint
            and row.get("reviewer_identity_source") == "VERIFIED_STREAMLIT_OIDC_ISS_SUB"
        )
        if not is_verified:
            unverified += 1
            continue
        case_id = str(row.get("case_id") or "").strip()
        if not case_id:
            unverified += 1
            continue
        verified.append({
            "case_id": case_id,
            "principal_fingerprint": expected_fingerprint,
            "role": str(row.get("actor_role") or row.get("reviewer_role") or "UNKNOWN"),
            "case_status": str(row.get("case_status") or "").upper(),
            "occurred_at": str(row.get("occurred_at") or ""),
        })

    by_reviewer = {}
    for event in verified:
        item = by_reviewer.setdefault(event["principal_fingerprint"], {
            "reviewer_fingerprint": event["principal_fingerprint"],
            "role": event["role"],
            "recorded_transitions": 0,
            "cases_touched": set(),
            "recorded_resolutions": 0,
        })
        item["recorded_transitions"] += 1
        item["cases_touched"].add(event["case_id"])
        if event["case_status"] == "RESOLVED":
            item["recorded_resolutions"] += 1
    reviewer_rows = []
    for item in by_reviewer.values():
        reviewer_rows.append({
            "reviewer_fingerprint": item["reviewer_fingerprint"],
            "role": item["role"],
            "recorded_transitions": item["recorded_transitions"],
            "cases_touched": len(item["cases_touched"]),
            "recorded_resolutions": item["recorded_resolutions"],
        })
    reviewer_frame = pd.DataFrame(reviewer_rows, columns=[
        "reviewer_fingerprint", "role", "recorded_transitions",
        "cases_touched", "recorded_resolutions",
    ])
    return {
        "status": "VERIFIED REVIEWER EVENTS AVAILABLE" if verified else "NO VERIFIED REVIEWER EVENTS",
        "verified_transition_count": len(verified),
        "unverified_transition_count": unverified,
        "verified_reviewer_count": len(reviewer_frame),
        "reviewer_summary": reviewer_frame,
        "identity_source": "SERVER-VERIFIED STREAMLIT OIDC ISSUER|SUB",
        "read_only": True,
        "limitations": [
            "Fingerprint adalah pseudonim stabil dari issuer|sub; bukan nama atau alamat email.",
            "Assignee tetap merupakan teks tanggung jawab dan tidak diperlakukan sebagai reviewer terautentikasi.",
            "Audit store saat ini menggunakan principal aktif sebagai owner scope sekaligus actor_id; kolaborasi multi-reviewer lintas principal dalam satu owner belum didukung oleh model tenant saat ini.",
            "Event lama tanpa penanda reviewer OIDC eksplisit tetap dihitung sebagai unverified dan tidak dimasukkan ke metrik reviewer.",
            "Jumlah transisi dan resolusi bukan ukuran kualitas, produktivitas, atau penilaian kinerja personal.",
        ],
    }
