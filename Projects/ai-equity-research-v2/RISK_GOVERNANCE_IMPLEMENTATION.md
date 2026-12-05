# Portfolio Risk Governance — Implementation Record

## Scope

This increment adds a fail-closed governance assessment around the existing `institutional_risk.py` calculation engine. It does not replace or alter the underlying VaR, Expected Shortfall, volatility, drawdown, concentration or stress calculations.

## Files added

- `risk_governance.py`: pure assessment function for the completeness of existing risk outputs.
- `tests/test_risk_governance.py`: regression tests for complete data, partial coverage, insufficient history, missing/non-finite metrics, limit breaches, missing result tables and invalid policy thresholds.

## Existing files extended

- `unified_dashboard_pages.py`: shows the governance status in the existing Portfolio & Risk workflow, clears stale prior status before recalculation, and records a compact audit event.
- `advanced_workspace.py`: includes the governance status and evidence counts in the existing Research Pack metrics when available.

No valuation engine, portfolio ledger, daily signal calculation, database schema, authentication, Production branch, or existing PR merge state is changed by this increment.

## Fail-closed policy

Default thresholds:
- Minimum market-value coverage: 99.99%.
- Minimum complete daily observations: 60.
- Required existing engine status: `COMPLETE`.
- Required finite metrics: historical VaR, historical ES, parametric VaR, annualized volatility and maximum drawdown.

Statuses:
- `NOT_ASSESSED`: required outputs are absent or malformed.
- `REVIEW_REQUIRED`: coverage, history, status or numeric evidence is insufficient.
- `RISK_LIMIT_BREACH`: complete metrics exist but the existing engine reports one or more configured risk-limit breaches.
- `READY_FOR_HUMAN_REVIEW`: completeness checks pass and no configured breach is reported.

The final status means only that the risk packet is sufficiently complete for human review. The module always returns `risk_clearance=false` and `trade_authorized=false`. It is not an investment approval, order gate, regulatory control certification or guarantee that the configured limits are appropriate.

## Validation plan

Run from `Projects/ai-equity-research-v2` after syncing the development branch:

```powershell
..venv\Scripts\python.exe -m pytest -q tests/test_risk_governance.py tests/test_institutional_risk.py tests/test_portfolio_intelligence.py
```

Then run the full project suite and compilation workflow. Review the Portfolio & Risk UI and Research Pack export using synthetic fixtures before any Preview deployment.

## Status

Code and regression tests have been committed to `feature/advanced-equity-intelligence`. Test execution and GitHub Actions results must be checked separately; this record does not claim the new tests have already passed.
