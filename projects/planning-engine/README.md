# Planning Engineer Intelligence System

Streamlit application integrating the uploaded Planning Engineer Engine modules:
- CPM / driving path / delay trace / recovery options
- DCMA schedule quality checks (implemented subset: 9 indicators)
- Earned Value Management and S-Curve
- Primavera P6 XER parser
- BOQ to WBS mapping (rules + optional ML fallback with human review)
- Contract RAG retrieval with clause citations and addendum priority
- Delay ML and Monte Carlo P50/P80/P90

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud
Create a new app from this repository:
- Repository: agusbudiantoerp-web/ulilabsyor89
- Branch: feature/planning-engine-streamlit
- Main file path: projects/planning-engine/app.py

This app is standalone and does not overwrite the portfolio, AI Project Control, or Quant Terminal.

## Data and governance notes
- Delay ML defaults to synthetic demonstration history until a real project history CSV is uploaded.
- Contract RAG returns retrieved clauses and citations; it is not an autonomous legal opinion.
- DCMA checks only the nine indicators implemented in the source engine, not all 14 points.
- ML-mapped BOQ items are marked REVIEW and require human approval.
- The app does not modify Primavera source files or approve recovery plans automatically.
