import datetime as dt
import numpy as np, pandas as pd, streamlit as st
import plotly.graph_objects as go, plotly.express as px
import data, uni, charts
from ui import kpi, show, fmt, warn, dark, UP, DN

def _quad(x, y): return "Memimpin" if x >= 100 and y >= 100 else "Membaik" if x < 100 and y >= 100 else "Melemah" if x >= 100 else "Tertinggal"
QC = {"Memimpin": UP, "Membaik": "#5b8def", "Melemah": "#f5c542", "Tertinggal": DN}

def _rrg(cl, b, gm, nm):
    a1, a3 = st.columns([1.3, 3]); mode = a1.radio("Interval", ["Mingguan", "Harian"], horizontal=True, key=f"rm{nm}"); tail = a3.slider("Ekor (periode)", 2, 16, 8, key=f"rt{nm}")
    wk = mode == "Mingguan"; L = 10 if wk else 20; res = {}
    for n, tk in gm.items():
        s = data.composite(cl, tk)
        if s is None or len(s) < 80: continue
        rs = (s / b.reindex(s.index).ffill()).dropna()
        if wk: rs = rs.resample("W-FRI").last().dropna()
        rsr = 100 * rs / rs.rolling(L).mean(); rsm = 100 * rsr / rsr.rolling(L).mean(); d = pd.DataFrame({"x": rsr, "y": rsm}).dropna().tail(tail)
        if len(d): res[n] = d
    if not res: warn(); return
    xs = np.concatenate([d.x.values for d in res.values()]); ys = np.concatenate([d.y.values for d in res.values()]); x0, x1 = min(xs.min(), 99) - .5, max(xs.max(), 101) + .5; y0, y1 = min(ys.min(), 99) - .5, max(ys.max(), 101) + .5
    f = go.Figure()
    for q, (a, b_, c, d_) in {"Memimpin": (100, x1, 100, y1), "Membaik": (x0, 100, 100, y1), "Melemah": (100, x1, y0, 100), "Tertinggal": (x0, 100, y0, 100)}.items():
        f.add_shape(type="rect", x0=a, x1=b_, y0=c, y1=d_, fillcolor=QC[q], opacity=.08, line_width=0); f.add_annotation(x=(a + b_) / 2, y=d_ if c >= 100 else c, text=q.upper(), showarrow=False, font=dict(color=QC[q], size=12), yanchor="top" if c >= 100 else "bottom")
    rows = []
    for n, d in res.items():
        q = _quad(d.x.iloc[-1], d.y.iloc[-1]); rows.append({"Simbol": n, "Kuadran": q, "RS Ratio": round(d.x.iloc[-1], 1), "RS Mom.": round(d.y.iloc[-1], 1)})
        f.add_trace(go.Scatter(x=d.x, y=d.y, mode="lines+markers", line=dict(color=QC[q], width=1.2), marker=dict(size=[4] * (len(d) - 1) + [11], color=QC[q]), name=n, showlegend=False, hovertext=n))
        f.add_annotation(x=d.x.iloc[-1], y=d.y.iloc[-1], text=n, showarrow=False, yshift=12, font=dict(size=11))
    f.add_hline(y=100, line_width=.6); f.add_vline(x=100, line_width=.6); f.update_layout(xaxis_title="Kekuatan relatif (RS Ratio) →", yaxis_title="Momentum relatif ↑", xaxis_range=[x0, x1], yaxis_range=[y0, y1])
    c1, c2 = st.columns([2.3, 1]); c1.plotly_chart(dark(f, 640), width="stretch", key=f"rr{nm}"); T = pd.DataFrame(rows); cnt = T.Kuadran.value_counts()
    with c2: st.markdown("**Posisi** — " + " · ".join(f"<span style='color:{QC[q]}'>{q} {int(cnt.get(q, 0))}</span>" for q in QC), unsafe_allow_html=True); show(T.sort_values("Kuadran"), h=560)

