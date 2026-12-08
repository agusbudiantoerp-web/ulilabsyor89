"""Lingkungan tiruan: yfinance + HTTP sintetis, agar seluruh engine bisa diuji offline."""
import sys, types, io, json, numpy as np, pandas as pd
rng = np.random.default_rng(1)

def _bdays(n=1300): return pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)

class FakeTicker:
    def __init__(self, t): self.t = t; self.seed = abs(hash(t)) % 1000
    def history(self, period="2y", interval="1d", start=None, end=None, auto_adjust=False):
        n = {"2d": 120, "5d": 5, "1mo": 22, "2y": 504, "5y": 1260, "6y": 1500, "max": 2500}.get(period, 504)
        if interval == "5m": idx = pd.date_range(end=pd.Timestamp.now().floor("5min"), periods=n, freq="5min")
        else: idx = _bdays(n)
        r = np.random.default_rng(self.seed); px = 100 * np.exp(np.cumsum(r.normal(0.0003, 0.015, len(idx))))
        if self.t.startswith("USD") or "=X" in self.t: px = px / px[0] * 16000
        df = pd.DataFrame({"Open": px, "High": px * 1.01, "Low": px * .99, "Close": px, "Volume": r.integers(1e5, 1e6, len(idx)).astype(float)}, index=idx)
        if interval == "5m": df.index = df.index.tz_localize("Asia/Jakarta")
        return df
    @property
    def info(self): return dict(longName=self.t + " Tbk", shortName=self.t, currency="IDR", financialCurrency="IDR", marketCap=7.4e14, trailingPE=12.6, returnOnEquity=.21,
                                sector="Financial Services", industry="Banks - Regional", beta=.8, sharesOutstanding=1.2e11, recommendationKey="buy", targetMeanPrice=9000, numberOfAnalystOpinions=20)
    def _fin(self, rows, q=False):
        cols = pd.to_datetime(["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"] if not q else ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"])
        k = 1e12; d = {}
        for i, (name, base) in enumerate(rows.items()): d[name] = [base * (1 + .05 * (len(cols) - j)) * (1 if not q else .25) for j in range(len(cols))]
        return pd.DataFrame(d, index=cols).T
    @property
    def income_stmt(self): return self._inc(False)
    @property
    def quarterly_income_stmt(self): return self._inc(True)
    def _inc(self, q):
        return self._fin({"Total Revenue": 1.1e14, "Net Interest Income": 8.5e13, "Interest Income": 9.9e13, "Interest Expense": 1.3e13, "Non Interest Income": 2.6e13, "Provision For Credit Losses": 4e12,
                          "Non Interest Expense": 3.6e13, "Pretax Income": 7.1e13, "Tax Provision": 1.3e13, "Net Income Common Stockholders": 5.7e13, "Diluted EPS": 466.0, "Basic EPS": 466.0,
                          "Diluted Average Shares": 1.23e11, "Net Income Continuous Operations": 5.8e13}, q)
    @property
    def balance_sheet(self): return self._bs(False)
    @property
    def quarterly_balance_sheet(self): return self._bs(True)
    def _bs(self, q):
        d = self._fin({"Total Assets": 1.5e15, "Deposits": 1.2e15, "Gross Loan": 1.0e15, "Common Stock Equity": 2.8e14, "Ordinary Shares Number": 1.23e11, "Cash And Cash Equivalents": 1e14, "Total Debt": 2e13}, False if not q else True)
        if q: d.loc["Ordinary Shares Number"] = 1.23e11; d.loc["Total Assets"] = d.loc["Total Assets"] * 4; d.loc["Deposits"] *= 4; d.loc["Gross Loan"] *= 4; d.loc["Common Stock Equity"] *= 4; d.loc["Cash And Cash Equivalents"] *= 4; d.loc["Total Debt"] *= 4
        else: d.loc["Ordinary Shares Number"] = 1.23e11
        return d
    @property
    def cashflow(self): return self._fin({"Operating Cash Flow": 6e13, "Free Cash Flow": 5.5e13, "Cash Dividends Paid": -3e13, "Investing Cash Flow": -1e13, "Financing Cash Flow": -4e13, "Changes In Cash": 1e13})
    @property
    def quarterly_cashflow(self): return self._fin({"Operating Cash Flow": 6e13, "Free Cash Flow": 5.5e13}, True)
    @property
    def earnings_estimate(self): return pd.DataFrame({"avg": [489.2, 528.3], "low": [484., 500.], "high": [563., 580.], "numberOfAnalysts": [21, 20], "growth": [.048, .08]}, index=["0y", "+1y"])
    @property
    def revenue_estimate(self): return pd.DataFrame({"avg": [1.169e14, 1.263e14], "low": [1.2e14, 1.2e14], "high": [1.3e14, 1.3e14], "numberOfAnalysts": [15, 15], "growth": [.045, .081]}, index=["0y", "+1y"])
    @property
    def dividends(self): return pd.Series([100., 120.], index=pd.to_datetime(["2025-06-01", "2026-06-01"]))
    @property
    def splits(self): return pd.Series(dtype=float)
    @property
    def earnings_dates(self): return pd.DataFrame({"EPS Estimate": [1., 1.], "Reported EPS": [np.nan, 1.1], "Surprise(%)": [np.nan, 5.]}, index=pd.to_datetime(["2027-01-27", "2026-10-20"]).tz_localize("Asia/Jakarta"))
    @property
    def sustainability(self): return pd.DataFrame()
    @property
    def calendar(self): return {"Earnings Date": [pd.Timestamp("2027-01-27").date()]}
    @property
    def upgrades_downgrades(self): return pd.DataFrame({"Firm": ["JP Morgan"], "ToGrade": ["Underweight"], "FromGrade": ["Neutral"], "Action": ["down"]}, index=pd.to_datetime(["2026-11-19"]))
    @property
    def analyst_price_targets(self): return {"current": 6075, "mean": 9000}

fake_yf = types.ModuleType("yfinance"); fake_yf.Ticker = FakeTicker; sys.modules["yfinance"] = fake_yf

class R:
    def __init__(self, text=None, js=None): self.text = text; self._js = js
    def raise_for_status(self): pass
    def json(self): return self._js

def fake_get(url, params=None, timeout=25):
    if "fredgraph" in url:
        sid = params["id"]; n = 400
        if sid in ("GDPC1", "GDP", "PCECC96", "GPDIC1", "GCEC1", "EXPGSC1", "IMPGSC1", "GDPCA", "GDPDEF"): idx = pd.date_range("2000-01-01", periods=108, freq="QS")
        elif sid.startswith("DGS") or sid in ("T10Y3M",): idx = pd.bdate_range("2015-01-01", periods=1500)
        else: idx = pd.date_range("2000-01-01", periods=300, freq="MS")
        v = 100 * np.exp(np.cumsum(np.random.default_rng(abs(hash(sid)) % 99).normal(0.004, .01, len(idx))))
        if sid in ("T10Y3M",): v = np.random.default_rng(3).normal(0.5, .3, len(idx))
        return R(text=pd.DataFrame({"observation_date": idx, sid: v}).to_csv(index=False))
    if "worldbank" in url:
        return R(js=[{}, [{"date": str(y), "value": 5 + np.sin(y)} for y in range(2005, 2025)]])
    if "imf.org" in url:
        ind = url.split("/")[-2]; iso = url.split("/")[-1]
        return R(js={"values": {ind: {iso: {str(y): 2 + .1 * (y - 2019) for y in range(2019, 2029)}}}})
    raise RuntimeError("unmocked " + url)