# Integrated Investment Intelligence Terminal

A dedicated Streamlit integration layer for four investment workspaces. The original source applications remain in their existing folders and are not rewritten by this launcher.

## Integrated workspaces

1. **IDX Terminal / Acquilla Capital** — 19 market, screening, fundamental, portfolio and watchlist pages.
2. **PE/VC Investment Engine** — DCF, comparables, LBO, VC cap table/waterfall, Monte Carlo, diligence and investment memo.
3. **TSFA Dual Market** — unified selector for TSFA V1.1 through V1.5.
4. **AI Equity Research V2** — role-controlled equity research, signals, portfolio/risk, technical intelligence, cash-flow ledger, valuation (including bank RIM), cross-market simulation, corporate actions, thesis, backtesting, performance and audit.

## Streamlit Community Cloud deployment

Create or configure a **dedicated new Streamlit app** with:

- Repository: `agusbudiantoerp-web/ulilabsyor89`
- Branch: `feature/integrated-investment-terminal`
- Main file path: `integrated-investment-terminal/app.py`
- Python runtime: `3.11` (pinned in `runtime.txt`)

Do not repoint an existing production or research app. This integration is isolated on its own branch and folder.

The app's dependencies are declared in `requirements.txt`. Streamlit theme and server defaults are in `.streamlit/config.toml`.

## Required private configuration

After the first deployment, configure the new app's **Settings → Secrets** in Streamlit Cloud. Secrets are deliberately not stored in GitHub.

Every integrated engine is protected by the same Streamlit OIDC login and immutable `issuer|sub` role mapping. Until native role controls are implemented inside each source engine, only the `admin` role can open IDX Terminal, PE/VC Investment Engine, and TSFA Dual Market. Other approved roles are restricted to AI Equity Research V2, where its own page-level permissions remain enforced. Do not remove this gate to make the other engines visible to non-admin users.

AI Equity Research V2 uses Streamlit OIDC and fails closed when authentication is not configured. Configure the Google OIDC provider and the approved `[auth_roles]` mapping using the instructions in [OIDC_SETUP.md](../Projects/ai-equity-research-v2/OIDC_SETUP.md).

The callback URI for this app is:

`https://integrated-investment-intelligence.streamlit.app/oauth2callback`

Add this exact URI to the Google OAuth client's **Authorized redirect URIs**. Retain callback URIs used by other apps. Never put the client secret, cookie secret, database URL or Telegram token in GitHub.

The new app needs its own Streamlit Secrets configuration; existing app Secrets are not automatically copied.

## Operational notes

- IDX and TSFA market feeds depend on external data providers and network availability.
- PE/VC's bundled workbook is illustrative. Upload verified company financials before interpreting results.
- AI Equity Research V2 requires valid OIDC role mapping and any required database settings.
- Local Ollama and Telegram automation require the user's own always-on computer; they do not run automatically on Streamlit Cloud.
- Validate data provenance, timestamps, model assumptions and output status before investment decisions.
- This is an integration launcher. It does not imply that all engines share a single database or unified investment data model yet.

## Run locally

From this directory:

```bash
pip install -r requirements.txt
streamlit run app.py
```
