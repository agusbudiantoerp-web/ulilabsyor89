"""
FA - Financial Analysis  (contoh BBCA IJ Equity)
Menu utama : 1) Key Stats 2) I/S 3) B/S 4) C/F 5) Ratios 6) Segments 7) Addl 8) ESG 9) Custom 10) Shared
Sub Key Stats: BBG Adj Highlights | BBG GAAP Highlights | Company Model | Earnings | Multiples | Per Share | Stock Value
Sub I/S      : BBG Adjusted | BBG GAAP | As Reported | Reconciliation | SBC & Amort | Adj % | GAAP % | FDIC
Kontrol      : Actions, Export, Settings, Periodicity (Annuals/Quarterly/Semi-Annual/LTM), Periods (n), Cur (FRC = reporting currency).
Sumber       : Yahoo Finance (yfinance). Item yang tidak ada di Yahoo (Tier-1, NPL, segmen) -> isi via data/overrides.json / CSV.
"""
from __future__ import annotations
import datetime as dt
import numpy as np, pandas as pd
from .core import (yf_attr, yf_info, yf_history, fx_convert_series, find_row, load_json, save_json, warn, pct)

MAIN_TABS = ["Key Stats", "I/S", "B/S", "C/F", "Ratios", "Segments", "Addl", "ESG", "Custom", "Shared"]
KS_SUBS = ["BBG Adj Highlights", "BBG GAAP Highlights", "Company Model", "Earnings", "Multiples", "Per Share", "Stock Value"]
IS_SUBS = ["BBG Adjusted", "BBG GAAP", "As Reported", "Reconciliation", "SBC & Amort", "Adj %", "GAAP %", "FDIC"]
PERIODICITY = ["Annuals", "Quarterly", "Semi-Annual", "LTM"]
SCALES = {"Units": 1, "Thousands": 1e3, "Millions": 1e6, "Billions": 1e9, "Trillions": 1e12}

# ----------------------------------------------------------------------------- statements
def _asc(df):
    if df is None or not hasattr(df, "empty") or df.empty: return pd.DataFrame()
    d = df.copy(); d.columns = pd.to_datetime(d.columns); return d.reindex(sorted(d.columns), axis=1).apply(pd.to_numeric, errors="coerce")

def raw_statements(ticker):
    A = {k: _asc(yf_attr(ticker, n)) for k, n in (("IS", "income_stmt"), ("BS", "balance_sheet"), ("CF", "cashflow"))}
    Q = {k: _asc(yf_attr(ticker, "quarterly_" + n)) for k, n in (("IS", "income_stmt"), ("BS", "balance_sheet"), ("CF", "cashflow"))}
    return A, Q

def _is_stock_row(name: str) -> bool:
    n = str(name).lower(); return "shares" in n or "average" in n

def _ltm(q: pd.DataFrame, kind: str) -> pd.Series:
    if q.empty: return pd.Series(dtype=float)
    if kind == "BS": return q.iloc[:, -1]
    if q.shape[1] < 4: return pd.Series(np.nan, index=q.index)
    s = q.iloc[:, -4:].sum(axis=1, min_count=4)
    for i in q.index:
        if _is_stock_row(i): s[i] = q.iloc[:, -1][i]
    return s

def periodize(A, Q, periodicity: str) -> dict:
    out = {}
    for k in ("IS", "BS", "CF"):
        a, q = A[k], Q[k]
        if periodicity == "Annuals":
            d = a.copy()
            if not q.empty and not a.empty and q.columns[-1] > a.columns[-1]: d[q.columns[-1]] = _ltm(q, k); d.attrs["ltm"] = q.columns[-1]
            out[k] = d
        elif periodicity == "Quarterly": out[k] = q
        elif periodicity == "LTM":
            out[k] = pd.DataFrame({q.columns[-1]: _ltm(q, k)}) if not q.empty else pd.DataFrame()
        else:   # Semi-Annual
            if q.empty: out[k] = q; continue
            if k == "BS": out[k] = q[[c for c in q.columns if c.month in (6, 12)]]; continue
            cols = {}; qs = list(q.columns)
            for i, c in enumerate(qs):
                if c.month in (6, 12) and i >= 1: cols[c] = q.iloc[:, i - 1:i + 1].sum(axis=1, min_count=2)
            out[k] = pd.DataFrame(cols)
    return out

# ----------------------------------------------------------------------------- konteks harga/estimasi
def estimates(ticker, last_fy: int) -> dict:
    e, r = yf_attr(ticker, "earnings_estimate"), yf_attr(ticker, "revenue_estimate")
    out = {"eps": {}, "rev": {}, "eps_g": {}, "rev_g": {}}
    for per, off in (("0y", 1), ("+1y", 2)):
        y = last_fy + off
        try: out["eps"][y] = float(e.loc[per, "avg"]); out["eps_g"][y] = float(e.loc[per, "growth"]) * 100
        except Exception: pass
        try: out["rev"][y] = float(r.loc[per, "avg"]); out["rev_g"][y] = float(r.loc[per, "growth"]) * 100
        except Exception: pass
    return out

