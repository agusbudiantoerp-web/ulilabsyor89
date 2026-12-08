import copy
import hashlib
import json

import pytest

import portfolio_casework_sharing_store as store
from portfolio_casework_sharing import build_shared_case_snapshot


OWNER = "https://login.example.com|owner-123"
REVIEWER = "https://login.example.com|reviewer-456"
MEMBERSHIPS = {
    OWNER: {
        REVIEWER: {"status": "ACTIVE", "roles": ["portfolio_manager"]}
    }
}
IDENTITY_OWNER = {"subject_id": OWNER, "role": "portfolio_manager"}
IDENTITY_REVIEWER = {"subject_id": REVIEWER, "role": "portfolio_manager"}
CASE = {
    "case_id": "case-001",
    "source": "BANK_CASH",
    "status": "UNMATCHED",
    "priority": "CRITICAL",
    "ticker": "BBRI",
    "account_id": "MUST_NOT_BE_SHARED",
}


class FakeCursor:
    def __init__(self, row=None, rows=None):
        self.row = row
        self.rows = rows or []
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self._cursor


def _snapshot():
    return build_shared_case_snapshot(
        owner_id=OWNER,
        reviewer_id=REVIEWER,
        reviewer_role="portfolio_manager",
        case=CASE,
        memberships=MEMBERSHIPS,
        generated_at="2026-12-09T00:00:00+00:00",
    )


def test_owner_can_persist_snapshot_after_active_reviewer_grant_validation(monkeypatch):
    cursor = FakeCursor()
    monkeypatch.setattr(store, "_connect", lambda *_args: FakeConnection(cursor))

    share_id = store.save_shared_case_snapshot(
        _snapshot(), identity=IDENTITY_OWNER, memberships=MEMBERSHIPS
    )

    assert share_id
    query, params = cursor.executed[0]
    assert "INSERT INTO portfolio_casework_shares" in query
    assert params[1:4] == (OWNER, "case-001", REVIEWER)
    assert "MUST_NOT_BE_SHARED" not in params[4]


def test_owner_cannot_persist_snapshot_for_revoked_reviewer(monkeypatch):
    revoked = {
        OWNER: {
            REVIEWER: {"status": "REVOKED", "roles": ["portfolio_manager"]}
        }
    }
    monkeypatch.setattr(
        store, "_connect",
        lambda *_args: pytest.fail("Database must not be called for revoked reviewer"),
    )

    with pytest.raises(PermissionError, match="grant aktif"):
        store.save_shared_case_snapshot(
            _snapshot(), identity=IDENTITY_OWNER, memberships=revoked
        )


def test_assigned_reviewer_can_read_only_the_persisted_snapshot(monkeypatch):
    snapshot = _snapshot()
    cursor = FakeCursor(row={"snapshot": copy.deepcopy(snapshot)})
    monkeypatch.setattr(store, "_connect", lambda *_args: FakeConnection(cursor))

    result = store.get_shared_case_snapshot(
        "share-001",
        identity=IDENTITY_REVIEWER,
        memberships=MEMBERSHIPS,
        selected_owner_id=OWNER,
    )

    assert result["authorized"] is True
    assert result["case"]["case_id"] == "case-001"
    assert "account_id" not in result["case"]
    assert cursor.executed[0][1] == (
        "share-001", OWNER, REVIEWER, REVIEWER, REVIEWER
    )


def test_unassigned_reviewer_cannot_read_and_database_is_not_called(monkeypatch):
    other = "https://login.example.com|other-789"
    monkeypatch.setattr(
        store, "_connect",
        lambda *_args: pytest.fail("Database must not be called for unassigned user"),
    )

    with pytest.raises(PermissionError):
        store.get_shared_case_snapshot(
            "share-001",
            identity={"subject_id": other, "role": "portfolio_manager"},
            memberships=MEMBERSHIPS,
            selected_owner_id=OWNER,
        )


def test_owner_can_revoke_snapshot(monkeypatch):
    cursor = FakeCursor(row={"share_id": "share-001"})
    monkeypatch.setattr(store, "_connect", lambda *_args: FakeConnection(cursor))

    assert store.revoke_shared_case_snapshot(
        "share-001",
        identity=IDENTITY_OWNER,
        memberships=MEMBERSHIPS,
        selected_owner_id=OWNER,
    ) is True
    assert "UPDATE portfolio_casework_shares SET revoked_at" in cursor.executed[0][0]


