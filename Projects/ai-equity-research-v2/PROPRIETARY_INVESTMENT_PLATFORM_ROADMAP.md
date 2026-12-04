# Proprietary Investment & Hedge Fund Intelligence Platform

**Product vision:** An institutional-grade investment research, portfolio management, quantitative strategy, and risk intelligence platform.

**Operating mandate:** Build first for proprietary capital. Establish a verifiable, risk-controlled operating record before considering any third-party capital. This document is an engineering roadmap, not a claim of regulatory authorization or investment performance.

## Non-negotiable engineering principles

1. Preserve and extend the existing AI Equity Research V2 engines. Do not create parallel valuation, portfolio, signal, or risk engines where a maintained implementation already exists.
2. Separate research, portfolio accounting, risk controls, and governance. An AI-generated narrative is not a source of truth and cannot override deterministic controls.
3. Every material metric must retain its source, observation/reporting period, currency, retrieval time, transformation, and quality status.
4. Fail closed on missing, stale, non-finite, inconsistent, or unauthorized data. Display UNKNOWN/REVIEW REQUIRED/INSUFFICIENT DATA rather than silently filling gaps.
5. No live order execution is implied. Any future broker integration must have independent authorization, pre-trade limits, idempotency, reconciliation, and kill-switch controls.
6. Keep credentials and personally identifying data out of source control, logs, reports, and test fixtures.
7. Development and Preview only. No Production/main changes, production database migrations, deployments, or merges of existing Draft PRs without explicit owner approval.

## Target architecture

| Domain | Existing foundation to reuse | Institutional strengthening |
|---|---|---|
| Investment research | IDX/US research, screening, factor scoring, source-quality checks, thesis workflow | Source lineage, point-in-time fundamentals, coverage/quality gates, reproducible research snapshots |
| Valuation intelligence | DCF, multi-stage DCF, reverse DCF, peer valuation, bank RIM, sensitivity and Research Pack exports | Model governance, assumption provenance, cross-model reconciliation, stale-data gates, independent model validation |
| Quantitative strategies | Daily Signal engine, risk sizing, backtest, outcome tracking, cross-market simulation | Walk-forward/out-of-sample validation, survivorship/look-ahead controls, corporate-action handling, transaction costs, slippage, capacity and regime tests |
| Portfolio management | Portfolio & Risk, cash-flow ledger, TWR/XIRR, tax lots, broker CSV reconciliation, historical replay | Multi-currency cash ledger, settlement-aware NAV, independent reconciliation, position/exposure limits and exception workflow |
| Risk intelligence | ATR sizing, portfolio exposure, stress tests, Monte Carlo and regime simulation | Pre-trade and post-trade limits, drawdown escalation, concentration/liquidity/factor/FX risk, VaR/expected shortfall with documented assumptions |
| Fund operations | Cash Flow & Return Ledger, corporate actions, performance dashboard | Daily NAV close, cash/position reconciliation, fee and expense accounting, valuation policy, operational exception queue |
| Governance & security | OIDC, roles, owner-scoped stores, audit events, PostgreSQL/RLS migrations, backup/restore | Live Preview two-identity acceptance, least privilege, independent audit review, incident response, retention and recovery drills |
| Reporting | PDF/Excel Research Packs, thesis/review exports, performance reporting | Monthly factsheet, attribution, risk report, investment committee pack and reproducible investor reporting |

## Delivery sequence and acceptance gates

### Phase 0 — Baseline and change control
- Confirm the active development branch, branch head, clean/dirty working-tree state and CI baseline before code changes.
- Inventory current modules, tests, migrations, feature flags and external dependencies.
- Record a protected baseline; changes must be additive and scoped.
- Acceptance: no unexplained regression; existing valuation and portfolio calculations remain covered by regression tests.

### Phase 1 — Data integrity and valuation governance
- Standardize source provenance and data-quality states across market data, fundamentals, FX, filings and corporate actions.
- Preserve bank-specific RIM; do not route banks through FCFF DCF.
- Keep analyst attestations distinct from automated extraction or verification.
- Add point-in-time/freshness checks and reproducible valuation snapshots.
- Acceptance: missing or conflicting inputs block VERIFIED status; report exports preserve source, period, currency and assumptions.

