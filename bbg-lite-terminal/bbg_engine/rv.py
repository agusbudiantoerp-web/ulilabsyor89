"""
RV   - Relative Valuation   : Comp Source | Region | Mkt Cap > | Curr ; Segment (Banks 100%) ; chart "Multiples - Premium to Whole Firm Comps"
                              (metric LF P/BV ..., 3M/6M/1Y/2Y/5Y) ; tab Overview | Comp Sheets | ESG | Markets | EPS Preview | Ownership | Credit | Custom
EQRV - Equity Relative Valuation : tab vs Comps | Group Dynamics | vs Self ; "Analysis of <TICKER> Multiples - Premium to Comps" :
       Current vs 2Y Avg Historical Premium (Current, Hist Avg, Diff, #SD, 3M Trend), 2Y Historical Premium Range (Low, High),
       Implied @ Hist Avg (Multiple, Price) ; "Summary of Current Multiples" (2Y Corr, Mkt Cap, LF P/BV, BF P/E, FY1 P/E, FY2 P/E).

CATATAN METODE
 * LF P/BV historis = harga / BVPS laporan terakhir (lag publikasi 45 hari) -> akurat sejauh laporan yahoo tersedia (~4-5 th).
 * BF / FY1 / FY2 P/E historis TIDAK tersedia gratis (butuh histori estimasi). Seri historis memakai PROKSI: EPS TTM x (1+g konsensus saat ini).
   Angka 'current' pada tabel ringkasan memakai estimasi konsensus sebenarnya.
 * Rata-rata comps menyertakan subjek, dan P/E <=0 atau >100 dibuang sebagai outlier (sama seperti tampilan abu-abu di Bloomberg).
"""
from __future__ import annotations
import datetime as dt
import numpy as np, pandas as pd
from .core import yf_history, yf_info, yf_attr, fx_history, fx_convert_series, find_row, warn, pct

PEER_UNIVERSE = {
 "Local": ["BBRI.JK", "BMRI.JK", "BBNI.JK", "BRIS.JK", "BNGA.JK", "PNBN.JK", "BDMN.JK", "BNLI.JK", "BNII.JK", "MEGA.JK", "BINA.JK", "BTPS.JK", "BJTM.JK", "BJBR.JK"],
 "Asia Pacific (Emerging)": ["BNII.JK", "SCB.BK", "BAY.BK", "TTB.BK", "UBP.PS", "UJJIVANSFB.NS", "BDO.PS", "PNBN.JK", "BANDHANBNK.NS", "KBANK.BK", "BPI.PS", "MBB.KL", "CIMB.KL", "PBBANK.KL", "BBRI.JK", "BMRI.JK"],
 "Asia Pacific": ["D05.SI", "O39.SI", "U11.SI", "8306.T", "8316.T", "1398.HK", "0939.HK", "055550.KS", "105560.KS", "CBA.AX", "WBC.AX", "HDFCBANK.NS", "ICICIBANK.NS", "BBRI.JK", "BMRI.JK"],
 "Global": ["JPM", "BAC", "WFC", "C", "HSBC", "BNP.PA", "SAN.MC", "ITUB", "D05.SI", "8306.T", "HDFCBANK.NS", "BBRI.JK", "BMRI.JK"],
}
COMP_SOURCES = ["BICS Best Fit (Algo)", "Custom List", "Region Universe (no ranking)"]
REGIONS = list(PEER_UNIVERSE) + ["Custom"]
TABS = ["Overview", "Comp Sheets", "ESG", "Markets", "EPS Preview", "Ownership", "Credit", "Custom"]
EQRV_TABS = ["vs Comps", "Group Dynamics", "vs Self"]
METRICS = ["LF P/BV", "BF P/E", "FY1 P/E", "FY2 P/E"]
RANGES = {"3M": 63, "6M": 126, "1Y": 252, "2Y": 504, "5Y": 1260}

# ----------------------------------------------------------------------------- util
def _per_usd(cur):
    if cur == "USD": return 1.0
    fx = fx_history(cur, "1mo"); return float(fx.iloc[-1]) if not fx.empty else np.nan
def to_cur(v, cur_from, cur_to):
    if v is None or pd.isna(v) or cur_from == cur_to: return v
    a, b = _per_usd(cur_from), _per_usd(cur_to)
    return v / a * b if a == a and b == b else v

