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
5. **Dual-input recommendation engine:** combines CV evidence with explicit user priorities across mining/operations, construction/civil, and investment/finance. User-adjustable track weights control the personal-preference component.
6. AI cover letter drafts and interview practice packs.
7. Application tracker with CSV backup/restore and recruitment pipeline dashboard.

## CV Job Finder scoring

The recommendation engine deliberately keeps two inputs distinct: (1) evidence in the CV, including detected skill groups and experience indicators, and (2) the candidate's explicit career priorities, adjustable with 1–5 weights for mining/operations, construction/civil, and finance/investment. The combined score currently weights CV skill evidence 35%, personal priority 25%, job-title fit 20%, seniority fit 10%, and location fit 10%. The role catalog includes bridge roles such as Mining Finance Analyst, Mining Commercial Analyst, Cost Control Analyst, Project Controls Analyst, and FP&A Analyst to connect mining/construction experience with a finance transition. Candidate-declared background is kept separate from skills detected in the CV. Each result exposes component scores, matched CV skills, unverified skill requirements, development priorities, and its recommended career track. It is a prioritization heuristic, not an ATS score, hiring probability, or guarantee. Review the full job description and mandatory requirements before applying.

## Apply workflow and boundaries

The result table links to the source job page (shown as **Buka / Apply**) and selected jobs can be added to the application tracker. The app does not submit applications automatically to LinkedIn, JobStreet, Indeed, Glints, or Kalibrr. Those services have different login, application, anti-bot, and consent requirements. Actual submission automation should only be added through a supported official API or explicitly permitted integration, with user review and confirmation.

## Important limitations

- Job-board coverage depends on provider API availability, geographic coverage, and terms. Remote-first APIs may return few or no Indonesia-based roles.
- Sites without public search APIs are opened through official search links rather than scraped.
- Review every AI-generated claim before using it in an application; the system must not invent qualifications or achievements.
- The tracker currently lives in Streamlit session state. Export its CSV regularly; durable cross-session storage requires a database integration.
- Scanned/image-only PDFs require OCR before text analysis.


## Career pathway and recommendation quality layer (v2)

The engine now builds a staged career pathway based on the selected priority track. For finance/investment, it distinguishes bridge roles (mining finance/commercial, cost control, project controls), transition roles (FP&A, financial analyst, investment operations), and target roles (junior equity research, investment analyst, research associate). It also generates practical development priorities, while keeping missing CV evidence separate from candidate capability.

Job results include additional review signals: listing data quality, missing description/company/location/link, possible closed-status wording, whether mandatory-requirement language is present, transition context, and a suggested next action. These are review prompts, not automatic rejection rules. Always verify the live posting and eligibility on the employer's site.


## Evidence quality and requirement intelligence (v3)

- Skill extraction uses conservative phrase/word boundaries and suppresses generic words such as "analyst" or "manager" as standalone proof of a capability.
- Candidate background and experience by industry are kept distinct from CV-derived skills. The current candidate context records approximately seven years in mining/operations and seven years in construction/civil (about fourteen combined), without treating those years as proof of finance expertise.
- Job-description intelligence separates requirement-language signals, preferred-skill signals, CV-supported evidence, and requirements not evidenced in the CV. Missing evidence is a prompt for human review, never an automatic rejection.
- A candidate action plan turns the finance transition into tangible portfolio evidence: three-statement understanding, historical financial analysis, forecast/DCF, investment thesis, and targeted bridge-role applications.


### Requirement classification refinement

Requirement terms are classified using nearby sentence context rather than a single global keyword anywhere in the posting. The engine separates mandatory skill signals, preferred skills, and contextual mentions. It also surfaces degree and certification/license wording for manual verification. It does not infer that a candidate is ineligible solely because the CV text does not mention a requirement.


## Explainability and candidate evidence trace

CV-derived skill labels can be expanded to show the exact terms detected and whether each category has a single or multiple text signals. The job-ranking score remains separate from requirement checks: score components rank relevance, while requirement intelligence highlights what should be verified by a human reviewer.


## Recommendation engine quality layer (v4)

The latest ranking layer adds:

- Cross-provider duplicate consolidation using normalized job URLs, with a fallback identity from role, employer, and location. When duplicates differ, the record with richer metadata is retained.
- Posting-date parsing for common ISO and day/month formats, plus transparent age/freshness labels. Unknown dates remain unknown; they are never assumed to be current.
- A separate listing-data confidence indicator based on title, employer, location, description, link, source, and date availability. This is a data-quality signal, not a judgement about the candidate.
- A freshness adjustment to the final priority score. Old postings can move down the list; unknown dates are flagged without inventing an age.
- A decision label that combines final priority, listing confidence, and possible closed-status wording. It prompts verification and never auto-rejects a candidate.
- Explicit separation between **Skor Relevansi** (candidate/job fit), **Skor Prioritas Final** (fit adjusted for posting freshness), and **Kepercayaan Data** (listing completeness). Missing CV evidence is not treated as proof that a skill is absent.

The engine combines the user's declared track weights with CV evidence. The default priority remains finance/investment 5, mining/operations 4, and construction/civil 3; the weights can be changed in the app. The finance transition pathway is intentionally staged through mining finance/commercial, cost control, project controls, FP&A, financial analysis, and investment operations toward equity research/investment analyst roles. The user's mining and construction background is preserved as transferable experience, not misrepresented as prior investment employment.

