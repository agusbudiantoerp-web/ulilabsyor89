# Job Hub — Personal Career & Job Acquisition Platform

Streamlit workspace for CV-driven job discovery, explainable role recommendations, CV review, job matching, application drafting, interview preparation, and recruitment pipeline tracking.

## Run locally

```bash
pip install -r ../requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud preview

- Repository: `agusbudiantoerp-web/ulilabsyor89`
- Branch: `feature/job-hub-career-optimization-2026-12-13`
- Main file: `job-hub/app.py`

Keep production on its existing branch until preview has been reviewed and approved.

Optional Streamlit Secrets:

```toml
OPENAI_API_KEY = "your-api-key"
JOOBLE_API_KEY = "your-jooble-api-key"
FREELANCER_OAUTH_TOKEN = "optional-token"
```

- `OPENAI_API_KEY` enables AI CV review, semantic CV-to-job-description matching, cover letter drafting, and interview preparation. CV text is sent to the OpenAI API only when the user invokes an AI action.
- `JOOBLE_API_KEY` enables Jooble job search, including location-based queries.
- `FREELANCER_OAUTH_TOKEN` is optional for Freelancer project search.
- Never commit secrets or API keys to GitHub.

## Current capabilities

1. Job search through public/provider APIs and official job-board search links.
2. PDF, DOCX, and TXT CV text extraction.
3. CV structure and keyword review plus optional AI critique.
4. **CV Job Finder:** extracts skill evidence, infers relevant career tracks, combines them with the user's explicit career preference, generates role-specific search queries, ranks results, and explains matched skills and potential gaps.
5. AI comparison of a CV against a pasted job description.
6. AI cover letter drafts and interview practice packs.
7. Application tracker with CSV backup/restore and recruitment pipeline dashboard.

## CV Job Finder scoring

The recommendation engine uses an explainable heuristic combining job-title similarity, overlap between CV evidence and role skills, evidence strength, location fit, and the user's selected career track. It is a prioritization score, not an ATS score, hiring probability, or guarantee. Review the full job description and mandatory requirements before applying.

## Apply workflow and boundaries

The result table links to the source job page (shown as **Buka / Apply**) and selected jobs can be added to the application tracker. The app does not submit applications automatically to LinkedIn, JobStreet, Indeed, Glints, or Kalibrr. Those services have different login, application, anti-bot, and consent requirements. Actual submission automation should only be added through a supported official API or explicitly permitted integration, with user review and confirmation.

## Important limitations

- Job-board coverage depends on provider API availability, geographic coverage, and terms. Remote-first APIs may return few or no Indonesia-based roles.
- Sites without public search APIs are opened through official search links rather than scraped.
- Review every AI-generated claim before using it in an application; the system must not invent qualifications or achievements.
- The tracker currently lives in Streamlit session state. Export its CSV regularly; durable cross-session storage requires a database integration.
- Scanned/image-only PDFs require OCR before text analysis.
