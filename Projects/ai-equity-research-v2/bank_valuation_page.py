"""Dedicated bank valuation workspace; displays the RIM output from Equity Research."""
from __future__ import annotations

import streamlit as st

from security_controls import require_permission
from ui_theme import render_page_hero
from reports import make_excel_report, make_pdf_report


def _unique_messages(*groups) -> list[str]:
    """Preserve message order while preventing repeated validation warnings."""
    result = []
    seen = set()
    for group in groups:
        for item in group or []:
            message = str(item or "").strip()
            key = message.casefold()
            if message and key not in seen:
                seen.add(key)
                result.append(message)
    return result


def render_bank_valuation() -> None:
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    render_page_hero(
        "BANKING SECTOR INTELLIGENCE",
        "Bank Valuation Intelligence",
        "Residual Income Model (RIM), bank operating ratios, source provenance and Bear / Base / Bull scenarios.",
        "BANK-SPECIFIC RIM  ·  DATA QUALITY  ·  SCENARIO ANALYSIS",
    )
    st.info(
        "Model valuasi bank menggunakan Residual Income, bukan FCFF DCF. "
        "Halaman ini memakai hasil analisis bank terakhir agar perhitungan dan "
        "validasi sumber tetap konsisten dengan Equity Research."
    )

    data = st.session_state.get("equity_result")
    valuation = st.session_state.get("equity_bank_valuation")
    if not data or not valuation:
        st.warning(
            "Belum ada hasil valuasi bank. Buka menu 1. Equity Research, "
            "analisis ticker bank (misalnya BBCA.JK, BBRI.JK, atau BMRI.JK), "
            "lalu kembali ke halaman ini."
        )
        return

    ticker = str(data.get("ticker", "")).upper()
    if not valuation.get("available"):
        st.error(
            f"Valuasi {ticker} belum dapat dihitung: "
            + str(valuation.get("reason", "Data inti belum tersedia."))
        )
        quality = valuation.get("data_quality") or {}
        if quality.get("missing_fields"):
            st.write("Data inti yang masih diperlukan:")
            for field in quality["missing_fields"]:
                st.write(f"- {field}")
        notes = _unique_messages(quality.get("notes"))
        if notes:
            with st.expander("Data quality details", expanded=True):
                for note in notes:
                    st.warning(note)
        return

    quality = valuation.get("data_quality") or {}
    status = valuation.get("data_quality_status", "REVIEW REQUIRED")
    st.subheader(f"{data.get('company', ticker)} · {ticker}")
    if status == "VERIFIED":
        st.success("Data quality: VERIFIED — status ini mencatat attestation analis, bukan audit independen.")
    elif status == "INSUFFICIENT DATA":
        st.error("Data quality: INSUFFICIENT DATA — hasil belum layak ditinjau.")
    else:
        st.warning("Data quality: REVIEW REQUIRED — nilai intrinsik masih bersifat indikatif.")

    freshness = quality.get("fundamental_freshness_status", "UNKNOWN")
    gap = quality.get("price_fundamental_gap_days")
    if freshness == "STALE":
        st.error(
            f"Fundamental STALE · gap {gap} hari antara tanggal harga dan periode laporan. "
            "Perbarui laporan keuangan sebelum mengandalkan valuasi."
        )
    elif freshness == "FUTURE":
        st.error(
            f"FUNDAMENTAL PERIOD IN FUTURE · selisih {gap} hari. "
            "Periode laporan lebih baru daripada tanggal harga; periksa snapshot data."
        )
    elif freshness == "PERIOD MISMATCH":
        st.error(
            "BALANCE SHEET / INCOME STATEMENT PERIOD MISMATCH · "
            "RIM tidak boleh dianggap tervalidasi sebelum kedua periode diselaraskan."
        )
    elif freshness == "CURRENT":
        st.caption(f"Fundamental freshness: CURRENT · gap {gap} hari.")
    else:
        st.warning("Fundamental freshness UNKNOWN · tanggal laporan belum lengkap.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Intrinsic value / share", f"{valuation['intrinsic_value_per_share']:,.2f} {valuation['currency']}")
    c2.metric("Market price", f"{valuation['current_price']:,.2f} {valuation['currency']}")
    c3.metric("Upside / downside", f"{valuation['upside_downside_pct']:+.2f}%")
    c4.metric("Current P/B", f"{valuation['current_pb']:.2f}x" if valuation.get("current_pb") is not None else "N/A")
    st.caption(
        "Nilai intrinsik bersifat indikatif selama status belum VERIFIED. "
        "Harga pasar, book equity, dan jumlah saham harus memakai mata uang serta basis saham yang sebanding."
    )

    st.markdown("#### Operating and regulatory ratios")
    metrics = quality.get("metrics") or {}
    metric_rows = [
        {"Indicator": name, "Value (%)": value if value is not None else "Not supplied"}
        for name, value in metrics.items()
    ]
    if metric_rows:
        st.dataframe(metric_rows, use_container_width=True, hide_index=True)
    else:
        st.info("Rasio operasional belum dimasukkan.")
    st.caption(
        f"Source: {quality.get('source_name') or 'Not supplied'} · "
        f"Period: {quality.get('source_period') or 'Not supplied'} · "
        f"URL: {quality.get('source_url') or 'Not supplied'}"
    )
    provenance = quality.get("document_provenance") or {}
    if any(provenance.values()):
        st.caption(
            "Document provenance · "
            f"SHA-256: {provenance.get('sha256') or 'N/A'} · "
            f"Retrieved: {provenance.get('retrieved_at_utc') or 'N/A'} · "
            f"Method: {provenance.get('extraction_method') or 'N/A'}"
        )

    core_provenance = quality.get("core_input_provenance") or {}
    if core_provenance:
        st.markdown("#### RIM core input provenance")
        st.warning(
            "RIM saat ini menggunakan input fundamental dari provider data pasar. "
            "PDF rasio operasional bank tidak otomatis memvalidasi book equity, laba bersih, "
            "atau jumlah saham yang menjadi dasar nilai intrinsik."
        )
        st.dataframe(
            [
                {"Input": "Data provider", "Current basis": core_provenance.get("provider", "Not supplied")},
                {"Input": "Balance-sheet period", "Current basis": core_provenance.get("balance_sheet_period", "Not supplied")},
                {"Input": "Income-statement period", "Current basis": core_provenance.get("income_statement_period", "Not supplied")},
                {"Input": "Book equity", "Current basis": core_provenance.get("equity_basis", "Not supplied")},
                {"Input": "Net income", "Current basis": core_provenance.get("earnings_basis", "Not supplied")},
                {"Input": "Shares outstanding", "Current basis": core_provenance.get("shares_basis", "Not supplied")},
            ],
            use_container_width=True,
            hide_index=True,
        )

    checks = quality.get("checks") or []
    if checks:
        st.markdown("#### Fundamental consistency checks")
        st.dataframe(checks, use_container_width=True, hide_index=True)

    st.markdown("#### Residual Income forecast")
    forecast = valuation.get("forecast")
    if forecast is not None:
        st.dataframe(forecast, use_container_width=True, hide_index=True)
        st.download_button(
            "Download RIM forecast (CSV)",
            forecast.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{ticker.replace('.JK', '')}_rim_forecast.csv",
            mime="text/csv",
        )

    st.markdown("#### Bear / Base / Bull scenarios")
    scenarios = valuation.get("scenarios")
    if scenarios is not None:
        st.dataframe(scenarios, use_container_width=True, hide_index=True)
        st.download_button(
            "Download scenarios (CSV)",
            scenarios.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"{ticker.replace('.JK', '')}_rim_scenarios.csv",
            mime="text/csv",
        )

    sensitivity = valuation.get("sensitivity")
    if sensitivity is not None:
        st.markdown("#### Sensitivity · ROE vs Cost of Equity")
        st.dataframe(sensitivity, use_container_width=True, hide_index=True)

    with st.expander("Assumptions and methodology"):
        st.json(valuation.get("assumptions") or {})
        st.write(f"ROE source: {valuation.get('roe_source', 'Not specified')}")
        st.write(f"Book value / share: {valuation.get('book_value_per_share', 0):,.2f} {valuation['currency']}")
        st.write(f"ROE spread: {valuation.get('roe_spread_pct_points', 0):+.2f} percentage points")

    # Quality notes are already included in valuation warnings. Merge and
    # deduplicate them here so the same stale/source warning is not repeated.
    review_messages = _unique_messages(
        valuation.get("warnings"),
        quality.get("notes"),
    )
    if review_messages:
        with st.expander("Data Quality & Validation Notes", expanded=status != "VERIFIED"):
            for message in review_messages:
                st.warning(message)

    st.markdown("#### Export bank valuation report")
    export_col1, export_col2 = st.columns(2)
    excel_bytes = make_excel_report(
        data,
        st.session_state.get("equity_dcf"),
        st.session_state.get("equity_multistage_dcf"),
        st.session_state.get("equity_scenario_result"),
        bank_valuation=valuation,
    )
    pdf_bytes = make_pdf_report(
        data,
        st.session_state.get("equity_dcf"),
        st.session_state.get("equity_multistage_dcf"),
        st.session_state.get("equity_scenario_result"),
        bank_valuation=valuation,
    )
    safe_ticker = ticker.replace(".JK", "").replace(".", "_")
    export_col1.download_button(
        "Download Excel · RIM + scenarios",
        excel_bytes,
        file_name=f"{safe_ticker}_bank_valuation.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    export_col2.download_button(
        "Download PDF · RIM + scenarios",
        pdf_bytes,
        file_name=f"{safe_ticker}_bank_valuation.pdf",
        mime="application/pdf",
        use_container_width=True,
    )

    st.caption(
        "Catatan: status VERIFIED hanya diberikan bila sumber, periode, konsistensi data "
        "dan rasio wajib memenuhi aturan validasi. Ekstraksi PDF tetap berstatus kandidat "
        "sampai ditinjau analis."
    )
