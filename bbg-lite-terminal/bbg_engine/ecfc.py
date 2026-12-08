"""
ECFC - Economic Forecasts
Replika: Chart | Set as Default View | Export | Disclaimer ; Country/Region/World (+Browse) ; Contributor (Composite, ADB, OECD, IMF,
World Bank, Bank Indonesia) ; Yearly/Quarterly ; Private/Official ; Probability of Recession ;
tabel Indikator x tahun (2019-2028) dengan seksi Economic Activity, Price Indices, Housing Market, Labor Market, External Balance,
Financial/Fiscal Balances, Interest Rates, Exchange Rates.
Pesan "No forecasts are available for the selected contributor" ditiru untuk kontributor tanpa data.
"""
from __future__ import annotations
import math, datetime as dt
import numpy as np, pandas as pd
from .core import fetch, resample_series, load_json, save_json, warn

CONTRIBUTORS = {"Contributor Composite": "COMP", "Asian Development Bank": "ADB", "OECD": "OEC",
                "International Monetary Fund": "IMF", "World Bank": "WOB", "Bank Indonesia": "BI",
                "Model (damped mean-reversion)": "MODEL"}
OFFICIAL = {"ADB", "OEC", "IMF", "WOB", "BI"}
COUNTRIES = {"United States": "USA", "Indonesia": "IDN", "China": "CHN", "Japan": "JPN", "Germany": "DEU", "United Kingdom": "GBR",
             "France": "FRA", "South Korea": "KOR", "India": "IND", "Singapore": "SGP", "Malaysia": "MYS", "Thailand": "THA",
             "Vietnam": "VNM", "Philippines": "PHL", "Australia": "AUS", "Euro Area": "EURO"}

def C(sec, label, how="yoy_avg", fred=None, imf=None, wb=None, yf=None, scale=1.0):
    return dict(sec=sec, label=label, how=how, fred=fred, imf=imf, wb=wb, yf=yf, scale=scale)

US_SPEC = [
 C("Economic Activity", "Real GDP (YoY%)", fred="GDPCA", imf="NGDP_RPCH", wb="NY.GDP.MKTP.KD.ZG", how="yoy_avg"),
 C("Economic Activity", "  Consumer Spending (YoY%)", fred="PCECC96"), C("Economic Activity", "  Government Spending (YoY%)", fred="GCEC1"),
 C("Economic Activity", "  Private Investment (YoY%)", fred="GPDIC1"), C("Economic Activity", "  Exports (YoY%)", fred="EXPGSC1"),
 C("Economic Activity", "  Imports (YoY%)", fred="IMPGSC1"), C("Economic Activity", "Industrial Production (YoY %)", fred="INDPRO"),
 C("Price Indices", "CPI (YoY%)", fred="CPIAUCSL", imf="PCPIPCH"), C("Price Indices", "PCE Price Index (YoY%)", fred="PCEPI"),
 C("Price Indices", "  Core PCE (yoy%)", fred="PCEPILFE"),
 C("Housing Market", "Housing Starts (000s SAAR, monthly avg.)", "avg", fred="HOUST"), C("Housing Market", "New Home Sales (000s SAAR, monthly avg.)", "avg", fred="HSN1F"),
 C("Housing Market", "Existing Home Sales (Mln SAAR, monthly avg.)", "avg", fred="EXHOSLUSM495S", scale=1e-6),
 C("Housing Market", "Building Permits (000s SAAR, monthly avg.)", "avg", fred="PERMIT"),
 C("Labor Market", "Unemployment (%)", "avg", fred="UNRATE", imf="LUR"), C("Labor Market", "Non Farm Payrolls (000s SA, monthly chg.)", "avg_diff", fred="PAYEMS"),
 C("Labor Market", "Average Hourly Earnings (YoY%)", fred="CES0500000003"),
 C("External Balance", "Curr. Acct. (% of GDP)", "avg", imf="BCA_NGDPD", wb="BN.CAB.XOKA.GD.ZS"),
 C("Financial Balances", "Budget (% of GDP)", "avg", imf="GGXCNL_NGDP", fred="FYFSGDA188S"),
 C("Financial Balances", "Government Debt (% of GDP)", "avg", imf="GGXWDG_NGDP", fred="GFDEGDQ188S"),
 C("Interest Rates", "Central Bank Rate (%)", "avg", fred="FEDFUNDS"), C("Interest Rates", "3-Month Rate (%)", "avg", fred="DGS3MO"),
 C("Interest Rates", "2-Year Note (%)", "avg", fred="DGS2"), C("Interest Rates", "10-Year Note (%)", "avg", fred="DGS10"),
]
ID_SPEC = [
 C("Economic Activity", "Real GDP (YoY%)", "avg", imf="NGDP_RPCH", wb="NY.GDP.MKTP.KD.ZG"),
 C("Economic Activity", "CPI (YoY%)", fred="IDNCPIALLMINMEI", imf="PCPIPCH", wb="FP.CPI.TOTL.ZG"),
 C("Economic Activity", "Unemployment (%)", "avg", imf="LUR", wb="SL.UEM.TOTL.ZS"),
 C("External Balance", "Curr. Acct. (% of GDP)", "avg", imf="BCA_NGDPD", wb="BN.CAB.XOKA.GD.ZS"),
 C("Fiscal Balance", "Budget (% of GDP)", "avg", imf="GGXCNL_NGDP", wb="GC.NLD.TOTL.GD.ZS"),
 C("Interest Rates", "Central Bank Rate (%)", "avg", fred="IRSTCB01IDM156N"), C("Interest Rates", "3-Month Rate (%)", "avg", fred="IR3TIB01IDM156N"),
 C("Interest Rates", "10-Year Note (%)", "avg", fred="IRLTLT01IDM156N"),
 C("Exchange Rates", "USDIDR", "avg", yf="IDR=X"),
]
def generic_spec(iso):
    return [C("Economic Activity", "Real GDP (YoY%)", "avg", imf="NGDP_RPCH", wb="NY.GDP.MKTP.KD.ZG"),
            C("Economic Activity", "CPI (YoY%)", "avg", imf="PCPIPCH", wb="FP.CPI.TOTL.ZG"),
            C("Economic Activity", "Unemployment (%)", "avg", imf="LUR", wb="SL.UEM.TOTL.ZS"),
            C("External Balance", "Curr. Acct. (% of GDP)", "avg", imf="BCA_NGDPD", wb="BN.CAB.XOKA.GD.ZS"),
            C("Financial Balances", "Budget (% of GDP)", "avg", imf="GGXCNL_NGDP"),
            C("Financial Balances", "Government Debt (% of GDP)", "avg", imf="GGXWDG_NGDP")]
