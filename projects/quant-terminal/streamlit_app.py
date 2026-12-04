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

try:
    secret_key = st.secrets.get("ZAPI_KEY", "")
    if secret_key:
        os.environ["ZAPI_KEY"] = str(secret_key)
except Exception:
    pass

st.set_page_config(page_title="Quant Terminal | Ulilabsyor", page_icon="📈", layout="wide")
market_status = engine.market_data_status()
market_ready = engine.SRC == "CSV"
if market_ready:
    latest_date = engine.DATES[-1].isoformat() if engine.DATES else "—"
    st.success(f"Shared market dataset aktif · {len(engine.PRICES)} simbol · {len(engine.DATES)} bar bersama · {latest_date}. Semua backtest, screener, comparison, walk-forward, portfolio, Monte Carlo, dan stress membaca dataset harga yang sama.")
    st.caption(f"Yahoo Finance provenance: {market_status['yahoo_symbol_count']}/{market_status['loaded_symbol_count']} simbol termuat · update manifest: {market_status['yahoo_manifest_updated_at'] or 'belum tercatat'} · source label: {engine.SRC}")
    if market_status["yahoo_symbol_count"] < market_status["loaded_symbol_count"]:
        st.warning("Sebagian file CSV belum memiliki catatan provenance Yahoo Finance. Jalankan pembaruan Yahoo untuk seluruh universe sebelum menganggap semua simbol berasal dari Yahoo.")
else:
    st.error("DATA PASAR BELUM AKTIF: engine masih memakai data SIMULASI. Seluruh engine analitik dikunci sampai CSV historis Yahoo/Zapi valid berhasil dimuat. Buka tab Yahoo History, unduh data, lalu pastikan Engine source berubah menjadi CSV.")
    for key in ("qt_main_result","qt_compare","qt_universe","qt_wf","qt_port","qt_pwf","qt_mwf","qt_mc","qt_stress","qt_screen"):
        st.session_state.pop(key, None)
st.markdown("""
<style>
.stApp{background:radial-gradient(ellipse at top left,#17213c 0%,#0a1020 42%,#070b14 100%)}
[data-testid="stMetric"]{background:rgba(20,31,55,.72);border:1px solid #263858;padding:13px;border-radius:10px}
[data-testid="stMetricLabel"]{color:#9fb2d3}
section[data-testid="stSidebar"]{background:#0b1425}
div[data-testid="stDataFrame"]{border:1px solid #263858;border-radius:8px}
.qt-muted{color:#9fb2d3}
</style>
""", unsafe_allow_html=True)

WIB = ZoneInfo("Asia/Jakarta")
DEFAULT_WATCH = ["BBCA","BBRI","BMRI","TLKM","ASII","ANTM","ADRO","AMMN","BREN","GOTO"]
IDX_SYMBOLS = [x for x in engine.GROUPS.get("IDX", []) if x != "IHSG"]
ASSETS = list(engine.PRICES.keys())
STRATEGIES = ["sma","brk","rsi","bb","macd","obv"]
STRAT_LABELS = {
    "sma":"SMA crossover", "brk":"Breakout + volume", "rsi":"RSI mean-reversion",
    "bb":"Bollinger mean-reversion", "macd":"MACD crossover", "obv":"OBV + trend"
}
DEFAULTS = {"sma":(20,60),"brk":(20,10),"rsi":(14,30),"bb":(20,2),"macd":(12,26),"obv":(20,50)}

def num(x, d=2):
    try:
        if x is None or pd.isna(x): return "—"
        return f"{float(x):,.{d}f}"
    except (TypeError, ValueError): return "—"

def pct(x):
    try:
        if x is None or pd.isna(x): return "—"
        return f"{float(x)*100:+.2f}%"
    except (TypeError, ValueError): return "—"

def qmake(asset, strat, fast, slow, stop, capital, fee, vm, mode, rules, trend):
    return {k:[str(v)] for k,v in {
        "asset":asset,"strat":strat,"fast":fast,"slow":slow,"stop":stop,"cap":capital,
        "fee":fee,"vm":vm,"mode":mode,"rules":int(rules),"tf":trend,"lq":1
    }.items()}

def show_error(result):
    if isinstance(result,dict) and result.get("error"):
        st.error(result["error"])
        return True
    return False

def metric_row(items):
    cols=st.columns(len(items))
    for c,(label,value) in zip(cols,items):
        c.metric(label,value)

def equity_chart(dates, series, title):
    if not dates: return
    frame=pd.DataFrame({"Date":pd.to_datetime(dates),**series})
    st.plotly_chart(px.line(frame,x="Date",y=list(series),title=title),use_container_width=True)

def show_table(rows, title=None):
    """Render tabular engine output defensively without dropping valid numeric values."""
    if rows is None:
        if title: st.markdown(f"**{title}**")
        st.info("Belum ada baris data yang dapat ditampilkan.")
        return
    try:
        frame = rows.copy() if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows))
    except (TypeError, ValueError):
        frame = pd.DataFrame()
    if frame.empty:
        if title: st.markdown(f"**{title}**")
        st.info("Engine belum menghasilkan baris untuk tabel ini. Periksa parameter, periode, dan pesan diagnostik.")
        return
    if title: st.markdown(f"**{title}**")
    # Streamlit tables do not display nested arrays/objects consistently. Preserve them as readable text.
    for col in frame.columns:
        if frame[col].map(lambda value: isinstance(value, (list, tuple, dict, set))).any():
            frame[col] = frame[col].map(
                lambda value: " | ".join(map(str, value)) if isinstance(value, (list, tuple, set))
                else (str(value) if isinstance(value, dict) else value)
            )
    # Convert cells to display-safe scalars. Streamlit's interactive grid can render
    # mixed object/None columns as visually empty; explicit text keeps every value visible.
    for col in frame.columns:
        frame[col] = frame[col].map(
            lambda value: "—" if value is None or
            (not isinstance(value, (list, tuple, dict)) and pd.isna(value)) else
            (f"{value:,.4f}" if isinstance(value, (int, float)) and not isinstance(value, bool) else value)
        )
    st.dataframe(frame.astype(str), use_container_width=True, hide_index=True,
                 height=min(560, 46 + 36 * len(frame)))

def qbase():
    engine.CTX.tf=int(trend_filter)
    return qmake(asset,strategy,int(fast),int(slow),float(stop),float(capital),float(fee),float(vm),mode,rules,int(trend_filter))

st.title("📈 QUANT TERMINAL")
st.caption("Quantitative research · IDX & global markets · systematic backtesting · portfolio risk intelligence")
st.caption(f"Engine data source: **{engine.SRC}** · {len(engine.DATES):,} historical bars · {engine.DATES[0]} – {engine.DATES[-1]}")