def px_at(px: pd.Series, d) -> float:
    if px.empty: return np.nan
    s = px[px.index <= pd.Timestamp(d)]
    return float(s.iloc[-1]) if len(s) else np.nan

def make_ctx(ticker, cols):
    px = yf_history(ticker, period="max")["Close"] if not yf_history(ticker, period="max").empty else pd.Series(dtype=float)
    divs = yf_attr(ticker, "dividends"); divs = divs if isinstance(divs, pd.Series) else pd.Series(dtype=float)
    if len(divs): divs.index = pd.to_datetime(divs.index).tz_localize(None) if divs.index.tz is None else divs.index.tz_convert(None)
    return dict(px=px, divs=divs, cols=list(cols), ticker=ticker, info=yf_info(ticker), ov=load_json("overrides.json", {}).get(ticker, {}))

# ----------------------------------------------------------------------------- helper spesifikasi baris
NA = lambda L: pd.Series(np.nan, index=next(iter(L.values())).index) if L else pd.Series(dtype=float)
def _s(L, k): return L.get(k, pd.Series(dtype=float))
def growth(k): return lambda L, X, C: _s(L, k).pct_change(fill_method=None) * 100 if len(_s(L, k)) else pd.Series(dtype=float)
def ratio(a, b, mult=100): return lambda L, X, C: _s(L, a) / _s(L, b) * mult
def diff(a, b): return lambda L, X, C: _s(L, a) - _s(L, b)
def avg_ratio(a, b, mult=100):   # a / rata-rata b (akhir periode & awal)
    return lambda L, X, C: _s(L, a) / ((_s(L, b) + _s(L, b).shift(1)) / 2).fillna(_s(L, b)) * mult
def override(key): 
    def f(L, X, C):
        d = C["ov"].get(key, {}); idx = next(iter(L.values())).index if L else pd.DatetimeIndex([])
        return pd.Series([d.get(str(c.year), d.get(c.strftime("%Y-%m-%d"), np.nan)) for c in idx], index=idx, dtype=float)
    return f
def px_end(L, X, C): 
    idx = next(iter(L.values())).index; return pd.Series([px_at(C["px"], c) for c in idx], index=idx)
def mcap(L, X, C):
    sh = _s(L, "shares").replace(0, np.nan); return px_end(L, X, C) * sh

# (id, label, depth, spec, kind)   spec = [alias...] atau callable(L, X, C) ;  kind: amt | pct | ps | x
IS_ADJ = [
 ("nii", "+ Net Interest Income", 0, ["Net Interest Income"], "amt"),
 ("tii", "+ Total Interest Income", 1, ["Interest Income", "Total Interest Income"], "amt"),
 ("tie", "- Total Interest Expense", 1, ["Interest Expense", "Total Interest Expense"], "amt"),
 ("nonii", "+ Adjusted Total Non-Interest Income", 0, ["Non Interest Income", "Total Non Interest Income", "Other Non Interest Income"], "amt"),
 ("fees", "+ Commissions & Fees Earned", 1, ["Fees And Commissions", "Fee Income", "Commission Income"], "amt"),
 ("trad", "+ Trading Securities G/L", 1, ["Gain Loss On Sale Of Security", "Trading Gain Loss", "Gain On Sale Of Security"], "amt"),
 ("netrev", "Net Revenue", 0, lambda L, X, C: X(["Total Revenue", "Operating Revenue"]).where(lambda s: s.notna(), _s(L, "nii") + _s(L, "nonii")), "amt"),
 ("prov", "- Provision for Loan Losses", 0, ["Provision For Loan Lease And Other Losses", "Provision For Credit Losses", "Provision for Loan Losses"], "amt"),
 ("netrevap", "Net Revenue after Provisions", 0, diff("netrev", "prov"), "amt"),
 ("nie", "- Total Non-Interest Expense", 0, ["Non Interest Expense", "Total Non Interest Expense", "Operating Expense", "Total Expenses"], "amt"),
 ("opinc", "Operating Income (Loss)", 0, lambda L, X, C: X(["Operating Income"]).where(lambda s: s.notna(), _s(L, "netrevap") - _s(L, "nie")), "amt"),
 ("pretax", "Pretax Income (Loss), Adjusted", 0, ["Pretax Income"], "amt"),
 ("tax", "- Income Tax Expense (Benefit)", 0, ["Tax Provision", "Income Tax Expense"], "amt"),
 ("cont", "Income (Loss) from Cont Ops", 0, ["Net Income Continuous Operations"], "amt"),
 ("mi", "- Minority Interest", 0, ["Minority Interests"], "amt"),
 ("ni", "Net Income, GAAP", 0, ["Net Income Common Stockholders", "Net Income"], "amt"),
 ("eps_b", "EPS Basic", 0, ["Basic EPS"], "ps"), ("eps_d", "EPS Diluted", 0, ["Diluted EPS"], "ps"),
 ("sh_b", "Basic Weighted Avg Shares", 0, ["Basic Average Shares"], "amt"), ("sh_d", "Diluted Weighted Avg Shares", 0, ["Diluted Average Shares"], "amt"),
]
IS_GAAP = [r for r in IS_ADJ if r[0] not in ("trad",)]
IS_ASREP = [("rev", "Total Revenue", 0, ["Total Revenue", "Operating Revenue"], "amt"), ("opex", "Operating Expense", 0, ["Operating Expense", "Total Expenses"], "amt"),
            ("opinc", "Operating Income", 0, ["Operating Income"], "amt"), ("pretax", "Pretax Income", 0, ["Pretax Income"], "amt"),
            ("tax", "Tax Provision", 0, ["Tax Provision"], "amt"), ("ni_cont", "Net Income Continuous Operations", 0, ["Net Income Continuous Operations"], "amt"),
            ("ni", "Net Income Common Stockholders", 0, ["Net Income Common Stockholders", "Net Income"], "amt"), ("eps_b", "Basic EPS", 0, ["Basic EPS"], "ps"),
            ("eps_d", "Diluted EPS", 0, ["Diluted EPS"], "ps"), ("ebitda", "EBITDA", 0, ["EBITDA"], "amt"), ("ebit", "EBIT", 0, ["EBIT"], "amt")]
