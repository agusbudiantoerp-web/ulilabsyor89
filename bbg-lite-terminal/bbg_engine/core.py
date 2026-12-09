"""
core.py  -  Provider data + utilitas bersama untuk seluruh modul (ECST, ECFC, GLCO, CPFC, FA, DS, MODL, RV, EQRV).

Sumber data (semua gratis):
  * FRED (St. Louis Fed)  -> fredgraph.csv tanpa API key (atau API key opsional)
  * Yahoo Finance         -> library yfinance (saham, futures, FX, laporan keuangan, estimasi analis)
  * World Bank API        -> data tahunan semua negara (tanpa key)
  * IMF DataMapper API    -> data + PROYEKSI WEO (tanpa key)
  * BPS WebAPI            -> data resmi Indonesia (butuh API key gratis dari webapi.bps.go.id)
Semua fungsi fetch TIDAK pernah melempar exception: jika gagal -> Series/DataFrame kosong + pesan di LOG.
"""
from __future__ import annotations
import hashlib, io, json, logging, os, time
import numpy as np
import pandas as pd
import requests

log = logging.getLogger("bbg")
UA = {"User-Agent": "Mozilla/5.0 (compatible; BBG-Lite research app)"}
CACHE_DIR = os.environ.get("BBG_CACHE", os.path.join(os.path.expanduser("~"), ".bbg_lite_cache"))
DATA_DIR = os.environ.get("BBG_DATA", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

LOG: list[str] = []          # pesan error/peringatan terakhir (ditampilkan di UI)
def warn(msg: str):
    log.warning(msg); LOG.append(msg); del LOG[:-200]

# ----------------------------------------------------------------------------- cache disk
def disk_cache(key: str, ttl: int, fn):
    path = os.path.join(CACHE_DIR, hashlib.md5(key.encode()).hexdigest() + ".pkl")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
        try:
            return pd.read_pickle(path)
        except Exception:
            pass
    val = fn()
    empty = (hasattr(val, "empty") and val.empty) or val is None
    if not empty:
        try: pd.to_pickle(val, path)
        except Exception: pass
    return val

def _get(url, params=None, timeout=25):
    r = requests.get(url, params=params, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r

# ----------------------------------------------------------------------------- FRED
def fred_series(sid: str, api_key: str | None = None, ttl=6 * 3600) -> pd.Series:
    def run():
        try:
            if api_key:
                j = _get("https://api.stlouisfed.org/fred/series/observations",
                         dict(series_id=sid, api_key=api_key, file_type="json")).json()["observations"]
                s = pd.Series({pd.Timestamp(o["date"]): pd.to_numeric(o["value"], errors="coerce") for o in j})
            else:
                df = pd.read_csv(io.StringIO(_get("https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": sid}).text))
                s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values, index=pd.to_datetime(df.iloc[:, 0]))
            s.name = sid
            return s.dropna().sort_index()
        except Exception as e:
            warn(f"FRED {sid}: {e}")
            return pd.Series(dtype=float, name=sid)
    return disk_cache(f"fred|{sid}|{bool(api_key)}", ttl, run)

# ----------------------------------------------------------------------------- World Bank / IMF
def _year_index(d: dict) -> pd.Series:
    s = pd.Series({pd.Timestamp(int(k), 12, 31): v for k, v in d.items() if v is not None})
    return pd.to_numeric(s, errors="coerce").dropna().sort_index()

def wb_indicator(iso3: str, indicator: str, ttl=24 * 3600) -> pd.Series:
    def run():
        try:
            j = _get(f"https://api.worldbank.org/v2/country/{iso3}/indicator/{indicator}",
                     dict(format="json", per_page=200)).json()
            rows = {r["date"]: r["value"] for r in j[1] if r.get("value") is not None}
            s = _year_index(rows); s.name = indicator
            return s
        except Exception as e:
            warn(f"WorldBank {iso3}/{indicator}: {e}")
            return pd.Series(dtype=float, name=indicator)
    return disk_cache(f"wb|{iso3}|{indicator}", ttl, run)

def imf_series(indicator: str, iso3: str, ttl=24 * 3600) -> pd.Series:
    """IMF DataMapper (WEO): termasuk tahun proyeksi. Contoh: NGDP_RPCH, PCPIPCH, LUR, BCA_NGDPD."""
    def run():
        try:
            j = _get(f"https://www.imf.org/external/datamapper/api/v1/{indicator}/{iso3}").json()
            d = j["values"][indicator][iso3]
            s = _year_index(d); s.name = indicator
            return s
        except Exception as e:
            warn(f"IMF {indicator}/{iso3}: {e}")
            return pd.Series(dtype=float, name=indicator)
    return disk_cache(f"imf|{indicator}|{iso3}", ttl, run)