def test_reviewer_cannot_revoke_snapshot(monkeypatch):
    monkeypatch.setattr(
        store, "_connect",
        lambda *_args: pytest.fail("Reviewer must not reach database revoke"),
    )
    with pytest.raises(PermissionError, match="Hanya owner"):
        store.revoke_shared_case_snapshot(
            "share-001",
            identity=IDENTITY_REVIEWER,
            memberships=MEMBERSHIPS,
            selected_owner_id=OWNER,
        )


def test_owner_inventory_returns_metadata_without_snapshot_payload(monkeypatch):
    rows = [{
        "share_id": "share-001",
        "case_id": "case-001",
        "reviewer_id": REVIEWER,
        "checksum": "a" * 64,
        "created_at": "2026-12-09T00:00:00+00:00",
        "revoked_at": None,
    }]
    cursor = FakeCursor(rows=rows)
    monkeypatch.setattr(store, "_connect", lambda *_args: FakeConnection(cursor))

    result = store.list_shared_case_snapshots(
        identity=IDENTITY_OWNER,
        memberships=MEMBERSHIPS,
        selected_owner_id=OWNER,
    )

    assert result == rows
    assert "snapshot" not in result[0]
    assert "WHERE owner_id=%s" in cursor.executed[0][0]



def _refresh_checksum(snapshot):
    payload = {key: value for key, value in snapshot.items() if key != "sha256"}
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str
    )
    snapshot["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return snapshot


def test_persistence_rejects_sensitive_case_fields_even_with_valid_checksum(monkeypatch):
    monkeypatch.setattr(
        store, "_connect",
        lambda *_args: pytest.fail("Privacy validation must happen before database access"),
    )
    snapshot = _snapshot()
    snapshot["case"]["account_id"] = "PRIVATE_ACCOUNT"
    _refresh_checksum(snapshot)

    with pytest.raises(ValueError, match="allowlist privasi"):
        store.save_shared_case_snapshot(
            snapshot, identity=IDENTITY_OWNER, memberships=MEMBERSHIPS
        )


def test_persistence_rejects_oversized_snapshot_even_with_valid_checksum(monkeypatch):
    monkeypatch.setattr(
        store, "_connect",
        lambda *_args: pytest.fail("Size validation must happen before database access"),
    )
    snapshot = _snapshot()
    snapshot["case"]["reference"] = "X" * 33_000
    _refresh_checksum(snapshot)

    with pytest.raises(ValueError, match="32 KB"):
        store.save_shared_case_snapshot(
            snapshot, identity=IDENTITY_OWNER, memberships=MEMBERSHIPS
        )


def test_persistence_rejects_unexpected_top_level_fields(monkeypatch):
    monkeypatch.setattr(
        store, "_connect",
        lambda *_args: pytest.fail("Schema validation must happen before database access"),
    )
    snapshot = _snapshot()
    snapshot["raw_statement"] = "PRIVATE DOCUMENT"
    _refresh_checksum(snapshot)

    with pytest.raises(ValueError, match="tingkat atas"):
        store.save_shared_case_snapshot(
            snapshot, identity=IDENTITY_OWNER, memberships=MEMBERSHIPS
        )


def test_shared_snapshot_view_audit_attributes_event_to_authenticated_reviewer(monkeypatch):
    recorded = {}

    def fake_record(actor_id, actor_role, action, resource_type, resource_id, details=None):
        recorded.update({
            "actor_id": actor_id,
            "actor_role": actor_role,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "details": details,
        })
        return 73

    import security_controls
    monkeypatch.setattr(security_controls, "record_audit_event", fake_record)

    event_id = store.record_shared_case_snapshot_view(
        "share-001",
        owner_id=OWNER,
        reviewer_id=REVIEWER,
        reviewer_role="portfolio_manager",
    )

    assert event_id == 73
    assert recorded["actor_id"] == REVIEWER
    assert recorded["actor_id"] != OWNER
    assert recorded["action"] == "PORTFOLIO_CASE_SNAPSHOT_VIEWED"
    assert recorded["resource_id"] == "share-001"
    assert recorded["details"]["actor_attribution"] == "AUTHENTICATED_REVIEWER"
    assert "owner_id" not in recorded["details"]


def test_shared_snapshot_view_audit_rejects_invalid_role():
    with pytest.raises(PermissionError, match="Role reviewer"):
        store.record_shared_case_snapshot_view(
            "share-001",
            owner_id=OWNER,
            reviewer_id=REVIEWER,
            reviewer_role="analyst",
        )


def test_shared_snapshot_view_audit_rejects_owner_as_reviewer():
    with pytest.raises(ValueError, match="Identitas share"):
        store.record_shared_case_snapshot_view(
            "share-001",
            owner_id=OWNER,
            reviewer_id=OWNER,
            reviewer_role="portfolio_manager",
        )

