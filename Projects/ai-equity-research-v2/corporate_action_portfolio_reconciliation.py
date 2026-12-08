"""Reconcile estimated corporate-action entitlements with actual portfolio cash events.

Estimates never post ledger events. Dividend cash matching is date/ticker based;
the ledger has no per-event currency or gross/net tax basis, so amount variance
is intentionally not calculated.
"""
from __future__ import annotations

from datetime import date, datetime
import pandas as pd

from dividend_entitlements import estimate_dividend_entitlements
from portfolio_cashflow import normalize_events
from rights_issue_entitlements import estimate_rights_issue_entitlements


def build_corporate_action_portfolio_reconciliation(
    portfolio_events,
    corporate_events,
    *,
    initial_positions=None,
    as_of: date | datetime | str | None = None,
) -> dict:
    try:
        reference = pd.Timestamp(date.today() if as_of is None else as_of)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Tanggal as_of harus valid.") from None
    if pd.isna(reference):
        raise ValueError("Tanggal as_of harus valid.")
    reference = pd.Timestamp(reference.date())
    portfolio_source = [] if portfolio_events is None else portfolio_events
    if isinstance(portfolio_source, (list, tuple)) and not portfolio_source:
        portfolio_source = pd.DataFrame(
            columns=["date", "event_type", "amount", "ticker", "quantity", "price"]
        )
    corporate_source = [] if corporate_events is None else corporate_events
    if isinstance(corporate_source, (list, tuple)) and not corporate_source:
        corporate_source = pd.DataFrame(
            columns=["ticker", "event_type", "event_date", "status", "source", "retrieved_at"]
        )
    ledger = normalize_events(portfolio_source)
    dividends = estimate_dividend_entitlements(
        portfolio_source, corporate_source, initial_positions=initial_positions
    )
    rights = estimate_rights_issue_entitlements(
        portfolio_source, corporate_source, initial_positions=initial_positions
    )
    receipts = ledger.loc[ledger["event_type"].eq("DIVIDEND")].copy()
    receipt_rows = []
    for item in dividends["entitlements"].to_dict("records"):
        ticker = str(item["ticker"]).strip().upper()
        pay_date = pd.Timestamp(item["pay_date"]).normalize()
        matches = receipts.loc[
            receipts["ticker"].eq(ticker) & receipts["date"].dt.normalize().eq(pay_date)
        ]
        actual_amount = float(matches["amount"].sum()) if not matches.empty else None
        if not matches.empty:
            status = "CASH RECEIPT RECORDED — AMOUNT NOT RECONCILED"
        elif pay_date > reference:
            status = "PAYMENT NOT YET DUE"
        else:
            status = "RECEIPT NOT RECORDED IN LEDGER"
        receipt_rows.append({
            "ticker": ticker,
            "pay_date": pay_date,
            "gross_entitlement_estimate": float(item["gross_entitlement_estimate"]),
            "entitlement_currency": item["currency"],
            "matching_dividend_events": int(len(matches)),
            "ledger_dividend_amount": actual_amount,
            "ledger_currency": "NOT STORED PER EVENT",
            "status": status,
            "source": item.get("source", ""),
        })
    dividend_frame = pd.DataFrame(receipt_rows)
    rights_frame = rights["entitlements"].copy()
    if not rights_frame.empty:
        rights_frame["reconciliation_status"] = (
            "ESTIMATE ONLY — SUBSCRIPTION / RIGHTS SALE NOT VERIFIED"
        )
    warnings = list(dict.fromkeys(list(dividends["warnings"]) + list(rights["warnings"])))
    if not dividend_frame.empty:
        warnings.append(
            "Pencocokan dividen menggunakan ticker dan pay date. Nominal gross entitlement "
            "tidak dibandingkan dengan kas ledger karena ledger tidak menyimpan currency "
            "per event, status gross/net, pajak, atau bukti broker."
        )
    if not rights_frame.empty:
        warnings.append(
            "Pembelian saham setelah record date tidak dianggap sebagai exercise HMETD; "
            "ledger belum membedakan transaksi exercise, jual hak, dan pembelian reguler."
        )
    return {
        "as_of_date": reference.date().isoformat(),
        "dividend_reconciliation": dividend_frame,
        "rights_entitlements": rights_frame,
        "estimated_dividend_count": int(len(dividend_frame)),
        "dividend_receipt_recorded_count": int(
            dividend_frame["matching_dividend_events"].gt(0).sum()
        ) if not dividend_frame.empty else 0,
        "rights_estimate_count": int(len(rights_frame)),
        "warnings": warnings,
        "status": (
            "CORPORATE ACTIONS REVIEW AVAILABLE"
            if not dividend_frame.empty or not rights_frame.empty
            else "NO COMPLETE CONFIRMED ENTITLEMENT"
        ),
        "limitations": [
            "Dividend and rights calculations remain estimates based on trade-date ledger history and confirmed event dates.",
            "No estimated entitlement is automatically posted as DIVIDEND, BUY, SELL, or SPLIT.",
            "Dividend cash receipt matching uses ticker and pay date only; amount/currency/tax reconciliation requires broker evidence.",
            "Rights issue exercise, rights sale, fractional handling, settlement rules and oversubscription are not inferred.",
            "Initial holdings must be explicitly supplied to the entitlement engine when the transaction ledger starts after the actual acquisition date.",
        ],
    }