def rotasi(DF):
    C = data.CL()
    if not C: warn(); return
    cl = C["Close"]
    if "^JKSE" not in cl.columns: warn("IHSG tidak tersedia."); return
    b = cl["^JKSE"].dropna(); t = st.tabs(["Pasar (sektor)", "Grup usaha", "Tema"]); th = {k: v for cat in uni.THEMES.values() for k, v in cat.items()}
    for tab, gm, nm in ((t[0], {s: list(g.Kode) for s, g in DF.groupby("Sektor")}, "s"), (t[1], uni.GROUPS, "g"), (t[2], th, "t")):
        with tab: _rrg(cl, b, gm, nm)

SEKH = {"DNET": "Keuangan", "BDMN": "Keuangan", "BINA": "Keuangan", "BTPN": "Keuangan", "BREN": "Infrastruktur", "CDIA": "Infrastruktur", "MORA": "Infrastruktur", "HMSP": "Barang Konsumen Primer", "PGUN": "Barang Konsumen Primer", "MPRO": "Properti", "PANI": "Properti"}
def hsc(DF):
    C = data.CL()
    if not C: warn(); return
    cl, V = C["Close"], C["Volume"]
    if "^JKSE" not in cl.columns: warn(); return
    b = cl["^JKSE"].dropna(); s = data.composite(cl, uni.HSC)
    if s is None: warn(); return
    t = st.tabs(["Ringkasan", "Sinyal", "Kandidat", "Anggota"]); cap = DF.set_index("Kode")["Kap (T)"].to_dict()
    with t[0]:
        rg = st.radio("Rentang", ["1M", "3M", "6M", "YTD", "1Y"], index=3, horizontal=True, key="hrg"); end = s.index[-1]
        st0 = pd.Timestamp(end.year, 1, 1) if rg == "YTD" else end - pd.DateOffset(months={"1M": 1, "3M": 3, "6M": 6, "1Y": 12}[rg]); h = s[s.index >= st0]; i = b.reindex(h.index).ffill().dropna(); h = h.reindex(i.index)
        hr, ir = (h.iloc[-1] / h.iloc[0] - 1) * 100, (i.iloc[-1] / i.iloc[0] - 1) * 100; stt = data.stats(h, i); c = st.columns(4)
        kpi(c[0], "Selisih vs IHSG", f"{hr - ir:+.1f} pp", f"HSC {hr:+.1f}% · IHSG {ir:+.1f}%"); kpi(c[1], "Volatilitas", f"{stt['vol']:.1f}%"); kpi(c[2], "Penurunan maks", f"{stt['mdd']:.1f}%"); kpi(c[3], "Beta vs IHSG", f"{stt['beta']:.2f}", f"Korelasi {stt['korelasi']:.2f}")
        f = go.Figure([go.Scatter(x=h.index, y=h / h.iloc[0] * 100, name="HSC (sama bobot)", line=dict(color="#5b8def")), go.Scatter(x=i.index, y=i / i.iloc[0] * 100, name="IHSG", line=dict(color="#ff9f43", dash="dash"))]); st.plotly_chart(dark(f, 360, title="Indeks HSC vs IHSG"), width="stretch", key="hsc1")
        jk = [x for x in cl.columns if x.endswith(".JK")]; tv = (cl[jk] * V[jk]).dropna(how="all").tail(250); mem = [f"{k}.JK" for k in uni.HSC if f"{k}.JK" in tv.columns]; sh = (tv[mem].sum(axis=1) / tv.sum(axis=1) * 100)
        st.plotly_chart(dark(go.Figure(go.Scatter(x=sh.index, y=sh.values, fill="tozeroy", line=dict(color=UP))), 240, title=f"Porsi nilai transaksi HSC terhadap saham pantauan (kini {sh.iloc[-1]:.1f}%)"), width="stretch", key="hsc2")
        rows = [(SEKH.get(k, "Lainnya"), k, float(cl[f"{k}.JK"].dropna().iloc[-1]), data.rets(cl[f"{k}.JK"])["1D %"], float(cap.get(k, 15.0))) for k in uni.HSC if f"{k}.JK" in cl.columns]
        if rows: st.plotly_chart(charts.tm([r for r in rows if r[3] == r[3]], 8), width="stretch", key="hsc3")
    rr = []
    for k in uni.HSC:
        t_ = f"{k}.JK"
        if t_ not in cl.columns: continue
        x = cl[t_].dropna(); v = V[t_].dropna()
        if len(x) < 60: continue
        r = data.rets(x); tvv = float((x * v.reindex(x.index)).tail(20).mean() / 1e6)
        rr.append({"Kode": k, "Sektor": SEKH.get(k), "Harga": float(x.iloc[-1]), "1D %": r["1D %"], "1M %": r["1M %"], "YTD %": r["YTD %"], "RSI14": round(float(charts.rsi(x).iloc[-1]), 1), "Vol vs rata-rata 20h": round(float(v.iloc[-1] / max(v.tail(20).mean(), 1)), 2), "Nilai (Rp M/hari)": round(tvv, 1), "Status": "Aktif" if tvv > 5 else "Tipis"})
    A = pd.DataFrame(rr)
    with t[1]: show(A[["Kode", "RSI14", "Vol vs rata-rata 20h", "1D %", "1M %"]], pct=["1D %", "1M %"]); st.caption("Sinyal: RSI ekstrem dan lonjakan volume.")
    with t[2]:
        cand = []
        for k in uni.UNIV:
            t_ = f"{k}.JK"
            if t_ not in cl.columns or k in uni.HSC: continue
            x = cl[t_].dropna(); v = V[t_].dropna()
            if len(x) > 70: cand.append({"Kode": k, "Momentum 3M %": (x.iloc[-1] / x.iloc[-64] - 1) * 100, "Lonjakan volume": round(float(v.tail(5).mean() / max(v.tail(60).mean(), 1)), 2), "Nilai (Rp M/hari)": round(float((x * v.reindex(x.index)).tail(20).mean() / 1e6), 1)})
        show(pd.DataFrame(cand).sort_values("Lonjakan volume", ascending=False).head(15), pct=["Momentum 3M %"]); st.caption("Kandidat = proxy (lonjakan volume + momentum); data free float resmi tidak tersedia gratis.")
    with t[3]: show(A, pct=["1D %", "1M %", "YTD %"])

