"""
MODL - Company Financials (konsensus vs broker)
Replika: Interactive Calculator | Entitlements | Export | Settings ; "Peer Comparison: Banking | KPIC » | Earnings: tgl | EVTS »" ;
tab Single Period | Multiple Periods | Single Measure ; Period [2027] [Annual] ; Compare [Brokers vs Consensus] ; Sort [Detail] ;
kolom Metric | Consensus | (jumlah analis) | Low | Distribution | High | per-broker (Analyst, Recommendation, Download Model, Table Data Date, nilai, % vs konsensus).
Metrik: Highlights (EPS, Net Revenue, NIM, ROE, CASA, CET1, Total CAR, NPL, NPL ratio, PLL, Loan Coverage, NII, Adj. Net Income),
Company Operating Metrics (NIM, Efficiency, ROA, ROE, CASA, Avg Loans/Avg Earning Assets), Balance Sheet & Cash Flow (Regulatory Capital, RWA).

SUMBER: konsensus EPS & Revenue = Yahoo Finance (earnings_estimate / revenue_estimate / analyst_price_targets / upgrades_downgrades).
Estimasi per-broker per-metrik adalah data PROPRIETER Bloomberg -> diisi pengguna (editor/CSV) dan disimpan di data/broker_estimates.json.
"""
from __future__ import annotations
import datetime as dt
import numpy as np, pandas as pd
from .core import yf_attr, yf_info, load_json, save_json, warn, find_row
from . import fa

# (section, label, key, kind[pct|amt|ps|x], fa_source)
METRICS = [
 ("Highlights", "Adjusted Basic EPS", "eps", "ps"), ("Highlights", "Net Revenue", "netrev", "amt"), ("Highlights", "Net Interest Margin (%)", "nim", "pct"),
 ("Highlights", "Return on Equity (%)", "roe", "pct"), ("Highlights", "Current & Savings Deposit Ratio (%)", "casa", "pct"),
 ("Highlights", "Common Equity Tier 1 Ratio (%)", "cet1", "pct"), ("Highlights", "Total Capital Ratio (%)", "car", "pct"),
 ("Highlights", "Non-Performing Loans (NPL)", "npl", "amt"), ("Highlights", "NPL Ratio (%)", "npl_ratio", "pct"),
 ("Highlights", "Provision for Loan Losses (PLL)", "pll", "amt"), ("Highlights", "Loan Coverage Ratio (%)", "coverage", "pct"),
 ("Highlights", "Net Interest Income", "nii", "amt"), ("Highlights", "Adjusted Net Income", "ni", "amt"),
 ("Company Operating Metrics: Ratios (%)", "Net Interest Margin", "nim", "pct"), ("Company Operating Metrics: Ratios (%)", "Efficiency", "efficiency", "pct"),
 ("Company Operating Metrics: Ratios (%)", "Return on Assets (ROA)", "roa", "pct"), ("Company Operating Metrics: Ratios (%)", "Return on Equity (ROE)", "roe", "pct"),
 ("Company Operating Metrics: Ratios (%)", "Current & Savings Deposit Ratio", "casa", "pct"),
 ("Company Operating Metrics: Ratios (%)", "Avg. Loans/Avg. Earning Assets", "loan_ea", "pct"),
 ("Balance Sheet & Cash Flow Metrics", "Regulatory Capital", "reg_capital", "amt"), ("Balance Sheet & Cash Flow Metrics", "Risk-Weighted Assets (RWA)", "rwa", "amt"),
]
KEY_LABEL = {k: l for _, l, k, _ in METRICS}
COMPARE = ["Brokers vs Consensus", "Consensus Only", "Brokers vs Actuals"]
SORTS = ["Detail", "Alphabetical", "Broker Rating"]
TAB_NAMES = ["Single Period", "Multiple Periods", "Single Measure"]
REC_SCORE = {"strong buy": 5, "buy": 5, "outperform": 5, "overweight": 5, "add": 4, "accumulate": 4, "hold": 3, "neutral": 3, "market perform": 3,
             "equal-weight": 3, "reduce": 2, "underweight": 1, "underperform": 1, "sell": 1}

