"""Target Price page: explicit valuation bridge, separate from DCF intrinsic value."""
from __future__ import annotations
import pandas as pd
import streamlit as st
from security_controls import require_permission
from target_price_engine import build_target_price, ev_ebitda_target_price, pbv_target_price, per_target_price
from ui_theme import render_page_hero

def _saved_dcf_value() -> float | None:
    result = st.session_state.get("equity_multistage_dcf") or {}
    if not result.get("available"):
        return None
    try:
        value = float(result.get("intrinsic_value_per_share"))
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None

def render_target_price() -> None:
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    render_page_hero("TARGET PRICE INTELLIGENCE", "Target Price & Valuation Bridge", "A transparent target-price estimate built from selected valuation methods. DCF intrinsic value remains a separate metric.", "TARGET PRICE  ·  FAIR VALUE  ·  UPSIDE / DOWNSIDE")
    st.warning("PENTING: DCF Intrinsic Value bukan otomatis Target Price. Target Price di halaman ini adalah estimasi berbasis kombinasi metode valuasi yang Anda pilih; bukan prediksi ML dan bukan jaminan harga pasar.")
    research = st.session_state.get("equity_result") or {}
    dcf_value = _saved_dcf_value()
    ticker_default = str(research.get("ticker") or "").upper()
    c1, c2, c3 = st.columns(3)
    ticker = c1.text_input("Ticker", value=ticker_default, key="tp_ticker").strip().upper()
    if not ticker_default or ticker != ticker_default:
        dcf_value = None
        if st.session_state.get("equity_multistage_dcf"):
            st.warning("Hasil DCF tersimpan tidak otomatis digunakan karena ticker tidak dapat dipastikan sama dengan ticker riset aktif. Jalankan ulang Equity Research dan Multi-Stage DCF untuk ticker ini.")
    current_default = research.get("current_price") or research.get("price") or 1000.0
    try:
        current_default = max(float(current_default), 0.01)
    except (TypeError, ValueError):
        current_default = 1000.0
    current_price = c2.number_input("Current Price", min_value=0.01, value=current_default, step=10.0, help="Harga pasar per saham dalam quote currency.")
    if not (research.get("current_price") or research.get("price")):
        st.warning("Harga pasar belum terhubung dari Equity Research. Nilai awal hanya placeholder; masukkan harga terakhir yang sudah diverifikasi sebelum menghitung.")
    horizon = c3.selectbox("Target horizon", [3, 6, 9, 12, 18, 24], index=3, format_func=lambda x: f"{x} bulan")
    components = []
    input_errors = []
    st.subheader("1. DCF Intrinsic Value")
    if dcf_value is not None:
        st.metric("Saved Multi-Stage DCF intrinsic value/share", f"{dcf_value:,.2f}")
        use_dcf = st.checkbox("Sertakan DCF sebagai salah satu komponen Target Price", value=True)
        dcf_weight = st.number_input("Bobot DCF", min_value=0.1, max_value=100.0, value=1.0, step=0.1, disabled=not use_dcf)
        if use_dcf:
            components.append({"name": "Multi-Stage DCF", "method": "DCF intrinsic value/share", "value": dcf_value, "weight": dcf_weight, "source": "Saved equity_multistage_dcf in current research session"})
    else:
        st.info("Belum ada hasil Multi-Stage DCF tersimpan untuk sesi analisis ini. DCF tidak akan diisi dengan angka perkiraan.")
    st.subheader("2. Relative Valuation")
    st.caption("Masukkan forward metrics dan target multiple berdasarkan peer set yang relevan. Pastikan mata uang dan satuan konsisten.")
    with st.expander("P/E — Forward EPS × Target P/E", expanded=True):
        use_per = st.checkbox("Gunakan metode P/E", value=False, key="tp_use_per")
        a, b, c = st.columns(3)
        eps = a.number_input("Forward EPS", min_value=0.0, value=0.0, key="tp_eps")
        pe = b.number_input("Target P/E", min_value=0.0, value=0.0, key="tp_pe")
        per_weight = c.number_input("Bobot P/E", min_value=0.1, value=1.0, key="tp_per_weight", disabled=not use_per)
        if use_per:
            try:
                components.append({"name": "Forward P/E", "method": "Forward EPS × Target P/E", "value": per_target_price(eps, pe), "weight": per_weight, "source": "User-supplied forward EPS and peer-derived target P/E"})
            except ValueError as exc:
                input_errors.append(f"P/E: {exc}")
    with st.expander("P/BV — Forward BVPS × Target P/BV", expanded=False):
        use_pbv = st.checkbox("Gunakan metode P/BV", value=False, key="tp_use_pbv")
        a, b, c = st.columns(3)
        bvps = a.number_input("Forward BVPS", min_value=0.0, value=0.0, key="tp_bvps")
        pb = b.number_input("Target P/BV", min_value=0.0, value=0.0, key="tp_pb")
        pbv_weight = c.number_input("Bobot P/BV", min_value=0.1, value=1.0, key="tp_pbv_weight", disabled=not use_pbv)
        if use_pbv:
            try:
                components.append({"name": "Forward P/BV", "method": "Forward BVPS × Target P/BV", "value": pbv_target_price(bvps, pb), "weight": pbv_weight, "source": "User-supplied forward BVPS and peer-derived target P/BV"})
            except ValueError as exc:
                input_errors.append(f"P/BV: {exc}")
    with st.expander("EV/EBITDA — Enterprise Value to Equity Value", expanded=False):
        use_ev = st.checkbox("Gunakan metode EV/EBITDA", value=False, key="tp_use_ev")
        a, b, c = st.columns(3)
        ebitda = a.number_input("Forward EBITDA (model currency)", min_value=0.0, value=0.0, key="tp_ebitda")
        ev_multiple = b.number_input("Target EV/EBITDA", min_value=0.0, value=0.0, key="tp_ev_multiple")
        ev_weight = c.number_input("Bobot EV/EBITDA", min_value=0.1, value=1.0, key="tp_ev_weight", disabled=not use_ev)
        d, e, f = st.columns(3)
        net_debt = d.number_input("Net debt (+) / net cash (-)", value=0.0, key="tp_net_debt")
        shares = e.number_input("Diluted shares outstanding", min_value=0.0, value=0.0, key="tp_shares")
        fx = f.number_input("FX: quote currency per model currency", min_value=0.000001, value=1.0, key="tp_fx")
        if use_ev:
            try:
                components.append({"name": "EV/EBITDA", "method": "(Forward EBITDA × Target EV/EBITDA − Net Debt) / Diluted Shares × FX", "value": ev_ebitda_target_price(ebitda, ev_multiple, net_debt, shares, fx), "weight": ev_weight, "source": "User-supplied forward EBITDA, capital structure, shares, FX and target multiple"})
            except ValueError as exc:
                input_errors.append(f"EV/EBITDA: {exc}")
    st.subheader("3. Calculate Target Price")
    if input_errors:
        for message in input_errors:
            st.error("Input metode yang dipilih belum valid: " + message)
    if st.button("Calculate Target Price", type="primary", use_container_width=True):
        if input_errors:
            st.session_state.pop("target_price_result", None)
            st.error("Perbaiki seluruh input metode yang dipilih sebelum menghitung.")
        else:
            try:
                result = build_target_price(components, current_price=current_price, horizon_months=int(horizon))
                result["ticker"] = ticker
                st.session_state["target_price_result"] = result
            except Exception as exc:
                st.error(f"Target Price gagal dihitung: {type(exc).__name__}: {exc}")
    result = st.session_state.get("target_price_result") or {}
    if result.get("available"):
        if ticker and result.get("ticker") and ticker != result["ticker"]:
            st.warning("Ticker berubah sejak perhitungan terakhir. Hitung ulang agar hasil tidak tertukar.")
        a, b, c, d = st.columns(4)
        a.metric("Target Price", f"{result['target_price']:,.2f}")
        b.metric("Current Price", f"{result['current_price']:,.2f}")
        c.metric("Upside / Downside", f"{result['upside_downside_pct']:+.2f}%")
        d.metric("Horizon", f"{result['horizon_months']} bulan")
        st.caption(f"Metode aktif: {result['method_count']} · {result['methodology']}")
        st.dataframe(pd.DataFrame(result["components"]), use_container_width=True, hide_index=True)
        st.info(result["warning"])
        if result.get("excluded_methods"):
            st.caption("Metode yang tidak digunakan:")
            st.dataframe(pd.DataFrame(result["excluded_methods"]), use_container_width=True, hide_index=True)
    elif result:
        st.warning(result.get("reason", "Target Price belum tersedia."))
    st.divider()
    st.markdown("**Interpretasi yang wajib dipertahankan dalam setiap laporan**")
    st.markdown("- **DCF Intrinsic Value:** hasil model arus kas; bukan target price secara otomatis.\n- **Target Price:** estimasi harga sasaran dari metode yang dipilih dan bobot yang dinyatakan.\n- **Upside/Downside:** dihitung dari Target Price terhadap Current Price.\n- **ML Expected Return:** jika kelak tersedia, tampil sebagai output prediksi terpisah dan tidak dicampur diam-diam ke valuasi.")
