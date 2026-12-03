from io import BytesIO

import pandas as pd
from docx import Document

from institutional_word_report import make_institutional_word_report


def _sample_data(industry="Semiconductors"):
    history = pd.DataFrame(
        {
            "Date": ["2026-11-30", "2026-12-01", "2026-12-02"],
            "Open": [100.0, 102.0, 103.0],
            "High": [103.0, 105.0, 106.0],
            "Low": [99.0, 101.0, 102.0],
            "Close": [102.0, 104.0, 105.0],
            "Volume": [1000, 1200, 1400],
        }
    )
    return {
        "ticker": "TEST",
        "company": "Example Technology Inc.",
        "market": "US",
        "exchange": "NASDAQ",
        "sector": "Technology",
        "industry": industry,
        "currency": "USD",
        "quote_currency": "USD",
        "financial_currency": "USD",
        "as_of": "2026-12-03T00:00:00+00:00",
        "latest_price_date": "2026-12-02",
        "latest_financial_period": "2026-09-30",
        "latest_balance_period": "2026-09-30",
        "latest_cashflow_period": "2026-09-30",
        "price": 105.0,
        "change_pct": 0.96,
        "period_return_pct": 5.0,
        "sma20": 101.0,
        "sma50": 98.0,
        "sma200": 90.0,
        "rsi14": 58.0,
        "annualized_volatility_pct": 24.0,
        "trend": "Bullish",
        "ratios": {"Revenue": 1000000, "Net income": 150000},
        "history": history,
        "data_source": "Synthetic test fixture only",
        "data_quality_warnings": [],
        "data_quality_note": "Synthetic fixture; not issuer data.",
    }


def test_word_report_generates_valid_docx_for_non_bank():
    payload = make_institutional_word_report(_sample_data())
    assert isinstance(payload, bytes)
    assert payload[:2] == b"PK"

    document = Document(BytesIO(payload))
    text = "\\n".join(p.text for p in document.paragraphs)
    table_text = "\\n".join(
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    )
    full_text = text + "\\n" + table_text

    assert "EQUITY RESEARCH" in full_text
    assert "EXECUTIVE SUMMARY" in full_text
    assert "INDUSTRY CONTEXT AND COMPETITIVE POSITION" in full_text
    assert "RISK ASSESSMENT" in full_text
    assert "ESG ASSESSMENT" in full_text
    assert "APPENDIX | VALUATION TERMINOLOGY" in full_text


def test_word_report_handles_bank_rim_unavailable_without_falling_back_to_dcf():
    data = _sample_data(industry="Banks - Regional")
    bank_result = {
        "available": False,
        "reason": "Official bank metrics not supplied",
        "data_quality_status": "INSUFFICIENT DATA",
    }

    payload = make_institutional_word_report(
        data,
        dcf={"available": False, "reason": "DCF is not appropriate for banks"},
        bank_valuation=bank_result,
    )
    document = Document(BytesIO(payload))
    full_text = "\\n".join(p.text for p in document.paragraphs)
    full_text += "\\n" + "\\n".join(
        cell.text
        for table in document.tables
        for row in table.rows
        for cell in row.cells
    )

    assert "BANK VALUATION | RESIDUAL INCOME MODEL" in full_text
    assert "INSUFFICIENT DATA" in full_text
    assert "No FCFF DCF is substituted" in full_text