IS_RECON = IS_ADJ[:0] + [
 ("pretax_adj", "Pretax Income, Adjusted", 0, ["Pretax Income"], "amt"), ("abn", "- Abnormal Losses (Gains)", 0, ["Total Unusual Items", "Special Income Charges", "Other Special Charges"], "amt"),
 ("pretax_gaap", "Pretax Income, GAAP", 0, lambda L, X, C: _s(L, "pretax_adj") - _s(L, "abn").fillna(0), "amt"),
 ("tax", "- Income Tax", 0, ["Tax Provision"], "amt"), ("ni", "Net Income, GAAP", 0, ["Net Income Common Stockholders", "Net Income"], "amt"),
 ("ni_norm", "Normalized Income", 0, ["Normalized Income"], "amt"), ("diff", "Adjusted - GAAP Net Income", 0, diff("ni_norm", "ni"), "amt")]
IS_SBC = [("da", "Depreciation & Amortization", 0, ["Reconciled Depreciation", "Depreciation And Amortization In Income Statement", "Depreciation Amortization Depletion"], "amt"),
          ("sbc", "Stock-Based Compensation", 0, ["Stock Based Compensation"], "amt"), ("amort", "Amortization of Intangibles", 0, ["Amortization Of Intangibles Income Statement", "Amortization"], "amt")]
IS_FDIC = [("note", "FDIC call-report data hanya untuk bank AS; untuk bank Indonesia gunakan laporan OJK/Publikasi Bank (unggah ke tab DS).", 0, lambda L, X, C: pd.Series(np.nan, index=C["cols"]), "amt")]

def pct_rows(base: list, ids):   # Adj % / GAAP % : tiap baris / Net Revenue
    return [(i, lab, d, (lambda i=i: lambda L, X, C: _s(L, i) / _s(L, "netrev") * 100)(), "pct") for i, lab, d, _, k in base if i in ids]

