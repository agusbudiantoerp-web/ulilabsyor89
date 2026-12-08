"""Trade-date / settlement-date cash replay for the portfolio cash ledger.

This module is intentionally price-independent: it reconciles settled cash,
available cash, unsettled payables/receivables and trade-date share quantities.
It does not infer settlement calendars or modify the source ledger.
"""
from __future__ import annotations

import math
import numbers
from collections import defaultdict
from collections.abc import Mapping

import pandas as pd

from portfolio_cashflow import normalize_events


def _as_date(value, label: str) -> pd.Timestamp:
    if value is None or isinstance(value, numbers.Number) or isinstance(value, bool) or type(value).__name__ in {"bool_", "bool"}:
        raise ValueError(f"{label} harus berupa tanggal valid.")
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"{label} harus berupa tanggal valid.")
    stamp = pd.Timestamp(parsed)
    if stamp.tzinfo is not None:
        raise ValueError(f"{label} harus berupa tanggal kalender tanpa timezone.")
    return stamp.normalize()


def reconcile_settlement_cash(
    events,
    *,
    as_of_date,
    initial_cash: float = 0.0,
    initial_positions: Mapping[str, float] | None = None,
) -> dict:
    """Replay cash and share quantities with explicit settlement dates.

    BUY/SELL change share quantities on trade date. BUY cash remains reserved
    as a payable until settlement; SELL proceeds remain receivable until
    settlement. Dividends, fees, taxes, deposits and withdrawals affect cash
    on their recorded event date. All amounts must use one base currency.
    """
    as_of = _as_date(as_of_date, "As-of date")
    if isinstance(initial_cash, bool) or type(initial_cash).__name__ in {"bool_", "bool"}:
        raise ValueError("Initial cash harus angka finite non-negatif.")
    try:
        cash = float(initial_cash)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Initial cash harus angka finite non-negatif.") from None
    if not math.isfinite(cash) or cash < 0:
        raise ValueError("Initial cash harus angka finite non-negatif.")
    if initial_positions is not None and not isinstance(initial_positions, Mapping):
        raise ValueError("Initial positions harus berupa mapping.")
    positions = {}
    for ticker, quantity in (initial_positions or {}).items():
        symbol = str(ticker).strip().upper()
        if not symbol or symbol in positions:
            raise ValueError("Ticker posisi awal harus unik dan tidak kosong.")
        if isinstance(quantity, bool) or type(quantity).__name__ in {"bool_", "bool"}:
            raise ValueError("Jumlah posisi awal harus angka finite non-negatif.")
        try:
            shares = float(quantity)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Jumlah posisi awal harus angka finite non-negatif.") from None
        if not math.isfinite(shares) or shares < 0:
            raise ValueError("Jumlah posisi awal harus angka finite non-negatif.")
        positions[symbol] = shares

    raw = events.copy() if isinstance(events, pd.DataFrame) else list(events or [])
    if isinstance(raw, pd.DataFrame) and raw.empty:
        raw = pd.DataFrame(columns=[
            "date", "event_type", "amount", "ticker", "quantity", "price",
            "settlement_date", "notes",
        ])
    elif isinstance(raw, list) and not raw:
        raw = pd.DataFrame(columns=[
            "date", "event_type", "amount", "ticker", "quantity", "price",
            "settlement_date", "notes",
        ])
    frame = normalize_events(raw)
    if frame.empty:
        return {
            "as_of_date": as_of.date().isoformat(),
            "settled_cash": cash,
            "available_cash": cash,
            "unsettled_receivables": 0.0,
            "unsettled_payables": 0.0,
            "net_cash_including_pending": cash,
            "positions": positions,
            "pending_settlements": pd.DataFrame(columns=[
                "trade_date", "settlement_date", "event_type", "ticker", "amount", "settlement_status",
            ]),
            "timeline": pd.DataFrame(),
            "event_count": 0,
            "status": "NO EVENTS — OPENING BALANCES ONLY",
            "read_only": True,
        }

    frame = frame.loc[frame["date"] <= as_of].copy()
    settlement_map = {}
    for idx, row in frame.iterrows():
        if row["event_type"] not in {"BUY", "SELL"}:
            continue
        value = row.get("settlement_date")
        supplied = value is not None and not pd.isna(value) and str(value).strip() != ""
        settlement = _as_date(value, "Settlement date") if supplied else None
        if settlement is not None and settlement < pd.Timestamp(row["date"]).normalize():
            raise ValueError("Settlement date tidak boleh lebih awal dari trade date.")
        settlement_map[idx] = settlement
    frame["_settlement_date"] = pd.Series(settlement_map).reindex(frame.index)

    settlements_by_date = defaultdict(list)
    pending = []
    unsettled_payables = 0.0
    unsettled_receivables = 0.0
    event_groups = {
        pd.Timestamp(day).normalize(): group.to_dict("records")
        for day, group in frame.groupby("date", sort=True)
    }
    timeline_dates = set(event_groups)
    timeline_dates.update(
        value for value in settlement_map.values() if value is not None and value <= as_of
    )
    timeline_dates.add(as_of)
    rows = []
    for when in sorted(timeline_dates):
        for settlement in settlements_by_date.pop(when, []):
            cash += settlement["cash_delta"]
            if settlement["event_type"] == "BUY":
                unsettled_payables = max(0.0, unsettled_payables - settlement["amount"])
            else:
                unsettled_receivables = max(0.0, unsettled_receivables - settlement["amount"])
            pending.remove(settlement)

        for row in event_groups.get(when, []):
            kind = str(row["event_type"])
            ticker = str(row.get("ticker") or "").upper()
            amount = float(row["amount"])
            quantity = float(row["quantity"]) if pd.notna(row.get("quantity")) else 0.0
            if kind == "DEPOSIT":
                cash += amount
            elif kind == "WITHDRAWAL":
                if cash - unsettled_payables + 1e-8 < amount:
                    raise ValueError(f"Cash tersedia tidak cukup untuk WITHDRAWAL pada {when.date()}.")
                cash -= amount
            elif kind == "DIVIDEND":
                cash += amount
            elif kind == "FEE" or kind == "TAX":
                if cash - unsettled_payables + 1e-8 < amount:
                    raise ValueError(f"Cash tersedia tidak cukup untuk {kind} pada {when.date()}.")
                cash -= amount
            elif kind == "BUY":
                if cash - unsettled_payables + 1e-8 < amount:
                    raise ValueError(f"Cash tersedia tidak cukup untuk BUY {ticker} pada {when.date()}.")
                positions[ticker] = positions.get(ticker, 0.0) + quantity
                raw_settlement = row.get("_settlement_date")
                settlement_date = None if raw_settlement is None or pd.isna(raw_settlement) else pd.Timestamp(raw_settlement)
                if settlement_date is None or settlement_date > when:
                    item = {
                        "trade_date": when, "settlement_date": settlement_date,
                        "event_type": "BUY", "ticker": ticker, "amount": amount,
                        "settlement_status": "SETTLEMENT DATE NOT RECORDED" if settlement_date is None else "PENDING SETTLEMENT",
                        "cash_delta": -amount,
                    }
                    unsettled_payables += amount
                    if settlement_date is not None:
                        settlements_by_date[settlement_date].append(item)
                    pending.append(item)
                else:
                    cash -= amount
            elif kind == "SELL":
                if quantity > positions.get(ticker, 0.0) + 1e-9:
                    raise ValueError(f"SELL {ticker} melebihi jumlah saham tersedia.")
                positions[ticker] = max(0.0, positions.get(ticker, 0.0) - quantity)
                raw_settlement = row.get("_settlement_date")
                settlement_date = None if raw_settlement is None or pd.isna(raw_settlement) else pd.Timestamp(raw_settlement)
                if settlement_date is None or settlement_date > when:
                    item = {
                        "trade_date": when, "settlement_date": settlement_date,
                        "event_type": "SELL", "ticker": ticker, "amount": amount,
                        "settlement_status": "SETTLEMENT DATE NOT RECORDED" if settlement_date is None else "PENDING SETTLEMENT",
                        "cash_delta": amount,
                    }
                    unsettled_receivables += amount
                    if settlement_date is not None:
                        settlements_by_date[settlement_date].append(item)
                    pending.append(item)
                else:
                    cash += amount
            elif kind == "SPLIT":
                positions[ticker] = positions.get(ticker, 0.0) * quantity
            if cash - unsettled_payables < -1e-8:
                raise ValueError(f"Cash tersedia negatif setelah {kind} pada {when.date()}.")

        rows.append({
            "date": when,
            "settled_cash": max(0.0, cash),
            "available_cash": max(0.0, cash - unsettled_payables),
            "unsettled_receivables": unsettled_receivables,
            "unsettled_payables": unsettled_payables,
            "net_cash_including_pending": cash + unsettled_receivables - unsettled_payables,
            "trade_date_position_count": sum(value > 1e-9 for value in positions.values()),
        })

    pending_frame = pd.DataFrame([
        {key: value for key, value in item.items() if key != "cash_delta"}
        for item in pending
    ], columns=["trade_date", "settlement_date", "event_type", "ticker", "amount", "settlement_status"])
    timeline = pd.DataFrame(rows).set_index("date")
    if pending_frame.empty:
        status = "SETTLED — NO PENDING TRADES"
    elif pending_frame["settlement_date"].isna().any():
        status = "SETTLEMENT DATE NOT RECORDED — REVIEW REQUIRED"
    else:
        status = "PENDING SETTLEMENTS — REVIEW REQUIRED"
    return {
        "as_of_date": as_of.date().isoformat(),
        "settled_cash": float(timeline["settled_cash"].iloc[-1]),
        "available_cash": float(timeline["available_cash"].iloc[-1]),
        "unsettled_receivables": float(timeline["unsettled_receivables"].iloc[-1]),
        "unsettled_payables": float(timeline["unsettled_payables"].iloc[-1]),
        "net_cash_including_pending": float(timeline["net_cash_including_pending"].iloc[-1]),
        "positions": {key: float(value) for key, value in positions.items() if value > 1e-9},
        "pending_settlements": pending_frame,
        "timeline": timeline,
        "event_count": int(len(frame)),
        "status": status,
        "read_only": True,
        "limitations": [
            "Settlement date harus berasal dari bukti broker atau input eksplisit; tidak ada kalender settlement otomatis.",
            "Semua amount wajib menggunakan satu mata uang dasar; tidak ada konversi FX atau cash sub-ledger.",
            "Posisi saham berubah pada trade date; kas BUY/SELL berubah pada settlement date.",
            "Saldo ini merupakan rekonstruksi ledger, bukan konfirmasi saldo bank/kustodian atau status settlement broker.",
            "Tidak ada perubahan otomatis pada event ledger.",
        ],
    }