def kuant(DF):
    C = data.CL()
    if not C: warn(); return
    F = data.fund(tuple(f"{k}.JK" for k in uni.SCR)); cl = C["Close"]; sk = DF.set_index("Kode").Sektor.to_dict(); sk.update(uni.SEKX); rows = []
    for k in uni.SCR:
        t_ = f"{k}.JK"; f = F.get(t_)
        if t_ not in cl.columns or not f or not f[0]: continue
        x = cl[t_].dropna()
        if len(x) < 70: continue
        rows.append({"Kode": k, "Sektor": sk.get(k, "Lainnya"), "P/B": float(f[0]), "Kap": float(f[2] or 1), "Momentum 3M %": float((x.iloc[-1] / x.iloc[-64] - 1) * 100)})
    d = pd.DataFrame(rows)
    if d.empty: warn("Data fundamental tidak tersedia."); return
    d["Selisih vs sektor %"] = (d["P/B"] / d.groupby("Sektor")["P/B"].transform("median") - 1) * 100
    d["Zona"] = ["Fundamental Membaik" if y <= 0 and x > 0 else "Nilai Tertekan" if y <= 0 else "Premium Bertumbuh" if x > 0 else "Valuasi Rentan" for x, y in zip(d["Momentum 3M %"], d["Selisih vs sektor %"])]
    t = st.tabs(["Peta nilai kuantamental", "Semua saham", "Ringkasan", "Kelompok"]); c = st.columns(4)
    with t[0]:
        kpi(c[0], "Di pasar", str(len(uni.SCR))); kpi(c[1], "Dibandingkan", str(len(d))); kpi(c[2], "Fundamental membaik", str(int((d.Zona == "Fundamental Membaik").sum()))); kpi(c[3], "Valuasi rentan", str(int((d.Zona == "Valuasi Rentan").sum())))
        f = px.scatter(d, x="Momentum 3M %", y="Selisih vs sektor %", size="Kap", color="Zona", hover_name="Kode", text="Kode", size_max=34, color_discrete_map={"Fundamental Membaik": "#2ee6a6", "Nilai Tertekan": "#f5c542", "Premium Bertumbuh": "#ff9f43", "Valuasi Rentan": "#ff4d5e"})
        f.add_hline(y=0, line_dash="dot"); f.add_vline(x=0, line_dash="dot"); f.update_traces(textposition="top center", textfont_size=11); a, b = st.columns([2.3, 1]); a.plotly_chart(dark(f, 620), width="stretch", key="kq1")
        with b: show(d.sort_values("Selisih vs sektor %")[["Kode", "P/B", "Selisih vs sektor %", "Momentum 3M %"]].round(2), h=560)
        st.caption("Proxy: sumbu-x = momentum harga 3 bulan (pengganti perubahan nilai wajar); sumbu-y = P/B relatif terhadap median sektor (murah di bawah). Bukan ramalan.")
    with t[1]: show(d.round(2), pct=["Momentum 3M %"])
    with t[2]: st.plotly_chart(dark(px.bar(d.Zona.value_counts(), title="Jumlah saham per zona"), 340), width="stretch", key="kq2")
    with t[3]: g = d.groupby("Sektor").agg(Saham=("Kode", "count"), PB_median=("P/B", "median"), Momentum=("Momentum 3M %", "mean")).reset_index(); show(g.round(2), pct=["Momentum"])

