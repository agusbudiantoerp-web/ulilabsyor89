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


## AI Contract Intelligence v3.2 — Structured Obligation & Commercial Controls

The latest additive release adds conservative, evidence-linked extraction of:
- Modal obligation/right sentence evidence (shall, must, may, wajib, harus, berhak, and related patterns).
- Named party mentions (Employer/Owner, Contractor, Engineer/Consultant and Subcontractor).
- Common commercial control values where explicit wording is present: payment periods, notice periods, liquidated-damages rate/cap, liability cap, defects/warranty period, insurance amount and advance-payment percentage.
- Structured contract/reference value comparison only when the v3.1 reliable-mapping gate passes.
- Explicit review flags for manual mapping, preamble, undetected values and structured-control review.

The extractor is deliberately conservative. It does not infer a missing contractual obligation, calculate legal effect, or interpret a missing value as zero. A pattern match can still be wrong because context, units, triggers, exceptions and cross-references matter. Every extracted item links back to the clause evidence/location and must be checked by a contract/commercial reviewer. The app remains a decision-support tool, not legal advice or FIDIC certification.


## AI Contract Intelligence v3.3 — Professional Contract & Commercial Controls

The v3.3 page is additive and uses a separate enhancement module (engine/contract_intelligence_v33.py) over the stable v3.2 analysis engine. The original FIDIC 8-book screening and v2 compliance page are retained.

- Semantic Deviation Review classifies detected signals into potentially material rights/obligation indicators versus wording/count-only differences. It does not claim legal equivalence or breach.
- False Positive Calibration requires material indicators and/or material commercial subject matter for HIGH escalation; frequency-only differences do not automatically create HIGH risk.
- Commercial Exposure Engine multiplies explicitly extracted percentages (LD rate/cap, liability cap, advance payment and retention when detected) by the entered contract value. These are arithmetic illustrations only, not expected loss, cash-flow forecasts or legal interpretation.
- Cross-Clause Risk Analysis flags known interfaces such as time/payment, delay/LD, liability/insurance, defects/performance, notice/time bar and variation/payment. These are review prompts, not proven conflicts.
- Executive Contract Risk Report exports a Markdown management draft with priority clauses, evidence, mapping status, interface issues and indicative commercial calculations.

### v3.3 validation controls

Regression tests cover count-only false-positive reduction, calibrated risk, arithmetic exposure, cross-clause interface prompts and executive-report caveats. Human validation by Contract Manager, Commercial/Finance, Project and Legal remains mandatory. No feature in v3.3 certifies FIDIC compliance, determines legal effect, or estimates expected loss.


## AI Contract Intelligence v3.4 — Risk & Cross-Clause Calibration

The v3.4 update is additive on top of the v3.3 enhancement module and preserves the original FIDIC 8-book screening, AI Contract Compliance v2 and v3.2 engine.

- HIGH priority now requires a material inherent-risk topic plus at least one material review indicator; multiple heuristic signals alone cannot escalate a low-exposure clause to HIGH.
- Cross-clause interface pairing requires distinct, complementary topic roles from the two clauses, reducing pairings caused by broad or multi-topic classifications.
- Regression tests cover both false-positive patterns observed in EPC contract review.

The engine remains heuristic decision support. A flagged interface is not proof of a contractual conflict, and a risk category is not a legal conclusion. Human contract, commercial, project and legal validation remains mandatory.


## AI Contract Intelligence v3.5 — Operational Evidence Gates

v3.5 tightens two sources of false positives identified during v3.4 review:

- **Clause-type calibration:** definition, interpretation, preamble, and governing-law clauses are not automatically assigned high operational risk merely because a broad topic or heuristic comparison signal is present.
- **Operational evidence gate:** high inherent triage requires a clause that is not classified as a definition/interpretation/governing-law provision, a material operational topic, and direct commercial/operational wording in the clause evidence.
- **Cross-clause evidence gate:** an interface candidate now requires both clauses to contain direct, role-specific text for opposite sides of the interface. Topic labels alone are insufficient; definition and interpretation clauses are excluded.
- **Regression coverage:** tests cover the observed false-positive patterns and retain positive controls for genuine payment/time interface candidates.

These are conservative rule-based screening improvements, not legal-semantic equivalence. Cross-clause results remain review prompts, not proven conflicts. Human review remains mandatory.
