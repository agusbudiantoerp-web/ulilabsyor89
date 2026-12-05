"""Streamlit interface for the additive institutional fund governance layer."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from institutional_fund_governance import (
    calculate_performance_attribution,
    evaluate_capital_allocation,
    evaluate_institutional_report,
    evaluate_operational_controls,
    evaluate_portfolio_limits,
    evaluate_walk_forward,
    reconcile_nav,
)
from security_controls import require_permission, record_audit_event, verify_audit_chain
from ui_theme import render_page_hero


def _audit(action: str, details: dict) -> int:
    """Persist the audit event before an assessment is marked complete."""
    event_id = record_audit_event(
        str(st.session_state.get("_auth_subject_id") or ""),
        st.session_state.get("_auth_role"),
        action, "institutional_fund_governance", "",
        details=details,
    )
    if not isinstance(event_id, int) or event_id <= 0:
        raise RuntimeError("Audit event tidak mengembalikan ID yang valid.")
    return event_id


def _show_result(title: str, result: dict) -> None:
    st.markdown(f"**{title}: {result.get('status', 'UNKNOWN')}**")
    st.json(result)


def render_institutional_fund_governance() -> None:
    require_permission(st.session_state.get("_auth_role"), "manage_portfolio")
    render_page_hero(
        "FUND GOVERNANCE OFFICE",
        "Institutional Fund Governance",
        "Portfolio limits, capital budget, NAV bridge, walk-forward evidence, performance attribution and operational controls.",
        "READ-ONLY ASSESSMENTS  ·  HUMAN REVIEW REQUIRED  ·  NO ORDER EXECUTION",
    )
    st.warning(
        "Semua hasil merupakan pemeriksaan dan bukti tata kelola. Tidak ada fungsi yang "
        "menyetujui strategi, menerbitkan laporan final, atau mengirim order."
    )
    tabs = st.tabs([
        "Risk Limits & Capital", "NAV & Accounting", "Quant Validation",
        "Performance Attribution", "Institutional Report", "Operations & Audit",
    ])

    with tabs[0]:
        st.subheader("Portfolio risk limits")
        portfolio_state = st.session_state.get("portfolio_result")
        existing = portfolio_state.get("positions") if isinstance(portfolio_state, dict) else None
        assessment_currency = st.selectbox(
            "Mata uang assessment",
            ["IDR", "USD", "SGD", "EUR"],
            index=0,
            key="fund_gov_assessment_currency",
            help="Jangan gabungkan nilai IDR dan USD. Pilih satu mata uang untuk setiap assessment.",
        )
        if isinstance(existing, pd.DataFrame) and not existing.empty:
            source = existing.copy()
            required_columns = {"Ticker", "Currency", "Market Value"}
            if not required_columns.issubset(source.columns):
                st.warning("Kolom inti snapshot portfolio tidak lengkap; masukkan snapshot manual dan verifikasi sumbernya.")
                source = pd.DataFrame()
            else:
                source = source.loc[source["Currency"].astype(str).str.upper() == assessment_currency].copy()
            if not source.empty:
                positions = pd.DataFrame({
                    "ticker": source["Ticker"].astype(str),
                    "sector": source.get("Sector", pd.Series(["UNCLASSIFIED"] * len(source), index=source.index)).fillna("UNCLASSIFIED").astype(str),
                    "market_value": pd.to_numeric(source["Market Value"], errors="coerce"),
                    "asset_type": "EQUITY",
                })
                st.caption(f"Posisi diambil read-only dari Portfolio & Risk Management · {assessment_currency} saja.")
            else:
                positions = pd.DataFrame(columns=["ticker", "sector", "market_value", "asset_type"])
                st.info(f"Tidak ada posisi {assessment_currency} pada snapshot. Masukkan snapshot manual bila diperlukan.")
        else:
            positions = pd.DataFrame(columns=["ticker", "sector", "market_value", "asset_type"])
            st.info("Belum ada hasil portfolio tersimpan. Anda dapat memasukkan snapshot manual untuk assessment.")
        # Cash is an explicit editable line: the existing portfolio engine does not
        # include cash in its equity positions DataFrame.
        if not (positions["ticker"].astype(str).str.upper() == "CASH").any():
            positions = pd.concat([positions, pd.DataFrame([{
                "ticker": "CASH", "sector": "CASH", "market_value": 0.0, "asset_type": "CASH"
            }])], ignore_index=True)
        positions = st.data_editor(
            positions, num_rows="dynamic", use_container_width=True, hide_index=True,
            key="fund_gov_positions",
        )
        nav_default = float(pd.to_numeric(positions.get("market_value", pd.Series(dtype=float)), errors="coerce").fillna(0).sum())
        st.caption("NAV harus diisi sebagai total aset bersih satu mata uang, termasuk kas dan kewajiban yang relevan. Nilai posisi saham saja bukan NAV.")
        nav_verified = st.checkbox("NAV total sudah dicocokkan dengan ledger/statement sumber", value=False, key="fund_gov_nav_verified")
        c1, c2, c3 = st.columns(3)
        nav = c1.number_input("NAV total terverifikasi (satu mata uang)", min_value=0.01, value=max(nav_default, 0.01), key="fund_gov_nav")
        max_position = c2.number_input("Batas posisi maksimum (%)", 0.0, 100.0, 20.0, key="fund_gov_max_position")
        max_sector = c3.number_input("Batas sektor maksimum (%)", 0.0, 100.0, 35.0, key="fund_gov_max_sector")
        min_cash = st.number_input("Kas minimum (%)", 0.0, 100.0, 0.0, key="fund_gov_min_cash")
        if st.button("Evaluasi risk limits", key="fund_gov_eval_limits"):
            st.session_state.pop("fund_governance_portfolio_limits", None)
            try:
                if not nav_verified:
                    raise ValueError("NAV total harus diverifikasi terhadap ledger/statement sebelum risk limits dinilai.")
                result = evaluate_portfolio_limits(
                    positions, nav,
                    {"max_position_pct": max_position, "max_sector_pct": max_sector, "min_cash_pct": min_cash},
                )
                _audit("PORTFOLIO_LIMIT_ASSESSMENT", {"status": result["status"], "breach_count": result["breach_count"]})
                st.session_state["fund_governance_portfolio_limits"] = result
            except Exception as exc:
                st.error(f"Assessment gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_portfolio_limits"):
            _show_result("Portfolio limit assessment", st.session_state["fund_governance_portfolio_limits"])

        st.subheader("Capital allocation budget")
        allocations = st.data_editor(
            pd.DataFrame(columns=["ticker", "amount"]), num_rows="dynamic",
            use_container_width=True, hide_index=True, key="fund_gov_allocations",
        )
        cap1, cap2 = st.columns(2)
        capital = cap1.number_input("Available capital", min_value=0.01, value=100000000.0, key="fund_gov_capital")
        max_alloc = cap2.number_input("Batas alokasi tunggal (%)", 0.0, 100.0, 25.0, key="fund_gov_max_alloc")
        if st.button("Evaluasi capital allocation", key="fund_gov_eval_capital"):
            st.session_state.pop("fund_governance_capital", None)
            try:
                result = evaluate_capital_allocation(allocations, capital, max_single_allocation_pct=max_alloc)
                _audit("CAPITAL_ALLOCATION_ASSESSMENT", {"status": result["status"], "breach_count": len(result["breaches"])})
                st.session_state["fund_governance_capital"] = result
            except Exception as exc:
                st.error(f"Assessment gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_capital"):
            _show_result("Capital allocation assessment", st.session_state["fund_governance_capital"])

    with tabs[1]:
        st.subheader("NAV reconciliation bridge")
        st.caption("Masukkan angka dari ledger dan statement yang sudah direkonsiliasi sumbernya. Gunakan satu mata uang dan satu periode.")
        with st.form("fund_gov_nav_form"):
            cols = st.columns(3)
            opening = cols[0].number_input("Opening NAV", min_value=0.0, value=0.0)
            closing = cols[1].number_input("Reported closing NAV", min_value=0.0, value=0.0)
            tolerance = cols[2].number_input("Tolerance amount", min_value=0.0, value=1.0)
            cols = st.columns(3)
            contributions = cols[0].number_input("Contributions", min_value=0.0, value=0.0)
            withdrawals = cols[1].number_input("Withdrawals", min_value=0.0, value=0.0)
            realized = cols[2].number_input("Realized P&L", value=0.0)
            cols = st.columns(3)
            unrealized = cols[0].number_input("Unrealized P&L", value=0.0)
            income = cols[1].number_input("Income / dividends", value=0.0)
            fees = cols[2].number_input("Fees", min_value=0.0, value=0.0)
            cols = st.columns(3)
            taxes = cols[0].number_input("Taxes", min_value=0.0, value=0.0)
            currency = cols[1].selectbox("Currency", ["IDR", "USD", "SGD", "EUR"])
            complete = cols[2].checkbox("Source statements complete and independently checked", value=False)
            submitted = st.form_submit_button("Reconcile NAV")
        if submitted:
            st.session_state.pop("fund_governance_nav", None)
            try:
                result = reconcile_nav(
                    opening_nav=opening, contributions=contributions, withdrawals=withdrawals,
                    realized_pnl=realized, unrealized_pnl=unrealized, income=income,
                    fees=fees, taxes=taxes, reported_closing_nav=closing,
                    tolerance_amount=tolerance, currency=currency, source_complete=complete,
                )
                _audit("NAV_RECONCILIATION_ASSESSMENT", {"status": result["status"], "currency": currency})
                st.session_state["fund_governance_nav"] = result
            except Exception as exc:
                st.error(f"Rekonsiliasi gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_nav"):
            _show_result("NAV reconciliation", st.session_state["fund_governance_nav"])
        st.caption("Ini internal NAV bridge; bukan konfirmasi kustodian, laporan keuangan audit, perhitungan pajak, atau statutory fund account.")

    with tabs[2]:
        st.subheader("Walk-forward validation evidence")
        st.caption("Isi tanggal train/test dan bukti OOS dari hasil backtest yang sudah ada. Jangan memasukkan in-sample metrics sebagai OOS.")
        fold_count = st.number_input(
            "Jumlah fold pengujian", min_value=1, max_value=20, value=3, step=1,
            key="fund_gov_fold_count",
        )
        folds = []
        with st.form("fund_gov_walk_forward_form"):
            for index in range(int(fold_count)):
                st.markdown(f"**Fold {index + 1}**")
                cols = st.columns(4)
                train_end = cols[0].text_input(
                    "Train end (YYYY-MM-DD)", key=f"fund_gov_fold_{index}_train_end",
                    placeholder="2024-12-31",
                )
                test_start = cols[1].text_input(
                    "Test start (YYYY-MM-DD)", key=f"fund_gov_fold_{index}_test_start",
                    placeholder="2025-01-01",
                )
                test_end = cols[2].text_input(
                    "Test end (YYYY-MM-DD)", key=f"fund_gov_fold_{index}_test_end",
                    placeholder="2025-06-30",
                )
                observations = cols[3].number_input(
                    "OOS observations", min_value=0, step=1, value=0,
                    key=f"fund_gov_fold_{index}_observations",
                )
                cols = st.columns(4)
                oos_return = cols[0].number_input(
                    "OOS return (%)", value=0.0, format="%.4f",
                    key=f"fund_gov_fold_{index}_return",
                )
                costs_included = cols[1].checkbox(
                    "Transaction costs included", key=f"fund_gov_fold_{index}_costs",
                )
                point_in_time = cols[2].checkbox(
                    "Point-in-time data", key=f"fund_gov_fold_{index}_pit",
                )
                universe_reviewed = cols[3].checkbox(
                    "Universe bias reviewed", key=f"fund_gov_fold_{index}_universe",
                )
                folds.append({
                    "train_end": train_end, "test_start": test_start, "test_end": test_end,
                    "oos_observations": int(observations), "oos_return_pct": oos_return,
                    "transaction_costs_included": costs_included,
                    "point_in_time_data": point_in_time,
                    "universe_bias_reviewed": universe_reviewed,
                })
            submitted = st.form_submit_button("Evaluasi walk-forward governance")
        if submitted:
            st.session_state.pop("fund_governance_walk_forward", None)
            try:
                result = evaluate_walk_forward(folds)
                _audit("WALK_FORWARD_GOVERNANCE_ASSESSMENT", {"status": result["status"], "fold_count": result["fold_count"]})
                st.session_state["fund_governance_walk_forward"] = result
            except Exception as exc:
                st.error(f"Validasi gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_walk_forward"):
            _show_result("Walk-forward assessment", st.session_state["fund_governance_walk_forward"])
        st.caption("Evidence completeness tidak membuktikan profitabilitas masa depan dan bukan persetujuan deployment modal.")

    with tabs[3]:
        st.subheader("Investment performance attribution")
        st.caption("Masukkan return dalam persen untuk setiap periode. Gunakan frekuensi yang konsisten dengan data benchmark.")
        period_count = st.number_input(
            "Jumlah periode", min_value=2, max_value=120, value=3, step=1,
            key="fund_gov_performance_period_count",
        )
        performance = []
        with st.form("fund_gov_performance_form"):
            periods_per_year = st.selectbox(
                "Periods per year", [12, 52, 252], index=2, key="fund_gov_periods_year",
            )
            for index in range(int(period_count)):
                cols = st.columns(3)
                st.markdown(f"**Periode {index + 1}**")
                period = cols[0].text_input(
                    "Period label", key=f"fund_gov_performance_{index}_period",
                    placeholder=f"2026-{index + 1:02d}",
                )
                portfolio_return = cols[1].number_input(
                    "Portfolio return (%)", value=0.0, format="%.4f",
                    key=f"fund_gov_performance_{index}_portfolio",
                )
                benchmark_return = cols[2].number_input(
                    "Benchmark return (%)", value=0.0, format="%.4f",
                    key=f"fund_gov_performance_{index}_benchmark",
                )
                performance.append({
                    "period": period,
                    "portfolio_return_pct": portfolio_return,
                    "benchmark_return_pct": benchmark_return,
                })
            submitted = st.form_submit_button("Calculate performance attribution")
        if submitted:
            st.session_state.pop("fund_governance_performance", None)
            try:
                result = calculate_performance_attribution(performance, periods_per_year=periods_per_year)
                _audit("PERFORMANCE_ATTRIBUTION_ASSESSMENT", {"status": result["status"], "period_count": result["period_count"]})
                st.session_state["fund_governance_performance"] = result
            except Exception as exc:
                st.error(f"Attribution gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_performance"):
            _show_result("Performance attribution", st.session_state["fund_governance_performance"])
        st.caption("Perhitungan indikatif arithmetic active return/tracking error; bukan Brinson attribution, TWR, atau money-weighted return.")

    with tabs[4]:
        st.subheader("Institutional reporting readiness")
        section_names = [
            "executive_summary", "portfolio", "valuation", "risk", "performance",
            "nav_reconciliation", "data_quality", "audit_trail", "disclosures",
        ]
        selected_sections = st.multiselect("Report sections available", section_names, default=[])
        as_of = st.date_input("As-of date")
        report_currency = st.selectbox("Reporting currency", ["IDR", "USD", "SGD", "EUR"], key="fund_gov_report_currency")
        lineage = st.text_area("Source lineage (one source/system per line)")
        unresolved = st.number_input("Unresolved report exceptions", min_value=0, step=1, value=0)
        if st.button("Evaluate report pack", key="fund_gov_eval_report"):
            st.session_state.pop("fund_governance_report", None)
            try:
                try:
                    audit = verify_audit_chain()
                except Exception as exc:
                    audit = {"valid": False, "error": type(exc).__name__}
                risk = st.session_state.get("portfolio_risk_governance_result") or {}
                nav_result = st.session_state.get("fund_governance_nav") or {}
                result = evaluate_institutional_report(
                    sections=selected_sections, as_of_date=as_of.isoformat(),
                    currency=report_currency,
                    source_lineage=[line.strip() for line in lineage.splitlines() if line.strip()],
                    nav_result=nav_result, risk_result=risk, audit_result=audit,
                    unresolved_exceptions=int(unresolved),
                )
                _audit("INSTITUTIONAL_REPORT_READINESS", {"status": result["status"]})
                st.session_state["fund_governance_report"] = result
            except Exception as exc:
                st.error(f"Report readiness gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_report"):
            _show_result("Institutional report readiness", st.session_state["fund_governance_report"])

    with tabs[5]:
        st.subheader("Operational controls & audit")
        try:
            audit = verify_audit_chain()
            if audit.get("valid"):
                st.success(f"Audit chain valid · {audit.get('checked_events', 0)} event diperiksa.")
            else:
                st.error(f"Audit chain invalid · failed event: {audit.get('failed_event_id')}")
        except Exception as exc:
            audit = {"valid": False, "error": type(exc).__name__}
            st.error(f"Audit chain tidak dapat diverifikasi: {type(exc).__name__}")
        maker = st.checkbox("Maker-checker evidence independently verified", value=False)
        freshness = st.checkbox("Data freshness / stale-data checks passed", value=False)
        backup = st.checkbox("Backup completed and restore verification passed", value=False)
        access = st.checkbox("User access review completed", value=False)
        incidents = st.number_input("Unresolved operational incidents", min_value=0, step=1, value=0)
        if st.button("Evaluate operational controls", key="fund_gov_eval_ops"):
            st.session_state.pop("fund_governance_operations", None)
            result = evaluate_operational_controls(
                audit_result=audit, maker_checker_complete=maker,
                data_freshness_ok=freshness, backup_verified=backup,
                access_review_complete=access, unresolved_incidents=int(incidents),
            )
            try:
                _audit("OPERATIONAL_CONTROLS_ASSESSMENT", {"status": result["status"], "incident_count": int(incidents)})
                st.session_state["fund_governance_operations"] = result
            except Exception as exc:
                st.error(f"Assessment tidak disimpan karena audit gagal: {type(exc).__name__}: {exc}")
        if st.session_state.get("fund_governance_operations"):
            _show_result("Operational controls", st.session_state["fund_governance_operations"])

    st.divider()
    st.error("Status keseluruhan: REVIEW REQUIRED sampai seluruh bukti independen tervalidasi dan disetujui manusia.")
    st.caption("Analisis AI hanya interpretasi atas data sumber; verifikasi angka dan jangan jadikan satu-satunya dasar keputusan.")