HID = {"BBRI", "BMRI", "TLKM", "ASII", "UNTR", "ADRO", "PTBA", "ITMG", "BYAN", "HMSP", "ICBP", "INDF", "PGAS", "SMGR", "JSMR", "KLBF", "BBCA", "GGRM", "UNVR", "AKRA"}
def _divtab():
    C = data.CL(); tk = tuple(f"{k}.JK" for k in uni.DIVU); D = data.divs(tk)
    if not C or not D: return None, None
    cl = C["Close"]; b = cl["^JKSE"].dropna(); F = data.fund(tk); now = cl.index[-1]; rows = []
    for k in uni.DIVU:
        t = f"{k}.JK"; s = D.get(t)
        if s is None or len(s) == 0 or t not in cl.columns: continue
        x = cl[t].dropna(); p = float(x.iloc[-1]); y12 = float(s[s.index > now - pd.Timedelta(days=365)].sum()) / p * 100; yr = s.groupby(s.index.year).sum(); full = yr[yr.index < now.year]; v = list(full.values); yrs = 0
        for i in range(len(v) - 1, 0, -1):
            if v[i] >= v[i - 1] * .98: yrs += 1
            else: break
        cut = len(v) >= 2 and v[-1] < v[-2] * .8; avg3 = float(full.tail(3).mean()) / p * 100 if len(full) else np.nan; pr = (F.get(t) or (None,) * 4)[3]; cov = 1 / pr if pr and pr > 0 else np.nan
        r1 = (p / float(x.iloc[-253]) - 1) * 100 if len(x) > 253 else np.nan; rb = (b.iloc[-1] / b.iloc[-253] - 1) * 100 if len(b) > 253 else np.nan; lab = "Berisiko" if cut else "Kuat" if yrs >= 5 and y12 >= 2 else "Waspada"
        rows.append({"Saham": k, "Label": lab + (" · HIDIV20" if k in HID else ""), "Balik modal (thn)": round(100 / y12, 1) if y12 > 0 else np.nan, "Yield 12 bln %": round(y12, 1), "Tahun tanpa potongan": yrs, "Cakupan laba (x)": round(cov, 1) if cov == cov else np.nan, "vs IHSG (pp)": round(r1 - rb, 1) if r1 == r1 and rb == rb else np.nan, "Rata-rata yield 3 th %": round(avg3, 1) if avg3 == avg3 else np.nan, "Harga": p})
    return (pd.DataFrame(rows).sort_values("Balik modal (thn)") if rows else None), D