BS = [
 ("cash", "Cash & Cash Equivalents", 0, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Federal Funds Sold"], "amt"),
 ("invest", "Investments / Securities", 0, ["Investments And Advances", "Available For Sale Securities", "Investment Securities", "Held To Maturity Securities"], "amt"),
 ("loans", "Total Loans", 0, ["Gross Loan", "Loans", "Net Loan"], "amt"), ("allow", "- Allowance for Loan Losses", 1, ["Allowance For Loans And Lease Losses", "Allowance For Doubtful Accounts Receivable"], "amt"),
 ("netloans", "Net Loans", 1, ["Net Loan"], "amt"), ("ppe", "Net Fixed Assets", 0, ["Net PPE"], "amt"), ("gw", "Goodwill & Intangibles", 0, ["Goodwill And Other Intangible Assets", "Goodwill"], "amt"),
 ("assets", "Total Assets", 0, ["Total Assets"], "amt"),
 ("deposits", "Total Deposits", 0, ["Total Deposits", "Deposits"], "amt"), ("borrow", "Borrowings / Debt", 0, ["Total Debt", "Long Term Debt And Capital Lease Obligation", "Other Borrowings"], "amt"),
 ("liab", "Total Liabilities", 0, ["Total Liabilities Net Minority Interest"], "amt"), ("equity", "Common Equity (Book Value)", 0, ["Common Stock Equity", "Stockholders Equity"], "amt"),
 ("mi", "Minority Interest", 0, ["Minority Interest"], "amt"), ("tequity", "Total Equity", 0, ["Total Equity Gross Minority Interest"], "amt"),
 ("shares", "Shares Outstanding", 0, ["Ordinary Shares Number", "Share Issued"], "amt"),
]
CF = [
 ("ni", "Net Income", 0, ["Net Income From Continuing Operations", "Net Income"], "amt"), ("da", "Depreciation & Amortization", 0, ["Depreciation And Amortization", "Depreciation Amortization Depletion"], "amt"),
 ("prov", "Provision for Credit Losses", 0, ["Provision For Loan Lease And Other Losses", "Provision And Write Off Of Assets"], "amt"),
 ("wc", "Change in Working Capital", 0, ["Change In Working Capital"], "amt"), ("cfo", "Cash from Operations", 0, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], "amt"),
 ("capex", "Capital Expenditures", 0, ["Capital Expenditure"], "amt"), ("cfi", "Cash from Investing", 0, ["Investing Cash Flow", "Cash Flow From Continuing Investing Activities"], "amt"),
 ("div", "Dividends Paid", 0, ["Cash Dividends Paid", "Common Stock Dividend Paid"], "amt"), ("buyback", "Share Repurchases", 0, ["Repurchase Of Capital Stock", "Common Stock Payments"], "amt"),
 ("cff", "Cash from Financing", 0, ["Financing Cash Flow", "Cash Flow From Continuing Financing Activities"], "amt"),
 ("chg", "Net Change in Cash", 0, ["Changes In Cash"], "amt"), ("fcf", "Free Cash Flow", 0, ["Free Cash Flow"], "amt"),
]
# bantu Key Stats / Ratios: butuh baris dasar. Dibangun dari IS_ADJ + BS + CF (id unik per sumber -> prefix)
def _base_lines(P):
    """Hitung semua baris IS/BS/CF -> dict id -> Series (kunci BS/CF diberi prefiks agar tidak bentrok)."""
    allrows = pd.concat([P[k] for k in ("IS", "BS", "CF") if not P[k].empty]) if any(not P[k].empty for k in P) else pd.DataFrame()
    allrows = allrows[~allrows.index.duplicated(keep="first")]
    cols = sorted(set().union(*[set(P[k].columns) for k in P if not P[k].empty])) if not allrows.empty else []
    X = lambda al: find_row(allrows, al).reindex(cols)
    return allrows, cols, X

def evaluate(layout, allrows, cols, X, C, prefix="", seed=None):
    L = dict(seed or {}); out = {}
    for rid, label, depth, spec, kind in layout:
        try:
            s = X(spec) if isinstance(spec, list) else spec(L, X, C)
        except Exception as e:
            warn(f"FA row {label}: {e}"); s = pd.Series(np.nan, index=cols)
        s = pd.Series(s).reindex(cols).astype(float) if len(cols) else pd.Series(dtype=float)
        L[prefix + rid] = s; out[rid] = (label, depth, kind, s)
    return L, out

def _fmt_cols(cols, periodicity, ltm=None, est_years=()):
    labs = []
    for c in cols:
        if ltm is not None and c == ltm and periodicity == "Annuals": labs.append("Current/LTM")
        elif periodicity == "Annuals": labs.append(f"{c.year} Y")
        elif periodicity == "Quarterly": labs.append(f"{c.year} Q{(c.month - 1) // 3 + 1}")
        elif periodicity == "Semi-Annual": labs.append(f"{c.year} S{1 if c.month <= 6 else 2}")
        else: labs.append("LTM")
    return labs + [f"{y} Y Est" for y in est_years]

def _table(rows: dict, cols, periodicity, ltm, scale, est=None, est_years=(), hide_empty=False):
    labs = _fmt_cols(cols, periodicity, ltm, est_years); recs, kinds = [], []
    for rid, (label, depth, kind, s) in rows.items():
        vals = list(s.values)
        e = [np.nan] * len(est_years)
        if est:
            for i, y in enumerate(est_years): e[i] = est.get((rid, y), np.nan)
        if kind == "amt": vals = [v / scale if pd.notna(v) else v for v in vals]; e = [v / scale if pd.notna(v) else v for v in e]
        if hide_empty and all(pd.isna(v) for v in vals + e): continue
        recs.append(["    " * depth + label] + vals + e); kinds.append(kind)
    df = pd.DataFrame(recs, columns=["Item"] + labs).set_index("Item")
    df.attrs.update(period_end=[c.strftime("%m/%d/%Y") for c in cols] + [f"12/31/{y}" for y in est_years], kinds=kinds)
    return df