with st.sidebar:
    st.header("Research setup")
    asset=st.selectbox("Instrument",ASSETS,index=ASSETS.index("BBCA") if "BBCA" in ASSETS else 0)
    strategy=st.selectbox("Strategy",STRATEGIES,format_func=lambda x:STRAT_LABELS[x])
    f0,s0=DEFAULTS[strategy]
    fast=st.number_input("Fast / period",2,250,f0,key=f"fast_{strategy}")
    slow=st.number_input("Slow / threshold",1,500,s0,key=f"slow_{strategy}")
    stop=st.number_input("Stop loss (%)",0.0,50.0,3.0,0.5)
    capital=st.number_input("Initial capital",1000.0,1_000_000_000_000.0,100_000_000.0,10_000_000.0)
    fee=st.number_input("Transaction fee (% per side)",0.0,5.0,0.05,0.01)
    vm=st.number_input("Volume multiplier",0.1,10.0,1.5,0.1)
    mode=st.selectbox("Position mode",["ls","lo"],format_func=lambda x:"Long / Short" if x=="ls" else "Long only")
    rules=st.checkbox("IDX board lot & tick rules",value=True)
    trend_filter=st.number_input("Trend filter SMA (0 = off)",0,500,0,10)
    run_main=st.button("▶ Run backtest",type="primary",use_container_width=True,disabled=not market_ready)
    st.divider()
    st.caption("Parameter yang sama dipakai sebagai basis analisis lanjutan. IDX otomatis long-only dan board-lot saat aturan IDX aktif.")

# Main engine calculation. This is the original server.py payload function.
if run_main:
    engine.CTX.tf=int(trend_filter)
    with st.spinner("Running original quantitative engine…"):
        st.session_state["qt_main_result"]=engine.payload(qbase())
        st.session_state["qt_main_params"]={"asset":asset,"strategy":strategy,"fast":int(fast),"slow":int(slow)}

main_result=st.session_state.get("qt_main_result")
if main_result:
    st.subheader("Backtest dashboard")
    if not show_error(main_result):
        if str(main_result.get("src","")).lower()=="simulasi":
            st.warning("MODE SIMULASI: engine tidak menemukan CSV historis yang valid. Angka ini menguji metodologi, bukan performa pasar aktual.")
        else:
            st.success(f"Historical data source: {main_result.get('src')}")
        st.caption(f"Instrument: {main_result.get('asset')} · Currency: {main_result.get('ccy')} · IDX rules: {main_result.get('rules')}")
        z=main_result.get("stats",{}); b=main_result.get("base",{})
        metric_row([("Strategy return",pct(z.get("ret"))),("CAGR",pct(z.get("cagr"))),("Sharpe",num(z.get("sharpe"))),("Sortino",num(z.get("sortino"))),("Max drawdown",pct(z.get("mdd"))),("Trades",str(z.get("n",0)))])
        metric_row([("Buy & hold",pct(b.get("ret"))),("Profit factor",num(z.get("pf"))),("Win rate",pct(z.get("win"))),("Exposure",pct(z.get("expo"))),("Daily loss-limit hits",str(z.get("dl",0)))])
        equity_chart(main_result.get("dates",[]),{"Strategy":main_result.get("eq",[]),"Buy & Hold":main_result.get("bh",[])},"Equity curve")
        left,right=st.columns(2)
        with left:
            monthly=main_result.get("month",{})
            if monthly:
                mdf=pd.DataFrame([{"Month":k,"Return (%)":v} for k,v in monthly.items()])
                st.plotly_chart(px.bar(mdf,x="Month",y="Return (%)",title="Monthly return (%)"),use_container_width=True)
        with right:
            rets=main_result.get("rets",[])
            if rets: st.plotly_chart(px.histogram(x=rets,nbins=35,title="Daily P&L distribution (%)"),use_container_width=True)
        show_table(main_result.get("trades",[]),"Latest trades")
        if str(main_result.get("src","")).lower() != "simulasi":
            show_table(main_result.get("monitor",[]),"Selected-group market monitor & signal")
            show_table(main_result.get("screen",[]),"Fundamental technical screener")
        else:
            st.warning("Market monitor dan screener disembunyikan karena engine masih memakai harga simulasi/hardcoded. Ambil data Yahoo Finance terlebih dahulu agar angka contoh tidak terbaca sebagai harga IDX.")
        with st.expander("Parameter optimisation grid & correlation matrix", expanded=True):
            st.markdown("**Optimisation grid — Sharpe ratio**")
            fs,ss,grid=main_result.get("fs",[]),main_result.get("ss",[]),main_result.get("grid",[])
            if grid and fs and ss and len(grid)==len(fs) and all(isinstance(row,(list,tuple)) and len(row)==len(ss) for row in grid):
                gdf=pd.DataFrame(grid,index=fs,columns=ss)
                gdf.index.name="Fast / parameter"
                gdf.columns.name="Slow / parameter"
                st.plotly_chart(px.imshow(gdf,aspect="auto",labels={"x":"Slow","y":"Fast","color":"Sharpe"},title="Optimisation grid — Sharpe"),use_container_width=True)
                display_grid=gdf.copy()
                display_grid.insert(0,"Fast / parameter",display_grid.index)
                st.dataframe(display_grid.reset_index(drop=True).round(4).fillna("—").astype(str),use_container_width=True,hide_index=True)
                st.caption(f"Grid {len(fs)} × {len(ss)} · {int(gdf.notna().to_numpy().sum())} nilai Sharpe tersedia.")
            else:
                st.warning("Grid optimisasi belum tersedia atau dimensinya tidak cocok. Jalankan ulang backtest dan periksa histori instrumen.")
            st.divider()
            st.markdown("**Return correlation**")
            syms=main_result.get("syms",[]); corr=main_result.get("corr",[])
            if corr and syms and len(corr)==len(syms) and all(isinstance(row,(list,tuple)) and len(row)==len(syms) for row in corr):
                corr_df=pd.DataFrame(corr,index=syms,columns=syms)
                st.plotly_chart(px.imshow(corr_df,zmin=-1,zmax=1,color_continuous_scale="RdBu",title="Return correlation"),use_container_width=True)
                corr_display=corr_df.copy()
                corr_display.insert(0,"Symbol",corr_display.index)
                st.dataframe(corr_display.reset_index(drop=True).round(4).fillna("—").astype(str),use_container_width=True,hide_index=True)
                st.caption(f"Matriks korelasi {len(syms)} × {len(syms)} · {int(corr_df.notna().to_numpy().sum())} pasangan tersedia.")
            else:
                st.warning("Matriks korelasi belum tersedia. Periksa jumlah simbol yang termuat dan kesamaan tanggal historis.")
else:
    st.info("Atur instrumen dan parameter pada sidebar, lalu klik **Run backtest**. Hasil utama akan muncul di sini.")

tabs=st.tabs(["Market & Screener","Strategy Comparison","Universe Backtest","Walk-forward","Portfolio","Portfolio WF","Multi-stock WF","Monte Carlo","Stress Test","Order Flow","Zapi Data","System & Data","Yahoo History","IDX + USA Full Universe"])