# ----------------------------------------------------------------------------- BPS (Indonesia)
def bps_list_vars(key: str, keyword: str = "", domain: str = "0000", page: int = 1) -> pd.DataFrame:
    """Cari variabel BPS (untuk menemukan var_id). Butuh API key gratis dari https://webapi.bps.go.id"""
    try:
        url = f"https://webapi.bps.go.id/v1/api/list/model/var/domain/{domain}/page/{page}/key/{key}"
        if keyword: url += f"/keyword/{keyword}"
        j = _get(url).json()
        data = j.get("data", [None, []])[1]
        return pd.DataFrame(data)
    except Exception as e:
        warn(f"BPS list: {e}"); return pd.DataFrame()

def bps_data(var_id: int | str, key: str, domain: str = "0000") -> pd.DataFrame:
    """Ambil data variabel BPS -> DataFrame long (vervar, turvar, tahun, turtahun, value)."""
    try:
        j = _get(f"https://webapi.bps.go.id/v1/api/list/model/data/domain/{domain}/var/{var_id}/key/{key}").json()
        dc = j.get("datacontent", {})
        vv = {str(x["val"]): x["label"] for x in j.get("vervar", [])} or {"": ""}
        tv = {str(x["val"]): x["label"] for x in j.get("turvar", [])} or {"": ""}
        th = {str(x["val"]): x["label"] for x in j.get("tahun", [])} or {"": ""}
        tt = {str(x["val"]): x["label"] for x in j.get("turtahun", [])} or {"": ""}
        rows = []
        for a, al in vv.items():
            for b, bl in tv.items():
                for c, cl in th.items():
                    for d, dl in tt.items():
                        v = dc.get(f"{a}{var_id}{b}{c}{d}")
                        if v is not None:
                            rows.append(dict(vervar=al, turvar=bl, tahun=cl, turtahun=dl, value=v))
        return pd.DataFrame(rows)
    except Exception as e:
        warn(f"BPS data {var_id}: {e}"); return pd.DataFrame()

# ----------------------------------------------------------------------------- Yahoo Finance
def _yf():
    try:
        import yfinance as yf
        return yf
    except Exception as e:
        warn(f"yfinance belum terinstal: {e}"); return None

def yf_history(ticker: str, period="2y", interval="1d", start=None, end=None, ttl=1800) -> pd.DataFrame:
    def run():
        yf = _yf()
        if yf is None: return pd.DataFrame()
        try:
            kw = dict(interval=interval, auto_adjust=False)
            if start: kw.update(start=start, end=end)
            else: kw.update(period=period)
            df = yf.Ticker(ticker).history(**kw)
            if df is None or df.empty: return pd.DataFrame()
            df.index = pd.to_datetime(df.index).tz_localize(None) if df.index.tz is None else df.index.tz_convert(None)
            return df
        except Exception as e:
            warn(f"Yahoo history {ticker}: {e}"); return pd.DataFrame()
    return disk_cache(f"yfh|{ticker}|{period}|{interval}|{start}|{end}", ttl, run)

def yf_close(ticker, **kw) -> pd.Series:
    df = yf_history(ticker, **kw)
    return df["Close"].rename(ticker) if not df.empty else pd.Series(dtype=float, name=ticker)

def yf_info(ticker: str, ttl=3600) -> dict:
    def run():
        yf = _yf()
        if yf is None: return {}
        try: return dict(yf.Ticker(ticker).info or {})
        except Exception as e:
            warn(f"Yahoo info {ticker}: {e}"); return {}
    out = disk_cache(f"yfi|{ticker}", ttl, run)
    return out or {}

def yf_attr(ticker: str, attr: str, ttl=3600):
    """Ambil atribut Ticker yfinance (income_stmt, quarterly_balance_sheet, earnings_estimate, ...)."""
    def run():
        yf = _yf()
        if yf is None: return pd.DataFrame()
        try:
            v = getattr(yf.Ticker(ticker), attr)
            return v if v is not None else pd.DataFrame()
        except Exception as e:
            warn(f"Yahoo {ticker}.{attr}: {e}"); return pd.DataFrame()
    return disk_cache(f"yfa|{ticker}|{attr}", ttl, run)

# ----------------------------------------------------------------------------- FX
def fx_history(cur: str, period="5y") -> pd.Series:
    """Kurs 'USD per 1 unit cur'?  -> kita kembalikan  *unit cur per 1 USD*  (misal IDR: ~16000)."""
    cur = cur.upper()
    if cur == "USD": return pd.Series(dtype=float)
    s = yf_close(f"USD{cur}=X", period=period)
    if not s.empty: return s
    s = yf_close(f"{cur}USD=X", period=period)
    return (1 / s) if not s.empty else pd.Series(dtype=float)