# ----------------------------------------------------------------------------- KEY STATS layouts
def KS_ADJ(gaap=False):
    ni_id = "ni"
    return [
     ("mcap", "Market Capitalization", 0, mcap, "amt"), ("bve", "Book Value of Equity", 0, lambda L, X, C: _s(L, "equity"), "amt"),
     ("dep", "Total Deposits", 0, lambda L, X, C: _s(L, "deposits"), "amt"), ("tl", "Total Loans", 0, lambda L, X, C: _s(L, "loans").where(lambda s: s.notna(), _s(L, "netloans")), "amt"),
     ("ta", "Total Assets", 0, lambda L, X, C: _s(L, "assets"), "amt"),
     ("nrev", "Net Revenue" + ("" if gaap else ", Adj"), 0, lambda L, X, C: _s(L, "netrev"), "amt"), ("nrev_g", "Growth %, YoY", 1, growth("nrev"), "pct"),
     ("pbp", "Prof Bef Prov" + ("" if gaap else ", Adj"), 0, diff("netrev", "nie"), "amt"), ("pbp_m", "Margin %", 1, ratio("pbp", "nrev"), "pct"),
     ("opi", "Operating Income" + ("" if gaap else ", Adj"), 0, lambda L, X, C: _s(L, "opinc"), "amt"), ("opi_m", "Margin %", 1, ratio("opi", "nrev"), "pct"),
     ("nia", "Net Income" + (", GAAP" if gaap else ", Adj"), 0, lambda L, X, C: _s(L, ni_id), "amt"), ("nia_m", "Margin %", 1, ratio("nia", "nrev"), "pct"),
     ("epsa", "EPS" + (", GAAP" if gaap else ", Adj"), 0, lambda L, X, C: _s(L, "eps_d").where(lambda s: s.notna(), _s(L, "eps_b")), "ps"), ("epsg", "Growth %, YoY", 1, growth("epsa"), "pct"),
     ("t1c", "Tier 1 Common Eqty %", 0, override("tier1_common"), "pct"), ("t1", "Tier 1 Capital Ratio %", 0, override("tier1"), "pct"),
     ("car", "Total Capital Ratio %", 0, override("total_capital"), "pct"),
    ]
RATIOS = [
 ("roe", "Return on Equity (avg) %", 0, avg_ratio("ni", "equity"), "pct"), ("roa", "Return on Assets (avg) %", 0, avg_ratio("ni", "assets"), "pct"),
 ("nim", "Net Interest Margin % (aprox. NII / rata-rata total aset)", 0, avg_ratio("nii", "assets"), "pct"),
 ("cir", "Cost-to-Income %", 0, ratio("nie", "netrev"), "pct"), ("ldr", "Loan-to-Deposit Ratio %", 0, ratio("loans", "deposits"), "pct"),
 ("eqa", "Equity / Assets %", 0, ratio("equity", "assets"), "pct"), ("nm", "Net Margin %", 0, ratio("ni", "netrev"), "pct"),
 ("cc", "Credit Cost % (provisi / avg. kredit)", 0, avg_ratio("prov", "loans"), "pct"),
 ("etr", "Effective Tax Rate %", 0, ratio("tax", "pretax"), "pct"),
 ("pay", "Dividend Payout % (|div paid| / NI)", 0, lambda L, X, C: _s(L, "cf_div").abs() / _s(L, "ni") * 100, "pct"),
 ("gl", "Loan Growth %", 0, growth("loans"), "pct"), ("gd", "Deposit Growth %", 0, growth("deposits"), "pct"), ("ga", "Asset Growth %", 0, growth("assets"), "pct"),
 ("gr", "Net Revenue Growth %", 0, growth("netrev"), "pct"), ("gn", "Net Income Growth %", 0, growth("ni"), "pct"),
 ("casa", "CASA Ratio %", 0, override("casa"), "pct"), ("npl", "NPL Ratio % (gross)", 0, override("npl_ratio"), "pct"), ("cov", "Loan Coverage Ratio %", 0, override("coverage"), "pct"),
]
def _dps(L, X, C):
    idx = next(iter(L.values())).index; d = C["divs"]
    out = []
    for i, c in enumerate(idx):
        lo = idx[i - 1] if i else c - pd.DateOffset(years=1)
        out.append(float(d[(d.index > lo) & (d.index <= c)].sum()) if len(d) else np.nan)
    return pd.Series(out, index=idx)
