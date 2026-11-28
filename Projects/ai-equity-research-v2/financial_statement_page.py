"""Streamlit UI for bilingual PDF financial statement analysis."""
import pandas as pd
import streamlit as st

from financial_statement_analyzer import (
    DISPLAY_NAMES, analyze_financial_statements, extract_financial_statements_pdf,
)
from security_controls import require_permission, record_audit_event
from reports import make_excel_report, make_pdf_report


def render_financial_statement_analyzer():
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    st.title("PDF Financial Statement Analyzer")
    st.caption("Indonesia (IDX) & United States (US) · Balance Sheet · Income Statement · Cash Flow")
    st.info(
        "Unggah laporan resmi tahunan/kuartalan. Sistem membaca teks PDF dan mencoba OCR untuk halaman scan. "
        "Semua angka hasil ekstraksi berstatus kandidat dan wajib diperiksa terhadap halaman asli."
    )
    with st.form("financial_statement_pdf_form"):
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
        uploaded = st.file_uploader("Upload financial statement PDF", type=["pdf"], accept_multiple_files=False)
        run = st.form_submit_button("Analyze PDF", type="primary", disabled=uploaded is None)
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
            st.session_state["financial_statement_analysis"] = {
                "result": result, "analysis": analysis,
            }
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
    rows = []
    for key, item in result["metrics"].items():
        rows.append({
            "Financial line item": DISPLAY_NAMES.get(key, key),
            "Extracted value": item["value"],
            "PDF page": item["page"],
            "Source text": item["source_line"],
            "Confidence": item["confidence"],
            "Method": item["extraction_method"],
        })
    st.subheader("Extracted financial statements")
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.error("Tidak ada baris laporan keuangan yang berhasil dikenali. Periksa kualitas PDF atau gunakan PDF berbasis teks.")
    st.subheader("Financial ratios & cash-flow analysis")
    ratio_rows = [{"Metric": key, "Value": value} for key, value in analysis["ratios"].items()]
    st.dataframe(pd.DataFrame(ratio_rows), use_container_width=True, hide_index=True)
    st.subheader("Accounting consistency checks")
    if analysis["accounting_checks"]:
        st.dataframe(pd.DataFrame(analysis["accounting_checks"]), use_container_width=True, hide_index=True)
    else:
        st.info("Pemeriksaan persamaan neraca belum dapat dilakukan karena komponen yang diperlukan tidak lengkap.")
    with st.expander("Missing fields, provenance & limitations", expanded=True):
        st.write("**Missing fields:** " + (", ".join(result["missing_fields"]) or "None"))
        st.write("**Document SHA-256:** " + result["document_sha256"])
        st.write("**Notes:**")
        for note in result["notes"] + analysis["limitations"]:
            st.write("- " + note)
    export = {
        "ticker": result.get("ticker"), "company": result.get("company"),
        "market": result.get("market"), "period": result.get("reporting_period"),
        "currency": result.get("currency"), "unit": result.get("unit"),
        "extracted_metrics": result["metrics"], "ratios": analysis["ratios"],
        "accounting_checks": analysis["accounting_checks"],
        "document_sha256": result["document_sha256"], "status": "REVIEW REQUIRED",
    }
    excel = make_excel_report({"financial_statement_analysis": export})
    pdf = make_pdf_report(
        {"ticker": result.get("ticker") or "PDF", "company_name": result.get("company") or "Financial Statement Analysis"},
        {"financial_statement_analysis": export},
    )
    c1, c2 = st.columns(2)
    c1.download_button("Download analysis (Excel)", excel, file_name="financial_statement_analysis.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("Download analysis (PDF)", pdf, file_name="financial_statement_analysis.pdf", mime="application/pdf")
