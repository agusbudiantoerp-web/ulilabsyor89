# Integrated Equity Research — 14 Modules

The Equity Research menu is organized as one shared research snapshot and fourteen connected modules. The UI composes existing engines rather than creating fourteen independent data pipelines.

## Module map

1. **Company Overview** — issuer identity, quote, market capitalization, reporting dates, share-count source, freshness and data warnings.
2. **Fundamental Analysis** — ratios plus raw income statement, balance sheet and cash-flow statement tables.
3. **Financial Quality** — operating-cash-flow conversion, FCFE proxy conversion, accruals/average assets, ROE and leverage diagnostics.
4. **Technical Intelligence** — RSI, SMA/EMA, MACD, Bollinger Bands and ATR derived from available OHLCV.
5. **Historical Analysis** — multi-period IDX financial trend and statement coverage using the historical fundamentals connector.
6. **Comparable Valuation** — P/E, P/B, EV/EBITDA, EV/Sales and ROE comparison for analyst-supplied peers.
7. **DCF Valuation** — method-aware FCFF / FCFE / explicitly labelled FCFE proxy.
8. **Multi-Stage DCF** — high-growth, transition and stable-growth phases with an explicit reported-versus-normalized EBITDA basis.
9. **Bank Valuation** — Residual Income Model and bank-specific regulatory/operating data quality checks.
10. **Scenario Analysis** — editable Bear, Base and Bull operating and discount assumptions.
11. **Sensitivity Analysis** — WACC/cost-of-equity, terminal growth and operating assumption sensitivity; bank RIM sensitivity for banks.
12. **Risk Assessment** — realized volatility, maximum drawdown, daily return extremes and leverage diagnostics.
13. **Investment Thesis** — owner-scoped, versioned thesis persistence with role permission and audit event.
14. **Research Report** — PDF and Excel exports including financial statements, valuation outputs, review notes and saved thesis.

## Cash-flow classification policy

- **FCFF** is used only when the engine can construct an FCFF estimate from operating cash flow, CAPEX, interest expense and a valid tax rate, and the debt/cash bridge is available. The estimate is discounted at WACC and converted from enterprise value to equity value by subtracting net debt.
- **FCFE** is discounted at cost of equity. It is already an equity cash flow, so net debt is not subtracted a second time.
- **FCFE proxy** is explicitly labelled when the available input is operating cash flow less CAPEX or Yahoo Finance free cash flow without net-borrowing detail. It is not presented as fully verified FCFE and net debt is not deducted a second time.
- A non-positive cash flow, invalid discount spread, missing share count or non-positive equity value prevents a per-share valuation.

## Data quality and provenance

- Share count prefers Yahoo reported shares, then fast_info.shares, then an explicitly labelled market-capitalization / price estimate.
- Share-count reconciliation compares shares × reference price with market capitalization. A market-cap-derived estimate is never marked independently verified.
- Fundamental freshness is flagged STALE when the latest income-statement period is more than 180 days behind the latest price date.
- Financial currency, quote currency, statement dates, source and assumptions are retained in the research snapshot and report.
- Yahoo EBITDA and normalized EBITDA remain provider classifications and must be checked against issuer filings.
- A normalized-versus-reported EBITDA gap above 10% requires manual review. The analyst may choose the basis and must explicitly accept the data-quality override before the Multi-Stage model proceeds.
- Missing bank metrics are not inferred. NPL, CAR, LDR, NIM and official ROE require an official filing source and matching reporting period for VERIFIED status.

## Sector-specific methodology

Banks and financial institutions do not use the non-financial FCFF DCF engine. They use the Residual Income Model (RIM), supported by book value, ROE, cost of equity, growth, PBV/PER and bank-specific data quality checks.

## Operational limitations

- Yahoo Finance data can be delayed, incomplete, restated or unavailable.
- Peer tickers are analyst supplied; comparability, accounting basis, period and currency must be reviewed.
- Historical financial coverage depends on the selected market and provider availability.
- Investment thesis saves through the existing owner-scoped thesis store. It is not a trade instruction or investment recommendation.
- The integration branch does not change main or Production.
