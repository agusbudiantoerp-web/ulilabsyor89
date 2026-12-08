import pytest

from portfolio_casework_access import resolve_portfolio_casework_access


OWNER = "https://issuer.example|owner-01"
REVIEWER = "https://issuer.example|reviewer-01"
OTHER = "https://issuer.example|other-owner"


def test_owner_resolves_only_own_tenant_from_server_configuration():
    result = resolve_portfolio_casework_access(
        {"subject_id": OWNER, "role": "portfolio_manager"},
        {OWNER: {}},
    )
    assert result["owner_id"] == OWNER
    assert result["actor_id"] == OWNER
    assert result["membership_type"] == "OWNER"
    assert result["oidc_verified"] is True


def test_active_reviewer_resolves_owner_without_replacing_actor_identity():
    result = resolve_portfolio_casework_access(
        {"subject_id": REVIEWER, "role": "portfolio_manager"},
        {
            OWNER: {
                REVIEWER: {
                    "status": "ACTIVE",
                    "roles": ["portfolio_manager"],
                }
            }
        },
    )
    assert result["owner_id"] == OWNER
    assert result["actor_id"] == REVIEWER
    assert result["membership_type"] == "REVIEWER"
    assert result["actor_id"] != result["owner_id"]


def test_inactive_reviewer_membership_is_denied():
    with pytest.raises(PermissionError, match="Tidak ada keanggotaan"):
        resolve_portfolio_casework_access(
            {"subject_id": REVIEWER, "role": "portfolio_manager"},
            {
                OWNER: {
                    REVIEWER: {
                        "status": "REVOKED",
                        "roles": ["portfolio_manager"],
                    }
                }
            },
        )


def test_reviewer_grant_cannot_elevate_oidc_role():
    with pytest.raises(PermissionError, match="Tidak ada keanggotaan"):
        resolve_portfolio_casework_access(
            {"subject_id": REVIEWER, "role": "analyst"},
            {
                OWNER: {
                    REVIEWER: {
                        "status": "ACTIVE",
                        "roles": ["portfolio_manager"],
                    }
                }
            },
        )


def test_user_with_multiple_tenant_memberships_must_select_exact_owner():
    config = {
        OWNER: {
            REVIEWER: {"status": "ACTIVE", "roles": ["portfolio_manager"]}
        },
        OTHER: {
            REVIEWER: {"status": "ACTIVE", "roles": ["portfolio_manager"]}
        },
    }
    with pytest.raises(PermissionError, match="lebih dari satu tenant"):
        resolve_portfolio_casework_access(
            {"subject_id": REVIEWER, "role": "portfolio_manager"}, config,
        )
    selected = resolve_portfolio_casework_access(
        {"subject_id": REVIEWER, "role": "portfolio_manager"},
        config,
        selected_owner_id=OTHER,
    )
    assert selected["owner_id"] == OTHER
    assert selected["actor_id"] == REVIEWER


def test_selected_owner_must_be_an_existing_authorized_membership():
    with pytest.raises(PermissionError, match="Tidak ada keanggotaan"):
        resolve_portfolio_casework_access(
            {"subject_id": REVIEWER, "role": "portfolio_manager"},
            {
                OWNER: {
                    REVIEWER: {"status": "ACTIVE", "roles": ["portfolio_manager"]}
                }
            },
            selected_owner_id=OTHER,
        )


def test_malformed_identity_or_membership_config_fails_closed():
    with pytest.raises(PermissionError, match="principal OIDC"):
        resolve_portfolio_casework_access(
            {"subject_id": "owner-plain", "role": "admin"}, {},
        )
    with pytest.raises(PermissionError, match="Konfigurasi keanggotaan"):
        resolve_portfolio_casework_access(
            {"subject_id": OWNER, "role": "admin"}, [],
        )
    with pytest.raises(PermissionError, match="role casework"):
        resolve_portfolio_casework_access(
            {"subject_id": REVIEWER, "role": "admin"},
            {
                OWNER: {
                    REVIEWER: {
                        "status": "ACTIVE",
                        "roles": ["viewer", "admin"],
                    }
                }
            },
        )