MULT = [
 ("px", "Price at Period End", 0, px_end, "ps"), ("pe", "P/E (x)", 0, lambda L, X, C: _s(L, "px") / _s(L, "eps_d").where(lambda s: s.notna(), _s(L, "eps_b")), "x"),
 ("pb", "P/B (x)", 0, lambda L, X, C: _s(L, "mcap") / _s(L, "equity"), "x"), ("ps_", "P/Sales (x)", 0, lambda L, X, C: _s(L, "mcap") / _s(L, "netrev"), "x"),
 ("dy", "Dividend Yield %", 0, lambda L, X, C: _dps(L, X, C) / _s(L, "px") * 100, "pct"), ("ey", "Earnings Yield %", 0, lambda L, X, C: 100 / _s(L, "pe"), "pct"),
]
PERSHARE = [
 ("eps", "EPS (diluted)", 0, lambda L, X, C: _s(L, "eps_d").where(lambda s: s.notna(), _s(L, "eps_b")), "ps"), ("bvps", "Book Value / Share", 0, lambda L, X, C: _s(L, "equity") / _s(L, "shares"), "ps"),
 ("dps", "Dividends / Share", 0, _dps, "ps"), ("rps", "Revenue / Share", 0, lambda L, X, C: _s(L, "netrev") / _s(L, "shares"), "ps"),
 ("cfps", "Operating Cash Flow / Share", 0, lambda L, X, C: _s(L, "cf_cfo") / _s(L, "shares"), "ps"), ("tbv", "Tangible BV / Share", 0, lambda L, X, C: (_s(L, "equity") - _s(L, "gw").fillna(0)) / _s(L, "shares"), "ps")]
STOCKVAL = [
 ("px", "Price at Period End", 0, px_end, "ps"), ("sh", "Shares Outstanding", 0, lambda L, X, C: _s(L, "shares"), "amt"),
 ("mc", "Market Capitalization", 0, mcap, "amt"), ("hi", "52W High (periode)", 0, lambda L, X, C: pd.Series([C["px"][(C["px"].index > c - pd.DateOffset(years=1)) & (C["px"].index <= c)].max() if len(C["px"]) else np.nan for c in next(iter(L.values())).index], index=next(iter(L.values())).index), "ps"),
 ("lo", "52W Low (periode)", 0, lambda L, X, C: pd.Series([C["px"][(C["px"].index > c - pd.DateOffset(years=1)) & (C["px"].index <= c)].min() if len(C["px"]) else np.nan for c in next(iter(L.values())).index], index=next(iter(L.values())).index), "ps")]

# ----------------------------------------------------------------------------- konversi mata uang
def _convert(P, cur_from, cur_to):
    if not cur_to or cur_to == "FRC" or cur_from == cur_to: return P, cur_from
    out = {}
    for k, d in P.items():
        if d.empty: out[k] = d; continue
        f = fx_convert_series(pd.Series(1.0, index=d.columns), cur_from, cur_to)
        out[k] = d.mul(f, axis=1)
        for i in d.index:
            if _is_stock_row(i): out[k].loc[i] = d.loc[i]
    return out, cur_to

# ----------------------------------------------------------------------------- API utama
def ticker_bar(ticker) -> dict:
    h = yf_history(ticker, period="5d"); info = yf_info(ticker)
    if h.empty: return {"ticker": ticker}
    last, prev = float(h["Close"].iloc[-1]), float(h["Close"].iloc[-2]) if len(h) > 1 else np.nan
    return {"ticker": ticker, "name": info.get("longName", ticker), "currency": info.get("currency"), "price": last, "chg": last - prev, "chg_pct": pct(last, prev),
            "volume": float(h["Volume"].iloc[-1]), "high": float(h["High"].iloc[-1]), "low": float(h["Low"].iloc[-1]), "bid": info.get("bid"), "ask": info.get("ask"),
            "next_earnings": info.get("earningsTimestamp"), "market_cap": info.get("marketCap"), "sector": info.get("sector"), "industry": info.get("industry")}

