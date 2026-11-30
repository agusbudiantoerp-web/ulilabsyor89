# Macro & Global Intelligence (3i)

Additive Streamlit module for AI Equity Research V2.

## Features
- Macro market proxies from Yahoo Finance: IHSG, S&P 500, Nasdaq, USD/IDR, DXY and US Treasury yields.
- Cross-asset monitor for precious/industrial metals, energy, agriculture, global equity indices and major FX pairs against USD.
- Smart alert candidates for large daily moves (configurable percentage threshold) and priority central-bank, inflation, FX, trade and geopolitical headlines.
- US macro observations from FRED public graph CSV (Fed Funds, 2Y/10Y/30Y Treasury yields, CPI index and unemployment).
- Annual GDP growth and CPI inflation observations from World Bank API for Indonesia and the US.
- Indonesia and global news headlines from Google News RSS, retaining publisher/source links and publication timestamps.
- Initial keyword-based sector/ticker mapping with explicit analyst-validation caveats.
- Official economic-calendar links and session-level manual events.
- Downloadable macro research report with optional Ollama LLM analysis and allowlisted Telegram delivery.
- Direct Telegram news digest button and a local scheduled worker with URL deduplication.

## Streamlit Secrets
Configure only in Streamlit Cloud App Settings > Secrets (or local .streamlit/secrets.toml). Never commit secrets:

```toml
[telegram]
bot_token = "YOUR_BOT_TOKEN"
allowed_chat_ids = "-1001234567890,123456789"

Alternatively use environment variables TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_IDS.

Telegram delivery is fail-closed: a token AND a non-empty numeric chat allowlist are required. Dashboard reports and news digests are sent only on explicit user action. For scheduled delivery, run macro_news_telegram.py from an always-on local PC using Windows Task Scheduler or cron. It sends unseen headlines within the configured lookback window and stores sent URLs in data/macro_news_telegram.sqlite3. Configure OLLAMA_URL (the existing project setting, including /api/generate) or OLLAMA_BASE_URL plus OLLAMA_MODEL for LLM-assisted report drafting; [ollama] url/model secrets are also supported. Without a reachable endpoint the module clearly labels its deterministic fallback.


## Windows Task Scheduler (automatic Telegram headlines)

1. Confirm the project .env already contains TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_IDS. Do not put either value in the task arguments.
2. Open Windows Task Scheduler and choose Create Basic Task.
3. Set the trigger to Daily at the time you want (for example, 07:30 local time).
4. Action: Start a program.
5. Program/script: the Python executable from this project's virtual environment (for example, .venv\\Scripts\\python.exe).
6. Add arguments: macro_news_telegram.py --hours 24 --limit 10
7. Start in: the full project directory, Projects\\ai-equity-research-v2.
8. Enable Run whether user is logged on or not if appropriate, and keep the PC connected to the internet.

The worker checks the previous 24 hours, sends only unseen article URLs, and writes its deduplication ledger to data/macro_news_telegram.sqlite3. Run it manually once from PowerShell to validate credentials and connectivity before enabling the schedule:
python macro_news_telegram.py --hours 24 --limit 10

## Data quality
- Yahoo Finance market proxies are not official macro releases.
- FRED and World Bank values retain observation dates; World Bank GDP/CPI are annual and lagged.
- BI/BPS/Fed/BLS/BEA calendar pages are linked as official sources. Event dates are not fabricated or scraped into a false unified calendar.
- News classification is keyword-based triage, not an LLM fact-check or causal impact model. Verify publisher article and issuer exposure before decisions.
- News and macro cache plus manually entered events currently live in the Streamlit session; they are not a durable multi-user research archive.

## Expanded cross-asset dashboard

The 3i dashboard now has dedicated tabs for:
- Macro Dashboard (FRED, World Bank and Yahoo Finance observations).
- Commodities (gold, silver, platinum, palladium, copper, nickel, tin, coal, WTI, Brent, natural gas, CPO, corn, wheat and soybeans).
- Global indices (IDX, US, Japan, Hong Kong, China, Korea, Singapore, UK, Germany, France, Australia, India and Malaysia).
- FX monitor (USD/IDR and major developed/emerging-market currencies).
- News and keyword-based sector/ticker impact triage.
- Official economic-calendar links and session-level manual reminders.
- Bull/Base/Bear research report and smart-alert preview/Telegram action.

### Important source and coverage controls

- Yahoo Finance symbols are provider identifiers. A catalog row marked UNAVAILABLE means no usable observation was returned; the app must not substitute a guessed price.
- Some LME/coal/CPO futures may not be licensed or exposed through Yahoo Finance. For those instruments, use the linked LME, Bursa Malaysia Derivatives or World Bank commodity reference and treat the dashboard row as unavailable until a verified feed is integrated.
- FX quote direction is shown explicitly: for example, USD/JPY is JPY per USD, while EUR/USD is USD per EUR. Do not compare percentage directions without accounting for quote convention.
- BI-Rate / BI 7DRRR and monthly BPS CPI are deliberately not inferred from an unrelated FRED or Yahoo proxy. The dashboard offers a manual official-release entry and links to BI/BPS. These manual entries are session-scoped, not a persistent verified data store.
- FRED CPIAUCSL is a US CPI index, not the year-over-year inflation rate. The observation date and series label are retained.
- Yahoo Finance prices may be delayed and global markets have different local close times. Data is for research context, not execution.

### Smart Telegram worker

The local worker evaluates new headlines plus cross-asset daily percentage moves. By default, market-move candidates trigger at an absolute move of 1.5%; adjust with --move-threshold. It keeps separate SQLite deduplication ledgers for article URLs and alert keys. Example:

```powershell
.\.venv\Scripts\python.exe .\macro_news_telegram.py --hours 24 --limit 10 --move-threshold 1.5
```

The existing Windows Task Scheduler task can keep the same command arguments; its worker code must be refreshed from the development branch before the expanded alert logic is available locally.