### Phase 2 — Portfolio accounting and risk controls
- Reconcile positions, cash, unsettled trades, corporate actions, fees and FX conversions.
- Establish NAV calculation and independent broker-statement reconciliation.
- Define configurable portfolio limits and deterministic breach behavior.
- Acceptance: synthetic ledger scenarios reconcile to expected NAV/TWR/XIRR; limit breaches are logged and cannot be bypassed by AI text.

### Phase 3 — Quantitative strategy validation
- Add robust walk-forward and untouched out-of-sample evaluation.
- Explicitly test look-ahead bias, survivorship bias, delisted securities, corporate actions, liquidity, spread, slippage, fees, taxes and market impact.
- Compare against suitable benchmarks and report drawdown, volatility, turnover, exposure, capacity and risk-adjusted returns.
- Acceptance: every strategy report discloses sample dates, universe construction, assumptions, costs, benchmark and limitations; paper trading precedes any live use.

### Phase 4 — Institutional risk and governance
- Add documented risk policy, limit ownership, escalation levels, kill-switch design and exception approval trail.
- Validate tenant isolation and role permissions in the actual Preview environment using two distinct identities.
- Complete backup/restore rehearsal and audit-chain verification on disposable staging data.
- Acceptance: positive and negative authorization tests pass; operational controls are independently reviewed.

### Phase 5 — Fund operations and reporting
- Produce reproducible daily NAV, performance attribution, risk reports and monthly factsheets.
- Reconcile reports to the underlying ledger and preserve immutable/versioned report evidence.
- Acceptance: report totals tie to reconciled positions/cash and can be regenerated from the recorded data snapshot.

### Phase 6 — Proprietary operation, then regulated expansion assessment
- Operate with proprietary capital only after the preceding technical, risk, accounting and operational gates pass.
- Maintain a dated, independently reconcilable performance record; distinguish simulated, paper and actual returns.
- Before accepting third-party capital, obtain jurisdiction-specific legal, tax, compliance and regulatory advice and secure all required authorizations, service providers and governance arrangements.
- Acceptance: no third-party capital onboarding or representation as a regulated fund until legal and regulatory gates are independently satisfied.

## Model and AI policy

- AI may summarize evidence, compare scenarios, identify missing data and draft research commentary.
- AI output must be labeled as interpretation, not source data, audit evidence, a verified fact, or an executable instruction.
- Numerical calculations, portfolio limits, access control, accounting and status transitions remain deterministic and testable.
- Reports must include: **"Analisis AI hanya interpretasi atas data sumber; verifikasi angka dan jangan jadikan satu-satunya dasar keputusan."**
- Preserve the original source values beside any AI-generated interpretation. Never allow an LLM to silently overwrite model inputs or mark a dataset VERIFIED.

## Current known release boundaries

- Existing Draft PR #4 remains unmerged; it is not authorization to merge.
- Preview/live OIDC, actual Neon runtime/RLS, two-user isolation, backup/restore and browser acceptance must be verified in the intended Preview environment.
- Existing CI evidence is useful but does not prove live provider feeds, real broker connectivity, production security, regulatory compliance or investment performance.
- Direct broker order execution, licensed secondary market data and official corporate-action feeds require separate provider, security and acceptance work.
- Do not run schema/RLS migrations against a database until the target is positively identified as the dedicated disposable Preview environment and the migration plan is reviewed.

## Definition of done

The platform is not considered institutionally ready merely because the application starts or tests pass. Each release must document:
- code commit and environment;
- test commands, counts and failures;
- data-provider/source coverage and freshness;
- valuation and accounting reconciliation evidence;
- strategy validation methodology and limitations;
- risk-limit and authorization test results;
- backup/restore and audit evidence;
- unresolved exceptions and explicit release decision.

**Release status:** Roadmap established. This does not certify current production readiness or authorize a production deployment.