## Validation policy

Development is being completed on the feature branch. Full end-to-end validation using the candidate's CV is intentionally deferred until the recommendation engine and UI integration are complete. No production merge or automatic application submission is performed by this branch.

- Seniority fit is evaluated against the relevant career track. Mining and construction tenure supports roles in those fields, but is not incorrectly counted as years of finance/investment employment when assessing a transition into analyst roles.


## Semantic matching and application strategy intelligence (v5)

The v5 layer adds deterministic concept-level matching across finance, investment, research, cost control, reporting, commercial, project controls, operations, leadership, safety, mining, and construction. It uses the CV text and extracted evidence separately from the job's title, tags, and description, then exposes concept overlap, unverified concept gaps, and coverage. A small semantic component is blended into the relevance score while the original CV, preference, title, seniority, and location component scores remain visible.

The application-strategy layer translates match quality, listing confidence, requirement evidence, and career-transition distance into practical next actions. It distinguishes finance bridge roles (including mining finance/commercial, cost control, project controls, FP&A, financial analysis, and investment operations) from target roles such as equity research and investment analyst. Missing CV evidence is a clarification prompt, not an automatic rejection. The system does not claim that a recommendation is a probability of being hired and does not submit applications automatically.

The v5 strategy panel is available in CV Job Finder after job results have been collected. It shows the recommended application posture, next action, a short three-step plan, semantic overlap, concept gaps, and transferable evidence. This is deterministic baseline intelligence and does not require an OpenAI API key.


## Career positioning and CV optimization intelligence (v6)

The v6 layer generates three distinct positioning variants for finance/investment transition, mining/operations leadership, and construction/civil project management. Each variant provides a headline, evidence-aware summary, target roles, proof points to gather, and guardrails against overstating experience. The finance variant explicitly frames the candidate as transitioning into finance/investment, not as an established investment analyst.

The engine also provides achievement-bullet templates with mandatory placeholders for actual scope, period, baseline, result, and supporting evidence. These are not factual claims until the candidate supplies and verifies the details. A 6–12 month finance development roadmap produces tangible artifacts: three-statement reconciliation, historical financial analysis, integrated forecast/DCF, investment thesis, and a targeted bridge-role application portfolio.

The user's explicit track weights and CV evidence remain separate inputs. Missing information is shown as a clarification task, never silently invented. Full CV-based validation remains deferred until the engine and UI layers are complete.


## Recruiter intelligence and application targeting (v7)

The v7 layer adds employer opportunity scoring based only on employers present in retrieved job listings. It assesses detected sector relevance, the user's explicit track preference, and listing information completeness; it does not claim employer prestige, recruiter intent, compensation, or hiring probability. Employer aggregation reports observed openings and role tracks.

The Application Brief Builder prepares a role-specific CV summary draft, CV-supported keywords, concepts to address, unverified mandatory requirements, and a pre-application checklist. Draft wording is guarded: candidates must verify every claim and must not add unsupported achievements, credentials, or skills. The layer does not scrape private recruiter data or automate submissions.


### Application readiness scoring

Each selected listing receives an application-readiness score and an action tier: validate the listing, clarify mandatory requirements, high, medium, or selective application priority. The score combines job relevance, available requirement coverage, and listing-data confidence. It is a workflow prioritization aid, not a probability of interview or hiring.


## Career transition feasibility, recruiter outreach and development loop (v8)

The v8 engine classifies each role as a core-fit, finance bridge, finance transition, or longer-term target opportunity. Its readiness indicator combines the existing job score, requirement coverage, and semantic CV evidence. Track-specific tenure is kept separate: mining/construction years are not counted as years of finance employment. The score is a decision-support heuristic, never a probability of interview or hiring.

A recruiter outreach draft is generated from the selected role and evidence-supported concepts. It does not invent a recruiter name, email address, LinkedIn profile, or relationship. Candidates must personalize and approve the message before sending.

The 30/60/90-day development loop aggregates recurring skill gaps from retrieved listings and turns them into evidence-producing milestones. For the finance transition, the default sequence is three-statement integration, historical financial analysis, and an integrated forecast/valuation plus investment thesis. Outputs are learning artifacts, not claims of professional employment experience. Full candidate-CV validation remains deferred until the planned engine build is complete.


## Application portfolio and follow-up queue (v9)

The application tracker now includes candidate-controlled priority, notes, and a follow-up date. Its dashboard derives a follow-up queue (overdue, due today, due soon, unscheduled, and scheduled) from those fields and the application date. The seven-day follow-up date is explicitly an estimate only when a candidate has entered an application date; candidates can override it. Terminal outcomes are excluded from the active queue. Legacy CSV backups remain importable, and missing new columns are added during restore. The tracker remains session-state based: it is not persistent database storage and no email/DM reminders are sent.


## Interview intelligence and follow-up date correction (v10)

The selected-job brief now includes role-specific interview prompts, evidence checks, and a STAR answer framework. Finance transition prompts cover the links among the three financial statements, transferable industry experience, and an honest entry-level investment-analysis approach. The system never fabricates candidate stories, metrics, qualifications, or professional investment experience.

Follow-up queue date handling prioritizes a candidate-entered follow-up date. If none is entered, it estimates seven days after the application date. The estimate is labelled and can be replaced by the candidate; it is not an automatic reminder or an instruction to contact a recruiter.
