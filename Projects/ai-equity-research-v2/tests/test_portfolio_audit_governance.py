import pandas as pd
import pytest

from portfolio_audit_governance import (
    assess_reconciliation_governance,
    build_governance_action_plan,
    summarize_audit_chain_verification,
)


def test_governance_measures_coverage_and_keeps_risk_acceptance_separate():
    catalog = pd.DataFrame([
        {"case_id": "c1", "source": "BANK", "priority": "WARNING", "currency": "IDR"},
        {"case_id": "c2", "source": "BROKER", "priority": "CRITICAL", "currency": "USD"},
        {"case_id": "c3", "source": "SNAPSHOT", "priority": "BLOCKER", "currency": "IDR"},
    ])
    state = {
        "cases": pd.DataFrame([
            {"case_id": "c1", "case_status": "RESOLVED", "evidence_refs": ["bank.pdf"], "assignee": "A"},
            {"case_id": "c2", "case_status": "ACCEPTED_RISK", "evidence_refs": [], "assignee": "B"},
        ]),
        "history": pd.DataFrame([
            {"case_id": "c1", "occurred_at": "2026-12-01T10:00:00Z", "evidence_refs": ["bank.pdf"]},
            {"case_id": "c2", "occurred_at": "2026-12-02T10:00:00Z"},
        ]),
    }
    result = assess_reconciliation_governance(
        catalog, state, as_of_date="2026-12-08", review_sla_days=5,
    )
    assert result["exception_count"] == 3
    assert result["workflow_covered_count"] == 2
    assert result["workflow_coverage_pct"] == 66.67
    assert result["resolved_count"] == 1
    assert result["accepted_risk_count"] == 1
    assert result["unresolved_count"] == 1
    assert result["unknown_age_count"] == 1
    assert result["status"] == "GOVERNANCE TRACKING INCOMPLETE"
    assert result["overall_score"] is None
    assert set(result["case_detail"]["currency"]) == {"IDR", "USD"}


def test_governance_flags_overdue_open_case_using_first_audit_review():
    catalog = pd.DataFrame([{"case_id": "late-1", "source": "BANK"}])
    state = {
        "cases": pd.DataFrame([{"case_id": "late-1", "case_status": "IN_REVIEW"}]),
        "history": pd.DataFrame([
            {"case_id": "late-1", "occurred_at": "2026-11-20T10:00:00Z"},
            {"case_id": "late-1", "occurred_at": "2026-12-01T10:00:00Z"},
        ]),
    }
    result = assess_reconciliation_governance(
        catalog, state, as_of_date="2026-12-08", review_sla_days=5,
    )
    row = result["case_detail"].iloc[0]
    assert row["age_since_first_review_days"] == 18
    assert row["overdue"]
    assert row["ageing_status"] == "OVER SLA — REVIEW REQUIRED"
    assert result["overdue_count"] == 1
    assert result["status"] == "GOVERNANCE ACTION REQUIRED"


def test_resolved_case_without_evidence_is_reported_as_control_exception():
    catalog = pd.DataFrame([{"case_id": "resolved-1"}])
    state = {
        "cases": pd.DataFrame([{"case_id": "resolved-1", "case_status": "RESOLVED"}]),
        "history": pd.DataFrame([
            {"case_id": "resolved-1", "occurred_at": "2026-12-07T10:00:00Z"},
        ]),
    }
    result = assess_reconciliation_governance(
        catalog, state, as_of_date="2026-12-08",
    )
    assert result["resolved_without_evidence_count"] == 1
    assert result["status"] == "GOVERNANCE ACTION REQUIRED"


def test_governance_handles_empty_inputs_and_unknown_age():
    result = assess_reconciliation_governance(
        pd.DataFrame(), {}, as_of_date="2026-12-08",
    )
    assert result["status"] == "NO OPEN SOURCE EXCEPTIONS"
    assert result["workflow_coverage_pct"] is None
    assert result["case_detail"].empty
    assert result["read_only"]


def test_governance_rejects_invalid_sla_and_future_as_of_timestamp():
    with pytest.raises(ValueError, match="antara 1 dan 90"):
        assess_reconciliation_governance([], {}, as_of_date="2026-12-08", review_sla_days=0)
    with pytest.raises(ValueError, match="tanpa timezone"):
        assess_reconciliation_governance([], {}, as_of_date="2026-12-08T00:00:00Z")


