"""Streamlit interface for portfolio cash-flow and return analysis."""
from __future__ import annotations

import json
import math
import pandas as pd
import streamlit as st

from portfolio_cashflow import calculate_twr, calculate_xirr, cash_flow_ledger, reconcile_portfolio_ledger
from settlement_cash_reconciliation import reconcile_settlement_cash
from portfolio_transaction_audit import build_transaction_lifecycle_audit
from portfolio_tax_lots import calculate_tax_lots
from portfolio_performance import calculate_portfolio_performance_snapshot
from broker_performance_evidence import build_broker_performance_evidence
from executive_portfolio_review import build_executive_portfolio_review
from executive_investment_intelligence import build_executive_investment_intelligence
from corporate_event_store import list_events as list_corporate_action_events
from corporate_action_portfolio_reconciliation import build_corporate_action_portfolio_reconciliation
from corporate_action_position_bridge import explain_split_related_position_differences
from portfolio_reconciliation import reconcile_broker_statement
from portfolio_snapshot_reconciliation import (
    reconcile_broker_snapshot, classify_snapshot_exceptions,
    filter_portfolio_events_as_of,
)
from broker_statement_import import normalize_broker_statement
from bank_cash_statement_reconciliation import normalize_bank_statement, reconcile_bank_cash_statement
from broker_bank_reference_linkage import link_bank_references_to_broker
from settlement_batch_reconciliation import reconcile_settlement_batches
from portfolio_reconciliation_intelligence import build_portfolio_reconciliation_intelligence
from portfolio_casework_access import resolve_portfolio_casework_access
from portfolio_casework_sharing import build_shared_case_snapshot
from portfolio_casework_sharing_store import (
    save_shared_case_snapshot, get_shared_case_snapshot,
    revoke_shared_case_snapshot, list_shared_case_snapshots,
    record_shared_case_snapshot_view,
)
from portfolio_reconciliation_casework import (
    CASE_STATUSES, build_reconciliation_case_catalog,
    list_reconciliation_casework, record_reconciliation_case_update,
    build_reconciliation_evidence_pack, verify_reconciliation_evidence_pack,
    verify_reconciliation_evidence_pack_attestation,
)
from portfolio_audit_governance import (
    assess_reconciliation_governance, summarize_audit_chain_verification,
    build_governance_action_plan, build_audit_review_dashboard,
    build_case_review_effectiveness, build_reviewer_accountability,
)
from portfolio_event_store import create_event, delete_event, list_events
from portfolio_valuation_store import save_valuations, list_valuations, delete_valuations
from security_controls import (
    record_audit_event, require_permission, verify_audit_chain, list_audit_events,
)
from report_export_utils import safe_csv_bytes


def _audit_cashflow(owner, role, action, resource_type, resource_id, details):
    """Record an audit event and return whether the write was confirmed."""
    try:
        record_audit_event(owner, role, action, resource_type, resource_id, details=details)
        return True
    except Exception as exc:
        st.warning(f"Aktivitas selesai, tetapi audit event gagal dicatat ({type(exc).__name__}).")
        return False


