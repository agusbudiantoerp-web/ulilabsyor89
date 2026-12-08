"""Transparent module and data-source registry for BBG-Lite."""
import pandas as pd

MODULES = [
    ("ECST", "World Economic Statistics", "World Bank · IMF · FRED · BPS", "Macroeconomic history and indicators"),
    ("ECFC", "Economic Forecasts", "IMF · FRED · contributor uploads", "Official and private forecast series"),
    ("GLCO", "Global Commodity Prices", "Yahoo Finance · IMF proxies", "Spot/futures proxies and market indicators"),
    ("CPFC", "Commodity Price Forecasts", "Yahoo Finance · model estimates · CSV consensus", "Forward curves and model-based forecasts"),
    ("FA", "Financial Analysis", "Yahoo Finance", "Financial statements, ratios and company profile"),
    ("DS", "Document Search & Analytics", "User PDFs · SEC EDGAR · official links", "Document indexing, search and annotations"),
    ("MODL", "Company Financials", "Yahoo Finance · manual broker inputs", "Consensus estimates and broker model matrix"),
    ("RV", "Relative Valuation", "Yahoo Finance · peer selection", "Peer multiples, ownership, credit and ESG"),
    ("EQRV", "Equity Relative Valuation", "Yahoo Finance · peer selection", "Premium/discount and historical relative valuation"),
]

SOURCES = [
    ("Yahoo Finance", "Market prices, company financials and analyst estimates", "Third-party feed; availability and field coverage vary"),
    ("FRED", "US macroeconomic time series", "API key optional; free graph endpoint used otherwise"),
    ("World Bank", "Cross-country annual development indicators", "Annual frequency; publication lag applies"),
    ("IMF DataMapper / WEO", "Macro indicators and official projections", "Forecast values must be distinguished from actuals"),
    ("BPS WebAPI", "Official Indonesian statistics", "API key required; variable/domain mapping required"),
    ("SEC EDGAR", "US issuer filings", "Coverage depends on query and filing availability"),
    ("Manual CSV / PDF", "User-provided estimates, consensus and research documents", "Requires source, date and analyst/provenance checks"),
]

WORKFLOWS = [
    ("Data Governance", "Freshness, provenance, actual/estimate labels and manual cross-source reconciliation"),
    ("Investment Intelligence", "DCF sensitivity, scenario valuation, forecast error metrics and model comparison"),
    ("Portfolio Intelligence", "Exposure, concentration, drawdown, stress tests and indicative risk attribution"),
    ("Permanent Workspace", "PostgreSQL watchlist, thesis, documents, analysis history and audit trail"),
    ("Institutional Reporting", "Executive PDF, spreadsheet export and model-version fingerprints"),
]

def module_frame():
    return pd.DataFrame(MODULES, columns=["Module", "Name", "Primary sources", "Coverage"])

def source_frame():
    return pd.DataFrame(SOURCES, columns=["Source", "Use", "Validation notes"])

def classify_log(messages):
    rows = []
    for i, msg in enumerate(messages[-200:], 1):
        s = str(msg)
        rows.append({"#": i, "Severity": "WARNING", "Message": s[:500]})
    return pd.DataFrame(rows, columns=["#", "Severity", "Message"])
