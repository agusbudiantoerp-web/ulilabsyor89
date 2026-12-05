# Institutional Fund Governance — Additive Package

## Scope
This package adds a deterministic governance layer around existing AI Equity Research V2 engines. It does not replace `institutional_risk.py`, `portfolio_reconciliation.py`, `portfolio_performance.py`, `multi_asset_backtest.py`, `portfolio_cashflow.py`, `institutional_word_report.py`, or the existing audit store.

## Six integrated domains
1. **Portfolio risk limits and capital allocation** — position, sector and minimum-cash limits; proposed allocation concentration and budget checks.
2. **NAV reconciliation and fund accounting** — opening-to-closing NAV bridge with contributions, withdrawals, realized/unrealized P&L, income, fees and taxes; source completeness and tolerance checks.
3. **Quantitative validation** — walk-forward chronology, minimum fold/sample evidence, transaction-cost confirmation, point-in-time data and survivorship-bias review.
4. **Performance attribution** — periodic portfolio-versus-benchmark active return, tracking error and indicative information ratio.
5. **Institutional reporting** — report-pack completeness, source lineage, date/currency, reconciled NAV, risk-review evidence and valid audit chain.
6. **Governance and operational controls** — audit-chain integrity, maker-checker, data freshness, backup verification, access review and unresolved incident checks.

## Safety semantics
- Every assessment is a control/evidence status, not an investment recommendation.
- No function places orders, changes holdings, grants trading authority, approves a strategy, releases a report, or performs privileged actions.
- `READY_FOR_HUMAN_REVIEW` means only that required evidence was supplied; a human review remains mandatory.
- Missing, stale, incomplete or invalid evidence fails closed to a review/control-gap status.
- NAV bridge is an internal reconciliation aid, not a custodian confirmation, audited financial statement, tax computation or statutory fund account.
- Attribution is arithmetic and indicative; it is not Brinson attribution, TWR or money-weighted return.
- Walk-forward evidence completeness does not prove future profitability.

## Dashboard integration
The Streamlit page is available as **3h. Institutional Fund Governance** for roles with `manage_portfolio`. It is an additive page and does not alter the existing Portfolio & Risk, Backtesting, Cash Flow & Return Ledger, Performance Dashboard, or Security & Audit workflows.

- Portfolio positions are read from the existing Portfolio & Risk session result when available; the assessment works on a copy.
- NAV bridge, allocation proposal, walk-forward fold evidence and benchmark-period returns are entered or reviewed by the operator. Missing source evidence remains a review condition.
- Report readiness calls the existing `verify_audit_chain()` function; operational checks use the same audit-chain verifier and shared `record_audit_event()` writer.
- The page writes assessment audit events only. It does not create accounting transactions, mutate portfolio positions, or run schema migrations.

## Integration contract
Call `build_fund_governance_packet` with outputs already produced by existing portfolio, NAV, backtest, risk, performance and audit workflows, including the explicit `risk_governance_result`. Inputs are read-only mappings/lists/DataFrames; no existing engine result is mutated. The individual evaluators can also be called independently.

## Validation
Run from the project directory:
```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
.\.venv\Scripts\python.exe -m pytest -q tests\test_institutional_fund_governance.py tests\test_risk_governance.py
```

CI is the authoritative automated check for the branch. Manual end-to-end integration with the live database, broker/custodian statements, production market data and report export remains a separate validation stage.

## Required disclosure
"Analisis AI hanya interpretasi atas data sumber; verifikasi angka dan jangan jadikan satu-satunya dasar keputusan."