# 1. Market monitor and screener
with tabs[0]:
    st.subheader("IDX live market monitor")
    st.caption("Intraday Yahoo Finance feed terpisah dari data historis backtest. Timestamp dan status provider wajib diperiksa.")
    watch=st.multiselect("Watchlist",IDX_SYMBOLS,default=[x for x in DEFAULT_WATCH if x in IDX_SYMBOLS],max_selections=20)
    refresh_daily = st.button("⬇ Refresh Yahoo daily close + reload engine", type="primary", disabled=not watch)
    if refresh_daily:
        with st.spinner("Mengambil candle harian Yahoo Finance (2 tahun) dan memuat ulang engine…"):
            daily_result = engine.yahoo_history_sync({"codes":[",".join(watch)],"period":["2y"]})
            st.session_state["qt_yahoo_daily"] = daily_result
            if daily_result.get("ok") and daily_result.get("engine_source_after_reload") == "CSV":
                st.session_state["qt_main_result"] = engine.payload(qbase())
        if daily_result.get("ok"):
            st.rerun()
    daily_state = st.session_state.get("qt_yahoo_daily")
    if daily_state:
        if not daily_state.get("ok"):
            st.error(daily_state.get("error", "Yahoo Finance tidak mengembalikan data harian."))
        else:
            st.caption("Harga penutupan harian terakhir dari Yahoo Finance — perhatikan tanggal candle, bukan waktu halaman dibuka.")
            show_table(daily_state.get("rows", []), "Yahoo daily close · tanggal dan perubahan terhadap candle sebelumnya")
            metric_row([("Engine source", str(daily_state.get("engine_source_after_reload")),), ("Bars loaded", str(daily_state.get("engine_bars_after_reload")))])
            if daily_state.get("engine_source_after_reload") != "CSV":
                st.warning("Yahoo berhasil diunduh, tetapi engine belum dapat membentuk irisan minimal 300 hari perdagangan. Gunakan periode lebih panjang atau kurangi simbol yang dipilih.")
            if daily_state.get("errors"):
                show_table(daily_state["errors"], "Yahoo download errors")
    if st.button("Refresh Yahoo intraday quotes"):
        if watch:
            with st.spinner("Fetching Yahoo Finance candles…"):
                with engine._YAHOO_CACHE_LOCK: engine._YAHOO_CACHE.clear()
                st.session_state["qt_yahoo"]=engine.yahoo_market({"codes":[",".join(watch)]})
    snap=st.session_state.get("qt_yahoo")
    if snap:
        if snap.get("rows"):
            rows=snap["rows"]
            metric_row([("Returned quotes",f"{len(rows)} / {len(watch)}"),("Provider","Yahoo Finance"),("Fetched WIB",datetime.now(WIB).strftime("%H:%M:%S"))])
            show_table(rows,"Intraday quotes")
            st.info(snap.get("delay_notice","Provider delay may vary."))
        else: st.error(snap.get("error","No usable intraday quote."))
        if snap.get("errors"): show_table(snap["errors"],"Provider errors")
    st.divider()
    st.subheader("Engine screener")
    group_labels={"Saham Indonesia (IDX)":"IDX","Global / Crypto":"Global"}
    available_groups=[label for label,key in group_labels.items() if key in engine.GROUPS]
    default_group=available_groups.index("Saham Indonesia (IDX)") if "Saham Indonesia (IDX)" in available_groups else 0
    selected_group=st.selectbox("Market group",available_groups,index=default_group,key="screen_group_v2")
    grp=group_labels[selected_group]
    screen_symbols=list(engine.GROUPS.get(grp, []))
    st.caption(f"Engine data source: {engine.SRC} · last common trading date: {engine.DATES[-1].isoformat() if engine.DATES else 'N/A'} · available symbols: {len(screen_symbols)}")
    if st.button("⬇ Refresh Yahoo data + run screener", type="primary", disabled=not screen_symbols):
        chunks=[screen_symbols[i:i+30] for i in range(0,len(screen_symbols),30)]
        results=[]
        with st.spinner(f"Mengambil data harian Yahoo 5 tahun untuk {len(screen_symbols)} simbol…"):
            for chunk in chunks:
                results.append(engine.yahoo_history_sync({"codes":[",".join(chunk)],"period":["5y"]}))
            engine.reload_data()
            failures=[e for result in results for e in result.get("errors",[])]
            successes=[row for result in results for row in result.get("rows",[])]
            st.session_state["qt_screen_sync"]={"ok":bool(successes) and engine.SRC=="CSV",
                "requested":len(screen_symbols),"downloaded":len(successes),"errors":failures,
                "source":engine.SRC,"asof":engine.DATES[-1].isoformat() if engine.DATES else None}
            st.session_state["qt_screen"]=engine.screen(grp) if engine.SRC=="CSV" and grp in engine.GROUPS else []
        st.rerun()
    sync_state=st.session_state.get("qt_screen_sync")
    if sync_state:
        if sync_state.get("ok"):
            st.success(f"Yahoo Finance → CSV engine aktif. {sync_state['downloaded']}/{sync_state['requested']} simbol berhasil diunduh; tanggal data bersama: {sync_state['asof']}.")
        else:
            st.error("Data Yahoo belum berhasil menjadi sumber engine CSV. Screener tidak dijalankan agar harga simulasi tidak tampil sebagai harga pasar.")
        if sync_state.get("errors"):
            show_table(sync_state["errors"],"Yahoo download errors")
    elif engine.SRC != "CSV":
        st.warning("Engine masih menggunakan data simulasi. Screener dinonaktifkan sampai data historis Yahoo berhasil dimuat.")
    if engine.SRC == "CSV":
        if st.button("Run screener from loaded Yahoo CSV",disabled=not market_ready):
            st.session_state["qt_screen"]=engine.screen(grp)
        screen_rows=st.session_state.get("qt_screen",[])
        if screen_rows:
            st.caption(f"Menampilkan {len(screen_rows)} saham dengan minimal 210 bar historis pada universe {selected_group}.")
            show_table(screen_rows,"Screener results · Yahoo historical CSV")
        else:
            st.warning(f"Belum ada saham yang lolos syarat data screener pada {selected_group}. Simbol tersedia: {', '.join(screen_symbols) if screen_symbols else 'tidak ada'}.")
            st.caption("Screener memerlukan minimal 210 bar harga harian per saham. Perbarui Yahoo History untuk universe IDX dan periksa simbol yang gagal di tabel error.");
    else:
        st.info("Belum ada hasil screener berbasis data pasar. Jalankan Refresh Yahoo data + run screener.")

# 2. Compare six strategies (with optional trend filter and walk-forward)
with tabs[1]:
    st.subheader("Compare all six strategies")
    ftf=st.number_input("Trend-filter SMA comparison (0 = no filtered variants)",0,500,200,10,key="cmp_ftf")
    wfm=st.checkbox("Use walk-forward results for comparison (slower)",False,key="cmp_wfm")
    if st.button("Run strategy comparison",disabled=not market_ready):
        q=qbase(); q.update({"ftf":[str(ftf)],"wfm":[str(int(wfm))]})
        with st.spinner("Comparing all available strategies on the same instrument and cost basis…"):
            st.session_state["qt_compare"]=engine.compare(q)
    d=st.session_state.get("qt_compare")
    if d and not show_error(d):
        st.caption(f"{d.get('asset')} · source {d.get('src')} · walk-forward={d.get('wf')}")
        metric_row([("Buy & hold",pct(d.get("bs",{}).get("ret"))),("Strategies",str(len(d.get("rows",[]))))])
        rows=[]
        for r in d.get("rows",[]):
            item={k:v for k,v in r.items() if k not in ("eq",)}
            criteria=item.get("crit")
            if isinstance(criteria, (list, tuple)):
                names=("Return > B&H","Sharpe > 0.5","Profit factor > 1.3","Trades >= 30")
                item["criteria_detail"]=" | ".join(
                    f"{name}: {'PASS' if bool(flag) else 'FAIL'}"
                    for name,flag in zip(names,criteria)
                )
                item.pop("crit",None)
            rows.append(item)
        if rows:
            show_table(rows,"Strategy ranking & pass criteria")
        else:
            st.warning("Engine tidak mengembalikan baris strategi. Tidak ada angka yang disembunyikan; jalankan ulang setelah memastikan histori instrumen mencukupi.")
        curves={"Buy & Hold":d.get("bh",[])}
        for r in sorted(d.get("rows",[]),key=lambda x:x.get("score",0),reverse=True)[:5]:
            curves[r["name"]+(f" SMA{r.get('tf')}" if r.get("tf") else "")]=r.get("eq",[])
        equity_chart(d.get("dates",[]),curves,"Strategy comparison — indexed to 100")