def fa_table(ticker: str, tab="Key Stats", sub=None, periodicity="Annuals", currency="FRC", scale="Billions", n_periods=10,
             hide_empty=False, custom_rows: list[str] | None = None) -> pd.DataFrame:
    """Hasil: DataFrame (index=item, kolom=periode). df.attrs: period_end, kinds, title, currency, scale."""
    A, Q = raw_statements(ticker); P = periodize(A, Q, periodicity)
    info = yf_info(ticker); fcur = info.get("financialCurrency") or info.get("currency") or "USD"
    P, cur = _convert(P, fcur, currency)
    sc = SCALES.get(scale, 1e9)
    allrows, cols, X = _base_lines(P)
    if not cols: return pd.DataFrame()
    cols = cols[-n_periods:] if periodicity != "LTM" else cols
    ltm = Q["IS"].columns[-1] if (periodicity == "Annuals" and not Q["IS"].empty and (A["IS"].empty or Q["IS"].columns[-1] > A["IS"].columns[-1])) else None
    C = make_ctx(ticker, cols)
    # baris dasar (IS/BS/CF) -> seed untuk Key Stats & Ratios
    seed, _ = evaluate(IS_ADJ, allrows, cols, X, C)
    seed, _ = evaluate(BS, allrows, cols, X, C, seed=seed)
    cf_seed, _ = evaluate(CF, allrows, cols, X, C)
    for k, v in cf_seed.items(): seed["cf_" + k] = v
    last_fy = max([c.year for c in A["IS"].columns], default=dt.date.today().year - 1)
    est = estimates(ticker, last_fy) if periodicity == "Annuals" else {}
    est_years = tuple(sorted(est.get("eps", {}) .keys() | est.get("rev", {}).keys())) if est else ()

    def run(layout, title, est_map=None, prefix=""):
        L, rows = evaluate(layout, allrows, cols, X, C, seed=seed)
        df = _table(rows, cols, periodicity, ltm, sc, est_map, est_years if est_map else (), hide_empty)
        df.attrs.update(title=title, currency=cur, scale=scale); return df

    def est_map_for(ids):
        m = {}; sh = find_row(P["IS"], ["Diluted Average Shares", "Basic Average Shares"]).dropna()
        shl = float(sh.iloc[-1]) if len(sh) else np.nan
        for y in est_years:
            if y in est.get("rev", {}): m[("nrev", y)] = m[("netrev", y)] = est["rev"][y]
            if y in est.get("rev_g", {}): m[("nrev_g", y)] = est["rev_g"][y]
            if y in est.get("eps", {}):
                m[("epsa", y)] = m[("eps_d", y)] = m[("eps", y)] = est["eps"][y]; m[("nia", y)] = m[("ni", y)] = est["eps"][y] * shl
                if y in est.get("eps_g", {}): m[("epsg", y)] = est["eps_g"][y]
            if ("nia", y) in m and ("nrev", y) in m: m[("nia_m", y)] = m[("nia", y)] / m[("nrev", y)] * 100
        return m

    if tab == "Key Stats":
        sub = sub or KS_SUBS[0]
        if sub == "BBG Adj Highlights": return run(KS_ADJ(False), "BBG Adj Highlights", est_map_for(None))
        if sub == "BBG GAAP Highlights": return run(KS_ADJ(True), "BBG GAAP Highlights", est_map_for(None))
        if sub == "Multiples": return run(MULT, "Multiples")
        if sub == "Per Share": return run(PERSHARE, "Per Share", est_map_for(None))
        if sub == "Stock Value": return run(STOCKVAL, "Stock Value")
        if sub == "Earnings": return earnings_table(ticker)
        if sub == "Company Model": return company_model(ticker)
    if tab == "I/S":
        sub = sub or IS_SUBS[0]
        if sub == "BBG Adjusted": return run(IS_ADJ, "I/S - BBG Adjusted", est_map_for(None))
        if sub == "BBG GAAP": return run(IS_GAAP, "I/S - BBG GAAP", est_map_for(None))
        if sub == "As Reported": return run(IS_ASREP, "I/S - As Reported")
        if sub == "Reconciliation": return run(IS_RECON, "I/S - Reconciliation")
        if sub == "SBC & Amort": return run(IS_SBC, "I/S - SBC & Amort")
        if sub == "Adj %": return run(pct_rows(IS_ADJ, ["nii", "nonii", "prov", "nie", "opinc", "pretax", "tax", "ni"]), "I/S - Adj % of Net Revenue")
        if sub == "GAAP %": return run(pct_rows(IS_GAAP, ["nii", "nonii", "prov", "nie", "opinc", "pretax", "tax", "ni"]), "I/S - GAAP % of Net Revenue")
        if sub == "FDIC": return run(IS_FDIC, "I/S - FDIC")
    if tab == "B/S": return run(BS, "Balance Sheet")
    if tab == "C/F": return run(CF, "Cash Flow")
    if tab == "Ratios": return run(RATIOS, "Ratios")
    if tab == "Custom":
        names = custom_rows or []
        lay = [(f"c{i}", n, 0, [n], "amt") for i, n in enumerate(names)]
        return run(lay, "Custom") if lay else pd.DataFrame()
    return pd.DataFrame()

def raw_item_names(ticker) -> list[str]:
    A, _ = raw_statements(ticker); return sorted(set().union(*[set(map(str, d.index)) for d in A.values() if not d.empty]))

# ----------------------------------------------------------------------------- Earnings
def earnings_table(ticker) -> pd.DataFrame:
    d = yf_attr(ticker, "earnings_dates")
    if d is None or not hasattr(d, "empty") or d.empty: return pd.DataFrame()
    d = d.copy(); d.index = pd.to_datetime(d.index).tz_localize(None) if d.index.tz is None else d.index.tz_convert(None)
    d.index.name = "Earnings Date"; d.attrs.update(title="Earnings (EPS actual vs estimate)", kinds=[])
    return d.sort_index(ascending=False)

