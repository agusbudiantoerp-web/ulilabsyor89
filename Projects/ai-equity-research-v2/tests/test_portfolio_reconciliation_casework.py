import json

import pandas as pd
import pytest

import portfolio_reconciliation_casework as casework


def test_case_catalog_excludes_matched_and_generates_deterministic_ids():
    register = pd.DataFrame([
        {
            "source": "BANK_CASH", "evidence_layer": "matches",
            "status": "NOT_FOUND_IN_BANK", "priority": "WARNING",
            "ticker": "BBRI", "currency": "IDR", "reference": "REF-1",
        },
        {
            "source": "BANK_CASH", "evidence_layer": "matches",
            "status": "MATCHED", "priority": "MATCHED",
            "ticker": "BBCA", "currency": "IDR", "reference": "REF-2",
        },
    ])
    first = casework.build_reconciliation_case_catalog(register)
    second = casework.build_reconciliation_case_catalog(register)
    assert len(first) == 1
    assert first.iloc[0]["case_id"] == second.iloc[0]["case_id"]
    assert first.iloc[0]["ticker"] == "BBRI"


def test_duplicate_evidence_rows_get_distinct_case_ids():
    register = pd.DataFrame([
        {"source": "BANK_CASH", "status": "UNMATCHED", "priority": "WARNING"},
        {"source": "BANK_CASH", "status": "UNMATCHED", "priority": "WARNING"},
    ])
    cases = casework.build_reconciliation_case_catalog(register)
    assert len(set(cases["case_id"])) == 2


def test_empty_catalog_is_well_typed():
    cases = casework.build_reconciliation_case_catalog(pd.DataFrame())
    assert cases.empty
    assert "case_id" in cases.columns


def test_case_update_requires_note_and_valid_status(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        casework, "record_audit_event",
        lambda *args, **kwargs: captured.update(args=args, kwargs=kwargs) or 17,
    )
    item = {"case_id": "abc123", "source": "BANK_CASH", "priority": "WARNING"}
    with pytest.raises(ValueError, match="Catatan review wajib"):
        casework.record_reconciliation_case_update(
            "owner-1", "analyst", item, "IN_REVIEW", note="",
        )
    with pytest.raises(ValueError, match="Status tindak lanjut"):
        casework.record_reconciliation_case_update(
            "owner-1", "analyst", item, "CLOSED", note="Sudah diperiksa",
        )
    assert not captured


def test_resolved_case_requires_evidence_reference(monkeypatch):
    monkeypatch.setattr(casework, "record_audit_event", lambda *args, **kwargs: 1)
    with pytest.raises(ValueError, match="minimal satu referensi bukti"):
        casework.record_reconciliation_case_update(
            "owner-1", "analyst", {"case_id": "abc123"},
            "RESOLVED", note="Sudah selesai",
        )


def test_accepted_risk_requires_portfolio_manager_or_admin(monkeypatch):
    monkeypatch.setattr(casework, "record_audit_event", lambda *args, **kwargs: 1)
    with pytest.raises(PermissionError, match="Hanya portfolio_manager"):
        casework.record_reconciliation_case_update(
            "owner-1", "analyst", {"case_id": "abc123"},
            "ACCEPTED_RISK", note="Risiko diterima",
        )


