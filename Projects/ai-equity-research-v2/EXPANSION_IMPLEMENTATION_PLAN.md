# AI Equity Research V2 — Expansion Implementation Plan

This plan extends the existing V2 workspace. It is not a rebuild. Existing research, DCF, peer valuation, screener, backtesting, corporate-action calendar, performance-learning, broker-statement reconciliation and data-provenance modules remain the foundation.

## Delivery status

| Workstream | Existing foundation | Required next implementation | Data / release gate |
|---|---|---|---|
| Target Price | DCF, peer valuation and thesis target-price field | Separate valuation-derived Target Price page and reusable engine; preserve DCF Intrinsic Value as a separate output | Implemented in this branch; requires automated CI and Streamlit staging validation |
| ML return prediction | Deterministic 0–100 factor score and forward-return outcome measurement | Supervised return model (Random Forest baseline; optional XGBoost), chronological walk-forward training, leakage controls, calibration, feature importance, model/version registry and monitoring | Do not display prediction unless minimum history, feature coverage and out-of-sample quality gates pass |
| IDX universe | Curated 40-symbol starter universe | Discover the full active listed-equity universe from an official exchange/issuer listing source; normalize symbols, security types, suspensions and delisted names; refresh/cache with provenance | Must verify official source terms, schema, update cadence and historical survivorship treatment |
| US universe | Curated 40-symbol starter universe | Import and reconcile official Nasdaq Trader symbol directories (Nasdaq-listed and other-listed), remove test/ETF/when-issued instruments according to explicit filters, retain exchange and security type | Must validate source files and distinguish active securities from funds, warrants and other instruments |
| Broker intelligence | Broker statement CSV reconciliation; Quant Terminal has separate order-book/trade/broker modules | Adapter interface for broker summary, running trades, order book and broker flow; timestamp, exchange, provider, entitlement and raw-source provenance | Live feeds require a supported provider/API entitlement. Zapi/API keys are optional secrets; local CSV remains an explicitly labelled manual source. Simulation must never be labelled live |
| Foreign flow | Foreign-flow functionality exists separately in the broader project and depends on its source | Normalize daily foreign buy/sell/net values, ticker/market/session timestamps and source metadata; surface in Equity Research workspace with stale/missing-data states | Requires a verifiable official or licensed feed. No synthetic fallback |
| Corporate actions | Owner-scoped event calendar, CSV import, source URL and CONFIRMED/ESTIMATED/CANCELLED states | Official issuer/BEI event ingestion, event matching/deduplication, amendment/cancellation tracking, coverage dashboard and review queue | Do not scrape undocumented endpoints or mark provider estimates as confirmed |
| Data intelligence | Yahoo Finance adapter, cache, provenance and quality diagnostics | Secondary provider adapters, cross-source comparison, field-level confidence, conflict/staleness alerts, issuer-filing reconciliation and provider health dashboard | Alternative sources must be legally usable and configured; unavailable providers remain clearly unavailable |

## ML prediction acceptance gates

1. Define the target as forward total return or forward price return over explicit horizons (for example 20, 60 and 120 trading sessions). Do not mix horizons.
2. Build point-in-time features only from information available at each prediction timestamp.
3. Use chronological expanding/rolling walk-forward folds; never random-shuffle time-series observations.
4. Fit imputers, scalers and feature selection inside each training fold only.
5. Compare the Random Forest baseline with a simple benchmark and the existing deterministic score. XGBoost is optional, not a mandatory dependency.
6. Report out-of-sample MAE/RMSE, rank correlation, directional accuracy, calibration and coverage, with confidence intervals where appropriate.
7. Track model version, training window, feature schema, data provenance and evaluation date. Do not call a model "predictive" solely because it fits historical data.
8. Suppress prediction output when sample size, coverage, freshness or out-of-sample performance fails the configured gate.

## Universe acceptance gates

- Every instrument has symbol, issuer/name, exchange, security type, active status, source URL, retrieval timestamp and source-file checksum.
- Universe refresh is atomic: a failed download must not erase the last verified snapshot.
- Duplicates, symbol changes, suspensions, delistings, ETFs, warrants and test instruments are handled explicitly.
- Backtests disclose point-in-time universe limitations and survivorship bias. A current full universe is not a historical point-in-time universe.

