"""
BBG-Lite  -  replika terminal Bloomberg berbasis Streamlit (ECST, ECFC, GLCO, CPFC, FA, DS, MODL, RV, EQRV)
Jalankan:  streamlit run app.py
"""
from __future__ import annotations
import datetime as dt, io, os, sys

# Streamlit Community Cloud runs the process from the repository root.
# Add this app directory so the sibling bbg_engine package is importable.
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import numpy as np, pandas as pd, plotly.graph_objects as go, streamlit as st
from bbg_engine import core, ecst, ecfc, glco, cpfc, fa, ds, modl, rv, quality, ui_theme, governance, analytics, workspace, reporting

st.set_page_config(page_title="BBG-Lite Terminal", layout="wide", page_icon="📟")
ui_theme.apply_theme()

FUNCS = {"HOME": "Institutional Command Center", "DQ": "Data Quality & Source Registry", "IA": "Investment Intelligence", "PI": "Portfolio Intelligence", "WS": "Permanent Research Workspace", "IR": "Institutional Reporting", "ECST": "World Economic Statistics", "ECFC": "Economic Forecasts", "GLCO": "Global Commodity Prices", "CPFC": "Commodity Price Forecasts",
         "FA": "Financial Analysis", "DS": "Document Search & Analytics", "MODL": "Company Financials", "RV": "Relative Valuation", "EQRV": "Equity Relative Valuation"}
ss = st.session_state
ss.setdefault("func", "HOME")

# Apply queued Home navigation BEFORE the sidebar radio widget is instantiated.
# This avoids Streamlit's StreamlitWidgetAlreadyInstantiatedError.
_pending_func = ss.pop("_bbg_pending_func", None)
if _pending_func in FUNCS:
    ss["func"] = _pending_func

def _queue_engine(target):
    # Widget callbacks run before the next script execution. Queue the target;
    # the queued value is applied above, before st.radio(key="func") is created.
    if target in FUNCS:
        ss["_bbg_pending_func"] = target

# ----------------------------------------------------------------------------- sidebar
def _cmd():
    c = ss.cmd.strip().upper().split()[0] if ss.cmd.strip() else ""
    if c in FUNCS: ss.func = c
    ss.cmd = ""
with st.sidebar:
    st.title("📟 BBG-Lite")
    st.text_input("Command (mis. ECST, FA, RV) lalu Enter", key="cmd", on_change=_cmd, placeholder="BBCA IJ Equity  FA <GO>")
    st.radio("Fungsi", list(FUNCS), key="func", format_func=lambda k: f"{k} · {FUNCS[k]}")
    st.divider()
    ticker = st.text_input("Security (Yahoo ticker)", "BBCA.JK", help="BBCA IJ Equity = BBCA.JK ; TLKM IJ = TLKM.JK ; AAPL US = AAPL").strip().upper()
    FRED_KEY = st.text_input("FRED API key (opsional)", type="password") or None
    BPS_KEY = st.text_input("BPS WebAPI key (opsional)", type="password") or None
    _ak = st.text_input("Anthropic API key (opsional, untuk ASKB)", type="password")
    if _ak: os.environ["ANTHROPIC_API_KEY"] = _ak
    with st.expander("Log peringatan data"):
        st.write("\n".join(core.LOG[-30:]) or "Tidak ada.")
    if st.button("🗑 Bersihkan cache data"): st.cache_data.clear(); st.rerun()
    st.caption("Sumber: FRED · Yahoo Finance · World Bank · IMF WEO · BPS · SEC EDGAR. Ini bukan data Bloomberg.")

# ----------------------------------------------------------------------------- helper
def xl(df: pd.DataFrame) -> bytes:
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="openpyxl") as w: df.to_excel(w, index=not isinstance(df.index, pd.RangeIndex))
    return b.getvalue()

def export(df: pd.DataFrame, name: str, key: str):
    if df is None or df.empty: return
    a, b, _ = st.columns([1, 1, 6])
    a.download_button("⬇ CSV", df.to_csv().encode(), f"{name}.csv", key=f"c_{key}")
    b.download_button("⬇ Excel", xl(df), f"{name}.xlsx", key=f"x_{key}")

def show(df, key, height=None, **kw):
    if df is None or df.empty: st.info("Tidak ada data (cek log di sidebar, koneksi internet, atau ticker)."); return
    cfg = kw.pop("column_config", {})
    # Streamlit expects a concrete supported height value; omit the argument
    # when callers do not request a fixed table height.
    table_args = {"use_container_width": True, "column_config": cfg, **kw}
    if height is not None:
        table_args["height"] = height
    st.dataframe(df, **table_args); export(df, key, key)

def fmt_fa(df: pd.DataFrame, dec=1) -> pd.DataFrame:
    kinds = df.attrs.get("kinds") or []; out = df.copy().astype(object)
    for i in range(len(df)):
        k = kinds[i] if i < len(kinds) else "amt"
        for c in df.columns:
            v = df.iat[i, df.columns.get_loc(c)]
            if isinstance(v, (int, float, np.floating)) and pd.notna(v):
                out.iat[i, df.columns.get_loc(c)] = f"{v:,.2f}" if k == "ps" else f"{v:.1f}x" if k == "x" else f"{v:.{dec}f}" if k == "pct" else f"{v:,.{dec}f}"
            elif pd.isna(v) if not isinstance(v, (list, str)) else False: out.iat[i, df.columns.get_loc(c)] = "–"
    return out

