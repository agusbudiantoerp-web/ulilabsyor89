# Quant Terminal — Live Streamlit deployment

This app is an additional live-data control surface for the existing Quant Terminal engine.
It does not replace the GitHub Pages portfolio or the original browser terminal.

## What is live

- Multi-symbol IDX quote snapshot via Zapi `finance:pluang/summary`.
- Selected-symbol order book and running trades via the existing `orderflow.py` + Zapi Pluang client.
- The UI refreshes every 300 seconds (5 minutes) by default. Zapi's documented upstream caches are about 30 seconds for multi-quote and 15 seconds for order book/running trades.
- Historical daily backfill is available separately for backtests.

The app intentionally does **not** fall back to simulated prices when the live API fails. It shows an error instead, so simulated values cannot be mistaken for market data.

## Deploy to Streamlit Community Cloud

1. Push this branch and open a pull request to `main` after review.
2. In Streamlit Community Cloud, create an app from this repository.
3. Set the app file path to `projects/quant-terminal/streamlit_app.py`.
4. Add secrets in App settings → Secrets:

```toml
ZAPI_KEY = "your-real-zapi-key"
ZAPI_BUDGET = "250"
```

5. Deploy. The API key must stay in Streamlit Secrets or an environment variable; never commit it.

## Local Windows run

From the repository root:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install -r projects/quant-terminal/requirements-streamlit.txt
$env:ZAPI_KEY = "your-real-zapi-key"
$env:ZAPI_BUDGET = "250"
streamlit run projects/quant-terminal/streamlit_app.py
```

## Data semantics and limits

- Pluang quote snapshot is near-real-time with upstream caching; it is not an exchange websocket.
- Order book and running trades are polled, not pushed from the exchange.
- The app's received-at time is local receive time, not the exchange event timestamp.
- Zapi charges Zap per endpoint (the public Pluang docs list 2 Zap for these endpoints) and plans have monthly limits. A quote refresh uses one multi-quote endpoint; enabling order flow adds orderbook and running-trades endpoints. Keep the default 5-minute interval and leave order flow off unless your quota supports it. Verify actual usage in the Zapi dashboard.
- Broker summary is not requested automatically to reduce quota consumption.
- Streamlit Community Cloud local files are ephemeral; export historical CSVs before relying on them as long-term storage.
- A missing API key, quota exhaustion, 401/429, or provider outage produces an explicit error and never silently switches to simulation.

## Existing engine

The existing `server.py`, `zapi.py`, `orderflow.py`, `universe.py`, and static `index.html` remain the source engine. This app reuses `zapi.py` and `orderflow.py` directly.