def dividen(DF):
    st.subheader("Investasi Dividen"); d, D = _divtab()
    if d is None: warn(); return
    t = st.tabs(["Pendapatan", "Tangga", "Kalender", "Taktik"])
    with t[0]: y = st.slider("Yield 12 bln minimum (%)", 0.0, 25.0, 3.0); show(d[d["Yield 12 bln %"] >= y].drop(columns="Harga"), h=520)
    with t[1]:
        a, b = st.columns(2); m = a.number_input("Modal (Rp)", 1e6, 1e11, 1e8, 1e6); n = int(b.slider("Jumlah saham", 3, 10, 5)); s = d[d["Yield 12 bln %"] > 0].sort_values("Yield 12 bln %", ascending=False).head(n).copy(); s["Alokasi (Rp)"] = m / n; s["Dividen/thn (Rp)"] = s["Alokasi (Rp)"] * s["Yield 12 bln %"] / 100
        s["Bulan bayar"] = [", ".join(str(x) for x in sorted(set(D[f"{k}.JK"][D[f"{k}.JK"].index > D[f"{k}.JK"].index[-1] - pd.Timedelta(days=365)].index.month))) for k in s.Saham]; show(s[["Saham", "Yield 12 bln %", "Alokasi (Rp)", "Dividen/thn (Rp)", "Bulan bayar"]]); st.metric("Estimasi dividen/tahun", "Rp " + fmt(float(s["Dividen/thn (Rp)"].sum()), 0))
    with t[2]:
        M = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]; rows = []
        for k in d.Saham:
            s_ = D[f"{k}.JK"]; ms = set(s_[s_.index > s_.index[-1] - pd.Timedelta(days=730)].index.month); rows.append({"Saham": k, **{M[i - 1]: ("●" if i in ms else "") for i in range(1, 13)}})
        show(pd.DataFrame(rows), h=520); st.caption("Perkiraan bulan berdasarkan pola pembayaran 2 tahun terakhir.")
    with t[3]: st.markdown("- **Tangga dividen**: sebar saham dengan bulan bayar berbeda.\n- **Kualitas dulu**: pilih label *Kuat* (≥5 tahun tanpa potongan).\n- **Waspadai yield terlalu tinggi** dengan cakupan laba <1×.\n- **Reinvestasi** (DRIP) untuk mempercepat balik modal.")

def _cut(s, rg):
    end = s.index[-1]; return s[s.index >= (pd.Timestamp(end.year, 1, 1) if rg == "YTD" else end - pd.DateOffset(months={"1M": 1, "6M": 6, "1Y": 12, "2Y": 24, "5Y": 60}[rg]))]

