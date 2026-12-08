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

## Offline tests

Run:

```bash
python run_tests.py
```

The test suite uses synthetic data through `mock_env.py`. It validates engine logic without relying on live market feeds; passing offline tests does not establish live-provider availability or production readiness.
