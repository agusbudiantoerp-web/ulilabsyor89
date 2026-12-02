# Cross-engine persistence integration readiness

Status: **design and adapter stage; cross-engine persistence is not enabled**.

This document records the inspected persistence boundaries on
`feature/integrated-investment-terminal`. It is a release-control artifact,
not a claim that the engines already share a database.

## Observed engine boundaries

| Engine | Current persistence boundary | What the canonical adapter does | Production limitation |
|---|---|---|---|
| AI Equity Research V2 | Owner-scoped PostgreSQL path exists for portfolio books/positions; schema and RLS are managed by separate explicit migration scripts. Other stores have their own storage modules. | Bank RIM output can be mapped to a valuation snapshot. | RLS rollout and two-identity isolation must be verified against the actual Preview database and every owner-scoped store. Do not infer that every module uses PostgreSQL just because `DATABASE_URL` exists. |
| TSFA Dual Market | `tsfa_storage_engine.py` creates local `raw`, `clean`, `versions`, `audit`, `reports`, and `active` directories; its audit log is JSONL. | TSFA V1.3 Indonesia/IDR positions can be mapped to owner-scoped portfolio contracts. | Local filesystem paths are not a cloud multi-user persistence layer. There is no owner-scoped Neon repository in this adapter. |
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

- [ ] Inventory every TSFA file read/write call and identify all data that needs tenant isolation.
- [ ] Design a versioned TSFA repository interface and object/file storage layout with owner scoping, immutable source artifacts, content hashes, and atomic publication. Do not retrofit owner paths by string concatenation; use validated opaque identifiers and enforce access server-side.
- [ ] Define PE/VC entities for source documents, diligence checks, model assumptions, model runs, valuation outputs, and investment memo versions. Include owner/actor, source provenance, currency, units, fiscal period, and model version.
- [ ] Reconcile each engine's existing identifiers and numeric semantics with canonical contracts. Add round-trip and reconciliation tests before any data migration.
- [ ] Create migrations on a disposable Neon Preview branch using a direct/unpooled migration connection. Keep application traffic on the pooled restricted runtime role.
- [ ] Apply RLS only after schema and transaction-context review. Verify with at least two distinct authenticated identities and negative cross-tenant reads/writes.
- [ ] Run backup/restore and audit-chain drills against staging data.
- [ ] Obtain explicit release approval before any Production schema change, deployment, or merge.

## Current release decision

**Not production-ready for unified persistence.** The current adapters and CI validate data mapping and launcher behavior only. They do not establish durable cross-engine storage, cross-engine transactions, tenant isolation for TSFA/PE/VC, or a reconciled portfolio of record.