# 3. Universe
with tabs[2]:
    st.subheader("Cross-sectional universe backtest")
    only_lq=st.checkbox("LQ45 only",True,key="univ_lq")
    if st.button("Run universe backtest",disabled=not market_ready):
        q=qbase(); q["lq"]=[str(int(only_lq))]
        with st.spinner("Backtesting eligible symbols…"): st.session_state["qt_universe"]=engine.universe(q)
    d=st.session_state.get("qt_universe")
    if d and not show_error(d):
        metric_row([("Symbols",str(d.get("n"))),("Profitable",pct(d.get("prof"))),("Beat buy & hold",pct(d.get("beat"))),("Median Sharpe",num(d.get("med"))),("Total trades",str(d.get("trades")))])
        show_table(sorted(d.get("rows",[]),key=lambda x:x.get("ret",-999),reverse=True),"Per-symbol performance")
        equity_chart(engine.DATES and [x.isoformat() for x in engine.DATES] or [],{"Equal-weight strategy":d.get("port",[]),"Equal-weight buy & hold":d.get("bport",[])}, "Universe portfolio equity")

# 4. Single-asset walk-forward
with tabs[3]:
    st.subheader("Walk-forward optimisation — single instrument")
    c1,c2,c3=st.columns(3)
    train=c1.number_input("Training bars",60,1500,252,10,key="wf_train")
    test=c2.number_input("Test bars",10,500,63,5,key="wf_test")
    anchored=c3.checkbox("Anchored training",False,key="wf_anchor")
    opt_stop=st.checkbox("Optimise stop-loss too",False,key="wf_stop")
    if st.button("Run walk-forward",disabled=not market_ready):
        q=qbase(); q.update({"train":[str(train)],"test":[str(test)],"anch":[str(int(anchored))],"ostop":[str(int(opt_stop))]})
        with st.spinner("Optimising on training windows and evaluating unseen test windows…"):
            st.session_state["qt_wf"]=engine.walkforward(q)
    d=st.session_state.get("qt_wf")
    if d and not show_error(d):
        so=d.get("so",{})
        metric_row([("OOS return",pct(so.get("ret"))),("OOS Sharpe",num(so.get("sharpe"))),("OOS max DD",pct(so.get("mdd"))),("Mean IS Sharpe",num(d.get("mean_is"))),("WF efficiency",num(d.get("eff"))),("Positive folds",pct(d.get("pos")))])
        equity_chart(d.get("dates",[]),{"Walk-forward OOS":d.get("eq",[]),"Buy & Hold":d.get("bh",[])},"Out-of-sample equity")
        show_table(d.get("folds",[]),"Fold-by-fold parameter selection")

# 5. Portfolio
with tabs[4]:
    st.subheader("Single-account portfolio engine")
    p1,p2,p3=st.columns(3)
    max_positions=p1.number_input("Maximum positions",1,50,10,key="port_k")
    max_sector=p2.number_input("Maximum per sector (0 = unlimited)",0,20,0,key="port_sector")
    rank=p3.selectbox("Ranking priority",["liq","mom","rsi"],format_func=lambda x:{"liq":"Liquidity","mom":"3-month momentum","rsi":"Lowest RSI"}[x],key="port_rank")
    port_lq=st.checkbox("IDX: LQ45 only",True,key="port_lq")
    if st.button("Run portfolio engine",disabled=not market_ready):
        q=qbase(); q.update({"k":[str(max_positions)],"smax":[str(max_sector)],"rank":[rank],"lq":[str(int(port_lq))]})
        with st.spinner("Running capital-constrained portfolio simulation…"): st.session_state["qt_port"]=engine.portfolio(q)
    d=st.session_state.get("qt_port")
    if d and not show_error(d):
        z=d.get("st",{})
        metric_row([("Return",pct(z.get("ret"))),("CAGR",pct(z.get("cagr"))),("Sharpe",num(z.get("sharpe"))),("Max DD",pct(z.get("mdd"))),("Avg positions",num(z.get("avgpos"))),("Utilisation",pct(z.get("util")))])
        equity_chart(d.get("dates",[]),{"Portfolio":d.get("eq",[]),"Buy & Hold":d.get("bh",[]),**({"IHSG":d["bench"]} if d.get("bench") else {})},"Portfolio equity")
        show_table(d.get("sens",[]),"Sensitivity by maximum number of positions")
        show_table(d.get("top",[]),"Top contributors")
        show_table(d.get("bot",[]),"Bottom contributors")
        show_table(d.get("sectors",[]),"Sector exposure and P&L")

# 6. Portfolio walk-forward
with tabs[5]:
    st.subheader("Walk-forward portfolio — optimises strategy parameters and position count")
    p1,p2=st.columns(2)
    pw_train=p1.number_input("Training bars",60,1500,252,10,key="pw_train")
    pw_test=p2.number_input("Test bars",10,500,63,5,key="pw_test")
    pw_anchor=st.checkbox("Anchored training",False,key="pw_anchor")
    pw_stop=st.checkbox("Optimise stop loss",False,key="pw_stop")
    pw_lq=st.checkbox("IDX: LQ45 only",True,key="pw_lq")
    if st.button("Run portfolio walk-forward",disabled=not market_ready):
        q=qbase(); q.update({"train":[str(pw_train)],"test":[str(pw_test)],"anch":[str(int(pw_anchor))],"ostop":[str(int(pw_stop))],"lq":[str(int(pw_lq))],"rank":[rank]})
        with st.spinner("Optimising portfolio parameters and K across folds…"): st.session_state["qt_pwf"]=engine.pwf(q)
    d=st.session_state.get("qt_pwf")
    if d and not show_error(d):
        so=d.get("so",{})
        metric_row([("OOS return",pct(so.get("ret"))),("OOS Sharpe",num(so.get("sharpe"))),("OOS max DD",pct(so.get("mdd"))),("WF efficiency",num(d.get("eff"))),("Positive folds",pct(d.get("pos"))),("Symbols",str(d.get("nsym")))])
        equity_chart(d.get("dates",[]),{"Portfolio OOS":d.get("eq",[]),"Equal-weight buy & hold":d.get("bh",[])},"Portfolio walk-forward OOS")
        show_table(d.get("folds",[]),"Fold selections including K positions")

