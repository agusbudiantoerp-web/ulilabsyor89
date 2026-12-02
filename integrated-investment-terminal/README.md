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

## Canonical data contract (initial release)

The integration layer now defines validated, provenance-first interchange records in `contracts.py` for:
- Financial metrics with entity, market, fiscal period, currency, accounting basis and source-page provenance.
- Valuation snapshots with immutable owner identifier, model version, status, assumptions hash and input fingerprint.
- Portfolio positions with owner, instrument, quantity, cost basis, currency, as-of timestamp and source fingerprint.
- Model-run envelopes with engine/version, owner, timestamps, status and input/assumption/output fingerprints.
\nInitial pure adapters are now available under `adapters/`:
- `bank_valuation.py` maps AI Equity Research bank RIM outputs. Intrinsic value/current price remain explicitly per-share; they are not mislabeled as total equity value. Only source quality status `VERIFIED` can produce a verified snapshot.
- `pevc_valuation.py` maps PE/VC FCFF DCF enterprise/equity totals. It always remains `REVIEW_REQUIRED` because current workbook checks do not independently verify financial-statement sources.
- `tsfa_portfolio.py` maps TSFA V1.3 Indonesia/IDR positions into owner-scoped portfolio contracts. It rejects unsupported markets/currencies rather than guessing a conversion.

These adapters are pure mapping functions: they do not write to Neon, SQLite, DataHub or any engine store. Their unit tests are included in the integration CI. The next release gate is to define source-level provenance and reconcile engine-specific persistence schemas before enabling writes or cross-engine portfolio views.

See [Persistence Integration Readiness](PERSISTENCE_INTEGRATION_READINESS.md) for the inspected engine storage boundaries, tenant/provenance rules, and ordered release gates. TSFA local file storage and PE/VC's in-memory/workbook workflow are not yet cloud multi-user persistence.

All source timestamps must include a timezone; source documents require HTTPS provenance and a 64-character SHA-256 fingerprint. Numerical values must be finite. These contracts are validation boundaries only: they do not yet migrate PE/VC or TSFA records into Neon, and no engine database is silently shared. Engine-specific adapters, schema migrations, tenant/RLS policies and reconciliation tests must be implemented and reviewed before cross-engine persistence is enabled.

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


## Deployment verification (do this before changing code)

The Integrated Investment Intelligence Terminal is a separate Streamlit app. Its deployment settings must match all three values below exactly:

- **Repository:** `agusbudiantoerp-web/ulilabsyor89`
- **Branch:** `feature/integrated-investment-terminal`
- **Main file path:** `integrated-investment-terminal/app.py`

If the page displays the legacy AI Equity Research V2 message `Akses dashboard dikunci: autentikasi OIDC belum dikonfigurasi.`, the request is reaching the standalone Equity Research V2 entrypoint (or a stale deployment), not this launcher's OIDC gate. This launcher uses the distinct message `Akses workspace dikunci: konfigurasi OIDC belum lengkap.` Check **Streamlit Community Cloud → app → Settings → General** and correct the repository, branch, and main file path. Do not try to fix an entrypoint mismatch by weakening authentication or copying secrets into GitHub.

After correcting the deployment target, use **Manage app → Reboot** (or restart the app) and confirm the browser title is **Integrated Investment Intelligence Terminal**. The launcher must first show the OIDC login prompt; after successful authentication, its sidebar should show **WORKSPACE** and the four engines. Selecting AI Equity Research V2 then opens that source engine behind the same authenticated session.
