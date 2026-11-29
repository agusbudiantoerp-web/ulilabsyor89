# Macro & Global Intelligence (3i)

Additive Streamlit module for AI Equity Research V2.

## Features
- Macro market proxies from Yahoo Finance: IHSG, S&P 500, Nasdaq, USD/IDR, DXY, US 10Y, gold and WTI.
- US macro observations from FRED public graph CSV (Fed Funds, CPI, unemployment, 10Y yield).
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