# 7. Multi-stock walk-forward
with tabs[6]:
    st.subheader("Multi-stock walk-forward stability")
    mwf_lq=st.checkbox("IDX: LQ45 only",True,key="mwf_lq")
    mwf_train=st.number_input("Training bars",60,1500,252,10,key="mwf_train")
    mwf_test=st.number_input("Test bars",10,500,63,5,key="mwf_test")
    mwf_anchor=st.checkbox("Anchored training",False,key="mwf_anchor")
    mwf_stop=st.checkbox("Optimise stop-loss",False,key="mwf_stop")
    if st.button("Run multi-stock walk-forward",disabled=not market_ready):
        q=qbase(); q.update({"lq":[str(int(mwf_lq))],"train":[str(mwf_train)],"test":[str(mwf_test)],"anch":[str(int(mwf_anchor))],"ostop":[str(int(mwf_stop))]})
        with st.spinner("Running walk-forward on each eligible instrument. This may take several minutes…"):
            st.session_state["qt_mwf"]=engine.mwf(q)
    d=st.session_state.get("qt_mwf")
    if d and not show_error(d):
        metric_row([("Symbols",str(d.get("n"))),("Total folds",str(d.get("nf"))),("Median OOS Sharpe",num(d.get("medOOS"))),("Positive OOS",pct(d.get("pos"))),("Beat buy & hold",pct(d.get("beat"))),("Parameter modal share",pct(d.get("modal")))])
        show_table(d.get("top",[]),"Most frequently selected parameter combinations")
        show_table(d.get("stops",[]),"Stop-loss selection frequency")
        show_table(d.get("rows",[]),"Per-symbol OOS stability")

# 8. Monte Carlo robustness
with tabs[7]:
    st.subheader("Monte Carlo robustness")
    mc_target=st.selectbox("Simulation target",["asset","port"],format_func=lambda x:"Selected instrument" if x=="asset" else "Portfolio")
    mc_n=st.number_input("Monte Carlo iterations",200,10000,2000,200)
    mc_k=st.number_input("Portfolio max positions",1,50,10,key="mc_k")
    mc_lq=st.checkbox("Portfolio: LQ45 only",True,key="mc_lq")
    mc_rank=st.selectbox("Portfolio ranking",["liq","mom","rsi"],key="mc_rank")
    if st.button("Run Monte Carlo robustness",disabled=not market_ready):
        q=qbase(); q.update({"target":[mc_target],"n":[str(mc_n)],"k":[str(mc_k)],"lq":[str(int(mc_lq))],"rank":[mc_rank]})
        with st.spinner("Running trade-order shuffle, bootstrap, trade deletion and parameter perturbation…"):
            st.session_state["qt_mc"]=engine.montecarlo(q)
    d=st.session_state.get("qt_mc")
    if d and not show_error(d):
        z=d.get("base",{})
        metric_row([("Base return",pct(z.get("eqret"))),("Base max DD",pct(z.get("mdd"))),("Trades",str(z.get("n"))),("Simulations",str(d.get("N"))),("Base Sharpe",num(z.get("sharpe")))])
        for key,label in [("dd","Max drawdown distribution"),("boot","Bootstrap return distribution"),("drop","Return after removing 20% trades"),("psh","Perturbed Sharpe"),("pret","Perturbed return")]:
            vals=d.get(key,[])
            if vals:
                st.plotly_chart(px.histogram(x=vals,nbins=35,title=label),use_container_width=True)
        st.caption(f"Buy & hold return benchmark: {pct(d.get('bh'))}. Monte Carlo is a robustness diagnostic, not a forecast.")

# 9. Stress test
with tabs[8]:
    st.subheader("Historical crisis windows & synthetic shocks")
    stress_target=st.selectbox("Stress target",["asset","port"],format_func=lambda x:"Selected instrument" if x=="asset" else "Portfolio")
    stress_k=st.number_input("Portfolio max positions",1,50,10,key="stress_k")
    stress_lq=st.checkbox("Portfolio: LQ45 only",True,key="stress_lq")
    stress_rank=st.selectbox("Portfolio ranking",["liq","mom","rsi"],key="stress_rank")
    custom_start=st.text_input("Custom stress start (YYYY-MM-DD)", "")
    custom_end=st.text_input("Custom stress end (YYYY-MM-DD)", "")
    if st.button("Run stress test",disabled=not market_ready):
        q=qbase(); q.update({"target":[stress_target],"k":[str(stress_k)],"lq":[str(int(stress_lq))],"rank":[stress_rank],"sf":[custom_start],"st":[custom_end]})
        with st.spinner("Replaying historical stress windows and applying synthetic shocks…"): st.session_state["qt_stress"]=engine.stress(q)
    d=st.session_state.get("qt_stress")
    if d and not show_error(d):
        z=d.get("base",{})
        metric_row([("Base return",pct(z.get("ret"))),("Base max DD",pct(z.get("mdd"))),("Worst daily return",pct(z.get("worst"))),("Trades",str(z.get("n"))),("Shock anchor",str(d.get("t0")))])
        show_table(d.get("hist",[]),"Historical stress windows")
        show_table([{k:v for k,v in x.items() if k!="eq"} for x in d.get("shocks",[])],"Synthetic shock scenarios")
        if d.get("shocks"):
            shock_curves={"Base":d.get("eq",[])}
            for x in d["shocks"]: shock_curves[x["name"]]=x.get("eq",[])
            equity_chart(d.get("dates",[]),shock_curves,"Synthetic shock equity paths (index 100)")

# 10. Order flow
with tabs[9]:
    st.subheader("Order flow intelligence — order book, tape, CVD and broker summary")
    sym=st.selectbox("IDX stock",IDX_SYMBOLS,index=IDX_SYMBOLS.index("BBCA") if "BBCA" in IDX_SYMBOLS else 0,key="flow_sym")
    fbig=st.number_input("Large-lot threshold",1,100000,300)
    fsmall=st.number_input("Small-lot threshold",0,10000,20)
    fwindow=st.number_input("Rolling window (seconds)",15,3600,300,15)
    flevels=st.number_input("Order book levels",1,20,10)
    fsource=st.selectbox("Source",["auto","zapi"],format_func=lambda x:"Local file / simulation" if x=="auto" else "Zapi (uses API quota)")
    broker=st.checkbox("Include broker summary (additional provider request)",False)
    if st.button("Fetch order flow"):
        q={"sym":[sym],"big":[str(fbig)],"small":[str(fsmall)],"win":[str(fwindow)],"levels":[str(flevels)],"src":[fsource],"brk":[str(int(broker))]}
        with st.spinner("Reading order book and running trades…"): st.session_state["qt_flow"]=engine.orderflow_api(q)
    d=st.session_state.get("qt_flow")
    if d:
        if show_error(d): pass
        elif str(d.get("src", "")).upper() == "SIMULASI":
            st.error("Order flow ini berasal dari generator simulasi, bukan Yahoo Finance atau transaksi bursa. Hasil sintetis disembunyikan. Gunakan Zapi atau file feed orderbook/tape yang benar-benar Anda miliki.")
        else:
            st.caption(f"Source: {d.get('src', d.get('source','unknown'))} · Updated: {d.get('updated_at',d.get('timestamp',''))}")
            for k in ["summary","imbalance","signal","warning","market_state"]: 
                if k in d: st.write(f"**{k.title()}:**",d[k])
            for k in ["book","orderbook","trades","running_trades","brokers","tape"]:
                if isinstance(d.get(k),list): show_table(d[k],k.replace("_"," ").title())
            if not any(isinstance(d.get(k),list) and d[k] for k in ["book","orderbook","trades","running_trades","brokers","tape"]):
                st.json(d)