def line(df: pd.DataFrame, title="", height=380, colors=None):
    f = go.Figure()
    for c in df.columns: f.add_trace(go.Scatter(x=df.index, y=df[c], name=str(c), mode="lines"))
    f.update_layout(title=title, height=height, template="plotly_dark", margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h"))
    st.plotly_chart(f, use_container_width=True)

# cache pembungkus -------------------------------------------------------------
@st.cache_data(ttl=1800, show_spinner="Mengambil data…")
def c_ecst_view(*a, **k): return ecst.build_view(*a, **k)
@st.cache_data(ttl=1800, show_spinner="Mengambil data…")
def c_ecst_key(country, fk): return ecst.key_indicators(country, fred_key=fk)
@st.cache_data(ttl=3600, show_spinner="Mengambil proyeksi…")
def c_ecfc(*a, **k): return ecfc.forecast_table(*a, **k)
@st.cache_data(ttl=600, show_spinner="Mengambil harga komoditas…")
def c_glco(*a, **k): return glco.glco_table(*a, **k)
@st.cache_data(ttl=1800, show_spinner="Menghitung forecast & forward curve…")
def c_cpfc(*a, **k): return cpfc.cpfc_table(*a, **k)
@st.cache_data(ttl=1800, show_spinner="Memuat laporan keuangan…")
def c_fa(*a, **k): return fa.fa_table(*a, **k)
@st.cache_data(ttl=3600, show_spinner="Menghitung relative valuation (butuh beberapa menit pertama kali)…")
def c_panel(subject, comps): return rv.build_panel(subject, list(comps))

def header_bar(t):
    b = fa.ticker_bar(t)
    if "price" not in b: st.warning(f"Data harga {t} tidak tersedia."); return
    st.markdown(f"<div class='tick'><b>{t}</b> {b.get('name','')} · {b.get('currency','')} <b>{b['price']:,.2f}</b> "
                f"({b['chg']:+,.2f} / {b['chg_pct']:+.2f}%) · Vol {b['volume']:,.0f} · H {b['high']:,.2f} · L {b['low']:,.2f}</div>", unsafe_allow_html=True)

st.header(f"{ss.func} · {FUNCS[ss.func]}")

# =============================================================================== ECST
def page_ecst():
    t1, t2, t3 = st.tabs(["Standard Views", "Custom Views", "Economic Reports"])
    with st.expander("🔎 Search and Filter (kata kunci / ticker seri)"):
        kw = st.text_input("Search by keyword (country, concept, or source) or ticker", key="ecst_kw")
        if kw: show(ecst.search_indicators(kw), "ecst_search", 260)
    with st.expander("⚙ Settings"):
        dec = st.slider("Desimal", 0, 4, 2, key="ecst_dec"); hide = st.checkbox("Sembunyikan baris kosong", key="ecst_hide")
    with t1:
        country = st.selectbox("Countries/Regions (Browse…)", list(ecst.COUNTRIES), key="ecst_c")
        L, R = st.columns([1, 4])
        tr = ecst.tree(country); groups = ["Key Indicators"] + list(tr)
        with L:
            st.caption("🔍 Find concepts from tree")
            find = st.text_input("", key="ecst_find", label_visibility="collapsed", placeholder="Find concepts from tree")
            gl = [g for g in groups if not find or find.lower() in g.lower() or any(find.lower() in n.lower() for n in tr.get(g, []))]
            group = st.radio("Key Indicators", gl or groups, key="ecst_g", label_visibility="collapsed")
            node = None
            if group != "Key Indicators" and tr.get(group): node = st.radio("Konsep", tr[group], key="ecst_n")
        with R:
            if group == "Key Indicators":
                a, b = st.columns(2); d1 = a.date_input("Dari", dt.date.today() - dt.timedelta(days=120), key="ecst_d1"); d2 = b.date_input("Sampai", dt.date.today(), key="ecst_d2")
                st.subheader(f"Key Indicators - {country}"); df = c_ecst_key(country, FRED_KEY)
                show(df, "ecst_key", 560)
            elif not node: st.info("Grup ini belum memiliki mapping seri untuk negara terpilih. Tambahkan lewat Custom Views.")
            else:
                src = ecst.SOURCES.get(country, ["World Bank / IMF / FRED"]); tabs = ecst.tabs_for(country, group, node)
                c = st.columns(5); st.caption(f"Source: **{c[0].selectbox('Source', src, key='ecst_src')}**")
                tf = c[1].selectbox("Transformation", ["Default"] + ecst.TRANSFORMS, key="ecst_tf"); freq = c[2].selectbox("Frequency", ecst.FREQS, index=3, key="ecst_fq")
                d1 = c[3].date_input("Range from", dt.date.today() - dt.timedelta(days=730), key="ecst_r1"); d2 = c[4].date_input("to", dt.date.today(), key="ecst_r2")
                for tab, tb in zip(tabs, st.tabs([f"{i+1}) {x}" for i, x in enumerate(tabs)])):
                    with tb:
                        if tab == "By Province" and country == "Indonesia":
                            vid = st.text_input("ID variabel BPS (cari di bawah)", key="bps_vid")
                            q = st.text_input("Cari variabel BPS (kata kunci)", key="bps_q")
                            if BPS_KEY and q: st.dataframe(core.bps_list_vars(BPS_KEY, q), use_container_width=True)
                            if BPS_KEY and vid: show(ecst.bps_view(vid, BPS_KEY), "bps_prov")
                            elif not BPS_KEY: st.info("Masukkan BPS WebAPI key di sidebar (gratis di webapi.bps.go.id).")
                            continue
                        df = c_ecst_view(country, group, node, tab, tf=None if tf == "Default" else tf, freq=freq, start=pd.Timestamp(d1), end=pd.Timestamp(d2), fred_key=FRED_KEY)
                        if hide and not df.empty: df = df.dropna(how="all", subset=[c for c in df.columns if c not in ("Text", "Ticker")])
                        show(df.set_index("Text") if not df.empty else df, f"ecst_{group}_{node}_{tab}", 560, column_config={}) 
    with t2:
        views = ecst.list_custom_views(); st.write("Tambah seri ke Custom View (provider: fred / wb / imf / yf):")
        a, b, c, d, e = st.columns([2, 1, 2, 1, 1])
        name = a.text_input("Nama view", "My View", key="cv_name"); prov = b.selectbox("Provider", ["fred", "wb", "imf", "yf"], key="cv_p")
        sid = c.text_input("ID seri (fred: CPIAUCSL | wb: IDN:NY.GDP.MKTP.KD.ZG | imf: LUR:IDN | yf: ^JKSE)", key="cv_s")
        tf = d.selectbox("Transform", ecst.TRANSFORMS, key="cv_t"); lab = e.text_input("Label", key="cv_l")
        if st.button("➕ Tambah") and sid:
            rows = views.get(name, []); rows.append(ecst.R(0, lab or sid, prov, sid, tf)); ecst.save_custom_view(name, rows); st.rerun()
        if views:
            sel = st.selectbox("Pilih view", list(views), key="cv_sel"); fq = st.selectbox("Frequency", ecst.FREQS, index=3, key="cv_f")
            show(ecst.build_view("", "", "", "", freq=fq, custom_rows=views[sel], fred_key=FRED_KEY).set_index("Text"), "cv_tbl", 400)
            if st.button("🗑 Hapus view"): ecst.delete_custom_view(sel); st.rerun()
    with t3:
        show(ecst.economic_reports(st.selectbox("Negara", ["United States of America", "Indonesia"], key="ecr_c"), FRED_KEY), "ecst_reports", 300,
             column_config={"Link": st.column_config.LinkColumn("Link")})

# =============================================================================== ECFC
def page_ecfc():
    c = st.columns([2, 2, 1, 1])
    country = c[0].selectbox("Country/Region/World", list(ecfc.COUNTRIES), key="ecfc_c")
    kind = c[2].radio("Jenis", ["Private", "Official"], key="ecfc_k"); mode = c[3].radio("Periode", ["Yearly", "Quarterly"], key="ecfc_m")
    opts = [k for k, v in ecfc.CONTRIBUTORS.items() if (v in ecfc.OFFICIAL) == (kind == "Official")]
    contributor = c[1].selectbox("Contributor", opts, key="ecfc_ctb")
    p, why = ecfc.recession_probability(country, FRED_KEY)
    st.metric("Probability of Recession", f"{p:.1f}%" if p == p else "n/a", help=why)
    df, msg = c_ecfc(country, contributor, 2019, 2028, FRED_KEY, mode)
    if df.empty: st.warning(msg)
    else:
        if msg: st.caption(msg)
        for sec in df["Section"].unique():
            st.markdown(f"**{sec}**"); st.dataframe(df[df.Section == sec].drop(columns="Section").set_index("Indicator"), use_container_width=True)
        export(df, "ecfc", "ecfc")
        with st.expander("📈 Chart"):
            pick = st.multiselect("Indikator", df["Indicator"].tolist(), df["Indicator"].tolist()[:2], key="ecfc_pick")
            cols = [x for x in df.columns if x not in ("Section", "Indicator", "Source")]
            if pick: line(df[df.Indicator.isin(pick)].set_index("Indicator")[cols].T, "Economic Forecasts")
    a, b = st.columns(2)
    if a.button("⭐ Set as Default View"): core.save_json("ecfc_default.json", dict(country=country, contributor=contributor, mode=mode)); st.toast("Disimpan")
    with b.expander("Disclaimer"): st.write(ecfc.DISCLAIMER)
    with st.expander("⬆ Unggah proyeksi kontributor (ADB / OECD / Bank Indonesia)"):
        code = st.selectbox("Kontributor", ["ADB", "OEC", "BI"], key="ecfc_up"); up = st.file_uploader("CSV: kolom 'Indicator' + kolom tahun (2026,2027,…)", type="csv", key="ecfc_f")
        if up and st.button("Simpan proyeksi"): ecfc.save_manual_forecasts(code, country, pd.read_csv(up)); st.success("Tersimpan. Pilih kontributornya di dropdown.")

# =============================================================================== GLCO
def page_glco():
    d = glco.load_defaults(); c = st.columns([2, 1, 1, 1, 1, 1])
    mode = c[0].radio("Tampilan", glco.MODES, index=glco.MODES.index(d["mode"]), horizontal=True, key="gl_m")
    avat = c[1].checkbox("AVAT vs", d["avat"], key="gl_a"); days = c[2].selectbox("", [5, 10, 20, 30], index=[5, 10, 20, 30].index(d["avat_days"]), key="gl_d", label_visibility="collapsed")
    perf = c[3].selectbox("Periode %Chg", list(glco.PERF_PERIODS), index=list(glco.PERF_PERIODS).index(d["perf"]), key="gl_p")
    cur = c[4].selectbox("Mata uang", glco.CURRENCIES, index=glco.CURRENCIES.index(d["currency"]), key="gl_c")
    if c[5].button("💾 Save Defaults"): glco.save_defaults(dict(mode=mode, avat=avat, avat_days=days, perf=perf, currency=cur)); st.toast("Defaults disimpan")
    if c[5].button("↺ Restore Defaults"): glco.restore_defaults(); st.rerun()
    df = c_glco(mode, days, perf, cur)
    if df.empty: st.info("Tidak ada data."); return
    base = ["Commodity", "2Day", "Price", "Norm Chg", "%Chg"] + (["Δ AVAT %"] if avat else []) + ["Time"]
    extra = {"Performance": ["%YTD", "%YTDCur", "%Chg Sel"], "Mov Avg": ["MA20", "vs MA20 %", "MA50", "vs MA50 %", "MA100", "MA200", "vs MA200 %", "RSI14"],
             "Monthly Spreads": ["M1", "M2", "M3", "M1-M2", "M2-M3", "Structure"]}[mode]
    cols = [x for x in base + extra if x in df.columns]
    cc = {"2Day": st.column_config.LineChartColumn("2Day", width="small")}
    for g in ["Energy", "Metals", "Agriculture"]:
        st.subheader(g); st.dataframe(df[df.Group == g][cols].set_index("Commodity"), use_container_width=True, column_config=cc,
                                      height=35 * (len(df[df.Group == g]) + 1) + 3)
    export(df.drop(columns=["2Day"], errors="ignore"), "glco", "glco")
    st.caption("Δ AVAT dihitung dari volume harian vs rata-rata N hari (aproksimasi). LME Nickel & Iron Ore: IMF bulanan; Steel Rebar: tidak ada sumber gratis; 'LME' Aluminum/Copper = proxy COMEX.")

# =============================================================================== CPFC
def page_cpfc():
    c = st.columns(5); c[0].selectbox("Contributor Name", cpfc.CONTRIBUTORS, key="cp_ct")
    cat = c[1].selectbox("Category", cpfc.CATEGORIES, key="cp_cat"); asof = c[2].date_input("As of", dt.date.today(), key="cp_asof")
    c[3].selectbox("Ticker Type", ["Actual", "Generic"], key="cp_tt"); fwd = c[4].checkbox("Show Forward Prices", True, key="cp_fw")
    o, cv = st.tabs(["Overview", "Curve Analysis"])
    with o:
        df, meta = c_cpfc(cat, asof, fwd)
        st.caption(f"Sumber Forecast (Median): **{meta['forecast_source']}** — unggah konsensus Anda agar menggantikan model.")
        if df.empty: st.info("Tidak ada data.")
        for sub in df["Subgroup"].unique() if not df.empty else []:
            st.markdown(f"**{sub}**"); d = df[df.Subgroup == sub].drop(columns="Subgroup").set_index(["Commodity", "Row"])
            st.dataframe(d.style.format("{:,.2f}", na_rep="–").apply(lambda r: ["color:#2ecc71" if (r.name[1].startswith("Diff") and v > 0) else "color:#e74c3c" if (r.name[1].startswith("Diff") and v < 0) else "" for v in r], axis=1),
                         use_container_width=True)
        export(df, "cpfc", "cpfc")
    with cv:
        names = [x[2] for x in cpfc.CATALOG if x[0] == cat and x[4]]
        if names:
            n = st.selectbox("Komoditas", names, key="cp_cn"); cdf = cpfc.curve_analysis(n)
            if cdf.empty: st.info("Kontrak berjangka tidak tersedia dari Yahoo.")
            else:
                line(cdf.set_index("Contract month")[["Forward", "Model forecast"]], f"Forward curve {n}"); show(cdf, "cp_curve")
    with st.expander("⬆ Konsensus komoditas Anda (CSV: commodity,period,median,low,high,n)"):
        st.caption(f"Template: {cpfc.save_consensus_template()}  · period contoh: 'Q4 26', '2027'")
        up = st.file_uploader("Unggah CSV", type="csv", key="cp_up")
        if up: pd.read_csv(up).to_csv(os.path.join(core.DATA_DIR, "consensus_commodity.csv"), index=False); st.success("Tersimpan"); st.cache_data.clear()

# =============================================================================== FA
def page_fa():
    header_bar(ticker)
    c = st.columns(5); per = c[0].selectbox("Periodicity", fa.PERIODICITY, key="fa_p"); n = c[1].number_input("Periods", 2, 20, 10, key="fa_n")
    cur = c[2].selectbox("Cur", ["FRC"] + glco.CURRENCIES, key="fa_c", help="FRC = mata uang laporan"); sc = c[3].selectbox("Satuan", list(fa.SCALES), 3, key="fa_s")
    hide = c[4].checkbox("Sembunyikan baris kosong", key="fa_h")
    tabs = st.tabs([f"{i+1}) {t}" for i, t in enumerate(fa.MAIN_TABS)])
    def render(tab, sub=None, **kw):
        df = c_fa(ticker, tab, sub, per, cur, sc, int(n), hide, **kw)
        if df is None or df.empty: st.info("Tidak ada data dari Yahoo untuk tab ini."); return df
        if "period_end" in df.attrs and df.attrs["period_end"]:
            st.caption(f"In {sc} of {df.attrs.get('currency','')} · 12 Months Ending: " + " | ".join(df.attrs["period_end"]))
        st.dataframe(fmt_fa(df) if df.attrs.get("kinds") else df, use_container_width=True, height=min(740, 38 * (len(df) + 1))); export(df, f"fa_{ticker}_{tab}_{sub}", f"{tab}{sub}")
        return df
    with tabs[0]:
        for s, t in zip(fa.KS_SUBS, st.tabs([f"{i+11}) {x}" for i, x in enumerate(fa.KS_SUBS)])):
            with t:
                if s == "Company Model":
                    a = st.columns(4); g = a[0].number_input("Pertumbuhan revenue %/th", -20.0, 50.0, value=None, key="cm_g", placeholder="otomatis (CAGR)")
                    m = a[1].number_input("Net margin %", 0.0, 100.0, value=None, key="cm_m", placeholder="otomatis"); po = a[2].number_input("Payout %", 0.0, 100.0, value=None, key="cm_p", placeholder="otomatis")
                    y = a[3].number_input("Tahun proyeksi", 1, 10, 5, key="cm_y"); d = fa.company_model(ticker, int(y), g, m, po)
                    if d.empty: st.info("Data tidak cukup.")
                    else: st.caption(f"Asumsi: {d.attrs['assumptions']}"); st.dataframe(d.style.format("{:,.2f}"), use_container_width=True); export(d, "company_model", "cm")
                elif s == "Earnings":
                    d = fa.earnings_table(ticker); show(d, "earn") if not d.empty else st.info("Tidak ada data earnings.")
                else: render("Key Stats", s)
    with tabs[1]:
        for s, t in zip(fa.IS_SUBS, st.tabs([f"{i+21}) {x}" for i, x in enumerate(fa.IS_SUBS)])):
            with t: render("I/S", s)
    with tabs[2]: render("B/S")
    with tabs[3]: render("C/F")
    with tabs[4]: render("Ratios")
    with tabs[5]:
        d, msg = fa.segments(ticker); show(d, "seg")
        if msg: st.caption(msg)
        up = st.file_uploader("Unggah CSV segmen", type="csv", key="seg_up")
        if up: pd.read_csv(up).to_csv(os.path.join(core.DATA_DIR, f"segments_{ticker.replace('.', '_')}.csv"), index=False); st.success("Tersimpan")
    with tabs[6]:
        a = fa.addl(ticker); st.json({k: v for k, v in a["profile"].items() if v is not None}); st.subheader("Dividen"); st.bar_chart(a["dividends"]) if len(a["dividends"]) else st.caption("–")
        st.subheader("Pejabat"); show(a["officers"], "off"); st.subheader("Stock split"); st.write(a["splits"].to_frame("split") if len(a["splits"]) else "Tidak ada.")
    with tabs[7]:
        e = fa.esg(ticker); show(e, "esg") if not e.empty else st.info("Yahoo tidak memiliki skor ESG untuk ticker ini.")
    with tabs[8]:
        items = fa.raw_item_names(ticker); pick = st.multiselect("Pilih baris laporan (semua item mentah Yahoo)", items, items[:3], key="fa_cu")
        if pick:
            d = render("Custom", None, custom_rows=tuple(pick))
            nm = st.text_input("Simpan sebagai Shared view", key="fa_sv")
            if nm and st.button("Simpan"): fa.save_shared(nm, pick); st.success("Tersimpan di tab 10) Shared")
    with tabs[9]:
        sh = fa.list_shared()
        if not sh: st.info("Belum ada shared view. Buat dari tab Custom.")
        for k, v in sh.items():
            with st.expander(k):
                d = c_fa(ticker, "Custom", None, per, cur, sc, int(n), hide, custom_rows=tuple(v["rows"])); show(d, f"shared_{k}") if d is not None and not d.empty else None
                if st.button("Hapus", key=f"del_{k}"): fa.delete_shared(k); st.rerun()
    with st.expander("✍ Isi manual metrik yang tidak ada di Yahoo (Tier-1, CET1, CAR, CASA, NPL, coverage)"):
        a = st.columns(4); key = a[0].selectbox("Metrik", ["tier1_common", "tier1", "total_capital", "casa", "npl_ratio", "coverage", "rwa", "reg_capital", "npl"], key="ov_k")
        yr = a[1].number_input("Tahun", 2000, 2035, dt.date.today().year - 1, key="ov_y"); val = a[2].number_input("Nilai", value=0.0, key="ov_v")
        if a[3].button("Simpan override"): fa.save_override(ticker, key, {yr: val}); st.cache_data.clear(); st.success("Tersimpan")

# =============================================================================== DS
def page_ds():
    top = st.columns([4, 3, 1, 1])
    q = top[0].text_input("Search Criteria", key="ds_q", placeholder='Search for Keyword, "frasa", OR, -kata')
    sec = top[1].text_input("Securities/Lists", ticker, key="ds_sec"); sort = top[2].selectbox("Sort", ds.SORTS, key="ds_sort")
    if top[3].button("🧹 Clear"):
        for k in ("ds_q", "ds_types", "ds_pg", "ds_ann"): ss.pop(k, None)
        st.rerun()
    f = st.columns(6); types = f[0].multiselect("Document Types", ds.DOC_TYPES, ["Annual Report"], key="ds_types"); ann = f[1].checkbox("Annotations", key="ds_ann")
    pg = f[2].slider("Pages", 0, 1500, (0, 1500), key="ds_pg"); dr = f[3].date_input("All Dates (rentang)", [], key="ds_dr")
    tags = f[4].text_input("More Filters: tag", key="ds_tg")
    if f[5].button("🔔 Alert") and q: ds.add_alert(q, sec); st.toast("Alert dibuat")
    docs = ds.list_documents(sec or None, types or None, dr[0] if len(dr) > 0 else None, dr[1] if len(dr) > 1 else None, pg[0] or None, pg[1] if pg[1] < 1500 else None,
                             [x.strip() for x in tags.split(",") if x.strip()] or None, ann, sort)
    for a in ds.check_alerts()[:5]: st.toast(f"Alert '{a['query']}': {a['new_hits']} hit baru")
    t1, t2, t3, t4 = st.tabs(["Documents", "Trends", "Tambah dokumen", "Alerts & Anotasi"])
    with t1:
        st.caption(f"{len(docs)} Documents"); details = st.checkbox("Show Details", key="ds_det")
        if docs.empty: st.info("Pustaka kosong. Tambahkan PDF di tab 'Tambah dokumen'.")
        else:
            v = docs[["id", "title", "type", "provider", "pages", "date"] + (["security", "tags"] if details else [])].copy(); v.insert(0, "Select", False)
            ed = st.data_editor(v, hide_index=True, use_container_width=True, disabled=[c for c in v.columns if c != "Select"], key="ds_ed",
                                column_config={"date": st.column_config.DateColumn("Date"), "pages": "Pgs", "type": "Document Type", "id": None})
            sel = docs[ed["Select"].values] if len(ed) else docs.iloc[:0]
            a, b = st.columns([1, 6]); st.write("Select document(s) to:")
            qq = st.text_input("ASKB · Ask a Question", key="ds_ask")
            if qq:
                r = ds.ask(qq, sel if len(sel) else docs); st.markdown(r["answer"])
                if len(r["passages"]): st.dataframe(r["passages"][["title", "page", "score", "snippet"]], use_container_width=True)
            for _, d in sel.iterrows():
                st.download_button(f"⬇ Download {d['title'][:50]}", open(d["path"], "rb").read(), os.path.basename(d["path"]), key=f"dl_{d['id']}")
        if q:
            res = ds.search(q, docs); st.subheader(f"{len(res)} hasil halaman")
            for _, h in res.head(30).iterrows(): st.markdown(f"**{h['title']}** · hal. {h['page']} · skor {h['score']}  \n{h['snippet']}")
    with t2:
        terms = st.text_input("Kata kunci tren (pisahkan koma)", "net interest margin, digital, sustainability", key="ds_tr")
        if not docs.empty:
            tdf = ds.trends([x.strip() for x in terms.split(",") if x.strip()], docs); line(tdf.set_index("date").drop(columns="title"), "Frekuensi per 10.000 kata")
    with t3:
        up = st.file_uploader("Unggah PDF (laporan tahunan dll)", type="pdf", accept_multiple_files=True, key="ds_up")
        a = st.columns(4); dt_ = a[0].selectbox("Tipe", ds.DOC_TYPES, key="ds_ty"); pv = a[1].text_input("Provider", "Company", key="ds_pv"); dd = a[2].date_input("Tanggal", key="ds_dd"); sc_ = a[3].text_input("Security", ticker, key="ds_sc")
        if up and st.button("Proses & indeks"):
            for u in up: ds.add_document(u.read(), u.name.replace(".pdf", ""), dt_, pv, dd, sc_, filename=u.name)
            st.success("Selesai"); st.rerun()
        url, ttl = st.text_input("…atau URL PDF", key="ds_url"), st.text_input("Judul", key="ds_ttl")
        if url and st.button("Unduh dari URL"): st.write(ds.add_from_url(url, ttl or url, doc_type=dt_, provider=pv, date=dd, security=sc_) or "Gagal")
        st.markdown("**Sumber resmi:** " + " · ".join(f"[{n}]({u})" for n, u in ds.idx_report_links(ticker)))
        with st.expander("SEC EDGAR (saham AS)"):
            eq, ef = st.text_input("Query", key="ed_q"), st.text_input("Form", "10-K", key="ed_f")
            if eq and st.button("Cari EDGAR"): show(ds.edgar_search(eq, ef), "edgar", column_config={"url": st.column_config.LinkColumn("url")})
    with t4:
        al = ds.list_alerts(); st.write(pd.DataFrame(al) if al else "Belum ada alert.")
        for i in range(len(al)):
            if st.button(f"Hapus alert {i+1}", key=f"da{i}"): ds.delete_alert(i); st.rerun()
        st.subheader("Anotasi"); an = ds.list_annotations(); st.write(pd.DataFrame(an) if an else "Belum ada.")
        if not docs.empty:
            a = st.columns(4); did = a[0].selectbox("Dokumen", docs["id"], format_func=lambda x: docs.set_index("id").loc[x, "title"][:40], key="an_d"); pgn = a[1].number_input("Hal.", 1, 2000, 1, key="an_p")
            tx = a[2].text_input("Teks sorotan", key="an_t"); nt = a[3].text_input("Catatan", key="an_n")
            if st.button("Simpan anotasi") and tx: ds.add_annotation(did, pgn, tx, nt); st.rerun()

# =============================================================================== MODL
def page_modl():
    header_bar(ticker); h = modl.header(ticker)
    st.caption(f"{h['name']} · Peer Comparison: {h['peer_group']} | Earnings: {h['next_earnings']} | Currency {h['currency']}")
    b1, b2 = st.columns(2)
    with b1.expander("🧮 Interactive Calculator"):
        i = fa.ticker_bar(ticker); a = st.columns(4); px_ = a[0].number_input("Harga", value=float(i.get("price", 0) or 0), key="ic_p"); e = a[1].number_input("EPS est", value=0.0, key="ic_e")
        pe = a[2].number_input("Target P/E", value=12.0, key="ic_pe"); dps = a[3].number_input("DPS", value=0.0, key="ic_d")
        if e: st.json(modl.interactive_calculator(px_, e, pe, dps=dps or None))
    with b2.expander("🔑 Entitlements"): st.dataframe(modl.entitlements(ticker), use_container_width=True)
    t1, t2, t3 = st.tabs(modl.TAB_NAMES)
    with t1:
        c = st.columns(4); yr = c[0].number_input("Period", 2024, 2032, dt.date.today().year + 1, key="md_y"); c[1].selectbox("Frekuensi", ["Annual"], key="md_f", help="Quarterly: isi manual pada editor broker")
        cmp_ = c[2].selectbox("Compare", modl.COMPARE, key="md_c"); srt = c[3].selectbox("Sort", modl.SORTS, key="md_s")
        df, meta = modl.single_period(ticker, int(yr), cmp_, srt)
        if not meta.empty: st.dataframe(meta.set_index("Broker").T, use_container_width=True)
        cc = {"Distribution": st.column_config.ProgressColumn("Distribution", min_value=0, max_value=100, format="%.0f")}
        for sec in df["Section"].unique():
            st.markdown(f"**{sec}**"); st.dataframe(df[df.Section == sec].drop(columns="Section").set_index("Metric"), use_container_width=True, column_config=cc)
        export(df, "modl", "modl")
        st.info("Konsensus EPS & Revenue dari Yahoo. Metrik lain & kolom broker diisi di editor di bawah (data proprietari Bloomberg tidak tersedia gratis).")
        with st.expander("✍ Editor estimasi broker"):
            names = st.text_input("Nama broker (koma)", ", ".join(modl.load_brokers(ticker)) or "Maybank, BNI Sekuritas, CLSA, JP Morgan, CGS International, Yuanta", key="md_bn")
            bl = [x.strip() for x in names.split(",") if x.strip()]; tpl = modl.template(bl)
            for b, v in modl.load_brokers(ticker).items():
                for idx in tpl.index:
                    k = idx.split("[")[-1].strip("]")
                    if b in tpl.columns and k in v["periods"].get(str(int(yr)), {}): tpl.loc[idx, b] = v["periods"][str(int(yr))][k]
            ed = st.data_editor(tpl, use_container_width=True, key=f"md_ed_{int(yr)}_{len(bl)}")
            meta_in = {}
            mm = st.data_editor(pd.DataFrame({"analyst": [""] * len(bl), "rec": [""] * len(bl), "model_date": [""] * len(bl), "model_url": [""] * len(bl)}, index=bl), key=f"md_mm_{len(bl)}")
            if st.button("💾 Simpan estimasi"): modl.import_matrix(ticker, int(yr), ed, mm.to_dict("index")); st.success("Tersimpan"); st.rerun()
        a = modl.rating_actions(ticker)
        if not a.empty:
            with st.expander("Rating actions terbaru (Yahoo)"): st.dataframe(a, use_container_width=True)
            pt = modl.price_targets(ticker); st.write(pt) if pt else None
    with t2:
        y0 = dt.date.today().year; yrs = st.multiselect("Tahun", list(range(y0 - 4, y0 + 5)), list(range(y0 - 2, y0 + 3)), key="md_ys")
        if yrs: d = modl.multiple_periods(ticker, sorted(yrs)); st.caption("src: A = aktual, E = estimasi"); show(d.set_index(["Section", "Metric"]), "modl_mp")
    with t3:
        lab = st.selectbox("Metrik", [f"{l} [{k}]" for _, l, k, _ in modl.METRICS], key="md_sm"); k = lab.split("[")[-1].strip("]")
        y0 = dt.date.today().year; d = modl.single_measure(ticker, k, list(range(y0 - 4, y0 + 4))); show(d, "modl_sm")
        if not d.empty: line(d.dropna(how="all", axis=1), modl.KEY_LABEL[k])

# =============================================================================== RV / EQRV (komps bersama)
def comp_controls(prefix):
    c = st.columns([2, 2, 1.5, 1.2]); src = c[0].selectbox("Comp Source", rv.COMP_SOURCES, key=f"{prefix}_src")
    reg = c[1].selectbox("Region", rv.REGIONS, key=f"{prefix}_reg"); mc = c[2].number_input("Mkt Cap > (triliun)", 0.0, 5000.0, 0.0, key=f"{prefix}_mc")
    cur = c[3].selectbox("Curr", ["IDR", "USD", "SGD", "EUR"], key=f"{prefix}_cur")
    cust = [x.strip().upper() for x in st.text_input("Custom list ticker (koma) - dipakai bila Region/Source = Custom", key=f"{prefix}_cu").split(",") if x.strip()]
    n = st.slider("Jumlah comps maks", 3, 15, 10, key=f"{prefix}_n")
    with st.spinner("Memilih comps (korelasi 2Y)…"): comps = rv.choose_comps(ticker, src, reg, cust, mc * 1e12 if cur == "IDR" else mc * 1e12, cur, n)
    st.caption("Comps: " + ", ".join(comps)); return comps, cur

def page_rv():
    header_bar(ticker); comps, cur = comp_controls("rv")
    if not comps: st.warning("Tidak ada comps."); return
    a, b = st.columns([1, 2])
    with a: st.markdown("**Segment**"); st.dataframe(rv.segment_info(ticker).set_index("Segment"), use_container_width=True, column_config={"Revenue %": st.column_config.ProgressColumn("Revenue %", min_value=0, max_value=100, format="%.0f%%")})
    with b:
        c = st.columns(2); m = c[0].selectbox("Metric", rv.METRICS, key="rv_m"); w = c[1].radio("Range", list(rv.RANGES), 3, horizontal=True, key="rv_w")
        panel = c_panel(ticker, tuple(comps)); line(rv.header_chart(ticker, comps, m, w, panel)[[ticker, "Comps Avg"]], f"{ticker} Multiples - {m} vs Comps Avg", 300)
    tabs = st.tabs(rv.TABS)
    fn = {"Overview": lambda: rv.rv_overview(ticker, comps, cur), "Comp Sheets": lambda: rv.rv_comp_sheets(ticker, comps, cur), "ESG": lambda: rv.rv_esg(ticker, comps),
          "Markets": lambda: rv.rv_markets(ticker, comps), "EPS Preview": lambda: rv.rv_eps_preview(ticker, comps), "Ownership": lambda: rv.rv_ownership(ticker, comps),
          "Credit": lambda: rv.rv_credit(ticker, comps, cur)}
    for nm, tb in zip(rv.TABS, tabs):
        with tb:
            if nm == "Custom":
                allc = ["P/E", "ROE", "Dvd 12M Yld", "Beta", "1M %", "YTD %", "1Y %", "Debt/Equity %", "Assets/Equity (x)", "EPS FY1 est", "EPS FY2 est", "FY1 growth %", "Target mean", "Insiders %", "Institutions %", "Volatility 90D %", "% from 52W High"]
                show(rv.rv_custom(ticker, comps, st.multiselect("Kolom", allc, allc[:5], key="rv_cc"), cur), "rv_custom")
            else:
                d = fn[nm]()
                show(d, f"rv_{nm}")

def page_eqrv():
    header_bar(ticker); comps, cur = comp_controls("eq")
    if not comps: st.warning("Tidak ada comps."); return
    panel = c_panel(ticker, tuple(comps)); st.caption("Catatan: BF/FY1/FY2 P/E historis = PROKSI (EPS TTM × (1+g konsensus)); LF P/BV historis memakai BVPS laporan.")
    w = st.radio("Periode", list(rv.RANGES), 3, horizontal=True, key="eq_w"); t1, t2, t3 = st.tabs(rv.EQRV_TABS)
    with t1:
        r = rv.eqrv_vs_comps(ticker, comps, w, panel); st.subheader(f"Analysis of {ticker} Multiples - Premium to Comps")
        tbl = r["table"]; st.dataframe(tbl.set_index("Metric"), use_container_width=True, column_config={"3M Trend": st.column_config.LineChartColumn("3M Trend")})
        st.write(f"Harga saat ini: **{r['price']:,.2f}**")
        m = st.selectbox("Grafik premium", rv.METRICS, key="eq_pm"); p = r["premium"][m]
        line(p[["premium"]].rename(columns={"premium": "Premium vs Comps Mean (%)"}), f"Premium {m}", 320)
        st.subheader("Summary of Current Multiples")
        st.dataframe(r["summary"].set_index("Name"), use_container_width=True, column_config={"2Y Corr": st.column_config.NumberColumn(format="%.2f")}); export(r["summary"], "eqrv_summary", "eqs")
    with t2:
        m = st.selectbox("Metrik", rv.METRICS, key="eq_gm"); g = rv.eqrv_group_dynamics(ticker, comps, m, w, panel)
        line(g["stats"], f"Group dynamics {m}", 340); st.caption("Persentil subjek dalam grup (0=termurah, 100=termahal)"); line(g["rank"].to_frame("Percentile"), "", 220)
        sc = g["scatter"]
        if not sc.empty:
            f = go.Figure(go.Scatter(x=sc["ROE %"], y=sc[m], mode="markers+text", text=sc["Ticker"], textposition="top center"))
            if g["regression"]:
                rg = g["regression"]; xs = np.linspace(sc["ROE %"].min(), sc["ROE %"].max(), 20); f.add_trace(go.Scatter(x=xs, y=rg["intercept"] + rg["slope"] * xs, mode="lines", name="Regresi (ex-subjek)"))
                st.write(f"P/BV implisit dari ROE: **{rg['implied']:.2f}x** vs aktual **{rg['actual']:.2f}x** (R²={rg['r2']:.2f})")
            f.update_layout(template="plotly_dark", height=380, xaxis_title="ROE %", yaxis_title=m); st.plotly_chart(f, use_container_width=True)
    with t3:
        s = rv.eqrv_vs_self(ticker, None, w, panel); st.dataframe(s["table"].set_index("Metric"), use_container_width=True); export(s["table"], "eqrv_self", "eqv")
        for m, bd in s["bands"].items(): line(bd, f"{m} vs rata-rata & ±1 SD", 260)


# =============================================================================== HOME / DATA QUALITY
def page_home():
    st.title("Institutional Command Center")
    st.caption("Cross-market research workspace · evidence-led analytics · human review required")
    q = fa.ticker_bar(ticker)
    if "price" in q:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Selected Security", ticker, q.get("name", ""))
        m2.metric("Last Price", f"{q['price']:,.2f}", f"{q.get('chg_pct', 0):+.2f}%")
        m3.metric("Session Change", f"{q.get('chg', 0):+,.2f}", "Yahoo Finance")
        m4.metric("Quote Currency", q.get("currency", "—"), "Source: Yahoo Finance")
    else:
        st.warning(f"Quote untuk {ticker} belum tersedia. Modul riset tetap dapat dibuka; periksa ticker dan log sumber data.")
    st.markdown("### Research engine overview")
    st.markdown('<span class="bbg-chip">9 RESEARCH ENGINES</span> &nbsp; <span class="bbg-chip">7 SOURCE FAMILIES</span> &nbsp; <span class="bbg-chip">READ / ANALYZE / EXPORT</span>', unsafe_allow_html=True)
    modules = list(quality.MODULES)
    for start in range(0, len(modules), 3):
        cols = st.columns(3)
        for col, item in zip(cols, modules[start:start + 3]):
            code, name, sources, coverage = item
            with col:
                st.markdown(f'<div class="bbg-card"><div class="bbg-card-kicker">{code} · ENGINE</div><div class="bbg-card-title">{name}</div><div class="bbg-card-copy">{coverage}<br><br><b>Sources:</b> {sources}</div></div>', unsafe_allow_html=True)
                st.button(
                    f"Open {code}",
                    key=f"home_open_{code}",
                    use_container_width=True,
                    on_click=_queue_engine,
                    args=(code,),
                )
    st.divider()
    a, b = st.columns(2)
    with a:
        st.markdown("#### Operating principles")
        st.markdown("- Data source and publication lag must remain visible.\n- Estimates and model outputs are not reported as actuals.\n- Human review is required before investment decisions.\n- No order execution or automated investment approval.")
    with b:
        st.markdown("#### System readiness")
        st.metric("Engine packages imported", "9 / 9", "Application startup completed")
        st.metric("Persistent storage", "Connected" if workspace.database_url() else "Not configured", "PostgreSQL workspace" if workspace.database_url() else "Configure DATABASE_URL / Streamlit secrets")
        st.metric("Live source validation", "Pending", "Phase 1–3 validation")
    st.info("This workspace is a research and decision-support system, not a Bloomberg data terminal and not investment advice.")

def page_quality():
    st.title("Data Quality & Source Registry")
    st.caption("Transparansi sumber, batasan data, dan diagnostik runtime. Status koneksi tidak diasumsikan hanya dari keberhasilan import.")
    m, s = quality.module_frame(), quality.source_frame()
    a, b, c = st.columns(3)
    a.metric("Research engines", len(m), "Imported at app startup")
    b.metric("Registered source families", len(s), "Coverage registry")
    c.metric("Runtime warnings", len(core.LOG), "Current app session")
    st.subheader("Module coverage registry")
    st.dataframe(m, use_container_width=True, hide_index=True)
    st.download_button("Download module registry · CSV", m.to_csv(index=False).encode("utf-8"), "bbg_lite_module_registry.csv", "text/csv")
    st.subheader("Source registry & limitations")
    st.dataframe(s, use_container_width=True, hide_index=True)
    st.download_button("Download source registry · CSV", s.to_csv(index=False).encode("utf-8"), "bbg_lite_source_registry.csv", "text/csv")
    st.subheader("Runtime diagnostics")
    logs = quality.classify_log(core.LOG)
    if logs.empty:
        st.success("Belum ada warning yang tercatat pada sesi aplikasi ini. Ini bukan bukti bahwa seluruh provider berhasil divalidasi.")
    else:
        st.warning(f"{len(logs)} warning tercatat pada sesi ini.")
        st.dataframe(logs, use_container_width=True, hide_index=True)
        st.download_button("Download runtime warnings · CSV", logs.to_csv(index=False).encode("utf-8"), "bbg_lite_runtime_warnings.csv", "text/csv")
    with st.expander("Data classification policy"):
        st.markdown("- **Actual:** nilai historis yang diterbitkan provider.\n- **Estimate / Forecast:** konsensus analis atau proyeksi institusi.\n- **Model output:** hasil perhitungan engine dengan asumsi yang dapat berubah.\n- **Proxy:** instrumen/seri pengganti ketika seri target tidak tersedia.\n- **Manual input:** data yang diunggah atau dimasukkan pengguna; provenance harus dicatat.")
    st.subheader("Institutional workflow coverage")
    st.dataframe(pd.DataFrame(quality.WORKFLOWS, columns=["Workflow","Current capability"]), use_container_width=True, hide_index=True)
    st.info("Freshness dan reconciliation dihitung dari provenance yang dimasukkan pengguna. Otomatisasi pengambilan data lintas-provider dan immutable audit storage memerlukan integrasi provider serta database yang telah dikonfigurasi.")


# =============================================================================== PHASE 1–5: INSTITUTIONAL WORKFLOWS
def page_governance():
    st.title("Data Governance & Reconciliation")
    st.caption("Per-series freshness, provenance and explicit ACTUAL / ESTIMATE / FORECAST / MODEL classification.")
    with st.form("governance_record_form"):
        c = st.columns(3)
        indicator = c[0].text_input("Indicator / Metric", placeholder="CPI YoY")
        period = c[1].text_input("Observation period", placeholder="2026-11")
        provider = c[2].text_input("Provider", placeholder="BPS / FRED / Yahoo Finance")
        c = st.columns(3)
        observed = c[0].date_input("Observed / published date", value=dt.date.today())
        frequency = c[1].selectbox("Frequency", ["intraday", "daily", "weekly", "monthly", "quarterly", "annual"])
        classification = c[2].selectbox("Data classification", ["actual", "estimate", "forecast", "model", "proxy", "manual"])
        c = st.columns(3)
        value = c[0].number_input("Value", value=0.0, format="%.6f")
        unit = c[1].text_input("Unit / currency", placeholder="%, USD, IDR, index points")
        source_url = c[2].text_input("Source URL (optional)", placeholder="https://...")
        add = st.form_submit_button("Add provenance record")
    if "governance_records" not in ss: ss.governance_records = []
    if add:
        if indicator.strip() and provider.strip() and period.strip():
            ss.governance_records.append({"indicator":indicator.strip(),"period":period.strip(),"provider":provider.strip(),
                "source_url":source_url.strip(),"unit":unit.strip(),"observed_at":observed.isoformat(),"frequency":frequency,"classification":governance.classify_observation(classification),"value":float(value)})
            st.success("Record added to this session.")
        else: st.error("Indicator, period and provider are required.")
    records = pd.DataFrame(ss.governance_records)
    if not records.empty:
        freshness = governance.assess_freshness(records)
        st.subheader("Indicator freshness monitor")
        st.dataframe(freshness, use_container_width=True, hide_index=True)
        st.download_button("Download freshness & provenance CSV", freshness.to_csv(index=False).encode(), "bbg_lite_data_freshness.csv", "text/csv")
        st.subheader("Cross-provider reconciliation")
        tolerance = st.slider("Maximum provider difference (%)", 0.0, 20.0, 2.0, 0.25)
        reconciled = governance.reconcile(records, tolerance)
        if reconciled.empty: st.info("Add at least two providers for the same indicator and period to reconcile.")
        else:
            st.dataframe(reconciled, use_container_width=True, hide_index=True)
            st.download_button("Download reconciliation CSV", reconciled.to_csv(index=False).encode(), "bbg_lite_reconciliation.csv", "text/csv")
        st.caption("This workspace currently reconciles records entered here. It does not automatically fetch parallel provider series for every metric.")
        if st.button("Save governance records to permanent workspace", disabled=not bool(workspace.database_url())):
            ok = workspace.save_analysis(ticker, "DATA_GOVERNANCE", "USER_ENTERED_PROVENANCE", {"records":ss.governance_records}, "governance-v1")
            st.success("Saved to PostgreSQL." if ok else "Database is not configured.")
    else:
        st.info("No provenance records have been entered in this session. Add source, date, frequency and value above.")

def page_investment():
    st.title("Investment Intelligence")
    st.caption("Valuation sensitivity, operating scenarios, forecast accuracy and model comparison.")
    tab1, tab2, tab3 = st.tabs(["DCF Sensitivity", "Scenario Analysis", "Forecast & Model Accuracy"])

    # Streamlit renders all tab contents in one run. Every widget therefore needs
    # a page- and purpose-specific key, including labels reused across tabs.
    with tab1:
        c = st.columns(4)
        fcf = c[0].number_input("Base-year free cash flow", value=1000.0, step=100.0, key="ia_dcf_fcf")
        shares = c[1].number_input("Shares outstanding (same units)", min_value=0.0001, value=100.0, key="ia_dcf_shares")
        debt = c[2].number_input("Net debt", value=0.0, step=100.0, key="ia_dcf_net_debt")
        years = c[3].number_input("Forecast years", min_value=1, max_value=15, value=5, key="ia_dcf_years")
        c = st.columns(2)
        tg = c[0].number_input("Terminal growth", min_value=-0.05, max_value=0.15, value=0.025,
                               step=0.005, format="%.3f", key="ia_dcf_terminal_growth")
        st.caption("Sensitivity uses the same currency/unit for FCF, net debt and shares. It is a generic DCF utility, not a replacement for sector-specific bank valuation.")
        if st.button("Calculate DCF sensitivity", key="run_dcf"):
            try:
                sens = analytics.dcf_sensitivity(fcf, shares, debt, int(years), terminal_growth=tg)
                st.dataframe(sens.style.format("{:,.2f}"), use_container_width=True)
                export(sens, "dcf_sensitivity", "dcf_sensitivity")
                ss.last_dcf = sens.reset_index().to_dict(orient="records")
                ss.last_dcf_config = {"fcf0": fcf, "shares": shares, "net_debt": debt, "years": int(years), "terminal_growth": tg}
            except Exception as e:
                st.error(f"DCF sensitivity failed: {e}")
        if ss.get("last_dcf") and st.button("Save latest DCF sensitivity to workspace", key="ia_save_dcf",
                                             disabled=not bool(workspace.database_url())):
            config = ss.last_dcf_config
            version = workspace.register_model("generic-dcf-sensitivity", config) or "dcf-sensitivity-v1"
            workspace.save_analysis(ticker, "INVESTMENT_INTELLIGENCE", "MODEL_OUTPUT",
                                    {"assumptions": config, "sensitivity": ss.last_dcf}, version)
            st.success("DCF sensitivity and model fingerprint saved to PostgreSQL.")

    with tab2:
        c = st.columns(3)
        revenue = c[0].number_input("Base revenue", min_value=0.0, value=10000.0, step=500.0, key="ia_scenario_revenue")
        sh = c[1].number_input("Shares outstanding", min_value=0.0001, value=1000.0, key="ia_scenario_shares")
        nd = c[2].number_input("Net debt", value=0.0, step=100.0, key="ia_scenario_net_debt")
        scenarios = []
        for label, growth_default, margin_default, multiple_default in [
            ("Bear", -0.05, 0.15, 5.0), ("Base", 0.08, 0.20, 7.0), ("Bull", 0.15, 0.24, 9.0)
        ]:
            with st.expander(label + " case", expanded=(label == "Base")):
                c = st.columns(3)
                growth = c[0].number_input(label + " revenue growth", value=growth_default, step=0.01,
                                           format="%.3f", key="ia_growth_" + label.lower())
                margin = c[1].number_input(label + " EBITDA margin", value=margin_default, step=0.01,
                                           format="%.3f", key="ia_margin_" + label.lower())
                multiple = c[2].number_input(label + " EV/EBITDA", value=multiple_default, step=0.5,
                                             key="ia_multiple_" + label.lower())
                try:
                    result = analytics.scenario_valuation(revenue, growth, margin, multiple, sh, nd)
                    scenarios.append({"Scenario": label, "Growth": growth, "EBITDA margin": margin,
                                      "EV/EBITDA": multiple, **result})
                except Exception as e:
                    st.error(f"{label} scenario failed: {e}")
        if scenarios:
            scen = pd.DataFrame(scenarios).set_index("Scenario")
            st.dataframe(scen.style.format("{:,.2f}"), use_container_width=True)
            export(scen, "scenario_valuation", "scenario_valuation")
            if st.button("Save scenario analysis to workspace", key="ia_save_scenarios",
                         disabled=not bool(workspace.database_url())):
                config = {"base_revenue": revenue, "shares": sh, "net_debt": nd, "scenarios": scenarios}
                version = workspace.register_model("ev-ebitda-scenario", config) or "scenario-v1"
                workspace.save_analysis(ticker, "INVESTMENT_INTELLIGENCE", "MODEL_OUTPUT",
                                        {"assumptions": config, "results": scenarios}, version)
                st.success("Scenario analysis and model fingerprint saved to PostgreSQL.")

    with tab3:
        st.markdown("Upload CSV with columns `actual`, `forecast`, and optionally `model`. Include one matched observation per period.")
        uploaded = st.file_uploader("Forecast validation CSV", type=["csv"], key="ia_forecast_accuracy_upload")
        if uploaded:
            try:
                data = pd.read_csv(uploaded)
                if "model" in data.columns:
                    result = analytics.compare_models(data)
                    st.subheader("Out-of-sample model comparison")
                    st.dataframe(result, use_container_width=True, hide_index=True)
                    export(result, "model_comparison", "model_comparison")
                else:
                    result = analytics.forecast_accuracy(data)
                    st.json(result)
                st.caption("Accuracy metrics are only meaningful when forecasts are time-stamped and evaluated against genuinely unseen actual observations.")
            except Exception as e:
                st.error(f"Could not evaluate file: {e}")

def page_portfolio():
    st.title("Portfolio Intelligence")
    st.caption("Exposure, concentration, drawdown and transparent shock analysis. This page does not connect to brokerage accounts.")
    template=pd.DataFrame([{"ticker":"","market_value":0.0,"sector":"Unclassified"}])
    up=st.file_uploader("Upload portfolio positions CSV (ticker, market_value, optional sector)",type=["csv"],key="portfolio_positions")
    try:
        positions=pd.read_csv(up) if up else st.data_editor(template,num_rows="dynamic",use_container_width=True,key="positions_editor")
        if not positions.empty and positions["ticker"].astype(str).str.strip().ne("").any():
            positions=positions[positions["ticker"].astype(str).str.strip().ne("")]
            detail,sector,hhi=analytics.portfolio_exposure(positions)
            a,b,c=st.columns(3)
            a.metric("Portfolio market value",f"{pd.to_numeric(positions.market_value).sum():,.2f}")
            b.metric("Position count",len(positions))
            c.metric("Concentration HHI",f"{hhi:.4f}")
            st.subheader("Security exposure")
            st.dataframe(detail,use_container_width=True,hide_index=True)
            st.subheader("Sector allocation")
            st.dataframe(sector,use_container_width=True,hide_index=True)
            fig=go.Figure(go.Bar(x=sector["sector"],y=sector["weight_pct"],name="Weight %"))
            fig.update_layout(template="plotly_dark",title="Sector exposure (%)",height=320)
            st.plotly_chart(fig,use_container_width=True)
            st.subheader("Stress testing")
            shocks={}
            for sec in sector["sector"].astype(str).tolist():
                shocks[sec]=st.slider(f"{sec} shock (%)",-100,100,-15,key="shock_"+sec)
            stress=analytics.stress_test(positions,shocks)
            st.dataframe(stress,use_container_width=True,hide_index=True)
            total_pnl=stress["pnl_stress"].sum()
            st.metric("Scenario P&L",f"{total_pnl:,.2f}",f"{total_pnl/max(positions.market_value.sum(),1e-12)*100:.2f}%")
            st.subheader("Stress loss attribution by sector")
            sector_pnl=stress.groupby("sector",as_index=False)["pnl_stress"].sum().sort_values("pnl_stress")
            st.dataframe(sector_pnl,use_container_width=True,hide_index=True)
            export(stress,"portfolio_stress","portfolio_stress")
            if st.button("Save portfolio stress analysis",disabled=not bool(workspace.database_url())):
                workspace.save_analysis(ticker,"PORTFOLIO","USER_DEFINED_STRESS_SCENARIO",{"positions":stress.to_dict(orient="records"),"sector_attribution":sector_pnl.to_dict(orient="records")},"portfolio-stress-v1")
                st.success("Portfolio stress analysis saved to PostgreSQL.")
            hist=st.file_uploader("Optional historical daily returns CSV (date column + one column per ticker)",type=["csv"],key="portfolio_returns")
            if hist:
                try:
                    h=pd.read_csv(hist)
                    date_col=h.columns[0]; h=h.set_index(date_col)
                    dd,stats=analytics.drawdown_stats(h)
                    st.subheader("Historical drawdown (equal-weight proxy)")
                    st.line_chart(dd)
                    st.json(stats)
                    try:
                        wmap=detail.set_index("ticker")["weight_pct"].to_dict()
                        risk=analytics.risk_attribution(h,weights=wmap)
                        st.subheader("Covariance-based risk attribution")
                        st.dataframe(risk,use_container_width=True,hide_index=True)
                    except Exception as risk_error: st.warning(f"Risk attribution unavailable: {risk_error}")
                except Exception as e: st.error(f"Drawdown calculation failed: {e}")
            st.caption("Risk contribution is not represented as full covariance-based marginal contribution. Drawdown uses an equal-weight proxy unless portfolio weights are explicitly modelled in a future enhancement.")
        else: st.info("Enter or upload positions to calculate portfolio analytics.")
    except Exception as e: st.error(f"Portfolio input error: {e}")

def page_workspace():
    st.title("Permanent Research Workspace")
    st.caption("Neon branch bbg-lite-workspace · isolated bbg_lite schema · watchlist, thesis, document archive, analysis history and audit log.")
    if not workspace.database_url():
        st.warning("Permanent storage is not configured. Streamlit Cloud local files are ephemeral; do not rely on them as an archive.")
        st.markdown("Use the pooled connection string from Neon project `ai-equity-research-preview`, branch `bbg-lite-workspace` (not `production`). Configure it in Streamlit Cloud → App settings → Secrets:")
        st.code('[database]\nurl = "postgresql://USER:PASSWORD@HOST/DB?sslmode=require"',language="toml")
        st.markdown("Alternatively set the environment variable `DATABASE_URL`. Never commit credentials to GitHub.")
        return
    if st.button("Initialize / update workspace schema"):
        try: workspace.init_schema(); st.success("PostgreSQL workspace tables are ready.")
        except Exception as e: st.error(f"Database initialization failed: {e}")
    st.divider()
    with st.form("watchlist_form"):
        c=st.columns(2); wl_ticker=c[0].text_input("Ticker",value=ticker); note=c[1].text_input("Research note")
        if st.form_submit_button("Add / update watchlist"):
            try: workspace.add_watchlist(wl_ticker,note); st.success("Watchlist saved.")
            except Exception as e: st.error(str(e))
    with st.form("thesis_form"):
        th_ticker=st.text_input("Thesis ticker",value=ticker,key="th_ticker")
        th_title=st.text_input("Thesis title")
        th_text=st.text_area("Investment thesis",height=120)
        th_status=st.selectbox("Status",["DRAFT","UNDER REVIEW","APPROVED","REJECTED"])
        if st.form_submit_button("Save investment thesis"):
            try: workspace.add_thesis(th_ticker,th_title,th_text,th_status); st.success("Thesis saved.")
            except Exception as e: st.error(str(e))
    with st.expander("Permanent document archive"):
        doc=st.file_uploader("Upload research document",type=["pdf","docx","xlsx","csv","txt"],key="permanent_doc")
        doc_ticker=st.text_input("Document ticker (optional)",value=ticker,key="doc_ticker")
        if doc and st.button("Save document to PostgreSQL"):
            try: workspace.save_document(doc_ticker,doc.name,doc.type or "application/octet-stream",doc.getvalue()); st.success("Document stored in PostgreSQL BYTEA archive.")
            except Exception as e: st.error(str(e))
    try:
        watch=workspace.list_watchlist(); thesis=workspace.list_thesis()
        st.subheader("Saved watchlist")
        st.dataframe(pd.DataFrame(watch,columns=["Ticker","Note","Created at"]),use_container_width=True,hide_index=True)
        st.subheader("Investment thesis register")
        st.dataframe(pd.DataFrame(thesis,columns=["ID","Ticker","Title","Status","Created at"]),use_container_width=True,hide_index=True)
        st.subheader("Document archive index")
        docs=workspace.list_documents()
        st.dataframe(pd.DataFrame(docs,columns=["ID","Ticker","Filename","Content type","SHA-256","Bytes","Created at"]),use_container_width=True,hide_index=True)
        if docs:
            doc_ids=[row[0] for row in docs]
            selected_doc=st.selectbox("Select archived document ID",doc_ids)
            if st.button("Prepare document download"):
                stored=workspace.get_document(selected_doc)
                if stored:
                    st.download_button("Download archived document",stored[2],stored[0],stored[1] or "application/octet-stream",key="download_archived_doc")
        st.subheader("Analysis history")
        analyses=workspace.list_analyses()
        st.dataframe(pd.DataFrame(analyses,columns=["ID","Ticker","Module","Classification","Model version","Created at"]),use_container_width=True,hide_index=True)
        st.subheader("Model version registry")
        versions=workspace.list_model_versions()
        st.dataframe(pd.DataFrame(versions,columns=["Model","Version hash","Configuration","Created at"]),use_container_width=True,hide_index=True)
        audit=workspace.recent_audit()
        st.subheader("Audit trail")
        st.dataframe(pd.DataFrame(audit,columns=["Actor","Action","Entity","Details","Created at"]),use_container_width=True,hide_index=True)
    except Exception as e: st.info("Initialize schema first, then refresh this page. "+str(e))

def page_reporting():
    st.title("Institutional Reporting & Model Governance")
    st.caption("Executive report generation, spreadsheet export, model version fingerprints and audit-ready disclosure.")
    title=st.text_input("Report title",value="Institutional Equity Research")
    report_ticker=st.text_input("Security / portfolio",value=ticker,key="report_ticker")
    summary=st.text_area("Executive summary",height=160,placeholder="Summarize thesis, valuation, key risks and catalysts...")
    findings=st.text_area("Key findings (one per line)",height=100)
    metrics_text=st.text_area("Selected metrics (one key=value per line)",height=100,placeholder="Last price=...\nFair value=...\nUpside=...")
    metrics={}
    for row in metrics_text.splitlines():
        if "=" in row:
            k,v=row.split("=",1); metrics[k.strip()]=v.strip()
    points=[x.strip() for x in findings.splitlines() if x.strip()]
    if st.button("Generate institutional PDF"):
        try:
            pdf=reporting.executive_pdf(title,report_ticker,summary,points,metrics)
            st.download_button("Download PDF report",pdf,"bbg_lite_institutional_report.pdf","application/pdf",key="download_institutional_pdf")
            st.success("PDF generated. Review source provenance and assumptions before distribution.")
            if workspace.database_url():
                digest=workspace.register_model("bbg-lite-report-template",{"template":"executive-pdf-v1","title":title})
                workspace.save_analysis(report_ticker,"INSTITUTIONAL_REPORT","HUMAN_REVIEW_REQUIRED",{"title":title,"summary":summary,"key_points":points,"metrics":metrics},digest or "report-v1")
        except Exception as e: st.error(f"Report generation failed: {e}")
    if metrics:
        mdf=pd.DataFrame([{"Metric":k,"Value":v} for k,v in metrics.items()])
        export(mdf,"institutional_report_metrics","report_metrics")
    st.info("This PDF template is an executive-summary shell. It does not automatically certify source data or reproduce every engine calculation; report provenance must be attached and reviewed.")

{"HOME": page_home, "DQ": page_quality, "IA": page_investment, "PI": page_portfolio, "WS": page_workspace, "IR": page_reporting, "ECST": page_ecst, "ECFC": page_ecfc, "GLCO": page_glco, "CPFC": page_cpfc, "FA": page_fa, "DS": page_ds, "MODL": page_modl, "RV": page_rv, "EQRV": page_eqrv}[ss.func]()