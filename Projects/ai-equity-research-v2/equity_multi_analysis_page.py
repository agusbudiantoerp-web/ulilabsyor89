"""Equity micro, technical and broker-flow analysis page.

Yahoo Finance provides market and issuer data where available. Broker-level
bandarmology is never inferred from OHLCV; it requires a user-supplied broker
transaction summary with explicit buy/sell values.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

from ui_theme import render_page_hero
from security_controls import require_permission, record_audit_event


def _safe_float(value: Any) -> float | None:
    try:
        number = float(value)
        return number if np.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _market_symbol(symbol: str, market: str) -> str:
    value = str(symbol or "").strip().upper()
    if not value:
        raise ValueError("Ticker wajib diisi.")
    if market == "IDX" and not value.endswith(".JK"):
        value += ".JK"
    return value


def fetch_equity_micro_data(symbol: str, market: str, period: str = "5y") -> dict[str, Any]:
    """Fetch quote, history and statements; preserve missing values as unavailable."""
    resolved = _market_symbol(symbol, market)
    ticker = yf.Ticker(resolved)
    warnings: list[str] = []
    try:
        info = ticker.get_info()
        if not isinstance(info, dict):
            info = {}
    except Exception as exc:
        info = {}
        warnings.append(f"Metadata perusahaan tidak tersedia: {type(exc).__name__}: {exc}")

    try:
        history = ticker.history(period=period, auto_adjust=False, actions=False)
        if not isinstance(history, pd.DataFrame):
            history = pd.DataFrame()
    except Exception as exc:
        history = pd.DataFrame()
        warnings.append(f"Riwayat harga tidak tersedia: {type(exc).__name__}: {exc}")

    statements: dict[str, pd.DataFrame] = {}
    for key, attr in (
        ("Income statement", "income_stmt"),
        ("Balance sheet", "balance_sheet"),
        ("Cash flow", "cashflow"),
    ):
        try:
            frame = getattr(ticker, attr)
            statements[key] = frame.copy() if isinstance(frame, pd.DataFrame) else pd.DataFrame()
        except Exception as exc:
            statements[key] = pd.DataFrame()
            warnings.append(f"{key} tidak tersedia: {type(exc).__name__}: {exc}")

    if history.empty:
        warnings.append("Tidak ada riwayat harga untuk menghitung indikator teknikal.")
    if not any(not frame.empty for frame in statements.values()):
        warnings.append("Laporan keuangan tidak tersedia dari sumber data yang dipakai.")

    return {
        "ticker": resolved,
        "company": info.get("longName") or info.get("shortName") or resolved,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "currency": info.get("financialCurrency") or info.get("currency"),
        "exchange": info.get("exchange"),
        "market_cap": _safe_float(info.get("marketCap")),
        "info": info,
        "history": history,
        "statements": statements,
        "warnings": warnings,
        "source": "Yahoo Finance / yfinance",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


def build_fundamental_metrics(info: dict[str, Any]) -> list[dict[str, Any]]:
    fields = [
        ("Market capitalization", "marketCap", "currency"),
        ("Trailing P/E", "trailingPE", "x"),
        ("Forward P/E", "forwardPE", "x"),
        ("Price / Book", "priceToBook", "x"),
        ("EV / EBITDA", "enterpriseToEbitda", "x"),
        ("Return on equity", "returnOnEquity", "%"),
        ("Return on assets", "returnOnAssets", "%"),
        ("Profit margin", "profitMargins", "%"),
        ("Operating margin", "operatingMargins", "%"),
        ("Revenue growth", "revenueGrowth", "%"),
        ("Earnings growth", "earningsGrowth", "%"),
        ("Debt / Equity", "debtToEquity", "%"),
        ("Current ratio", "currentRatio", "x"),
        ("Free cash flow", "freeCashflow", "currency"),
        ("Dividend yield", "dividendYield", "%"),
        ("Beta", "beta", "x"),
    ]
    rows = []
    for label, key, unit in fields:
        value = _safe_float(info.get(key))
        if value is None:
            display = "Tidak tersedia"
        elif unit == "%":
            display = f"{value * 100:.2f}%" if abs(value) <= 2 else f"{value:.2f}%"
        elif unit == "currency":
            display = f"{value:,.0f}"
        else:
            display = f"{value:.2f} {unit}"
        rows.append({"Metric": label, "Value": display, "Raw value": value})
    return rows


def calculate_technical_indicators(history: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    if history is None or history.empty or "Close" not in history:
        return pd.DataFrame(), {"status": "INSUFFICIENT_DATA", "message": "Riwayat harga tidak tersedia."}
    frame = history.copy()
    close = pd.to_numeric(frame["Close"], errors="coerce")
    volume = pd.to_numeric(frame.get("Volume", pd.Series(index=frame.index, dtype=float)), errors="coerce")
    frame["SMA20"] = close.rolling(20).mean()
    frame["SMA50"] = close.rolling(50).mean()
    frame["SMA200"] = close.rolling(200).mean()
    frame["EMA20"] = close.ewm(span=20, adjust=False).mean()
    frame["EMA50"] = close.ewm(span=50, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    frame["RSI14"] = 100 - (100 / (1 + rs))
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    frame["MACD"] = ema12 - ema26
    frame["MACD_signal"] = frame["MACD"].ewm(span=9, adjust=False).mean()
    frame["Volume_MA20"] = volume.rolling(20).mean()
    frame["Relative_volume"] = volume / frame["Volume_MA20"].replace(0, np.nan)
    if {"High", "Low"}.issubset(frame.columns):
        high = pd.to_numeric(frame["High"], errors="coerce")
        low = pd.to_numeric(frame["Low"], errors="coerce")
        previous = close.shift(1)
        true_range = pd.concat([(high - low), (high - previous).abs(), (low - previous).abs()], axis=1).max(axis=1)
        frame["ATR14"] = true_range.rolling(14).mean()
    latest = frame.iloc[-1]
    last_close = _safe_float(latest.get("Close"))
    rsi = _safe_float(latest.get("RSI14"))
    sma20 = _safe_float(latest.get("SMA20"))
    sma50 = _safe_float(latest.get("SMA50"))
    sma200 = _safe_float(latest.get("SMA200"))
    macd = _safe_float(latest.get("MACD"))
    macd_signal = _safe_float(latest.get("MACD_signal"))
    relvol = _safe_float(latest.get("Relative_volume"))
    trend = "BULLISH" if last_close and sma50 and sma200 and last_close > sma50 > sma200 else (
        "BEARISH" if last_close and sma50 and sma200 and last_close < sma50 < sma200 else "MIXED / NOT CONFIRMED"
    )
    signals = {
        "status": "AVAILABLE",
        "last_close": last_close,
        "rsi14": rsi,
        "sma20": sma20,
        "sma50": sma50,
        "sma200": sma200,
        "macd": macd,
        "macd_signal": macd_signal,
        "relative_volume": relvol,
        "trend": trend,
        "momentum": "POSITIVE" if macd is not None and macd_signal is not None and macd > macd_signal else "NEGATIVE / UNCONFIRMED",
        "volume_confirmation": "ABOVE AVERAGE" if relvol is not None and relvol >= 1.2 else "NOT CONFIRMED",
        "as_of": str(frame.index[-1]),
    }
    return frame, signals


def analyze_broker_flow(upload: pd.DataFrame) -> dict[str, Any]:
    required = {"broker", "buy_value", "sell_value"}
    normalized = {str(column).strip().lower(): column for column in upload.columns}
    if not required.issubset(normalized):
        return {"status": "INVALID_INPUT", "message": "Kolom wajib: broker, buy_value, sell_value."}
    frame = upload.rename(columns={original: normalized_name for normalized_name, original in normalized.items()}).copy()
    for column in ("buy_value", "sell_value"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=["broker", "buy_value", "sell_value"])
    if frame.empty:
        return {"status": "INSUFFICIENT_DATA", "message": "Tidak ada baris broker dengan nilai beli dan jual yang valid."}
    frame["net_value"] = frame["buy_value"] - frame["sell_value"]
    grouped = frame.groupby("broker", as_index=False).agg(
        buy_value=("buy_value", "sum"),
        sell_value=("sell_value", "sum"),
        net_value=("net_value", "sum"),
    ).sort_values("net_value", ascending=False)
    total_buy = float(grouped["buy_value"].sum())
    total_sell = float(grouped["sell_value"].sum())
    net = total_buy - total_sell
    return {
        "status": "AVAILABLE",
        "summary": {
            "total_buy": total_buy,
            "total_sell": total_sell,
            "net_value": net,
            "net_flow_pct": net / total_buy * 100 if total_buy else None,
            "brokers_net_buy": int((grouped["net_value"] > 0).sum()),
            "brokers_net_sell": int((grouped["net_value"] < 0).sum()),
        },
        "brokers": grouped,
        "interpretation": "Net buy" if net > 0 else "Net sell" if net < 0 else "Balanced",
    }


def _audit(ticker: str, action: str) -> None:
    try:
        record_audit_event(
            st.session_state.get("_auth_subject_id", ""),
            st.session_state.get("_auth_role", ""),
            action,
            "equity_micro_technical_bandarmology",
            ticker,
        )
    except Exception:
        st.info("Analisis ditampilkan; pencatatan audit tidak dapat dikonfirmasi.")


def render_equity_multi_analysis() -> None:
    require_permission(st.session_state.get("_auth_role"), "run_analysis")
    render_page_hero(
        "EQUITY INTELLIGENCE",
        "Micro / Fundamental · Technical · Bandarmology",
        "Analisis emiten secara terpadu: kualitas bisnis, kesehatan keuangan, tren harga, serta aliran transaksi broker berbasis data.",
        "COMPANY QUALITY  ·  PRICE ACTION  ·  BROKER FLOW",
    )
    st.info("Pilih satu emiten IDX atau US. Setiap kesimpulan mengikuti ketersediaan dan tanggal sumber data; indikator teknikal bukan prediksi harga.")
    with st.sidebar:
        market = st.selectbox("Pasar", ["IDX", "US"], key="multi_analysis_market")
        default_ticker = "BBCA" if market == "IDX" else "AAPL"
        symbol = st.text_input("Ticker", default_ticker, key="multi_analysis_ticker")
        period = st.selectbox("Riwayat harga", ["6mo", "1y", "2y", "5y", "10y"], index=3, key="multi_analysis_period")
        run = st.button("Jalankan analisis emiten", type="primary", use_container_width=True)
    if not run:
        st.caption("Masukkan ticker di panel kiri lalu tekan Jalankan analisis emiten.")
        return
    try:
        with st.spinner("Mengambil data emiten, laporan keuangan, dan riwayat harga..."):
            data = fetch_equity_micro_data(symbol, market, period)
            technical_frame, technical = calculate_technical_indicators(data["history"])
        _audit(data["ticker"], "RUN_MULTI_ANALYSIS")
    except Exception as exc:
        st.error(f"Analisis gagal dijalankan: {type(exc).__name__}: {exc}")
        return

    st.subheader(f"{data['company']} · {data['ticker']}")
    st.caption(f"{data.get('sector') or 'Sektor tidak tersedia'} · {data.get('industry') or 'Industri tidak tersedia'} · Mata uang laporan: {data.get('currency') or 'Tidak tersedia'}")
    st.caption(f"Sumber utama: {data['source']} · Diambil: {data['retrieved_at']}")
    if data["warnings"]:
        with st.expander("Peringatan kualitas dan cakupan data", expanded=True):
            for warning in data["warnings"]:
                st.warning(warning)

    fundamental_tab, technical_tab, bandarmology_tab, statements_tab = st.tabs([
        "1. Micro / Fundamental", "2. Technical Analysis", "3. Bandarmology", "4. Financial Statements"
    ])
    with fundamental_tab:
        st.markdown("#### Company quality & valuation snapshot")
        metrics = build_fundamental_metrics(data["info"])
        visible = [row for row in metrics if row["Value"] != "Tidak tersedia"]
        if visible:
            st.dataframe(pd.DataFrame(visible)[["Metric", "Value"]], use_container_width=True, hide_index=True)
        else:
            st.warning("Rasio fundamental tidak tersedia dari sumber data. Tidak ada nilai yang direkayasa.")
        st.markdown("#### Micro analysis checklist")
        checks = [
            ("Profitability", data["info"].get("returnOnEquity"), "ROE"),
            ("Asset efficiency", data["info"].get("returnOnAssets"), "ROA"),
            ("Revenue growth", data["info"].get("revenueGrowth"), "Revenue growth"),
            ("Leverage", data["info"].get("debtToEquity"), "Debt / Equity"),
            ("Cash generation", data["info"].get("freeCashflow"), "Free cash flow"),
        ]
        for label, value, field in checks:
            st.write(f"**{label}:** {field} tersedia" if _safe_float(value) is not None else f"**{label}:** data belum tersedia — perlu verifikasi laporan.")
        st.caption("Rasio Yahoo Finance adalah ringkasan vendor. Verifikasi definisi, periode, mata uang, dan laporan emiten sebelum keputusan investasi.")
    with technical_tab:
        if technical.get("status") != "AVAILABLE":
            st.warning(technical.get("message", "Data teknikal tidak tersedia."))
        else:
            cols = st.columns(4)
            for col, label, value, fmt in [
                (cols[0], "Last close", technical["last_close"], ",.2f"),
                (cols[1], "RSI 14", technical["rsi14"], ".1f"),
                (cols[2], "Relative volume", technical["relative_volume"], ".2f"),
                (cols[3], "Trend", technical["trend"], ""),
            ]:
                col.metric(label, format(value, fmt) if isinstance(value, (int, float)) and value is not None else str(value or "N/A"))
            st.write(f"**MACD:** {technical['momentum']} · **Volume:** {technical['volume_confirmation']}")
            st.caption(f"Indikator dihitung dari harga harian hingga {technical['as_of']}.")
            chart_cols = [column for column in ["Close", "SMA20", "SMA50", "SMA200"] if column in technical_frame]
            st.line_chart(technical_frame[chart_cols].tail(260), use_container_width=True)
            st.line_chart(technical_frame[["RSI14"]].tail(180), use_container_width=True)
            st.dataframe(technical_frame.tail(10).reset_index(), use_container_width=True, hide_index=True)
    with bandarmology_tab:
        st.markdown("#### Broker accumulation / distribution")
        st.warning("Data broker flow tidak disediakan oleh Yahoo Finance. Analisis akumulasi/distribusi broker hanya dihitung jika Anda mengunggah ringkasan transaksi broker yang valid. Harga-volume saja bukan bukti aktivitas bandar.")
        uploaded = st.file_uploader(
            "Upload CSV ringkasan broker",
            type=["csv"],
            key=f"broker_flow_{data['ticker']}",
            help="Kolom wajib: broker, buy_value, sell_value. Nilai beli/jual harus memakai satuan dan periode yang sama.",
        )
        if uploaded is not None:
            try:
                broker_data = analyze_broker_flow(pd.read_csv(uploaded))
                if broker_data["status"] == "AVAILABLE":
                    summary = broker_data["summary"]
                    bcols = st.columns(4)
                    bcols[0].metric("Total buy", f"{summary['total_buy']:,.0f}")
                    bcols[1].metric("Total sell", f"{summary['total_sell']:,.0f}")
                    bcols[2].metric("Net flow", f"{summary['net_value']:,.0f}")
                    bcols[3].metric("Net-buy brokers", summary["brokers_net_buy"])
                    st.success(f"Ringkasan transaksi menunjukkan {broker_data['interpretation']} agregat untuk file/periode yang diunggah.")
                    st.dataframe(broker_data["brokers"], use_container_width=True, hide_index=True)
                    st.caption("Hasil hanya mewakili file yang diunggah. Periksa tanggal, kode broker, crossing, transaksi negosiasi, dan satuan nilai.")
                else:
                    st.error(broker_data.get("message", "Format data broker tidak valid."))
            except Exception as exc:
                st.error(f"CSV tidak dapat dibaca: {type(exc).__name__}: {exc}")
        else:
            st.info("Status: INSUFFICIENT DATA · Belum ada data broker. Tidak ada sinyal akumulasi/distribusi yang akan dibuat.")
    with statements_tab:
        for label, frame in data["statements"].items():
            st.markdown(f"#### {label}")
            if frame.empty:
                st.info(f"{label}: data tidak tersedia.")
            else:
                st.dataframe(frame, use_container_width=True)
    st.caption("Platform ini adalah alat bantu riset, bukan nasihat investasi atau rekomendasi transaksi.")