# ----------------------------------------------------------------------------- penyimpanan estimasi broker
def load_brokers(ticker) -> dict: return load_json("broker_estimates.json", {}).get(ticker, {})
def save_broker(ticker, broker, analyst="", rec="", model_date="", period_values: dict | None = None, model_url=""):
    """period_values = {'2027': {'eps': 542.0, 'nim': 5.42, ...}, '2026': {...}}"""
    s = load_json("broker_estimates.json", {}); b = s.setdefault(ticker, {}).setdefault(broker, {"periods": {}})
    b.update(analyst=analyst, rec=rec, model_date=model_date, model_url=model_url)
    for p, vals in (period_values or {}).items(): b["periods"].setdefault(str(p), {}).update({k: v for k, v in vals.items() if v is not None and v == v})
    save_json("broker_estimates.json", s)
def delete_broker(ticker, broker):
    s = load_json("broker_estimates.json", {}); s.get(ticker, {}).pop(broker, None); save_json("broker_estimates.json", s)
def template(brokers: list[str], year=2027) -> pd.DataFrame:
    """Template editor: baris = metrik, kolom = broker."""
    return pd.DataFrame({b: [np.nan] * len(METRICS) for b in brokers}, index=[f"{l} [{k}]" for _, l, k, _ in METRICS])
def import_matrix(ticker, year, df: pd.DataFrame, meta: dict | None = None):
    """df index 'label [key]' x kolom broker -> disimpan."""
    for b in df.columns:
        vals = {}
        for idx, v in df[b].items():
            if pd.notna(v) and "[" in str(idx): vals[str(idx).split("[")[-1].strip("]")] = float(v)
        m = (meta or {}).get(b, {}); save_broker(ticker, b, m.get("analyst", ""), m.get("rec", ""), m.get("model_date", ""), {str(year): vals}, m.get("model_url", ""))

# ----------------------------------------------------------------------------- konsensus Yahoo
def yahoo_consensus(ticker, year: int) -> dict:
    """{'eps': (avg,low,high,n), 'netrev': (avg,low,high,n)}  untuk FY tahun tsb (0y atau +1y)."""
    A, _ = fa.raw_statements(ticker)
    last_fy = max([c.year for c in A["IS"].columns], default=dt.date.today().year - 1); per = {last_fy + 1: "0y", last_fy + 2: "+1y"}.get(int(year))
    out = {}
    if per is None: return out
    for key, attr in (("eps", "earnings_estimate"), ("netrev", "revenue_estimate")):
        d = yf_attr(ticker, attr)
        try:
            r = d.loc[per]; out[key] = (float(r["avg"]), float(r["low"]), float(r["high"]), int(r["numberOfAnalysts"]))
        except Exception: pass
    return out

def rating_actions(ticker, n=30) -> pd.DataFrame:
    d = yf_attr(ticker, "upgrades_downgrades")
    if d is None or not hasattr(d, "empty") or d.empty: return pd.DataFrame()
    return d.head(n).reset_index()

def price_targets(ticker) -> dict:
    d = yf_attr(ticker, "analyst_price_targets"); return dict(d) if isinstance(d, dict) else {}

