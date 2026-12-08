# Portfolio Casework Snapshot Sharing

This feature shares a bounded, read-only case snapshot with one explicitly assigned reviewer. It does **not** share the portfolio ledger, full bank/broker statements, raw account identifiers, or the tenant audit chain.

## Server-managed reviewer membership

Configure this mapping in Streamlit secrets (or the equivalent trusted server environment). Do not accept membership grants from a user-editable form.

```toml
[portfolio_casework_memberships."https://YOUR-OIDC-ISSUER|OWNER_SUB"]
[portfolio_casework_memberships."https://YOUR-OIDC-ISSUER|OWNER_SUB"."https://YOUR-OIDC-ISSUER|REVIEWER_SUB"]
status = "ACTIVE"
roles = ["portfolio_manager"]
```

- Use the exact immutable OIDC `issuer|sub` principal for both owner and reviewer.
- The reviewer's actual OIDC role must also be `portfolio_manager` or `admin` and must appear in the grant.
- To stop new sharing and reviewer access, change the grant status to `REVOKED` and revoke existing share IDs in the application.
- Never use email address or display name as the principal.

## Database prerequisites

The snapshot store uses the same PostgreSQL connection setting as the application: `DATABASE_URL` (or `CLOUD_DATABASE_URL`). The RLS migration is an explicit administrator operation; it is **not** run by Streamlit startup.

Before enabling the UI in a production tenant:

1. Back up the database and test the migration in staging.
2. Confirm that all existing owner-scoped tables are present and the application runtime role is a restricted, non-owner role without SUPERUSER or BYPASSRLS.
3. Use a separate trusted migration identity and the required privileges described by `postgres_rls_migration.py`.
4. Run the migration from the project directory with the administrator-only environment:
   - `DATABASE_URL`: private administrator connection string
   - `AI_EQUITY_RESEARCH_RUNTIME_ROLE`: restricted application role
   - `AI_EQUITY_RESEARCH_CONFIRM_RLS_MIGRATION=YES`: explicit confirmation
   - `python postgres_rls_migration.py`
5. Run the application's PostgreSQL Security & Audit checks using the restricted runtime role. Verify owner access, assigned reviewer SELECT access, unassigned reviewer denial, and reviewer INSERT/UPDATE/DELETE denial.
6. Only then configure `portfolio_casework_memberships` in Streamlit secrets.

The migration creates `portfolio_casework_shares`, enables and forces RLS, grants only SELECT/INSERT/UPDATE to the runtime role, and adds a reviewer-specific SELECT policy bound to both the selected tenant context and reviewer actor. Owner policy controls writes and revocation. Do not grant reviewer access to any portfolio ledger table.

## Application workflow

- Owner selects a case and an active reviewer, then creates a snapshot.
- The application stores only allowlisted case evidence and a SHA-256 integrity checksum.
- Owner can inspect share metadata and revoke a share.
- Reviewer opens a snapshot using the tenant principal and share ID provided by the owner.
- Revocation immediately blocks subsequent reviewer reads through the database policy.

## Security boundaries and limitations

- Snapshots are static; later source changes are not synchronized.
- SHA-256 detects payload changes but is not a digital signature or proof that source documents are authentic.
- The membership mapping is server-managed configuration; it is not a collaborative membership administration UI.
- The feature does not expose a reviewer to the owner's underlying audit events or portfolio data.
- Do not enable cross-account collaboration until PostgreSQL RLS has been applied and verified with the restricted runtime role.
