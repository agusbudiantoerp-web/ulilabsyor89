# Cross-engine persistence integration readiness

Status: **implementation and CI validation complete for the current adapter layer; live Preview persistence and production readiness are not established**.

This document records the inspected persistence boundaries on
`feature/integrated-investment-terminal`. It is a release-control artifact,
not a claim that the engines already share a database.

## Observed engine boundaries

| Engine | Current persistence boundary | What the canonical adapter does | Production limitation |
|---|---|---|---|
| AI Equity Research V2 | Owner-scoped PostgreSQL path exists for portfolio books/positions; schema and RLS are managed by separate explicit migration scripts. Other stores have their own storage modules. | Bank RIM output can be mapped to a valuation snapshot. | RLS rollout and two-identity isolation must be verified against the actual Preview database and every owner-scoped store. Do not infer that every module uses PostgreSQL just because `DATABASE_URL` exists. |
| TSFA Dual Market | Legacy engine data directories remain local; the integrated master exposes a tenant-scoped Cloud Dataset Vault using Neon S3 objects plus RLS-protected Postgres manifests, active-version pointers, and audit events. | TSFA V1.3 Indonesia/IDR positions can be mapped to owner-scoped portfolio contracts. | Cloud Vault code is integrated and covered by fake-S3/unit tests. Live Preview upload/download/rollback is not yet verified; branch-scoped S3 credentials and the restricted runtime `DATABASE_URL` must be configured in Streamlit Secrets, and the migration must be applied to the app's Preview branch. The dedicated private `tsfa-datasets` bucket exists on `preview-app-runtime-2026-11-29`. |
| PE/VC Investment Engine | Financial calculations remain in-memory; a tenant-scoped append-only Neon repository and additive RLS migration are defined for source documents, diligence checks, assumptions, model runs, valuation outputs, memo versions, and audit events. | FCFF DCF EV/equity outputs can be mapped to a valuation snapshot; persistence is a separate repository boundary. | Authenticated PE/VC UI now includes a guarded source-workbook archive, atomic metadata/model package save, and latest archived workbook retrieval. The six metadata/model records and audit events are written in one DB transaction. Migration is not yet applied to Preview; live persistence, two-identity isolation, and backup/restore remain unverified. Workbook/source checks remain structural and force `REVIEW_REQUIRED`. |

## Non-negotiable integration rules

1. **No implicit shared database.** An adapter is a pure mapping boundary. It must not create tables, connect to a database, or write to an engine store.
2. **Tenant identity comes from the authenticated server context.** Never accept an owner identifier from an uploaded workbook, query parameter, or editable UI field as authorization.
3. **RLS is defense in depth.** Application queries must bind owner/actor context transaction-locally, and the restricted runtime role must not own tables, inherit elevated roles, or have `BYPASSRLS`.
4. **Provenance is not inferred.** A file name, ticker, or provider response alone is not source verification. Preserve source URL, document hash, retrieval time, page/row reference, currency, period, unit, and analyst review state.
5. **Do not aggregate currencies implicitly.** Portfolio rollups require explicit FX observations, timestamps, source provenance, and conversion policy.
6. **Keep model semantics distinct.** Bank RIM per-share value is not total equity value. PE/VC DCF enterprise/equity values are totals and remain review-required until financial source diligence is evidenced.
7. **Audit every state-changing operation.** Record actor, owner, engine, operation, record identifier, before/after fingerprints, timestamp, and outcome. Failed authorization must not be silently swallowed.
8. **Treat object storage as immutable.** Source objects are uploaded before the PostgreSQL package transaction. If that transaction fails, an unreferenced immutable object may remain. Do not delete it inline; use a separately reviewed, retention-aware orphan inventory/garbage-collection process.

## Required implementation sequence

