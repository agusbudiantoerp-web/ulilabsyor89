"""
CPFC - Commodity Price Forecasts
Replika: Export | Disclaimer ; Contributor Name (Composite, Browse) ; Category (Metals and Minerals/Energy/Agriculture) ;
As of [tanggal] ; Ticker Type (Actual) ; checkbox Show Forward Prices ; tab Overview | Curve Analysis ;
kolom Spot, Q4 26..Q3 27, 2026..2029 ; per komoditas 3 baris: harga (forward), Forecast (Median), Diff (Median - Curr).

SUMBER FORECAST:  (1) file konsensus Anda  data/consensus_commodity.csv (kolom: commodity,period,median,low,high,n)
                  (2) jika tidak ada -> model mean-reversion transparan (BUKAN konsensus analis; diberi label).
"""
from __future__ import annotations
import datetime as dt, os
import numpy as np, pandas as pd
from .core import fetch, yf_history, DATA_DIR, warn
from .glco import contract_tickers, MONTH_CODES

# (kategori, subgrup, nama, satuan, spot(prov,id,faktor), root, suffix)
CATALOG = [
 ("Metals and Minerals", "Precious", "Gold $/t oz", ("yf", "GC=F", 1), "GC", "CMX"), ("Metals and Minerals", "Precious", "Silver $/t oz", ("yf", "SI=F", 1), "SI", "CMX"),
 ("Metals and Minerals", "Precious", "Platinum $/t oz", ("yf", "PL=F", 1), "PL", "NYM"), ("Metals and Minerals", "Precious", "Palladium $/t oz", ("yf", "PA=F", 1), "PA", "NYM"),
 ("Metals and Minerals", "Precious", "Rhodium $/oz", None, None, None),
 ("Metals and Minerals", "Base", "Copper $/mt", ("yf", "HG=F", 2204.62), "HG", "CMX"), ("Metals and Minerals", "Base", "Nickel $/mt", ("fred", "PNICKUSDM", 1), None, None),
 ("Metals and Minerals", "Base", "Zinc $/mt", ("fred", "PZINCUSDM", 1), None, None), ("Metals and Minerals", "Base", "Lead $/mt", ("fred", "PLEADUSDM", 1), None, None),
 ("Metals and Minerals", "Base", "Tin $/mt", ("fred", "PTINUSDM", 1), None, None), ("Metals and Minerals", "Base", "Aluminum $/mt", ("yf", "ALI=F", 1), None, None),
 ("Metals and Minerals", "Base", "Alumina FOB Australia $/mt", None, None, None),
 ("Metals and Minerals", "Iron Ore, Steel, Steel Inputs", "Iron Ore 62% Fe CFR China $/mt", ("fred", "PIORECRUSDM", 1), None, None),
 ("Metals and Minerals", "Iron Ore, Steel, Steel Inputs", "US Steel - Rebar USD$/ST", None, None, None),
 ("Energy", "Oil", "WTI Crude $/bbl", ("yf", "CL=F", 1), "CL", "NYM"), ("Energy", "Oil", "Brent Crude $/bbl", ("yf", "BZ=F", 1), "BZ", "NYM"),
 ("Energy", "Gas", "Henry Hub Nat Gas $/mmbtu", ("yf", "NG=F", 1), "NG", "NYM"), ("Energy", "Products", "Heating Oil c/gal", ("yf", "HO=F", 100), "HO", "NYM"),
 ("Energy", "Products", "RBOB Gasoline c/gal", ("yf", "RB=F", 100), "RB", "NYM"),
 ("Agriculture", "Grains", "Corn c/bu", ("yf", "ZC=F", 1), "ZC", "CBT"), ("Agriculture", "Grains", "Soybeans c/bu", ("yf", "ZS=F", 1), "ZS", "CBT"),
 ("Agriculture", "Grains", "Wheat SRW c/bu", ("yf", "ZW=F", 1), "ZW", "CBT"), ("Agriculture", "Softs", "Sugar #11 c/lb", ("yf", "SB=F", 1), "SB", "NYB"),
 ("Agriculture", "Softs", "Coffee c/lb", ("yf", "KC=F", 1), "KC", "NYB"), ("Agriculture", "Softs", "Cotton c/lb", ("yf", "CT=F", 1), "CT", "NYB"),
 ("Agriculture", "Livestock", "Live Cattle c/lb", ("yf", "LE=F", 1), "LE", "CME"),
]
CATEGORIES = ["Metals and Minerals", "Energy", "Agriculture"]
CONTRIBUTORS = ["Contributor Composite"]

def _spot_history(spot) -> pd.Series:
    if not spot: return pd.Series(dtype=float)
    prov, sid, f = spot
    if prov == "yf":
        d = yf_history(sid, period="6y"); return d["Close"].dropna() * f if not d.empty else pd.Series(dtype=float)
    s = fetch(prov, sid); return s * f

def periods(asof: dt.date):
    q0 = (asof.month - 1) // 3 + 1; out = []; y = asof.year; q = q0
    for _ in range(4):
        out.append(("Q%d %s" % (q, str(y)[2:]), y, q)); q += 1
        if q > 4: q, y = 1, y + 1
    return out

def forward_curve(root, suffix, factor=1.0, n=30) -> pd.Series:
    """Harga kontrak berjangka n bulan ke depan (Yahoo: ROOT+bulan+tahun.BURSA). Kontrak yang tidak ada dilewati."""
    pts = {}
    for d, tk in contract_tickers(root, suffix, n):
        h = yf_history(tk, period="5d")
        if not h.empty and h["Close"].dropna().size: pts[pd.Timestamp(d)] = float(h["Close"].dropna().iloc[-1]) * factor
    return pd.Series(pts, dtype=float).sort_index()