def _gv(DF, items, cats, title, key):
    C = data.CL()
    if not C: warn(); return
    cl = C["Close"]
    if "^JKSE" not in cl.columns: warn(); return
    b = cl["^JKSE"].dropna(); cap = DF.set_index("Kode")["Kap (T)"].to_dict(); nm = DF.set_index("Kode").Nama.to_dict(); comp = {}
    for n, tk in items.items():
        s = data.composite(cl, tk)
        if s is not None and len(s) > 30: comp[n] = s
    if not comp: warn(); return
    T = pd.DataFrame([{title: n, "Kategori": cats.get(n, ""), "1D %": data.rets(s)["1D %"], "Anggota": len(items[n])} for n, s in comp.items()]).sort_values("1D %", ascending=False)
    if st.radio("Tampilan", ["Tabel", "Heatmap"], horizontal=True, key=f"{key}v") == "Heatmap": st.plotly_chart(charts.tm([(cats.get(n, title) or title, n, float(s.iloc[-1]), data.rets(s)["1D %"], 10.0) for n, s in comp.items() if data.rets(s)["1D %"] == data.rets(s)["1D %"]], 4), width="stretch", key=f"{key}h"); return
    a, m, c = st.columns([1.1, 1.3, 1.7])
    with a: show(T[[title, "1D %", "Anggota"]], pct=["1D %"], h=480); sel = st.selectbox(title, list(T[title]), key=f"{key}s")
    with m:
        rows = []
        for k in items[sel]:
            if f"{k}.JK" in cl.columns:
                x = cl[f"{k}.JK"].dropna()
                if len(x) > 3: r = data.rets(x); rows.append({"Kode": k, "Nama": nm.get(k, ""), "Kap (T)": cap.get(k, np.nan), "1D %": r["1D %"], "1Y %": r["1Y %"]})
        M = pd.DataFrame(rows)
        if len(M): M["Bobot %"] = (M["Kap (T)"].fillna(M["Kap (T)"].median() if M["Kap (T)"].notna().any() else 1) / M["Kap (T)"].fillna(M["Kap (T)"].median() if M["Kap (T)"].notna().any() else 1).sum() * 100).round(1); show(M[["Kode", "Nama", "Bobot %", "1D %", "1Y %"]], pct=["1D %", "1Y %"], h=480)
    with c:
        rg = st.radio("Rentang", ["1M", "6M", "1Y", "YTD", "2Y", "5Y"], index=2, horizontal=True, key=f"{key}r"); cmp = st.multiselect("Bandingkan", [x for x in comp if x != sel], key=f"{key}c"); s = _cut(comp[sel], rg); i = b.reindex(s.index).ffill().dropna(); s = s.reindex(i.index)
        f = go.Figure([go.Scatter(x=s.index, y=(s / s.iloc[0] - 1) * 100, name=sel, line=dict(color="#5b8def", width=2)), go.Scatter(x=i.index, y=(i / i.iloc[0] - 1) * 100, name="IHSG", line=dict(color="#8d9199", dash="dot"))])
        for o in cmp: z = _cut(comp[o], rg); f.add_trace(go.Scatter(x=z.index, y=(z / z.iloc[0] - 1) * 100, name=o))
        st.plotly_chart(dark(f, 330, title="Imbal hasil vs IHSG (%)"), width="stretch", key=f"{key}f"); sr, ir = (s.iloc[-1] / s.iloc[0] - 1) * 100, (i.iloc[-1] / i.iloc[0] - 1) * 100; stt = data.stats(s, i)
        k = st.columns(3); kpi(k[0], sel[:18], f"{sr:+.1f}%"); kpi(k[1], "IHSG", f"{ir:+.1f}%"); kpi(k[2], "Kelebihan", f"{sr - ir:+.1f} pp")
        show(pd.DataFrame([{"Korelasi": stt["korelasi"], "Beta": stt["beta"], "Hari unggul vs IHSG %": stt["unggul"], "Drawdown maks %": stt["mdd"], "Vol tahunan %": stt["vol"]}]).round(2))

def tema(DF):
    st.subheader("Tema"); items = {k: v for cat in uni.THEMES.values() for k, v in cat.items()}; cats = {k: c for c, d in uni.THEMES.items() for k in d}; _gv(DF, items, cats, "Tema", "tm")
def grup(DF): st.subheader("Grup usaha"); _gv(DF, uni.GROUPS, {}, "Grup", "gp")

