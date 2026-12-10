"""Streamlit UI for bilingual PDF financial statement analysis."""
from io import BytesIO
import importlib
import pandas as pd
import streamlit as st

import financial_statement_analyzer as _financial_statement_analyzer
from financial_statement_analyzer import (
    DISPLAY_NAMES, analyze_financial_statements, extract_financial_statements_pdf,
)
from security_controls import require_permission, record_audit_event
from financial_statement_bridge import build_equity_review_packet


def _export_excel(result, analysis):
    output = BytesIO()
    metrics = []
    for key, item in result["metrics"].items():
        metrics.append({
            "Field": DISPLAY_NAMES.get(key, key), "Value": item["value"],
            "Page": item["page"], "Source line": item["source_line"],
            "Confidence": item["confidence"], "Section": item.get("section", "unknown"), "Method": item["extraction_method"],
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
        pd.DataFrame([
            {"Metric": key, "Value": value, "Unit": "%" if "(%)" in key else ("x" if "(x)" in key else result.get("currency") or "")}
            for key, value in analysis["ratios"].items()
        ]).to_excel(writer, sheet_name="Ratios", index=False)
        pd.DataFrame(analysis.get("ratio_details", [])).to_excel(writer, sheet_name="Ratio Input Audit", index=False)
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
    rows = [["Financial line item", "Value", "Page", "Source line"]]
    for key, item in result["metrics"].items():
        rows.append([DISPLAY_NAMES.get(key, key), str(item["value"]), str(item["page"]), escape(item["source_line"][:120])])
    table = Table(rows, colWidths=[130, 55, 35, 285], repeatRows=1)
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
    ratio_rows.extend([[
        key,
        (f"{value:,.4f}%" if value is not None and "(%)" in key else
         f"{value:,.4f}x" if value is not None and "(x)" in key else str(value))
    ] for key, value in analysis["ratios"].items()])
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


# Versioned widget key forces Streamlit clients (including mobile browsers) to
# discard any stale uploader state created by the previous implementation.
_FINANCIAL_STATEMENT_UPLOAD_KEY = "financial_statement_pdf_upload_v2"


def render_financial_statement_analyzer():
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    # Reload the analyzer on every page render so a long-lived Streamlit worker\n    # cannot retain an older module object after a code deployment.\n    importlib.invalidate_caches()\n    importlib.reload(_financial_statement_analyzer)\n    globals()["DISPLAY_NAMES"] = _financial_statement_analyzer.DISPLAY_NAMES\n    globals()["analyze_financial_statements"] = _financial_statement_analyzer.analyze_financial_statements\n    globals()["extract_financial_statements_pdf"] = _financial_statement_analyzer.extract_financial_statements_pdf\n    st.title("PDF Financial Statement Analyzer")
    st.caption("Indonesia (IDX) & United States (US) · Balance Sheet · Income Statement · Cash Flow")
    st.caption("Build diagnostic: PDF-UPLOAD-1500-R2")
    st.caption(f"Analyzer runtime: {_financial_statement_analyzer.__file__} · MAX_PAGES={_financial_statement_analyzer.MAX_PAGES}")
    st.info(
        "Unggah laporan resmi tahunan/kuartalan. Sistem membaca teks PDF dan mencoba OCR untuk halaman scan. "
        "Semua angka hasil ekstraksi berstatus kandidat dan wajib diperiksa terhadap halaman asli."
    )

    # Dedicated, prominent upload area. Keep this widget outside any form so
    # Streamlit immediately reruns after a file is selected and updates the
    # Analyze button state.
    st.subheader("UPLOAD PDF — LANGKAH 1")
    st.info("Area upload berada tepat di bawah ini. Klik **Browse files** atau seret PDF laporan keuangan ke kotak upload. Setelah file dipilih, tombol analisis akan aktif.")
    with st.container(border=True):
        st.markdown(
            "**UPLOAD DOKUMEN RESMI (PDF)** — pilih atau seret satu laporan tahunan/kuartalan "
            "ke area upload. Format yang diterima: PDF."
        )
        uploaded = st.file_uploader(
            "BROWSE FILES — pilih PDF laporan JPFA / emiten lainnya",
            # Android document providers may report an inconsistent MIME type.
            # Accept the selected file here and validate its PDF signature below.
            accept_multiple_files=False,
            key=_FINANCIAL_STATEMENT_UPLOAD_KEY,
            help="Klik Browse files atau seret file PDF ke area upload. Maksimum 50 MB.",
            label_visibility="visible",
        )
        # Read the UploadedFile supplied by Streamlit on every rerun. Do not
        # rely on callback/session-state copies: the browser widget is the
        # authoritative source for the currently selected upload.
        pdf_payload = uploaded.getvalue() if uploaded is not None else None
        pdf_filename = uploaded.name if uploaded is not None else None
        if pdf_payload:
            if b"%PDF-" not in pdf_payload[:1024]:
                st.error("File sudah diterima server, tetapi isi awalnya tidak dikenali sebagai PDF. Pastikan dokumen tidak rusak dan pilih file PDF asli.")
                pdf_payload = None
            else:
                st.session_state["_financial_statement_pdf_payload"] = pdf_payload
                st.session_state["_financial_statement_pdf_filename"] = pdf_filename
                file_size_kb = len(pdf_payload) / 1024
                st.success(f"PDF diterima server: {pdf_filename} · {file_size_kb:,.1f} KB")
        else:
            st.caption("Belum ada data PDF yang diterima server. Jika nama file terlihat tetapi pesan ini tetap muncul, pilih ulang file setelah halaman selesai memuat.")

    st.subheader("Langkah 2 — Identitas dan periode laporan")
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
    run = st.button(
        "Analisis PDF sekarang",
        type="primary",
        key="financial_statement_analyze_pdf",
        disabled=not pdf_payload,
        use_container_width=True,
    )
    if run and not pdf_payload:
        st.warning("File PDF belum terbaca. Silakan pilih ulang file PDF pada komponen Upload financial statement PDF.")
    if run and pdf_payload:
        try:
            payload = pdf_payload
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
        "Extracted value": item["value"], "PDF page": item["page"],
        "Source text": item["source_line"], "Confidence": item["confidence"],
        "Method": item["extraction_method"],
    } for key, item in result["metrics"].items()]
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

    st.subheader("Financial ratios & cash-flow analysis")
    ratio_display = pd.DataFrame([
        {
            "Metric": key,
            "Value": (f"{value:,.4f}%" if value is not None and "(%)" in key else
                      f"{value:,.4f}x" if value is not None and "(x)" in key else value),
        }
        for key, value in analysis["ratios"].items()
    ])
    st.dataframe(ratio_display, use_container_width=True, hide_index=True)
    if analysis.get("ratio_warnings"):
        for warning in analysis["ratio_warnings"]:
            st.warning(warning)
    with st.expander("Audit input rasio — angka pembilang, penyebut, dan halaman PDF", expanded=True):
        st.caption("Margin, ROA dan ROE ditampilkan dalam persen (%); rasio leverage/likuiditas ditampilkan dalam kelipatan (x). Nilai ekstrem diberi peringatan dan harus dicocokkan dengan halaman sumber.")
        if analysis.get("ratio_details"):
            st.dataframe(pd.DataFrame(analysis["ratio_details"]), use_container_width=True, hide_index=True)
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
