# Cross-engine persistence integration readiness

Status: **design and adapter stage; cross-engine persistence is not enabled**.

This document records the inspected persistence boundaries on
`feature/integrated-investment-terminal`. It is a release-control artifact,
not a claim that the engines already share a database.

## Observed engine boundaries

| Engine | Current persistence boundary | What the canonical adapter does | Production limitation |
|---|---|---|---|
| AI Equity Research V2 | Owner-scoped PostgreSQL path exists for portfolio books/positions; schema and RLS are managed by separate explicit migration scripts. Other stores have their own storage modules. | Bank RIM output can be mapped to a valuation snapshot. | RLS rollout and two-identity isolation must be verified against the actual Preview database and every owner-scoped store. Do not infer that every module uses PostgreSQL just because `DATABASE_URL` exists. |
| TSFA Dual Market | `tsfa_storage_engine.py` creates local `raw`, `clean`, `versions`, `audit`, `reports`, and `active` directories; its audit log is JSONL. | TSFA V1.3 Indonesia/IDR positions can be mapped to owner-scoped portfolio contracts. | Local filesystem paths are not a cloud multi-user persistence layer. There is no owner-scoped Neon repository in this adapter. The `preview-app-runtime-2026-11-29` branch now has a dedicated private `tsfa-datasets` bucket (created 2026-12-02). The bucket is not yet wired to the app runtime; branch-scoped credentials must remain server-side. |
| PE/VC Investment Engine | Financial calculations operate on in-memory DataFrames and workbook inputs in the inspected engine modules. | FCFF DCF EV/equity outputs can be mapped to a valuation snapshot. | Workbook/source checks are structural; the adapter deliberately forces `REVIEW_REQUIRED`. No shared persistent PE/VC model-run or diligence repository is established here. |

## Non-negotiable integration rules

1. **No implicit shared database.** An adapter is a pure mapping boundary. It must not create tables, connect to a database, or write to an engine store.
2. **Tenant identity comes from the authenticated server context.** Never accept an owner identifier from an uploaded workbook, query parameter, or editable UI field as authorization.
3. **RLS is defense in depth.** Application queries must bind owner/actor context transaction-locally, and the restricted runtime role must not own tables, inherit elevated roles, or have `BYPASSRLS`.
4. **Provenance is not inferred.** A file name, ticker, or provider response alone is not source verification. Preserve source URL, document hash, retrieval time, page/row reference, currency, period, unit, and analyst review state.
5. **Do not aggregate currencies implicitly.** Portfolio rollups require explicit FX observations, timestamps, source provenance, and conversion policy.
6. **Keep model semantics distinct.** Bank RIM per-share value is not total equity value. PE/VC DCF enterprise/equity values are totals and remain review-required until financial source diligence is evidenced.
7. **Audit every state-changing operation.** Record actor, owner, engine, operation, record identifier, before/after fingerprints, timestamp, and outcome. Failed authorization must not be silently swallowed.

## Required implementation sequence

- [x] Inventory the TSFA storage engine's local read/write boundary (`raw`, `clean`, `versions`, `audit`, `reports`, and `active`). App-level call-site and user-session migration remains a later integration task.
- [x] Define the versioned TSFA object-storage port and tenant-scoped, content-addressed key/manifest contract in `tsfa_object_storage.py`; tests cover tenant separation, path traversal rejection, timestamps, and content hashes. A concrete Neon S3-compatible adapter now supports conditional immutable writes, hash verification, reads, existence checks, and safe idempotent retries. An owner-bound repository facade enforces tenant ownership for save/load/exists. Unit tests use an isolated fake S3 client; live Preview upload and atomic database pointer publication remain pending.
- [x] Pass the server-verified OIDC issuer, subject, and mapped role from the integrated launcher into TSFA Master and its selected version runtime. The shared `tenant_context.py` validates HTTPS issuer, non-empty subject, and role; dedicated unit tests cover valid and invalid identity claims. TSFA dataset persistence is not yet switched to cloud.
- [x] Add a server-side Streamlit Secrets to boto3 environment bridge for the four standard `AWS_*` settings plus `TSFA_OBJECT_STORAGE_BUCKET`. Runtime readiness remains false unless all five settings exist and the endpoint uses HTTPS. It never logs or returns credential values; tests cover complete, incomplete, insecure endpoint, and missing-bucket configurations. The Preview secrets still need to be entered in the Streamlit deployment dashboard.
- [x] Provision a dedicated private `tsfa-datasets` bucket on Neon Preview branch `preview-app-runtime-2026-11-29`; keep it separate from generic `uploads`. Include owner/actor, source provenance, currency, units, fiscal period, and model version.
- [ ] Define PE/VC entities for source documents, diligence checks, model assumptions, model runs, valuation outputs, and investment memo versions.
- [ ] Reconcile each engine's existing identifiers and numeric semantics with canonical contracts. Add round-trip and reconciliation tests before any data migration.
- [ ] Configure branch-scoped Neon S3 credentials as server-side Streamlit secrets for the integrated Preview deployment; never commit credentials or expose them to browser/client code. A branch-scoped `storage:read` + `storage:write` credential (`d74eeff35550`) has been issued for the Preview runtime and expires 2027-03-02; it is not yet configured in Streamlit Secrets.\n- [x] Add an RLS-protected TSFA manifest/head/event schema migration and a psycopg repository. Manifest publication, active-head update, and audit event insert execute in one transaction with transaction-local owner/actor settings. The repository supports tenant-scoped version listing and pointer-only rollback.
- [x] Add a TSFA Cloud Dataset Vault to the integrated TSFA master. It validates uploaded CSV data, stores immutable content-addressed objects in Neon S3, publishes a manifest/head transaction, lists versions, downloads the active version, and rolls back by changing the active pointer.
- [ ] Apply the additive migration to the dedicated Preview branch through the reviewed migration workflow; verify the runtime role has only the required table/sequence grants and run live upload/download/rollback tests. The app integration is dormant until both the branch-scoped S3 settings and restricted runtime DATABASE_URL are configured in Streamlit Secrets.\n- [ ] Create migrations on a disposable Neon Preview branch using a direct/unpooled migration connection. Keep application traffic on the pooled restricted runtime role.
- [x] Inspect the Preview Neon RLS catalog and restricted runtime role (2026-12-02): 14 public tables have RLS enabled, 18 policies are present, and the `ai_equity_preview_runtime` role has no SUPERUSER, BYPASSRLS, or INHERIT attributes. A read probe with no transaction-local owner context returned zero visible portfolio books. This is catalog/default-deny evidence only.
- [ ] Complete positive and negative cross-tenant read/write tests using at least two distinct authenticated OIDC identities and transaction-local owner/actor context. Do not infer full tenant isolation from catalog inspection alone.
- [ ] Run backup/restore and audit-chain drills against staging data.
- [ ] Obtain explicit release approval before any Production schema change, deployment, or merge.

## Current release decision

**Not production-ready for unified persistence.** The current adapters and CI validate data mapping and launcher behavior only. They do not establish durable cross-engine storage, cross-engine transactions, tenant isolation for TSFA/PE/VC, or a reconciled portfolio of record.