def _px(t, period="5y"):
    """Ambil harga penutupan dengan indeks tanggal yang tervalidasi.

    Cache lama/provider dapat mengembalikan index non-datetime; normalisasi di
    batas modul agar seluruh analisis time-series menerima DatetimeIndex.
    """
    h = yf_history(t, period=period)
    if h is None or not hasattr(h, "empty") or h.empty:
        return pd.Series(dtype=float, name=t)
    try:
        close = h["Close"] if isinstance(h, pd.DataFrame) and "Close" in h.columns else h
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0] if close.shape[1] else pd.Series(dtype=float)
        s = pd.Series(close).copy()
        dates = pd.to_datetime(s.index, errors="coerce", utc=True)
        valid = ~pd.isna(dates)
        if not valid.any():
            warn(f"RV {t}: indeks harga bukan tanggal yang valid")
            return pd.Series(dtype=float, name=t)
        s = s.loc[valid]
        dates = dates[valid].tz_convert(None)
        s.index = pd.DatetimeIndex(dates)
        s = pd.to_numeric(s, errors="coerce").dropna()
        s = s[~s.index.duplicated(keep="last")].sort_index()
        s.name = t
        return s
    except Exception as e:
        warn(f"RV {t}: gagal normalisasi histori harga ({e})")
        return pd.Series(dtype=float, name=t)

def _step(points: pd.Series, idx: pd.DatetimeIndex, lag_days=45) -> pd.Series:
    if points is None or points.dropna().empty: return pd.Series(np.nan, index=idx)
    p = points.dropna().sort_index(); p.index = p.index + pd.Timedelta(days=lag_days)
    return p.reindex(p.index.union(idx)).ffill().reindex(idx)

def _fin_frames(t):
    return {n: (pd.concat([_asc(yf_attr(t, n)), _asc(yf_attr(t, "quarterly_" + n))], axis=1)) for n in ("balance_sheet", "income_stmt")}
def _asc(df):
    if df is None or not hasattr(df, "empty") or df.empty: return pd.DataFrame()
    d = df.copy(); d.columns = pd.to_datetime(d.columns); return d

# ----------------------------------------------------------------------------- input historis per ticker
def history_inputs(t: str) -> dict:
    info = yf_info(t); px = _px(t); tcur = info.get("currency", "USD"); fcur = info.get("financialCurrency", tcur)
    bs = pd.concat([_asc(yf_attr(t, "balance_sheet")), _asc(yf_attr(t, "quarterly_balance_sheet"))], axis=1)
    bs = bs.loc[:, ~bs.columns.duplicated()].sort_index(axis=1)
    ais, qis = _asc(yf_attr(t, "income_stmt")), _asc(yf_attr(t, "quarterly_income_stmt"))
    eq = find_row(bs, ["Common Stock Equity", "Stockholders Equity"]) if not bs.empty else pd.Series(dtype=float)
    sh = find_row(bs, ["Ordinary Shares Number", "Share Issued"]) if not bs.empty else pd.Series(dtype=float)
    sh = sh.fillna(info.get("sharesOutstanding", np.nan)) if len(sh) else sh
    bvps = (eq / sh) if len(eq) else pd.Series(dtype=float)
    if fcur != tcur and len(bvps): bvps = fx_convert_series(bvps.dropna(), fcur, tcur)
    # EPS TTM
    pts = {}
    if not ais.empty:
        e = find_row(ais, ["Diluted EPS", "Basic EPS"]); pts.update(e.dropna().to_dict())
    if not qis.empty:
        q = find_row(qis, ["Diluted EPS", "Basic EPS"]).dropna().sort_index()
        for i in range(3, len(q)): pts[q.index[i]] = float(q.iloc[i - 3:i + 1].sum())
    eps = pd.Series(pts).sort_index()
    if fcur != tcur and len(eps): eps = fx_convert_series(eps, fcur, tcur)
    # estimasi
    ee, re_ = yf_attr(t, "earnings_estimate"), yf_attr(t, "revenue_estimate")
    def g(d, per):
        try: return float(d.loc[per, "avg"]), float(d.loc[per, "growth"])
        except Exception: return np.nan, np.nan
    e0, g0 = g(ee, "0y"); e1, g1 = g(ee, "+1y")
    return dict(ticker=t, info=info, px=px, bvps=bvps, eps=eps, e0=e0, e1=e1, g0=g0, g1=g1, tcur=tcur, name=info.get("shortName") or info.get("longName") or t,
                mcap_native=info.get("marketCap", np.nan))