def screener(DF):
    st.subheader("Screener saham"); C = data.CL()
    if not C: warn(); show(DF); return
    RS = {"(tanpa resep)": "", "Bank P/B murah": "bank murah", "Oversold (RSI<30)": "oversold", "Dividen tinggi (>5%)": "dividen", "Diskon dalam VWAP": "diskon", "Golden cross 5 hari": "golden", "Tren naik": "tren naik"}
    st.session_state.setdefault("q", "bank murah"); a1, a2, a3 = st.columns([1, 3, 1]); a1.selectbox("Resep", list(RS), key="resep", on_change=lambda: st.session_state.update(q=RS[st.session_state.resep]))
    q = a2.text_input("Minta daftar saham", key="q", help="Kata kunci: bank, murah, dividen, diskon, oversold, golden, tren naik"); sv = st.session_state.setdefault("saved", [])
    if a3.button("💾 Simpan layar"): sv.append(q)
    if sv: st.caption("Layar tersimpan: " + " | ".join(sv))
    F = data.fund(tuple(f"{k}.JK" for k in uni.SCR)); cl, H, L, V = C["Close"], C["High"], C["Low"], C["Volume"]; sk = DF.set_index("Kode").Sektor.to_dict(); sk.update(uni.SEKX); rows = []
    for t in [f"{k}.JK" for k in uni.SCR]:
        if t not in cl.columns: continue
        c = cl[t].dropna()
        if len(c) < 60: continue
        k = t[:-3]; m50, m200 = c.rolling(50).mean(), c.rolling(200).mean(); s50, s200 = m50.iloc[-1], m200.iloc[-1]; qm = c.index.to_period("Q") == c.index[-1].to_period("Q")
        tp = ((H[t] + L[t] + cl[t]) / 3).reindex(c.index)[qm]; vv = V[t].reindex(c.index)[qm]; qv = (tp * vv).sum() / max(vv.sum(), 1); sd = tp.std() if len(tp) > 2 else 0; p = c.iloc[-1]; f = F.get(t, (None, None, None, None))
        rows.append({"Kode": k, "Sektor": sk.get(k, "Lainnya"), "Harga": p, "Ubah %": round((p / c.iloc[-2] - 1) * 100, 2), "VWAP kuartal": "Diskon dalam" if p < qv - sd else "Diskon" if p < qv else "Premium" if p > qv + sd else "Wajar",
            "Tren": "Tren naik" if p > s50 > s200 else "Tren turun" if p < s50 < s200 else "Menyamping", "RSI14": round(charts.rsi(c).iloc[-1], 1), "vs SMA50 %": round((p / s50 - 1) * 100, 1), "vs SMA200 %": round((p / s200 - 1) * 100, 1) if s200 == s200 else None,
            "P/B": f[0], "DY %": round(f[1], 1) if f[1] is not None else None, "Kap (T)": round(f[2], 1) if f[2] else None, "Nilai (Rp M/hari)": round((c * V[t].reindex(c.index)).tail(20).mean() / 1e6, 1), "GC 5h": bool(((m50 > m200) & (m50.shift(5) <= m200.shift(5))).iloc[-1])})
    d = pd.DataFrame(rows); ql = q.lower(); liq = st.slider("Nilai transaksi ≥ Rp (M/hari)", 0.0, 200.0, 1.0)
    if "bank" in ql: d = d[d.Sektor == "Keuangan"]
    if "murah" in ql: d = d[d["P/B"].fillna(99) < 1.5]
    if "dividen" in ql: d = d[d["DY %"].fillna(0) > 5]
    if "diskon" in ql: d = d[d["VWAP kuartal"].str.contains("Diskon")]
    if "oversold" in ql: d = d[d.RSI14 < 30]
    if "tren naik" in ql: d = d[d.Tren == "Tren naik"]
    if "golden" in ql: d = d[d["GC 5h"]]
    d = d[d["Nilai (Rp M/hari)"] >= liq]; st.caption(f"{len(d)} hasil · data live Yahoo Finance · aliran asing tidak tersedia di feed gratis"); cols = st.multiselect("Kolom", list(d.columns), list(d.columns)); d = d.sort_values("vs SMA50 %")
    show(d[cols], pct=[c for c in ["Ubah %", "vs SMA50 %", "vs SMA200 %"] if c in cols], h=520); st.download_button("Unduh CSV", d.to_csv(index=False), "screener.csv")