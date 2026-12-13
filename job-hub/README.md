# Job Hub — Personal Career & Job Acquisition Platform

Streamlit app for targeted job discovery, CV review, job matching, application drafting, interview preparation, and recruitment pipeline tracking.

## Run locally

```bash
pip install -r ../requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud

Deploy repository `agusbudiantoerp-web/ulilabsyor89`, branch `feature/job-hub-career-optimization-2026-12-13`, main file `job-hub/app.py` for preview. Keep the production app on its existing branch until the preview has been tested.

Optional Streamlit Secrets:

```toml
OPENAI_API_KEY = "your-api-key"
JOOBLE_API_KEY = "your-jooble-api-key"
FREELANCER_OAUTH_TOKEN = "optional-token"
```

- `OPENAI_API_KEY` enables AI CV review, semantic job matching, cover letter drafting, and interview preparation. Without it, job search and basic CV keyword/structure checks remain available.
- `JOOBLE_API_KEY` enables Jooble job search.
- Never commit secrets or API keys to GitHub.

## Current capabilities

1. Job search through selected public APIs and official search links.
2. CV text extraction for PDF, DOCX, and TXT.
3. CV structure and keyword review plus optional AI critique.
4. AI comparison of a CV against a pasted job description.
5. AI cover letter drafts and interview practice packs.
6. Application tracker with CSV backup/restore and a recruitment pipeline dashboard.

## Important limitations

- Job matching is decision support, not a hiring probability or guarantee.
- Review every AI-generated claim before using it in an application.
- The tracker currently lives in Streamlit session state. Export its CSV regularly; durable cross-session storage requires a database integration.
- Scanned/image-only PDFs require OCR before text analysis.
- Job-board availability depends on each provider's API, coverage, and terms. Sites without public search APIs are opened through search links rather than scraped.