def spec_for(country): return US_SPEC if country == "United States" else ID_SPEC if country == "Indonesia" else generic_spec(COUNTRIES.get(country))

# ----------------------------------------------------------------------------- annualisasi
def annualize(s: pd.Series, how: str) -> pd.Series:
    if s.empty: return s
    g = s.groupby(s.index.year)
    if how == "yoy_avg":   a = g.mean().pct_change() * 100
    elif how == "avg":     a = g.mean()
    elif how == "avg_diff": a = s.diff().groupby(s.index.year).mean()
    else: a = g.mean()
    a.index = a.index.astype(int); return a

def damped_forecast(actual: pd.Series, years: list[int], phi=0.6, lookback=8) -> pd.Series:
    """Model sederhana & transparan: pemulihan ke rata-rata `lookback` tahun terakhir dengan faktor peredam phi."""
    a = actual.dropna()
    if len(a) < 3: return pd.Series(dtype=float)
    last_year, last = int(a.index[-1]), float(a.iloc[-1])
    m = float(a.tail(lookback).mean()); out = {}
    for y in years:
        if y <= last_year: continue
        out[y] = m + (last - m) * (phi ** (y - last_year))
    return pd.Series(out)

def _actual_series(spec, country, iso, fred_key):
    if spec["fred"]:
        s = fetch("fred", spec["fred"], fred_key)
        if not s.empty: return annualize(s, spec["how"]) * (spec["scale"] if spec["how"] != "yoy_avg" else 1)
    if spec["yf"]:
        s = fetch("yf", spec["yf"]); 
        if not s.empty: return annualize(s, spec["how"])
    if spec["wb"]:
        s = fetch("wb", f"{iso}:{spec['wb']}")
        if not s.empty: s = s.copy(); s.index = s.index.year; return s
    return pd.Series(dtype=float)

def _manual(code, country, label):
    return load_json(f"ecfc_manual_{code}.json", {}).get(f"{country}|{label.strip()}", {})