def multiples_series(inp: dict, idx: pd.DatetimeIndex | None = None) -> pd.DataFrame:
    px = inp["px"]; idx = px.index if idx is None else idx; p = px.reindex(idx).ffill()
    bv = _step(inp["bvps"], idx); eps = _step(inp["eps"], idx)
    g0 = inp["g0"] if pd.notna(inp["g0"]) else np.nan; g1 = inp["g1"] if pd.notna(inp["g1"]) else np.nan
    e_fy1 = eps * (1 + g0); e_fy2 = e_fy1 * (1 + g1)
    w = pd.Series([max(0.0, (dt.date(d.year, 12, 31) - d.date()).days / 365) for d in idx], index=idx)   # bobot sisa tahun FY1
    e_bf = w * e_fy1 + (1 - w) * e_fy2
    f = lambda a, b: (a / b).where(b > 0)
    return pd.DataFrame({"LF P/BV": f(p, bv), "BF P/E": f(p, e_bf), "FY1 P/E": f(p, e_fy1), "FY2 P/E": f(p, e_fy2)}, index=idx)

def _clean(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    for c in d.columns:
        if "P/E" in c: d[c] = d[c].where((d[c] > 0) & (d[c] < 100))
    return d

# ----------------------------------------------------------------------------- comps
def _weekly_returns(ticker: str, years=2) -> pd.Series:
    """Weekly returns dengan index datetime; hasil kosong bila histori tidak layak."""
    px = _px(ticker, f"{years}y")
    if px.empty or not isinstance(px.index, pd.DatetimeIndex):
        return pd.Series(dtype=float, name=ticker)
    try:
        weekly = px.resample("W-FRI").last().dropna()
        returns = weekly.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
        returns.name = ticker
        return returns
    except (TypeError, ValueError, AttributeError) as e:
        warn(f"RV correlation {ticker}: histori mingguan tidak tersedia ({e})")
        return pd.Series(dtype=float, name=ticker)


def peer_correlation(subject: str, comps: list[str], years=2) -> dict[str, float]:
    """Korelasi return mingguan; peer bermasalah dilewati tanpa menggagalkan halaman RV."""
    out: dict[str, float] = {}
    subject_returns = _weekly_returns(subject, years)
    for ticker in comps:
        peer_returns = _weekly_returns(ticker, years)
        if subject_returns.empty or peer_returns.empty:
            out[ticker] = np.nan
            continue
        aligned = pd.concat([subject_returns, peer_returns], axis=1, join="inner").dropna()
        if len(aligned) < 20:
            out[ticker] = np.nan
            continue
        corr = aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
        out[ticker] = float(corr) if pd.notna(corr) and np.isfinite(corr) else np.nan
    return out

def choose_comps(subject, source="BICS Best Fit (Algo)", region="Local", custom: list[str] | None = None, min_mcap=0.0, cur="IDR", max_n=10) -> list[str]:
    uni = custom if (region == "Custom" or source == "Custom List") and custom else PEER_UNIVERSE.get(region, [])
    uni = [u for u in dict.fromkeys(uni) if u.upper() != subject.upper()]
    if min_mcap:
        keep = []
        for u in uni:
            i = yf_info(u); mc = to_cur(i.get("marketCap"), i.get("currency", cur), cur)
            if mc is not None and not pd.isna(mc) and mc >= min_mcap: keep.append(u)
        uni = keep
    if source.startswith("BICS"):
        corr = peer_correlation(subject, uni); uni = sorted(uni, key=lambda u: -(corr.get(u) if pd.notna(corr.get(u)) else -9))
    return uni[:max_n]

# ----------------------------------------------------------------------------- RV : Overview & tab lain
def _ret(px, n): return (px.iloc[-1] / px.iloc[-n - 1] - 1) * 100 if len(px) > n else np.nan
def _ytd(px): 
    b = px[px.index < pd.Timestamp(dt.date.today().year, 1, 1)]
    return (px.iloc[-1] / b.iloc[-1] - 1) * 100 if len(b) else np.nan
def _ttm_div_yield(t, px):
    d = yf_attr(t, "dividends")
    if not isinstance(d, pd.Series) or d.empty or px.empty: return np.nan
    d.index = pd.to_datetime(d.index).tz_localize(None) if d.index.tz is None else d.index.tz_convert(None)
    return d[d.index > d.index.max() - pd.DateOffset(years=1)].sum() / px.iloc[-1] * 100 if d.index.max() > pd.Timestamp.now() - pd.DateOffset(years=1) else 0.0
def _growth(t, names):
    a = _asc(yf_attr(t, "income_stmt"))
    if a.empty: return np.nan
    s = find_row(a, names).dropna().sort_index()
    return (s.iloc[-1] / s.iloc[-2] - 1) * 100 if len(s) > 1 and s.iloc[-2] else np.nan

def snapshot(t: str, cur="IDR") -> dict:
    i = yf_info(t); px = _px(t, "2y"); tc = i.get("currency", cur)
    row = {"Ticker": t, "Name": (i.get("shortName") or i.get("longName") or t).upper(), "Local ccy": tc,
           "Mkt Cap": to_cur(i.get("marketCap"), tc, cur), "Last Px": to_cur(float(px.iloc[-1]), tc, cur) if len(px) else np.nan}
    row["Chg Pct 1D"] = _ret(px, 1); row["Chg Pct 1M"] = _ret(px, 21)
    row["Rev - 1 Yr Gr:Y"] = _growth(t, ["Total Revenue", "Operating Revenue"]); row["EPS - 1 Yr Gr:Y"] = _growth(t, ["Diluted EPS", "Basic EPS"])
    row["P/E"] = i.get("trailingPE", np.nan); roe = i.get("returnOnEquity"); row["ROE"] = roe * 100 if roe is not None else np.nan
    row["Dvd 12M Yld"] = _ttm_div_yield(t, px)
    return row

def rv_overview(subject, comps, cur="IDR") -> pd.DataFrame:
    rows = [snapshot(t, cur) for t in [subject] + comps]; df = pd.DataFrame(rows)
    med = {c: df[c].median() for c in df.columns if df[c].dtype.kind in "fi"}; med.update({"Ticker": "", "Name": "Median"})
    out = pd.concat([pd.DataFrame([med]), df], ignore_index=True); return out

def rv_comp_sheets(subject, comps, cur="IDR") -> pd.DataFrame:
    rows = []
    for t in [subject] + comps:
        a = _asc(yf_attr(t, "income_stmt")); b = _asc(yf_attr(t, "balance_sheet")); i = yf_info(t); fc = i.get("financialCurrency") or i.get("currency", cur)
        g = lambda df, n: (find_row(df, n).dropna().sort_index().iloc[-1] if not df.empty and len(find_row(df, n).dropna()) else np.nan)
        rev, ni, ta, eq = g(a, ["Total Revenue"]), g(a, ["Net Income Common Stockholders", "Net Income"]), g(b, ["Total Assets"]), g(b, ["Common Stock Equity", "Stockholders Equity"])
        dep = g(b, ["Total Deposits", "Deposits"]); ln = g(b, ["Gross Loan", "Net Loan", "Loans"])
        rows.append({"Ticker": t, "Name": i.get("shortName", t), "Revenue": to_cur(rev, fc, cur), "Net Income": to_cur(ni, fc, cur), "Net Margin %": ni / rev * 100 if rev else np.nan,
                     "Total Assets": to_cur(ta, fc, cur), "Equity": to_cur(eq, fc, cur), "ROA %": ni / ta * 100 if ta else np.nan, "Equity/Assets %": eq / ta * 100 if ta else np.nan,
                     "Loans/Deposits %": ln / dep * 100 if dep else np.nan})
    return pd.DataFrame(rows)

def rv_esg(subject, comps) -> pd.DataFrame:
    rows = []
    for t in [subject] + comps:
        d = yf_attr(t, "sustainability"); r = {"Ticker": t}
        if hasattr(d, "empty") and not d.empty:
            for k in ("totalEsg", "environmentScore", "socialScore", "governanceScore", "highestControversy", "esgPerformance"):
                if k in d.index: r[k] = d.loc[k].iloc[0]
        rows.append(r)
    return pd.DataFrame(rows)

def rv_markets(subject, comps) -> pd.DataFrame:
    rows = []
    for t in [subject] + comps:
        h = yf_history(t, period="2y"); i = yf_info(t)
        if h.empty: rows.append({"Ticker": t}); continue
        px = h["Close"].dropna(); hi, lo = px.tail(252).max(), px.tail(252).min()
        rows.append({"Ticker": t, "Last": px.iloc[-1], "1D %": _ret(px, 1), "1W %": _ret(px, 5), "1M %": _ret(px, 21), "3M %": _ret(px, 63), "6M %": _ret(px, 126), "YTD %": _ytd(px),
                     "1Y %": _ret(px, 252), "% from 52W High": (px.iloc[-1] / hi - 1) * 100, "% from 52W Low": (px.iloc[-1] / lo - 1) * 100, "Beta": i.get("beta", np.nan),
                     "Avg Vol 3M": h["Volume"].tail(63).mean(), "Volatility 90D %": px.pct_change().tail(90).std() * np.sqrt(252) * 100})
    return pd.DataFrame(rows)

def rv_eps_preview(subject, comps) -> pd.DataFrame:
    rows = []
    for t in [subject] + comps:
        inp = history_inputs(t); i = inp["info"]; ed = yf_attr(t, "earnings_dates")
        last_sur = np.nan; nxt = None
        try:
            ed = ed.copy(); ed.index = pd.to_datetime(ed.index).tz_localize(None) if ed.index.tz is None else ed.index.tz_convert(None)
            fut = ed[ed.index > pd.Timestamp.now()]; nxt = fut.index.min() if len(fut) else None
            past = ed[ed.index <= pd.Timestamp.now()].dropna(subset=["Reported EPS"]); last_sur = past["Surprise(%)"].iloc[0] if len(past) else np.nan
        except Exception: pass
        rows.append({"Ticker": t, "Next Earnings": nxt, "EPS TTM": inp["eps"].iloc[-1] if len(inp["eps"]) else np.nan, "EPS FY1 est": inp["e0"], "EPS FY2 est": inp["e1"],
                     "FY1 growth %": inp["g0"] * 100 if pd.notna(inp["g0"]) else np.nan, "FY2 growth %": inp["g1"] * 100 if pd.notna(inp["g1"]) else np.nan, "Last surprise %": last_sur,
                     "# analysts": i.get("numberOfAnalystOpinions", np.nan), "Rec": i.get("recommendationKey", ""), "Target mean": i.get("targetMeanPrice", np.nan)})
    return pd.DataFrame(rows)

def rv_ownership(subject, comps) -> pd.DataFrame:
    rows = []
    for t in [subject] + comps:
        i = yf_info(t); rows.append({"Ticker": t, "Insiders %": (i.get("heldPercentInsiders") or np.nan) * 100 if i.get("heldPercentInsiders") is not None else np.nan,
                                    "Institutions %": i.get("heldPercentInstitutions", np.nan) * 100 if i.get("heldPercentInstitutions") is not None else np.nan,
                                    "Float shares": i.get("floatShares", np.nan), "Shares out": i.get("sharesOutstanding", np.nan), "Short % float": i.get("shortPercentOfFloat", np.nan)})
    return pd.DataFrame(rows)

def rv_credit(subject, comps, cur="IDR") -> pd.DataFrame:
    rows = []
    for t in [subject] + comps:
        i = yf_info(t); b = _asc(yf_attr(t, "balance_sheet")); fc = i.get("financialCurrency") or i.get("currency", cur)
        g = lambda n: (find_row(b, n).dropna().sort_index().iloc[-1] if not b.empty and len(find_row(b, n).dropna()) else np.nan)
        ta, eq, debt = g(["Total Assets"]), g(["Common Stock Equity", "Stockholders Equity"]), g(["Total Debt"])
        rows.append({"Ticker": t, "Total Debt": to_cur(debt, fc, cur), "Debt/Equity %": debt / eq * 100 if eq else np.nan, "Assets/Equity (x)": ta / eq if eq else np.nan,
                     "Equity/Assets %": eq / ta * 100 if ta else np.nan, "Total Cash": to_cur(i.get("totalCash"), fc, cur), "Credit rating": "n/a (butuh S&P/Moody's/Fitch)"})
    return pd.DataFrame(rows)

def rv_custom(subject, comps, columns: list[str], cur="IDR") -> pd.DataFrame:
    parts = [rv_overview(subject, comps, cur).iloc[1:].set_index("Ticker"), rv_markets(subject, comps).set_index("Ticker"), rv_eps_preview(subject, comps).set_index("Ticker"),
             rv_credit(subject, comps, cur).set_index("Ticker"), rv_ownership(subject, comps).set_index("Ticker")]
    big = pd.concat([p.loc[:, ~p.columns.isin(["Name"])] for p in parts], axis=1); big = big.loc[:, ~big.columns.duplicated()]
    return big[[c for c in columns if c in big.columns]].reset_index()

def segment_info(subject) -> pd.DataFrame:
    i = yf_info(subject); return pd.DataFrame([{"Segment": i.get("industry", "n/a"), "Revenue %": 100.0}])

# ----------------------------------------------------------------------------- EQRV
def build_panel(subject, comps) -> tuple[dict, pd.DataFrame, dict[str, pd.DataFrame]]:
    inputs = {t: history_inputs(t) for t in [subject] + comps}
    idx = inputs[subject]["px"].index
    series = {t: _clean(multiples_series(inputs[t], idx)) for t in inputs}
    return inputs, pd.DataFrame(index=idx), series

def premium_series(series: dict, subject: str, metric: str) -> pd.DataFrame:
    """kolom: subject, comps_mean (incl. subject), premium % ."""
    M = pd.DataFrame({t: s[metric] for t, s in series.items()}); mean = M.mean(axis=1, skipna=True)
    out = pd.DataFrame({"subject": M[subject], "comps_mean": mean}); out["premium"] = (out["subject"] / out["comps_mean"] - 1) * 100
    return out

def eqrv_vs_comps(subject, comps, window="2Y", panel=None) -> dict:
    inputs, _, series = panel or build_panel(subject, comps); n = RANGES.get(window, 504); rows = []
    for m in METRICS:
        ps = premium_series(series, subject, m).dropna(); w = ps.tail(n)
        if w.empty: rows.append({"Metric": m}); continue
        cur, avg, sd = w["premium"].iloc[-1], w["premium"].mean(), w["premium"].std()
        cur_mult, mean_mult = w["subject"].iloc[-1], w["comps_mean"].iloc[-1]; imp_mult = mean_mult * (1 + avg / 100)
        px = inputs[subject]["px"].iloc[-1]
        rows.append({"Metric": m, "Current": cur, "Hist Avg": avg, "Diff": cur - avg, "# SD": (cur - avg) / sd if sd else np.nan, "3M Trend": w["premium"].tail(63).tolist(),
                     "Low": w["premium"].min(), "High": w["premium"].max(), "Implied Multiple": imp_mult, "Implied Price": px * imp_mult / cur_mult if cur_mult else np.nan})
    summ = summary_current(subject, comps, inputs)
    prem = {m: premium_series(series, subject, m).tail(RANGES.get(window, 504)) for m in METRICS}
    return dict(table=pd.DataFrame(rows), summary=summ, premium=prem, price=float(inputs[subject]["px"].iloc[-1]))

def _current_multiples(inp) -> dict:
    px = float(inp["px"].iloc[-1]) if len(inp["px"]) else np.nan; bv = inp["bvps"].dropna()
    e1, e2 = inp["e0"], inp["e1"]; now = dt.date.today(); w = (dt.date(now.year, 12, 31) - now).days / 365
    bf = w * e1 + (1 - w) * e2 if pd.notna(e1) and pd.notna(e2) else np.nan
    f = lambda a, b: a / b if pd.notna(b) and b > 0 else np.nan
    out = {"LF P/BV": f(px, bv.iloc[-1] if len(bv) else np.nan), "BF P/E": f(px, bf), "FY1 P/E": f(px, e1), "FY2 P/E": f(px, e2)}
    for k in ("BF P/E", "FY1 P/E", "FY2 P/E"):
        if pd.notna(out[k]) and not 0 < out[k] < 100: out[k + " (outlier)"] = out[k]; out[k] = np.nan
    return out

def summary_current(subject, comps, inputs=None, cur="IDR") -> pd.DataFrame:
    inputs = inputs or {t: history_inputs(t) for t in [subject] + comps}
    corr = peer_correlation(subject, comps); rows = []
    cm = {t: _current_multiples(inputs[t]) for t in inputs}
    for t in [subject] + comps:
        i = inputs[t]["info"]; rows.append({"Name": inputs[t]["name"], "Ticker": t, "2Y Corr": corr.get(t, np.nan), "Mkt Cap (IDR)": to_cur(i.get("marketCap"), i.get("currency", cur), cur),
                                           **{m: cm[t][m] for m in METRICS}})
    df = pd.DataFrame(rows); mean = {m: df[m].mean() for m in METRICS}; subj = df.iloc[0]
    prem = {m: (subj[m] / mean[m] - 1) * 100 if pd.notna(subj[m]) and pd.notna(mean[m]) else np.nan for m in METRICS}
    top = pd.DataFrame([{"Name": "Current Premium to Comps Mean", "Ticker": "", **prem}, {"Name": f"Mean (Including {subject})", "Ticker": "", "Mkt Cap (IDR)": df["Mkt Cap (IDR)"].mean(), **mean}])
    return pd.concat([df.iloc[:1], top, df.iloc[1:].sort_values("2Y Corr", ascending=False)], ignore_index=True)

def eqrv_group_dynamics(subject, comps, metric="LF P/BV", window="2Y", panel=None) -> dict:
    inputs, _, series = panel or build_panel(subject, comps); n = RANGES.get(window, 504)
    M = pd.DataFrame({t: s[metric] for t, s in series.items()}).tail(n)
    stats = pd.DataFrame({"Mean": M.mean(axis=1), "Median": M.median(axis=1), "Min": M.min(axis=1), "Max": M.max(axis=1), "Subject": M[subject]})
    rank = M.rank(axis=1, pct=True)[subject] * 100
    roe = {t: (inputs[t]["info"].get("returnOnEquity") or np.nan) * 100 for t in inputs}
    cur = {t: _current_multiples(inputs[t])[metric] for t in inputs}
    sc = pd.DataFrame({"Ticker": list(inputs), "ROE %": [roe[t] for t in inputs], metric: [cur[t] for t in inputs]}).dropna()
    reg = {}
    if len(sc) >= 4 and metric == "LF P/BV":
        c = sc[sc.Ticker != subject]; b, a = np.polyfit(c["ROE %"], c[metric], 1)
        r = sc[sc.Ticker == subject]
        if len(r): reg = dict(slope=b, intercept=a, implied=a + b * float(r["ROE %"].iloc[0]), actual=float(r[metric].iloc[0]),
                              r2=float(np.corrcoef(c["ROE %"], c[metric])[0, 1] ** 2))
    return dict(stats=stats, rank=rank, scatter=sc, regression=reg, matrix=M)

def eqrv_vs_self(subject, comps=None, window="5Y", panel=None) -> dict:
    """Statistik multiple historis subjek terhadap dirinya sendiri (komps tidak dipakai)."""
    inp = history_inputs(subject); ms = _clean(multiples_series(inp)); n = RANGES.get(window, 1260); rows = []; bands = {}
    for m in METRICS:
        s = ms[m].dropna().tail(n)
        if s.empty: rows.append({"Metric": m}); continue
        mu, sd, cur = s.mean(), s.std(), s.iloc[-1]
        rows.append({"Metric": m, "Current": cur, "Average": mu, "Median": s.median(), "-1 SD": mu - sd, "+1 SD": mu + sd, "-2 SD": mu - 2 * sd, "+2 SD": mu + 2 * sd,
                     "Min": s.min(), "Max": s.max(), "Z-score": (cur - mu) / sd if sd else np.nan, "Percentile": (s < cur).mean() * 100,
                     "Implied price @ avg": float(inp["px"].iloc[-1]) * mu / cur if cur else np.nan})
        bands[m] = pd.DataFrame({"Multiple": s, "Average": mu, "+1 SD": mu + sd, "-1 SD": mu - sd})
    return dict(table=pd.DataFrame(rows), bands=bands)

def header_chart(subject, comps, metric="LF P/BV", window="2Y", panel=None) -> pd.DataFrame:
    _, _, series = panel or build_panel(subject, comps)
    ps = premium_series(series, subject, metric).tail(RANGES.get(window, 504)); return ps.rename(columns={"subject": subject, "comps_mean": "Comps Avg"})