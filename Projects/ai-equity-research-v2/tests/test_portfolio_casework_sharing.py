import copy

import pytest

from portfolio_casework_sharing import (
    authorize_shared_case_snapshot,
    build_shared_case_snapshot,
)


OWNER = "https://login.example.com|owner-123"
REVIEWER = "https://login.example.com|reviewer-456"
OTHER = "https://login.example.com|other-789"
MEMBERSHIPS = {
    OWNER: {
        REVIEWER: {
            "status": "ACTIVE",
            "roles": ["portfolio_manager"],
        }
    }
}
CASE = {
    "case_id": "case-001",
    "source": "BANK_CASH",
    "evidence_layer": "BANK_RECONCILIATION",
    "status": "UNMATCHED",
    "priority": "CRITICAL",
    "ticker": "BBRI",
    "reference": "BANK-REF-01",
    "currency": "IDR",
    "account_id": "SENSITIVE-ACCOUNT-NUMBER",
    "raw_statement": "SENSITIVE FULL BANK STATEMENT",
    "internal_note": "OWNER PRIVATE NOTE",
    "source_evidence": "RAW BANK LINE WITH ACCOUNT 123456789",
}


def _snapshot():
    return build_shared_case_snapshot(
        owner_id=OWNER,
        reviewer_id=REVIEWER,
        reviewer_role="portfolio_manager",
        case=CASE,
        memberships=MEMBERSHIPS,
        generated_at="2026-12-09T00:00:00+00:00",
    )


def test_snapshot_contains_only_allowlisted_case_evidence():
    snapshot = _snapshot()
    assert snapshot["scope"] == "CASE_SNAPSHOT_ONLY"
    assert snapshot["case"]["case_id"] == "case-001"
    assert "account_id" not in snapshot["case"]
    assert "raw_statement" not in snapshot["case"]
    assert "internal_note" not in snapshot["case"]
    assert "source_evidence" not in snapshot["case"]


def test_only_active_explicit_reviewer_can_receive_snapshot():
    revoked = {
        OWNER: {
            REVIEWER: {"status": "REVOKED", "roles": ["portfolio_manager"]}
        }
    }
    with pytest.raises(PermissionError):
        build_shared_case_snapshot(
            owner_id=OWNER,
            reviewer_id=REVIEWER,
            reviewer_role="portfolio_manager",
            case=CASE,
            memberships=revoked,
        )


def test_snapshot_creation_rejects_owner_self_assignment_as_reviewer():
    with pytest.raises(PermissionError):
        build_shared_case_snapshot(
            owner_id=OWNER,
            reviewer_id=OWNER,
            reviewer_role="portfolio_manager",
            case=CASE,
            memberships=MEMBERSHIPS,
        )


def test_assigned_reviewer_can_read_only_their_case_snapshot():
    result = authorize_shared_case_snapshot(
        _snapshot(),
        identity={"subject_id": REVIEWER, "role": "portfolio_manager"},
        memberships=MEMBERSHIPS,
    )
    assert result["authorized"] is True
    assert result["actor_id"] == REVIEWER
    assert result["owner_id"] == OWNER
    assert result["scope"] == "CASE_SNAPSHOT_ONLY"


def test_unassigned_user_cannot_read_snapshot():
    with pytest.raises(PermissionError):
        authorize_shared_case_snapshot(
            _snapshot(),
            identity={"subject_id": OTHER, "role": "portfolio_manager"},
            memberships=MEMBERSHIPS,
        )


def test_owner_can_read_own_shared_case_snapshot():
    result = authorize_shared_case_snapshot(
        _snapshot(),
        identity={"subject_id": OWNER, "role": "portfolio_manager"},
        memberships=MEMBERSHIPS,
    )
    assert result["membership_type"] == "OWNER"


def test_snapshot_checksum_rejects_modified_payload():
    snapshot = copy.deepcopy(_snapshot())
    snapshot["case"]["priority"] = "LOW"
    with pytest.raises(PermissionError, match="Checksum"):
        authorize_shared_case_snapshot(
            snapshot,
            identity={"subject_id": REVIEWER, "role": "portfolio_manager"},
            memberships=MEMBERSHIPS,
        )


def test_snapshot_rejects_oversized_case_evidence():
    huge_case = dict(CASE, source_evidence="x" * 40_000)
    with pytest.raises(ValueError, match="32 KB"):
        build_shared_case_snapshot(
            owner_id=OWNER,
            reviewer_id=REVIEWER,
            reviewer_role="portfolio_manager",
            case=huge_case,
            memberships=MEMBERSHIPS,
        )



def test_persistent_store_accepts_only_checksum_valid_case_snapshot():
    from portfolio_casework_sharing_store import _validate_snapshot

    snapshot = _snapshot()
    assert _validate_snapshot(snapshot) == (OWNER, REVIEWER, "case-001")


def test_persistent_store_rejects_tampered_snapshot_before_database_write():
    from portfolio_casework_sharing_store import _validate_snapshot

    snapshot = _snapshot()
    snapshot["case"]["status"] = "RESOLVED"
    with pytest.raises(ValueError, match="Checksum"):
        _validate_snapshot(snapshot)


def test_persistent_store_rejects_non_case_snapshot_scope():
    from portfolio_casework_sharing_store import _validate_snapshot

    snapshot = _snapshot()
    snapshot["scope"] = "FULL_PORTFOLIO"
    with pytest.raises(ValueError, match="Checksum"):
        _validate_snapshot(snapshot)