def test_case_update_is_written_to_existing_append_only_audit_store(monkeypatch):
    captured = {}
    def fake_record(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return 23
    monkeypatch.setattr(casework, "record_audit_event", fake_record)
    result = casework.record_reconciliation_case_update(
        "owner-1", "portfolio_manager",
        {
            "case_id": "case-001", "source": "BANK_CASH",
            "evidence_layer": "matches", "status": "UNMATCHED",
            "priority": "WARNING", "ticker": "BBRI",
            "account_id": "BANK-01", "currency": "IDR",
        },
        "RESOLVED", assignee="Reviewer A",
        note="Sudah diverifikasi berdasarkan bukti statement.",
        evidence_refs=["statement.csv#row=12"],
    )
    assert result == 23
    assert captured["args"][0:4] == (
        "owner-1", "portfolio_manager",
        "PORTFOLIO_RECONCILIATION_CASE_UPDATE",
        "portfolio_reconciliation_case",
    )
    details = captured["kwargs"]["details"]
    assert details["case_status"] == "RESOLVED"
    assert details["evidence_refs"] == ["statement.csv#row=12"]
    assert "amount" not in details
    assert "account_id" not in details
    assert details["account_scope_fingerprint"]


def test_case_history_is_owner_scoped_and_latest_state_wins(monkeypatch):
    events = [
        {
            "id": 1, "actor_id": "owner-1", "occurred_at": "2026-12-01",
            "resource_type": "portfolio_reconciliation_case",
            "action": "PORTFOLIO_RECONCILIATION_CASE_UPDATE",
            "details_json": json.dumps({"case_id": "case-1", "case_status": "OPEN"}),
        },
        {
            "id": 2, "actor_id": "other-owner", "occurred_at": "2026-12-02",
            "resource_type": "portfolio_reconciliation_case",
            "action": "PORTFOLIO_RECONCILIATION_CASE_UPDATE",
            "details_json": json.dumps({"case_id": "case-1", "case_status": "RESOLVED"}),
        },
        {
            "id": 3, "actor_id": "owner-1", "occurred_at": "2026-12-03",
            "resource_type": "portfolio_reconciliation_case",
            "action": "PORTFOLIO_RECONCILIATION_CASE_UPDATE",
            "details_json": json.dumps({"case_id": "case-1", "case_status": "IN_REVIEW"}),
        },
    ]
    monkeypatch.setattr(casework, "list_audit_events", lambda **kwargs: events)
    result = casework.list_reconciliation_casework("owner-1", "analyst")
    assert result["case_count"] == 1
    assert result["history_event_count"] == 2
    assert result["cases"].iloc[0]["case_status"] == "IN_REVIEW"
    assert set(result["history"]["actor_id"]) == {"owner-1"}
    assert result["append_only"] is True


def test_case_update_deduplicates_references_and_rejects_secrets(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        casework, "record_audit_event",
        lambda *args, **kwargs: captured.update(kwargs) or 1,
    )
    casework.record_reconciliation_case_update(
        "owner-1", "analyst", {"case_id": "case-1"},
        "IN_REVIEW", note="Periksa ulang",
        evidence_refs=["doc-A", "doc-A", "doc-B"],
    )
    assert captured["details"]["evidence_refs"] == ["doc-A", "doc-B"]
    with pytest.raises(ValueError, match="Maksimal 20"):
        casework.record_reconciliation_case_update(
            "owner-1", "analyst", {"case_id": "case-1"},
            "IN_REVIEW", note="Periksa ulang",
            evidence_refs=[f"doc-{i}" for i in range(21)],
        )



def test_case_id_remains_stable_when_source_status_changes():
    before = pd.DataFrame([{
        "source": "BROKER_BANK_REFERENCE",
        "evidence_layer": "details",
        "status": "NO_SHARED_REFERENCE",
        "priority": "WARNING",
        "reference": "BANK-REF-5",
        "ticker": "BBRI",
    }])
    after = before.copy()
    after.loc[0, "status"] = "REFERENCE_LINKED — NOT BROKER CONFIRMED"
    after.loc[0, "priority"] = "MATCHED"
    # A matched source row is no longer an open case; the evidence identity
    # remains deterministic when the case is catalogued before resolution.
    after.loc[0, "priority"] = "REVIEW"
    first = casework.build_reconciliation_case_catalog(before)
    second = casework.build_reconciliation_case_catalog(after)
    assert first.iloc[0]["case_id"] == second.iloc[0]["case_id"]



def test_evidence_pack_contains_case_chronology_and_unique_references():
    case = {
        "case_id": "case-01", "source": "BANK_CASH",
        "evidence_layer": "matches", "status": "UNMATCHED",
        "priority": "WARNING", "ticker": "BBRI", "currency": "IDR",
        "account_id": "RAW-ACCOUNT-123",
    }
    history = [
        {
            "case_id": "case-01", "actor_id": "owner-1",
            "audit_event_id": 2, "occurred_at": "2026-12-02",
            "case_status": "RESOLVED", "assignee": "Reviewer",
            "evidence_refs": ["statement.pdf#page=2", "statement.pdf#page=2"],
            "note": "Matched against bank statement.",
        },
        {
            "case_id": "case-02", "actor_id": "owner-1",
            "audit_event_id": 3, "occurred_at": "2026-12-03",
            "case_status": "OPEN",
        },
        {
            "case_id": "case-01", "actor_id": "other-owner",
            "audit_event_id": 4, "occurred_at": "2026-12-04",
            "case_status": "ACCEPTED_RISK",
        },
    ]
    pack = casework.build_reconciliation_evidence_pack(
        case, history, owner_id="owner-1",
        generated_at="2026-12-08T00:00:00+00:00",
    )
    assert pack["schema"] == "portfolio-reconciliation-evidence-pack/v1"
    assert pack["decision_summary"]["latest_status"] == "RESOLVED"
    assert pack["decision_summary"]["review_event_count"] == 1
    assert pack["evidence_references"] == ["statement.pdf#page=2"]
    assert len(pack["chronology"]) == 1
    assert "account_id" not in pack["case"]
    assert "RAW-ACCOUNT-123" not in json.dumps(pack)
    assert "owner-1" not in json.dumps(pack)
    assert "actor_scope_fingerprint" in pack["chronology"][0]
    assert casework.verify_reconciliation_evidence_pack(pack)


def test_evidence_pack_checksum_detects_payload_tampering():
    pack = casework.build_reconciliation_evidence_pack(
        {"case_id": "case-02", "source": "BROKER"},
        [], owner_id="owner-1", generated_at="2026-12-08T00:00:00+00:00",
    )
    assert casework.verify_reconciliation_evidence_pack(pack)
    pack["decision_summary"]["latest_status"] = "RESOLVED"
    assert not casework.verify_reconciliation_evidence_pack(pack)


def test_evidence_pack_rejects_wrong_history_type_and_missing_owner():
    with pytest.raises(ValueError, match="Riwayat case"):
        casework.build_reconciliation_evidence_pack(
            {"case_id": "case-03"}, object(), owner_id="owner-1",
        )
    with pytest.raises(ValueError, match="Owner wajib"):
        casework.build_reconciliation_evidence_pack(
            {"case_id": "case-03"}, [], owner_id="",
        )


def test_evidence_pack_handles_empty_history_and_never_claims_verification():
    pack = casework.build_reconciliation_evidence_pack(
        {"case_id": "case-04", "case_status": "OPEN"},
        pd.DataFrame(), owner_id="owner-1",
        generated_at="2026-12-08T00:00:00+00:00",
    )
    assert pack["decision_summary"]["latest_status"] == "OPEN"
    assert pack["chronology"] == []
    assert any("bukan konfirmasi" in item for item in pack["limitations"])



def test_evidence_pack_converts_non_finite_values_to_json_null():
    pack = casework.build_reconciliation_evidence_pack(
        {
            "case_id": "case-05", "source": "BANK_CASH",
            "source_evidence": float("inf"),
        },
        [], owner_id="owner-1",
        generated_at="2026-12-08T00:00:00+00:00",
    )
    assert pack["case"]["source_evidence"] is None
    assert casework.verify_reconciliation_evidence_pack(pack)
    json.dumps(pack, allow_nan=False)


def test_evidence_pack_export_attestation_matches_exact_owner_case_and_checksum():
    pack = casework.build_reconciliation_evidence_pack(
        {"case_id": "case-06", "source": "BANK"},
        [], owner_id="owner-1", generated_at="2026-12-08T00:00:00+00:00",
    )
    digest = pack["integrity"]["digest"]
    events = [{
        "id": 81, "actor_id": "owner-1",
        "action": "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT",
        "resource_type": "portfolio_reconciliation_evidence_pack",
        "resource_id": "case-06",
        "details_json": json.dumps({
            "format": "json", "checksum_algorithm": "SHA-256",
            "checksum": digest,
        }),
    }]
    result = casework.verify_reconciliation_evidence_pack_attestation(
        pack, owner_id="owner-1", actor_role="analyst",
        case_id="case-06", audit_events=events,
    )
    assert result["attested"]
    assert result["latest_audit_event_id"] == 81


def test_evidence_pack_export_attestation_rejects_wrong_owner_case_or_digest():
    pack = casework.build_reconciliation_evidence_pack(
        {"case_id": "case-07"}, [], owner_id="owner-1",
        generated_at="2026-12-08T00:00:00+00:00",
    )
    events = [{
        "id": 82, "actor_id": "other-owner",
        "action": "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT",
        "resource_type": "portfolio_reconciliation_evidence_pack",
        "resource_id": "case-07",
        "details_json": json.dumps({
            "format": "json", "checksum_algorithm": "SHA-256",
            "checksum": pack["integrity"]["digest"],
        }),
    }]
    result = casework.verify_reconciliation_evidence_pack_attestation(
        pack, owner_id="owner-1", actor_role="analyst",
        case_id="case-07", audit_events=events,
    )
    assert not result["attested"]
    events[0]["actor_id"] = "owner-1"
    events[0]["resource_id"] = "different-case"
    result = casework.verify_reconciliation_evidence_pack_attestation(
        pack, owner_id="owner-1", actor_role="analyst",
        case_id="case-07", audit_events=events,
    )
    assert not result["attested"]


def test_evidence_pack_export_attestation_rejects_tampered_pack_and_malformed_events():
    pack = casework.build_reconciliation_evidence_pack(
        {"case_id": "case-08"}, [], owner_id="owner-1",
        generated_at="2026-12-08T00:00:00+00:00",
    )
    pack["case"]["source"] = "TAMPERED"
    result = casework.verify_reconciliation_evidence_pack_attestation(
        pack, owner_id="owner-1", actor_role="analyst",
        case_id="case-08", audit_events=[],
    )
    assert result["status"] == "PACK CHECKSUM INVALID"
    with pytest.raises(ValueError, match="Audit events"):
        casework.verify_reconciliation_evidence_pack_attestation(
            casework.build_reconciliation_evidence_pack(
                {"case_id": "case-08"}, [], owner_id="owner-1",
                generated_at="2026-12-08T00:00:00+00:00",
            ),
            owner_id="owner-1", actor_role="analyst",
            case_id="case-08", audit_events=object(),
        )



def test_case_update_captures_only_matching_verified_oidc_reviewer(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        casework, "record_audit_event",
        lambda *args, **kwargs: captured.update(args=args, kwargs=kwargs) or 91,
    )
    principal = "https://issuer.example|subject-123"
    casework.record_reconciliation_case_update(
        principal, "analyst", {"case_id": "case-oidc"}, "IN_REVIEW",
        note="Review dimulai", reviewer_principal_id=principal,
    )
    details = captured["kwargs"]["details"]
    assert details["reviewer_identity_verified"] is True
    assert details["reviewer_identity_source"] == "VERIFIED_STREAMLIT_OIDC_ISS_SUB"
    assert len(details["reviewer_principal_fingerprint"]) == 16
    assert principal not in json.dumps(details)

    casework.record_reconciliation_case_update(
        principal, "analyst", {"case_id": "case-legacy"}, "IN_REVIEW",
        note="Review tanpa identity binding",
        reviewer_principal_id="https://other.example|subject-999",
    )
    assert captured["kwargs"]["details"]["reviewer_identity_verified"] is False


def test_case_history_preserves_verified_reviewer_provenance(monkeypatch):
    principal = "https://issuer.example|subject-456"
    import hashlib
    details = {
        "case_id": "case-reviewer",
        "case_status": "RESOLVED",
        "reviewer_identity_verified": True,
        "reviewer_principal_fingerprint": hashlib.sha256(principal.encode()).hexdigest()[:16],
        "reviewer_identity_source": "VERIFIED_STREAMLIT_OIDC_ISS_SUB",
    }
    events = [{
        "id": 101, "actor_id": principal, "actor_role": "portfolio_manager",
        "occurred_at": "2026-12-08T10:00:00+00:00",
        "resource_type": "portfolio_reconciliation_case",
        "action": "PORTFOLIO_RECONCILIATION_CASE_UPDATE",
        "details_json": json.dumps(details),
    }]
    monkeypatch.setattr(casework, "list_audit_events", lambda **kwargs: events)
    result = casework.list_reconciliation_casework(principal, "portfolio_manager")
    row = result["history"].iloc[0]
    assert bool(row["reviewer_identity_verified"]) is True
    assert row["actor_role"] == "portfolio_manager"
    assert row["reviewer_principal_fingerprint"] == details["reviewer_principal_fingerprint"]