def test_future_review_timestamp_is_not_treated_as_sla_compliant():
    result = assess_reconciliation_governance(
        [{"case_id": "future-1"}],
        {
            "cases": [{"case_id": "future-1", "case_status": "OPEN"}],
            "history": [{"case_id": "future-1", "occurred_at": "2026-12-10T00:00:00Z"}],
        },
        as_of_date="2026-12-08",
    )
    assert result["case_detail"].iloc[0]["ageing_status"] == "INVALID_FUTURE_AUDIT_TIMESTAMP"
    assert result["unknown_age_count"] == 0
    assert result["overdue_count"] == 0


def test_audit_chain_summary_distinguishes_not_checked_valid_and_failed():
    assert summarize_audit_chain_verification()["status"] == "NOT CHECKED"
    valid = summarize_audit_chain_verification({
        "valid": True, "checked_events": 125, "failed_event_id": None,
    })
    assert valid["status"] == "CHAIN VALID FOR CHECKED SCOPE"
    failed = summarize_audit_chain_verification({
        "valid": False, "checked_events": 77, "failed_event_id": 78,
    })
    assert failed["status"] == "CHAIN INTEGRITY FAILURE"
    assert failed["failed_event_id"] == 78


@pytest.mark.parametrize("payload", [
    {"valid": "true", "checked_events": 1, "failed_event_id": None},
    {"valid": True, "checked_events": -1, "failed_event_id": None},
    {"valid": True, "checked_events": 1, "failed_event_id": 2},
    {"valid": False, "checked_events": 1, "failed_event_id": None},
])
def test_audit_chain_summary_rejects_malformed_results(payload):
    with pytest.raises(ValueError):
        summarize_audit_chain_verification(payload)


def test_governance_action_plan_prioritizes_overdue_blockers_and_missing_closure_evidence():
    from portfolio_audit_governance import build_governance_action_plan

    governance = assess_reconciliation_governance(
        [
            {"case_id": "late", "priority": "WARNING"},
            {"case_id": "block", "priority": "BLOCKER"},
            {"case_id": "resolved", "priority": "CRITICAL"},
            {"case_id": "risk", "priority": "WARNING"},
        ],
        {
            "cases": [
                {"case_id": "late", "case_status": "IN_REVIEW", "assignee": "A"},
                {"case_id": "block", "case_status": "OPEN"},
                {"case_id": "resolved", "case_status": "RESOLVED"},
                {"case_id": "risk", "case_status": "ACCEPTED_RISK"},
            ],
            "history": [
                {"case_id": "late", "occurred_at": "2026-11-20T10:00:00Z"},
                {"case_id": "block", "occurred_at": "2026-12-07T10:00:00Z"},
                {"case_id": "resolved", "occurred_at": "2026-12-07T10:00:00Z"},
                {"case_id": "risk", "occurred_at": "2026-12-07T10:00:00Z"},
            ],
        },
        as_of_date="2026-12-08",
        review_sla_days=5,
    )
    plan = build_governance_action_plan(governance)
    queue = plan["action_queue"].set_index("case_id")
    assert queue.loc["late", "recommended_action"] == "ESCALATE OVERDUE CASE"
    assert queue.loc["block", "recommended_action"] == "PRIORITIZE SENIOR REVIEW"
    assert queue.loc["resolved", "recommended_action"] == "REQUEST CLOSURE EVIDENCE"
    assert queue.loc["risk", "recommended_action"] == "SCHEDULE RISK ACCEPTANCE REVIEW"
    assert plan["urgent_count"] == 3
    assert plan["read_only"]


def test_governance_action_plan_handles_empty_and_rejects_invalid_input():
    from portfolio_audit_governance import build_governance_action_plan

    empty = assess_reconciliation_governance([], {}, as_of_date="2026-12-08")
    plan = build_governance_action_plan(empty)
    assert plan["status"] == "NO ACTIONS REQUIRED"
    assert plan["action_queue"].empty
    with pytest.raises(ValueError):
        build_governance_action_plan(None)