- [x] Inventory the TSFA storage engine's local read/write boundary (`raw`, `clean`, `versions`, `audit`, `reports`, and `active`). App-level call-site and user-session migration remains a later integration task.
- [x] Define the versioned TSFA object-storage port and tenant-scoped, content-addressed key/manifest contract in `tsfa_object_storage.py`; tests cover tenant separation, path traversal rejection, timestamps, and content hashes. A concrete Neon S3-compatible adapter supports conditional immutable writes, hash verification, reads, existence checks, and safe idempotent retries. An owner-bound repository facade enforces tenant ownership for save/load/exists. Unit tests use an isolated fake S3 client; live Preview upload and atomic database pointer publication remain pending.
- [x] Pass the server-verified OIDC issuer, subject, and mapped role from the integrated launcher into TSFA Master and its selected version runtime. The shared `tenant_context.py` validates HTTPS issuer, non-empty subject, and role; dedicated unit tests cover valid and invalid identity claims. Live Preview persistence is not yet verified.
- [x] Add a server-side Streamlit Secrets to boto3 environment bridge for the four standard `AWS_*` settings plus `TSFA_OBJECT_STORAGE_BUCKET`. Runtime readiness remains false unless all five settings exist and the endpoint uses HTTPS. It never logs or returns credential values; tests cover complete, incomplete, insecure endpoint, and missing-bucket configurations. Successful configuration is not yet confirmed in the deployed Preview runtime.
- [x] Provision a dedicated private `tsfa-datasets` bucket on Neon Preview branch `preview-app-runtime-2026-11-29`; keep it separate from generic `uploads`.
- [x] Define tenant-scoped PE/VC repository and additive RLS migration for source documents, diligence checks, model assumptions, model runs, valuation outputs, investment memo versions, and append-only audit events. Contract tests cover owner fingerprinting, invalid identifiers, unknown kinds, deterministic payload serialization, and rejection of non-finite values. Authenticated PE/VC UI provides guarded package save and source workbook retrieval.
- [x] Add tenant-scoped private object storage for PE/VC workbook/source-document binaries with content-addressed immutable keys, size/extension validation, hash metadata, cross-tenant download denial, and hash-verified retrieval. Upload occurs before the database transaction; failed DB writes can leave unreferenced objects, which require a future retention-aware cleanup process.
- [x] Latest GitHub Actions CI for audit-branch commit `9cde929d0589aa790d187f80049972cc36aa876a` passed on both push run #285 and pull-request run #286: dependency installation, dependency audit, Python compilation, access-policy/data-contract tests, deployment-entrypoint checks, and Streamlit launcher smoke test all succeeded. PE/VC retry tests now also reject identical-payload retries that conflict on entity ID or status. This is CI evidence, not live service or production evidence.
- [x] Review PE/VC idempotent retry audit semantics: identical retries preserve the immutable record without emitting a duplicate `CREATE` audit event; conflicting payload, entity ID, or status retries are rejected without a duplicate audit event. Regression tests cover these cases, and audit-branch push/PR CI runs #285/#286 passed.
- [ ] Reconcile each engine's existing identifiers and numeric semantics with canonical contracts. Add round-trip and reconciliation tests before any data migration.
- [ ] Configure branch-scoped Neon S3 credentials as server-side Streamlit secrets for the integrated Preview deployment; never commit credentials or expose them to browser/client code. Do not record credential identifiers or secret material in this readiness document.
- [ ] Apply the additive TSFA and PE/VC migrations to the dedicated Preview branch through the reviewed migration workflow; verify runtime table/sequence grants and run live PE/VC save/read plus TSFA upload/download/rollback tests. The Cloud Vault and PE/VC persistence controls remain gated until required settings and schema are available.
- [x] Inspect the Preview Neon RLS catalog and restricted runtime role (2026-12-02): 14 public tables have RLS enabled, 18 policies are present, and the `ai_equity_preview_runtime` role has no SUPERUSER, BYPASSRLS, or INHERIT attributes. A read probe with no transaction-local owner context returned zero visible portfolio books. This is catalog/default-deny evidence only.
- [ ] Complete positive and negative cross-tenant read/write tests using at least two distinct authenticated OIDC identities and transaction-local owner/actor context. Do not infer full tenant isolation from catalog inspection alone.
- [ ] Run backup/restore and audit-chain drills against staging data.
- [ ] Obtain explicit release approval before any Production schema change, deployment, or merge.

## Current release decision

**Not production-ready for unified persistence.** The code and CI foundation for TSFA and PE/VC persistence is present, but the live Preview migrations, credentials, end-to-end object/database flows, two-identity tenant-isolation tests, reconciliation, and recovery drills remain outstanding. The adapters do not establish a cross-engine transaction or a reconciled portfolio of record. PR #11 remains a draft and unmerged; no `main` or Production changes are authorized.
