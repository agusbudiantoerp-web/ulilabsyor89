# BBG-Lite Institutional Intelligence Terminal

Streamlit terminal that integrates the supplied Python research engines. The original calculation modules are retained under `bbg_engine/`; `app.py` provides the Streamlit interface.

## Modules

| Code | Module | Scope |
|---|---|---|
| ECST | World Economic Statistics | Country indicators, transformations, frequency and economic reports |
| ECFC | Economic Forecasts | Economic forecasts and recession probability |
| GLCO | Global Commodity Prices | Commodity prices, performance, moving averages and spreads |
| CPFC | Commodity Price Forecasts | Spot, forward curves and forecast scenarios |
| FA | Financial Analysis | Financial statements, ratios, segments, ESG and overrides |
| DS | Document Search & Analytics | PDF library, BM25 page search, annotations, alerts and ASKB |
| MODL | Company Financials | Consensus, broker estimates and bank operating metrics |
| RV | Relative Valuation | Peer comparison, market, credit and company metrics |
| EQRV | Equity Relative Valuation | Relative multiples, group dynamics and historical valuation |

## Run locally

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Deploy with Streamlit Community Cloud

1. Open Streamlit Community Cloud and choose **New app**.
2. Select repository `agusbudiantoerp-web/ulilabsyor89`.
3. Select branch `feature/bbg-lite-streamlit`.
4. Set **Main file path** to `bbg-lite-terminal/app.py`.
5. Deploy. The dependency file is `bbg-lite-terminal/requirements.txt`.

The app can also be deployed from the repository's default branch after the feature branch is reviewed and merged. This project does not modify the existing website files.

## Data sources and configuration

- FRED (CSV endpoint; optional API key)
- Yahoo Finance via `yfinance`
- World Bank API
- IMF DataMapper / WEO
- BPS WebAPI (requires a free API key)
- Optional Anthropic API key for LLM-assisted ASKB; without it, DS uses extractive retrieval.

Keys can be entered in the app sidebar. Do not commit API keys or private credentials.

## Important data limitations

- This is an independent research terminal, **not Bloomberg** and not affiliated with Bloomberg.
- Data availability, freshness, ticker mapping and provider coverage vary. A failed fetch is represented by empty data and a warning in the application log.
- Individual broker estimates and some banking metrics require user-provided data or overrides; they are not freely available from the connected public sources.
- ECFC and CPFC can use transparent model-generated forecasts when official or consensus data are unavailable. These must not be presented as analyst consensus.
- Some historical forward P/E series in EQRV are proxies because free historical analyst-estimate data is unavailable.
- DS stores uploaded PDFs and page indexes in the app's local `data/documents` directory. Streamlit Community Cloud local storage is ephemeral; use external persistent storage before relying on this as a permanent document archive.
- Forecasts, valuations and analytics are decision-support outputs, not investment advice or trade instructions. Verify source data and assumptions independently.

## Institutional workflows

The terminal also includes the following research and governance workspaces:

- **Data Governance** — indicator freshness thresholds, source/provider provenance, ACTUAL / ESTIMATE / FORECAST / MODEL / PROXY classification, and user-entered cross-provider reconciliation. This is not an automatic multi-provider ingestion service.
- **Investment Intelligence** — generic DCF sensitivity, operating scenario valuation, forecast accuracy (MAE, RMSE, bias, MAPE) and model comparison. Forecast validation should use out-of-sample observations.
- **Portfolio Intelligence** — security and sector exposure, HHI concentration, scenario shocks, historical drawdown and covariance-based risk contribution when a returns matrix is supplied. No brokerage connection or order execution is provided.
- **Permanent Research Workspace** — PostgreSQL-backed watchlist, investment thesis, document archive, analysis history, audit log and model-version registry.
- **Institutional Reporting** — downloadable executive-summary PDF and CSV/Excel metric exports. Reports are templates and require source and assumption review.

### Configure permanent PostgreSQL storage

Use the dedicated Neon branch `bbg-lite-workspace` in project `ai-equity-research-preview` (region `aws-ap-southeast-1`), not the production branch. The BBG-Lite tables are isolated under the `bbg_lite` schema; existing application tables in `public` and `neon_auth` are not modified. The Neon branch is a copy-on-write snapshot of its parent, while BBG-Lite writes go to its own branch. In Neon Console, select branch `bbg-lite-workspace` and copy its pooled connection string. Set that connection in Streamlit Community Cloud → App settings → Secrets. Example:

```toml
[database]
url = "postgresql://USER:PASSWORD@HOST/DB?sslmode=require"
```

The application also accepts the `DATABASE_URL` environment variable. Never put credentials in GitHub. Open **Permanent Research Workspace** and choose **Initialize / update workspace schema** once after configuration. Uploaded document bytes are stored in PostgreSQL; this initial implementation uses a database BYTEA column rather than a separate object-storage bucket. Use appropriate database backup and retention policies.

If no database URL is configured, permanent workspace functions remain unavailable; the app does not silently claim that Streamlit's ephemeral filesystem is permanent.

### Calculation and data limitations

- Freshness is assessed from observation dates entered into the governance registry; source publication timestamps are not automatically discovered for every provider.
- Cross-provider reconciliation compares user-entered values for matching indicator and period. It does not yet orchestrate live parallel fetches.
- Generic DCF and EV/EBITDA scenario calculations are illustrative utilities. They are not suitable as-is for banks, insurers, or other businesses requiring sector-specific valuation.
- Portfolio risk attribution requires a returns matrix with columns matching position tickers. Drawdown currently uses an equal-weight proxy; inspect assumptions before interpreting it.
- The PDF report is an executive-summary template, not a fully auto-populated signed research report or compliance certification.
- Database operations use a shared Streamlit service identity in the audit table. Per-user identity and authorization require an authenticated user layer before multi-user deployment.

## Offline tests

Run:

```bash
python run_tests.py
```

The test suite uses synthetic data through `mock_env.py`. It validates engine logic without relying on live market feeds; passing offline tests does not establish live-provider availability or production readiness.
