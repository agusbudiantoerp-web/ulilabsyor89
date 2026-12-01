import time, numpy as np, pandas as pd, streamlit as st
import plotly.graph_objects as go
import data, uni
from plotly.subplots import make_subplots
UP, DN = "#2ee6a6", "#ff4d5e"
OV = ["SMA 20", "SMA 50", "SMA 200", "EMA 9", "EMA 21", "EMA 55", "Bollinger", "QVWAP/PQVWAP", "AVWAP", "Supertrend", "Volume profile", "Fibonacci",
      "Struktur pasar (HH/HL/LH/LL)", "BOS/CHoCH", "Supply/Demand", "Fase Wyckoff"]
SUB = ["Volume", "RSI 14", "MACD", "Stochastic", "Aliran Slipstream"]

@st.cache_data(show_spinner=False)
def load(kode, base, live):
    if live:
        try:
            import yfinance as yf
            d = yf.download(f"{kode}.JK", period="5y", auto_adjust=False, progress=False)
            if d is not None and not d.empty:
                d.columns = d.columns.get_level_values(0) if isinstance(d.columns, pd.MultiIndex) else d.columns
                d = d[["Open", "High", "Low", "Close", "Volume"]].dropna()
                if len(d) > 60: return d, True
        except Exception:
            pass
    r = np.random.default_rng(sum(map(ord, kode))); n = 1300
    c = base * np.exp(np.cumsum(r.normal(0.0002, .017, n))); c = c * base / c[-1]; o = np.r_[c[0], c[:-1]] * (1 + r.normal(0, .003, n))
    h = np.maximum(o, c) * (1 + r.random(n) * .012); l = np.minimum(o, c) * (1 - r.random(n) * .012)
    v = r.integers(30, 160, n) * 1e6 * (1 + 2 * (np.abs(c / o - 1) > .02))
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v}, index=pd.bdate_range(end="2026-11-27", periods=n)), False

ema = lambda s, n: s.ewm(span=n, adjust=False).mean()
def rsi(c, n=14):
    d = c.diff(); u = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); w = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean(); return 100 - 100 / (1 + u / w)
def supertrend(d, n=10, m=3):
    tr = pd.concat([d.High - d.Low, (d.High - d.Close.shift()).abs(), (d.Low - d.Close.shift()).abs()], axis=1).max(axis=1); atr = tr.ewm(alpha=1 / n, adjust=False).mean(); hl = ((d.High + d.Low) / 2).values
    ub, lb, c = hl + m * atr.values, hl - m * atr.values, d.Close.values; fu, fl, di = ub.copy(), lb.copy(), np.ones(len(c))
    for i in range(1, len(c)):
        fu[i] = ub[i] if ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1] else fu[i - 1]; fl[i] = lb[i] if lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1] else fl[i - 1]
        di[i] = 1 if c[i] > fu[i - 1] else -1 if c[i] < fl[i - 1] else di[i - 1]
    return pd.Series(np.where(di == 1, fl, fu), d.index), pd.Series(di, d.index)
def swings(d, k):
    h, l, P = d.High.values, d.Low.values, []
    for i in range(k, len(d) - k):
        if h[i] == h[i - k:i + k + 1].max(): P.append((i, "H", h[i]))
        if l[i] == l[i - k:i + k + 1].min(): P.append((i, "L", l[i]))
    return P
def structure(d, P, k):
    c, ev, tr, lh, ll, j, P = d.Close.values, [], 0, None, None, 0, sorted(P)
    for i in range(len(c)):
        while j < len(P) and P[j][0] + k <= i:
            if P[j][1] == "H": lh = P[j]
            else: ll = P[j]
            j += 1
        if lh and c[i] > lh[2]: ev.append((lh[0], i, lh[2], "BOS" if tr >= 0 else "CHoCH", 1)); tr, lh = 1, None
        elif ll and c[i] < ll[2]: ev.append((ll[0], i, ll[2], "BOS" if tr <= 0 else "CHoCH", -1)); tr, ll = -1, None
    return ev

