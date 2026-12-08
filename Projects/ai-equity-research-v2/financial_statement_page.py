"""Streamlit UI for bilingual PDF financial statement analysis."""
from io import BytesIO
import pandas as pd
import streamlit as st

from financial_statement_analyzer import (
    DISPLAY_NAMES, analyze_financial_statements, extract_financial_statements_pdf,
)
from security_controls import require_permission, record_audit_event
from financial_statement_bridge import build_equity_review_packet
from financial_statement_comparison import compare_financial_statement_periods
from financial_statement_quality import assess_earnings_quality, analyze_earnings_quality_history
from financial_statement_sector import build_sector_quality_context, SECTOR_GUIDANCE, validate_sector_metric_entry, append_sector_metric_entry
from banking_financial_quality import assess_banking_metrics
from mining_energy_financial_quality import assess_mining_energy_metrics
from insurance_financial_quality import assess_insurance_metrics
from property_financial_quality import assess_property_metrics
from manufacturing_financial_quality import assess_manufacturing_metrics
from energy_financial_quality import assess_energy_metrics
from multi_sector_financial_dashboard import build_multi_sector_financial_dashboard


def _export_excel(result, analysis):
    output = BytesIO()
    metrics = []
    for key, item in result["metrics"].items():
        metrics.append({
            "Field": DISPLAY_NAMES.get(key, key), "Reported value": item["reported_value"],
            "Normalized value": item["normalized_value"], "Normalization": item["normalization_status"],
            "Page": item["page"], "Source line": item["source_line"],
            "Confidence": item["confidence"], "Method": item["extraction_method"],
        })
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame([{
            "Company": result.get("company"), "Ticker": result.get("ticker"),
            "Market": result.get("market"), "Period": result.get("reporting_period"),
            "Currency": result.get("currency"), "Unit": result.get("unit"),
            "Consolidated": result.get("consolidated"), "Status": result.get("status"),
            "Document SHA-256": result.get("document_sha256"),
        }]).to_excel(writer, sheet_name="Cover", index=False)
        pd.DataFrame(metrics).to_excel(writer, sheet_name="Extracted Statements", index=False)
        pd.DataFrame([{"Metric": key, "Value": value} for key, value in analysis["ratios"].items()]).to_excel(writer, sheet_name="Ratios", index=False)
        pd.DataFrame(analysis["accounting_checks"]).to_excel(writer, sheet_name="Accounting Checks", index=False)
        pd.DataFrame({"Missing fields": result["missing_fields"]}).to_excel(writer, sheet_name="Missing Fields", index=False)
        pd.DataFrame({"Review notes": result["notes"] + analysis["limitations"]}).to_excel(writer, sheet_name="Review Notes", index=False)
    return output.getvalue()


