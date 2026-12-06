# Planning Engineer Intelligence System

Standalone Streamlit application for integrated project planning, schedule, cost, contract and risk analysis.

## AI Contract Intelligence System — Three-Layer release

An additive page is available at `pages/3_AI_Contract_Intelligence.py`. It is built alongside, not in place of, the original Contract RAG, FIDIC 8-book screening and AI Contract Compliance v2.

### Layer 1 — Document Intelligence
- Extracts searchable PDF text page by page, DOCX paragraphs and tables, and TXT/MD content.
- Detects common numbered clause/subclause headings and retains start/end PDF pages or DOCX paragraph/table locations.
- Preserves unnumbered introductory segments and flags fallback extraction.
- Reports when scanned PDFs contain no extractable text; OCR must be performed before analysis.

### Layer 2 — Contract Intelligence
- Retrieves multiple (default five) reference candidates per contract clause.
- Uses transparent TF-IDF lexical similarity plus a small topic-overlap retrieval feature. This is not a language-model semantic judgment.
- Shows contract/reference evidence excerpts and source locations.
- Compares heuristic signals for obligations, parties, conditions, exceptions, negation, time periods and monetary/percentage values.
- Separates retrieval scores from compliance conclusions.

### Layer 3 — Management Intelligence
- Produces an explainable risk-triage score with visible contributing reasons.
- Suggests areas to investigate for cost/cash flow, schedule, project continuity and dispute exposure.
- Produces reviewer actions and exportable clause/candidate registers.
- Does not calculate actual expected loss or profitability impact without project-specific cost and schedule data.

### Workflow
1. Upload the EPC contract, addenda, Particular Conditions and supporting documents.
2. Upload licensed/authorized FIDIC reference documents.
3. Run Three-Layer Contract Intelligence.
4. Review clause segmentation, source locations, top reference candidates, evidence and heuristic difference signals.
5. Record reviewer decisions and notes; export both registers.

### Interpretation controls
- Retrieval scores are ranking aids, not compliance percentages or probabilities.
- NO_STRONG_CANDIDATE_REVIEW is not proof that a clause is missing.
- A matching topic or similar wording does not prove equivalent legal effect.
- Difference signals and risk scores are heuristic triage only; qualified contract/legal/commercial review remains mandatory.
- Use only reference materials that you are licensed and permitted to process. The tool does not certify FIDIC compliance or provide legal advice.


## AI Contract Intelligence v3.1 — Risk Calibration & Semantic Mapping

The three-layer module now separates three independent dimensions:
- **Mapping confidence:** retrieval evidence, functional-topic overlap and extraction quality. This is not compliance probability.
- **Deviation indicators:** obligation, party, condition/exception, duration and money signals are calculated only when a reference mapping passes the configured reliability gate.
- **Inherent risk:** a clause's subject-matter exposure is scored separately from mapping quality. Weak retrieval never adds risk points.

Unnumbered introductory material is classified as PREAMBLE and receives no operative-clause risk by default. Definitions and low-exposure clauses are not automatically escalated. Unmapped clauses remain visible for manual mapping and are not labelled missing or compliant. The UI shows inherent risk, deviation indicator score, mapping confidence and the reason a comparison was or was not run.

Regression tests cover weak-mapping isolation, definition calibration, high-impact liability topics without a reference match, preamble handling and evidence-linked candidate retrieval. All outputs remain heuristic triage and require qualified human review.

## AI Contract Clause Compliance & Deviation Analysis — Version 2.0

The additive v2 page remains available at `pages/2_AI_Contract_Compliance.py` and retains its TF-IDF workflow and reviewer register.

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

Streamlit discovers pages in the `pages/` directory. Existing FIDIC screening and v2 remain available.

## Important limitations

- PDF page numbers are retained where text extraction supports them. Scanned PDFs require OCR.
- DOCX locations are paragraph/table references, not guaranteed printed page numbers.
- Heading recognition supports common numbering patterns but unusual layouts still require validation.
- TF-IDF and topic overlap are retrieval aids, not true semantic/legal interpretation.
- Risk triage is not a probability of loss, quantified exposure, or legal opinion.
- Existing portfolio, Project Control, Quant Terminal and other repository files are not overwritten.