# ----------------------------------------------------------------------------- actual dari FA
def actual_metrics(ticker, periodicity="Annuals") -> dict[str, pd.Series]:
    """key -> Series(index=tahun). Dari FA (I/S, Ratios) + overrides."""
    out = {}
    try:
        isd = fa.fa_table(ticker, "I/S", "BBG Adjusted", periodicity, scale="Units", n_periods=10)
        rt = fa.fa_table(ticker, "Ratios", None, periodicity, scale="Units", n_periods=10)
    except Exception as e:
        warn(f"MODL actual: {e}"); return out
    def pick(df, needle):
        for i in df.index:
            if needle.lower() in i.strip().lower(): return df.loc[i]
        return None
    def to_year(s):
        s = s[[c for c in s.index if str(c).endswith(" Y")]]; s.index = [int(str(c)[:4]) for c in s.index]; return pd.to_numeric(s, errors="coerce")
    for key, df, needle in (("eps", isd, "EPS Diluted"), ("netrev", isd, "Net Revenue"), ("nii", isd, "Net Interest Income"), ("ni", isd, "Net Income, GAAP"),
                            ("pll", isd, "Provision for Loan Losses"), ("roe", rt, "Return on Equity"), ("roa", rt, "Return on Assets"), ("nim", rt, "Net Interest Margin"),
                            ("efficiency", rt, "Cost-to-Income"), ("casa", rt, "CASA"), ("npl_ratio", rt, "NPL"), ("coverage", rt, "Coverage")):
        if df is not None and not df.empty:
            s = pick(df, needle)
            if s is not None: out[key] = to_year(s)
    ov = load_json("overrides.json", {}).get(ticker, {})
    for key, ok in (("cet1", "tier1_common"), ("car", "total_capital"), ("casa", "casa"), ("npl_ratio", "npl_ratio"), ("coverage", "coverage"), ("rwa", "rwa"), ("reg_capital", "reg_capital"), ("npl", "npl")):
        if ok in ov and ov[ok]: out[key] = pd.Series({int(k): v for k, v in ov[ok].items()})
    return out

# ----------------------------------------------------------------------------- Single Period
def single_period(ticker, year=2027, compare="Brokers vs Consensus", sort="Detail", scale=1e9) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (tabel_metrik, meta_broker). tabel: Section, Metric, Consensus, #, Low, Distribution, High, lalu kolom '<Broker>' & '<Broker> Δ%'."""
    brokers = load_brokers(ticker); yc = yahoo_consensus(ticker, year); act = actual_metrics(ticker)
    names = list(brokers)
    if sort == "Alphabetical": names = sorted(names)
    elif sort == "Broker Rating": names = sorted(names, key=lambda b: -REC_SCORE.get(str(brokers[b].get("rec", "")).lower(), 0))
    meta = pd.DataFrame([{"Broker": b, "Analyst": brokers[b].get("analyst", ""), "Recommendation": brokers[b].get("rec", ""),
                          "Model": brokers[b].get("model_url", ""), "Table Data Date": brokers[b].get("model_date", "")} for b in names])
    rows = []
    for sec, label, key, kind in METRICS:
        vals = {b: brokers[b]["periods"].get(str(year), {}).get(key) for b in names}
        v = [x for x in vals.values() if x is not None]
        if key in yc: cons, n, lo, hi = yc[key][0], yc[key][3], yc[key][1], yc[key][2]
        elif v: cons, n, lo, hi = float(np.mean(v)), len(v), float(min(v)), float(max(v))
        else: cons = n = lo = hi = np.nan
        if key in ("netrev", "nii", "ni", "pll", "npl", "reg_capital", "rwa") and key in yc: pass
        div = (cons - lo) / (hi - lo) * 100 if pd.notna(cons) and pd.notna(hi) and hi > lo else np.nan
        row = {"Section": sec, "Metric": label, "Consensus": cons, "#": n, "Low": lo, "Distribution": div, "High": hi}
        if compare == "Brokers vs Actuals": row["Last Actual"] = act.get(key, pd.Series(dtype=float)).get(int(year) - 1, np.nan) if key in act else np.nan
        if compare != "Consensus Only":
            for b in names:
                x = vals[b]; row[b] = x if x is not None else np.nan
                ref = row.get("Last Actual", np.nan) if compare == "Brokers vs Actuals" else cons
                row[b + " Δ%"] = (x / ref - 1) * 100 if x is not None and pd.notna(ref) and ref else np.nan
        rows.append(row)
    return pd.DataFrame(rows), meta

