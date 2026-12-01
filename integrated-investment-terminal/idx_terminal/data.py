import os, pickle
import numpy as np, pandas as pd, streamlit as st
from concurrent.futures import ThreadPoolExecutor
import uni
STATE = {"stale": False}
_CD = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")

def _yf():
    try:
        import yfinance as yf; return yf
    except Exception: return None

def _grab(tk, period, interval="1d"):
    yf = _yf()
    if not yf: return None
    try:
        d = yf.download(list(tk), period=period, interval=interval, auto_adjust=False, progress=False, threads=True)
        if d is None or d.empty: return None
        o = {}
        for f in ("Open", "High", "Low", "Close", "Volume"):
            x = d[f]; o[f] = x.to_frame(tk[0]) if isinstance(x, pd.Series) else x
        return o
    except Exception: return None

@st.cache_data(ttl=900, show_spinner=False)
def hist_many(tk: tuple, period="1y"): return _grab(tk, period)

@st.cache_data(ttl=900, show_spinner="Mengambil data pasar (pertama kali ±30 detik)...")
def _closes():
    tk = tuple(sorted({f"{k}.JK" for k in uni.UNIV} | {"^JKSE"})); g = _grab(tk, "5y"); p = os.path.join(_CD, "closes.pkl")
    if g:
        try: os.makedirs(_CD, exist_ok=True); pickle.dump(g, open(p, "wb"))
        except Exception: pass
        return g, False
    try: return pickle.load(open(p, "rb")), True
    except Exception: return None, False

def CL():
    g, stale = _closes(); STATE["stale"] = stale; return g

@st.cache_data(ttl=300, show_spinner=False)
def quotes(tk: tuple):
    g = _grab(tk, "10d")
    if not g: return None
    o = {}
    for t in g["Close"].columns:
        s = g["Close"][t].dropna()
        if len(s) >= 2: o[t] = (float(s.iloc[-1]), float(s.iloc[-1] / s.iloc[-2] * 100 - 100))
    return o or None

@st.cache_data(ttl=900, show_spinner=False)
def series(t, period="6mo"):
    g = _grab((t,), period); return None if not g else g["Close"].iloc[:, 0].dropna()

@st.cache_data(ttl=86400, show_spinner=False)
def fund(tk: tuple):
    yf = _yf()
    if not yf: return {}
    def one(t):
        try:
            i = yf.Ticker(t).info
            return t, (i.get("priceToBook"), (i.get("trailingAnnualDividendYield") or 0) * 100, (i.get("marketCap") or 0) / 1e12, i.get("payoutRatio"))
        except Exception: return t, (None, None, None, None)
    with ThreadPoolExecutor(8) as ex: return dict(ex.map(one, tk))

@st.cache_data(ttl=86400, show_spinner=False)
def divs(tk: tuple):
    yf = _yf()
    if not yf: return {}
    def one(t):
        try:
            s = yf.Ticker(t).dividends
            if s is None or len(s) == 0: return t, None
            s = s.copy(); s.index = pd.DatetimeIndex(s.index).tz_localize(None); return t, s
        except Exception: return t, None
    with ThreadPoolExecutor(8) as ex: return dict(ex.map(one, tk))

@st.cache_data(ttl=86400, show_spinner=False)
def stmt(t):
    yf = _yf()
    try: return yf.Ticker(t).quarterly_income_stmt
    except Exception: return None

@st.cache_data(ttl=900, show_spinner=False)
def news(t):
    yf = _yf()
    if not yf: return []
    try:
        out = []
        for n in (yf.Ticker(t).news or [])[:15]:
            c = n.get("content", n); u = (c.get("canonicalUrl") or {}).get("url") or c.get("link") or ""
            out.append((c.get("title", ""), str(c.get("pubDate") or c.get("providerPublishTime") or ""), u, c.get("summary", "") or ""))
        return out
    except Exception: return []

def rets(s):
    s = s.dropna()
    f = lambda k: (s.iloc[-1] / s.iloc[-1 - k] - 1) * 100 if len(s) > k else np.nan
    y0 = s[s.index.year == s.index[-1].year]
    return {"1D %": f(1), "1W %": f(5), "1M %": f(21), "YTD %": (s.iloc[-1] / y0.iloc[0] - 1) * 100 if len(y0) else np.nan, "1Y %": f(252), "3Y %": f(756)}

def returns(items):
    tk = tuple(t for _, t in items); g = hist_many(tk, "1y")
    if not g: return None
    C = g["Close"]; rows = []
    for n, t in items:
        if t not in C.columns: continue
        s = C[t].dropna()
        if len(s) < 30: continue
        r = rets(s); rows.append((n, float(s.iloc[-1]), r["1D %"], r["1W %"], r["1M %"], r["YTD %"]))
    return pd.DataFrame(rows, columns=["Nama", "Terakhir", "1D %", "1W %", "1M %", "YTD %"]) if rows else None

def composite(C, tk):
    cols = [f"{k}.JK" for k in tk if f"{k}.JK" in C.columns]
    if not cols: return None
    x = C[cols].ffill().dropna(how="all")
    if x.empty: return None
    x = x / x.apply(lambda s: s.dropna().iloc[0] if s.notna().any() else np.nan)
    return (x.mean(axis=1) * 100).dropna()

def stats(s, b):
    r = s.pct_change().dropna(); rb = b.reindex(s.index).ffill().pct_change().dropna(); i = r.index.intersection(rb.index); r, rb = r[i], rb[i]
    if len(r) < 20: return dict(korelasi=np.nan, beta=np.nan, unggul=np.nan, mdd=np.nan, vol=np.nan)
    return dict(korelasi=r.corr(rb), beta=np.cov(r, rb)[0, 1] / rb.var(), unggul=(r > rb).mean() * 100, mdd=(s / s.cummax() - 1).min() * 100, vol=r.std() * np.sqrt(252) * 100)

def live_df(DF):
    g = CL()
    if not g: return DF, False
    cl = g["Close"]; d = DF.copy().astype({"Harga": float, "Ubah %": float, "Kap (T)": float}); F = fund(tuple(f"{k}.JK" for k in d.Kode)); ok = 0
    for i, k in enumerate(d.Kode):
        t = f"{k}.JK"
        if t in cl.columns:
            s = cl[t].dropna()
            if len(s) >= 2: d.loc[i, ["Harga", "Ubah %"]] = [float(s.iloc[-1]), float((s.iloc[-1] / s.iloc[-2] - 1) * 100)]; ok += 1
        f = F.get(t)
        if f and f[2]: d.loc[i, "Kap (T)"] = f[2]
    return d, ok > 0