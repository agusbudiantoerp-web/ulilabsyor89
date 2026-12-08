"""
GLCO - Global Commodity Prices
Replika: Save Defaults | Restore Defaults ; radio Monthly Spreads / Mov Avg / Performance ; checkbox AVAT vs [10d] ;
dropdown periode %Chg (YTD...) ; dropdown mata uang (USD) ; kolom: Commodity, 2Day (sparkline), Price, Norm Chg, %Chg, Δ AVAT,
Time, %YTD, %YTDCur ; grup Energy / Metals / Agriculture (24 baris).
"""
from __future__ import annotations
import datetime as dt
import numpy as np, pandas as pd
from .core import yf_history, fetch, fx_history, load_json, save_json, warn

# (grup, nama ala Bloomberg, sumber, id, faktor_unit, root_futures, suffix_bursa)
COMMODITIES = [
 ("Energy", "NYM WTI Crude", "yf", "CL=F", 1, "CL", "NYM"), ("Energy", "ICE Brent Crude", "yf", "BZ=F", 1, "BZ", "NYM"),
 ("Energy", "ICE ARA Gasoil", "yf", "G=F", 1, None, None), ("Energy", "NYM NYH Gasoline", "yf", "RB=F", 100, "RB", "NYM"),
 ("Energy", "NYM NYH Heating Oil", "yf", "HO=F", 100, "HO", "NYM"), ("Energy", "NYM HH Nat Gas", "yf", "NG=F", 1, "NG", "NYM"),
 ("Energy", "ICE TTF Nat Gas", "yf", "TTF=F", 1, None, None),
 ("Metals", "LME Aluminum", "yf", "ALI=F", 1, None, None),                       # proxy COMEX aluminum
 ("Metals", "LME Copper", "yf", "HG=F", 2204.62, "HG", "CMX"),                   # USD/lb -> USD/mt
 ("Metals", "LME Nickel", "fred", "PNICKUSDM", 1, None, None),                   # IMF monthly (tertunda)
 ("Metals", "DCE Iron Ore", "fred", "PIORECRUSDM", 1, None, None),               # IMF monthly USD/mt (bukan DCE CNY)
 ("Metals", "SHF Steel Rebar", None, None, 1, None, None),                       # tidak ada sumber gratis
 ("Metals", "Spot Gold", "yf", "GC=F", 1, "GC", "CMX"), ("Metals", "Spot Silver", "yf", "SI=F", 1, "SI", "CMX"),
 ("Agriculture", "CME Live Cattle", "yf", "LE=F", 1, "LE", "CME"), ("Agriculture", "ICE Coffee", "yf", "KC=F", 1, "KC", "NYB"),
 ("Agriculture", "CBT Corn", "yf", "ZC=F", 1, "ZC", "CBT"), ("Agriculture", "ICE Cotton", "yf", "CT=F", 1, "CT", "NYB"),
 ("Agriculture", "CBT Soybeans", "yf", "ZS=F", 1, "ZS", "CBT"), ("Agriculture", "ICE Sugar", "yf", "SB=F", 1, "SB", "NYB"),
 ("Agriculture", "CBT SRW Wheat", "yf", "ZW=F", 1, "ZW", "CBT"),
]
MODES = ["Monthly Spreads", "Mov Avg", "Performance"]
PERF_PERIODS = {"%Chg YTD": "YTD", "%Chg 1W": 5, "%Chg 1M": 21, "%Chg 3M": 63, "%Chg 6M": 126, "%Chg 1Y": 252}
CURRENCIES = ["USD", "IDR", "EUR", "GBP", "JPY", "CNY", "SGD", "AUD", "MYR", "INR", "KRW"]
MONTH_CODES = "FGHJKMNQUVXZ"

def _series(item, period="2y"):
    grp, name, prov, sid, factor, *_ = item
    if prov is None: return pd.DataFrame()
    if prov == "yf":
        df = yf_history(sid, period=period)
        if not df.empty:
            df = df.copy()
            for c in ("Open", "High", "Low", "Close"): df[c] = df[c] * factor
        return df
    s = fetch(prov, sid)
    return pd.DataFrame({"Close": s * factor}) if not s.empty else pd.DataFrame()

def _fx_factor(cur):
    """unit mata uang per USD (terakhir)."""
    if cur == "USD": return 1.0, None
    fx = fx_history(cur, "5y")
    return (float(fx.iloc[-1]), fx) if not fx.empty else (np.nan, None)

def _ytd_base(close: pd.Series):
    prev = close[close.index < pd.Timestamp(dt.date.today().year, 1, 1)]
    return prev.iloc[-1] if len(prev) else close.iloc[0]