# ----------------------------------------------------------------------------- Multiple Periods
def multiple_periods(ticker, years: list[int]) -> pd.DataFrame:
    """Untuk tiap metrik: aktual (tahun lampau) dan konsensus (tahun mendatang) berdampingan."""
    brokers = load_brokers(ticker); act = actual_metrics(ticker); rows = []
    for sec, label, key, kind in METRICS:
        row = {"Section": sec, "Metric": label}
        for y in years:
            a = act.get(key, pd.Series(dtype=float)).get(y, np.nan) if key in act else np.nan
            yc = yahoo_consensus(ticker, y)
            vals = [b["periods"].get(str(y), {}).get(key) for b in brokers.values()]; vals = [x for x in vals if x is not None]
            est = yc[key][0] if key in yc else (float(np.mean(vals)) if vals else np.nan)
            row[f"{y}"] = a if pd.notna(a) else est; row[f"{y} src"] = "A" if pd.notna(a) else ("E" if pd.notna(est) else "")
        rows.append(row)
    return pd.DataFrame(rows)

# ----------------------------------------------------------------------------- Single Measure
def single_measure(ticker, key: str, years: list[int]) -> pd.DataFrame:
    """Satu metrik: aktual + konsensus + tiap broker sepanjang tahun."""
    brokers = load_brokers(ticker); act = actual_metrics(ticker).get(key, pd.Series(dtype=float)); rows = []
    for y in years:
        r = {"Year": y, "Actual": act.get(y, np.nan)}; yc = yahoo_consensus(ticker, y)
        vals = {b: v["periods"].get(str(y), {}).get(key) for b, v in brokers.items()}
        vv = [x for x in vals.values() if x is not None]
        r["Consensus"] = yc[key][0] if key in yc else (float(np.mean(vv)) if vv else np.nan)
        r["Low"] = yc[key][1] if key in yc else (min(vv) if vv else np.nan); r["High"] = yc[key][2] if key in yc else (max(vv) if vv else np.nan)
        r.update({b: (x if x is not None else np.nan) for b, x in vals.items()}); rows.append(r)
    return pd.DataFrame(rows).set_index("Year")

# ----------------------------------------------------------------------------- header, kalkulator, entitlements
def header(ticker) -> dict:
    i = yf_info(ticker); cal = yf_attr(ticker, "calendar"); ed = None
    try:
        e = cal.get("Earnings Date") if isinstance(cal, dict) else None
        ed = e[0] if isinstance(e, (list, tuple)) and e else e
    except Exception: pass
    return {"name": i.get("longName", ticker), "currency": i.get("financialCurrency") or i.get("currency"), "industry": i.get("industry"),
            "peer_group": i.get("industry") or i.get("sector"), "next_earnings": str(ed) if ed else None}

def interactive_calculator(price: float, eps: float, target_pe: float, bvps: float | None = None, target_pb: float | None = None, dps: float | None = None) -> dict:
    out = {"Implied P/E": price / eps if eps else np.nan, "Target price (P/E)": eps * target_pe}
    out["Upside % (P/E)"] = (out["Target price (P/E)"] / price - 1) * 100 if price else np.nan
    if bvps and target_pb: out.update({"Implied P/B": price / bvps, "Target price (P/B)": bvps * target_pb, "Upside % (P/B)": (bvps * target_pb / price - 1) * 100})
    if dps: out["Dividend yield %"] = dps / price * 100
    return out

def entitlements(ticker) -> pd.DataFrame:
    b = load_brokers(ticker); yc = yahoo_consensus(ticker, dt.date.today().year + 1)
    return pd.DataFrame([
        ("Konsensus EPS / Revenue", "Yahoo Finance", "Tersedia" if yc else "Tidak tersedia untuk ticker ini"),
        ("Rating & target broker (agregat)", "Yahoo Finance", "Tersedia" if price_targets(ticker) else "Tidak tersedia"),
        ("Estimasi per-broker per-metrik", "Input pengguna (data/broker_estimates.json)", f"{len(b)} broker"),
        ("Download Model (Excel broker)", "Proprietary Bloomberg", "Isi URL model manual jika ada"),
        ("Aktual laporan keuangan", "Yahoo Finance + overrides.json", "Tersedia (parsial)")], columns=["Data", "Sumber", "Status"])