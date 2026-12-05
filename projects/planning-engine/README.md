# Planning Engineer Intelligence System

Standalone Streamlit application based on the seven uploaded source engines:
CPM, Primavera XER, DCMA subset, EVM, BOQ/WBS, Contract RAG, and Delay ML/Monte Carlo.

## New workflows

- **Agentic Schedule Recovery:** upload baseline and update XER files; orchestrates CPM comparison, P6 target/actual date variance, critical-path delay tracing, recovery proposal, and human approval audit log. It never writes changes back to Primavera.
- **BOQ/WBS Artifacts:** export mapped BOQ, WBS roll-up and validation sheets to Excel, plus CSV exports.
- **Contract RAG + Groq:** reads TXT/MD/PDF/DOCX, retrieves clauses with document priority and citations, then can produce a grounded answer through Groq API. Configure `GROQ_API_KEY` in Streamlit Secrets. Default model is `openai/gpt-oss-20b`; larger models can be selected in the app. Never treat the output as a final legal opinion.
- **Calendar Lookahead:** date-based 14-day lookahead from CPM with weekday or calendar-day mode and optional holidays.
- **MCP server:** `mcp_server.py` exposes `load_schedule` and `get_two_week_lookahead` tools over MCP stdio. Configure an MCP client using `mcp_config.example.json`.

## FIDIC 8-Book Contract Screening

The Contract RAG page now runs an automatic, transparent screening pass over every uploaded contract/addendum against eight requested profiles: Red, Yellow, Green, Silver, Gold, Black, Orange and White. It displays an indicative family detection, evidence coverage by profile, missing-indicator review flags, a cross-book register and CSV export.

The screening engine is deliberately an issue-spotting layer, not an official FIDIC compliance certification or clause-by-clause legal review. A missing keyword is only a review flag; it does not prove a clause is absent. Gold Book screening includes DBO and operation-period indicators; confirm the applicable edition, operational obligations, KPIs, performance regime, handback and lifecycle risk allocation. Black Book and Orange Book references require confirmation of the exact publication/edition intended. For a reference-assisted pass, upload licensed reference PDFs/DOCX/TXT/MD in the separate reference uploader and include the book name in each filename (for example FIDIC_RED_2017.pdf). The engine maps reference files by book name and creates candidate-gap flags where a reference indicator is present but not detected in the contract. This remains keyword-based and must be verified by a professional reviewer. The engine does not embed or reproduce copyrighted FIDIC standard-form text. Reviewers must validate the correct edition, Particular Conditions, document precedence, governing law and project-specific amendments.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud

- Repository: `agusbudiantoerp-web/ulilabsyor89`
- Branch: `feature/planning-engine-streamlit`
- Main file path: `projects/planning-engine/app.py`

Set `GROQ_API_KEY` in App Settings → Secrets to enable Groq-generated contract answers. The app still works without the key; clause retrieval and citations remain available. The default model is `openai/gpt-oss-20b`.

## MCP deployment note

MCP stdio is a separate process started by an MCP host/client; it is not an HTTP endpoint exposed by the Streamlit Community Cloud web app. Install the same requirements in the MCP host environment and configure the absolute paths in `mcp_config.example.json`.

## Important limitations

- Date comparisons use P6 TASK target/actual date fields when available. If the XER does not contain usable dates, CPM comparison and recovery draft still run, and the app reports the missing date evidence.
- Lookahead's weekday mode approximates Monday–Friday calendars and optional holidays. It does not reproduce custom P6 calendars, shifts, resource calendars, or exceptions.
- Recovery is a proposal only. Human approval is recorded, but the app does not alter or publish the P6 schedule.
- DCMA covers only the nine implemented indicators (1–8 and 14), not all 14 points.
- Synthetic Delay ML history is demonstration data, not a validated project forecast.
- EVM's current demo series remains a simplified interpolation unless actual weekly progress and cost history are supplied.

Existing portfolio, Project Control, Quant Terminal, and other repository files are not overwritten by this standalone project folder.
