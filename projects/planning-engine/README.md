# Planning Engineer Intelligence System

Standalone Streamlit application for integrated project planning, schedule, cost, contract and risk analysis.

## AI Contract Clause Compliance & Deviation Analysis — Version 2.0

An additive Streamlit page is available at `pages/2_AI_Contract_Compliance.py`. It does not replace or modify the existing Contract RAG or FIDIC 8-book screening workflow.

Workflow:
1. Upload contract, addenda, Particular Conditions and supporting documents.
2. Upload the licensed FIDIC reference edition(s) that the user is permitted to process.
3. Run clause-by-clause comparison.
4. Review candidate matches, source document/clause/page locations, text-similarity score and risk-priority flags.
5. Record reviewer decisions/notes and export the CSV register.

The engine uses transparent TF-IDF lexical similarity to retrieve candidate reference clauses. Results are labelled CLOSE_MATCH_REVIEW, PARTIAL_MATCH_REVIEW or NO_CLOSE_MATCH_REVIEW. These are review queues, not legal conclusions. A low similarity score does not prove a clause is missing; a high score does not prove equivalent legal effect. Human review must consider the full wording, conditions, exceptions, time bars, remedies, liability caps, Particular Conditions, document precedence, governing law and applicable edition.

PDF page numbers are retained where text extraction supports them. DOCX/TXT/MD sources are identified by document and clause/automatic segment; page locations may be unavailable. Reference text is not reproduced in the exported comparison register. Use only documents you are licensed and permitted to process.

## Existing FIDIC 8-book screening

The original Contract RAG page and its eight requested profiles (Red, Yellow, Green, Silver, Gold, Black, Orange and White) remain unchanged. Its screening remains an indicator-based issue-spotting tool, not official FIDIC certification.

## Existing workflows

- Agentic Schedule Recovery: baseline/update XER comparison, CPM, delay tracing and recovery proposal.
- BOQ/WBS mapping, validation and Excel/CSV export.
- Contract RAG with source retrieval and optional Groq-generated grounded answers.
- Calendar lookahead and delay-risk / Monte Carlo tools.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud

Repository: `agusbudiantoerp-web/ulilabsyor89`  
Application entry point: `projects/planning-engine/app.py`

The new page is discovered by Streamlit from the `pages/` directory. Existing FIDIC screening remains under Contract RAG.

## Important limitations

- Similarity is lexical retrieval, not semantic or legal interpretation.
- NO_CLOSE_MATCH_REVIEW is not proof of an absent clause; CLOSE_MATCH_REVIEW is not proof of equivalent legal effect.
- PDF page numbers are retained where extractable; DOCX/TXT/MD page numbers may be unavailable.
- The system does not certify FIDIC compliance or provide a final legal opinion.
- Use only licensed reference material and require qualified human review.
- Existing portfolio, Project Control, Quant Terminal and other repository files are not overwritten.