## Broker and foreign-flow acceptance gates

- Every record is tagged LIVE_API, OFFICIAL_FILE, MANUAL_CSV or SIMULATED.
- SIMULATED data is excluded from live research, ML training and report exports unless the user explicitly selects a simulation workflow.
- Store exchange timestamp, ingestion timestamp, timezone, symbol, source/provider and data entitlement status.
- Missing or expired credentials produce a clear unavailable state; never fall back silently to generated numbers.
- Broker/order-book data is intraday and must not be merged with daily OHLCV without explicit timestamp alignment.

## Corporate-action and data-source acceptance gates

- Preserve original source payload or a reproducible normalized record, source URL, retrieved_at, effective date, status and event revision.
- Reconcile split/dividend/rights events against adjusted and unadjusted price series; disclose adjustment policy.
- Cross-source checks compare units, currency, period, consolidation scope and fiscal date before declaring a mismatch.
- Provider disagreement is an exception for analyst review, not a reason to silently average financial values.

## Release discipline

- Work on a feature branch; keep main unchanged until review.
- Add pure-engine unit tests, data-contract tests, no-network tests and Streamlit import/startup tests.
- Require CI, dependency audit, data-source contract checks and a Streamlit staging smoke test before merge.
- Secrets (provider API keys, OIDC credentials, bot tokens) belong only in Streamlit Secrets or local environment variables and must never enter Git.


## Implementation progress — feature branch

The following additive foundations have now been committed to the feature branch:

- Target Price & Valuation Bridge: separate from DCF intrinsic value; two independent valuation methods required for blended target.
- ML Return Prediction: Random Forest regression for 20/60/120-session forward returns; OHLCV-only point-in-time features; chronological expanding walk-forward folds; out-of-sample MAE/RMSE/directional accuracy; mean-training baseline gate; prediction suppressed if the gate fails.
- IDX/US universe ingestion: official IDX listing file parser and Nasdaq Trader directory file parser, with source URL, retrieval timestamp and SHA-256. Advanced Screener can use the loaded full universe in the current Streamlit session.
- Broker/foreign flow normalization: accepts broker and foreign-flow CSVs from authorized sources, validates date/ticker/flow values/units and stores provenance. Non-simulated imports can be joined to Advanced Screener results; SIMULATED data is excluded. Manual CSV/official files are never labelled continuous live API feeds.
- Optional Zapi/Pluang connector: on-demand API fetch of broker summary, anonymous order book and running trades, requiring the user's own `ZAPI_KEY` in Streamlit Secrets. Three provider requests per refresh; data is labelled provider-sourced, not direct BEI exchange data. No auto-polling is enabled.
- Cross-source close validation: compare Yahoo Finance with an uploaded alternate OHLCV source on overlapping dates and flag discrepancies.
- Corporate-action quality: CONFIRMED events without a source URL raise a verification warning; existing owner-scoped storage and CSV import are preserved.

### Not yet complete / external dependencies

- Zapi/Pluang broker summary, order-book and running-trades adapter is available on demand, but no continuous background polling is enabled. It requires the user's own active entitlement/API key and terms review. No key is stored in GitHub.
- Foreign-flow continuous refresh requires an official/licensed feed; the current V2 flow adapter supports normalized imports only.
- Nasdaq Trader directory files have usage restrictions. Users must comply with Nasdaq terms; the workspace does not silently scrape or redistribute them.
- IDX universe is refreshed from an official listing file supplied by the user. No undocumented IDX API is scraped.
- Corporate-action automation requires a documented official/authorized source, stable schema and permission for automated use. Existing manual CSV and source-attributed event workflows remain.
- The alternate data cross-check is user-uploaded source data; a second always-on market-data provider has not been licensed or configured.
- The ML engine is a single-ticker historical OHLCV baseline. It is not yet a multi-stock pooled model, does not include fundamentals/news/broker features, and must be evaluated with real market history before operational reliance.

CI and Streamlit staging validation are required on the final PR head before merge or deployment.