# 11. Zapi data management
with tabs[10]:
    st.subheader("Zapi connection, usage and historical data management")
    try: status=engine.zapi_status()
    except Exception as exc: status={"error":str(exc)}
    if status.get("error"): st.error(status["error"])
    else:
        metric_row([("API key configured","Yes" if status.get("key") else "No"),("Usage this month",f"{status.get('used',0)} / {status.get('budget',0)}"),("History CSV files",str(status.get("n_files",0))),("Latest history date",str(status.get("history_latest_symbol_date") or "—"))])
        st.caption(f"Provider: {status.get('base')} · Data source: {status.get('src')} · Estimated backfill requests: {status.get('cost_backfill')} · Estimated daily updates: {status.get('cost_daily')}")
        if status.get("key"): st.success(f"Zapi key detected ({status.get('hint','masked')}). Secret is not displayed.")
        else: st.warning("Zapi key belum dikonfigurasi. Tambahkan ZAPI_KEY di Streamlit App → Settings → Secrets. Jangan masukkan key ke source code.")
        z1,z2=st.columns(2)
        if z1.button("Test Zapi connection",disabled=not status.get("key")):
            with st.spinner("Testing provider connection…"): st.session_state["qt_zapi_test"]=engine.zapi_test()
        test_result=st.session_state.get("qt_zapi_test")
        if test_result:
            if test_result.get("error"): st.error(test_result["error"])
            else: st.success(f"Connection OK · foreign brokers {test_result.get('foreign')} · local brokers {test_result.get('local')} · usage {test_result.get('used')}/{test_result.get('budget')}")
        extra=st.text_input("Additional tickers (comma separated)",placeholder="GOTO, BUKA")
        if z2.button("Start LQ45 historical backfill",disabled=not status.get("key")):
            st.session_state["qt_zapi_sync"]=engine.zapi_sync_start({"mode":"backfill","extra":extra})
        if st.button("Update missing daily bars",disabled=not status.get("key")):
            st.session_state["qt_zapi_sync"]=engine.zapi_sync_start({"mode":"daily","extra":extra})
        if st.session_state.get("qt_zapi_sync"):
            sync=st.session_state["qt_zapi_sync"]
            if sync.get("error"): st.error(sync["error"])
            else: st.success("Sync job started. Refresh this panel to inspect status; completed files are loaded by the engine.")
        codes=st.multiselect("Choose symbols for snapshot",IDX_SYMBOLS,default=[x for x in DEFAULT_WATCH[:5] if x in IDX_SYMBOLS],key="zapi_snapshot_symbols")
        if st.button("Fetch live Zapi price snapshot",disabled=not status.get("key") or not codes):
            with st.spinner("Fetching provider market summary…"):
                st.session_state["qt_zapi_snapshot"]=engine.zapi_market({"codes":[",".join(codes)]})
        snapz=st.session_state.get("qt_zapi_snapshot")
        if snapz:
            if show_error(snapz): pass
            else: show_table(snapz.get("rows",[]),"Zapi live snapshot")
        with st.expander("Full provider status and sync log"):
            st.json(status)

# 12. System and data provenance
with tabs[11]:
    st.subheader("Engine health & data provenance")
    metric_row([("Historical source",str(engine.SRC)),("Historical bars",str(len(engine.DATES))),("IDX instruments",str(len(engine.GROUPS.get("IDX",[])))),("Global instruments",str(len(engine.GROUPS.get("Global",[]))))])
    st.write(f"Date range: **{engine.DATES[0]} → {engine.DATES[-1]}**")
    st.write(f"Data directory: `{engine.DATA_DIR}`")
    st.write(f"Volume-enabled symbols: **{len(engine.VOL)}**")
    st.write("Yahoo intraday monitor is separate from the historical backtest dataset.")
    st.write("Zapi backfill/daily sync writes historical CSVs into the configured data directory; on Streamlit Community Cloud, local storage is ephemeral and may reset after restart.")
    st.warning("If the source label is 'simulasi', results are synthetic. Do not interpret them as real historical market performance.")
    st.caption("This is a research and decision-support tool, not investment advice.")