def render_portfolio_cashflow() -> None:
    owner = str(st.session_state.get("_auth_subject_id") or "").strip()
    role = st.session_state.get("_auth_role")
    require_permission(role, "manage_portfolio")
    if not owner:
        st.error("Identitas pengguna terverifikasi tidak tersedia.")
        return
    st.markdown("""<section class="aer-hero"><div class="aer-eyebrow">Portfolio Intelligence · Cash Flow Analytics</div><div class="aer-title">Portfolio Cash Flow & Returns</div><div class="aer-subtitle">Track capital movements, dividends, broker reconciliation, tax lots and performance attribution with a clear audit trail.</div><span class="aer-chip">LEDGER &nbsp;·&nbsp; TWR / XIRR &nbsp;·&nbsp; PERFORMANCE ATTRIBUTION</span></section>""", unsafe_allow_html=True)
    st.caption(
        "Catat arus kas investor dan aktivitas investasi. TWR mengeluarkan setoran/penarikan eksternal; "
        "XIRR mengukur return berbobot arus kas."
    )
    st.caption("Event transaksi disimpan permanen dan dibatasi berdasarkan identitas pengguna. Valuasi TWR masih dimasukkan pada sesi aktif.")
    st.info(
        "DIVIDEND dicatat pada tanggal pembayaran (pay date) sebesar kas yang benar-benar diterima. "
        "Ex-date dan hak dividen dicatat terpisah di Corporate Actions Calendar; sistem tidak "
        "menebak entitlement atau membuat pembayaran otomatis dari event kalender."
    )
    with st.form("portfolio_cashflow_add_event", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        event_date = c1.date_input("Tanggal event")
        event_type = c2.selectbox(
            "Jenis event",
            ["DEPOSIT", "WITHDRAWAL", "DIVIDEND", "BUY", "SELL", "FEE", "TAX", "SPLIT"],
        )
        amount = c3.number_input(
            "Nominal (mata uang dasar)", min_value=0.0, value=0.0,
            help="Nominal absolut. Untuk SPLIT isi 0; rasio split dimasukkan di quantity.",
        )
        c4, c5, c6 = st.columns(3)
        ticker = c4.text_input("Ticker (wajib untuk saham/dividen/split)")
        quantity = c5.number_input("Quantity / rasio split", min_value=0.0, value=0.0)
        price = c6.number_input("Harga per unit", min_value=0.0, value=0.0)
        settlement_date = None
        if event_type in {"BUY", "SELL"}:
            has_settlement_date = st.checkbox(
                "Masukkan tanggal settlement broker yang berbeda dari trade date",
                key="portfolio_event_has_settlement_date",
                help="Centang hanya jika tanggal settlement tersedia pada contract note atau statement broker.",
            )
            if has_settlement_date:
                settlement_date = st.date_input(
                    "Tanggal settlement", value=event_date,
                    key="portfolio_event_settlement_date",
                )
        notes = st.text_input("Catatan")
        submitted = st.form_submit_button("Tambahkan event")
    if submitted:
        row = {
            "date": str(event_date), "event_type": event_type, "amount": amount,
            "ticker": ticker, "quantity": quantity if quantity > 0 else None,
            "price": price if price > 0 else None, "notes": notes,
            "settlement_date": str(settlement_date) if settlement_date is not None else None,
        }
        try:
            cash_flow_ledger([row])
            event_id = create_event(owner, row)
            for derived_key in (
                "portfolio_tax_lot_realized_frame", "portfolio_tax_lot_open_lots_frame",
                "portfolio_tax_lot_metrics", "portfolio_broker_reconciliation_details",
                "portfolio_broker_reconciliation_metrics", "portfolio_performance_summary",
                "portfolio_performance_holdings", "portfolio_performance_broker_evidence",
                "portfolio_settlement_cash_replay", "portfolio_transaction_lifecycle_audit",
            ):
                st.session_state.pop(derived_key, None)
            _audit_cashflow(owner, role, "PORTFOLIO_CASHFLOW_EVENT_CREATE", "portfolio_cashflow_event", event_id, {"event_type": event_type, "ticker": ticker.upper()})
            st.success(f"Event tersimpan permanen. ID: {event_id[:8]}")
            st.rerun()
        except Exception as exc:
            st.error(f"Event tidak valid: {type(exc).__name__}: {exc}")

    try:
        stored_events = list_events(owner)
        events = pd.DataFrame(stored_events)
    except Exception as exc:
        st.error(f"Portfolio event store tidak dapat dibaca ({type(exc).__name__}).")
        return
    st.markdown("**Event ledger**")
    if not events.empty:
        st.dataframe(events, use_container_width=True, hide_index=True)
        st.download_button(
            "Unduh event ledger CSV", safe_csv_bytes(events),
            file_name="portfolio_cashflow_ledger.csv", mime="text/csv",
        )
        delete_options = {
            f"{row['date']} · {row['event_type']} · {row.get('ticker') or 'CASH'} · {row['id'][:8]}": row["id"]
            for row in stored_events
        }
        selected_event = st.selectbox("Pilih event untuk dihapus", list(delete_options), key="cashflow_delete_select")
        if st.button("Hapus event terpilih", type="secondary"):
            try:
                if delete_event(owner, delete_options[selected_event]):
                    for derived_key in (
                        "portfolio_tax_lot_realized_frame", "portfolio_tax_lot_open_lots_frame",
                        "portfolio_tax_lot_metrics", "portfolio_broker_reconciliation_details",
                        "portfolio_broker_reconciliation_metrics", "portfolio_performance_summary",
                        "portfolio_performance_holdings", "portfolio_performance_broker_evidence",
                        "portfolio_settlement_cash_replay", "portfolio_transaction_lifecycle_audit",
                    ):
                        st.session_state.pop(derived_key, None)
                    _audit_cashflow(owner, role, "PORTFOLIO_CASHFLOW_EVENT_DELETE", "portfolio_cashflow_event", delete_options[selected_event], {})
                    st.success("Event dihapus.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Event tidak dapat dihapus ({type(exc).__name__}).")
        try:
            summary = cash_flow_ledger(events)
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Net setoran", f"{summary['net_external_contributions']:,.2f}")
            c2.metric("Pendapatan dividen", f"{summary['dividend_income']:,.2f}")
            c3.metric("Biaya & pajak", f"{summary['transaction_costs']:,.2f}")
            c4.metric("Jumlah event", summary["event_count"])
            st.caption(summary["currency_note"])
        except Exception as exc:
            st.error(f"Ledger tidak dapat dihitung: {type(exc).__name__}: {exc}")
    else:
        st.caption("Belum ada event yang dicatat.")

    with st.expander("Rekonsiliasi event dengan broker statement CSV", expanded=False):
        st.caption(
            "Unggah statement broker dengan kolom date,event_type,amount,ticker,quantity,price. "
            "Pastikan semua nominal menggunakan mata uang dasar yang sama dengan internal ledger. "
            "Hasil hanya menandai selisih; tidak mengubah event tersimpan."
        )
        broker_file = st.file_uploader(
            "Broker statement CSV", type=["csv"], key="portfolio_broker_statement_upload",
        )
        locale_choice = st.selectbox(
            "Format angka statement", ["auto", "id", "en"], index=0,
            format_func=lambda value: {"auto": "Otomatis (deteksi pemisah)", "id": "Indonesia (1.234,56)", "en": "Internasional (1,234.56)"}[value],
            key="portfolio_broker_locale",
            help="Pilih Indonesia atau Internasional bila format angka tidak terbaca benar oleh deteksi otomatis.",
        )
        date_tolerance = st.number_input(
            "Toleransi perbedaan tanggal (hari)", min_value=0, max_value=30,
            value=1, key="portfolio_broker_date_tolerance",
        )
        if st.button("Bandingkan dengan internal ledger", key="portfolio_broker_reconcile"):
            for stale_key in (
                "portfolio_broker_import_preview", "portfolio_broker_import_diagnostics",
                "portfolio_broker_reconciliation_details", "portfolio_broker_reconciliation_metrics",
                "portfolio_performance_broker_evidence",
            ):
                st.session_state.pop(stale_key, None)
            try:
                if broker_file is None:
                    raise ValueError("Unggah broker statement CSV terlebih dahulu.")
                imported = normalize_broker_statement(broker_file, locale=locale_choice)
                broker_frame = imported["events"]
                st.session_state["portfolio_broker_import_preview"] = broker_frame.copy()
                st.session_state["portfolio_broker_import_diagnostics"] = {
                    "row_count": imported["row_count"],
                    "detected_columns": imported["detected_columns"],
                    "delimiter": imported["delimiter"],
                    "warnings": imported["warnings"],
                }
                broker_result = reconcile_broker_statement(
                    events, broker_frame, date_tolerance_days=int(date_tolerance),
                )
                st.session_state["portfolio_broker_reconciliation_details"] = broker_result["details"].copy()
                st.session_state["portfolio_broker_reconciliation_metrics"] = {
                    key: broker_result[key] for key in (
                        "internal_event_count", "broker_event_count", "matched_count",
                        "mismatch_count", "missing_in_broker_count",
                        "unexpected_in_broker_count", "status_counts",
                    )
                }
                _audit_cashflow(
                    owner, role, "BROKER_STATEMENT_RECONCILIATION",
                    "portfolio_broker_statement", "cashflow_ledger",
                    {
                        "internal_event_count": int(broker_result["internal_event_count"]),
                        "broker_event_count": int(broker_result["broker_event_count"]),
                        "matched_count": int(broker_result["matched_count"]),
                        "mismatch_count": int(broker_result["mismatch_count"]),
                        "missing_in_broker_count": int(broker_result["missing_in_broker_count"]),
                        "unexpected_in_broker_count": int(broker_result["unexpected_in_broker_count"]),
                        "date_tolerance_days": int(date_tolerance),
                        "source_row_count": int(imported["row_count"]),
                        "source_delimiter": str(imported["delimiter"]),
                    },
                )
            except Exception as exc:
                st.error(f"Rekonsiliasi broker gagal: {type(exc).__name__}: {exc}")
        import_preview = st.session_state.get("portfolio_broker_import_preview")
        import_diagnostics = st.session_state.get("portfolio_broker_import_diagnostics") or {}
        if import_diagnostics:
            st.caption(
                f"CSV terbaca: {import_diagnostics['row_count']} baris · "
                f"delimiter: {import_diagnostics['delimiter']} · "
                f"kolom terdeteksi: {', '.join(import_diagnostics['detected_columns'].keys())}"
            )
            if isinstance(import_preview, pd.DataFrame):
                st.markdown("**Preview transaksi hasil normalisasi (belum disimpan)**")
                st.dataframe(import_preview, use_container_width=True, hide_index=True)
            for warning in import_diagnostics["warnings"]:
                st.warning(warning)
        broker_details = st.session_state.get("portfolio_broker_reconciliation_details")
        broker_metrics = st.session_state.get("portfolio_broker_reconciliation_metrics") or {}
        if broker_metrics:
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Matched", broker_metrics["matched_count"])
            b2.metric("Mismatches", broker_metrics["mismatch_count"])
            b3.metric("Missing in broker", broker_metrics["missing_in_broker_count"])
            b4.metric("Unexpected in broker", broker_metrics["unexpected_in_broker_count"])
            if isinstance(broker_details, pd.DataFrame):
                st.dataframe(broker_details, use_container_width=True, hide_index=True)
                st.download_button(
                    "Unduh broker reconciliation CSV",
                    safe_csv_bytes(broker_details),
                    file_name="broker_statement_reconciliation.csv", mime="text/csv",
                    key="portfolio_broker_reconciliation_download",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "BROKER_RECONCILIATION_EXPORT",
                        "portfolio_broker_reconciliation", "cashflow_ledger",
                        {"format": "csv", "row_count": len(broker_details)},
                    ),
                )


    with st.expander("Rekonsiliasi mutasi bank / kustodian", expanded=False):
        st.caption("Validasi opening balance, debit/kredit, running balance, closing balance, dan pencocokan nominal/tanggal ke event ledger. Hasil read-only; tidak ada auto-posting.")
        bank_file = st.file_uploader("Statement bank/kustodian CSV", type=["csv"], key="portfolio_bank_statement_upload")
        bank_locale = st.selectbox("Format angka mutasi", ["auto", "id", "en"], key="portfolio_bank_statement_locale")
        bank_opening = st.number_input("Opening balance dari statement", min_value=0.0, value=0.0, key="portfolio_bank_opening")
        has_closing = st.checkbox("Saya memiliki closing balance resmi pada statement", key="portfolio_bank_has_closing")
        bank_closing = st.number_input("Closing balance resmi", min_value=0.0, value=0.0, key="portfolio_bank_closing") if has_closing else None
        bank_account = st.text_input("ID rekening pada statement", key="portfolio_bank_account").strip()
        ledger_account = st.text_input("ID rekening untuk ledger", key="portfolio_bank_ledger_account").strip()
        bank_currency = st.text_input("Mata uang statement (contoh IDR/USD)", key="portfolio_bank_currency").strip().upper()
        ledger_currency = st.text_input("Mata uang ledger", key="portfolio_bank_ledger_currency").strip().upper()
        bank_tolerance = st.number_input("Toleransi nominal mutasi", min_value=0.0, value=0.01, key="portfolio_bank_tolerance")
        bank_date_tolerance = st.number_input("Toleransi tanggal mutasi (hari)", min_value=0, max_value=30, value=1, key="portfolio_bank_date_tolerance")
        if st.button("Rekonsiliasi mutasi bank", key="portfolio_bank_reconcile"):
            for stale_key in ("portfolio_bank_recon_result", "portfolio_bank_statement_preview"):
                st.session_state.pop(stale_key, None)
            try:
                if bank_file is None:
                    raise ValueError("Unggah statement bank/kustodian CSV terlebih dahulu.")
                imported_bank = normalize_bank_statement(bank_file, locale=bank_locale)
                bank_result = reconcile_bank_cash_statement(
                    events if not events.empty else [],
                    imported_bank["rows"],
                    opening_balance=bank_opening,
                    reported_closing_balance=bank_closing,
                    cash_tolerance=bank_tolerance,
                    date_tolerance_days=int(bank_date_tolerance),
                    ledger_account_id=ledger_account,
                    bank_account_id=bank_account or imported_bank.get("account_id"),
                    ledger_currency=ledger_currency,
                    bank_currency=bank_currency or imported_bank.get("currency"),
                )
                st.session_state["portfolio_bank_statement_preview"] = imported_bank["rows"].copy()
                st.session_state["portfolio_bank_recon_result"] = bank_result
                _audit_cashflow(
                    owner, role, "BANK_CASH_STATEMENT_RECONCILIATION",
                    "portfolio_bank_statement", "cashflow_ledger",
                    {"status": bank_result["status"], "row_count": int(imported_bank["row_count"]),
                     "matched_count": int(bank_result["matched_count"]),
                     "unmatched_ledger_count": int(bank_result["unmatched_ledger_count"]),
                     "unmatched_bank_count": int(bank_result["unmatched_bank_count"]),
                     "ambiguous_match_count": int(bank_result["ambiguous_match_count"]),
                     "running_balance_exception_count": int(bank_result["running_balance_exception_count"]),
                     "closing_status": bank_result["closing_status"], "read_only": True},
                )
            except Exception as exc:
                st.error(f"Rekonsiliasi mutasi bank gagal: {type(exc).__name__}: {exc}")
        bank_preview = st.session_state.get("portfolio_bank_statement_preview")
        bank_report = st.session_state.get("portfolio_bank_recon_result")
        if isinstance(bank_preview, pd.DataFrame):
            st.markdown("**Preview mutasi bank (belum disimpan)**")
            st.dataframe(bank_preview, use_container_width=True, hide_index=True)
        if bank_report:
            st.caption(f"Status: {bank_report['status']} · Account verified: {bank_report['account_verified']} · Currency verified: {bank_report['currency_verified']}")
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Saldo akhir terhitung", f"{bank_report['calculated_closing_balance']:,.2f}")
            b2.metric("Mutasi cocok", bank_report["matched_count"])
            b3.metric("Pencocokan ambigu", bank_report["ambiguous_match_count"])
            b4.metric("Mutasi bank belum cocok", bank_report["unmatched_bank_count"])
            if bank_report["matches"] is not None and not bank_report["matches"].empty:
                st.markdown("**Hasil pencocokan ke ledger**")
                st.dataframe(bank_report["matches"], use_container_width=True, hide_index=True)
            st.metric("Saldo akhir resmi", bank_report["reported_closing_balance"] if bank_report["reported_closing_balance"] is not None else "Tidak diberikan")
            st.caption(f"Status closing balance: {bank_report['closing_status']} · Selisih: {bank_report['closing_difference'] if bank_report['closing_difference'] is not None else '—'}")
            st.markdown("**Pencocokan ledger ↔ bank**")
            st.dataframe(bank_report["matches"], use_container_width=True, hide_index=True)
            st.markdown("**Mutasi bank yang belum cocok**")
            st.dataframe(bank_report["unmatched_bank_rows"], use_container_width=True, hide_index=True)
            st.markdown("**Validasi running balance**")
            st.dataframe(bank_report["running_balance_checks"], use_container_width=True, hide_index=True)
            for warning in bank_report["warnings"]:
                st.warning(warning)
            broker_evidence = st.session_state.get("portfolio_broker_reconciliation_details")
            broker_import_preview = st.session_state.get("portfolio_broker_import_preview")
            if isinstance(bank_preview, pd.DataFrame) and isinstance(broker_evidence, pd.DataFrame):
                linkage = link_bank_references_to_broker(bank_preview, broker_evidence)
                st.session_state["portfolio_bank_broker_linkage"] = linkage
                st.markdown("**Tautan reference bank ↔ bukti broker**")
                st.caption(
                    f"Status: {linkage['status']} · Reference linked: {linkage['linked_count']} · "
                    f"Ambiguous: {linkage['ambiguous_count']} · Unlinked/unverified: {linkage['unlinked_count']}"
                )
                st.dataframe(linkage["details"], use_container_width=True, hide_index=True)
                st.download_button(
                    "Unduh bank-broker reference linkage CSV",
                    safe_csv_bytes(linkage["details"]),
                    file_name="bank_broker_reference_linkage.csv",
                    mime="text/csv",
                    key="portfolio_bank_broker_linkage_download",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "BANK_BROKER_REFERENCE_LINKAGE_EXPORT",
                        "bank_broker_reference_linkage", "cashflow_ledger",
                        {"linked_count": linkage["linked_count"],
                         "ambiguous_count": linkage["ambiguous_count"],
                         "unlinked_count": linkage["unlinked_count"]},
                    ),
                )
                for limitation in linkage["limitations"]:
                    st.caption(limitation)
            if isinstance(bank_preview, pd.DataFrame) and isinstance(broker_import_preview, pd.DataFrame):
                try:
                    batch_result = reconcile_settlement_batches(bank_preview, broker_import_preview)
                    st.session_state["portfolio_settlement_batch_result"] = batch_result
                    st.markdown("**Rekonsiliasi broker settlement batch (agregasi nominal net)**")
                    st.caption(
                        f"Status: {batch_result['status']} · Batch cocok: {batch_result['matched_count']} · "
                        f"Ambigu: {batch_result['ambiguous_count']} · Batch perlu review: {batch_result['unmatched_batch_count']}"
                    )
                    if not batch_result["batches"].empty:
                        st.dataframe(batch_result["batches"], use_container_width=True, hide_index=True)
                        st.download_button(
                            "Unduh settlement batch reconciliation CSV",
                            safe_csv_bytes(batch_result["batches"]),
                            file_name="broker_settlement_batch_reconciliation.csv",
                            mime="text/csv",
                            key="portfolio_settlement_batch_export",
                            on_click=lambda: _audit_cashflow(
                                owner, role, "BROKER_SETTLEMENT_BATCH_RECONCILIATION_EXPORT",
                                "broker_settlement_batch_reconciliation", "cashflow_ledger",
                                {"matched_count": batch_result["matched_count"],
                                 "ambiguous_count": batch_result["ambiguous_count"],
                                 "unmatched_batch_count": batch_result["unmatched_batch_count"]},
                            ),
                        )
                    for limitation in batch_result["limitations"]:
                        st.caption(limitation)
                except Exception as exc:
                    st.warning(f"Settlement batch belum dapat direkonsiliasi: {type(exc).__name__}: {exc}")

    if not events.empty:
        st.markdown("**Rekonsiliasi saldo kas & saham**")
        opening_cash = st.number_input(
            "Saldo kas awal sebelum event pertama", min_value=0.0, value=0.0,
            key="portfolio_cashflow_opening_cash",
        )
        opening_positions_raw = st.text_input(
            "Saldo saham awal (format TICKER:jumlah, pisahkan koma)",
            value="", key="portfolio_cashflow_opening_positions",
            help="Contoh: BBCA:100, TLKM:50. Isi bila histori event dimulai setelah Anda sudah memiliki saham.",
        )
        if st.button("Rekonsiliasi cash & holdings", key="portfolio_cashflow_reconcile"):
            try:
                opening_positions = {}
                if opening_positions_raw.strip():
                    for item in opening_positions_raw.split(","):
                        parts = item.strip().split(":")
                        if len(parts) != 2 or not parts[0].strip():
                            raise ValueError("Format saldo saham awal harus TICKER:jumlah.")
                        symbol, shares = parts[0].strip().upper(), float(parts[1].strip())
                        if symbol in opening_positions:
                            raise ValueError(f"Ticker saldo awal duplikat: {symbol}.")
                        if not math.isfinite(shares) or shares <= 0:
                            raise ValueError(f"Jumlah saham awal {symbol} harus positif.")
                        opening_positions[symbol] = shares
                reconciliation = reconcile_portfolio_ledger(
                    events, initial_cash=opening_cash, initial_positions=opening_positions
                )
                st.metric("Saldo kas hasil rekonsiliasi", f"{reconciliation['cash_balance']:,.2f}")
                holdings = pd.DataFrame([
                    {"Ticker": ticker, "Shares": shares}
                    for ticker, shares in reconciliation["positions"].items()
                ])
                st.dataframe(holdings, use_container_width=True, hide_index=True)
                for warning in reconciliation["warnings"]:
                    st.warning(warning)
                st.caption(reconciliation["limitations"])

                st.markdown("**Settlement accounting · trade date vs settlement date**")
                settlement_as_of = st.date_input(
                    "Tanggal posisi settlement",
                    key="portfolio_settlement_cash_as_of",
                    help="Rekonstruksi hanya memakai event sampai tanggal ini. Settlement setelah tanggal ini tetap menjadi payable/receivable.",
                )
                if st.button("Hitung settled & unsettled cash", key="portfolio_settlement_cash_run"):
                    st.session_state.pop("portfolio_settlement_cash_replay", None)
                    try:
                        settlement_opening_positions = {}
                        if opening_positions_raw.strip():
                            for item in opening_positions_raw.split(","):
                                parts = item.strip().split(":")
                                if len(parts) != 2 or not parts[0].strip():
                                    raise ValueError("Format saldo saham awal harus TICKER:jumlah.")
                                symbol, shares = parts[0].strip().upper(), float(parts[1].strip())
                                if symbol in settlement_opening_positions or not math.isfinite(shares) or shares < 0:
                                    raise ValueError("Posisi awal harus unik dan jumlahnya finite non-negatif.")
                                settlement_opening_positions[symbol] = shares
                        settlement_result = reconcile_settlement_cash(
                            events, as_of_date=settlement_as_of,
                            initial_cash=opening_cash,
                            initial_positions=settlement_opening_positions,
                        )
                        lifecycle_audit = build_transaction_lifecycle_audit(
                            stored_events, as_of_date=settlement_as_of,
                        )
                        st.session_state["portfolio_settlement_cash_replay"] = settlement_result
                        st.session_state["portfolio_transaction_lifecycle_audit"] = {
                            "as_of_date": lifecycle_audit["as_of_date"],
                            "records": lifecycle_audit["records"].copy(),
                            "status_counts": dict(lifecycle_audit["status_counts"]),
                            "event_count": lifecycle_audit["event_count"],
                            "potential_duplicate_count": lifecycle_audit["potential_duplicate_count"],
                            "limitations": list(lifecycle_audit["limitations"]),
                        }
                        _audit_cashflow(
                            owner, role, "PORTFOLIO_SETTLEMENT_CASH_REPLAY",
                            "portfolio_settlement_reconciliation", "cashflow_ledger",
                            {
                                "as_of_date": settlement_result["as_of_date"],
                                "status": settlement_result["status"],
                                "event_count": settlement_result["event_count"],
                                "pending_settlement_count": len(settlement_result["pending_settlements"]),
                                "settled_cash": settlement_result["settled_cash"],
                                "available_cash": settlement_result["available_cash"],
                                "lifecycle_audit_event_count": lifecycle_audit["event_count"],
                                "lifecycle_audit_potential_duplicates": lifecycle_audit["potential_duplicate_count"],
                                "lifecycle_audit_status_counts": lifecycle_audit["status_counts"],
                                "fingerprint_algorithm": "SHA-256",
                            },
                        )
                    except Exception as exc:
                        st.error(f"Settlement cash replay gagal: {type(exc).__name__}: {exc}")
                settlement_result = st.session_state.get("portfolio_settlement_cash_replay")
                if settlement_result:
                    st.caption(
                        f"Status: {settlement_result['status']} · "
                        f"As of: {settlement_result['as_of_date']} · "
                        f"Event diproses: {settlement_result['event_count']}"
                    )
                    s1, s2, s3, s4 = st.columns(4)
                    s1.metric("Settled cash", f"{settlement_result['settled_cash']:,.2f}")
                    s2.metric("Available cash", f"{settlement_result['available_cash']:,.2f}")
                    s3.metric("Unsettled receivables", f"{settlement_result['unsettled_receivables']:,.2f}")
                    s4.metric("Unsettled payables", f"{settlement_result['unsettled_payables']:,.2f}")
                    st.metric("Net cash including pending", f"{settlement_result['net_cash_including_pending']:,.2f}")
                    pending_settlements = settlement_result["pending_settlements"]
                    if not pending_settlements.empty:
                        st.markdown("**Pending settlement details**")
                        st.dataframe(pending_settlements, use_container_width=True, hide_index=True)
                        st.download_button(
                            "Unduh pending settlement CSV",
                            safe_csv_bytes(pending_settlements),
                            file_name="portfolio_pending_settlements.csv",
                            mime="text/csv",
                            key="portfolio_pending_settlement_export",
                            on_click=lambda: _audit_cashflow(
                                owner, role, "PORTFOLIO_PENDING_SETTLEMENT_EXPORT",
                                "portfolio_settlement_reconciliation", "cashflow_ledger",
                                {"format": "csv", "row_count": len(pending_settlements),
                                 "as_of_date": settlement_result["as_of_date"]},
                            ),
                        )
                    st.markdown("**Settlement cash timeline**")
                    st.dataframe(settlement_result["timeline"], use_container_width=True)
                    for limitation in settlement_result.get("limitations", []):
                        st.caption(limitation)

                st.markdown("**Transaction lifecycle audit register · row-level evidence**")
                try:
                    lifecycle_audit = build_transaction_lifecycle_audit(
                        events, as_of_date=settlement_as_of,
                    )
                    audit_records = lifecycle_audit["records"]
                    status_summary = " · ".join(
                        f"{status}: {count}"
                        for status, count in lifecycle_audit["status_counts"].items()
                    ) or "Belum ada event"
                    st.caption(
                        f"As of {lifecycle_audit['as_of_date']} · "
                        f"{lifecycle_audit['event_count']} event · "
                        f"{lifecycle_audit['potential_duplicate_count']} potensi duplikat"
                    )
                    if status_summary:
                        st.caption(status_summary)
                    if not audit_records.empty:
                        st.dataframe(audit_records, use_container_width=True, hide_index=True)
                        st.download_button(
                            "Unduh transaction lifecycle audit CSV",
                            safe_csv_bytes(audit_records),
                            file_name="portfolio_transaction_lifecycle_audit.csv",
                            mime="text/csv",
                            key="portfolio_transaction_lifecycle_audit_export",
                            on_click=lambda: _audit_cashflow(
                                owner, role, "PORTFOLIO_TRANSACTION_LIFECYCLE_AUDIT_EXPORT",
                                "portfolio_transaction_lifecycle_audit", "cashflow_ledger",
                                {"format": "csv", "row_count": len(audit_records),
                                 "potential_duplicate_count": lifecycle_audit["potential_duplicate_count"],
                                 "as_of_date": lifecycle_audit["as_of_date"]},
                            ),
                        )
                    for limitation in lifecycle_audit.get("limitations", []):
                        st.caption(limitation)
                except Exception as exc:
                    st.warning(f"Transaction lifecycle audit belum dapat dibentuk: {type(exc).__name__}.")

                st.markdown("**Tax lot & realized profit/loss**")
                tax_method = st.selectbox(
                    "Metode cost basis", ["FIFO", "AVERAGE_COST"],
                    key="portfolio_tax_lot_method",
                    help="FIFO memakai lot pembelian tertua; Average Cost memakai biaya rata-rata tertimbang.",
                )
                opening_lots_raw = st.text_input(
                    "Tax lot awal (format TICKER:jumlah:biaya_per_saham; pisahkan dengan koma)",
                    value="", key="portfolio_tax_lot_opening",
                    help="Contoh: BBCA:100:8500, TLKM:50:3000. Isi hanya saham yang dibeli sebelum histori ledger; karena tanggal perolehan tidak diketahui, lot awal diperlakukan sebagai lot tertua.",
                )
                if st.button("Hitung realized P&L & tax lots", key="portfolio_tax_lot_calculate"):
                    try:
                        opening_lots = []
                        if opening_lots_raw.strip():
                            for item in opening_lots_raw.split(","):
                                parts = [part.strip() for part in item.split(":")]
                                if len(parts) != 3 or not parts[0]:
                                    raise ValueError("Format tax lot awal harus TICKER:jumlah:biaya_per_saham.")
                                symbol, shares, unit_cost = parts[0].upper(), float(parts[1]), float(parts[2])
                                opening_lots.append({
                                    "ticker": symbol, "quantity": shares,
                                    "unit_cost": unit_cost, "acquisition_date": "",
                                })
                        tax_result = calculate_tax_lots(
                            events, method=tax_method, opening_lots=opening_lots,
                        )
                        st.session_state["portfolio_tax_lot_realized_frame"] = tax_result["realized_trades"].copy()
                        st.session_state["portfolio_tax_lot_open_lots_frame"] = tax_result["open_lots"].copy()
                        st.session_state["portfolio_tax_lot_metrics"] = {
                            "method": tax_result["method"],
                            "realized_pnl": tax_result["realized_pnl"],
                            "realized_cost_basis": tax_result["realized_cost_basis"],
                            "realized_sale_proceeds": tax_result["realized_sale_proceeds"],
                            "open_cost_basis": tax_result["open_cost_basis"],
                        }
                        m1, m2, m3 = st.columns(3)
                        m1.metric("Realized P&L", f"{tax_result['realized_pnl']:,.2f}")
                        m2.metric("Cost basis terjual", f"{tax_result['realized_cost_basis']:,.2f}")
                        m3.metric("Cost basis tersisa", f"{tax_result['open_cost_basis']:,.2f}")
                        st.caption(
                            f"Metode {tax_result['method']} · Proceeds penjualan "
                            f"{tax_result['realized_sale_proceeds']:,.2f}"
                        )
                        st.markdown("**Rincian realized trades**")
                        st.dataframe(tax_result["realized_trades"], use_container_width=True, hide_index=True)
                        st.markdown("**Tax lots tersisa**")
                        st.dataframe(tax_result["open_lots"], use_container_width=True, hide_index=True)
                        for warning in tax_result["warnings"]:
                            st.warning(warning)
                        st.caption(tax_result["limitations"])
                    except Exception as exc:
                        st.error(f"Tax lot tidak dapat dihitung: {type(exc).__name__}: {exc}")
            except Exception as exc:
                st.error(f"Rekonsiliasi gagal: {type(exc).__name__}: {exc}")

    st.divider()
    with st.expander("Bandingkan saldo akhir dengan snapshot broker", expanded=False):
        st.caption("Read-only: membandingkan saldo hasil ledger dengan snapshot broker; tidak mengubah transaksi tersimpan.")
        c1, c2 = st.columns(2)
        broker_cash = c1.number_input("Saldo kas broker", min_value=0.0, value=0.0, key="snapshot_broker_cash")
        broker_currency = c2.selectbox("Mata uang broker", ["IDR", "USD"], key="snapshot_broker_currency")
        broker_date = st.date_input("Tanggal cut-off broker", key="snapshot_broker_date")
        ledger_account_id = st.text_input("ID rekening ledger (opsional)", key="snapshot_ledger_account_id").strip()
        broker_account_id = st.text_input("ID rekening broker (opsional)", key="snapshot_broker_account_id").strip()
        holdings_raw = st.text_area(
            "Holdings broker (TICKER,SHARES per baris)", value="",
            key="snapshot_broker_holdings", help="Contoh format: BBCA,100 lalu TLKM,50. Masukkan jumlah saham, bukan nilai pasar.",
        )
        opening_cash = st.number_input("Saldo kas awal ledger", min_value=0.0, value=0.0, key="snapshot_ledger_opening_cash")
        opening_raw = st.text_input("Saldo saham awal ledger (TICKER:jumlah, pisahkan koma)", key="snapshot_ledger_opening_positions")
        ledger_date = st.date_input("Tanggal posisi ledger", key="snapshot_ledger_date")
        ledger_currency = st.selectbox("Mata uang ledger", ["IDR", "USD"], key="snapshot_ledger_currency")
        cash_tol = st.number_input("Toleransi selisih kas", min_value=0.0, value=0.0, key="snapshot_cash_tolerance")
        share_tol = st.number_input("Toleransi selisih saham", min_value=0.0, value=0.00000001, format="%.8f", key="snapshot_share_tolerance")
        date_tol = st.number_input("Toleransi beda tanggal (hari)", min_value=0, max_value=30, value=0, key="snapshot_date_tolerance")
        if st.button("Bandingkan snapshot broker", key="snapshot_broker_compare"):
            # Never leave an earlier successful report visible after a failed new attempt.
            for stale_key in (
                "snapshot_broker_summary", "snapshot_broker_details",
                "snapshot_broker_excluded_future_events",
            ):
                st.session_state.pop(stale_key, None)
            try:
                opening_positions = {}
                for item in opening_raw.split(",") if opening_raw.strip() else []:
                    parts = item.strip().split(":")
                    if len(parts) != 2 or not parts[0].strip():
                        raise ValueError("Format saldo saham awal harus TICKER:jumlah.")
                    symbol, quantity = parts[0].strip().upper(), float(parts[1])
                    if symbol in opening_positions or not math.isfinite(quantity) or quantity < 0:
                        raise ValueError(f"Saldo awal {symbol} duplikat atau tidak valid.")
                    opening_positions[symbol] = quantity
                broker_positions = []
                for line_no, line in enumerate(holdings_raw.splitlines(), 1):
                    if not line.strip():
                        continue
                    parts = [part.strip() for part in line.split(",")]
                    if len(parts) != 2 or not parts[0]:
                        raise ValueError(f"Baris holdings {line_no} harus TICKER,SHARES.")
                    broker_positions.append({"ticker": parts[0], "shares": float(parts[1])})
                event_dates = pd.to_datetime(events["date"], errors="coerce").dt.date
                ledger_events = events.loc[event_dates <= ledger_date].copy()
                excluded_future_events = int((event_dates > ledger_date).sum())
                ledger_result = reconcile_portfolio_ledger(
                    ledger_events, initial_cash=opening_cash, initial_positions=opening_positions
                )
                result = reconcile_broker_snapshot(
                    ledger_cash=ledger_result["cash_balance"], ledger_positions=ledger_result["positions"],
                    broker_cash=broker_cash, broker_positions=broker_positions,
                    ledger_currency=ledger_currency, broker_currency=broker_currency,
                    ledger_as_of_date=ledger_date, broker_as_of_date=broker_date,
                    cash_tolerance=cash_tol, shares_tolerance=share_tol, date_tolerance_days=int(date_tol),
                    ledger_account_id=ledger_account_id, broker_account_id=broker_account_id,
                )
                exception_report = classify_snapshot_exceptions(result["details"])
                st.session_state["snapshot_broker_details"] = exception_report["details"].copy()
                st.session_state["snapshot_broker_summary"] = {
                    key: result[key] for key in (
                        "status", "cash_difference", "matched_count", "exception_count",
                        "warnings", "method", "ledger_currency", "broker_currency",
                        "ledger_account_id", "broker_account_id", "account_verified",
                        "ledger_as_of_date", "broker_as_of_date", "date_difference_days",
                        "comparable", "read_only",
                    )
                }
                st.session_state["snapshot_broker_summary"]["ledger_event_count"] = ledger_result["event_count"]
                st.session_state["snapshot_broker_summary"]["ledger_warnings"] = list(ledger_result["warnings"])
                st.session_state["snapshot_broker_summary"]["priority_counts"] = exception_report["priority_counts"]
                st.session_state["snapshot_broker_summary"]["action_required_count"] = exception_report["action_required_count"]
                st.session_state["snapshot_broker_excluded_future_events"] = excluded_future_events
                _audit_cashflow(
                    owner, role, "BROKER_SNAPSHOT_RECONCILIATION",
                    "portfolio_broker_snapshot", "cashflow_ledger",
                    {
                        "status": str(result["status"]),
                        "comparable": bool(result["comparable"]),
                        "ledger_currency": str(result["ledger_currency"]),
                        "broker_currency": str(result["broker_currency"]),
                        "ledger_account_id": result["ledger_account_id"],
                        "broker_account_id": result["broker_account_id"],
                        "account_verified": bool(result["account_verified"]),
                        "ledger_as_of_date": str(result["ledger_as_of_date"]),
                        "broker_as_of_date": str(result["broker_as_of_date"]),
                        "date_difference_days": int(result["date_difference_days"]),
                        "ledger_event_count": int(ledger_result["event_count"]),
                        "excluded_future_event_count": excluded_future_events,
                        "matched_count": int(result["matched_count"]),
                        "exception_count": int(result["exception_count"]),
                        "priority_counts": {
                            str(key): int(value)
                            for key, value in exception_report["priority_counts"].items()
                        },
                        "action_required_count": int(exception_report["action_required_count"]),
                        "read_only": True,
                    },
                )
            except Exception as exc:
                st.error(f"Snapshot reconciliation gagal: {type(exc).__name__}: {exc}")
        summary = st.session_state.get("snapshot_broker_summary") or {}
        details = st.session_state.get("snapshot_broker_details")
        if summary:
            m1, m2, m3 = st.columns(3)
            m1.metric("Status", summary["status"])
            m2.metric("Baris cocok", summary["matched_count"])
            m3.metric("Pengecualian", summary["exception_count"])
            st.caption(
                f"Cut-off ledger: {summary['ledger_as_of_date']} ({summary['ledger_currency']}) · "
                f"Snapshot broker: {summary['broker_as_of_date']} ({summary['broker_currency']}) · "
                f"Rekening ledger/broker: {summary.get('ledger_account_id') or 'belum diisi'} / {summary.get('broker_account_id') or 'belum diisi'} · "
                f"Account verified: {summary.get('account_verified', False)} · "
                f"Selisih tanggal: {summary['date_difference_days']} hari · "
                f"Event ledger yang digunakan: {summary['ledger_event_count']}"
            )
            if summary["ledger_warnings"]:
                with st.expander("Peringatan rekonstruksi ledger", expanded=False):
                    for warning in summary["ledger_warnings"]:
                        st.warning(warning)
            if summary["cash_difference"] is not None:
                st.metric("Selisih kas (broker − ledger)", f"{summary['cash_difference']:,.2f}")
            for warning in summary["warnings"]:
                st.warning(warning)
            excluded_count = int(st.session_state.get("snapshot_broker_excluded_future_events", 0))
            if excluded_count:
                st.info(f"{excluded_count} event setelah tanggal posisi ledger tidak disertakan dalam rekonstruksi.")
            priority_counts = summary.get("priority_counts", {})
            p1, p2, p3, p4 = st.columns(4)
            p1.metric("Blocker", priority_counts.get("BLOCKER", 0))
            p2.metric("Critical", priority_counts.get("CRITICAL", 0))
            p3.metric("Warning", priority_counts.get("WARNING", 0))
            p4.metric("Perlu tindakan", summary.get("action_required_count", 0))
            if isinstance(details, pd.DataFrame):
                priority_filter = st.selectbox(
                    "Filter prioritas pengecualian",
                    ["Semua", "BLOCKER", "CRITICAL", "WARNING", "MATCHED"],
                    key="snapshot_broker_priority_filter",
                )
                visible_details = details if priority_filter == "Semua" else details.loc[details["priority"] == priority_filter]
                st.dataframe(visible_details, use_container_width=True, hide_index=True)
                st.download_button(
                    "Unduh laporan snapshot CSV", safe_csv_bytes(visible_details),
                    file_name="broker_snapshot_exception_report.csv", mime="text/csv",
                    key="snapshot_broker_download",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "BROKER_SNAPSHOT_EXCEPTION_EXPORT",
                        "portfolio_broker_snapshot_report", "cashflow_ledger",
                        {
                            "format": "csv", "filter": priority_filter,
                            "row_count": len(visible_details), "status": str(summary["status"]),
                            "ledger_as_of_date": str(summary["ledger_as_of_date"]),
                            "broker_as_of_date": str(summary["broker_as_of_date"]),
                        },
                    ),
                )
                st.caption("Urutan laporan: blocker → critical → warning → matched. Rekomendasi adalah panduan pemeriksaan, bukan instruksi koreksi otomatis.")
            st.caption(summary["method"])
            try:
                split_bridge = explain_split_related_position_differences(
                    {
                        "comparable": bool(summary.get("comparable")),
                        "account_verified": bool(summary.get("account_verified")),
                        "ledger_as_of_date": summary.get("ledger_as_of_date"),
                        "broker_as_of_date": summary.get("broker_as_of_date"),
                        "details": details,
                    },
                    list_corporate_action_events(owner),
                    shares_tolerance=float(st.session_state.get("snapshot_share_tolerance", 1e-8)),
                )
                st.markdown("**Corporate action bridge · stock split terhadap selisih jumlah saham**")
                st.caption(
                    f"{split_bridge['status']} · Selisih terjelaskan: {split_bridge['explained_count']} · "
                    f"Masih perlu review: {split_bridge['review_count']}"
                )
                if not split_bridge["details"].empty:
                    st.dataframe(split_bridge["details"], use_container_width=True, hide_index=True)
                    st.download_button(
                        "Unduh split position bridge CSV",
                        safe_csv_bytes(split_bridge["details"]),
                        file_name="corporate_action_position_bridge.csv",
                        mime="text/csv",
                        key="snapshot_split_position_bridge_download",
                        on_click=lambda: _audit_cashflow(
                            owner, role, "CORPORATE_ACTION_POSITION_BRIDGE_EXPORT",
                            "corporate_action_position_bridge", "cashflow_ledger",
                            {"explained_count": split_bridge["explained_count"],
                             "review_count": split_bridge["review_count"]},
                        ),
                    )
                for limitation in split_bridge["limitations"]:
                    st.caption(limitation)
                _audit_cashflow(
                    owner, role, "CORPORATE_ACTION_POSITION_BRIDGE_VIEWED",
                    "corporate_action_position_bridge", "cashflow_ledger",
                    {"status": split_bridge["status"],
                     "explained_count": split_bridge["explained_count"],
                     "review_count": split_bridge["review_count"]},
                )
            except Exception as exc:
                st.warning(f"Corporate action position bridge belum tersedia: {type(exc).__name__}: {exc}")

    st.divider()
    with st.expander("Portfolio Performance Attribution (realized + unrealized P&L)", expanded=False):
        st.caption(
            "Menggabungkan realized P&L dari tax lots, unrealized P&L dari harga pasar yang Anda masukkan, "
            "dividen, fee dan pajak ledger. Gunakan satu mata uang dan tanggal cut-off yang sama."
        )
        performance_date = st.date_input("Tanggal snapshot kinerja", key="portfolio_performance_as_of")
        performance_method = st.selectbox(
            "Metode cost basis kinerja", ["FIFO", "AVERAGE_COST"],
            key="portfolio_performance_method",
        )
        performance_opening_raw = st.text_area(
            "Opening tax lots (TICKER:jumlah:biaya_per_saham; pisahkan koma)",
            value="", key="portfolio_performance_opening_lots",
            help="Isi posisi yang sudah ada sebelum histori ledger. Contoh: BBCA:100:8500, TLKM:50:3000.",
        )
        performance_prices_raw = st.text_area(
            "Harga pasar snapshot (TICKER:HARGA; pisahkan koma)",
            value="", key="portfolio_performance_market_prices",
            help="Masukkan harga terakhir yang sudah diverifikasi. Contoh: BBCA:9200, TLKM:3100.",
        )
        if st.button("Hitung portfolio performance", key="portfolio_performance_calculate"):
            for stale_key in ("portfolio_performance_summary", "portfolio_performance_holdings"):
                st.session_state.pop(stale_key, None)
            try:
                opening_lots = []
                for item in performance_opening_raw.split(",") if performance_opening_raw.strip() else []:
                    parts = [part.strip() for part in item.split(":")]
                    if len(parts) != 3 or not parts[0]:
                        raise ValueError("Format opening tax lot harus TICKER:jumlah:biaya_per_saham.")
                    opening_lots.append({
                        "ticker": parts[0].upper(), "quantity": float(parts[1]),
                        "unit_cost": float(parts[2]), "acquisition_date": "",
                    })
                market_prices = {}
                for item in performance_prices_raw.split(",") if performance_prices_raw.strip() else []:
                    parts = [part.strip() for part in item.split(":")]
                    if len(parts) != 2 or not parts[0]:
                        raise ValueError("Format harga pasar harus TICKER:HARGA.")
                    symbol = parts[0].upper()
                    if symbol in market_prices:
                        raise ValueError(f"Ticker harga pasar duplikat: {symbol}.")
                    market_prices[symbol] = float(parts[1])
                event_dates = pd.to_datetime(events["date"], errors="coerce")
                if event_dates.isna().any():
                    raise ValueError("Tanggal event ledger tidak valid; perbaiki sebelum menghitung snapshot.")
                performance_events = events.loc[event_dates.dt.date <= performance_date].copy()
                tax_result = calculate_tax_lots(
                    performance_events, method=performance_method, opening_lots=opening_lots,
                )
                performance = calculate_portfolio_performance_snapshot(
                    tax_result, performance_events, market_prices, as_of_date=performance_date,
                )
                broker_evidence_details = st.session_state.get("portfolio_broker_reconciliation_details")
                if isinstance(broker_evidence_details, pd.DataFrame) and not broker_evidence_details.empty:
                    broker_evidence_details = broker_evidence_details.copy()
                    internal_dates = pd.to_datetime(
                        broker_evidence_details["internal_date"], errors="coerce"
                    ).dt.date
                    broker_dates = pd.to_datetime(
                        broker_evidence_details["broker_date"], errors="coerce"
                    ).dt.date
                    evidence_dates = internal_dates.where(internal_dates.notna(), broker_dates)
                    broker_evidence_details = broker_evidence_details.loc[
                        evidence_dates.notna() & (evidence_dates <= performance_date)
                    ].copy()
                else:
                    broker_evidence_details = pd.DataFrame()
                broker_performance_evidence = build_broker_performance_evidence(
                    tax_result, performance, broker_evidence_details,
                )
                st.session_state["portfolio_performance_broker_evidence"] = {
                    "status": broker_performance_evidence["status"],
                    "realized_trade_count": broker_performance_evidence["realized_trade_count"],
                    "realized_trades_with_broker_match": broker_performance_evidence["realized_trades_with_broker_match"],
                    "realized_trade_broker_coverage_pct": broker_performance_evidence["realized_trade_broker_coverage_pct"],
                    "event_coverage": broker_performance_evidence["event_coverage"].copy(),
                    "realized_trade_evidence": broker_performance_evidence["realized_trade_evidence"].copy(),
                    "limitations": list(broker_performance_evidence["limitations"]),
                    "double_counting_prevented": True,
                }
                st.session_state["portfolio_performance_summary"] = {
                    key: performance[key] for key in (
                        "as_of_date", "market_value", "open_cost_basis", "unrealized_pnl",
                        "realized_pnl", "realized_sale_proceeds", "dividend_income",
                        "fees", "taxes", "fees_and_taxes", "total_profit_including_dividends",
                        "total_return_on_recorded_cost_basis_pct", "unused_price_tickers",
                        "limitations",
                    )
                }
                st.session_state["portfolio_performance_holdings"] = performance["holdings"].copy()
                _audit_cashflow(
                    owner, role, "PORTFOLIO_PERFORMANCE_SNAPSHOT",
                    "portfolio_performance", "cashflow_ledger",
                    {
                        "as_of_date": str(performance_date),
                        "method": performance_method,
                        "event_count": int(len(performance_events)),
                        "holding_count": int(len(performance["holdings"])),
                        "priced_holding_count": int(len(performance["holdings"])),
                        "unused_price_count": int(len(performance["unused_price_tickers"])),
                        "broker_evidence_status": broker_performance_evidence["status"],
                        "realized_trade_broker_match_count": broker_performance_evidence["realized_trades_with_broker_match"],
                        "realized_trade_broker_coverage_pct": broker_performance_evidence["realized_trade_broker_coverage_pct"],
                        "double_counting_prevented": True,
                    },
                )
            except Exception as exc:
                st.error(f"Portfolio performance tidak dapat dihitung: {type(exc).__name__}: {exc}")
        performance_summary = st.session_state.get("portfolio_performance_summary") or {}
        performance_holdings = st.session_state.get("portfolio_performance_holdings")
        if performance_summary:
            st.caption(f"Snapshot per {performance_summary['as_of_date']} · metode {performance_method}")
            m1, m2, m3 = st.columns(3)
            m1.metric("Realized P&L", f"{performance_summary['realized_pnl']:,.2f}")
            m2.metric("Unrealized P&L", f"{performance_summary['unrealized_pnl']:,.2f}")
            m3.metric("Total P&L + dividen", f"{performance_summary['total_profit_including_dividends']:,.2f}")
            m4, m5, m6 = st.columns(3)
            m4.metric("Market value saham", f"{performance_summary['market_value']:,.2f}")
            m5.metric("Dividen", f"{performance_summary['dividend_income']:,.2f}")
            return_pct = performance_summary["total_return_on_recorded_cost_basis_pct"]
            m6.metric("Return atas cost basis", f"{return_pct:.2f}%" if return_pct is not None else "N/A")
            st.caption(
                f"Cost basis terbuka: {performance_summary['open_cost_basis']:,.2f} · "
                f"Fee: {performance_summary['fees']:,.2f} · Pajak: {performance_summary['taxes']:,.2f}"
            )
            if performance_summary["unused_price_tickers"]:
                st.warning("Harga pasar tidak digunakan karena ticker tidak memiliki open lot: " +
                           ", ".join(performance_summary["unused_price_tickers"]))
            if isinstance(performance_holdings, pd.DataFrame):
                st.dataframe(performance_holdings, use_container_width=True, hide_index=True)
                st.download_button(
                    "Unduh performance attribution CSV", safe_csv_bytes(performance_holdings),
                    file_name="portfolio_performance_attribution.csv", mime="text/csv",
                    key="portfolio_performance_export",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "PORTFOLIO_PERFORMANCE_EXPORT",
                        "portfolio_performance", "cashflow_ledger",
                        {"format": "csv", "row_count": len(performance_holdings),
                         "as_of_date": str(performance_summary["as_of_date"])},
                    ),
                )
            broker_evidence = st.session_state.get("portfolio_performance_broker_evidence") or {}
            if broker_evidence:
                st.markdown("**Broker evidence × realized P&L / tax lots**")
                coverage_pct = broker_evidence.get("realized_trade_broker_coverage_pct")
                coverage_label = f"{coverage_pct:.1f}%" if coverage_pct is not None else "N/A"
                st.caption(
                    f"Status bukti: {broker_evidence.get('status')} · "
                    f"SELL cocok broker: {broker_evidence.get('realized_trades_with_broker_match', 0)} / "
                    f"{broker_evidence.get('realized_trade_count', 0)} ({coverage_label})"
                )
                st.caption(
                    "Angka P&L, dividen, fee, dan pajak tetap berasal dari ledger internal. "
                    "Statement broker hanya menguatkan atau menandai pengecualian; tidak ditambahkan ulang."
                )
                evidence_events = broker_evidence.get("event_coverage")
                if isinstance(evidence_events, pd.DataFrame) and not evidence_events.empty:
                    st.markdown("**Coverage bukti per jenis event**")
                    st.dataframe(evidence_events, use_container_width=True, hide_index=True)
                realized_evidence = broker_evidence.get("realized_trade_evidence")
                if isinstance(realized_evidence, pd.DataFrame) and not realized_evidence.empty:
                    st.markdown("**Bukti broker untuk setiap realized SELL**")
                    st.dataframe(realized_evidence, use_container_width=True, hide_index=True)
                    st.download_button(
                        "Unduh realized P&L broker evidence CSV",
                        safe_csv_bytes(realized_evidence),
                        file_name="realized_pnl_broker_evidence.csv",
                        mime="text/csv",
                        key="portfolio_realized_broker_evidence_export",
                        on_click=lambda: _audit_cashflow(
                            owner, role, "PORTFOLIO_REALIZED_BROKER_EVIDENCE_EXPORT",
                            "portfolio_performance_broker_evidence", "cashflow_ledger",
                            {"format": "csv", "row_count": len(realized_evidence),
                             "as_of_date": str(performance_summary["as_of_date"])},
                        ),
                    )
                for note in broker_evidence.get("limitations", []):
                    st.caption(note)
            st.caption(performance_summary["limitations"])

    st.divider()
    with st.expander("Executive Portfolio Review · consolidated monitoring", expanded=False):
        st.caption(
            "Menggabungkan output yang sudah dihitung pada Portfolio & Risk Management dan "
            "Portfolio Performance Attribution. Nilai IDR/USD tetap dipisah dan coverage ditampilkan."
        )
        try:
            executive_review = build_executive_portfolio_review(
                st.session_state.get("portfolio_performance_summary"),
                st.session_state.get("portfolio_performance_holdings"),
                st.session_state.get("portfolio_risk_report_frame"),
                st.session_state.get("portfolio_exposure_report_frame"),
                st.session_state.get("portfolio_cashflow_twr_result"),
                st.session_state.get("portfolio_cashflow_xirr_result"),
            )
            st.metric("Executive review status", executive_review["review_status"])
            if executive_review["performance_available"]:
                st.caption(f"Performance snapshot: {executive_review['as_of_date']}")
                e1, e2, e3 = st.columns(3)
                e1.metric("Market value", f"{executive_review['performance']['market_value']:,.2f}" if executive_review["performance"]["market_value"] is not None else "N/A")
                e2.metric("Total P&L + dividen", f"{executive_review['performance']['total_profit_including_dividends']:,.2f}" if executive_review["performance"]["total_profit_including_dividends"] is not None else "N/A")
                e3.metric("Return recorded cost basis", f"{executive_review['performance']['total_return_on_recorded_cost_basis_pct']:.2f}%" if executive_review["performance"]["total_return_on_recorded_cost_basis_pct"] is not None else "N/A")
            return_metrics = executive_review["return_metrics"]
            r1, r2 = st.columns(2)
            r1.metric("TWR kumulatif", f"{return_metrics['twr_pct']:.2f}%" if return_metrics["twr_pct"] is not None else "Belum dihitung")
            r2.metric("XIRR tahunan", f"{return_metrics['xirr_pct']:.2f}%" if return_metrics["xirr_pct"] is not None else "Belum dihitung")
            st.caption("TWR/XIRR hanya ditampilkan setelah perhitungan berhasil pada sesi ini; tidak digantikan oleh return cost-basis.")
            st.caption("Mata uang tersedia: " + (", ".join(executive_review["currencies"]) if executive_review["currencies"] else "belum tersedia"))
            if executive_review["risk_by_currency"]:
                st.markdown("**Risk metrics per mata uang**")
                st.dataframe(pd.DataFrame(executive_review["risk_by_currency"]), use_container_width=True, hide_index=True)
            if executive_review["position_exposure"]:
                st.markdown("**Position exposure**")
                st.dataframe(pd.DataFrame(executive_review["position_exposure"]), use_container_width=True, hide_index=True)

            st.divider()
            st.markdown("**Executive Investment Intelligence · valuation × thesis × portfolio**")
            thesis_record = st.session_state.get("executive_thesis_record") or {}
            thesis_support = st.session_state.get("executive_thesis_support") or {}
            if thesis_record.get("owner_subject_id") != owner:
                thesis_record, thesis_support = {}, {}
            corporate_action_review = {}
            try:
                corporate_events = list_corporate_action_events(owner)
                portfolio_events = list_events(owner)
                corporate_action_review = build_corporate_action_portfolio_reconciliation(
                    portfolio_events, corporate_events
                )
            except Exception as exc:
                st.warning(
                    "Corporate action reconciliation belum tersedia pada sesi ini "
                    f"({type(exc).__name__})."
                )
            broker_metrics = st.session_state.get("portfolio_broker_reconciliation_metrics") or {}
            broker_details = st.session_state.get("portfolio_broker_reconciliation_details")
            broker_statement_review = {}
            if broker_metrics:
                internal_count = int(broker_metrics.get("internal_event_count", 0))
                broker_count = int(broker_metrics.get("broker_event_count", 0))
                matched_count = int(broker_metrics.get("matched_count", 0))
                mismatch_count = int(broker_metrics.get("mismatch_count", 0))
                missing_count = int(broker_metrics.get("missing_in_broker_count", 0))
                unexpected_count = int(broker_metrics.get("unexpected_in_broker_count", 0))
                if internal_count == broker_count == matched_count and not any(
                    (mismatch_count, missing_count, unexpected_count)
                ):
                    broker_status = "MATCHED — BROKER STATEMENT" if broker_count else "NO STATEMENT EVENTS"
                else:
                    broker_status = "REVIEW REQUIRED — BROKER DIFFERENCES"
                fee_count = int(
                    broker_details["event_type"].eq("FEE").sum()
                ) if isinstance(broker_details, pd.DataFrame) and "event_type" in broker_details else 0
                tax_count = int(
                    broker_details["event_type"].eq("TAX").sum()
                ) if isinstance(broker_details, pd.DataFrame) and "event_type" in broker_details else 0
                broker_statement_review = {
                    "status": broker_status,
                    "internal_event_count": internal_count,
                    "broker_event_count": broker_count,
                    "matched_count": matched_count,
                    "mismatch_count": mismatch_count,
                    "missing_in_broker_count": missing_count,
                    "unexpected_in_broker_count": unexpected_count,
                    "fee_event_count": fee_count,
                    "tax_event_count": tax_count,
                    "status_counts": broker_metrics.get("status_counts", {}),
                    "details": broker_details if isinstance(broker_details, pd.DataFrame) else pd.DataFrame(),
                }
            broker_snapshot_review = st.session_state.get("snapshot_broker_summary") or {}
            investment_intelligence = build_executive_investment_intelligence(
                executive_review,
                st.session_state.get("financial_valuation_linkage"),
                thesis_record,
                thesis_support,
                corporate_action_review,
                broker_statement_review,
                broker_snapshot_review,
            )
            st.session_state["executive_investment_intelligence"] = investment_intelligence
            st.metric("Cross-module status", investment_intelligence["status"])
            if investment_intelligence["ticker"] and investment_intelligence["market"]:
                st.caption(
                    f"Active thesis: {investment_intelligence['ticker']} · "
                    f"{investment_intelligence['market']} · "
                    f"Portfolio snapshot: {investment_intelligence['portfolio_as_of_date'] or 'not available'}"
                )
            st.dataframe(
                pd.DataFrame(investment_intelligence["gates"]),
                use_container_width=True, hide_index=True,
            )
            corporate_review = investment_intelligence.get("corporate_action_review") or {}
            if corporate_review:
                st.markdown("**Corporate actions × actual cash-flow reconciliation**")
                st.caption(
                    f"Status: {corporate_review.get('status', 'NOT AVAILABLE')} · "
                    f"Dividen terestimasi: {corporate_review.get('estimated_dividend_count', 0)} · "
                    f"Penerimaan kas tercatat: {corporate_review.get('dividend_receipt_recorded_count', 0)} · "
                    f"Estimasi HMETD: {corporate_review.get('rights_estimate_count', 0)}"
                )
                dividend_reconciliation = corporate_review.get("dividend_reconciliation")
                if isinstance(dividend_reconciliation, pd.DataFrame) and not dividend_reconciliation.empty:
                    st.dataframe(dividend_reconciliation, use_container_width=True, hide_index=True)
                rights_entitlements = corporate_review.get("rights_entitlements")
                if isinstance(rights_entitlements, pd.DataFrame) and not rights_entitlements.empty:
                    st.markdown("**HMETD · estimasi, bukan exercise terkonfirmasi**")
                    st.dataframe(rights_entitlements, use_container_width=True, hide_index=True)
                for note in corporate_review.get("warnings", [])[:6]:
                    st.warning(note)
            broker_review = investment_intelligence.get("broker_statement_review") or {}
            if broker_review:
                st.markdown("**Broker statement × portfolio ledger**")
                st.caption(
                    f"Status: {broker_review.get('status')} · "
                    f"Matched: {broker_review.get('matched_count', 0)} · "
                    f"Mismatch: {broker_review.get('mismatch_count', 0)} · "
                    f"Missing: {broker_review.get('missing_in_broker_count', 0)} · "
                    f"Unexpected: {broker_review.get('unexpected_in_broker_count', 0)}"
                )
                st.caption(
                    f"Fee events explicitly present: {broker_review.get('fee_event_count', 0)} · "
                    f"Tax events explicitly present: {broker_review.get('tax_event_count', 0)}"
                )
                broker_review_details = broker_review.get("details")
                if isinstance(broker_review_details, pd.DataFrame) and not broker_review_details.empty:
                    st.dataframe(broker_review_details, use_container_width=True, hide_index=True)
                st.caption(
                    "Fee/pajak hanya dihitung bila baris FEE/TAX memang ada pada kedua sumber. "
                    "Kesamaan nominal tidak membuktikan settlement, gross/net, atau pajak final."
                )
            snapshot_review = investment_intelligence.get("broker_snapshot_review") or {}
            if snapshot_review:
                st.markdown("**Broker cash & holdings snapshot**")
                st.caption(
                    f"Status: {snapshot_review.get('status', 'NOT AVAILABLE')} · "
                    f"Ledger: {snapshot_review.get('ledger_as_of_date', 'n/a')} "
                    f"({snapshot_review.get('ledger_currency', 'n/a')}) · "
                    f"Broker: {snapshot_review.get('broker_as_of_date', 'n/a')} "
                    f"({snapshot_review.get('broker_currency', 'n/a')})"
                )
                if snapshot_review.get("cash_difference") is not None:
                    st.metric(
                        "Selisih kas broker − ledger",
                        f"{float(snapshot_review['cash_difference']):,.2f}",
                    )
                st.caption(
                    f"Baris cocok: {snapshot_review.get('matched_count', 0)} · "
                    f"Pengecualian: {snapshot_review.get('exception_count', 0)} · "
                    f"Comparable: {bool(snapshot_review.get('comparable', False))}"
                )
                st.caption(
                    "Saldo tidak dibandingkan lintas mata uang atau cut-off yang tidak kompatibel. "
                    "Hasil snapshot bersifat read-only dan tidak membukukan penyesuaian."
                )
            if investment_intelligence["matched_positions"]:
                st.markdown("**Matched portfolio positions · exact ticker and market**")
                st.dataframe(
                    pd.DataFrame(investment_intelligence["matched_positions"]),
                    use_container_width=True, hide_index=True,
                )
            st.caption(investment_intelligence["interpretation"])
            with st.expander("Cross-module methodology and limitations"):
                for note in investment_intelligence["limitations"]:
                    st.write("- " + note)
            if st.button("Catat Executive Investment Intelligence", key="executive_investment_intelligence_audit"):
                _audit_cashflow(
                    owner, role, "EXECUTIVE_INVESTMENT_INTELLIGENCE_VIEWED",
                    "executive_investment_intelligence", "current_session",
                    {
                        "ticker": investment_intelligence["ticker"],
                        "market": investment_intelligence["market"],
                        "status": investment_intelligence["status"],
                        "valuation_identity_match": investment_intelligence["valuation_identity_match"],
                        "portfolio_position_match": investment_intelligence["portfolio_position_match"],
                        "corporate_action_review_status": corporate_action_review.get("status", "NOT AVAILABLE"),
                        "estimated_dividend_count": corporate_action_review.get("estimated_dividend_count", 0),
                        "rights_estimate_count": corporate_action_review.get("rights_estimate_count", 0),
                        "broker_statement_review_status": broker_statement_review.get("status", "NOT AVAILABLE"),
                        "broker_statement_matched_count": broker_statement_review.get("matched_count", 0),
                        "broker_statement_mismatch_count": broker_statement_review.get("mismatch_count", 0),
                        "broker_fee_event_count": broker_statement_review.get("fee_event_count", 0),
                        "broker_tax_event_count": broker_statement_review.get("tax_event_count", 0),
                        "broker_snapshot_status": broker_snapshot_review.get("status", "NOT AVAILABLE"),
                        "broker_snapshot_exception_count": broker_snapshot_review.get("exception_count", 0),
                        "broker_snapshot_comparable": bool(broker_snapshot_review.get("comparable", False)),
                    },
                )
                st.success("Aktivitas review integrasi dicatat ke audit log jika audit store tersedia.")

            for alert in executive_review["alerts"]:
                st.warning(alert)
            with st.expander("Methodology and limitations"):
                for note in executive_review["limitations"]:
                    st.write("- " + note)
            if st.button("Catat Executive Portfolio Review", key="executive_portfolio_review_audit"):
                _audit_cashflow(
                    owner, role, "EXECUTIVE_PORTFOLIO_REVIEW_VIEWED",
                    "executive_portfolio_review", "current_session",
                    {
                        "as_of_date": executive_review["as_of_date"],
                        "performance_available": executive_review["performance_available"],
                        "risk_currency_count": len(executive_review["risk_by_currency"]),
                        "exposure_position_count": len(executive_review["position_exposure"]),
                        "review_status": executive_review["review_status"],
                    },
                )
                st.success("Aktivitas review dicatat ke audit log jika audit store tersedia.")
        except Exception as exc:
            st.error(f"Executive Portfolio Review belum dapat disusun ({type(exc).__name__}).")

    st.markdown("**Time-Weighted Return (TWR)**")
    st.caption(
        "Masukkan valuasi akhir setiap periode. External flow positif untuk setoran "
        "dan negatif untuk penarikan yang terjadi tepat sebelum valuasi periode tersebut."
    )
    c1, c2 = st.columns(2)
    valuation_portfolio_id = c1.text_input("Portfolio ID untuk histori valuasi", value="main", key="portfolio_valuation_portfolio_id")
    valuation_currency = c2.selectbox("Mata uang valuasi", ["IDR", "USD"], key="portfolio_valuation_currency")
    try:
        saved_valuations = list_valuations(owner, valuation_portfolio_id)
    except Exception as exc:
        st.error(f"Histori valuasi tidak dapat dibaca ({type(exc).__name__}).")
        saved_valuations = pd.DataFrame()
    default_values = pd.DataFrame([
        {"date": pd.Timestamp("2026-01-01"), "portfolio_value": 100000000, "external_flow": 0},
        {"date": pd.Timestamp("2026-02-01"), "portfolio_value": 105000000, "external_flow": 0},
    ])
    valuation_key = "portfolio_cashflow_valuations_" + valuation_portfolio_id
    if valuation_key not in st.session_state:
        if not saved_valuations.empty:
            st.session_state[valuation_key] = saved_valuations[["date", "portfolio_value", "external_flow"]].copy()
            st.session_state[valuation_key]["date"] = pd.to_datetime(st.session_state[valuation_key]["date"])
        else:
            st.session_state[valuation_key] = default_values
    valuations = st.data_editor(
        st.session_state[valuation_key], num_rows="dynamic", use_container_width=True,
        key="portfolio_cashflow_valuation_editor_" + valuation_portfolio_id,
        column_config={
            "date": st.column_config.DateColumn("Tanggal"),
            "portfolio_value": st.column_config.NumberColumn("Nilai portfolio", min_value=0.01),
            "external_flow": st.column_config.NumberColumn("External flow (+ setoran / - penarikan)"),
        },
    )
    save_col, delete_col = st.columns(2)
    if save_col.button("Simpan histori valuasi permanen", key="portfolio_cashflow_save_valuations"):
        try:
            count = save_valuations(owner, valuation_portfolio_id, valuations, currency=valuation_currency)
            _audit_cashflow(owner, role, "PORTFOLIO_VALUATIONS_SAVE", "portfolio_valuations", valuation_portfolio_id, {"row_count": count, "currency": valuation_currency})
            st.success(f"{count} titik valuasi tersimpan untuk portfolio {valuation_portfolio_id}.")
            st.rerun()
        except Exception as exc:
            st.error(f"Histori valuasi tidak dapat disimpan: {type(exc).__name__}: {exc}")
    if delete_col.button("Hapus histori valuasi portfolio ini", key="portfolio_cashflow_delete_valuations"):
        try:
            removed = delete_valuations(owner, valuation_portfolio_id)
            _audit_cashflow(owner, role, "PORTFOLIO_VALUATIONS_DELETE", "portfolio_valuations", valuation_portfolio_id, {"row_count": removed})
            st.session_state.pop(valuation_key, None)
            st.success(f"{removed} titik valuasi dihapus.")
            st.rerun()
        except Exception as exc:
            st.error(f"Histori valuasi tidak dapat dihapus: {type(exc).__name__}.")
    if st.button("Hitung TWR", key="portfolio_cashflow_calc_twr"):
        try:
            result = calculate_twr(valuations)
            st.session_state["portfolio_cashflow_twr_result"] = result
            st.metric("TWR kumulatif", f"{result['twr_pct']:.2f}%")
            st.caption(result["method"])
            st.dataframe(pd.DataFrame({
                "Sub-periode": range(1, result["period_count"] + 1),
                "Return (%)": result["period_returns_pct"],
            }), use_container_width=True, hide_index=True)
        except Exception as exc:
            st.error(f"TWR tidak dapat dihitung: {type(exc).__name__}: {exc}")

    st.divider()
    st.markdown("**Money-Weighted Return (XIRR)**")
    st.caption(
        "XIRR memakai setoran sebagai arus kas negatif, penarikan sebagai positif, "
        "serta nilai akhir portfolio sebagai arus kas positif pada tanggal valuasi."
    )
    c1, c2 = st.columns(2)
    ending_value = c1.number_input(
        "Nilai akhir portfolio", min_value=0.0, value=0.0, key="portfolio_cashflow_ending_value"
    )
    ending_date = c2.date_input("Tanggal valuasi akhir", key="portfolio_cashflow_ending_date")
    include_dividends = st.checkbox(
        "Dividen merupakan kas yang dibayarkan keluar kepada investor",
        value=False, help="Centang hanya jika dividen diterima di luar portfolio dan belum tercermin dalam nilai akhir.",
    )
    if st.button("Hitung XIRR", key="portfolio_cashflow_calc_xirr"):
        try:
            cash_flows = []
            for row in events.to_dict("records"):
                if row["event_type"] == "DEPOSIT":
                    cash_flows.append({"date": row["date"], "amount": -float(row["amount"])})
                elif row["event_type"] == "WITHDRAWAL":
                    cash_flows.append({"date": row["date"], "amount": float(row["amount"])})
                elif include_dividends and row["event_type"] == "DIVIDEND":
                    cash_flows.append({"date": row["date"], "amount": float(row["amount"])})
            result = calculate_xirr(
                cash_flows, ending_value=ending_value,
                ending_date=ending_date if ending_value > 0 else None,
            )
            st.session_state["portfolio_cashflow_xirr_result"] = result
            st.metric("XIRR tahunan", f"{result['xirr_pct']:.2f}%")
            st.caption(result["method"])
        except Exception as exc:
            st.error(f"XIRR tidak dapat dihitung: {type(exc).__name__}: {exc}")


    st.divider()
    with st.expander("Portfolio Reconciliation Intelligence · consolidated exception workflow", expanded=False):
        st.caption(
            "Satu register untuk meninjau bukti ledger, broker, bank/kustodian, settlement, "
            "corporate action, dan snapshot. Baris bukti tidak dijumlahkan sebagai transaksi unik."
        )
        try:
            broker_metrics = st.session_state.get("portfolio_broker_reconciliation_metrics") or {}
            broker_details = st.session_state.get("portfolio_broker_reconciliation_details")
            broker_review = {
                "status": "BROKER STATEMENT REVIEW",
                "details": broker_details if isinstance(broker_details, pd.DataFrame) else pd.DataFrame(),
                "status_counts": broker_metrics.get("status_counts", {}),
                "limitations": ["Broker statement adalah bukti pembanding; bukan konfirmasi settlement final."],
            } if broker_metrics else None

            corporate_review = None
            try:
                corporate_review = build_corporate_action_portfolio_reconciliation(
                    stored_events, list_corporate_action_events(owner)
                )
            except Exception as corporate_exc:
                st.warning(
                    "Corporate action evidence tidak dapat dimuat ke register "
                    f"({type(corporate_exc).__name__})."
                )

            snapshot_summary = st.session_state.get("snapshot_broker_summary") or {}
            snapshot_details = st.session_state.get("snapshot_broker_details")
            snapshot_review = None
            split_review = None
            if snapshot_summary:
                snapshot_review = dict(snapshot_summary)
                snapshot_review["details"] = (
                    snapshot_details if isinstance(snapshot_details, pd.DataFrame) else pd.DataFrame()
                )
                try:
                    split_review = explain_split_related_position_differences(
                        {
                            "comparable": bool(snapshot_summary.get("comparable")),
                            "account_verified": bool(snapshot_summary.get("account_verified")),
                            "ledger_as_of_date": snapshot_summary.get("ledger_as_of_date"),
                            "broker_as_of_date": snapshot_summary.get("broker_as_of_date"),
                            "details": snapshot_review["details"],
                        },
                        list_corporate_action_events(owner),
                        shares_tolerance=float(st.session_state.get("snapshot_share_tolerance", 1e-8)),
                    )
                except Exception as split_exc:
                    st.warning(
                        "Split evidence belum dapat dimuat ke register "
                        f"({type(split_exc).__name__})."
                    )

            consolidated = build_portfolio_reconciliation_intelligence(
                broker_statement=broker_review,
                bank_cash=st.session_state.get("portfolio_bank_recon_result"),
                broker_bank_linkage=st.session_state.get("portfolio_bank_broker_linkage"),
                settlement_batches=st.session_state.get("portfolio_settlement_batch_result"),
                settlement_cash=st.session_state.get("portfolio_settlement_cash_replay"),
                transaction_audit=st.session_state.get("portfolio_transaction_lifecycle_audit"),
                corporate_actions=corporate_review,
                snapshot=snapshot_review,
                split_position_bridge=split_review,
            )
            st.metric("Consolidated status", consolidated["status"])
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Evidence rows", consolidated["evidence_row_count"])
            m2.metric("Open exceptions", consolidated["exception_count"])
            m3.metric("Blockers", consolidated["priority_counts"]["BLOCKER"])
            m4.metric("Ambiguous / critical", consolidated["priority_counts"]["CRITICAL"])

            st.markdown("**Coverage per evidence source**")
            st.dataframe(consolidated["source_summary"], use_container_width=True, hide_index=True)
            st.markdown("**Priority distribution**")
            st.dataframe(
                pd.DataFrame([
                    {"priority": key, "row_count": value}
                    for key, value in consolidated["priority_counts"].items()
                ]),
                use_container_width=True, hide_index=True,
            )
            register = consolidated["exception_register"]
            if not register.empty:
                open_rows = register.loc[register["priority"] != "MATCHED"].copy()
                st.markdown("**Consolidated evidence & exception register**")
                st.dataframe(open_rows if not open_rows.empty else register, use_container_width=True, hide_index=True)
                st.download_button(
                    "Unduh consolidated reconciliation register CSV",
                    safe_csv_bytes(register),
                    file_name="portfolio_reconciliation_intelligence.csv",
                    mime="text/csv",
                    key="portfolio_reconciliation_intelligence_export",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "PORTFOLIO_RECONCILIATION_INTELLIGENCE_EXPORT",
                        "portfolio_reconciliation_intelligence", "current_session",
                        {
                            "format": "csv",
                            "row_count": int(len(register)),
                            "exception_count": int(consolidated["exception_count"]),
                            "status": consolidated["status"],
                            "read_only": True,
                        },
                    ),
                )
            for note in consolidated["limitations"]:
                st.caption(note)

            st.markdown("**Exception resolution & reviewer follow-up**")
            case_catalog = build_reconciliation_case_catalog(register)
            try:
                casework_state = list_reconciliation_casework(owner, role)
            except Exception as case_read_exc:
                casework_state = {
                    "cases": pd.DataFrame(), "history": pd.DataFrame(),
                    "limitations": [],
                }
                st.warning(
                    "Riwayat tindak lanjut belum dapat dibaca dari audit store "
                    f"({type(case_read_exc).__name__})."
                )
            governance_result = assess_reconciliation_governance(
                case_catalog,
                casework_state,
                as_of_date=pd.Timestamp.now(tz="UTC").date(),
                review_sla_days=5,
            )
            st.markdown("**Audit & Governance Intelligence**")
            st.caption(
                f"As-of UTC: {governance_result['as_of_date']} · "
                f"Target review internal: {governance_result['review_sla_days']} hari "
                "(dihitung sejak audit event review pertama, bukan sejak transaksi)"
            )
            g1, g2, g3, g4 = st.columns(4)
            g1.metric(
                "Workflow coverage",
                "N/A" if governance_result["workflow_coverage_pct"] is None
                else f"{governance_result['workflow_coverage_pct']:.1f}%",
                f"{governance_result['workflow_covered_count']}/{governance_result['exception_count']} exception",
            )
            g2.metric("Belum ditutup", governance_result["unresolved_count"])
            g3.metric("Over SLA", governance_result["overdue_count"])
            g4.metric(
                "Resolved + evidence",
                max(
                    0,
                    governance_result["resolved_count"]
                    - governance_result["resolved_without_evidence_count"],
                ),
            )
            st.info(
                f"Governance status: {governance_result['status']} · "
                f"Accepted risk: {governance_result['accepted_risk_count']} · "
                f"Referensi bukti: {governance_result['evidence_reference_count']}"
            )
            action_plan = build_governance_action_plan(governance_result)
            st.markdown("**Executive Audit Review Dashboard**")
            try:
                owner_audit_events = list_audit_events(
                    limit=1000, actor_id=owner, actor_role=role,
                )
                export_history_available = True
            except Exception as audit_read_exc:
                owner_audit_events = []
                export_history_available = False
                st.warning(
                    "Riwayat export Evidence Pack belum dapat dibaca "
                    f"({type(audit_read_exc).__name__})."
                )
            audit_review = build_audit_review_dashboard(
                governance_result,
                action_plan,
                casework_state,
                owner_id=owner,
                evidence_pack_export_events=owner_audit_events,
                chain_verification=st.session_state.get(
                    "portfolio_reconciliation_chain_verification"
                ),
            )
            workflow_effectiveness = build_case_review_effectiveness(
                casework_state, owner_id=owner,
            )
            reviewer_accountability = build_reviewer_accountability(
                casework_state, owner_id=owner,
            )
            st.caption(
                "Ringkasan workflow dan event export dalam scope pengguna aktif. "
                "Status hash chain hanya berubah setelah verifikasi administrator."
            )
            if audit_review["audit_chain"]["valid"] is False:
                st.error(audit_review["status"])
            elif audit_review["status"] in {
                "REVIEW ACTION REQUIRED", "OPEN CASES REQUIRE MONITORING",
                "AUDIT CHAIN NOT VERIFIED",
            }:
                st.warning(audit_review["status"])
            else:
                st.success(audit_review["status"])
            d1, d2, d3, d4, d5 = st.columns(5)
            d1.metric("Exception cases", audit_review["case_count"])
            d2.metric("Belum ditugaskan", audit_review["unassigned_case_count"])
            d3.metric("Over SLA", audit_review["overdue_case_count"])
            d4.metric("Urgent / high actions", audit_review["urgent_action_count"])
            d5.metric(
                "Evidence Pack exports",
                audit_review["evidence_pack_export_event_count"]
                if export_history_available else "N/A",
            )
            st.markdown("**Case Review Effectiveness · Workflow Evidence**")
            w1, w2, w3, w4 = st.columns(4)
            w1.metric("Recorded transitions", workflow_effectiveness["recorded_transition_count"])
            w2.metric("Cases touched", workflow_effectiveness["cases_touched"])
            w3.metric("Recorded resolutions", workflow_effectiveness["resolved_case_count"])
            w4.metric(
                "Median days to resolution",
                "N/A" if workflow_effectiveness["median_days_to_recorded_resolution"] is None
                else f"{workflow_effectiveness['median_days_to_recorded_resolution']:.1f}",
            )
            st.markdown("**Reviewer Identity & Accountability · OIDC Evidence**")
            r1, r2, r3 = st.columns(3)
            r1.metric("Verified reviewer identities", reviewer_accountability["verified_reviewer_count"])
            r2.metric("Verified transitions", reviewer_accountability["verified_transition_count"])
            r3.metric("Legacy / unverified transitions", reviewer_accountability["unverified_transition_count"])
            if not reviewer_accountability["reviewer_summary"].empty:
                st.dataframe(
                    reviewer_accountability["reviewer_summary"],
                    use_container_width=True, hide_index=True,
                )
            st.caption(
                "Identitas reviewer diturunkan dari principal OIDC issuer|sub yang diverifikasi server; "
                "UI hanya menampilkan fingerprint pseudonim, bukan email atau nama."
            )
            with st.expander("Metodologi identitas reviewer dan batas kolaborasi", expanded=False):
                st.caption(
                    "Identitas audit event dicocokkan dengan fingerprint SHA-256 principal OIDC "
                    "dan penanda provenance yang ditulis saat transisi. Assignee tidak digunakan "
                    "sebagai identitas reviewer."
                )
                for reviewer_note in reviewer_accountability["limitations"]:
                    st.caption(reviewer_note)
            with st.expander("Metodologi dan batasan workflow effectiveness", expanded=False):
                st.metric(
                    "Evidence-bearing transitions",
                    workflow_effectiveness["evidence_bearing_transition_count"],
                )
                for effectiveness_note in workflow_effectiveness["limitations"]:
                    st.caption(effectiveness_note)
            chain_info = audit_review["audit_chain"]
            st.caption(
                f"Audit chain: {chain_info['status']} · "
                f"Checked events: {chain_info['checked_events']} · "
                f"Latest Evidence Pack export: "
                f"{audit_review['latest_evidence_pack_export_at'] or 'Belum tercatat'}"
            )
            status_frame = pd.DataFrame(
                [
                    {"Case status": key, "Count": value}
                    for key, value in audit_review["case_status_counts"].items()
                ]
            )
            with st.expander("Distribusi status case & batasan dashboard", expanded=False):
                st.dataframe(status_frame, use_container_width=True, hide_index=True)
                for dashboard_note in audit_review["limitations"]:
                    st.caption(dashboard_note)
            st.markdown("**Governance Action Plan · Prioritas tindak lanjut**")
            a1, a2 = st.columns(2)
            a1.metric("Action queue", action_plan["action_count"])
            a2.metric("Urgent / high", action_plan["urgent_count"])
            if not action_plan["action_queue"].empty:
                st.dataframe(
                    action_plan["action_queue"],
                    use_container_width=True, hide_index=True,
                )
                st.download_button(
                    "Unduh Governance Action Plan (CSV)",
                    data=safe_csv_bytes(action_plan["action_queue"]),
                    file_name="portfolio_governance_action_plan.csv",
                    mime="text/csv",
                    key="portfolio_governance_action_plan_export",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "PORTFOLIO_GOVERNANCE_ACTION_PLAN_EXPORT",
                        "portfolio_governance_action_plan", "current_session",
                        {
                            "action_count": int(action_plan["action_count"]),
                            "urgent_count": int(action_plan["urgent_count"]),
                            "read_only": True,
                        },
                    ),
                )
            for action_note in action_plan["limitations"]:
                st.caption(action_note)
            if not governance_result["case_detail"].empty:
                st.dataframe(
                    governance_result["case_detail"],
                    use_container_width=True, hide_index=True,
                )
                st.download_button(
                    "Unduh Audit Governance Control Register (CSV)",
                    data=safe_csv_bytes(governance_result["case_detail"]),
                    file_name="portfolio_audit_governance_control_register.csv",
                    mime="text/csv",
                    key="portfolio_audit_governance_control_register_export",
                    on_click=lambda: _audit_cashflow(
                        owner, role, "PORTFOLIO_AUDIT_GOVERNANCE_EXPORT",
                        "portfolio_audit_governance", "current_session",
                        {
                            "format": "csv",
                            "exception_count": int(governance_result["exception_count"]),
                            "workflow_coverage_pct": governance_result["workflow_coverage_pct"],
                            "overdue_count": int(governance_result["overdue_count"]),
                            "resolved_count": int(governance_result["resolved_count"]),
                            "accepted_risk_count": int(governance_result["accepted_risk_count"]),
                            "read_only": True,
                        },
                    ),
                )
            if str(role or "").lower() == "admin":
                if st.button(
                    "Verifikasi seluruh hash chain audit",
                    key="portfolio_reconciliation_verify_audit_chain",
                ):
                    try:
                        chain_raw = verify_audit_chain(
                            actor_id=owner, actor_role=role,
                        )
                        chain_summary = summarize_audit_chain_verification(chain_raw)
                        st.session_state["portfolio_reconciliation_chain_verification"] = chain_summary
                        if chain_summary["valid"]:
                            st.success(
                                f"{chain_summary['status']} · "
                                f"{chain_summary['checked_events']} event diperiksa."
                            )
                        else:
                            st.error(
                                f"{chain_summary['status']} · "
                                f"event gagal: {chain_summary['failed_event_id']}."
                            )
                    except Exception as chain_exc:
                        st.error(
                            "Verifikasi hash chain tidak tersedia: "
                            f"{type(chain_exc).__name__}: {chain_exc}"
                        )
            for governance_note in governance_result["limitations"]:
                st.caption(governance_note)

            if not casework_state["cases"].empty:
                st.markdown("**Status tindak lanjut terakhir**")
                st.dataframe(
                    casework_state["cases"].sort_values(
                        "occurred_at", ascending=False
                    ),
                    use_container_width=True, hide_index=True,
                )
                with st.expander("Riwayat perubahan case (append-only)", expanded=False):
                    st.dataframe(
                        casework_state["history"].sort_values(
                            "audit_event_id", ascending=False
                        ),
                        use_container_width=True, hide_index=True,
                    )
            if not case_catalog.empty:
                latest_by_id = (
                    casework_state["cases"].set_index("case_id").to_dict("index")
                    if not casework_state["cases"].empty else {}
                )
                catalog_rows = {
                    row["case_id"]: row
                    for row in case_catalog.to_dict("records")
                }
                def _case_label(case_id):
                    item = catalog_rows[case_id]
                    latest = latest_by_id.get(case_id, {})
                    current_status = latest.get("case_status", "NOT YET ASSIGNED")
                    ticker_label = item.get("ticker") or "GENERAL"
                    return (
                        f"{item.get('priority') or 'REVIEW'} · "
                        f"{item.get('source') or 'SOURCE'} · "
                        f"{ticker_label} · {current_status}"
                    )
                with st.form("portfolio_reconciliation_case_update_form"):
                    selected_case_id = st.selectbox(
                        "Pilih exception untuk ditindaklanjuti",
                        list(catalog_rows),
                        format_func=_case_label,
                        key="portfolio_reconciliation_case_select",
                    )
                    next_case_status = st.selectbox(
                        "Status tindak lanjut",
                        list(CASE_STATUSES),
                        format_func=lambda value: {
                            "OPEN": "Open",
                            "IN_REVIEW": "In review",
                            "WAITING_FOR_EVIDENCE": "Waiting for evidence",
                            "RESOLVED": "Resolved (wajib referensi bukti)",
                            "ACCEPTED_RISK": "Accepted risk (portfolio manager/admin)",
                        }[value],
                    )
                    case_assignee = st.text_input(
                        "Penanggung jawab / assignee",
                        max_chars=160,
                        key="portfolio_reconciliation_case_assignee",
                    )
                    case_note = st.text_area(
                        "Catatan reviewer / alasan keputusan",
                        max_chars=2000,
                        key="portfolio_reconciliation_case_note",
                    )
                    case_evidence_text = st.text_area(
                        "Referensi bukti (satu referensi per baris; wajib untuk Resolved)",
                        max_chars=4000,
                        key="portfolio_reconciliation_case_evidence",
                    )
                    save_case = st.form_submit_button("Simpan tindak lanjut ke audit history")
                if save_case:
                    try:
                        evidence_refs = [
                            line.strip() for line in case_evidence_text.splitlines()
                            if line.strip()
                        ]
                        audit_event_id = record_reconciliation_case_update(
                            owner, role, catalog_rows[selected_case_id],
                            next_case_status, assignee=case_assignee,
                            note=case_note, evidence_refs=evidence_refs,
                            reviewer_principal_id=owner,
                        )
                        st.success(
                            f"Tindak lanjut tersimpan pada audit event #{audit_event_id}."
                        )
                        st.rerun()
                    except Exception as case_write_exc:
                        st.error(
                            "Tindak lanjut tidak tersimpan: "
                            f"{type(case_write_exc).__name__}: {case_write_exc}"
                        )
            else:
                st.caption(
                    "Belum ada exception terbuka untuk dibuatkan case. "
                    "Baris MATCHED tidak memerlukan tindak lanjut."
                )
            evidence_pack_cases = {}
            if not case_catalog.empty:
                for row in case_catalog.to_dict("records"):
                    case_id = row["case_id"]
                    evidence_pack_cases[case_id] = {
                        **row, **latest_by_id.get(case_id, {}),
                    }
            if not casework_state["cases"].empty:
                for row in casework_state["cases"].to_dict("records"):
                    case_id = row.get("case_id")
                    if case_id and case_id not in evidence_pack_cases:
                        evidence_pack_cases[case_id] = row
            if evidence_pack_cases:
                st.markdown("**Reconciliation Evidence Pack**")
                st.caption(
                    "Ekspor paket kasus berisi identitas bukti, kronologi review, "
                    "referensi dokumen, keputusan terakhir, dan checksum SHA-256. "
                    "Paket tidak mengubah ledger dan tidak memverifikasi dokumen sumber."
                )
                selected_pack_case = st.selectbox(
                    "Pilih case untuk paket audit",
                    list(evidence_pack_cases),
                    format_func=lambda case_id: (
                        f"{evidence_pack_cases[case_id].get('priority', 'HISTORY')} · "
                        f"{evidence_pack_cases[case_id].get('source', 'SOURCE')} · "
                        f"{evidence_pack_cases[case_id].get('ticker') or 'GENERAL'} · "
                        f"{evidence_pack_cases[case_id].get('case_status', 'NO REVIEW')}"
                    ),
                    key="portfolio_reconciliation_evidence_pack_case",
                )
                try:
                    evidence_pack = build_reconciliation_evidence_pack(
                        evidence_pack_cases[selected_pack_case],
                        casework_state["history"],
                        owner_id=owner,
                    )
                    if verify_reconciliation_evidence_pack(evidence_pack):
                        attestation = verify_reconciliation_evidence_pack_attestation(
                            evidence_pack, owner_id=owner, actor_role=role,
                            case_id=selected_pack_case,
                        )
                        if attestation["attested"]:
                            st.success(
                                f"Checksum ekspor tercatat di audit log · "
                                f"event #{attestation['latest_audit_event_id']} · "
                                f"{attestation['matching_event_count']} catatan cocok."
                            )
                        else:
                            st.caption(
                                "Belum ada audit event ekspor dengan checksum yang sama. "
                                "Catatan attestation muncul setelah paket diunduh."
                            )
                        st.caption(
                            f"Checksum SHA-256 valid · "
                            f"{evidence_pack['decision_summary']['review_event_count']} review events · "
                            f"{evidence_pack['decision_summary']['evidence_reference_count']} evidence references"
                        )
                        st.download_button(
                            "Unduh Reconciliation Evidence Pack (JSON)",
                            data=json.dumps(
                                evidence_pack, ensure_ascii=False, indent=2,
                            ).encode("utf-8"),
                            file_name=f"reconciliation_evidence_{selected_pack_case}.json",
                            mime="application/json",
                            key="portfolio_reconciliation_evidence_pack_download",
                            on_click=lambda: _audit_cashflow(
                                owner, role, "PORTFOLIO_RECONCILIATION_EVIDENCE_PACK_EXPORT",
                                "portfolio_reconciliation_evidence_pack",
                                selected_pack_case,
                                {
                                    "format": "json",
                                    "checksum_algorithm": "SHA-256",
                                    "checksum": evidence_pack["integrity"]["digest"],
                                    "review_event_count": evidence_pack["decision_summary"]["review_event_count"],
                                    "evidence_reference_count": evidence_pack["decision_summary"]["evidence_reference_count"],
                                    "read_only": True,
                                },
                            ),
                        )
                    else:
                        st.error("Checksum paket bukti tidak valid; ekspor diblokir.")
                except Exception as pack_exc:
                    st.error(
                        "Evidence Pack belum dapat disusun: "
                        f"{type(pack_exc).__name__}: {pack_exc}"
                    )
            for note in casework_state.get("limitations", []):
                st.caption(note)

            st.markdown("**Berbagi snapshot kasus secara terbatas**")
            st.caption(
                "Owner dapat membagikan snapshot evidence maksimal 32 KB kepada reviewer "
                "yang memiliki grant aktif di server secrets. Reviewer hanya menerima snapshot "
                "kasus; bukan akses ke ledger, rekening bank, broker statement, atau audit chain."
            )
            try:
                casework_memberships = st.secrets.get("portfolio_casework_memberships", {})
                current_identity = {"subject_id": owner, "role": str(role or "").lower()}
                if owner in casework_memberships:
                    current_access = resolve_portfolio_casework_access(
                        current_identity, casework_memberships,
                        selected_owner_id=owner,
                    )
                else:
                    reviewer_tenants = []
                    for tenant_principal, tenant_grants in casework_memberships.items():
                        if not isinstance(tenant_grants, dict) and not hasattr(tenant_grants, "get"):
                            continue
                        grant = tenant_grants.get(owner)
                        if not isinstance(grant, dict) and not hasattr(grant, "get"):
                            continue
                        grant_roles = grant.get("roles", [])
                        if isinstance(grant_roles, str):
                            grant_roles = [grant_roles]
                        if (
                            str(grant.get("status") or "").upper() == "ACTIVE"
                            and str(role or "").lower() in {
                                str(grant_role).lower() for grant_role in grant_roles
                            }
                        ):
                            reviewer_tenants.append(str(tenant_principal))
                    if not reviewer_tenants:
                        raise PermissionError(
                            "Tidak ada tenant yang memberikan grant reviewer aktif."
                        )
                    selected_reviewer_tenant = st.selectbox(
                        "Pilih tenant yang membagikan kasus",
                        reviewer_tenants,
                        key="portfolio_casework_reviewer_tenant",
                    )
                    current_access = resolve_portfolio_casework_access(
                        current_identity, casework_memberships,
                        selected_owner_id=selected_reviewer_tenant,
                    )
                if current_access["membership_type"] == "OWNER":
                    with st.expander("Kelola pembagian snapshot (owner)", expanded=False):
                        configured_reviewers = []
                        for reviewer_principal, grant in casework_memberships.get(owner, {}).items():
                            if not isinstance(grant, dict) and not hasattr(grant, "get"):
                                continue
                            if str(grant.get("status") or "").upper() != "ACTIVE":
                                continue
                            reviewer_roles = grant.get("roles", [])
                            if isinstance(reviewer_roles, str):
                                reviewer_roles = [reviewer_roles]
                            for reviewer_role in reviewer_roles:
                                if str(reviewer_role).lower() in {"portfolio_manager", "admin"}:
                                    configured_reviewers.append(
                                        (str(reviewer_principal), str(reviewer_role).lower())
                                    )
                        if evidence_pack_cases and configured_reviewers:
                            case_ids_for_sharing = list(evidence_pack_cases)
                            selected_share_case = st.selectbox(
                                "Kasus yang akan dibagikan",
                                case_ids_for_sharing,
                                format_func=lambda case_id: (
                                    f"{evidence_pack_cases[case_id].get('priority', 'REVIEW')} · "
                                    f"{evidence_pack_cases[case_id].get('source', 'SOURCE')} · "
                                    f"{case_id}"
                                ),
                                key="portfolio_casework_share_case",
                            )
                            reviewer_options = [
                                f"{principal} · {reviewer_role}"
                                for principal, reviewer_role in configured_reviewers
                            ]
                            selected_reviewer_label = st.selectbox(
                                "Reviewer dengan grant aktif",
                                reviewer_options,
                                key="portfolio_casework_share_reviewer",
                            )
                            selected_reviewer, selected_reviewer_role = configured_reviewers[
                                reviewer_options.index(selected_reviewer_label)
                            ]
                            if st.button(
                                "Bagikan snapshot kasus",
                                key="portfolio_casework_share_create",
                            ):
                                snapshot = build_shared_case_snapshot(
                                    owner_id=owner,
                                    reviewer_id=selected_reviewer,
                                    reviewer_role=selected_reviewer_role,
                                    case=evidence_pack_cases[selected_share_case],
                                    memberships=casework_memberships,
                                )
                                share_id = save_shared_case_snapshot(
                                    snapshot, identity=current_identity,
                                    memberships=casework_memberships,
                                )
                                audit_recorded = _audit_cashflow(
                                    owner, role, "PORTFOLIO_CASE_SNAPSHOT_SHARED",
                                    "portfolio_casework_share", share_id,
                                    {
                                        "case_id": selected_share_case,
                                        "reviewer_fingerprint": __import__("hashlib").sha256(
                                            selected_reviewer.encode("utf-8")
                                        ).hexdigest()[:16],
                                        "scope": "CASE_SNAPSHOT_ONLY",
                                        "read_only": True,
                                    },
                                )
                                if audit_recorded:
                                    st.success(
                                        f"Snapshot dibagikan dan aktivitas tercatat di audit log. Share ID: {share_id}"
                                    )
                                else:
                                    st.warning(
                                        f"Snapshot tersimpan dengan Share ID {share_id}, tetapi audit log belum mengonfirmasi pencatatan. "
                                        "Jangan anggap proses berbagi telah memiliki jejak audit lengkap."
                                    )
                        elif not evidence_pack_cases:
                            st.info("Belum ada kasus yang dapat dibagikan.")
                        else:
                            st.warning(
                                "Belum ada reviewer dengan grant ACTIVE dan role yang diizinkan "
                                "di portfolio_casework_memberships."
                            )
                        shares = list_shared_case_snapshots(
                            identity=current_identity,
                            memberships=casework_memberships,
                            selected_owner_id=owner,
                        )
                        if shares:
                            st.markdown("**Daftar snapshot yang pernah dibagikan**")
                            st.dataframe(pd.DataFrame(shares), use_container_width=True, hide_index=True)
                            active_shares = [
                                row for row in shares if row.get("revoked_at") is None
                            ]
                            if active_shares:
                                revoke_options = [
                                    f"{row['share_id']} · {row['case_id']} · {row['reviewer_id']}"
                                    for row in active_shares
                                ]
                                selected_revoke_label = st.selectbox(
                                    "Pilih akses snapshot untuk dicabut",
                                    revoke_options,
                                    key="portfolio_casework_share_revoke_select",
                                )
                                selected_revoke_id = active_shares[
                                    revoke_options.index(selected_revoke_label)
                                ]["share_id"]
                                if st.button(
                                    "Cabut akses reviewer",
                                    key="portfolio_casework_share_revoke",
                                ):
                                    revoked = revoke_shared_case_snapshot(
                                        selected_revoke_id,
                                        identity=current_identity,
                                        memberships=casework_memberships,
                                        selected_owner_id=owner,
                                    )
                                    if revoked:
                                        audit_recorded = _audit_cashflow(
                                            owner, role, "PORTFOLIO_CASE_SNAPSHOT_REVOKED",
                                            "portfolio_casework_share", selected_revoke_id,
                                            {"scope": "CASE_SNAPSHOT_ONLY", "read_only": True},
                                        )
                                        if audit_recorded:
                                            st.success("Akses snapshot dicabut dan aktivitas tercatat di audit log.")
                                        else:
                                            st.warning(
                                                "Akses snapshot sudah dicabut, tetapi audit log belum mengonfirmasi pencatatan. "
                                                "Status pencabutan berlaku; jejak audit perlu ditinjau."
                                            )
                                        st.rerun()
                                    else:
                                        st.info("Snapshot sudah dicabut atau tidak ditemukan.")
                elif current_access["membership_type"] == "REVIEWER":
                    with st.expander("Snapshot kasus yang dibagikan kepada saya", expanded=False):
                        selected_tenant = st.text_input(
                            "Principal owner tenant (issuer|sub)",
                            value=current_access["owner_id"],
                            key="portfolio_casework_shared_tenant",
                        )
                        entered_share_id = st.text_input(
                            "Share ID dari owner",
                            key="portfolio_casework_shared_id",
                        )
                        if st.button(
                            "Buka snapshot yang dibagikan",
                            key="portfolio_casework_shared_open",
                        ):
                            st.session_state["portfolio_casework_open_shared_id"] = entered_share_id.strip()
                            st.session_state["portfolio_casework_open_shared_tenant"] = selected_tenant
                        stored_share_id = st.session_state.get("portfolio_casework_open_shared_id")
                        stored_tenant = st.session_state.get("portfolio_casework_open_shared_tenant")
                        if stored_share_id and stored_tenant == selected_tenant:
                            try:
                                # Re-read and re-authorize on every rerun so revocation or
                                # membership changes take effect in an already-open session.
                                shared = get_shared_case_snapshot(
                                    stored_share_id,
                                    identity=current_identity,
                                    memberships=casework_memberships,
                                    selected_owner_id=selected_tenant,
                                )
                                try:
                                    view_audit_id = record_shared_case_snapshot_view(
                                        stored_share_id,
                                        owner_id=shared["owner_id"],
                                        reviewer_id=current_identity["subject_id"],
                                        reviewer_role=current_identity["role"],
                                    )
                                    st.success(
                                        "Snapshot terverifikasi dan akses reviewer tercatat "
                                        f"di audit chain (event #{view_audit_id})."
                                    )
                                except Exception as audit_exc:
                                    st.warning(
                                        "Snapshot berhasil dibuka, tetapi pencatatan akses ke audit chain "
                                        f"gagal ({type(audit_exc).__name__}). Akses tidak dianggap memiliki "
                                        "jejak audit lengkap."
                                    )
                                st.json({
                                    "share_id": shared["share_id"],
                                    "owner_id": shared["owner_id"],
                                    "scope": shared["scope"],
                                    "case": shared["case"],
                                })
                                st.caption(
                                    "Snapshot bersifat statis. Akses ini tidak membuka portfolio ledger, "
                                    "dokumen sumber lengkap, atau audit chain tenant."
                                )
                            except Exception:
                                st.session_state.pop("portfolio_casework_open_shared_id", None)
                                st.session_state.pop("portfolio_casework_open_shared_tenant", None)
                                raise
            except Exception as sharing_exc:
                st.warning(
                    "Fitur berbagi snapshot belum tersedia untuk identitas/konfigurasi ini: "
                    f"{type(sharing_exc).__name__}: {sharing_exc}"
                )

            if st.button(
                "Catat Portfolio Reconciliation Intelligence",
                key="portfolio_reconciliation_intelligence_audit",
            ):
                _audit_cashflow(
                    owner, role, "PORTFOLIO_RECONCILIATION_INTELLIGENCE_VIEWED",
                    "portfolio_reconciliation_intelligence", "current_session",
                    {
                        "status": consolidated["status"],
                        "source_count": int(consolidated["source_count"]),
                        "evidence_row_count": int(consolidated["evidence_row_count"]),
                        "exception_count": int(consolidated["exception_count"]),
                        "governance_status": governance_result["status"],
                        "workflow_coverage_pct": governance_result["workflow_coverage_pct"],
                        "overdue_case_count": int(governance_result["overdue_count"]),
                        "resolved_case_count": int(governance_result["resolved_count"]),
                        "accepted_risk_count": int(governance_result["accepted_risk_count"]),
                        "priority_counts": consolidated["priority_counts"],
                        "cross_currency_arithmetic": False,
                        "automatic_ledger_mutation": False,
                    },
                )
                st.success("Aktivitas consolidated review dicatat ke audit log jika audit store tersedia.")
        except Exception as exc:
            st.error(
                "Portfolio Reconciliation Intelligence belum dapat disusun "
                f"({type(exc).__name__}: {exc})."
            )