def _export_pdf(result, analysis):
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=32, leftMargin=32, topMargin=32, bottomMargin=32)
    styles = getSampleStyleSheet()
    title = f"{result.get('company') or 'Financial Statements'} ({result.get('ticker') or 'N/A'})"
    story = [
        Paragraph("AI Equity Research · Financial Statement Analysis", styles["Title"]),
        Paragraph(escape(title), styles["Heading2"]),
        Paragraph(escape(f"{result.get('market')} · {result.get('reporting_period')} · {result.get('currency')} · {result.get('unit')}"), styles["Normal"]),
        Paragraph("STATUS: REVIEW REQUIRED — extracted values are not verified.", styles["Heading2"]),
        Spacer(1, 10),
    ]
    rows = [["Financial line item", "Reported", "Normalized", "Page", "Source line"]]
    for key, item in result["metrics"].items():
        rows.append([DISPLAY_NAMES.get(key, key), str(item["reported_value"]), str(item["normalized_value"]), str(item["page"]), escape(item["source_line"][:120])])
    table = Table(rows, colWidths=[105, 55, 65, 30, 250], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#163447")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .3, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [Paragraph("Extracted statement lines", styles["Heading2"]), table, Spacer(1, 12)]
    ratio_rows = [["Ratio / check", "Value / status"]]
    ratio_rows.extend([[key, str(value)] for key, value in analysis["ratios"].items()])
    ratio_rows.extend([[item["check"], item["status"]] for item in analysis["accounting_checks"]])
    ratio_table = Table(ratio_rows, colWidths=[260, 245], repeatRows=1)
    ratio_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#163447")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .3, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [Paragraph("Ratios and accounting checks", styles["Heading2"]), ratio_table, Spacer(1, 10)]
    story.append(Paragraph("Document SHA-256: " + result["document_sha256"], styles["BodyText"]))
    for note in result["notes"] + analysis["limitations"]:
        story.append(Paragraph("• " + escape(note), styles["BodyText"]))
    doc.build(story)
    return output.getvalue()




def _export_quality_assessment_excel(quality):
    output = BytesIO()
    indicator_rows, evidence_rows = [], []
    for item in quality.get("indicators") or []:
        indicator_rows.append({
            "Indicator": item.get("indicator"), "Value": item.get("value"),
            "Unit": item.get("unit"), "Score": item.get("score"),
            "Weight (%)": item.get("weight"), "Interpretation": item.get("interpretation"),
        })
        for evidence in item.get("evidence") or []:
            evidence_rows.append({"Indicator": item.get("indicator"), **evidence})
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame([{
            "Ticker": quality.get("ticker"), "Reporting period": quality.get("reporting_period"),
            "Comparison period": quality.get("prior_period"), "Quality score": quality.get("score"),
            "Coverage (%)": quality.get("coverage_pct"), "Rating": quality.get("rating"),
            "Sector": (quality.get("sector_context") or {}).get("sector"),
            "Sector scoring": (quality.get("sector_context") or {}).get("scoring_status"),
            "Sector caution": (quality.get("sector_context") or {}).get("caution"),
            "Status": quality.get("status"),
            "Current PDF SHA-256": quality.get("current_document_sha256"),
            "Prior PDF SHA-256": quality.get("prior_document_sha256"),
        }]).to_excel(writer, sheet_name="Assessment", index=False)
        pd.DataFrame(indicator_rows).to_excel(writer, sheet_name="Indicators", index=False)
        pd.DataFrame(evidence_rows).to_excel(writer, sheet_name="Source Evidence", index=False)
        pd.DataFrame({"Risk flags": quality.get("risk_flags") or ["No risk flags from available indicators"]}).to_excel(writer, sheet_name="Risk Flags", index=False)
        pd.DataFrame({"Methodology limitations": quality.get("limitations") or []}).to_excel(writer, sheet_name="Limitations", index=False)
        pd.DataFrame(quality.get("sector_metrics") or [], columns=[
            "sector", "metric", "value", "unit", "source_page", "source_line",
            "document_sha256", "page_count", "status",
        ]).to_excel(writer, sheet_name="Sector Metrics Review", index=False)
    return output.getvalue()


def _export_quality_assessment_pdf(quality):
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=30, leftMargin=30, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    score = quality.get("score")
    score_label = f"{score:.2f}/100" if isinstance(score, (int, float)) else "N/A"
    story = [
        Paragraph("AI Equity Research · Earnings Quality Assessment", styles["Title"]),
        Paragraph(escape(f"{quality.get('ticker') or 'N/A'} · {quality.get('reporting_period') or 'Period not specified'}"), styles["Heading2"]),
        Paragraph(escape(f"Score: {score_label} · Coverage: {quality.get('coverage_pct', 0):.2f}% · {quality.get('rating', 'INSUFFICIENT DATA')}"), styles["Normal"]),
        Paragraph(escape(f"Sector: {(quality.get('sector_context') or {}).get('sector', 'Not specified')} · {(quality.get('sector_context') or {}).get('scoring_status', 'Base score unadjusted')}"), styles["Normal"]),
        Paragraph(escape((quality.get("sector_context") or {}).get("caution", "")), styles["BodyText"]),
        Paragraph("ANALYTICAL SCREEN — REVIEW REQUIRED · Not an audit opinion or investment recommendation.", styles["Heading2"]),
        Spacer(1, 10),
    ]
    rows = [["Indicator", "Value", "Unit", "Score", "Weight (%)", "Interpretation"]]
    for item in quality.get("indicators") or []:
        rows.append([
            escape(str(item.get("indicator", ""))), str(item.get("value")),
            escape(str(item.get("unit", ""))), str(item.get("score")),
            str(item.get("weight")), escape(str(item.get("interpretation", ""))),
        ])
    table = Table(rows, colWidths=[125, 55, 105, 45, 55, 340], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#163447")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .3, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [table, Spacer(1, 12), Paragraph("Risk flags", styles["Heading2"])]
    for flag in quality.get("risk_flags") or ["No risk flags from available indicators; this does not establish that the statement is risk-free."]:
        story.append(Paragraph("• " + escape(str(flag)), styles["BodyText"]))
    story.append(Paragraph("Source evidence", styles["Heading2"]))
    for item in quality.get("indicators") or []:
        story.append(Paragraph("<b>" + escape(str(item.get("indicator", ""))) + "</b>", styles["BodyText"]))
        for evidence in item.get("evidence") or []:
            line = (
                f"Field: {evidence.get('field')} · Reported: {evidence.get('reported_value')} · "
                f"Page: {evidence.get('page')} · Confidence: {evidence.get('confidence')} · "
                f"Method: {evidence.get('extraction_method')} · Source: {evidence.get('source_line')}"
            )
            story.append(Paragraph(escape(line), styles["BodyText"]))
    sector_metrics = quality.get("sector_metrics") or []
    story.append(Paragraph("Sector-specific metrics — analyst input, not verified", styles["Heading2"]))
    if sector_metrics:
        sector_rows = [["Metric", "Value", "Unit", "Page", "Source reference", "Review status"]]
        for item in sector_metrics:
            sector_rows.append([
                escape(str(item.get("metric", ""))),
                escape(str(item.get("value", ""))),
                escape(str(item.get("unit", ""))),
                escape(str(item.get("source_page", ""))),
                escape(str(item.get("source_line", ""))),
                escape(str(item.get("status", "REVIEW REQUIRED — NOT VERIFIED"))),
            ])
        sector_table = Table(sector_rows, colWidths=[105, 45, 65, 30, 300, 125], repeatRows=1)
        sector_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#163447")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), .3, colors.grey),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(sector_table)
    else:
        story.append(Paragraph("No additional sector metrics were recorded.", styles["BodyText"]))
    story.append(Paragraph("Methodology and limitations", styles["Heading2"]))
    for note in quality.get("limitations") or []:
        story.append(Paragraph("• " + escape(str(note)), styles["BodyText"]))
    story.append(Paragraph("Current PDF SHA-256: " + escape(str(quality.get("current_document_sha256") or "")), styles["BodyText"]))
    doc.build(story)
    return output.getvalue()


def _export_quality_history_excel(history):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(history.get("rows") or []).to_excel(writer, sheet_name="Period Trend", index=False)
        indicator_rows, evidence_rows = [], []
        for assessment in history.get("assessments") or []:
            for indicator in assessment.get("indicators") or []:
                indicator_rows.append({
                    "Period": assessment.get("reporting_period"),
                    "Indicator": indicator.get("indicator"), "Value": indicator.get("value"),
                    "Unit": indicator.get("unit"), "Score": indicator.get("score"),
                    "Weight (%)": indicator.get("weight"), "Interpretation": indicator.get("interpretation"),
                })
                for evidence in indicator.get("evidence") or []:
                    evidence_rows.append({"Period": assessment.get("reporting_period"), "Indicator": indicator.get("indicator"), **evidence})
        pd.DataFrame(indicator_rows).to_excel(writer, sheet_name="Indicator Detail", index=False)
        pd.DataFrame(evidence_rows).to_excel(writer, sheet_name="Source Evidence", index=False)
        pd.DataFrame({"Methodology limitations": history.get("limitations") or []}).to_excel(writer, sheet_name="Limitations", index=False)
    return output.getvalue()


def _export_quality_history_pdf(history):
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=28, leftMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("AI Equity Research · Multi-period Earnings Quality", styles["Title"]),
        Paragraph(escape("Ticker: " + str(history.get("ticker") or "N/A") + " · Periods: " + str(history.get("period_count"))), styles["Heading2"]),
        Paragraph("ANALYTICAL SCREEN — REVIEW REQUIRED · Period order supplied by analyst (oldest to newest).", styles["Normal"]),
        Spacer(1, 10),
    ]
    rows = [["Period", "Score", "Coverage", "Rating", "Cash conversion", "Accrual proxy", "Margin Δ (pp)"]]
    for item in history.get("rows") or []:
        rows.append([
            str(item.get("Period")), str(item.get("Quality score")), str(item.get("Coverage (%)")),
            str(item.get("Rating")), str(item.get("Operating cash flow / net income (x)")),
            str(item.get("Accrual intensity proxy")), str(item.get("Net margin change (pp)")),
        ])
    table = Table(rows, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#163447")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), .3, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 7), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [table, Spacer(1, 12), Paragraph("Methodology and limitations", styles["Heading2"])]
    for note in history.get("limitations") or []:
        story.append(Paragraph("• " + escape(note), styles["BodyText"]))
    for item in history.get("rows") or []:
        if item.get("Risk flags"):
            story.append(Paragraph(escape(str(item.get("Period")) + ": " + str(item.get("Risk flags"))), styles["BodyText"]))
    doc.build(story)
    return output.getvalue()

def render_financial_statement_analyzer():
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    st.title("PDF Financial Statement Analyzer")
    st.caption("Indonesia (IDX) & United States (US) · Balance Sheet · Income Statement · Cash Flow")
    st.info(
        "Unggah laporan resmi tahunan/kuartalan. Sistem membaca teks PDF dan mencoba OCR untuk halaman scan. "
        "Semua angka hasil ekstraksi berstatus kandidat dan wajib diperiksa terhadap halaman asli."
    )
    # Keep the uploader outside the form so a completed upload triggers a
    # Streamlit rerun before the submit button's disabled state is evaluated.
    uploaded = st.file_uploader(
        "Upload financial statement PDF",
        type=["pdf"],
        accept_multiple_files=False,
        key="financial_statement_pdf_upload",
        help="Pilih satu file PDF laporan keuangan. Tombol Analyze PDF aktif setelah file terunggah.",
    )
    # Use ordinary Streamlit widgets and a regular button rather than a form.
    # This avoids form-submit state issues with an uploader outside the form.
    col1, col2, col3 = st.columns(3)
    with col1:
        market = st.selectbox("Market", ["IDX", "US"], format_func=lambda x: "Indonesia (IDX)" if x == "IDX" else "United States (US)")
        ticker = st.text_input("Ticker", placeholder="BBCA / ANTM / AAPL / MSFT")
    with col2:
        company = st.text_input("Company name")
        period = st.text_input("Reporting period", placeholder="FY2025 / 2026-09-30")
    with col3:
        currency = st.selectbox("Reporting currency", ["IDR", "USD", "Other / not stated"])
        unit = st.selectbox("Statement unit", ["As stated in report", "Units", "Thousands", "Millions", "Billions", "Rp juta", "Rp miliar", "USD thousands", "USD millions", "USD billions"])
    consolidated = st.checkbox("Consolidated financial statements", value=True)
    run = st.button("Analyze PDF", type="primary", key="financial_statement_analyze_pdf")
    if run and uploaded is None:
        st.warning("File PDF belum terbaca. Silakan pilih ulang file PDF pada komponen Upload financial statement PDF.")
    if run and uploaded is not None:
        try:
            payload = uploaded.getvalue()
            with st.spinner("Membaca PDF, mengekstrak tabel, dan memeriksa konsistensi..."):
                result = extract_financial_statements_pdf(
                    payload, company=company, ticker=ticker, market=market,
                    reporting_period=period, currency=currency, unit=unit,
                    consolidated=consolidated, enable_ocr=True,
                )
                analysis = analyze_financial_statements(result)
            st.session_state["financial_statement_analysis"] = {"result": result, "analysis": analysis}
            try:
                record_audit_event(
                    st.session_state.get("_auth_subject_id", ""),
                    st.session_state.get("_auth_role", ""),
                    "FINANCIAL_STATEMENT_PDF_ANALYZED", "financial_statement_analyzer",
                    ticker or company or "UNSPECIFIED",
                    details={"market": market, "period": period, "document_sha256": result["document_sha256"]},
                )
            except Exception:
                st.warning("Analisis selesai, tetapi audit event tidak berhasil dicatat.")
        except Exception as exc:
            st.error(f"PDF tidak dapat dianalisis: {exc}")
    saved = st.session_state.get("financial_statement_analysis")
    if not saved:
        st.caption("Hasil analisis akan tampil di sini setelah PDF diproses.")
        return
    result, analysis = saved["result"], saved["analysis"]
    st.warning("REVIEW REQUIRED · Hasil ekstraksi bukan data VERIFIED atau rekomendasi investasi.")
    st.caption(
        f"{result.get('company') or 'Company not specified'} · {result.get('ticker') or 'No ticker'} · "
        f"{result.get('market')} · {result.get('reporting_period') or 'Period not specified'} · "
        f"{result.get('currency')} · {result.get('unit')} · {result.get('page_count')} pages"
    )
    status_cols = st.columns(3)
    for col, (name, status) in zip(status_cols, result["statement_status"].items()):
        col.metric(name.replace("_", " ").title(), status)
    rows = [{
        "Financial line item": DISPLAY_NAMES.get(key, key),
        "Reported value": item["reported_value"],
        "Normalized value": item["normalized_value"], "Normalization": item["normalization_status"], "PDF page": item["page"],
        "Source text": item["source_line"], "Confidence": item["confidence"],
        "Method": item["extraction_method"],
    } for key, item in result["metrics"].items()]
    st.caption("Reported value mempertahankan angka PDF. Normalized value hanya dikalikan skala eksplisit (ribu/juta/miliar); tidak ada konversi mata uang.")
    st.subheader("Extracted financial statements")
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.error("Tidak ada baris laporan keuangan yang berhasil dikenali. Periksa kualitas PDF atau gunakan PDF berbasis teks.")
    st.subheader("PDF → Equity Research review handoff")
    st.caption(
        "Pilih angka yang sudah Anda cocokkan dengan halaman PDF asli. "
        "Angka yang dipilih akan dibawa ke Equity Research sebagai referensi analis; "
        "tidak menggantikan data Yahoo Finance dan tidak otomatis menjadi VERIFIED."
    )
    selected_fields = []
    metric_items = list(result.get("metrics", {}).items())
    if metric_items:
        approval_columns = st.columns(2)
        for index, (field, item) in enumerate(metric_items):
            with approval_columns[index % 2]:
                if st.checkbox(
                    f"{DISPLAY_NAMES.get(field, field)} · halaman {item.get('page', 'N/A')}",
                    value=False,
                    key=f"pdf_equity_approve_{result['document_sha256'][:10]}_{field}",
                    help="Centang hanya setelah memeriksa nilai, kolom periode, unit, dan halaman sumber.",
                ):
                    selected_fields.append(field)
        if st.button(
            "Simpan angka terpilih untuk Equity Research",
            type="primary",
            disabled=not selected_fields,
            key="save_pdf_equity_review_packet",
        ):
            try:
                packet = build_equity_review_packet(result, analysis, selected_fields)
                st.session_state["financial_statement_equity_review_packet"] = packet
                try:
                    record_audit_event(
                        st.session_state.get("_auth_subject_id", ""),
                        st.session_state.get("_auth_role", ""),
                        "PDF_FINANCIAL_VALUES_APPROVED_FOR_REVIEW",
                        "financial_statement_analyzer",
                        result.get("ticker") or result.get("company") or "UNSPECIFIED",
                        details={
                            "document_sha256": result["document_sha256"],
                            "approved_fields": sorted(selected_fields),
                        },
                    )
                except Exception:
                    st.warning("Packet tersimpan, tetapi audit event review tidak berhasil dicatat.")
                st.success(
                    f"{len(selected_fields)} angka disimpan sebagai referensi review. "
                    "Buka menu Equity Research untuk melihat sumbernya."
                )
            except Exception as exc:
                st.error(f"Packet review tidak dapat dibuat: {type(exc).__name__}: {exc}")
    else:
        st.info("Tidak ada kandidat angka yang dapat dipilih untuk handoff.")

    saved_packet = st.session_state.get("financial_statement_equity_review_packet") or {}
    if saved_packet.get("document_sha256") == result.get("document_sha256"):
        st.info(
            f"Review packet tersedia · {len(saved_packet.get('approved_fields') or {})} field · "
            f"{saved_packet.get('verification_status', 'REVIEW REQUIRED')}"
        )

    st.subheader("Comparative financial statements · YoY / QoQ")
    st.caption(
        "Unggah PDF periode pembanding untuk menghitung perubahan nominal, pertumbuhan, dan common-size. "
        "Sistem menolak perbandingan lintas ticker, mata uang, unit, atau basis konsolidasi yang berbeda."
    )
    prior_pdf = st.file_uploader(
        "Upload prior/comparable-period PDF", type=["pdf"],
        key="financial_statement_prior_pdf_upload",
        help="Contoh: FY2025 dibanding FY2026, atau Q3 2025 dibanding Q3 2026. Pastikan durasi dan basis laporan setara.",
    )
    prior_period = st.text_input(
        "Prior/comparable reporting period", placeholder="FY2024 / Q3 2025 / 2025-09-30",
        key="financial_statement_prior_period",
    )
    confirm_periods = st.checkbox(
        "Saya telah memastikan kedua periode sebanding (durasi fiskal, restatement, kebijakan akuntansi, dan basis laporan).",
        value=False, key="financial_statement_comparison_confirm",
    )
    if st.button("Run comparative analysis", disabled=prior_pdf is None, key="run_financial_statement_comparison"):
        try:
            prior_result = extract_financial_statements_pdf(
                prior_pdf.getvalue(), company=company, ticker=ticker, market=market,
                reporting_period=prior_period, currency=currency, unit=unit,
                consolidated=consolidated, enable_ocr=True,
            )
            comparison = compare_financial_statement_periods(
                result, prior_result, confirm_comparable=confirm_periods,
            )
            st.session_state["financial_statement_comparison"] = comparison
            record_audit_event(
                st.session_state.get("_auth_subject_id", ""),
                st.session_state.get("_auth_role", ""),
                "FINANCIAL_STATEMENT_PERIODS_COMPARED", "financial_statement_analyzer",
                ticker or company or "UNSPECIFIED",
                details={
                    "current_document_sha256": result["document_sha256"],
                    "prior_document_sha256": prior_result["document_sha256"],
                    "current_period": result.get("reporting_period"),
                    "prior_period": prior_result.get("reporting_period"),
                    "confirm_comparable": confirm_periods,
                },
            )
        except Exception as exc:
            st.error(f"Comparative analysis tidak dapat dijalankan: {type(exc).__name__}: {exc}")
    comparison = st.session_state.get("financial_statement_comparison") or {}
    if comparison and comparison.get("current_document_sha256") == result.get("document_sha256"):
        st.info(
            f"{comparison.get('ticker')} · {comparison.get('current_period')} vs {comparison.get('prior_period')} · "
            f"{comparison.get('comparison_status')}"
        )
        st.markdown("**Period change / growth**")
        st.dataframe(pd.DataFrame(comparison.get("change_rows") or []), use_container_width=True, hide_index=True)
        st.markdown("**Common-size analysis**")
        st.dataframe(pd.DataFrame(comparison.get("common_size_rows") or []), use_container_width=True, hide_index=True)
        with st.expander("Comparative analysis limitations"):
            for note in comparison.get("limitations") or []:
                st.write("- " + note)

    st.subheader("Financial Quality Scoring & Earnings Quality Detection")
    st.caption(
        "Menilai konversi laba ke kas, proxy intensitas akrual, tren net margin, dan konsistensi neraca. "
        "Skor hanya memakai indikator yang datanya tersedia; coverage menunjukkan bobot indikator yang berhasil dihitung."
    )
    sector_options = list(SECTOR_GUIDANCE)
    sector_default = st.selectbox(
        "Business sector for analyst interpretation", sector_options,
        key="financial_statement_quality_sector",
        help="Sector guidance adds a review checklist only; it does not change the numeric score.",
    )
    sector_context = build_sector_quality_context(sector_default)
    with st.expander("Sector-specific review framework", expanded=True):
        st.caption(sector_context["scoring_status"])
        st.markdown("**Priority review areas**")
        for item in sector_context["focus_areas"]:
            st.write("- " + item)
        st.markdown("**Additional metrics to verify from source reports**")
        st.write(" · ".join(sector_context["recommended_metrics"]))
        st.warning(sector_context["caution"])

    sector_metric_key = f"financial_sector_metrics_{result['document_sha256']}_{sector_default}"
    sector_metric_entries = st.session_state.setdefault(sector_metric_key, [])
    st.markdown("**Analyst-entered sector metrics with source traceability**")
    st.caption("Masukkan metrik tambahan dari laporan atau disclosure. Setiap entri wajib memiliki unit, halaman, dan kutipan sumber; semua entri tetap berstatus REVIEW REQUIRED.")
    with st.form("financial_sector_metric_entry_form", clear_on_submit=True):
        metric_name = st.selectbox("Sector metric", sector_context["recommended_metrics"])
        metric_value = st.number_input("Reported metric value", value=0.0, format="%.6f")
        metric_unit = st.text_input("Unit (e.g. %, USD/tonne, x)")
        source_page = st.number_input("PDF source page", min_value=1, value=1, step=1)
        source_line = st.text_input("Source line / disclosure reference")
        add_sector_metric = st.form_submit_button("Add sector metric for review")
    if add_sector_metric:
        try:
            entry = validate_sector_metric_entry(
                sector_default, metric_name, metric_value, metric_unit,
                int(source_page), source_line, result["document_sha256"],
                page_count=int(result.get("page_count") or 0),
            )
            record_audit_event(
                st.session_state.get("_auth_subject_id", ""),
                st.session_state.get("_auth_role", ""),
                "FINANCIAL_STATEMENT_SECTOR_METRIC_RECORDED",
                "financial_statement_analyzer",
                ticker or company or "UNSPECIFIED",
                details={
                    "sector": sector_default, "metric": metric_name,
                    "source_page": int(source_page),
                    "document_sha256": result["document_sha256"],
                },
            )
            sector_metric_entries = append_sector_metric_entry(sector_metric_entries, entry)
            st.session_state[sector_metric_key] = sector_metric_entries
            st.success("Metrik ditambahkan sebagai REVIEW REQUIRED — NOT VERIFIED.")
        except Exception as exc:
            st.error(f"Metrik sektoral tidak disimpan: {type(exc).__name__}: {exc}")
    if sector_metric_entries:
        st.dataframe(pd.DataFrame(sector_metric_entries), use_container_width=True, hide_index=True)
    else:
        st.info("Belum ada metrik sektoral tambahan yang dicatat untuk dokumen ini.")

    st.markdown("### Multi-Sector Financial Intelligence Dashboard")
    st.caption("Ringkasan coverage bukti metrik lintas sektor untuk dokumen aktif. Angka coverage bukan rating kesehatan perusahaan dan tidak digunakan untuk ranking antar-sektor.")
    dashboard_entries = {
        sector_name: st.session_state.get(
            f"financial_sector_metrics_{result['document_sha256']}_{sector_name}", []
        )
        for sector_name in ("Banking", "Insurance", "Mining", "Energy", "Property", "Manufacturing")
    }
    multi_sector_dashboard = build_multi_sector_financial_dashboard(dashboard_entries)
    d1, d2, d3 = st.columns(3)
    d1.metric("Sector frameworks", len(multi_sector_dashboard["summary_rows"]))
    d2.metric("Evidence-backed metric categories", multi_sector_dashboard["total_evidence_count"])
    d3.metric("Evidence coverage", f"{multi_sector_dashboard['overall_coverage_pct']:.1f}%")
    st.dataframe(pd.DataFrame(multi_sector_dashboard["summary_rows"]), use_container_width=True, hide_index=True)
    with st.expander("Cross-sector dashboard limitations"):
        for note in multi_sector_dashboard["limitations"]:
            st.write("- " + note)

    if sector_default == "Banking":
        st.markdown("**Banking financial quality diagnostics · evidence-based**")
        st.caption("Pemeriksaan konsistensi dan kelengkapan metrik bank. Tidak menghasilkan rating kredit, benchmark regulator, atau rekomendasi investasi.")
        bank_result = assess_banking_metrics(sector_metric_entries)
        b1, b2 = st.columns(2)
        b1.metric("Banking metric coverage", f"{bank_result['coverage_pct']:.1f}%")
        b2.metric("Metrics with source evidence", f"{bank_result['evidence_count']} / {bank_result['expected_metric_count']}")
        st.dataframe(pd.DataFrame(bank_result["metric_rows"]), use_container_width=True, hide_index=True)
        if bank_result["consistency_checks"]:
            st.markdown("**Logical consistency checks**")
            st.dataframe(pd.DataFrame(bank_result["consistency_checks"]), use_container_width=True, hide_index=True)
        for note in bank_result["limitations"]:
            st.caption("• " + note)

    if sector_default == "Manufacturing":
        st.markdown("**Manufacturing & industrial financial diagnostics · evidence-based**")
        st.caption("Analisis inventory, working capital, margin, utilization dan capex. Tidak mengarang benchmark efisiensi atau skor kesehatan perusahaan.")
        manufacturing_result = assess_manufacturing_metrics(sector_metric_entries)
        f1, f2 = st.columns(2)
        f1.metric("Manufacturing metric coverage", f"{manufacturing_result['coverage_pct']:.1f}%")
        f2.metric("Metrics with source evidence", f"{manufacturing_result['evidence_count']} / {manufacturing_result['expected_metric_count']}")
        st.dataframe(pd.DataFrame(manufacturing_result["metric_rows"]), use_container_width=True, hide_index=True)
        if manufacturing_result["consistency_checks"]:
            st.markdown("**Working-capital / operating checks**")
            st.dataframe(pd.DataFrame(manufacturing_result["consistency_checks"]), use_container_width=True, hide_index=True)
        if manufacturing_result["all_observations"]:
            with st.expander("All manufacturing source observations"):
                st.dataframe(pd.DataFrame(manufacturing_result["all_observations"]), use_container_width=True, hide_index=True)
        for note in manufacturing_result["limitations"]:
            st.caption("• " + note)

    if sector_default == "Property":
        st.markdown("**Property & real-estate financial diagnostics · evidence-based**")
        st.caption("Analisis pre-sales, cash collection, landbank, leverage dan recurring rental. Tidak melakukan valuasi tanah/proyek atau opini impairment.")
        property_result = assess_property_metrics(sector_metric_entries)
        p1, p2 = st.columns(2)
        p1.metric("Property metric coverage", f"{property_result['coverage_pct']:.1f}%")
        p2.metric("Metrics with source evidence", f"{property_result['evidence_count']} / {property_result['expected_metric_count']}")
        st.dataframe(pd.DataFrame(property_result["metric_rows"]), use_container_width=True, hide_index=True)
        if property_result["consistency_checks"]:
            st.markdown("**Disclosure / consistency checks**")
            st.dataframe(pd.DataFrame(property_result["consistency_checks"]), use_container_width=True, hide_index=True)
        if property_result["all_observations"]:
            with st.expander("All property source observations"):
                st.dataframe(pd.DataFrame(property_result["all_observations"]), use_container_width=True, hide_index=True)
        for note in property_result["limitations"]:
            st.caption("• " + note)

    if sector_default == "Insurance":
        st.markdown("**Insurance financial quality diagnostics · evidence-based**")
        st.caption("Underwriting, claims, reserve and solvency disclosure checks. Tidak melakukan valuasi aktuaria atau kesimpulan kepatuhan RBC.")
        insurance_result = assess_insurance_metrics(sector_metric_entries)
        i1, i2 = st.columns(2)
        i1.metric("Insurance metric coverage", f"{insurance_result['coverage_pct']:.1f}%")
        i2.metric("Metrics with source evidence", f"{insurance_result['evidence_count']} / {insurance_result['expected_metric_count']}")
        st.dataframe(pd.DataFrame(insurance_result["metric_rows"]), use_container_width=True, hide_index=True)
        if insurance_result["consistency_checks"]:
            st.markdown("**Underwriting / consistency checks**")
            st.dataframe(pd.DataFrame(insurance_result["consistency_checks"]), use_container_width=True, hide_index=True)
        if insurance_result["all_observations"]:
            with st.expander("All insurance source observations"):
                st.dataframe(pd.DataFrame(insurance_result["all_observations"]), use_container_width=True, hide_index=True)
        for note in insurance_result["limitations"]:
            st.caption("• " + note)

    if sector_default == "Energy":
        st.markdown("**Energy & utilities financial diagnostics · evidence-based**")
        st.caption("Analisis operasi pembangkit/utilitas, kontrak pendapatan, pass-through biaya, leverage dan decommissioning. Tidak menghasilkan proyeksi tarif atau penilaian kepatuhan regulator.")
        energy_result = assess_energy_metrics(sector_metric_entries)
        e1, e2 = st.columns(2)
        e1.metric("Energy metric coverage", f"{energy_result['coverage_pct']:.1f}%")
        e2.metric("Metrics with source evidence", f"{energy_result['evidence_count']} / {energy_result['expected_metric_count']}")
        st.dataframe(pd.DataFrame(energy_result["metric_rows"]), use_container_width=True, hide_index=True)
        if energy_result["consistency_checks"]:
            st.markdown("**Operating / financial consistency checks**")
            st.dataframe(pd.DataFrame(energy_result["consistency_checks"]), use_container_width=True, hide_index=True)
        if energy_result["all_observations"]:
            with st.expander("All energy source observations"):
                st.dataframe(pd.DataFrame(energy_result["all_observations"]), use_container_width=True, hide_index=True)
        for note in energy_result["limitations"]:
            st.caption("• " + note)

    if sector_default == "Mining":
        st.markdown(f"**{sector_default} financial diagnostics · evidence-based**")
        st.caption("Analisis unit economics dan kelengkapan bukti sumber. Hasil indikatif bukan margin operasi, valuasi cadangan, atau rekomendasi investasi.")
        industry_result = assess_mining_energy_metrics(sector_metric_entries, sector_default)
        m1, m2 = st.columns(2)
        m1.metric(f"{sector_default} metric coverage", f"{industry_result['coverage_pct']:.1f}%")
        m2.metric("Metrics with source evidence", f"{industry_result['evidence_count']} / {industry_result['expected_metric_count']}")
        st.dataframe(pd.DataFrame(industry_result["metric_rows"]), use_container_width=True, hide_index=True)
        if industry_result["consistency_checks"]:
            st.markdown("**Unit-economics / consistency checks**")
            st.dataframe(pd.DataFrame(industry_result["consistency_checks"]), use_container_width=True, hide_index=True)
        if industry_result["all_observations"]:
            with st.expander("All source observations"):
                st.dataframe(pd.DataFrame(industry_result["all_observations"]), use_container_width=True, hide_index=True)
        for note in industry_result["limitations"]:
            st.caption("• " + note)

    quality_with_prior = st.checkbox(
        "Gunakan PDF periode pembanding yang diunggah di atas untuk analisis tren margin",
        value=prior_pdf is not None,
        disabled=prior_pdf is None,
        key="financial_quality_use_prior",
    )
    quality_confirm = st.checkbox(
        "Saya telah memeriksa bahwa durasi fiskal, restatement, basis laporan, dan periode pembanding setara.",
        value=False, key="financial_quality_comparable_confirm",
    )
    if st.button(
        "Run earnings quality assessment",
        type="primary",
        key="run_financial_statement_quality",
        disabled=quality_with_prior and (prior_pdf is None or not quality_confirm),
    ):
        try:
            quality_prior = None
            if quality_with_prior and prior_pdf is not None:
                quality_prior = extract_financial_statements_pdf(
                    prior_pdf.getvalue(), company=company, ticker=ticker, market=market,
                    reporting_period=prior_period, currency=currency, unit=unit,
                    consolidated=consolidated, enable_ocr=True,
                )
            quality = assess_earnings_quality(result, quality_prior)
            quality["sector_context"] = sector_context
            st.session_state["financial_statement_quality"] = quality
            record_audit_event(
                st.session_state.get("_auth_subject_id", ""),
                st.session_state.get("_auth_role", ""),
                "FINANCIAL_STATEMENT_EARNINGS_QUALITY_ASSESSED",
                "financial_statement_analyzer",
                ticker or company or "UNSPECIFIED",
                details={
                    "current_document_sha256": result["document_sha256"],
                    "prior_document_sha256": quality.get("prior_document_sha256"),
                    "score": quality.get("score"),
                    "coverage_pct": quality.get("coverage_pct"),
                    "sector": sector_default,
                    "sector_scoring_adjusted": False,
                },
            )
        except Exception as exc:
            st.error(f"Earnings quality assessment tidak dapat dijalankan: {type(exc).__name__}: {exc}")
    quality = st.session_state.get("financial_statement_quality") or {}
    if quality and quality.get("current_document_sha256") == result.get("document_sha256"):
        q1, q2, q3 = st.columns(3)
        q1.metric("Quality score", f"{quality['score']:.2f}/100" if quality.get("score") is not None else "N/A")
        q2.metric("Indicator coverage", f"{quality.get('coverage_pct', 0):.1f}%")
        q3.metric("Screening result", quality.get("rating", "N/A"))
        st.dataframe(pd.DataFrame([{
            "Indicator": item["indicator"], "Value": item["value"], "Unit": item["unit"],
            "Score": item["score"], "Weight (%)": item["weight"],
            "Interpretation": item["interpretation"],
        } for item in quality.get("indicators", [])]), use_container_width=True, hide_index=True)
        if quality.get("risk_flags"):
            st.warning("Indicators requiring investigation")
            for flag in quality["risk_flags"]:
                st.write("- " + flag)
        else:
            st.info("Tidak ada risk flag dari indikator yang tersedia; ini bukan bukti bahwa laporan bebas risiko.")
        with st.expander("Indicator source evidence & methodology"):
            for item in quality.get("indicators", []):
                st.markdown(f"**{item['indicator']}**")
                if item.get("evidence"):
                    st.dataframe(pd.DataFrame(item["evidence"]), use_container_width=True, hide_index=True)
                else:
                    st.write("No source line available.")
            for note in quality.get("limitations", []):
                st.write("- " + note)
        sector_result = quality.get("sector_context") or sector_context
        st.markdown(f"**Sector review: {sector_result.get('label', sector_default)}**")
        st.caption(sector_result.get("scoring_status", "BASE SCORE UNADJUSTED"))
        st.info(sector_result.get("caution", ""))
        for note in sector_result.get("limitations", []):
            st.write("- " + note)
        st.caption(quality.get("status", "ANALYTICAL SCREEN — REVIEW REQUIRED"))
        quality_export = {**quality, "sector_metrics": sector_metric_entries}
        qx, qp = st.columns(2)
        qx.download_button(
            "Download earnings quality (Excel)", _export_quality_assessment_excel(quality_export),
            file_name="earnings_quality_assessment.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="download_single_quality_excel",
        )
        qp.download_button(
            "Download earnings quality (PDF)", _export_quality_assessment_pdf(quality_export),
            file_name="earnings_quality_assessment.pdf", mime="application/pdf",
            key="download_single_quality_pdf",
        )

    st.subheader("Multi-period earnings quality · historical trend")
    st.caption(
        "Tambahkan PDF periode yang lebih lama. Urutkan file dari paling lama ke paling baru; "
        "periode saat ini yang sedang dianalisis otomatis ditempatkan paling akhir."
    )
    history_pdfs = st.file_uploader(
        "Upload historical financial statement PDFs (oldest to newest)",
        type=["pdf"], accept_multiple_files=True,
        key="financial_statement_quality_history_upload",
    )
    history_period_labels = st.text_input(
        "Historical period labels, separated by |",
        placeholder="FY2023 | FY2024 | FY2025",
        key="financial_statement_quality_history_labels",
    )
    history_confirm = st.checkbox(
        "Saya telah mengurutkan PDF dari periode terlama ke terbaru dan memastikan durasi fiskal serta basis laporan dapat dibandingkan.",
        value=False, key="financial_statement_quality_history_confirm",
    )
    if st.button(
        "Analyze multi-period earnings quality", type="primary",
        key="run_financial_statement_quality_history",
        disabled=not history_pdfs or not history_confirm,
    ):
        try:
            labels = [label.strip() for label in history_period_labels.split("|") if label.strip()]
            if len(labels) != len(history_pdfs):
                raise ValueError("Jumlah label periode harus sama dengan jumlah PDF historis.")
            history_statements = []
            for historical_pdf, historical_period in zip(history_pdfs, labels):
                historical_result = extract_financial_statements_pdf(
                    historical_pdf.getvalue(), company=company, ticker=ticker, market=market,
                    reporting_period=historical_period, currency=currency, unit=unit,
                    consolidated=consolidated, enable_ocr=True,
                )
                history_statements.append(historical_result)
            history_statements.append(result)
            history = analyze_earnings_quality_history(history_statements)
            st.session_state["financial_statement_quality_history"] = history
            record_audit_event(
                st.session_state.get("_auth_subject_id", ""),
                st.session_state.get("_auth_role", ""),
                "FINANCIAL_STATEMENT_EARNINGS_QUALITY_HISTORY_ANALYZED",
                "financial_statement_analyzer",
                ticker or company or "UNSPECIFIED",
                details={"document_hashes": history.get("document_hashes"), "period_count": history.get("period_count")},
            )
        except Exception as exc:
            st.error(f"Multi-period analysis tidak dapat dijalankan: {type(exc).__name__}: {exc}")
    history = st.session_state.get("financial_statement_quality_history") or {}
    if history and history.get("document_hashes", [])[-1:] == [result.get("document_sha256")]:
        st.info(
            f"{history.get('ticker')} · {history.get('period_count')} periods · "
            f"{history.get('ordering')} · REVIEW REQUIRED"
        )
        st.dataframe(pd.DataFrame(history.get("rows") or []), use_container_width=True, hide_index=True)
        hx, hp = st.columns(2)
        hx.download_button(
            "Download multi-period analysis (Excel)", _export_quality_history_excel(history),
            file_name="earnings_quality_history.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        hp.download_button(
            "Download multi-period analysis (PDF)", _export_quality_history_pdf(history),
            file_name="earnings_quality_history.pdf", mime="application/pdf",
        )
        with st.expander("Multi-period methodology & limitations"):
            for note in history.get("limitations") or []:
                st.write("- " + note)

    st.subheader("Financial ratios & cash-flow analysis")
    st.dataframe(pd.DataFrame([{"Metric": key, "Value": value} for key, value in analysis["ratios"].items()]), use_container_width=True, hide_index=True)
    st.subheader("Accounting consistency checks")
    if analysis["accounting_checks"]:
        st.dataframe(pd.DataFrame(analysis["accounting_checks"]), use_container_width=True, hide_index=True)
    else:
        st.info("Pemeriksaan persamaan neraca belum dapat dilakukan karena komponen yang diperlukan tidak lengkap.")
    with st.expander("Missing fields, provenance & limitations", expanded=True):
        st.write("**Missing fields:** " + (", ".join(result["missing_fields"]) or "None"))
        st.write("**Document SHA-256:** " + result["document_sha256"])
        for note in result["notes"] + analysis["limitations"]:
            st.write("- " + note)
    excel, pdf = _export_excel(result, analysis), _export_pdf(result, analysis)
    c1, c2 = st.columns(2)
    c1.download_button("Download analysis (Excel)", excel, file_name="financial_statement_analysis.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("Download analysis (PDF)", pdf, file_name="financial_statement_analysis.pdf", mime="application/pdf")
