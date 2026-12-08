# Streamlit Community Cloud Deployment Notes — AI Equity Research V2

This project is deployed from a subdirectory of the repository. Keep the following paths and packaging rules intact.

## App configuration

- Repository: `agusbudiantoerp-web/ulilabsyor89`
- Branch: `main`
- Entrypoint: `Projects/ai-equity-research-v2/app.py`
- Python runtime: `Projects/ai-equity-research-v2/runtime.txt` (Python 3.11)
- Python dependencies: `Projects/ai-equity-research-v2/requirements.txt`
- Streamlit theme: `Projects/ai-equity-research-v2/.streamlit/config.toml`
- Linux system packages: repository-root `packages.txt`

Streamlit Community Cloud executes apps from the repository root. For an app in a subdirectory, its Python dependency file may be in the same directory as the entrypoint. The `packages.txt` file for apt packages must be at the repository root.

## OCR system dependencies

The PDF Financial Statement Analyzer uses `pdf2image` and `pytesseract` for scanned-PDF OCR. These Python packages also require operating-system binaries:

- `poppler-utils` provides Poppler utilities used by `pdf2image`.
- `tesseract-ocr` provides the Tesseract OCR engine.
- `tesseract-ocr-ind` provides Indonesian language data; English data is supplied by the base Tesseract package.

These packages are declared in the root `packages.txt`. Do not move this file into the project subdirectory: Community Cloud only auto-detects `packages.txt` at repository root.

If OCR binaries or language data are unavailable, the analyzer safely returns no OCR text and continues with any extractable PDF text. Scanned-only pages may therefore remain incomplete; verify every extracted value against the original report.

## Secrets and database

Configure OIDC and application secrets only in the specific Streamlit app's Settings → Secrets. Follow [OIDC_SETUP.md](OIDC_SETUP.md). Never commit OAuth credentials, cookie secrets, database URLs, database passwords, API tokens, or local `secrets.toml`.

For multi-user Preview validation, use a separate disposable PostgreSQL database and a restricted runtime role. Follow [PREVIEW_OPERATOR_RUNBOOK.md](PREVIEW_OPERATOR_RUNBOOK.md). Do not configure the migration/admin database URL in Streamlit Cloud.

## Deployment acceptance

A successful GitHub Actions run verifies code and test behavior; it does not verify the hosted app's OAuth callback, secrets, OCR system packages, database connectivity, RLS, two-user isolation, or backup recovery. Complete the Preview acceptance gates in [RELEASE_READINESS_STATUS.md](RELEASE_READINESS_STATUS.md) before production use.

## Official Streamlit references

- [File organization](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization)
- [App dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