st.divider()
st.caption(f"Ulilabsyor · Quant Terminal · WIB {datetime.now(WIB).strftime('%Y-%m-%d %H:%M:%S')} · Streamlit Community Cloud")
# 13. Yahoo Finance historical data acquisition — no paid Zapi API key.
with tabs[12]:
    st.subheader("Yahoo Finance — historical market data")
    st.caption("Unduh OHLCV harian dari Yahoo Finance untuk memperbarui dataset backtest. Tidak memerlukan ZAPI_KEY.")
    yahoo_universe = list(dict.fromkeys(list(engine.IDX.keys()) + list(engine.LQ45) + list(engine.GLOBAL.keys())))
    yahoo_default = [x for x in DEFAULT_WATCH if x in yahoo_universe][:10]
    yahoo_codes = st.multiselect("Pilih saham / aset", yahoo_universe, default=yahoo_default, max_selections=30, key="yahoo_history_symbols")
    yahoo_period = st.selectbox("Rentang historis", ["1y", "2y", "5y", "10y", "max"], index=2, key="yahoo_history_period")
    st.info("Interval yang diunduh: 1 hari (daily). Fitur ini fokus pada riwayat harian untuk backtest.")
    if st.button("⬇ Unduh / perbarui data historis Yahoo", type="primary", disabled=not yahoo_codes):
        with st.spinner("Mengambil data OHLCV dari Yahoo Finance dan memperbarui dataset engine…"):
            st.session_state["qt_yahoo_history_result"] = engine.yahoo_history_sync({"codes": [",".join(yahoo_codes)], "period": [yahoo_period]})
        if st.session_state["qt_yahoo_history_result"].get("ok"):
            st.rerun()
    history_result = st.session_state.get("qt_yahoo_history_result")
    if history_result:
        if not history_result.get("ok"):
            st.error(history_result.get("error", "Yahoo Finance tidak mengembalikan data."))
        else:
            metric_row([("Symbols downloaded", str(len(history_result.get("rows", [])))), ("Historical source after reload", str(history_result.get("engine_source_after_reload"))), ("Engine bars", str(history_result.get("engine_bars_after_reload"))), ("Period", history_result.get("period", "—"))])
            show_table(history_result.get("rows", []), "Yahoo Finance download summary")
            download_cols = st.columns(min(3, max(1, len(history_result.get("rows", [])))))
            for i, item in enumerate(history_result.get("rows", [])):
                csv_path = Path(engine.DATA_DIR) / item.get("file", "")
                if csv_path.is_file():
                    with open(csv_path, "rb") as csv_handle:
                        download_cols[i % len(download_cols)].download_button(
                            label="Download " + item["symbol"] + " CSV",
                            data=csv_handle.read(),
                            file_name=item["file"],
                            mime="text/csv",
                            key="yahoo_csv_" + item["symbol"]
                        )
            if history_result.get("errors"):
                show_table(history_result["errors"], "Symbols with provider errors")
            if history_result.get("engine_source_after_reload") == "CSV":
                st.success("Dataset CSV berhasil dimuat ulang. Backtest berikutnya menggunakan data historis yang tersedia.")
            else:
                st.warning("File berhasil diunduh, tetapi engine belum dapat membentuk dataset bersama minimal 300 bar. Periksa jumlah simbol/periode, lalu unduh rentang lebih panjang atau pilih simbol dengan riwayat yang sebanding.")
            st.caption(history_result.get("note", ""))
    st.caption("Yahoo Finance bukan feed resmi IDX. Harga intraday dapat tertunda; harga daily close selalu ditampilkan bersama tanggal candle Yahoo. Jika pasar sedang berjalan, candle hari ini belum tentu merupakan penutupan final.")
    st.caption("Jika Engine source masih 'simulasi', jangan gunakan angka backtest sebagai harga atau performa pasar aktual.")
    st.divider()
    st.subheader("Perbarui seluruh universe Quant Terminal")
    st.caption("Mengunduh histori harian Yahoo Finance untuk seluruh simbol IDX dan Global yang terdaftar, dalam batch maksimal 30 simbol agar sesuai batas engine. Simbol yang tidak tersedia akan dicatat sebagai error; tidak diganti dengan harga simulasi.")
    if st.button("🌐 Update ALL market symbols from Yahoo Finance", type="primary", key="qt_yahoo_all_universe"):
        universe_codes = list(dict.fromkeys(list(engine.IDX.keys()) + list(engine.LQ45) + list(engine.GLOBAL.keys())))
        batches = [universe_codes[i:i + 30] for i in range(0, len(universe_codes), 30)]
        all_rows, all_errors = [], []
        progress = st.progress(0, text="Menyiapkan pembaruan universe Yahoo Finance…")
        with st.spinner(f"Mengunduh histori {len(universe_codes)} simbol Yahoo Finance…"):
            for batch_index, batch in enumerate(batches):
                batch_result = engine.yahoo_history_sync({"codes": [",".join(batch)], "period": [yahoo_period]})
                all_rows.extend(batch_result.get("rows", []))
                all_errors.extend(batch_result.get("errors", []))
                if not batch_result.get("ok") and not batch_result.get("errors"):
                    all_errors.append({"symbol": ",".join(batch), "error": batch_result.get("error", "Download gagal.")})
                progress.progress((batch_index + 1) / max(1, len(batches)), text=f"Batch {batch_index + 1}/{len(batches)} selesai")
        engine.reload_data()
        st.session_state["qt_yahoo_all_result"] = {
            "ok": bool(all_rows), "source": "Yahoo Finance historical daily",
            "requested": universe_codes, "rows": all_rows, "errors": all_errors,
            "engine_source_after_reload": engine.SRC, "engine_bars_after_reload": len(engine.DATES),
            "period": yahoo_period,
        }
        st.rerun()
    all_result = st.session_state.get("qt_yahoo_all_result")
    if all_result:
        metric_row([("Universe requested", str(len(all_result.get("requested", [])))), ("Downloaded", str(len(all_result.get("rows", [])))), ("Failed / unavailable", str(len(all_result.get("errors", [])))), ("Engine source", str(all_result.get("engine_source_after_reload")))])
        show_table(all_result.get("rows", []), "Yahoo full-universe download results")
        if all_result.get("errors"):
            show_table(all_result["errors"], "Yahoo symbols unavailable / errors")
        if all_result.get("engine_source_after_reload") == "CSV":
            st.success("Universe Yahoo berhasil dimuat sebagai sumber data engine. Periksa daftar simbol yang gagal/tidak tersedia sebelum menafsirkan hasil lintas aset.")
        else:
            st.error("Yahoo berhasil mengunduh sebagian file, tetapi engine belum membentuk dataset historis bersama minimal 300 bar. Data simulasi tetap diblokir dari screener.")