def test_audit_review_dashboard_combines_owner_scoped_workflow_and_export_indicators():
    from portfolio_audit_governance import build_audit_review_dashboard

    governance = assess_reconciliation_governance(
        [{"case_id": "c1"}, {"case_id": "c2"}, {"case_id": "c3"}],
        {
            "cases": [
                {"case_id": "c1", "case_status": "IN_REVIEW", "assignee": "Reviewer A"},
                {"case_id": "c2", "case_status": "RESOLVED", "evidence_refs": ["proof.pdf"]},
            ],
            "history": [
                {"case_id": "c1", "occurred_at": "2026-12-01T00:00:00Z"},
                {"case_id": "c2", "occurred_at": "2026-12-02T00:00:00Z"},
            ],
        },
        as_of_date="2026-12-08",
    )
    plan = build_governance_action_plan(governance)
    events = [
        {
            "id": 1, "actor_id": "owner-1",
            "action": "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT",
            "resource_type": "portfolio_reconciliation_evidence_pack",
            "resource_id": "c2", "occurred_at": "2026-12-08T10:00:00Z",
            "details_json": '{"format":"json","checksum_algorithm":"SHA-256","checksum":"abc"}',
        },
        {
            "id": 2, "actor_id": "other-owner",
            "action": "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT",
            "resource_type": "portfolio_reconciliation_evidence_pack",
            "resource_id": "c9", "details_json": '{"format":"json"}',
        },
        {
            "id": 3, "actor_id": "owner-1",
            "action": "OTHER_EXPORT", "resource_type": "portfolio_reconciliation_evidence_pack",
            "resource_id": "c8", "details_json": '{"format":"json"}',
        },
    ]
    result = build_audit_review_dashboard(
        governance, plan,
        {"cases": [
            {"case_id": "c1", "case_status": "IN_REVIEW", "assignee": "Reviewer A"},
            {"case_id": "c2", "case_status": "RESOLVED", "assignee": ""},
        ]},
        owner_id="owner-1", evidence_pack_export_events=events,
        chain_verification={"valid": True, "checked_events": 10, "failed_event_id": None},
    )
    assert result["case_count"] == 3
    assert result["assigned_case_count"] == 1
    assert result["unassigned_case_count"] == 2
    assert result["case_status_counts"]["NOT YET ASSIGNED"] == 1
    assert result["evidence_pack_export_event_count"] == 1
    assert result["evidence_pack_export_case_count"] == 1
    assert result["audit_chain"]["valid"] is True
    assert result["owner_scoped"] and result["read_only"]


def test_audit_review_dashboard_distinguishes_unchecked_and_failed_chain():
    from portfolio_audit_governance import build_audit_review_dashboard

    governance = assess_reconciliation_governance([], {}, as_of_date="2026-12-08")
    plan = build_governance_action_plan(governance)
    unchecked = build_audit_review_dashboard(governance, plan, owner_id="owner-1")
    assert unchecked["status"] == "AUDIT CHAIN NOT VERIFIED"
    assert unchecked["audit_chain"]["status"] == "NOT CHECKED"
    failed = build_audit_review_dashboard(
        governance, plan, owner_id="owner-1",
        chain_verification={"valid": False, "checked_events": 4, "failed_event_id": 5},
    )
    assert failed["status"] == "AUDIT CHAIN INTEGRITY FAILURE"
    assert failed["audit_chain"]["failed_event_id"] == 5


def test_audit_review_dashboard_rejects_missing_owner_and_malformed_inputs():
    from portfolio_audit_governance import build_audit_review_dashboard

    governance = assess_reconciliation_governance([], {}, as_of_date="2026-12-08")
    plan = build_governance_action_plan(governance)
    with pytest.raises(ValueError, match="Owner audit review"):
        build_audit_review_dashboard(governance, plan, owner_id="")
    with pytest.raises(ValueError, match="DataFrame"):
        build_audit_review_dashboard(
            {**governance, "case_detail": []}, plan, owner_id="owner-1",
        )