def fx_convert_series(s: pd.Series, cur_from: str, cur_to: str) -> pd.Series:
    """Konversi Series bertanggal dari mata uang A ke B memakai kurs terdekat (as-of)."""
    cur_from, cur_to = cur_from.upper(), cur_to.upper()
    if cur_from == cur_to or s.empty: return s
    def per_usd(c):
        return pd.Series(1.0, index=s.index) if c == "USD" else fx_history(c, "max").reindex(
            s.index.union(fx_history(c, "max").index)).ffill().reindex(s.index)
    a, b = per_usd(cur_from), per_usd(cur_to)
    if a.isna().all() or b.isna().all():
        warn(f"FX {cur_from}->{cur_to} tidak tersedia; nilai tidak dikonversi"); return s
    return s * (b / a)

# ----------------------------------------------------------------------------- dispatcher
def fetch(prov: str, sid: str, fred_key: str | None = None) -> pd.Series:
    prov = prov.lower()
    if prov == "fred": return fred_series(sid, fred_key)
    if prov == "yf": return yf_close(sid, period="max")
    if prov == "wb":
        iso, ind = sid.split(":"); return wb_indicator(iso, ind)
    if prov == "imf":
        ind, iso = sid.split(":"); return imf_series(ind, iso)
    warn(f"provider tidak dikenal: {prov}"); return pd.Series(dtype=float)

# ----------------------------------------------------------------------------- transformasi time-series
def periods_per_year(idx) -> int:
    if len(idx) < 3: return 1
    d = pd.Series(pd.DatetimeIndex(idx)).diff().dt.days.median()
    if d <= 1.6: return 252
    if d <= 8: return 52
    if d <= 35: return 12
    if d <= 100: return 4
    if d <= 200: return 2
    return 1

TRANSFORMS = ["Level", "QoQ%", "QoQ% SAAR", "MoM%", "YoY%", "YoY% NSA", "Diff", "Index (=100 awal)"]

def transform_series(s: pd.Series, tf: str) -> pd.Series:
    s = s.dropna()
    if s.empty or tf == "Level": return s
    ppy = periods_per_year(s.index)
    if tf in ("QoQ%", "MoM%", "PoP%"): return s.pct_change() * 100
    if tf == "QoQ% SAAR": return ((s / s.shift(1)) ** ppy - 1) * 100
    if tf in ("YoY%", "YoY% NSA"): return s.pct_change(ppy) * 100
    if tf == "Diff": return s.diff()
    if tf.startswith("Index"): return s / s.iloc[0] * 100
    return s

def resample_series(s: pd.Series, freq: str, how: str = "mean") -> pd.Series:
    """freq: Daily/Weekly/Monthly/Quarterly/Annual.  Berbasis Period -> aman lintas versi pandas."""
    code = {"Monthly": "M", "Quarterly": "Q", "Annual": "Y", "Yearly": "Y", "Weekly": "W"}.get(freq)
    if code is None or s.empty: return s
    g = s.groupby(s.index.to_period(code))
    out = getattr(g, {"mean": "mean", "last": "last", "sum": "sum"}[how])()
    out.index = out.index.to_timestamp(how="end").normalize()
    return out

def period_label(ts: pd.Timestamp, freq: str) -> str:
    if freq == "Quarterly": return f"Q{(ts.month - 1) // 3 + 1} {ts.year}"
    if freq == "Monthly": return ts.strftime("%b %Y")
    if freq in ("Annual", "Yearly"): return str(ts.year)
    return ts.strftime("%Y-%m-%d")

def infer_freq_name(s: pd.Series) -> str:
    return {252: "Daily", 52: "Weekly", 12: "Monthly", 4: "Quarterly", 2: "Semi-Annual", 1: "Annual"}[periods_per_year(s.index)]

# ----------------------------------------------------------------------------- util umum
def pct(a, b):
    try: return (a / b - 1) * 100 if b not in (0, None) and not pd.isna(b) else np.nan
    except Exception: return np.nan

def load_json(name: str, default):
    p = os.path.join(DATA_DIR, name)
    try:
        with open(p, "r", encoding="utf-8") as f: return json.load(f)
    except Exception:
        return default

def save_json(name: str, obj):
    with open(os.path.join(DATA_DIR, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, default=str)

def find_row(df: pd.DataFrame, aliases: list[str]) -> pd.Series:
    """Cari baris statement (yfinance) berdasarkan daftar alias (exact lalu contains, case-insensitive)."""
    if df is None or df.empty: return pd.Series(dtype=float)
    idx = {str(i).lower().replace(" ", ""): i for i in df.index}
    for a in aliases:
        k = a.lower().replace(" ", "")
        if k in idx: return pd.to_numeric(df.loc[idx[k]], errors="coerce")
    for a in aliases:
        k = a.lower().replace(" ", "")
        for kk, orig in idx.items():
            if k in kk: return pd.to_numeric(df.loc[orig], errors="coerce")
    return pd.Series(np.nan, index=df.columns)