def _consensus() -> pd.DataFrame:
    p = os.path.join(DATA_DIR, "consensus_commodity.csv")
    try: return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    except Exception: return pd.DataFrame()

def model_forecast(hist: pd.Series, spot: float, months_ahead: float, half_life=18.0) -> float:
    """ln F = ln L + (ln S - ln L) * 0.5^(h/hl);  L = rata-rata geometrik 5 tahun."""
    if hist.empty or not spot or spot <= 0: return np.nan
    L = float(np.exp(np.log(hist[hist > 0].tail(1260)).mean()))
    return float(np.exp(np.log(L) + (np.log(spot) - np.log(L)) * 0.5 ** (months_ahead / half_life)))

def cpfc_table(category="Metals and Minerals", asof: dt.date | None = None, show_forward=True) -> tuple[pd.DataFrame, dict]:
    """Return (DataFrame long-form: Subgroup, Commodity, Row, Spot, Q.., 2026..2029) , meta"""
    asof = asof or dt.date.today(); pers = periods(asof); years = [asof.year + i for i in range(4)]
    cons = _consensus(); rows = []; meta = {"forecast_source": "Model (mean-reversion)" if cons.empty else "File konsensus"}
    for cat, sub, name, spot, root, suffix in [c if len(c) == 6 else c + (None,) for c in CATALOG]:
        if cat != category: continue
        hist = _spot_history(spot); sp = float(hist.iloc[-1]) if len(hist) else np.nan
        fwd = pd.Series(dtype=float)
        if show_forward and root:
            fac = spot[2] if spot else 1
            fwd = forward_curve(root, suffix, fac)
        cols = ["Spot"] + [p[0] for p in pers] + [str(y) for y in years]
        price, fc, diff = {"Spot": sp}, {}, {}
        for lab, y, q in pers:
            ms = [pd.Timestamp(y, m, 1) for m in range(3 * q - 2, 3 * q + 1)]
            v = fwd.reindex(ms).dropna().mean() if len(fwd) else np.nan
            price[lab] = v
            mid = (dt.date(y, 3 * q - 1, 15) - asof).days / 30.4
            c = cons[(cons.commodity == name) & (cons.period == lab)] if not cons.empty else pd.DataFrame()
            fc[lab] = float(c["median"].iloc[0]) if len(c) else model_forecast(hist, sp, max(mid, 0))
        for y in years:
            ms = [pd.Timestamp(y, m, 1) for m in range(1, 13)]
            vals = []
            for m in ms:   # bulan lampau: rata-rata bulanan aktual; bulan depan: kurva forward (ffill)
                if hist.empty: vals.append(np.nan)
                elif m <= pd.Timestamp(asof):
                    seg = hist[(hist.index.year == m.year) & (hist.index.month == m.month)]
                    vals.append(seg.mean() if len(seg) else np.nan)
                else: vals.append(fwd.get(m, np.nan))
            price[str(y)] = pd.Series(vals).ffill().mean() if len(fwd) or any(pd.notna(vals)) else np.nan
            c = cons[(cons.commodity == name) & (cons.period == str(y))] if not cons.empty else pd.DataFrame()
            mid = max((dt.date(y, 7, 1) - asof).days / 30.4, 0)
            fc[str(y)] = float(c["median"].iloc[0]) if len(c) else model_forecast(hist, sp, mid)
        for k in cols[1:]:
            base = price.get(k) if pd.notna(price.get(k, np.nan)) else sp
            diff[k] = fc.get(k, np.nan) - base if pd.notna(fc.get(k, np.nan)) else np.nan
        rows.append({"Subgroup": sub, "Commodity": name, "Row": "Price", **price})
        rows.append({"Subgroup": sub, "Commodity": name, "Row": "Forecast (Median)", **fc})
        rows.append({"Subgroup": sub, "Commodity": name, "Row": "Diff (Median - Curr)", **diff})
    return pd.DataFrame(rows), meta

def curve_analysis(name: str) -> pd.DataFrame:
    """Tab 'Curve Analysis': kurva forward + roll yield tahunan + posisi vs forecast model."""
    for cat, sub, nm, spot, root, suffix in [c if len(c) == 6 else c + (None,) for c in CATALOG]:
        if nm != name or not root: continue
        fac = spot[2] if spot else 1; fwd = forward_curve(root, suffix, fac); hist = _spot_history(spot)
        if fwd.empty: return pd.DataFrame()
        sp = float(hist.iloc[-1]) if len(hist) else fwd.iloc[0]
        df = pd.DataFrame({"Contract month": fwd.index.strftime("%b %Y"), "Forward": fwd.values})
        df["vs Spot %"] = (df["Forward"] / sp - 1) * 100
        months = np.arange(1, len(df) + 1); df["Annualized carry %"] = ((df["Forward"] / sp) ** (12 / months) - 1) * 100
        df["Model forecast"] = [model_forecast(hist, sp, m) for m in months]
        return df
    return pd.DataFrame()

def save_consensus_template():
    p = os.path.join(DATA_DIR, "consensus_commodity.csv")
    if not os.path.exists(p):
        pd.DataFrame([{"commodity": "Gold $/t oz", "period": "Q4 26", "median": np.nan, "low": np.nan, "high": np.nan, "n": np.nan}]).to_csv(p, index=False)
    return p