def test_case_review_effectiveness_reports_workflow_not_personal_performance():
    from portfolio_audit_governance import build_case_review_effectiveness

    result = build_case_review_effectiveness(
        {"history": [
            {"actor_id": "owner-1", "case_id": "c1", "occurred_at": "2026-12-01T00:00:00Z",
             "case_status": "OPEN", "evidence_refs": []},
            {"actor_id": "owner-1", "case_id": "c1", "occurred_at": "2026-12-03T00:00:00Z",
             "case_status": "IN_REVIEW", "evidence_refs": ["statement.pdf"]},
            {"actor_id": "owner-1", "case_id": "c1", "occurred_at": "2026-12-05T00:00:00Z",
             "case_status": "RESOLVED", "evidence_refs": ["statement.pdf"]},
            {"actor_id": "owner-1", "case_id": "c2", "occurred_at": "2026-12-02T00:00:00Z",
             "case_status": "OPEN", "evidence_refs": []},
            {"actor_id": "other-owner", "case_id": "c3", "occurred_at": "2026-12-01T00:00:00Z",
             "case_status": "RESOLVED", "evidence_refs": ["x.pdf"]},
            {"actor_id": "owner-1", "case_id": "c4", "occurred_at": "not-a-date",
             "case_status": "RESOLVED", "evidence_refs": []},
        ]},
        owner_id="owner-1",
    )
    assert result["recorded_transition_count"] == 4
    assert result["cases_touched"] == 2
    assert result["resolved_case_count"] == 1
    assert result["evidence_bearing_transition_count"] == 2
    assert result["median_days_to_recorded_resolution"] == 4.0
    assert result["reviewer_performance_available"] is False
    assert result["reviewer_identity_status"] == "NOT CAPTURED IN CASEWORK AUDIT EVENTS"


def test_case_review_effectiveness_handles_empty_and_rejects_missing_owner():
    from portfolio_audit_governance import build_case_review_effectiveness

    empty = build_case_review_effectiveness({"history": []}, owner_id="owner-1")
    assert empty["status"] == "NO CASE HISTORY"
    assert empty["median_days_to_recorded_resolution"] is None
    with pytest.raises(ValueError, match="Owner review effectiveness"):
        build_case_review_effectiveness({}, owner_id="")



def test_reviewer_accountability_uses_only_verified_oidc_identity_and_redacted_fingerprint():
    import hashlib
    from portfolio_audit_governance import build_reviewer_accountability

    principal = "https://issuer.example|reviewer-01"
    fingerprint = hashlib.sha256(principal.encode()).hexdigest()[:16]
    result = build_reviewer_accountability(
        {"history": [
            {
                "actor_id": principal, "actor_role": "analyst",
                "case_id": "case-1", "case_status": "IN_REVIEW",
                "reviewer_identity_verified": True,
                "reviewer_principal_fingerprint": fingerprint,
                "reviewer_identity_source": "VERIFIED_STREAMLIT_OIDC_ISS_SUB",
            },
            {
                "actor_id": principal, "actor_role": "analyst",
                "case_id": "case-1", "case_status": "RESOLVED",
                "reviewer_identity_verified": True,
                "reviewer_principal_fingerprint": fingerprint,
                "reviewer_identity_source": "VERIFIED_STREAMLIT_OIDC_ISS_SUB",
            },
            {
                "actor_id": principal, "case_id": "case-2",
                "reviewer_identity_verified": False,
                "reviewer_principal_fingerprint": fingerprint,
                "reviewer_identity_source": "NOT_CAPTURED",
            },
            {
                "actor_id": "other-owner|other-reviewer", "case_id": "case-3",
                "reviewer_identity_verified": True,
                "reviewer_principal_fingerprint": "ignored",
                "reviewer_identity_source": "VERIFIED_STREAMLIT_OIDC_ISS_SUB",
            },
        ]},
        owner_id=principal,
    )
    assert result["verified_reviewer_count"] == 1
    assert result["verified_transition_count"] == 2
    assert result["unverified_transition_count"] == 1
    summary = result["reviewer_summary"].iloc[0]
    assert summary["reviewer_fingerprint"] == fingerprint
    assert summary["recorded_resolutions"] == 1
    assert principal not in result["reviewer_summary"].to_json()
    assert any("multi-reviewer" in note for note in result["limitations"])


def test_reviewer_accountability_does_not_promote_free_text_assignee():
    from portfolio_audit_governance import build_reviewer_accountability

    result = build_reviewer_accountability(
        {"history": [{
            "actor_id": "owner-legacy", "case_id": "case-1",
            "assignee": "Verified Reviewer Name",
            "reviewer_identity_verified": False,
        }]},
        owner_id="owner-legacy",
    )
    assert result["verified_reviewer_count"] == 0
    assert result["unverified_transition_count"] == 1