def forecast_table(country="United States", contributor="Contributor Composite", start=2019, end=2028, fred_key=None,
                   mode="Yearly") -> tuple[pd.DataFrame, str]:
    """Return (DataFrame, pesan).  DataFrame: Section, Indicator, 2019..2028, Source.
    Kolom tahun <= (tahun_sekarang-1) = actual; setelahnya = forecast."""
    if mode == "Quarterly": return quarterly_table(country, fred_key)
    code = CONTRIBUTORS.get(contributor, "COMP"); iso = COUNTRIES.get(country, "USA")
    years = list(range(start, end + 1)); cutoff = dt.date.today().year - 1; rows = []
    for sp in spec_for(country):
        act = _actual_series(sp, country, iso, fred_key)
        imf = None
        if sp["imf"]:
            imf = fetch("imf", f"{sp['imf']}:{iso}"); imf = pd.Series(imf.values, index=imf.index.year) if not imf.empty else None
        vals, src = {}, "-"
        if code == "IMF":
            if imf is not None: vals = imf.to_dict(); src = "IMF WEO"
        elif code == "WOB":
            if sp["wb"]:
                s = fetch("wb", f"{iso}:{sp['wb']}"); vals = dict(zip(s.index.year, s.values)); src = "World Bank WDI (histori)"
        elif code in ("ADB", "OEC", "BI"):
            vals = {int(k): v for k, v in _manual(code, country, sp["label"]).items()}; src = f"{code} (upload manual)" if vals else "-"
        else:   # COMP / MODEL
            vals = {y: v for y, v in act.items() if y <= cutoff}
            fut = [y for y in years if y > cutoff]
            if code == "COMP" and imf is not None:
                vals.update({y: imf.get(y, np.nan) for y in fut}); src = "Aktual + IMF WEO"
            else:
                vals.update(damped_forecast(pd.Series({y: v for y, v in vals.items()}), fut).to_dict()); src = "Aktual + Model"
        if not vals: continue
        row = {"Section": sp["sec"], "Indicator": sp["label"]}
        row.update({y: vals.get(y, np.nan) for y in years}); row["Source"] = src; rows.append(row)
    if not rows:
        return pd.DataFrame(), "No forecasts are available for the selected country/contributor."
    return pd.DataFrame(rows), ""

def quarterly_table(country, fred_key=None, n_hist=8, n_fc=6):
    """Kuartalan: histori dari FRED (jika ada), proyeksi = model damped (bukan konsensus)."""
    iso = COUNTRIES.get(country, "USA"); rows = []
    for sp in spec_for(country):
        if not sp["fred"]: continue
        s = fetch("fred", sp["fred"], fred_key)
        if s.empty: continue
        q = resample_series(s, "Quarterly", "mean")
        q = q.pct_change(4) * 100 if sp["how"] == "yoy_avg" else q.diff() if sp["how"] == "avg_diff" else q
        q = q.dropna().tail(n_hist)
        if len(q) < 3: continue
        m, last = q.mean(), q.iloc[-1]; idx = pd.period_range(q.index[-1].to_period("Q") + 1, periods=n_fc, freq="Q")
        f = pd.Series([m + (last - m) * 0.7 ** (i + 1) for i in range(n_fc)], index=idx)
        row = {"Section": sp["sec"], "Indicator": sp["label"]}
        row.update({f"{i.year}Q{i.quarter}": v for i, v in zip(q.index.to_period("Q"), q.values)})
        row.update({f"{i.year}Q{i.quarter}F": v for i, v in f.items()}); rows.append(row)
    return (pd.DataFrame(rows), "Kolom berakhiran F = proyeksi model (bukan konsensus).") if rows else (pd.DataFrame(), "No data.")

# ----------------------------------------------------------------------------- Probability of Recession
def _phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def recession_probability(country: str, fred_key=None) -> tuple[float, str]:
    """Probit Estrella-Mishkin (12 bln ke depan): P = Phi(-0.5333 - 0.6330*(10Y-3M)).  Indonesia: proxy 10Y - BI rate."""
    try:
        if country == "United States":
            sp = fetch("fred", "T10Y3M", fred_key)
            if sp.empty: return np.nan, "n/a"
            return 100 * _phi(-0.5333 - 0.6330 * float(sp.tail(60).mean())), "probit 10Y-3M (rata-rata 60 hari)"
        if country == "Indonesia":
            a, b = fetch("fred", "IRLTLT01IDM156N", fred_key), fetch("fred", "IRSTCB01IDM156N", fred_key)
            if a.empty or b.empty: return np.nan, "n/a"
            return 100 * _phi(-0.5333 - 0.6330 * float(a.iloc[-1] - b.iloc[-1])), "proxy probit (10Y - BI rate); kurang andal"
    except Exception as e:
        warn(f"recession prob: {e}")
    return np.nan, "n/a"

# ----------------------------------------------------------------------------- upload manual kontributor (ADB/OECD/BI)
def save_manual_forecasts(code: str, country: str, df: pd.DataFrame):
    """df: kolom Indicator + kolom tahun. Disimpan agar kontributor tsb tampil di dropdown."""
    store = load_json(f"ecfc_manual_{code}.json", {})
    for _, r in df.iterrows():
        store[f"{country}|{str(r['Indicator']).strip()}"] = {str(c): r[c] for c in df.columns if str(c).isdigit() and pd.notna(r[c])}
    save_json(f"ecfc_manual_{code}.json", store)

DISCLAIMER = ("Data proyeksi berasal dari IMF World Economic Outlook (DataMapper), World Bank WDI, FRED, dan model damped mean-reversion "
              "internal. Ini BUKAN konsensus kontributor Bloomberg. Kontributor ADB/OECD/Bank Indonesia hanya muncul bila Anda mengunggah datanya.")