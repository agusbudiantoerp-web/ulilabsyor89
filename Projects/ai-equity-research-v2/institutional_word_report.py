"""Institutional-style Word renderer for existing Equity Research engine outputs.

This module is presentation-only. It consumes the existing engine result dictionaries and
never recalculates market data, fundamentals, DCF, RIM, or scenario valuations.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from math import isfinite
from typing import Any

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


GREEN = "237A57"
DARK = "172B25"
PALE = "EAF2ED"
GREY = "66736D"
LIGHT = "F3F5F4"
WHITE = "FFFFFF"


def _text(value: Any, default: str = "Not supplied") -> str:
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
    except (TypeError, ValueError):
        pass
    if isinstance(value, float):
        if not isfinite(value):
            return default
        return f"{value:,.2f}"
    return str(value)


def _shade(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def _set_cell_text(cell, value: Any, *, bold=False, color=DARK, size=8):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(_text(value))
    run.bold = bold
    run.font.name = "Aptos"
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _table(doc, headers, rows, widths=None, font_size=8):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, header in enumerate(headers):
        _set_cell_text(table.rows[0].cells[i], header, bold=True, color=WHITE, size=font_size)
        _shade(table.rows[0].cells[i], DARK)
    for row_idx, row in enumerate(rows):
        cells = table.add_row().cells
        for i, value in enumerate(row[:len(headers)]):
            _set_cell_text(cells[i], value, size=font_size)
            if row_idx % 2 == 1:
                _shade(cells[i], LIGHT)
    if widths:
        for row in table.rows:
            for idx, width in enumerate(widths):
                row.cells[idx].width = Inches(width)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def _heading(doc, title, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level == 1 else 6)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(title.upper() if level == 1 else title)
    r.bold = True
    r.font.name = "Aptos Display"
    r.font.size = Pt(14 if level == 1 else 10)
    r.font.color.rgb = RGBColor.from_string(GREEN if level == 1 else DARK)
    return p


def _body(doc, text, *, italic=False, color=DARK, size=9):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.08
    r = p.add_run(_text(text))
    r.italic = italic
    r.font.name = "Aptos"
    r.font.size = Pt(size)
    r.font.color.rgb = RGBColor.from_string(color)
    return p


def _add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("AI EQUITY RESEARCH  |  ")
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor.from_string(GREY)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    paragraph._p.append(fld)


def _add_price_chart(doc, history):
    if not isinstance(history, pd.DataFrame) or history.empty or "Close" not in history:
        _body(doc, "Price history chart unavailable: engine did not return a usable Close series.", italic=True, color=GREY)
        return
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        frame = history.copy()
        x = frame["Date"] if "Date" in frame.columns else frame.index
        y = pd.to_numeric(frame["Close"], errors="coerce")
        valid = y.notna()
        if not valid.any():
            raise ValueError("No numeric closing prices")
        fig, ax = plt.subplots(figsize=(8.2, 2.5))
        ax.plot(pd.to_datetime(x[valid], errors="coerce"), y[valid], linewidth=1.6)
        ax.set_title("Historical share price", loc="left", fontsize=10, color="#" + DARK)
        ax.grid(True, alpha=0.2)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=7)
        fig.tight_layout()
        image = BytesIO()
        fig.savefig(image, format="png", dpi=160, bbox_inches="tight")
        plt.close(fig)
        image.seek(0)
        doc.add_picture(image, width=Inches(6.6))
    except Exception as exc:
        _body(doc, f"Price chart could not be rendered ({type(exc).__name__}); source history remains in the engine output.", italic=True, color=GREY)


def _records(frame):
    if isinstance(frame, pd.DataFrame):
        return frame.fillna("").to_dict("records")
    if isinstance(frame, list):
        return frame
    return []


def make_institutional_word_report(
    data: dict,
    dcf: dict | None = None,
    multistage_dcf: dict | None = None,
    scenario_result: dict | None = None,
    bank_valuation: dict | None = None,
) -> bytes:
    """Render an institutional research document from already-computed engine outputs."""
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.top_margin, section.bottom_margin = Inches(.62), Inches(.62)
    section.left_margin, section.right_margin = Inches(.68), Inches(.68)

    normal = doc.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(9)
    normal.font.color.rgb = RGBColor.from_string(DARK)

    header = section.header.paragraphs[0]
    header.text = "INTEGRATED INVESTMENT INTELLIGENCE  /  EQUITY RESEARCH"
    header.runs[0].bold = True
    header.runs[0].font.size = Pt(8)
    header.runs[0].font.color.rgb = RGBColor.from_string(GREEN)
    _add_page_number(section.footer.paragraphs[0])

    company = _text(data.get("company"))
    ticker = _text(data.get("ticker"))
    currency = _text(data.get("currency"))
    bank = bool(bank_valuation and (bank_valuation.get("available") or "bank" in str(data.get("industry", "")).lower()))

    # Cover / investment snapshot
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(42)
    r = p.add_run("EQUITY RESEARCH")
    r.bold = True
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor.from_string(GREEN)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(company)
    r.bold = True
    r.font.name = "Aptos Display"
    r.font.size = Pt(29)
    r.font.color.rgb = RGBColor.from_string(DARK)
    p = doc.add_paragraph()
    r = p.add_run(f"{ticker}  |  {data.get('exchange', data.get('market', 'Exchange not supplied'))}  |  {data.get('sector', 'Sector not supplied')}  |  {data.get('industry', 'Industry not supplied')}")
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor.from_string(GREY)
    _body(doc, f"Research date (UTC): {_text(data.get('as_of'))}    •    Price date: {_text(data.get('latest_price_date'))}", color=GREY, size=8)

    snapshot_rows = [
        ("Last price", f"{_text(data.get('price'))} {currency}"),
        ("Daily change", f"{_text(data.get('change_pct'))}%"),
        ("Period return", f"{_text(data.get('period_return_pct'))}%"),
        ("Trend", _text(data.get("trend"))),
        ("RSI (14)", _text(data.get("rsi14"))),
        ("Annualized volatility", f"{_text(data.get('annualized_volatility_pct'))}%"),
    ]
    if bank and bank_valuation.get("available"):
        snapshot_rows += [
            ("Valuation method", _text(bank_valuation.get("method"))),
            ("Intrinsic value / share", f"{_text(bank_valuation.get('intrinsic_value_per_share'))} {_text(bank_valuation.get('currency'))}"),
            ("Upside / downside", f"{_text(bank_valuation.get('upside_downside_pct'))}%"),
            ("Data quality", _text(bank_valuation.get("data_quality_status"))),
        ]
    elif dcf and dcf.get("available"):
        snapshot_rows += [
            ("DCF intrinsic value / share", f"{_text(dcf.get('intrinsic_value_per_share'))} {_text(dcf.get('display_currency'))}"),
        ]
    elif multistage_dcf and multistage_dcf.get("available"):
        snapshot_rows += [
            ("Multi-stage value / share", f"{_text(multistage_dcf.get('intrinsic_value_per_share'))} {_text(multistage_dcf.get('quote_currency'))}"),
            ("Review status", _text(multistage_dcf.get("review_status"))),
        ]
    _heading(doc, "Investment snapshot")
    _table(doc, ["Key indicator", "Engine output"], snapshot_rows, widths=[2.2, 4.3], font_size=9)
    _body(doc, "This report is a presentation of the existing AI Equity Research engine outputs. No independent valuation recalculation is performed by this document renderer.", italic=True, color=GREY, size=8)
    doc.add_page_break()

    _heading(doc, "Executive summary")
    _body(doc, f"{company} ({ticker}) is classified in {data.get('sector', 'an unclassified sector')} / {data.get('industry', 'an unclassified industry')}. The latest available market price is {_text(data.get('price'))} {currency}, dated {_text(data.get('latest_price_date'))}.")
    summary_metrics = []
    for key, value in (data.get("ratios") or {}).items():
        summary_metrics.append((key, _text(value)))
    if summary_metrics:
        _table(doc, ["Fundamental indicator", "Reported engine value"], summary_metrics, widths=[3.0, 3.5])
    else:
        _body(doc, "Fundamental ratios were not returned by the engine for this run.")

    _heading(doc, "Business and market profile")
    _table(doc, ["Company profile", "Engine metadata"], [
        ("Company", company), ("Ticker", ticker), ("Sector", _text(data.get("sector"))),
        ("Industry", _text(data.get("industry"))), ("Quote currency", currency),
        ("Financial currency", _text(data.get("financial_currency"))),
        ("Data source", _text(data.get("data_source"))),
    ], widths=[2.2, 4.3])
    _heading(doc, "Share price performance", 2)
    _add_price_chart(doc, data.get("history"))
    _body(doc, f"Price history period: {_text(data.get('period_return_pct'))}% total return over the selected engine lookback. SMA20: {_text(data.get('sma20'))}; SMA50: {_text(data.get('sma50'))}; SMA200: {_text(data.get('sma200'))}; RSI14: {_text(data.get('rsi14'))}.")
    doc.add_page_break()

    _heading(doc, "Financial analysis and data quality")
    periods = [
        ("Latest price", data.get("latest_price_date")),
        ("Income statement", data.get("latest_financial_period")),
        ("Balance sheet", data.get("latest_balance_period")),
        ("Cash flow statement", data.get("latest_cashflow_period")),
    ]
    _table(doc, ["Dataset", "Latest period returned"], periods)
    warnings = data.get("data_quality_warnings") or []
    if warnings:
        for warning in warnings:
            _body(doc, f"• {_text(warning)}", color="9A5B16")
    else:
        _body(doc, _text(data.get("data_quality_note"), "No automated data-quality note was supplied; independent source verification remains necessary."), italic=True, color=GREY)
    _heading(doc, "Historical price chart", 2)
    _add_price_chart(doc, data.get("history"))

    if bank:
        _heading(doc, "Bank valuation | residual income model")
        if bank_valuation and bank_valuation.get("available"):
            bank_rows = [
                ("Method", bank_valuation.get("method")),
                ("Intrinsic value / share", bank_valuation.get("intrinsic_value_per_share")),
                ("Current price", bank_valuation.get("current_price")),
                ("Upside / downside (%)", bank_valuation.get("upside_downside_pct")),
                ("Book value / share", bank_valuation.get("book_value_per_share")),
                ("Current P/B", bank_valuation.get("current_pb")),
                ("Implied P/B", bank_valuation.get("implied_pb")),
                ("ROE source", bank_valuation.get("roe_source")),
                ("Data quality status", bank_valuation.get("data_quality_status")),
            ]
            _table(doc, ["RIM output", "Value"], bank_rows)
            forecast = _records(bank_valuation.get("forecast"))
            if forecast:
                _heading(doc, "Residual income forecast", 2)
                _table(doc, list(forecast[0].keys()), [list(row.values()) for row in forecast], font_size=7)
            scenarios = _records(bank_valuation.get("scenarios"))
            if scenarios:
                _heading(doc, "Bear / base / bull bank scenarios", 2)
                _table(doc, list(scenarios[0].keys()), [list(row.values()) for row in scenarios], font_size=7)
            sensitivity = _records(bank_valuation.get("sensitivity"))
            if sensitivity:
                _heading(doc, "ROE and cost-of-equity sensitivity", 2)
                _table(doc, list(sensitivity[0].keys()), [list(row.values()) for row in sensitivity], font_size=7)
            quality = bank_valuation.get("data_quality") or {}
            metrics = [(k, v) for k, v in (quality.get("metrics") or {}).items()]
            if metrics:
                _heading(doc, "Operating and regulatory ratios", 2)
                _table(doc, ["Indicator", "Reported value"], metrics)
            checks = quality.get("checks") or []
            if checks:
                _heading(doc, "Data consistency checks", 2)
                _table(doc, list(checks[0].keys()), [list(row.values()) for row in checks], font_size=7)
            for warning in bank_valuation.get("warnings") or quality.get("notes") or []:
                _body(doc, f"Review required: {_text(warning)}", color="9A5B16")
        else:
            _body(doc, f"Bank RIM unavailable: {_text((bank_valuation or {}).get('reason'))}. Status: {_text((bank_valuation or {}).get('data_quality_status'), 'INSUFFICIENT DATA')}. No FCFF DCF is substituted.", color="9A5B16")
    else:
        _heading(doc, "Discounted cash flow valuation")
        if dcf and dcf.get("available"):
            rows = [(k.replace("_", " ").title(), v) for k, v in dcf.items() if k in {
                "enterprise_value", "pv_forecast", "terminal_value", "pv_terminal_value",
                "total_debt", "cash", "net_debt", "equity_value", "shares_outstanding",
                "intrinsic_value_per_share", "currency", "display_currency", "fx_rate",
                "fx_source_date"
            }]
            _table(doc, ["DCF metric", "Engine output"], rows)
            assumptions = dcf.get("assumptions") or {}
            if assumptions:
                _heading(doc, "DCF model assumptions", 2)
                _table(doc, ["Assumption", "Engine setting"], [(k.replace("_", " ").title(), v) for k, v in assumptions.items()])
            _body(doc, f"PV terminal value as share of enterprise value: {_text(dcf.get('terminal_value_share_pct'))}%.", italic=True, color=GREY, size=8)
            forecast = _records(dcf.get("forecast"))
            if forecast:
                _heading(doc, "FCFF forecast", 2)
                _table(doc, list(forecast[0].keys()), [list(row.values()) for row in forecast], font_size=7)
            for warning in [dcf.get("warning")] + list(dcf.get("model_warnings") or []):
                if warning:
                    _body(doc, f"Model note: {_text(warning)}", color="9A5B16")
        else:
            _body(doc, f"DCF unavailable: {_text((dcf or {}).get('reason'), 'Not calculated')}.", color="9A5B16")

        if multistage_dcf and multistage_dcf.get("available"):
            _heading(doc, "Multi-stage DCF valuation")
            keys = ("enterprise_value", "equity_value", "net_debt", "pv_fcff", "pv_terminal",
                    "intrinsic_value_per_share", "current_price", "upside_downside_pct",
                    "financial_currency", "quote_currency", "fx_rate_applied", "fx_source_date",
                    "ebitda_source", "ebitda_used", "review_status")
            _table(doc, ["Multi-stage metric", "Engine output"], [(k.replace("_", " ").title(), multistage_dcf.get(k)) for k in keys if k in multistage_dcf])
            forecast = _records(multistage_dcf.get("forecast"))
            if forecast:
                _heading(doc, "Multi-stage forecast", 2)
                _table(doc, list(forecast[0].keys()), [list(row.values()) for row in forecast], font_size=7)
            for warning in list(multistage_dcf.get("warnings") or []) + list(multistage_dcf.get("data_quality_warnings") or []) + list(multistage_dcf.get("model_warnings") or []):
                _body(doc, f"Review: {_text(warning)}", color="9A5B16")

    if scenario_result and scenario_result.get("available"):
        _heading(doc, "Scenario valuation | bear / base / bull")
        result_rows = []
        for name, result in (scenario_result.get("results") or {}).items():
            result_rows.append((name, "Available" if result.get("available") else "Not available",
                                result.get("intrinsic_value_per_share"), result.get("upside_downside_pct"),
                                result.get("reason")))
        if result_rows:
            _table(doc, ["Scenario", "Status", "Value / share", "Upside / downside", "Notes"], result_rows, font_size=7)
        operating = scenario_result.get("operating_sensitivity") or {}
        growths = operating.get("revenue_growth_values") or []
        matrix_rows = []
        for row in operating.get("sensitivity") or []:
            vals = [cell.get("value_per_share") if cell.get("available") else "N/M" for cell in row.get("values", [])]
            matrix_rows.append([row.get("ebitda_margin")] + vals)
        if matrix_rows:
            _heading(doc, "Operating sensitivity | margin versus revenue growth", 2)
            _table(doc, ["EBITDA margin"] + [f"Growth {g}" for g in growths], matrix_rows, font_size=7)
        for scenario_name, result in (scenario_result.get("results") or {}).items():
            for warning in result.get("model_warnings") or []:
                _body(doc, f"{scenario_name} review: {_text(warning)}", color="9A5B16")

    if scenario_result and scenario_result.get("available"):
        sensitivity = scenario_result.get("sensitivity") or {}
        if sensitivity.get("available"):
            _heading(doc, "WACC and terminal-growth sensitivity", 2)
            growth_values = sensitivity.get("terminal_growth_values") or []
            sensitivity_rows = []
            for row in sensitivity.get("sensitivity") or []:
                sensitivity_rows.append([row.get("wacc")] + [cell.get("value_per_share") if cell.get("available") else "N/M" for cell in row.get("values", [])])
            if sensitivity_rows:
                _table(doc, ["WACC"] + [f"Terminal growth {g:.1%}" for g in growth_values], sensitivity_rows, font_size=7)
            _body(doc, _text(sensitivity.get("note")), italic=True, color=GREY, size=8)

    context = (scenario_result or {}).get("research_context") or {}
    _heading(doc, "Industry context and competitive position")
    _body(doc, f"Sector classification: {_text(data.get('sector'))}. Industry classification: {_text(data.get('industry'))}.")
    _body(doc, "Industry structure, market share, peer benchmarking, competitive moat and management assessment were not supplied as structured outputs by the existing engine. No peer facts or competitive claims are invented in this report.", italic=True, color=GREY, size=8)
    _heading(doc, "Investment thesis, catalysts and risks")
    _body(doc, f"Analyst catalysts: {_text(context.get('catalysts'), 'Not supplied by the existing engine / analyst input')}")
    _body(doc, f"Key risks: {_text(context.get('risks'), 'Not supplied by the existing engine / analyst input')}")
    _body(doc, f"Analyst note: {_text(context.get('analyst_note'), 'No analyst note supplied')}")
    _heading(doc, "Risk assessment")
    risks = context.get("risks")
    _body(doc, _text(risks, "No analyst-entered risk register was supplied. Company-specific risk probability and impact remain unassessed."))
    _body(doc, "A quantified probability-impact risk matrix was not returned by the existing engine; this report does not fabricate risk scores.", italic=True, color=GREY, size=8)
    _heading(doc, "ESG assessment")
    _body(doc, "Environmental, social and governance scores, controversies, emissions metrics and governance indicators were not supplied by the existing engine for this report run. ESG status: NOT ASSESSED.", italic=True, color=GREY, size=8)
    _heading(doc, "Sources, methodology and disclosures")
    source_rows = [
        ("Market data provider", _text(data.get("data_source"))),
        ("Price observation date", _text(data.get("latest_price_date"))),
        ("Income statement period", _text(data.get("latest_financial_period"))),
        ("Balance sheet period", _text(data.get("latest_balance_period"))),
        ("Cash flow period", _text(data.get("latest_cashflow_period"))),
        ("Report generated (UTC)", _text(data.get("as_of"))),
    ]
    _table(doc, ["Source / metadata", "Value"], source_rows)
    for key, value in ((scenario_result or {}).get("source_metadata") or {}).items():
        _body(doc, f"{key}: {_text(value)}", size=8)
    _body(doc, "Methodology: all financial metrics and valuation outputs in this document are passed through from the existing AI Equity Research engine. This Word renderer formats those outputs only; it does not recalculate or override model assumptions.", size=8)
    _body(doc, "Important disclosure: this document is for research and information purposes only and is not investment advice, an offer, or a solicitation. Data may be delayed, incomplete, or provider-derived. Verify issuer filings, reporting periods, assumptions, and data quality before making an investment decision.", italic=True, color=GREY, size=8)
    doc.add_page_break()
    _heading(doc, "Appendix | valuation terminology")
    glossary = [
        ("Enterprise value (EV)", "Value of operating assets attributable to debt and equity capital providers."),
        ("Equity value", "Residual value attributable to common equity after relevant claims and adjustments."),
        ("FCFF", "Free cash flow to the firm; cash flow available to debt and equity providers."),
        ("WACC", "Weighted average cost of capital used as a discount rate in enterprise DCF."),
        ("Terminal value", "Estimated value beyond the explicit forecast horizon."),
        ("Residual income", "Net income in excess of the required return on beginning book equity."),
        ("Cost of equity", "Required return demanded by common equity investors."),
        ("RIM", "Residual Income Model; equity valuation based on book value plus discounted residual income."),
    ]
    _table(doc, ["Term", "Definition"], glossary, widths=[1.7, 4.8], font_size=8)
    _body(doc, "Appendix note: glossary definitions are general methodology descriptions, not company-specific findings.", italic=True, color=GREY, size=8)

    output = BytesIO()
    doc.save(output)
    return output.getvalue()
