
"""Shared market research engine. Yahoo Finance data; not investment advice."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import math
import re

import numpy as np
import pandas as pd
import yfinance as yf
from market_engine import resolve_market_ticker
from multistage_adapter import calculate_multistage_dcf

def normalize_ticker(symbol: str) -> str:
    s = (symbol or "").strip().upper().replace(" ", "")
    if not s:
        raise ValueError("Masukkan kode saham.")
    if s.endswith(".JK"):
        code = s[:-3]
    elif "." in s:
        raise ValueError("V1 saat ini hanya mendukung ticker BEI dengan akhiran .JK.")
    else:
        code = s
    if not re.fullmatch(r"[A-Z0-9]{3,6}", code):
        raise ValueError("Format ticker BEI tidak valid. Contoh: ANTM atau ANTM.JK.")
    return f"{code}.JK"


def _number(value: Any):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def _to_percent(value: Any):
    """Normalize Yahoo fractional ratios to percentage without double scaling."""
    n = _number(value)
    if n is None:
        return None
    return n * 100 if abs(n) <= 1 else n


def is_financial_institution(data: dict) -> bool:
    identity = " ".join(
        str(data.get(k) or "")
        for k in ("sector", "industry", "company", "ticker")
    ).lower()
    terms = (
        "bank", "financial services", "financials", "insurance",
        "insurer", "capital markets", "credit services"
    )
    return any(term in identity for term in terms)

def is_bank(data: dict) -> bool:
    """Identify banks specifically; do not classify every financial firm as a bank."""
    sector = str(data.get("sector") or "").lower()
    industry = str(data.get("industry") or "").lower()
    company = str(data.get("company") or "").lower()
    return (
        "bank" in industry
        or ("bank" in company and (
            "financial services" in sector or "financials" in sector
        ))
    )


def _ordered_columns(frame: pd.DataFrame):
    if frame is None or frame.empty:
        return []
    columns = list(frame.columns)
    try:
        columns = sorted(
            columns,
            key=lambda c: pd.Timestamp(c),
            reverse=True
        )
    except (TypeError, ValueError):
        pass
    return columns


def _statement_value(frame: pd.DataFrame, candidates: list[str]):
    """Read matching statement rows from the newest period only."""
    if frame is None or frame.empty:
        return None

    columns = _ordered_columns(frame)
    if not columns:
        return None

    latest_column = columns[0]

    for candidate in candidates:
        matches = [
            label for label in frame.index
            if str(label).strip().lower() == candidate.strip().lower()
        ]
        if not matches:
            continue

        row = frame.loc[matches[0]]
        if isinstance(row, pd.DataFrame):
            row = row.iloc[0]

        if latest_column in row.index:
            value = _number(row[latest_column])
            if value is not None:
                return value

    return None


def _statement_value_at_column(frame: pd.DataFrame, candidates: list[str], column):
    """Read a matching statement value from a specified reporting period."""
    if frame is None or frame.empty or column not in frame.columns:
        return None
    for candidate in candidates:
        matches = [
            label for label in frame.index
            if str(label).strip().lower() == candidate.strip().lower()
        ]
        if matches:
            row = frame.loc[matches[0]]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            value = _number(row.get(column))
            if value is not None:
                return value
    return None


def _latest_period(frame: pd.DataFrame):
    columns = _ordered_columns(frame)
    return str(columns[0]) if columns else None


def _safe_info(ticker, attempts: int = 3):
    """Fetch Yahoo quote metadata with bounded retries; history may work while quoteSummary fails."""
    for attempt in range(max(1, attempts)):
        try:
            value = ticker.get_info() or {}
            if value:
                return value
        except Exception:
            pass

        try:
            value = ticker.info or {}
            if value:
                return value
        except Exception:
            pass

        if attempt + 1 < max(1, attempts):
            import time
            time.sleep(0.35 * (attempt + 1))

    return {}


def _safe_fast_info(ticker, attempts: int = 3):
    """Read yfinance fast_info with bounded retries and isolated field access."""
    keys = ("currency", "shares", "market_cap", "last_price")
    for attempt in range(max(1, attempts)):
        try:
            value = ticker.fast_info
            if value is not None:
                result = {}
                for key in keys:
                    try:
                        result[key] = value.get(key)
                    except Exception:
                        result[key] = None
                if any(item is not None for item in result.values()):
                    return result
        except Exception:
            pass

        if attempt + 1 < max(1, attempts):
            import time
            time.sleep(0.35 * (attempt + 1))

    return {}


def _resolve_currencies(info: dict, fast_info: dict, market: str):
    """Resolve quote currency from explicit market metadata before using market convention."""
    market_currency = {"IDX": "IDR", "US": "USD"}.get(str(market).upper())
    quote = info.get("currency") or fast_info.get("currency") or market_currency
    financial = info.get("financialCurrency") or quote
    quote_source = (
        "Yahoo Finance metadata" if info.get("currency")
        else "Yahoo fast_info" if fast_info.get("currency")
        else "market convention" if market_currency else "unavailable"
    )
    financial_source = (
        "Yahoo Finance financialCurrency"
        if info.get("financialCurrency")
        else "assumed same as quote currency; verify against issuer filing"
        if financial else "unavailable"
    )
    return quote or "Unknown", financial or "Unknown", quote_source, financial_source


def _resolve_shares_outstanding(info: dict, fast_info: dict, latest_price: float):
    """Prefer reported shares; fall back to yfinance fast_info, then clearly label implied shares."""
    reported = _number(info.get("sharesOutstanding"))
    if reported is not None and reported > 0:
        return reported, "Yahoo Finance sharesOutstanding"
    fast_shares = _number(fast_info.get("shares"))
    if fast_shares is not None and fast_shares > 0:
        return fast_shares, "Yahoo Finance fast_info.shares"
    market_cap = _number(info.get("marketCap")) or _number(fast_info.get("market_cap"))
    if market_cap is not None and market_cap > 0 and latest_price > 0:
        return market_cap / latest_price, "Implied estimate: market capitalization / latest price"
    return None, "unavailable"


def _resolve_net_borrowing(cashflow: pd.DataFrame):
    """Resolve net debt issuance from cash-flow rows; never infer it from balance-sheet deltas."""
    direct_candidates = [
        "Net Debt Issuance",
        "Net Issuance Of Debt",
        "Net Issuance Payments Of Debt",
        "Net Long Term Debt Issuance",
    ]
    direct = _statement_value(cashflow, direct_candidates)
    if direct is not None:
        return direct, "Cash flow statement net debt issuance"

    issuance_candidates = [
        "Long Term Debt Issuance",
        "Short Term Debt Issuance",
        "Issuance Of Debt",
        "Proceeds From Debt",
    ]
    repayment_candidates = [
        "Long Term Debt Payments",
        "Short Term Debt Payments",
        "Repayment Of Debt",
        "Repayments Of Debt",
    ]
    issuance_values = [
        value for name in issuance_candidates
        if (value := _statement_value(cashflow, [name])) is not None
    ]
    repayment_values = [
        value for name in repayment_candidates
        if (value := _statement_value(cashflow, [name])) is not None
    ]
    if issuance_values and repayment_values:
        return (
            sum(issuance_values) - sum(abs(value) for value in repayment_values),
            "Cash flow statement: debt issuance less debt repayments",
        )
    return None, "unavailable; debt issuance and repayment rows are incomplete"


def _safe_statement(ticker, name):
    try:
        value = getattr(ticker, name)
        return value if isinstance(value, pd.DataFrame) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _safe_holder_frame(ticker, name):
    """Fetch an optional Yahoo ownership table without failing the core research run."""
    try:
        value = getattr(ticker, name)
        return value.copy() if isinstance(value, pd.DataFrame) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _company_officers(info: dict) -> pd.DataFrame:
    """Normalize provider-supplied company officer metadata; never infer missing roles."""
    rows = []
    for officer in info.get("companyOfficers") or []:
        if not isinstance(officer, dict):
            continue
        name = officer.get("name")
        title = officer.get("title")
        if not name and not title:
            continue
        rows.append({
            "Name": name or "N/A",
            "Position": title or "N/A",
            "Age": officer.get("age"),
            "Year born": officer.get("yearBorn"),
            "Provider": "Yahoo Finance companyOfficers",
        })
    return pd.DataFrame(rows)


def _disclosed_major_shareholders(institutional: pd.DataFrame, mutual_funds: pd.DataFrame) -> pd.DataFrame:
    """Return disclosed institutional/fund holders above 1%; not a complete shareholder register."""
    rows = []
    for label, frame in (
        ("Institutional holder", institutional),
        ("Mutual fund holder", mutual_funds),
    ):
        if frame is None or frame.empty:
            continue
        for _, row in frame.iterrows():
            holder = row.get("Holder") or row.get("holder") or row.get("Name") or row.get("name")
            raw_pct = row.get("% Out")
            if raw_pct is None:
                raw_pct = row.get("pctHeld", row.get("Pct Held"))
            try:
                pct = float(raw_pct)
                if 0 < abs(pct) <= 1:
                    pct *= 100
            except (TypeError, ValueError):
                pct = None
            if holder and pct is not None and pct > 1:
                rows.append({
                    "Shareholder": str(holder),
                    "Ownership (%)": pct,
                    "Holder category": label,
                    "Shares": row.get("Shares", row.get("shares")),
                    "Reported date": row.get("Date Reported", row.get("dateReported")),
                    "Source": "Yahoo Finance holder disclosure",
                })
    result = pd.DataFrame(rows)
    if not result.empty:
        result = result.drop_duplicates(subset=["Shareholder", "Holder category"])
        result = result.sort_values("Ownership (%)", ascending=False).reset_index(drop=True)
    return result


def _prepare_price_history(hist: pd.DataFrame) -> pd.DataFrame:
    """Normalize yfinance price history before any downstream metadata uses it."""
    history = hist.reset_index()
    date_column = "Date" if "Date" in history.columns else history.columns[0]
    history["Date"] = history[date_column].astype(str)
    return history


def analyze_equity(symbol: str, period: str = "5y", market: str = "IDX") -> dict:
    market_info = resolve_market_ticker(symbol, market)
    ticker_symbol = market_info["ticker"]
    ticker = yf.Ticker(ticker_symbol)
    info = _safe_info(ticker)
    fast_info = _safe_fast_info(ticker)

    hist = ticker.history(period=period, auto_adjust=True)
    if hist is None or hist.empty or "Close" not in hist:
        raise ValueError(
            f"Tidak ada data harga untuk {ticker_symbol}. "
            "Periksa ticker atau coba lagi nanti."
        )

    financials = _safe_statement(ticker, "financials")
    balance = _safe_statement(ticker, "balance_sheet")
    cashflow = _safe_statement(ticker, "cashflow")
    institutional_holders = _safe_holder_frame(ticker, "institutional_holders")
    mutualfund_holders = _safe_holder_frame(ticker, "mutualfund_holders")
    company_officers = _company_officers(info)
    major_shareholders = _disclosed_major_shareholders(
        institutional_holders, mutualfund_holders
    )

    close = hist["Close"].dropna()
    if close.empty:
        raise ValueError(f"Data harga penutupan {ticker_symbol} tidak tersedia.")

    # Build the normalized history frame before latest_price_date references it.
    history = _prepare_price_history(hist)

    returns = close.pct_change().dropna()
    latest = float(close.iloc[-1])
    previous = float(close.iloc[-2]) if len(close) > 1 else latest

    change_pct = ((latest / previous) - 1) * 100 if previous else None
    sma20 = float(close.tail(20).mean()) if len(close) >= 20 else None
    sma50 = float(close.tail(50).mean()) if len(close) >= 50 else None
    sma200 = float(close.tail(200).mean()) if len(close) >= 200 else None

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(
        alpha=1 / 14, min_periods=14, adjust=False
    ).mean()
    loss = -delta.clip(upper=0).ewm(
        alpha=1 / 14, min_periods=14, adjust=False
    ).mean()

    rsi_series = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    rsi_series = rsi_series.mask((loss == 0) & (gain > 0), 100)
    rsi_series = rsi_series.mask((loss == 0) & (gain == 0), 50)
    rsi = _number(rsi_series.iloc[-1]) if not rsi_series.empty else None

    volatility = (
        _number(returns.std() * np.sqrt(252) * 100)
        if len(returns) > 1 else None
    )
    total_return = (
        ((latest / float(close.iloc[0])) - 1) * 100
        if len(close) > 1 and close.iloc[0] else None
    )

    # Income statement
    revenue = _statement_value(
        financials, ["Total Revenue", "Operating Revenue"]
    )
    net_income_parent = _statement_value(
        financials,
        [
            "Net Income Common Stockholders",
            "Net Income",
            "Net Income From Continuing Operation Net Minority Interest"
        ]
    )
    net_income_consolidated = _statement_value(
        financials,
        [
            "Net Income Including Noncontrolling Interests",
            "Net Income Continuous Operations"
        ]
    )
    operating_income = _statement_value(
        financials,
        ["Operating Income", "Total Operating Income As Reported"]
    )
    ebit = _statement_value(financials, ["EBIT"])
    ebitda = _statement_value(financials, ["EBITDA"])
    normalized_ebitda = _statement_value(
        financials, ["Normalized EBITDA"]
    )
    tax_provision = _statement_value(
        financials,
        ["Tax Provision", "Income Tax Expense"]
    )
    pretax_income = _statement_value(
        financials,
        ["Pretax Income", "Income Before Tax"]
    )
    tax_rate_for_calcs = _statement_value(
        financials,
        ["Tax Rate For Calcs"]
    )
    # Balance sheet
    total_debt = _statement_value(
        balance,
        ["Total Debt", "Long Term Debt And Capital Lease Obligation"]
    )
    cash = _statement_value(
        balance,
        [
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments"
        ]
    )
    total_stockholders_equity = _statement_value(
        balance,
        [
            "Common Stock Equity",
            "Stockholders Equity",
            "Total Stockholder Equity",
            "Total Equity Gross Minority Interest",
            "Total Equity Net Minority Interest"
        ]
    )
    equity_columns = _ordered_columns(balance)
    prior_stockholders_equity = (
        _statement_value_at_column(
            balance,
            [
                "Common Stock Equity",
                "Stockholders Equity",
                "Total Stockholder Equity",
                "Total Equity Gross Minority Interest",
                "Total Equity Net Minority Interest"
            ],
            equity_columns[1],
        )
        if len(equity_columns) > 1 else None
    )
    average_stockholders_equity = (
        (total_stockholders_equity + prior_stockholders_equity) / 2
        if total_stockholders_equity is not None
        and prior_stockholders_equity is not None
        and total_stockholders_equity > 0
        and prior_stockholders_equity > 0
        else None
    )
    total_assets = _statement_value(balance, ["Total Assets"])
    asset_columns = _ordered_columns(balance)
    prior_total_assets = (
        _statement_value_at_column(balance, ["Total Assets"], asset_columns[1])
        if len(asset_columns) > 1 else None
    )
    average_total_assets = (
        (total_assets + prior_total_assets) / 2
        if total_assets is not None and prior_total_assets is not None
        and total_assets > 0 and prior_total_assets > 0 else None
    )
    total_liabilities = _statement_value(
        balance, ["Total Liabilities Net Minority Interest", "Total Liabilities"]
    )
    accounts_receivable = _statement_value(
        balance,
        ["Accounts Receivable", "Receivables"]
    )
    inventory = _statement_value(
        balance,
        ["Inventory", "Inventories"]
    )
    accounts_payable = _statement_value(
        balance,
        ["Accounts Payable", "Payables"]
    )
    # Cash flow statement
    operating_cash_flow = _statement_value(
        cashflow,
        [
            "Operating Cash Flow",
            "Cash Flow From Continuing Operating Activities",
            "Cash Flowsfromusedin Operating Activities Direct"
        ]
    )
    capex = _statement_value(
        cashflow, ["Capital Expenditure", "Capital Expenditures"]
    )
    depreciation_amortization = _statement_value(
        financials,
        [
            "Depreciation And Amortization In Income Statement",
            "Reconciled Depreciation",
            "Depreciation Income Statement"
        ]
    )
    free_cash_flow = _statement_value(cashflow, ["Free Cash Flow"])
    interest_expense = _statement_value(
        financials,
        [
            "Interest Expense Non Operating",
            "Interest Expense",
            "Interest Expense Non Operating Net Non Operating Interest Income Expense",
            "Interest Expense Non Operating Net",
        ],
    )
    effective_tax_rate = None
    if (
        pretax_income is not None and pretax_income > 0
        and tax_provision is not None and tax_provision >= 0
    ):
        candidate_tax_rate = tax_provision / pretax_income
        if 0 <= candidate_tax_rate <= 1:
            effective_tax_rate = candidate_tax_rate
    if effective_tax_rate is None and tax_rate_for_calcs is not None:
        candidate_tax_rate = _number(tax_rate_for_calcs)
        if candidate_tax_rate is not None and 0 <= candidate_tax_rate <= 1:
            effective_tax_rate = candidate_tax_rate

    fcfe_proxy = (
        operating_cash_flow - abs(capex)
        if operating_cash_flow is not None and capex is not None
        else None
    )
    net_borrowing, net_borrowing_source = _resolve_net_borrowing(cashflow)
    fcfe = (
        fcfe_proxy + net_borrowing
        if fcfe_proxy is not None and net_borrowing is not None
        else None
    )
    # FCFF is only constructed when interest and tax inputs are both observable.
    # CFO already reflects cash interest paid under common reporting conventions;
    # add back after-tax interest to obtain an FCFF approximation.
    fcff = (
        fcfe_proxy + abs(interest_expense) * (1 - effective_tax_rate)
        if fcfe_proxy is not None
        and interest_expense is not None
        and effective_tax_rate is not None
        else None
    )
    if free_cash_flow is None and fcfe_proxy is not None:
        free_cash_flow = fcfe_proxy

    # Quote currency and financial-statement currency are not always identical.
    quote_currency, financial_currency, quote_currency_source, financial_currency_source = (
        _resolve_currencies(info, fast_info, market_info["market"])
    )
    market_reference_price = (
        _number(fast_info.get("last_price"))
        or _number(info.get("currentPrice"))
        or _number(info.get("regularMarketPrice"))
        or latest
    )
    shares_outstanding, shares_source = _resolve_shares_outstanding(
        info, fast_info, market_reference_price
    )
    market_cap = (
        _number(info.get("marketCap"))
        or _number(fast_info.get("market_cap"))
    )
    market_cap_implied_shares = (
        market_cap / market_reference_price
        if market_cap is not None and market_cap > 0 and market_reference_price > 0
        else None
    )
    shares_consistency_variance_pct = (
        abs(shares_outstanding - market_cap_implied_shares)
        / market_cap_implied_shares * 100
        if shares_outstanding is not None and market_cap_implied_shares not in (None, 0)
        else None
    )
    shares_validation_status = (
        "ESTIMATED FROM MARKET CAP · NOT INDEPENDENTLY VERIFIED"
        if shares_source.startswith("Implied estimate")
        else "REVIEW REQUIRED · implied share-count variance exceeds 5%"
        if shares_consistency_variance_pct is not None and shares_consistency_variance_pct > 5
        else "CONSISTENT WITH MARKET CAP"
        if shares_consistency_variance_pct is not None
        else "NOT CHECKED"
    )

    raw_pe = _number(info.get("trailingPE"))
    raw_pb = _number(info.get("priceToBook"))

    warnings = []

    if quote_currency_source == "market convention":
        warnings.append(
            f"Mata uang kuotasi {quote_currency} diturunkan dari konvensi market "
            "karena metadata Yahoo tidak mengirim currency; verifikasi bila ticker non-standar."
        )

    if financial_currency_source != "Yahoo Finance financialCurrency":
        warnings.append(
            f"Mata uang laporan keuangan diasumsikan {financial_currency} sama dengan "
            "mata uang kuotasi. Verifikasi terhadap laporan resmi emiten."
        )

    if shares_source.startswith("Implied estimate"):
        warnings.append(
            "Shares outstanding tidak dilaporkan langsung oleh Yahoo Finance; "
            "jumlah saham diestimasi dari market capitalization / harga terakhir. "
            "DCF per saham bersifat indikatif dan perlu verifikasi jumlah saham resmi."
        )
    elif shares_outstanding is None:
        warnings.append(
            "Shares outstanding tidak tersedia dari metadata Yahoo Finance maupun fast_info."
        )
    if shares_consistency_variance_pct is not None and shares_consistency_variance_pct > 5:
        warnings.append(
            f"Jumlah saham berbeda {shares_consistency_variance_pct:.2f}% dari estimasi market cap / harga; "
            "periksa corporate actions, class shares, dan tanggal referensi."
        )

    if quote_currency != financial_currency:
        warnings.append(
            "Mata uang harga saham berbeda dari mata uang laporan keuangan. "
            "P/E dan P/B dari metadata Yahoo tidak ditampilkan sebagai rasio "
            "terverifikasi. DCF menggunakan mata uang laporan keuangan."
        )
        raw_pe = None
        raw_pb = None

    if raw_pb is not None and raw_pb > 100:
        warnings.append(
            "Price to book sangat tinggi atau tidak wajar; "
            "nilai P/B disembunyikan sampai diverifikasi."
        )
        raw_pb = None

    dividend_yield = _number(info.get("dividendYield"))
    if dividend_yield is not None and (
        dividend_yield < 0 or dividend_yield > 100
    ):
        warnings.append(
            "Dividend yield di luar rentang kewajaran; "
            "nilai tidak ditampilkan."
        )
        dividend_yield = None

    debt_to_equity = _to_percent(info.get("debtToEquity"))
    roe = _to_percent(info.get("returnOnEquity"))

    if financials.empty:
        warnings.append("Laporan laba rugi tidak tersedia.")
    if balance.empty:
        warnings.append("Neraca tidak tersedia.")
    if cashflow.empty:
        warnings.append("Laporan arus kas tidak tersedia.")

    if operating_cash_flow is None and not cashflow.empty:
        warnings.append(
            "Operating cash flow tidak ditemukan pada periode terbaru."
        )

    if capex is None and not cashflow.empty:
        warnings.append("Capital expenditure tidak ditemukan.")

    if net_income_parent is None and not financials.empty:
        warnings.append("Net income attributable to parent tidak ditemukan.")

    if (
        not financials.empty
        and not balance.empty
        and _latest_period(financials) != _latest_period(balance)
    ):
        warnings.append(
            "Periode laporan laba rugi dan neraca berbeda."
        )

    if (
        not cashflow.empty
        and _latest_period(cashflow) != _latest_period(financials)
    ):
        warnings.append(
            "Periode arus kas dan laba rugi berbeda."
        )

    if ebitda is not None:
        warnings.append(
            "EBITDA berasal dari klasifikasi Yahoo Finance; "
            "verifikasi definisinya terhadap laporan resmi emiten."
        )

    latest_price_date = str(history["Date"].iloc[-1])
    latest_financial_period = _latest_period(financials)
    latest_balance_period = _latest_period(balance)
    latest_cashflow_period = _latest_period(cashflow)
    fundamental_gap_days = None
    fundamental_freshness_status = "UNKNOWN"
    try:
        price_timestamp = pd.Timestamp(latest_price_date)
        financial_timestamp = pd.Timestamp(latest_financial_period)
        if not pd.isna(price_timestamp) and not pd.isna(financial_timestamp):
            fundamental_gap_days = abs((price_timestamp.date() - financial_timestamp.date()).days)
            fundamental_freshness_status = "CURRENT" if fundamental_gap_days <= 180 else "STALE"
            if fundamental_freshness_status == "STALE":
                warnings.append(
                    f"Fundamental statements are STALE: latest price and income statement period differ by {fundamental_gap_days} days. Refresh the latest issuer filing before relying on valuation."
                )
    except (TypeError, ValueError, OverflowError):
        fundamental_gap_days = None

    trend = (
        "Bullish (SMA20 > SMA50)"
        if sma20 > sma50 else "Bearish (SMA20 < SMA50)"
    ) if sma20 is not None and sma50 is not None else "Insufficient history"

    rsi_signal = (
        "Unavailable" if rsi is None
        else "Potentially overbought" if rsi >= 70
        else "Potentially oversold" if rsi <= 30
        else "Neutral range"
    )

    ratios = {
        "Revenue": revenue,
        "Net income": net_income_parent,
        "Net income attributable to parent": net_income_parent,
        "Net income including noncontrolling interests": net_income_consolidated,
        "Operating income": operating_income,
        "EBIT": ebit,
        "EBITDA": ebitda,
        "Normalized EBITDA": normalized_ebitda,
        "Tax provision": tax_provision,
        "Pretax income": pretax_income,
        "Tax Rate For Calcs": tax_rate_for_calcs,
        "Depreciation and amortization": depreciation_amortization,
        "Accounts receivable": accounts_receivable,
        "Inventory": inventory,
        "Accounts payable": accounts_payable,
        "Market capitalization": market_cap,
        "Shares outstanding": shares_outstanding,
        "Shares outstanding source": shares_source,
        "Market cap implied shares": market_cap_implied_shares,
        "Shares / market cap consistency variance (%)": shares_consistency_variance_pct,
        "Shares validation status": shares_validation_status,
        "Reconstructed market capitalization": (
            shares_outstanding * market_reference_price
            if shares_outstanding is not None else None
        ),
        "Total stockholders equity": total_stockholders_equity,
        "Total assets": total_assets,
        "Prior total assets": prior_total_assets,
        "Average total assets": average_total_assets,
        "Total liabilities": total_liabilities,
        "Prior stockholders equity": prior_stockholders_equity,
        "Average stockholders equity": average_stockholders_equity,
        "Calculated ROE (%)": (
            net_income_parent / average_stockholders_equity * 100
            if net_income_parent is not None and average_stockholders_equity is not None
            and average_stockholders_equity > 0 else None
        ),
        "Trailing P/E": raw_pe,
        "Price to book": raw_pb,
        "ROE (%)": roe,
        "Debt to equity": debt_to_equity,
        "Dividend yield (%)": dividend_yield,
        "Operating cash flow": operating_cash_flow,
        "Capital expenditure": capex,
        "Free cash flow": free_cash_flow,
        "Free cash flow source": (
            "Yahoo Finance reported Free Cash Flow"
            if _statement_value(cashflow, ["Free Cash Flow"]) is not None
            else "Operating cash flow less absolute CAPEX"
            if fcfe is not None else "unavailable"
        ),
        "FCFE": fcfe,
        "FCFE proxy": fcfe_proxy,
        "Net borrowing": net_borrowing,
        "Net borrowing source": net_borrowing_source,
        "FCFF": fcff,
        "FCFE source": (
            "Operating cash flow less CAPEX plus net borrowing; "
            + net_borrowing_source
            if fcfe is not None
            else "unavailable; cash-flow statement net borrowing rows are incomplete"
        ),
        "FCFE proxy source": "Operating cash flow less absolute CAPEX; excludes net borrowing",
        "FCFF source": "FCFF proxy: OCF less absolute CAPEX plus after-tax interest add-back" if fcff is not None else "unavailable; interest expense or tax rate missing",
        "Interest expense": interest_expense,
        "Effective tax rate": effective_tax_rate,
        "Total debt": total_debt,
        "Cash and equivalents": cash,
    }

    return {
        "ticker": ticker_symbol,
        "market": market_info["market"],
        "exchange": market_info["exchange"],
        "company": info.get("longName") or info.get("shortName") or ticker_symbol,
        "company_profile": {
            "business_summary": info.get("longBusinessSummary"),
            "website": info.get("website"),
            "phone": info.get("phone"),
            "address": ", ".join(str(info.get(key)) for key in (
                "address1", "address2", "city", "state", "zip", "country"
            ) if info.get(key)),
            "full_time_employees": info.get("fullTimeEmployees"),
            "founded_year": info.get("founded"),
            "source": "Yahoo Finance company metadata",
        },
        "company_officers": company_officers,
        "major_shareholders": major_shareholders,
        "ownership_data_note": (
            "Daftar pemegang saham ini hanya mencakup institusi/reksa dana "
            "yang diungkapkan provider, bukan daftar pemegang saham pengendali "
            "atau daftar pemegang saham resmi emiten. Verifikasi pemegang saham "
            "di atas 1% melalui laporan tahunan/keterbukaan informasi BEI."
        ),
        "sector": info.get("sector") or "Not disclosed",
        "industry": info.get("industry") or "Not disclosed",
        "currency": quote_currency,
        "quote_currency": quote_currency,
        "financial_currency": financial_currency,
        "quote_currency_source": quote_currency_source,
        "financial_currency_source": financial_currency_source,
        "shares_outstanding_source": shares_source,
        "as_of": datetime.now(timezone.utc).isoformat(),
        "latest_price_date": latest_price_date,
        "latest_financial_period": latest_financial_period,
        "latest_balance_period": latest_balance_period,
        "latest_cashflow_period": latest_cashflow_period,
        "fundamental_gap_days": fundamental_gap_days,
        "fundamental_freshness_status": fundamental_freshness_status,
        "price": latest,
        "previous_close": previous,
        "change_pct": change_pct,
        "period_return_pct": total_return,
        "sma20": sma20,
        "sma50": sma50,
        "sma200": sma200,
        "rsi14": rsi,
        "annualized_volatility_pct": volatility,
        "trend": trend,
        "rsi_signal": rsi_signal,
        "ratios": ratios,
        "statements": {
            "income_statement": financials.copy(),
            "balance_sheet": balance.copy(),
            "cash_flow": cashflow.copy(),
        },
        "history": history[
            ["Date", "Open", "High", "Low", "Close", "Volume"]
        ],
        "data_source": "Yahoo Finance via yfinance",
        "data_quality_warnings": warnings,
        "data_quality_note": (
            "Harga dan kapitalisasi pasar menggunakan mata uang kuotasi. "
            "Fundamental dan DCF menggunakan mata uang laporan keuangan. "
            "ROE, DER, dan dividend yield dinyatakan dalam persen. "
            "Periksa kembali satuan, periode, dan definisi terhadap laporan resmi."
        ),
        "disclaimer": (
            "Data may be delayed, incomplete, restated, or unavailable. "
            "Not investment advice."
        )
    }



def calculate_dcf(
    data: dict,
    years: int = 5,
    growth: float = 0.05,
    wacc: float = 0.12,
    terminal_growth: float = 0.025,
    fx_rate: float | None = None,
    fx_source_date: str | None = None,
    cash_flow_method: str = "auto",
    cost_of_equity: float | None = None,
) -> dict:
    """Calculate FCFF enterprise DCF or FCFE equity DCF with explicit classification."""

    if not isinstance(data, dict):
        return {"available": False, "reason": "Data saham tidak valid."}

    if is_financial_institution(data):
        return {
            "available": False,
            "reason": (
                "DCF berbasis FCF perusahaan non-keuangan tidak digunakan "
                "untuk bank/asuransi. Gunakan pendekatan valuasi khusus sektor."
            )
        }

    ratios = data.get("ratios", {})
    requested_method = str(cash_flow_method or "auto").strip().upper()
    if requested_method not in {"AUTO", "FCFF", "FCFE", "FCFE_PROXY"}:
        return {"available": False, "reason": "Metode cash flow harus AUTO, FCFF, atau FCFE."}
    fcff = _number(ratios.get("FCFF"))
    fcfe = _number(ratios.get("FCFE"))
    fcfe_proxy = _number(ratios.get("FCFE proxy"))
    yahoo_fcf = _number(ratios.get("Free cash flow"))
    debt = _number(ratios.get("Total debt"))
    cash = _number(ratios.get("Cash and equivalents"))
    shares = _number(ratios.get("Shares outstanding"))

    method = requested_method
    model_warnings = []
    if method == "AUTO":
        method = (
            "FCFF" if fcff is not None and fcff > 0 and debt is not None and cash is not None
            else "FCFE" if fcfe is not None and fcfe > 0
            else "FCFE_PROXY"
        )
    if method == "FCFF":
        if wacc <= terminal_growth:
            return {"available": False, "reason": "WACC harus lebih tinggi daripada terminal growth."}
        fcf = fcff
        if fcf is None:
            return {"available": False, "reason": "FCFF belum dapat dihitung: diperlukan OCF, CAPEX, interest expense, dan tax rate yang valid."}
    elif method == "FCFE":
        fcf = fcfe
        if fcf is None:
            return {"available": False, "reason": "FCFE belum dapat dihitung dari operating cash flow dan CAPEX."}
    else:
        fcf = fcfe_proxy if fcfe_proxy is not None else yahoo_fcf
        if fcf is None:
            return {"available": False, "reason": "DCF memerlukan FCFF/FCFE yang valid; OCF-CAPEX proxy tidak tersedia."}
        method = "FCFE_PROXY"
        model_warnings.append("FCFE proxy = operating cash flow less CAPEX; net borrowing tidak tersedia sehingga ini bukan FCFE lengkap. Nilai diperlakukan sebagai equity cash-flow proxy dan net debt tidak dikurangkan lagi.")
    if fcf is None or fcf <= 0:
        return {"available": False, "reason": f"{method} harus positif untuk DCF Gordon Growth standar."}

    if method == "FCFF" and (debt is None or cash is None):
        return {
            "available": False,
            "reason": "FCFF requires total debt and cash untuk rekonsiliasi Enterprise Value ke Equity Value."
        }

    if shares is None or shares <= 0:
        return {
            "available": False,
            "reason": "Shares outstanding tidak tersedia atau tidak valid."
        }

    if not isinstance(years, int) or isinstance(years, bool) or not 1 <= years <= 20:
        return {"available": False, "reason": "Periode proyeksi harus bilangan bulat 1 sampai 20 tahun."}

    growth = _number(growth)
    wacc = _number(wacc)
    terminal_growth = _number(terminal_growth)

    if any(x is None for x in (growth, wacc, terminal_growth)):
        return {"available": False, "reason": "Asumsi DCF harus berupa angka valid."}

    if growth <= -1 or growth > 1:
        return {"available": False, "reason": "FCF growth harus lebih besar dari -100% dan tidak boleh melebihi 100%."}

    if not 0 < wacc <= 1:
        return {"available": False, "reason": "WACC harus lebih besar dari 0% dan maksimal 100%."}

    if not -1 < terminal_growth < 1:
        return {"available": False, "reason": "Terminal growth harus di antara -100% dan 100%."}

    discount_rate = wacc
    if method in {"FCFE", "FCFE_PROXY"}:
        selected_coe = _number(cost_of_equity)
        if selected_coe is None:
            selected_coe = wacc
            model_warnings.append("Cost of equity tidak diberikan; WACC dipakai sebagai fallback untuk FCFE. Ganti dengan cost of equity yang sesuai sebelum keputusan investasi.")
        if not 0 < selected_coe <= 1 or selected_coe <= terminal_growth:
            return {"available": False, "reason": "Cost of equity harus positif, maksimal 100%, dan lebih tinggi daripada terminal growth."}
        discount_rate = selected_coe

    forecast = []
    pv_sum = 0.0

    for year in range(1, years + 1):
        cash_flow = fcf * ((1 + growth) ** year)
        pv = cash_flow / ((1 + discount_rate) ** year)
        pv_sum += pv

        forecast.append({
            "Year": year,
            "FCF": cash_flow,
            "Present value": pv
        })

    terminal_value = (
        forecast[-1]["FCF"] * (1 + terminal_growth)
        / (discount_rate - terminal_growth)
    )
    terminal_pv = terminal_value / ((1 + discount_rate) ** years)

    present_value = pv_sum + terminal_pv
    if method == "FCFF":
        enterprise_value = present_value
        net_debt = debt - cash
        equity_value = enterprise_value - net_debt
    else:
        enterprise_value = None
        net_debt = None
        equity_value = present_value
    if not all(math.isfinite(value) for value in (
        pv_sum, terminal_value, terminal_pv, equity_value
    )) or (enterprise_value is not None and not math.isfinite(enterprise_value)):
        return {"available": False, "reason": "Hasil DCF mengalami overflow numerik atau mengandung nilai non-finite."}
    if equity_value <= 0:
        return {
            "available": False,
            "reason": "Equity value tidak positif; intrinsic value per saham tidak layak ditampilkan.",
            "enterprise_value": enterprise_value,
            "net_debt": net_debt,
            "equity_value": equity_value,
        }
    intrinsic_value = equity_value / shares
    terminal_value_share_pct = terminal_pv / present_value * 100 if present_value > 0 else None
    model_warnings.append(
        "FCFF versus FCFE: FCFF uses WACC and an EV-to-equity net-debt bridge; FCFE uses cost of equity and is already an equity cash flow. Verify reported statement definitions and periods."
    )
    shares_source = str(ratios.get("Shares outstanding source") or "")
    if shares_source.startswith("Implied estimate"):
        model_warnings.append("Shares outstanding is an implied market-cap / price estimate, not an issuer-reported share count; intrinsic value per share is indicative pending filing verification.")
    if ratios.get("Shares validation status", "").startswith("REVIEW REQUIRED"):
        model_warnings.append("Shares outstanding does not reconcile to market capitalization and current price within 5%; review before relying on per-share valuation.")
    if method == "FCFF":
        model_warnings.append("FCFF is an estimate built from OCF less CAPEX plus after-tax interest; validate interest classification, cash taxes, and reporting basis against issuer filings.")
    if terminal_value_share_pct is not None and terminal_value_share_pct > 75:
        model_warnings.append("PV terminal value exceeds 75% of total present value; valuation is highly sensitive to terminal assumptions.")

    financial_currency = (
        data.get("financial_currency") or data.get("currency", "Unknown")
    )
    quote_currency = data.get("currency", "Unknown")

    display_currency = financial_currency
    conversion_applied = False

    if financial_currency != quote_currency:
        if fx_rate is not None:
            fx_rate = _number(fx_rate)

            if fx_rate is None or fx_rate <= 0:
                return {
                    "available": False,
                    "reason": "Kurs konversi harus berupa angka positif."
                }

            intrinsic_value *= fx_rate
            display_currency = quote_currency
            conversion_applied = True
    if not math.isfinite(intrinsic_value):
        return {"available": False, "reason": "Intrinsic value per share melampaui rentang numerik yang didukung."}

    return {
        "available": True,
        "base_fcf": fcf,
        "forecast": pd.DataFrame(forecast),
        "pv_forecast": pv_sum,
        "terminal_value": terminal_value,
        "pv_terminal_value": terminal_pv,
        "enterprise_value": enterprise_value,
        "present_value_of_equity_cash_flows": present_value if method != "FCFF" else None,
        "cash_flow_method": method,
        "cash_flow_source": ratios.get("FCFF source") if method == "FCFF" else ratios.get("FCFE source") if method == "FCFE" else ratios.get("FCFE proxy source") or ratios.get("Free cash flow source"),
        "discount_rate": discount_rate,
        "terminal_value_share_pct": terminal_value_share_pct,
        "model_warnings": model_warnings,
        "total_debt": debt,
        "cash": cash,
        "net_debt": net_debt,
        "equity_value": equity_value,
        "shares_outstanding": shares,
        "intrinsic_value_per_share": intrinsic_value,
        "currency": financial_currency,
        "display_currency": display_currency,
        "quote_currency": quote_currency,
        "fx_rate": fx_rate if conversion_applied else None,
        "fx_source_date": fx_source_date if conversion_applied else None,
        "fx_conversion_applied": conversion_applied,
        "assumptions": {
            "years": years,
            "growth": growth,
            "wacc": wacc,
            "discount_rate": discount_rate,
            "cost_of_equity": discount_rate if method in {"FCFE", "FCFE_PROXY"} else None,
            "cash_flow_method": method,
            "terminal_growth": terminal_growth
        },
        "warning": (
            ("FCFF proxy: PV arus kas bebas operasi didiskontokan dengan WACC; Equity Value = EV - net debt. "
             if method == "FCFF" else
             "FCFE: PV arus kas untuk pemegang saham didiskontokan dengan cost of equity; tidak ada pengurangan net debt kedua kali. "
             if method == "FCFE" else
             "FCFE proxy: OCF less CAPEX didiskontokan dengan cost of equity, tetapi net borrowing tidak tersedia; bukan FCFE lengkap. ")
            + "Periksa klasifikasi arus kas, sumber laporan, jumlah saham, periode, asumsi, dan kurs. Bukan rekomendasi investasi."
        )
    }


def dcf_sensitivity(
    data: dict,
    growth_rates=None,
    wacc_rates=None,
    years: int = 5,
    terminal_growth: float = 0.025,
    fx_rate: float | None = None,
    cash_flow_method: str = "auto",
    cost_of_equity: float | None = None,
) -> dict:
    """Build a DCF sensitivity matrix using the same FCFF/FCFE bridge as the base case."""
    if is_financial_institution(data):
        return {"available": False, "reason": "Sensitivity DCF tidak digunakan untuk bank/asuransi."}
    if not isinstance(years, int) or isinstance(years, bool) or not 1 <= years <= 20:
        return {"available": False, "reason": "Periode proyeksi harus 1 sampai 20 tahun."}

    growth_rates = list(growth_rates if growth_rates is not None else [0.00, 0.05, 0.10])
    wacc_rates = list(wacc_rates if wacc_rates is not None else [0.10, 0.12, 0.14])
    if not growth_rates or not wacc_rates:
        return {"available": False, "reason": "Skenario growth dan discount rate tidak boleh kosong."}

    share_rows, ev_rows = [], []
    resolved_method = None
    display_currency = data.get("financial_currency") or data.get("currency", "Unknown")
    for growth_rate in growth_rates:
        g = _number(growth_rate)
        if g is None or not -1 < g <= 1:
            return {"available": False, "reason": "Growth scenario harus lebih besar dari -100% dan maksimal 100%."}
        share_row = {"FCF growth": g}
        ev_row = {"FCF growth": g}
        for discount_rate in wacc_rates:
            w = _number(discount_rate)
            if w is None or not 0 < w <= 1 or w <= terminal_growth:
                return {"available": False, "reason": "Setiap discount rate harus positif dan lebih tinggi daripada terminal growth."}
            result = calculate_dcf(
                data,
                years=years,
                growth=g,
                wacc=w,
                terminal_growth=terminal_growth,
                fx_rate=fx_rate,
                cash_flow_method=cash_flow_method,
                cost_of_equity=w if str(cash_flow_method).upper() in {"AUTO", "FCFE", "FCFE_PROXY"} else cost_of_equity,
            )
            if not result.get("available"):
                return {"available": False, "reason": result.get("reason", "DCF sensitivity cell unavailable.")}
            resolved_method = result.get("cash_flow_method")
            display_currency = result.get("display_currency", display_currency)
            column = f"Discount rate {w:.1%}"
            share_row[column] = result.get("intrinsic_value_per_share")
            ev_row[column] = result.get("enterprise_value")
        share_rows.append(share_row)
        ev_rows.append(ev_row)

    return {
        "available": True,
        "matrix": pd.DataFrame(share_rows),
        "enterprise_value_matrix": pd.DataFrame(ev_rows),
        "currency": display_currency,
        "cash_flow_method": resolved_method,
        "warning": (
            f"Nilai dalam {display_currency} per saham. Metode: {resolved_method}. "
            "Untuk FCFF, baris/kolom adalah WACC; untuk FCFE, discount rate diperlakukan sebagai cost of equity."
        ),
    }


def build_research_summary(data: dict) -> list[str]:
    return [
        f"Perubahan harga harian: {data['change_pct']:.2f}%."
        if data.get("change_pct") is not None
        else "Perubahan harga harian tidak tersedia.",

        f"Return periode data: {data['period_return_pct']:.2f}%."
        if data.get("period_return_pct") is not None
        else "Return periode tidak tersedia.",

        f"Tren moving average: {data['trend']}.",

        f"RSI 14: {data['rsi14']:.1f} ({data['rsi_signal']})."
        if data.get("rsi14") is not None
        else "RSI tidak tersedia.",

        f"Volatilitas tahunan historis: {data['annualized_volatility_pct']:.2f}%."
        if data.get("annualized_volatility_pct") is not None
        else "Volatilitas tidak tersedia."
    ]