# ----------------------------------------------------------------------------- Company Model
def company_model(ticker, years=5, rev_growth: float | None = None, net_margin: float | None = None, payout: float | None = None,
                  roe_cap=None) -> pd.DataFrame:
    """Model proyeksi sederhana & transparan (bisa diubah user): NI = Revenue x margin ; BV_t = BV_{t-1} + NI - Div."""
    A, _ = raw_statements(ticker)
    if A["IS"].empty: return pd.DataFrame()
    rev = find_row(A["IS"], ["Total Revenue", "Operating Revenue"]).dropna(); ni = find_row(A["IS"], ["Net Income Common Stockholders", "Net Income"]).dropna()
    eq = find_row(A["BS"], ["Common Stock Equity", "Stockholders Equity"]).dropna(); sh = find_row(A["BS"], ["Ordinary Shares Number", "Share Issued"]).dropna()
    if rev.empty or ni.empty or eq.empty: return pd.DataFrame()
    g = rev_growth if rev_growth is not None else float(((rev.iloc[-1] / rev.iloc[0]) ** (1 / max(len(rev) - 1, 1)) - 1) * 100)
    m = net_margin if net_margin is not None else float(ni.iloc[-1] / rev.iloc[-1] * 100)
    divs = yf_attr(ticker, "dividends"); last_year = rev.index[-1].year
    d_last = float(divs[pd.to_datetime(divs.index).year == last_year].sum()) if isinstance(divs, pd.Series) and len(divs) else 0.0
    shares = float(sh.iloc[-1]) if len(sh) else np.nan
    po = payout if payout is not None else (d_last * shares / float(ni.iloc[-1]) * 100 if ni.iloc[-1] else 50.0)
    px = float(yf_history(ticker, period="5d")["Close"].iloc[-1]) if not yf_history(ticker, period="5d").empty else np.nan
    rows, R_, B_ = [], float(rev.iloc[-1]), float(eq.iloc[-1])
    for i in range(1, years + 1):
        R_ *= 1 + g / 100; NI = R_ * m / 100; D = NI * po / 100; Bp = B_; B_ = B_ + NI - D
        rows.append({"Year": last_year + i, "Net Revenue": R_, "Growth %": g, "Net Income": NI, "Net Margin %": m, "EPS": NI / shares,
                     "DPS": D / shares, "Payout %": po, "BVPS": B_ / shares, "ROE (avg) %": NI / ((B_ + Bp) / 2) * 100,
                     "P/E @ px": px / (NI / shares) if shares and NI else np.nan, "P/B @ px": px / (B_ / shares) if shares else np.nan})
    df = pd.DataFrame(rows).set_index("Year"); df.attrs.update(title="Company Model", kinds=[], assumptions=dict(rev_growth=g, net_margin=m, payout=po))
    return df

# ----------------------------------------------------------------------------- tab 6-10
def segments(ticker) -> tuple[pd.DataFrame, str]:
    import os
    from .core import DATA_DIR
    p = os.path.join(DATA_DIR, f"segments_{ticker.replace('.', '_')}.csv")
    if os.path.exists(p): return pd.read_csv(p), ""
    i = yf_info(ticker)
    return pd.DataFrame([{"Segment": i.get("industry", "n/a"), "Revenue %": 100.0, "Sector": i.get("sector", "")}]), \
        f"Yahoo Finance tidak menyediakan segmen. Unggah CSV (Segment, Revenue %, ...) ke {p} atau lewat tab DS."

def addl(ticker) -> dict:
    i = yf_info(ticker); d = yf_attr(ticker, "dividends"); s = yf_attr(ticker, "splits")
    return {"profile": {k: i.get(k) for k in ("longName", "sector", "industry", "country", "website", "fullTimeEmployees", "sharesOutstanding",
                                                "floatShares", "marketCap", "beta", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "dividendRate", "dividendYield", "payoutRatio",
                                                "heldPercentInsiders", "heldPercentInstitutions", "recommendationKey", "targetMeanPrice")},
            "officers": pd.DataFrame(i.get("companyOfficers", []) or []), "dividends": d if isinstance(d, pd.Series) else pd.Series(dtype=float),
            "splits": s if isinstance(s, pd.Series) else pd.Series(dtype=float)}

def esg(ticker) -> pd.DataFrame:
    d = yf_attr(ticker, "sustainability")
    return d if hasattr(d, "empty") and not d.empty else pd.DataFrame()

def list_shared(): return load_json("fa_shared_views.json", {})
def save_shared(name, rows, tab="Custom"): v = list_shared(); v[name] = dict(tab=tab, rows=rows); save_json("fa_shared_views.json", v)
def delete_shared(name): v = list_shared(); v.pop(name, None); save_json("fa_shared_views.json", v)

def save_override(ticker, key, year_values: dict):
    """Isi manual metrik yang tak ada di Yahoo: tier1, tier1_common, total_capital, casa, npl_ratio, coverage.  year_values={'2025': 29.24}"""
    ov = load_json("overrides.json", {}); ov.setdefault(ticker, {}).setdefault(key, {}).update({str(k): v for k, v in year_values.items()}); save_json("overrides.json", ov)