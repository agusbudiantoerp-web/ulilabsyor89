from __future__ import annotations

import os
import sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import server as engine

# Streamlit secrets are read at runtime; never commit API credentials.
try:
    secret_key = st.secrets.get("ZAPI_KEY", "")
    if secret_key:
        os.environ["ZAPI_KEY"] = str(secret_key)
except Exception:
    pass

st.set_page_config(
    page_title="Quant Terminal | Ulilabsyor",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
  .stApp {background: radial-gradient(ellipse at top left, #17213c 0%, #0a1020 42%, #070b14 100%);}
  [data-testid="stMetric"] {background:rgba(20,31,55,.72);border:1px solid #263858;padding:14px;border-radius:12px;}
  [data-testid="stMetricLabel"] {color:#9fb2d3;}
  div[data-testid="stDataFrame"] {border:1px solid #263858;border-radius:10px;overflow:hidden;}
  .qt-caption {color:#9fb2d3;font-size:.88rem;}
  .qt-pill {display:inline-block;border:1px solid #36527a;border-radius:20px;padding:3px 10px;margin-right:6px;color:#b8d5ff;font-size:.78rem;}
  section[data-testid="stSidebar"] {background:#0b1425;}
</style>
""", unsafe_allow_html=True)

WIB = ZoneInfo("Asia/Jakarta")
DEFAULT_WATCH = ["BBCA", "BBRI", "BMRI", "TLKM", "ASII", "ANTM", "ADRO", "AMMN", "BREN", "GOTO"]
IDX_SYMBOLS = [x for x in engine.GROUPS.get("IDX", []) if x != "IHSG"]


def fmt_number(value, decimals=2):
    try:
        if value is None or pd.isna(value):
            return "—"
        return f"{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return "—"


def fmt_pct(value):
    try:
        if value is None or pd.isna(value):
            return "—"
        return f"{float(value) * 100:+.2f}%"
    except (TypeError, ValueError):
        return "—"


def make_engine_query(asset, strategy, fast, slow, stop, capital, fee, volume_multiple, trend_filter):
    return {
        "asset": [asset], "strat": [strategy], "fast": [str(fast)], "slow": [str(slow)],
        "stop": [str(stop)], "cap": [str(capital)], "fee": [str(fee)],
        "vm": [str(volume_multiple)], "mode": ["lo"], "rules": ["1"],
    }


st.title("📈 QUANT TERMINAL")
st.caption("IDX market intelligence · quantitative research · systematic backtesting")
st.markdown(
    '<span class="qt-pill">STREAMLIT CLOUD</span>'
    '<span class="qt-pill">PYTHON ENGINE</span>'
    '<span class="qt-pill">YAHOO FINANCE CHART</span>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Terminal controls")
    watchlist = st.multiselect(
        "IDX live monitor",
        options=IDX_SYMBOLS,
        default=[x for x in DEFAULT_WATCH if x in IDX_SYMBOLS],
        max_selections=20,
        help="Yahoo Finance intraday chart. Ketersediaan dan keterlambatan mengikuti penyedia data.",
    )
    refresh_quotes = st.button("↻ Refresh market quotes", use_container_width=True)
    st.divider()
    st.subheader("Backtest parameters")
    asset = st.selectbox("Instrument", options=list(engine.PRICES.keys()), index=list(engine.PRICES.keys()).index("BBCA") if "BBCA" in engine.PRICES else 0)
    strategy = st.selectbox("Strategy", ["sma", "macd", "rsi", "bb", "brk", "obv"], format_func=lambda x: {
        "sma": "Moving Average Crossover", "macd": "MACD", "rsi": "RSI Reversal",
        "bb": "Bollinger Bands", "brk": "Volume Breakout", "obv": "OBV Trend",
    }[x])
    fast_defaults = {"sma": 20, "macd": 12, "rsi": 14, "bb": 20, "brk": 20, "obv": 20}
    slow_defaults = {"sma": 60, "macd": 26, "rsi": 30, "bb": 2, "brk": 10, "obv": 50}
    fast = st.number_input("Fast / period", min_value=2, max_value=200, value=fast_defaults[strategy], key=f"qt_fast_{strategy}")
    slow = st.number_input("Slow / threshold", min_value=1, max_value=250, value=slow_defaults[strategy], key=f"qt_slow_{strategy}")
    stop = st.number_input("Stop loss (%)", min_value=0.0, max_value=50.0, value=8.0, step=0.5)
    capital = st.number_input("Initial capital", min_value=1_000_000.0, value=100_000_000.0, step=10_000_000.0)
    fee = st.number_input("Transaction fee (%)", min_value=0.0, max_value=5.0, value=0.15, step=0.05)
    volume_multiple = st.number_input("Volume multiplier", min_value=0.1, max_value=10.0, value=1.5, step=0.1)
    trend_filter = st.number_input("Trend filter SMA (0 = off)", min_value=0, max_value=500, value=200, step=10)
    run_backtest = st.button("Run quantitative analysis", type="primary", use_container_width=True)

tabs = st.tabs(["Market Monitor", "Strategy Lab", "IDX Universe", "Order Flow", "System & Data"])

# --- Market monitor: no simulation fallback is ever presented as a quote. ---
with tabs[0]:
    st.subheader("IDX intraday market monitor")
    st.caption("Harga bersumber dari Yahoo Finance chart endpoint. Feed dapat tertunda; ini bukan jaminan tick real-time.")
    if not watchlist:
        st.info("Pilih minimal satu saham pada sidebar.")
    else:
        if os.environ.get("QT_DISABLE_LIVE") == "1":
            st.session_state["qt_watchlist"] = list(watchlist)
            st.session_state["qt_yahoo_snapshot"] = {
                "ok": False, "rows": [], "errors": [],
                "error": "Live provider dinonaktifkan pada pengujian otomatis.",
            }
        elif refresh_quotes or "qt_yahoo_snapshot" not in st.session_state or st.session_state.get("qt_watchlist") != watchlist:
            if refresh_quotes:
                with engine._YAHOO_CACHE_LOCK:
                    engine._YAHOO_CACHE.clear()
            st.session_state["qt_watchlist"] = list(watchlist)
            with st.spinner("Mengambil candle intraday dari Yahoo Finance..."):
                st.session_state["qt_yahoo_snapshot"] = engine.yahoo_market({"codes": [",".join(watchlist)]})
        snapshot = st.session_state.get("qt_yahoo_snapshot", {})
        rows = snapshot.get("rows", []) if isinstance(snapshot, dict) else []
        errors = snapshot.get("errors", []) if isinstance(snapshot, dict) else []
        if rows:
            usable = [r for r in rows if r.get("status") in ("LIVE", "DELAYED", "CLOSED") and r.get("last") is not None]
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Valid quote", f"{len(usable)} / {len(watchlist)}")
            k2.metric("Stale / invalid", len(rows) - len(usable) + len(errors))
            k3.metric("Data source", "Yahoo Finance")
            k4.metric("Last fetch (WIB)", datetime.now(WIB).strftime("%H:%M:%S"))
            table = []
            for row in rows:
                table.append({
                    "Ticker": row.get("code"), "Last (Rp)": row.get("last"),
                    "Change (%)": row.get("change_pct"), "High (5d)": row.get("hi5"),
                    "Low (5d)": row.get("lo5"), "Candle time (WIB)": row.get("last_at"),
                    "Age (min)": row.get("age_minutes"), "Provider delay (min)": row.get("delay_minutes"),
                    "Market state": row.get("market_state"), "Quote status": row.get("status"),
                })
            df = pd.DataFrame(table)
            st.dataframe(
                df.style.format({
                    "Last (Rp)": lambda x: fmt_number(x, 0),
                    "Change (%)": lambda x: fmt_number(x, 2),
                    "High (5d)": lambda x: fmt_number(x, 0),
                    "Low (5d)": lambda x: fmt_number(x, 0),
                    "Age (min)": lambda x: fmt_number(x, 1),
                    "Provider delay (min)": lambda x: fmt_number(x, 0),
                }),
                use_container_width=True, hide_index=True,
            )
            if len(usable) != len(watchlist):
                st.warning("Sebagian simbol belum memiliki kuotasi yang valid atau datanya sudah stale. Nilai tersebut tidak boleh dianggap harga live.")
            if snapshot.get("fetched_at"):
                st.caption(f"Fetched at: {snapshot['fetched_at']} · {snapshot.get('source', 'Yahoo Finance')}")
            st.info(snapshot.get("delay_notice", "Keterlambatan data mengikuti metadata penyedia."))
        else:
            st.error("Yahoo Finance belum memberikan kuotasi intraday yang dapat digunakan.")
        if errors:
            st.warning("Kesalahan per simbol: " + " | ".join(f"{x.get('code')}: {x.get('error')}" for x in errors[:8]))
        if snapshot and not snapshot.get("ok") and not errors:
            st.warning(snapshot.get("error", "Tidak ada data yang dapat ditampilkan."))

# --- Strategy lab ---
with tabs[1]:
    st.subheader("Quantitative strategy research")
    st.caption("Engine backtest menggunakan data historis CSV jika tersedia. Jika tidak, engine menggunakan data simulasi dan hasilnya hanya demonstrasi metodologi.")
    if run_backtest:
        query = make_engine_query(asset, strategy, int(fast), int(slow), float(stop), float(capital), float(fee), float(volume_multiple), int(trend_filter))
        engine.CTX.tf = int(trend_filter)
        with st.spinner("Menjalankan backtest dan parameter grid..."):
            st.session_state["qt_backtest_result"] = engine.payload(query)
            st.session_state["qt_backtest_params"] = {"asset": asset, "strategy": strategy, "fast": int(fast), "slow": int(slow)}
    result = st.session_state.get("qt_backtest_result")
    if not result:
        st.info("Atur parameter pada sidebar lalu klik **Run quantitative analysis**.")
    elif result.get("error"):
        st.error(result["error"])
    else:
        source = result.get("src", engine.SRC)
        if source.lower() == "simulasi":
            st.warning("MODE SIMULASI: tidak ada CSV historis yang valid. Angka backtest bukan performa pasar aktual.")
        else:
            st.success(f"Data source: {source}. Periksa rentang tanggal dan kualitas CSV sebelum mengambil keputusan.")
        stats = result.get("stats", {})
        base = result.get("base", {})
        a, b, c, d, e = st.columns(5)
        a.metric("Strategy return", fmt_pct(stats.get("ret")))
        b.metric("CAGR", fmt_pct(stats.get("cagr")))
        c.metric("Sharpe", fmt_number(stats.get("sharpe"), 2))
        d.metric("Max drawdown", fmt_pct(stats.get("mdd")))
        e.metric("Closed trades", str(stats.get("n", 0)))
        f1, f2 = st.columns(2)
        f1.metric("Buy & hold return", fmt_pct(base.get("ret")))
        f2.metric("Profit factor", fmt_number(stats.get("pf"), 2))
        curve = pd.DataFrame({
            "Date": pd.to_datetime(result.get("dates", [])),
            "Strategy": result.get("eq", []),
            "Buy & Hold": result.get("bh", []),
        })
        if not curve.empty:
            st.plotly_chart(px.line(curve, x="Date", y=["Strategy", "Buy & Hold"], title="Equity curve"), use_container_width=True)
        trades = pd.DataFrame(result.get("trades", []))
        if not trades.empty:
            st.markdown("**Recent closed trades**")
            st.dataframe(trades, use_container_width=True, hide_index=True)
        monthly = result.get("month", {})
        if monthly:
            month_df = pd.DataFrame([{"Month": k, "Return (%)": v} for k, v in monthly.items()])
            st.plotly_chart(px.bar(month_df, x="Month", y="Return (%)", title="Monthly strategy returns"), use_container_width=True)

# --- IDX universe ---
with tabs[2]:
    st.subheader("IDX universe strategy scan")
    st.caption("Perbandingan strategi terhadap buy-and-hold pada data yang dimuat oleh engine.")
    scan_lq45 = st.checkbox("LQ45 only", value=True)
    if st.button("Run IDX universe scan"):
        q = make_engine_query(asset, strategy, int(fast), int(slow), float(stop), float(capital), float(fee), float(volume_multiple), int(trend_filter))
        q["lq"] = ["1" if scan_lq45 else "0"]
        engine.CTX.tf = int(trend_filter)
        with st.spinner("Memproses seluruh saham yang memenuhi syarat..."):
            st.session_state["qt_universe_result"] = engine.universe(q)
    scan = st.session_state.get("qt_universe_result")
    if scan:
        if scan.get("error"):
            st.error(scan["error"])
        else:
            if scan.get("src", "").lower() == "simulasi":
                st.warning("Hasil scan menggunakan data simulasi, bukan harga historis aktual.")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Symbols scanned", scan.get("n", 0))
            c2.metric("Profitable symbols", fmt_pct(scan.get("prof")))
            c3.metric("Beat buy & hold", fmt_pct(scan.get("beat")))
            c4.metric("Portfolio Sharpe", fmt_number((scan.get("ps") or {}).get("sharpe"), 2))
            rows = pd.DataFrame(scan.get("rows", []))
            if not rows.empty:
                st.dataframe(rows.sort_values("ret", ascending=False), use_container_width=True, hide_index=True)
                st.plotly_chart(px.bar(rows.sort_values("ret", ascending=False), x="s", y=["ret", "bh"], barmode="group", title="Strategy vs buy & hold return"), use_container_width=True)

# --- Order flow ---
with tabs[3]:
    st.subheader("Order flow & broker intelligence")
    st.caption("Order book dan running trades berasal dari Zapi/Pluang jika API key tersedia. Pengambilan data memakai kuota provider.")
    zapi_key_ready = bool(os.environ.get("ZAPI_KEY") or os.path.exists(APP_DIR / "zapi_key.txt"))
    if not zapi_key_ready:
        st.info("Zapi belum dikonfigurasi. Jika ingin mengaktifkan fitur ini, tambahkan ZAPI_KEY pada Streamlit Cloud → App settings → Secrets. Jangan masukkan API key ke source code atau chat.")
    symbol = st.selectbox("Order flow symbol", options=IDX_SYMBOLS, index=IDX_SYMBOLS.index("BBCA") if "BBCA" in IDX_SYMBOLS else 0, key="qt_orderflow_symbol")
    use_zapi = st.checkbox("Use Zapi live source (uses API quota)", value=True, disabled=not zapi_key_ready)
    if st.button("Load order flow", disabled=not zapi_key_ready):
        with st.spinner("Mengambil order book dan running trades..."):
            flow = engine.orderflow_api({"sym": [symbol], "src": ["zapi" if use_zapi else "auto"]})
        st.session_state["qt_orderflow_result"] = flow
    flow = st.session_state.get("qt_orderflow_result")
    if flow:
        if flow.get("error"):
            st.error(flow["error"])
        else:
            st.caption(f"Source: {flow.get('source', 'provider/file')} · {flow.get('updated_at', flow.get('timestamp', ''))}")
            for key in ("summary", "imbalance", "signal"):
                if key in flow:
                    st.write(f"**{key.title()}:**", flow[key])
            for key in ("book", "orderbook", "trades", "running_trades", "brokers"):
                if isinstance(flow.get(key), list) and flow[key]:
                    st.markdown(f"**{key.replace('_', ' ').title()}**")
                    st.dataframe(pd.DataFrame(flow[key]), use_container_width=True, hide_index=True)

# --- System ---
with tabs[4]:
    st.subheader("Engine health & data provenance")
    s1, s2, s3 = st.columns(3)
    s1.metric("Historical engine source", engine.SRC)
    s2.metric("Historical bars loaded", len(engine.DATES))
    s3.metric("IDX instruments", len(engine.GROUPS.get("IDX", [])))
    st.write(f"Historical date range: **{engine.DATES[0]} → {engine.DATES[-1]}**")
    st.write("Yahoo monitor: independent intraday quote requests; it never replaces historical backtest data.")
    st.write("Runtime: Streamlit Community Cloud. Local files and in-memory caches may reset when the app sleeps or restarts.")
    st.markdown("**Security:** credentials must be stored in Streamlit Secrets. Do not commit API keys, access tokens, or private market data.")
    st.markdown("**Market-data limitations:** Yahoo Finance may delay or omit IDX intraday bars. Status, candle timestamp, and data age are shown explicitly.")
    st.markdown("**Research limitations:** simulated prices are not market observations; historical backtests do not guarantee future results.")

st.divider()
st.caption(f"Ulilabsyor · Quant Terminal · WIB {datetime.now(WIB).strftime('%Y-%m-%d %H:%M:%S')} · Decision-support tool, not investment advice.")
