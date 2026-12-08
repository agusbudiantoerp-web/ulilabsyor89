# AI Equity Research V2 — Release Readiness

Last updated: 2026-12-08

## Current repository state

- Repository: `agusbudiantoerp-web/ulilabsyor89`
- Active integration branch: `main`
- Streamlit entry point: `Projects/ai-equity-research-v2/app.py`
- Runtime: Python 3.11
- Hosting target: Streamlit Community Cloud (free tier); no Render deployment is planned.
- Streamlit Cloud packaging: Python dependencies remain beside the app entrypoint; repository-root `packages.txt` installs Tesseract, Poppler and Indonesian OCR data required by scanned-PDF analysis. See `STREAMLIT_CLOUD_DEPLOYMENT.md`.
- The integrated workspace retains the existing IDX/US research, valuation, DCF/Multi-Stage DCF, target-price bridge, ML return prediction, market-universe ingestion, broker/foreign-flow adapters, portfolio/risk, backtesting, cash-flow ledger, corporate actions, investment thesis, reviewer inbox, and Security & Audit modules.

## Automated verification

The PostgreSQL-backed quality gate most recently completed successfully on documentation commit `ee7dc07fb7c173b8bc4e17961d888795d4726c30` (run `47977176945`): **891 passed, 3 subtests passed**. The same run completed Python compilation, `pip-audit` (`No known vulnerabilities found`), OCR system-package installation and language-data checks, and PostgreSQL 18 integration tests. Python compilation and `pip-audit` also succeeded (`No known vulnerabilities found`). CI additionally installed the same OCR system packages declared for Streamlit Cloud and verified the `tesseract` and `pdftoppm` executables plus both `eng` and `ind` language data. The suite includes real PostgreSQL integration checks for backup/restore, schema initialization, tenant isolation, restricted runtime-role behavior, RLS policies, reviewer access, audit-chain concurrency, and restricted sequence grants.

GitHub Actions provisions an ephemeral PostgreSQL 18 service and sets `AI_EQUITY_RESEARCH_TEST_DATABASE_URL` for the complete test suite. PostgreSQL client tools available on the runner are compatible with the service major version; the real backup/restore round-trip is exercised in CI.

CI database credentials are disposable job-only values. They are not production credentials and must never be copied into Streamlit Secrets.

## Deployment and security state

- OIDC authentication is fail-closed. Roles are mapped by the verified issuer and immutable subject pair (`iss|sub`), not by email or display name.
- The app requires exactly one complete OIDC provider configuration. Unknown or unmapped principals are denied.
- PostgreSQL schema and RLS migrations are intentionally run out-of-band by an administrator. The hosted app must receive only a restricted, non-owner, non-superuser, non-BYPASSRLS runtime connection.
- The repository ignores `.streamlit/secrets.toml`, environment files, local databases and generated backups. Never commit OAuth secrets, cookie secrets, database URLs, passwords or API tokens.
- `PREVIEW_OPERATOR_RUNBOOK.md`, `OIDC_SETUP.md`, and `MULTI_USER_RELEASE_TEST_PLAN.md` describe the Preview-only deployment and acceptance procedure. The Preview runbook now targets the integrated `main` branch, not the retired recovery branch.
- No production secrets were accessed, no production database was migrated, and no live broker connection was made in this work.

## Mandatory release gates

The application is **not yet certified production-ready**. Before inviting additional users or treating it as a multi-user production workspace:

1. Confirm the latest CI run passes, including the PostgreSQL 18 integration tests and the Streamlit Community Cloud deployment-layout checks. The deployment-layout checks were added in commit `b96f15dabc6405d3f147e9d36dbe98493bc37340` and still require a successful run.
2. Create a separate Streamlit Community Cloud Preview app using repository `agusbudiantoerp-web/ulilabsyor89`, branch `main`, and entry point `Projects/ai-equity-research-v2/app.py`.
3. Configure Preview OIDC redirect URI and private Streamlit Secrets. Keep the OAuth consent screen in Testing with only approved test identities.
4. Provision a disposable Preview PostgreSQL database. Run schema and RLS migrations from a trusted workstation with separate administrator and restricted runtime identities.
5. Configure Preview with only the restricted runtime database URL; verify read-only Security & Audit diagnostics report no RLS, policy, ownership, role-membership or privilege issues.
6. Complete two-identity owner-isolation tests, assigned-reviewer tests, role-gated operation checks, logout/account-switching checks and audit-chain verification.
7. Complete a backup verification and restore rehearsal against a separate empty recovery database.
8. Review external data-source limitations, retention, monitoring and independent security findings before any production approval.

Passing CI does not prove that Google OIDC, Streamlit Cloud secrets, a hosted PostgreSQL instance, two-user isolation or operational recovery work in the live Preview environment.

## Operator documentation

- [OIDC setup](OIDC_SETUP.md)
- [Preview operator runbook](PREVIEW_OPERATOR_RUNBOOK.md)
- [Multi-user release test plan](MULTI_USER_RELEASE_TEST_PLAN.md)
- [Cloud performance database](CLOUD_PERFORMANCE_DATABASE.md)
