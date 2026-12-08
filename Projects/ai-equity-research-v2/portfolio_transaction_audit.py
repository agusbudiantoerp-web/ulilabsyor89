"""Read-only transaction lifecycle register with reproducible row fingerprints.

Fingerprints identify normalized row content; they are not a digital signature,
broker confirmation, or tamper-evident chained audit log.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

import pandas as pd

from portfolio_cashflow import normalize_events


def _calendar_date(value, label: str) -> pd.Timestamp:
    if value is None or isinstance(value, bool) or type(value).__name__ in {"bool_", "bool"}:
        raise ValueError(f"{label} harus berupa tanggal valid.")
    if isinstance(value, (int, float)):
        raise ValueError(f"{label} harus berupa tanggal kalender, bukan angka.")
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"{label} harus berupa tanggal valid.")
    stamp = pd.Timestamp(parsed)
    if stamp.tzinfo is not None:
        raise ValueError(f"{label} harus berupa tanggal kalender tanpa timezone.")
    return stamp.normalize()


def _iso(value):
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    return pd.Timestamp(value).date().isoformat()


def _fingerprint(record: dict) -> str:
    canonical = {
        "trade_date": _iso(record.get("date")),
        "event_type": str(record.get("event_type") or "").upper(),
        "ticker": str(record.get("ticker") or "").upper(),
        "amount": None if pd.isna(record.get("amount")) else float(record["amount"]),
        "quantity": None if pd.isna(record.get("quantity")) else float(record["quantity"]),
        "price": None if pd.isna(record.get("price")) else float(record["price"]),
        "settlement_date": _iso(record.get("settlement_date")),
        "notes": str(record.get("notes") or ""),
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_transaction_lifecycle_audit(events, *, as_of_date) -> dict:
    """Create a row-level audit register without posting or changing events."""
    as_of = _calendar_date(as_of_date, "As-of date")
    if isinstance(events, pd.DataFrame):
        raw = events.copy()
    elif events is None:
        raw = []
    else:
        raw = list(events)
    if isinstance(raw, pd.DataFrame) and raw.empty:
        raw = pd.DataFrame(columns=[
            "id", "created_at", "date", "event_type", "amount", "ticker",
            "quantity", "price", "settlement_date", "notes",
        ])
    elif isinstance(raw, list) and not raw:
        raw = pd.DataFrame(columns=[
            "id", "created_at", "date", "event_type", "amount", "ticker",
            "quantity", "price", "settlement_date", "notes",
        ])
    frame = normalize_events(raw)
    if frame.empty:
        empty = pd.DataFrame(columns=[
            "event_id", "created_at", "trade_date", "settlement_date",
            "event_type", "ticker", "amount", "quantity", "price",
            "lifecycle_status", "days_to_settlement", "source_fingerprint",
            "potential_duplicate",
        ])
        return {
            "as_of_date": as_of.date().isoformat(),
            "records": empty,
            "status_counts": {},
            "event_count": 0,
            "potential_duplicate_count": 0,
            "read_only": True,
            "limitations": [
                "Fingerprint SHA-256 mengidentifikasi isi baris ternormalisasi; bukan tanda tangan digital atau bukti broker.",
                "Status settlement hanya berdasarkan tanggal yang tercatat, bukan konfirmasi kustodian/broker.",
            ],
        }

    rows = []
    for record in frame.to_dict("records"):
        trade_date = _calendar_date(record.get("date"), "Trade date")
        settlement_value = record.get("settlement_date")
        settlement_date = (
            _calendar_date(settlement_value, "Settlement date")
            if settlement_value is not None and not pd.isna(settlement_value) and str(settlement_value).strip()
            else None
        )
        kind = str(record.get("event_type") or "").upper()
        if trade_date > as_of:
            lifecycle_status = "FUTURE EVENT — EXCLUDED"
        elif kind in {"BUY", "SELL"} and settlement_date is None:
            lifecycle_status = "SETTLEMENT DATE NOT RECORDED"
        elif kind in {"BUY", "SELL"} and settlement_date > as_of:
            lifecycle_status = "PENDING SETTLEMENT"
        elif kind in {"BUY", "SELL"}:
            lifecycle_status = "SETTLEMENT DATE REACHED — NOT BROKER CONFIRMED"
        else:
            lifecycle_status = "LEDGER EVENT — NOT BROKER VERIFIED"
        days = (
            int((settlement_date - as_of).days)
            if settlement_date is not None and settlement_date > as_of and trade_date <= as_of
            else None
        )
        rows.append({
            "event_id": record.get("id"),
            "created_at": record.get("created_at"),
            "trade_date": trade_date.date().isoformat(),
            "settlement_date": settlement_date.date().isoformat() if settlement_date is not None else None,
            "event_type": kind,
            "ticker": str(record.get("ticker") or "").upper(),
            "amount": float(record["amount"]),
            "quantity": None if pd.isna(record.get("quantity")) else float(record["quantity"]),
            "price": None if pd.isna(record.get("price")) else float(record["price"]),
            "lifecycle_status": lifecycle_status,
            "days_to_settlement": days,
            "source_fingerprint": _fingerprint(record),
        })

    counts = Counter(row["source_fingerprint"] for row in rows)
    for row in rows:
        row["potential_duplicate"] = counts[row["source_fingerprint"]] > 1
    result = pd.DataFrame(rows, columns=[
        "event_id", "created_at", "trade_date", "settlement_date",
        "event_type", "ticker", "amount", "quantity", "price",
        "lifecycle_status", "days_to_settlement", "source_fingerprint",
        "potential_duplicate",
    ])
    status_counts = result["lifecycle_status"].value_counts().to_dict()
    return {
        "as_of_date": as_of.date().isoformat(),
        "records": result,
        "status_counts": {str(key): int(value) for key, value in status_counts.items()},
        "event_count": int(len(result)),
        "potential_duplicate_count": int(result["potential_duplicate"].sum()),
        "read_only": True,
        "limitations": [
            "Fingerprint SHA-256 mengidentifikasi isi baris ternormalisasi; bukan tanda tangan digital, bukti broker, atau audit chain anti-perubahan.",
            "Tanggal settlement yang kosong tetap tidak terverifikasi; sistem tidak mengasumsikan trade date sama dengan settlement date.",
            "Status settlement yang tanggalnya telah tiba bukan konfirmasi dana diterima/dibayar oleh broker atau kustodian.",
            "Baris dengan fingerprint sama hanya ditandai sebagai potensi duplikat; tidak dihapus atau digabung otomatis.",
            "Nilai amount menggunakan mata uang sumber dan tidak dikonversi atau digabung lintas mata uang.",
        ],
    }