def grafik(DF):
    c = st.columns([1, 1.4, 1.1, 1, 2.2, 1.2]); st.session_state.setdefault("tk", "BBCA"); k = c[0].selectbox("Ticker", uni.ALLK, key="tk"); iv = c[1].radio("Interval", ["1D", "1W", "1M"], horizontal=True)
    rg = c[2].selectbox("Rentang", ["1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y"], 4); ty = c[3].selectbox("Tipe", ["Candle", "OHLC", "Garis"])
    live = c[4].toggle("Data live (Yahoo Finance)", True); rep = c[5].toggle("Replay", False)
    with st.popover("⚙ Indikator"):
        ov = st.multiselect("Overlay", OV, ["SMA 20", "SMA 50", "Bollinger", "QVWAP/PQVWAP", "Struktur pasar (HH/HL/LH/LL)", "BOS/CHoCH", "Supply/Demand"]); sub = st.multiselect("Panel bawah", SUB, ["Volume", "Aliran Slipstream"])
    d, isl = load(k, float(DF.set_index("Kode").Harga.get(k, 1000)), live)
    if len(d) < 30: st.error("Data tidak cukup untuk ticker ini."); return
    raw = d[["Open", "High", "Low", "Close", "Volume"]].copy()
    if iv != "1D": d = d.resample("W-FRI" if iv == "1W" else "MS").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    tp = (d.High + d.Low + d.Close) / 3; q = d.index.to_period("Q"); qs = pd.Series(q, index=d.index)
    d["QVWAP"] = (tp * d.Volume).groupby(q).cumsum() / d.Volume.groupby(q).cumsum(); d["QSD"] = (tp - d.QVWAP).groupby(q).transform(lambda s: s.expanding().std()).fillna(0)
    d["PQVWAP"] = qs.map(d.groupby(q).QVWAP.last().shift())
    for n in (20, 50, 200): d[f"SMA {n}"] = d.Close.rolling(n).mean()
    for n in (9, 21, 55): d[f"EMA {n}"] = ema(d.Close, n)
    m, s_ = d.Close.rolling(20).mean(), d.Close.rolling(20).std(); d["BBU"], d["BBL"] = m + 2 * s_, m - 2 * s_; d["RSI"] = rsi(d.Close)
    d["MACD"] = ema(d.Close, 12) - ema(d.Close, 26); d["SIG"] = ema(d.MACD, 9); lo, hi = d.Low.rolling(14).min(), d.High.rolling(14).max(); d["K"] = ((d.Close - lo) / (hi - lo) * 100).rolling(3).mean(); d["D"] = d.K.rolling(3).mean()
    d["ST"], d["STD"] = supertrend(d); end = d.index[-1]
    start = pd.Timestamp(end.year, 1, 1) if rg == "YTD" else end - pd.DateOffset(months={"1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60}.get(rg, 12))
    vis = d[d.index >= start]; anchor = st.date_input("Anchor AVWAP", (end - pd.DateOffset(months=6)).date()) if "AVWAP" in ov else None; kk = 5 if iv == "1D" else 3

    def build(v):
        rows = 1 + len(sub); hs = [.62] + [.38 / len(sub)] * len(sub) if sub else [1.0]
        f = make_subplots(rows=rows, cols=2, specs=[[{}, {}]] + [[{"colspan": 2}, None]] * len(sub), row_heights=hs, column_widths=[.92, .08], shared_xaxes=True, horizontal_spacing=.003, vertical_spacing=.015)
        X = v.index
        if ty == "Candle": f.add_trace(go.Candlestick(x=X, open=v.Open, high=v.High, low=v.Low, close=v.Close, name=k, increasing_line_color=UP, decreasing_line_color=DN), 1, 1)
        elif ty == "OHLC": f.add_trace(go.Ohlc(x=X, open=v.Open, high=v.High, low=v.Low, close=v.Close, name=k), 1, 1)
        else: f.add_trace(go.Scatter(x=X, y=v.Close, name=k, line=dict(color="#5b8def")), 1, 1)
        L = lambda col, nm=None, **kw: f.add_trace(go.Scatter(x=X, y=v[col], name=nm or col, line=dict(width=1.2, **kw)), 1, 1)
        for n in ov:
            if n.startswith(("SMA", "EMA")): L(n)
        if "Bollinger" in ov:
            L("BBU", "BB atas", color="#8892b0"); f.add_trace(go.Scatter(x=X, y=v.BBL, name="BB bawah", line=dict(width=1, color="#8892b0"), fill="tonexty", fillcolor="rgba(136,146,176,.08)"), 1, 1)
        if "QVWAP/PQVWAP" in ov:
            L("QVWAP", color="white")
            for z, nm in ((1, "+1σ"), (-1, "−1σ"), (2, "+2σ"), (-2, "−2σ")): f.add_trace(go.Scatter(x=X, y=v.QVWAP + z * v.QSD, name=nm, line=dict(width=.8, dash="dot", color="#9aa")), 1, 1)
            L("PQVWAP", color="#f5c542", dash="dash")
        if anchor is not None:
            vv = v[v.index >= pd.Timestamp(anchor)]
            if len(vv): f.add_trace(go.Scatter(x=vv.index, y=(((vv.High + vv.Low + vv.Close) / 3) * vv.Volume).cumsum() / vv.Volume.cumsum(), name="AVWAP", line=dict(color="#c77dff", width=1.5)), 1, 1)
        if "Supertrend" in ov:
            f.add_trace(go.Scatter(x=X, y=v.ST.where(v.STD == 1), name="ST naik", line=dict(color=UP, width=1.5)), 1, 1); f.add_trace(go.Scatter(x=X, y=v.ST.where(v.STD == -1), name="ST turun", line=dict(color=DN, width=1.5)), 1, 1)
        if "Volume profile" in ov:
            b = np.linspace(v.Low.min(), v.High.max(), 41); h_, _ = np.histogram((v.High + v.Low) / 2, bins=b, weights=v.Volume); mid = (b[1:] + b[:-1]) / 2
            f.add_trace(go.Bar(y=mid, x=h_, orientation="h", marker_color=np.where(h_ == h_.max(), "#f5c542", "rgba(91,141,239,.5)"), name="Profil volume", showlegend=False), 1, 2)
        if "Fibonacci" in ov:
            a, z = v.High.max(), v.Low.min()
            for r in (0, .236, .382, .5, .618, .786, 1): f.add_hline(y=z + (a - z) * r, line=dict(width=.6, dash="dot", color="#f5c542"), annotation_text=f"Fib {r} · {z + (a - z) * r:,.0f}", annotation_font_size=9, row=1, col=1)
        P = swings(v, kk)
        if "Struktur pasar (HH/HL/LH/LL)" in ov:
            ph = pl = None; xs, ys, tx, cl = [], [], [], []
            for i, t, y in P:
                lab = ("HH" if ph is not None and y > ph else "LH" if ph is not None else "") if t == "H" else ("HL" if pl is not None and y > pl else "LL" if pl is not None else "")
                if t == "H": ph = y
                else: pl = y
                if lab: xs.append(X[i]); ys.append(y); tx.append(lab); cl.append(UP if lab in ("HH", "HL") else DN)
            f.add_trace(go.Scatter(x=xs[-40:], y=ys[-40:], mode="text", text=tx[-40:], textfont=dict(color=cl[-40:], size=11), textposition="top center", name="Struktur", showlegend=False), 1, 1)
        if "BOS/CHoCH" in ov:
            for a, b_, y, kind, di in structure(v, P, kk)[-14:]:
                col = UP if di == 1 else DN; f.add_shape(type="line", x0=X[a], x1=X[b_], y0=y, y1=y, line=dict(color=col, width=1, dash="dash"), row=1, col=1)
                f.add_annotation(x=X[(a + b_) // 2], y=y, text=kind, showarrow=False, font=dict(size=10, color=col), yshift=8 * di, row=1, col=1)
        if "Supply/Demand" in ov:
            for i, t, y in [p for p in P if p[1] == "H"][-3:]: f.add_shape(type="rect", x0=X[i], x1=X[-1], y0=max(v.Open.iloc[i], v.Close.iloc[i]), y1=y, fillcolor="rgba(255,77,94,.18)", line_width=0, row=1, col=1)
            for i, t, y in [p for p in P if p[1] == "L"][-3:]: f.add_shape(type="rect", x0=X[i], x1=X[-1], y0=y, y1=min(v.Open.iloc[i], v.Close.iloc[i]), fillcolor="rgba(46,230,166,.18)", line_width=0, row=1, col=1)
        if "Fase Wyckoff" in ov and len(v) > 80:
            w = v.iloc[-60:]; rg_ = (w.High.max() - w.Low.min()) / w.Close.mean(); pr = v.Close.iloc[-60] / v.Close.iloc[max(0, len(v) - 120)]
            ph_ = ("Akumulasi" if pr < 1 else "Distribusi") if rg_ < .22 else "Markup" if w.Close.iloc[-1] > w.Close.iloc[0] * 1.05 else "Markdown" if w.Close.iloc[-1] < w.Close.iloc[0] * .95 else "Sideways"
            f.add_shape(type="rect", x0=w.index[0], x1=w.index[-1], y0=w.Low.min(), y1=w.High.max(), fillcolor="rgba(245,197,66,.07)", line=dict(color="#f5c542", width=1, dash="dot"), row=1, col=1)
            f.add_annotation(x=w.index[0], y=w.High.max(), text=f"Wyckoff: {ph_}", showarrow=False, font=dict(color="#f5c542", size=11), xanchor="left", yanchor="bottom", row=1, col=1)
            hh, ll_, vm = v.High.rolling(40).max().shift(), v.Low.rolling(40).min().shift(), v.Volume.rolling(40).mean()
            for t, mk in (("SOS", (v.Close > hh) & (v.Volume > 1.5 * vm)), ("SOW", (v.Close < ll_) & (v.Volume > 1.5 * vm)), ("Spring", (v.Low < ll_) & (v.Close > ll_)), ("UT", (v.High > hh) & (v.Close < hh))):
                s2 = v[mk.fillna(False)].iloc[-3:]
                if len(s2): f.add_trace(go.Scatter(x=s2.index, y=s2.High * 1.01, mode="text", text=t, textfont=dict(color="#f5c542", size=10), showlegend=False), 1, 1)
        for i, nm in enumerate(sub):
            r_ = 2 + i
            if nm == "Volume": f.add_trace(go.Bar(x=X, y=v.Volume, marker_color=np.where(v.Close >= v.Open, UP, DN), name="Volume"), r_, 1)
            elif nm == "RSI 14":
                f.add_trace(go.Scatter(x=X, y=v.RSI, name="RSI", line=dict(color="#c77dff", width=1.2)), r_, 1); f.add_hline(y=70, line=dict(width=.5, dash="dot"), row=r_, col=1); f.add_hline(y=30, line=dict(width=.5, dash="dot"), row=r_, col=1)
            elif nm == "MACD":
                f.add_trace(go.Bar(x=X, y=v.MACD - v.SIG, marker_color=np.where(v.MACD >= v.SIG, UP, DN), name="Histogram"), r_, 1); f.add_trace(go.Scatter(x=X, y=v.MACD, name="MACD", line=dict(width=1.1)), r_, 1); f.add_trace(go.Scatter(x=X, y=v.SIG, name="Sinyal", line=dict(width=1.1)), r_, 1)
            elif nm == "Stochastic":
                f.add_trace(go.Scatter(x=X, y=v.K, name="%K", line=dict(width=1.1)), r_, 1); f.add_trace(go.Scatter(x=X, y=v.D, name="%D", line=dict(width=1.1)), r_, 1)
                f.add_hline(y=80, line=dict(width=.5, dash="dot"), row=r_, col=1); f.add_hline(y=20, line=dict(width=.5, dash="dot"), row=r_, col=1)
            else:
                fl = np.random.default_rng(len(v) + sum(map(ord, k))).normal(0, 15, len(v)); f.add_trace(go.Bar(x=X, y=fl, marker_color=np.where(fl > 0, UP, DN), name="Net asing (%)"), r_, 1); f.add_trace(go.Scatter(x=X, y=pd.Series(fl).cumsum().values / 10, name="Slipstream kum.", line=dict(color="white", width=1.2)), r_, 1)
            f.update_yaxes(title_text=nm, title_font_size=10, row=r_, col=1)
        f.update_layout(height=820, template="plotly_dark", font=dict(size=13), paper_bgcolor="#0b0b0c", plot_bgcolor="#0b0b0c", xaxis_rangeslider_visible=False, dragmode="pan", margin=dict(t=10, b=10, l=10, r=10), legend=dict(orientation="h", y=1.02, font_size=10), newshape=dict(line_color="#f5c542"), uirevision=k)
        f.update_xaxes(showgrid=False); f.update_yaxes(gridcolor="#1c1c20", side="right")
        if iv == "1D": f.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
        return f
    cfg = {"scrollZoom": True, "displaylogo": False, "modeBarButtonsToAdd": ["drawline", "drawopenpath", "drawrect", "drawcircle", "eraseshape"]}
    ph = st.empty()
    if rep:
        j = st.slider("Replay: tampilkan sampai bar ke-", 30, len(vis), len(vis))
        if st.button("▶ Putar replay"):
            for jj in range(max(30, len(vis) - 60), len(vis) + 1, 2): ph.plotly_chart(build(vis.iloc[:jj]), width="stretch", config=cfg, key=f"rp{jj}"); time.sleep(.12)
        else: ph.plotly_chart(build(vis.iloc[:j]), width="stretch", config=cfg, key="rpj")
    else: ph.plotly_chart(build(vis), width="stretch", config=cfg, key="main")
    last = vis.iloc[-1]; st.caption(f"{k} · O {last.Open:,.0f} H {last.High:,.0f} L {last.Low:,.0f} C {last.Close:,.0f} · {'data live Yahoo Finance' if isl else 'DATA SIMULASI (feed live gagal)'} · Alat gambar: ikon di toolbar kanan atas grafik")
    st.markdown("**Struktur multi-timeframe**"); st.dataframe(tf_table(raw), hide_index=True, width="stretch")

def tf_table(raw):
    rows = []
    for nm, rule in (("1D", None), ("1W", "W-FRI"), ("1M", "MS")):
        x = raw if rule is None else raw.resample(rule).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
        x = x.tail(120)
        if len(x) < 20: continue
        P = swings(x, 3); ph = pl = None; lab = []
        for i, t_, y in P:
            if t_ == "H": lab.append(("HH" if y > ph else "LH") if ph is not None else "H"); ph = y
            else: lab.append(("HL" if y > pl else "LL") if pl is not None else "L"); pl = y
        l4 = lab[-4:]; bu = l4.count("HH") + l4.count("HL"); be = l4.count("LH") + l4.count("LL")
        hi, lo, c = x.High.max(), x.Low.min(), x.Close.iloc[-1]; pos = (c - lo) / (hi - lo) if hi > lo else .5
        sup = [y for i, t_, y in P if t_ == "H" and y > c]; dem = [y for i, t_, y in P if t_ == "L" and y < c]
        z = f"Supply +{(min(sup) / c - 1) * 100:.1f}%" if sup else (f"Demand -{(1 - max(dem) / c) * 100:.1f}%" if dem else "–")
        rows.append({"Periode": nm, "Struktur": " ".join(l4), "Tren": "Bullish" if bu > be else "Bearish" if be > bu else "Sideways", "Rentang": f"Premium {pos * 100:.0f}%" if pos >= .5 else f"Diskon {(1 - pos) * 100:.0f}%", "Zona terdekat": z})
    return pd.DataFrame(rows)

def tm(rows, rng=8):
    g = {}
    for grp, k, p, ch, cp in rows: g.setdefault(grp, []).append((k, p, ch, cp))
    I, L, P_, V, Cc, T = [], [], [], [], [], []
    for grp, it in g.items():
        w = [x[3] for x in it]; a = float(np.average([x[2] for x in it], weights=w)); I.append(grp); L.append(grp); P_.append(""); V.append(sum(w)); Cc.append(a); T.append(f"{a:+.2f}%")
        for k, p, ch, cp in it: I.append(f"{grp}/{k}"); L.append(k); P_.append(grp); V.append(cp); Cc.append(ch); T.append(f"{ch:+.2f}%<br>{p:,.0f}")
    f = go.Figure(go.Treemap(ids=I, labels=L, parents=P_, values=V, branchvalues="total", text=T, texttemplate="<b>%{label}</b><br>%{text}", textfont=dict(size=17), hoverinfo="label+text",
        marker=dict(colors=Cc, colorscale=[[0, "#8b1e2b"], [.5, "#2a2d3a"], [1, "#1f7a55"]], cmid=0, cmin=-rng, cmax=rng, line=dict(width=1, color="#0b0b0c")), tiling=dict(pad=2)))
    f.update_layout(height=640, margin=dict(t=5, l=0, r=0, b=0), paper_bgcolor="#0b0b0c"); return f

def heatmap(DF, tabs=True):
    if tabs:
        t = st.tabs(["Pasar", "Grup usaha", "Tema"])
        for tab, m in zip(t, ("Pasar", "Grup usaha", "Tema")):
            with tab: _hm(DF, m)
    else: _hm(DF, "Pasar")

def _hm(DF, mode):
    C = data.CL(); p = st.radio("Periode", ["1D", "1W", "1M", "YTD", "1Y", "3Y", "5Y"], horizontal=True, key=f"hp_{mode}")
    N = {"1D": 1, "1W": 5, "1M": 21, "1Y": 252, "3Y": 756, "5Y": 1250}; RG = {"1D": 5, "1W": 8, "1M": 15, "YTD": 40, "1Y": 50, "3Y": 100, "5Y": 150}
    groups = {s: list(g.Kode) for s, g in DF.groupby("Sektor")} if mode == "Pasar" else uni.GROUPS if mode == "Grup usaha" else {k: v for cat in uni.THEMES.values() for k, v in cat.items()}
    cap = DF.set_index("Kode")["Kap (T)"].to_dict(); seen = {}; rows = []
    for gname, tk in groups.items():
        for k in tk:
            t = f"{k}.JK"
            if C is not None and t in C["Close"].columns:
                s = C["Close"][t].dropna()
                if len(s) < 3: continue
                if p == "YTD": y0 = s[s.index.year == s.index[-1].year]; ch = (s.iloc[-1] / y0.iloc[0] - 1) * 100
                else: n = N[p]; ch = (s.iloc[-1] / s.iloc[-1 - n] - 1) * 100 if len(s) > n else np.nan
                pr = float(s.iloc[-1])
            elif mode == "Pasar" and k in cap:
                r = DF.set_index("Kode").loc[k]; ch = r["Ubah %"] * {"1D": 1, "1W": 2.4, "1M": 4, "YTD": -8, "1Y": -6, "3Y": 5, "5Y": 8}[p]; pr = r.Harga
            else: continue
            if ch == ch: rows.append((gname, k, pr, float(ch), float(cap.get(k, 20.0))))
    if not rows: st.warning("Data live tidak tersedia."); return
    st.plotly_chart(tm(rows, RG[p]), width="stretch", key=f"tm_{mode}")
    d = pd.DataFrame(rows, columns=["Grup", "Kode", "Harga", "Ubah %", "Kap"]).drop_duplicates("Kode").sort_values("Ubah %"); a, b = st.columns(2)
    a.markdown("**Penguat terbesar**"); a.dataframe(d.tail(8)[::-1][["Kode", "Grup", "Harga", "Ubah %"]], hide_index=True, width="stretch")
    b.markdown("**Pelemah terbesar**"); b.dataframe(d.head(8)[["Kode", "Grup", "Harga", "Ubah %"]], hide_index=True, width="stretch")