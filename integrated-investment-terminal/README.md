# Integrated Investment Intelligence Terminal

A new integration layer that launches four existing investment workspaces without rewriting their original source applications.

## Integrated workspaces

1. IDX Terminal / Acquilla Capital — source modules supplied for this integration.
2. PE/VC Investment Engine — existing `pevc-terminal/` application and `pevc_engine/` package.
3. TSFA Dual Market — existing `time-series/TSFA_MASTER_APP.py`, V1.1–V1.5 source files and engines.
4. AI Equity Research V2 — existing `Projects/ai-equity-research-v2/` application.

## Run locally

From this directory:

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud

Create a **new** Streamlit app from this repository with:
- Branch: `feature/integrated-investment-terminal`
- Main file path: `integrated-investment-terminal/app.py`

Do not repoint any existing Streamlit app. Existing deployments and source folders are intentionally kept separate.

## Important setup notes

- Copy only the required Streamlit Secrets into the new app's own Settings. Never commit secrets.
- AI Equity Research V2 may require its existing OIDC and database settings to be configured for this new deployment.
- PE/VC accepts a user-provided financial workbook. Validate its inputs and source documents.
- TSFA and IDX market feeds depend on their configured external data sources and available package versions.
- No investment output is a recommendation; independently validate data, assumptions, and model limitations.