def contract_tickers(root, suffix, n=12, start=None):
    start = start or dt.date.today(); out = []; y, m = start.year, start.month
    for _ in range(n * 2 + 6):
        m += 1
        if m > 12: m, y = 1, y + 1
        out.append((dt.date(y, m, 1), f"{root}{MONTH_CODES[m - 1]}{str(y)[2:]}.{suffix}"))
        if len(out) >= n: break
    return out

def glco_table(mode="Performance", avat_days=10, perf="%Chg YTD", currency="USD", extra: list[tuple] | None = None) -> pd.DataFrame:
    items = COMMODITIES + (extra or [])
    fx_last, fx_hist = _fx_factor(currency)
    rows = []
    for it in items:
        grp, name, prov, sid, factor, root, suffix = it
        df = _series(it)
        row = {"Group": grp, "Commodity": name, "Ticker": sid or "-"}
        if df.empty:
            rows.append(row); continue
        close = df["Close"].dropna(); last, prev = close.iloc[-1], close.iloc[-2] if len(close) > 1 else np.nan
        row.update({"Price": last, "Norm Chg": last - prev, "%Chg": (last / prev - 1) * 100 if prev else np.nan})
        vol = df["Volume"].dropna() if "Volume" in df else pd.Series(dtype=float)
        if len(vol) > avat_days + 1 and vol.iloc[-1] > 0:
            row["Δ AVAT %"] = (vol.iloc[-1] / vol.iloc[-avat_days - 1:-1].mean() - 1) * 100   # aproksimasi: volume harian vs rata-rata N hari
        else: row["Δ AVAT %"] = np.nan
        intr = yf_history(sid, period="2d", interval="5m", ttl=300) if prov == "yf" else pd.DataFrame()
        if not intr.empty:
            row["2Day"] = (intr["Close"].dropna() * factor).tolist()[-120:]
            row["Time"] = intr.index[-1].strftime("%H:%M") if intr.index[-1].date() == dt.date.today() else intr.index[-1].strftime("%m/%d/%y")
        else:
            row["2Day"] = close.tail(10).tolist(); row["Time"] = close.index[-1].strftime("%m/%d/%y")
        base = _ytd_base(close); row["%YTD"] = (last / base - 1) * 100
        if currency == "USD": row["%YTDCur"] = row["%YTD"]
        elif fx_hist is not None:
            fxa = fx_hist.reindex(close.index.union(fx_hist.index)).ffill().reindex(close.index)
            cc = close * fxa; row["%YTDCur"] = (cc.iloc[-1] / _ytd_base(cc.dropna()) - 1) * 100 if cc.notna().sum() > 2 else np.nan
            row["Price"] = last * fx_last; row["Norm Chg"] = (last - prev) * fx_last
        n = PERF_PERIODS.get(perf, "YTD")
        row["%Chg Sel"] = row["%YTD"] if n == "YTD" else (last / close.iloc[-n - 1] - 1) * 100 if len(close) > n else np.nan
        if mode == "Mov Avg":
            for w in (20, 50, 100, 200):
                ma = close.tail(w).mean() if len(close) >= w else np.nan
                row[f"MA{w}"] = ma; row[f"vs MA{w} %"] = (last / ma - 1) * 100 if ma == ma else np.nan
            d = close.diff().dropna().tail(14)
            up, dn = d.clip(lower=0).mean(), -d.clip(upper=0).mean()
            row["RSI14"] = 100 - 100 / (1 + up / dn) if dn else np.nan
        if mode == "Monthly Spreads" and root:
            pts = []
            for _, tk in contract_tickers(root, suffix, 3):
                h = yf_history(tk, period="5d")
                pts.append(float(h["Close"].dropna().iloc[-1]) * factor if not h.empty else np.nan)
            row.update({"M1": pts[0], "M2": pts[1], "M3": pts[2], "M1-M2": pts[0] - pts[1], "M2-M3": pts[1] - pts[2],
                        "Structure": "Backwardation" if pts[0] > pts[1] else "Contango" if pts[0] < pts[1] else "Flat"})
        rows.append(row)
    return pd.DataFrame(rows)

# ----------------------------------------------------------------------------- Save/Restore Defaults
DEFAULT_SETTINGS = dict(mode="Performance", avat=True, avat_days=10, perf="%Chg YTD", currency="USD")
def save_defaults(settings: dict): save_json("glco_defaults.json", settings)
def restore_defaults() -> dict:
    save_json("glco_defaults.json", DEFAULT_SETTINGS); return dict(DEFAULT_SETTINGS)
def load_defaults() -> dict: return load_json("glco_defaults.json", dict(DEFAULT_SETTINGS))