# 14. Dynamic IDX + USA full universe and quantitative research matrix
with tabs[13]:
    st.subheader("IDX + USA Full Universe")
    st.caption("Master directory dinamis dari IDX dan Nasdaq Trader. Daftar simbol bukan jaminan seluruhnya mempunyai histori Yahoo Finance; status download diperiksa per simbol.")
    if st.button("↻ Refresh official exchange symbol directories", type="primary", key="qt_refresh_market_universe"):
        with st.spinner("Mengambil master saham IDX dan USA dari sumber bursa…"):
            try:
                st.session_state["qt_market_universe_refresh"] = engine.refresh_market_universe()
            except Exception as exc:
                st.session_state["qt_market_universe_refresh"] = {"errors":[{"market":"MASTER","error":str(exc)}]}
        st.rerun()
    universe_status = engine.market_universe_status()
    refresh_state = st.session_state.get("qt_market_universe_refresh")
    metric_row([("IDX symbols",str(universe_status.get("idx_count",0))),
                ("USA symbols",str(universe_status.get("usa_count",0))),
                ("Directory updated",str(universe_status.get("updated_at") or "Belum diperbarui"))])
    if refresh_state:
        if refresh_state.get("errors"):
            show_table(refresh_state["errors"],"Directory provider errors")
        else:
            st.success("Master direktori berhasil diperbarui.")
    market_choice = st.selectbox("Exchange universe",["IDX","USA"],key="qt_full_universe_market")
    directory_symbols = engine.available_universe_symbols(market_choice)
    st.caption(f"{market_choice}: {len(directory_symbols):,} simbol dalam direktori lokal. Untuk USA, direktori mencakup saham common-equity yang lolos filter test issue dan ETF.")
    if not directory_symbols:
        st.warning("Direktori belum tersedia. Klik Refresh official exchange symbol directories terlebih dahulu.")
    else:
        selected_download = st.multiselect("Pilih maksimal 30 ticker untuk unduh / perbarui histori Yahoo",
                                           directory_symbols, default=[s for s in (["BBCA","BBRI","BMRI"] if market_choice=="IDX" else ["AAPL","MSFT","NVDA"]) if s in directory_symbols][:10],
                                           max_selections=30,key="qt_full_universe_download_symbols")
        period_choice = st.selectbox("Historical period",["1y","2y","5y","10y","max"],index=2,key="qt_full_universe_period")
        if st.button("⬇ Download selected Yahoo history (max 30 symbols)",disabled=not selected_download,key="qt_full_universe_download"):
            with st.spinner(f"Mengunduh {len(selected_download)} ticker dari Yahoo Finance…"):
                st.session_state["qt_full_universe_download_result"] = engine.yahoo_history_sync(
                    {"codes":[",".join(selected_download)],"period":[period_choice]})
            st.rerun()
        download_result = st.session_state.get("qt_full_universe_download_result")
        if download_result:
            metric_row([("Requested",str(len(download_result.get("requested",selected_download)))),
                        ("Downloaded",str(len(download_result.get("rows",[])))),
                        ("Unavailable / errors",str(len(download_result.get("errors",[])))),
                        ("Engine source",str(download_result.get("engine_source_after_reload","—")))])
            show_table(download_result.get("rows",[]),"Yahoo history successfully downloaded")
            if download_result.get("errors"):
                show_table(download_result["errors"],"Yahoo history unavailable / failed symbols")
        st.divider()
        st.subheader("Download missing Yahoo history")
        missing_symbols = []
        for symbol in directory_symbols:
            expected_file = symbol + (".JK" if market_choice == "IDX" else "") + ".csv"
            if not (Path(engine.DATA_DIR) / expected_file).is_file():
                missing_symbols.append(symbol)
        metric_row([("Symbols in directory",str(len(directory_symbols))),
                    ("History files present",str(len(directory_symbols)-len(missing_symbols))),
                    ("Missing history files",str(len(missing_symbols)))])
        if missing_symbols:
            download_batch = missing_symbols[:30]
            if st.button(f"⬇ Download next batch from Yahoo ({len(download_batch)} symbols)",key="qt_full_universe_download_missing"):
                with st.spinner(f"Mengunduh {len(download_batch)} histori Yahoo Finance…"):
                    st.session_state["qt_full_universe_missing_result"] = engine.yahoo_history_sync(
                        {"codes":[",".join(download_batch)],"period":[period_choice]})
                    engine.reload_data()
                st.rerun()
        missing_result = st.session_state.get("qt_full_universe_missing_result")
        if missing_result:
            metric_row([("Downloaded",str(len(missing_result.get("rows",[])))),
                        ("Failed",str(len(missing_result.get("errors",[])))),
                        ("Shared engine source",str(engine.SRC))])
            if missing_result.get("rows"):
                show_table(missing_result["rows"],"Yahoo downloads completed")
            if missing_result.get("errors"):
                show_table(missing_result["errors"],"Yahoo download errors")
        st.divider()
        st.subheader("Full-universe screener")
        st.caption("Menghitung setiap saham dari CSV masing-masing. IPO baru tidak dibuang hanya karena tanggal listing berbeda dari saham lama.")
        if st.button("▶ Run full-universe screener",disabled=not directory_symbols,key="qt_full_universe_screen"):
            with st.spinner(f"Menganalisis histori lokal untuk {len(directory_symbols):,} simbol {market_choice}…"):
                st.session_state["qt_full_universe_screen_result"] = engine.screen_full_universe(market_choice)
        screen_result = st.session_state.get("qt_full_universe_screen_result")
        if screen_result and screen_result.get("market")==market_choice:
            metric_row([("Directory symbols",str(screen_result.get("requested",0))),
                        ("Eligible with ≥210 bars",str(screen_result.get("eligible",0))),
                        ("Not ready / unavailable",str(len(screen_result.get("errors",[]))))])
            show_table(screen_result.get("rows",[]),f"{market_choice} Full Universe Screener · 1M / 3M / RSI / SMA")
            if screen_result.get("errors"):
                with st.expander("Symbols without sufficient Yahoo history"):
                    show_table(screen_result["errors"],"History coverage diagnostics")
        st.divider()
        st.subheader("Quantitative Research Matrix")
        st.caption("Optimisation grid menggunakan rata-rata Sharpe lintas ticker terpilih. Korelasi dihitung pairwise dari tanggal return yang benar-benar beririsan; tidak ada forward-fill untuk mengarang return.")
        matrix_symbols = st.multiselect("Research basket (2–30 symbols)",directory_symbols,
                                        default=selected_download[:min(10,len(selected_download))],
                                        max_selections=30,key="qt_research_matrix_symbols")
        matrix_strategy = st.selectbox("Optimisation strategy",["sma","macd","rsi","bb","brk","obv"],
                                       format_func=lambda x:STRAT_LABELS.get(x,x.upper()),key="qt_research_matrix_strategy")
        m1,m2,m3 = st.columns(3)
        matrix_stop = m1.number_input("Matrix stop loss (%)",0.0,50.0,3.0,0.5,key="qt_matrix_stop")
        matrix_capital = m2.number_input("Matrix initial capital",1000.0,1000000000000.0,100000000.0,1000000.0,key="qt_matrix_capital")
        matrix_fee = m3.number_input("Matrix fee (%)",0.0,5.0,0.05,0.01,key="qt_matrix_fee")
        if st.button("▶ Download basket if needed + calculate matrix",type="primary",disabled=len(matrix_symbols)<2,key="qt_run_research_matrix"):
            with st.spinner("Memastikan histori Yahoo tersedia untuk basket, lalu menghitung optimisasi dan korelasi…"):
                missing_basket = []
                for symbol in matrix_symbols:
                    expected_file = symbol + (".JK" if market_choice == "IDX" else "") + ".csv"
                    if not (Path(engine.DATA_DIR) / expected_file).is_file():
                        missing_basket.append(symbol)
                download_summary = None
                if missing_basket:
                    download_summary = engine.yahoo_history_sync(
                        {"codes":[",".join(missing_basket[:30])],"period":[period_choice]})
                    engine.reload_data()
                matrix_result = engine.quantitative_research_matrix(
                    matrix_symbols,market_choice,matrix_strategy,matrix_stop,matrix_capital,matrix_fee)
                if download_summary:
                    matrix_result["download_summary"] = download_summary
                st.session_state["qt_research_matrix_result"] = matrix_result
        matrix_result = st.session_state.get("qt_research_matrix_result")
        if matrix_result and matrix_result.get("market")==market_choice and matrix_result.get("strategy")==matrix_strategy:
            download_summary = matrix_result.get("download_summary")
            if download_summary:
                metric_row([("Yahoo downloaded",str(len(download_summary.get("rows",[])))),
                            ("Yahoo failed",str(len(download_summary.get("errors",[])))),
                            ("Shared engine source",str(engine.SRC))])
                if download_summary.get("errors"):
                    show_table(download_summary["errors"],"Yahoo history download errors")
            metric_row([("Requested basket",str(matrix_result.get("requested_symbols",0))),
                        ("Eligible symbols",str(matrix_result.get("eligible_symbols",0))),
                        ("Optimisation grid",f"{len(matrix_result.get('fast_values',[]))} × {len(matrix_result.get('slow_values',[]))}")])
            if matrix_result.get("grid"):
                grid_df=pd.DataFrame(matrix_result["grid"],index=matrix_result["fast_values"],columns=matrix_result["slow_values"])
                grid_df.index.name=matrix_result.get("fast_label","Fast")
                grid_df.columns.name=matrix_result.get("slow_label","Slow")
                st.plotly_chart(px.imshow(grid_df,aspect="auto",labels={"x":matrix_result.get("slow_label","Slow"),
                                  "y":matrix_result.get("fast_label","Fast"),"color":"Mean Sharpe"},
                                  title="Cross-sectional optimisation — mean Sharpe"),use_container_width=True)
                grid_display=grid_df.copy()
                grid_display.insert(0,matrix_result.get("fast_label","Fast"),grid_display.index)
                show_table(grid_display.reset_index(drop=True).to_dict("records"),"Optimisation grid numeric values · mean Sharpe")
            corr_values=matrix_result.get("correlation",[])
            corr_symbols=matrix_result.get("correlation_symbols",[])
            if corr_values and corr_symbols:
                corr_df=pd.DataFrame(corr_values,index=corr_symbols,columns=corr_symbols)
                st.plotly_chart(px.imshow(corr_df,zmin=-1,zmax=1,color_continuous_scale="RdBu",
                                  title="Pairwise daily-return correlation"),use_container_width=True)
                corr_display=corr_df.copy()
                corr_display.insert(0,"Symbol",corr_display.index)
                show_table(corr_display.reset_index(drop=True).to_dict("records"),"Correlation matrix numeric values")
            show_table(matrix_result.get("symbol_status",[]),"Per-symbol history coverage")
            st.caption("Catatan metodologi: optimisasi menggunakan histori harian Yahoo yang tersedia per simbol, tanpa IDX intraday fills; korelasi memakai minimal 60 hari return yang overlap. Angka adalah hasil historis, bukan prediksi.")
