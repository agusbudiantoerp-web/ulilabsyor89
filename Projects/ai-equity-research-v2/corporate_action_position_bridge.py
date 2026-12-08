"""Explain broker holding quantity differences that may be caused by confirmed stock splits.

This is an evidence bridge only. It never adjusts portfolio quantities or broker snapshots.
"""
from __future__ import annotations

import math
import pandas as pd

from corporate_action_calendar import normalize_corporate_events


def explain_split_related_position_differences(snapshot_result, corporate_events, *, shares_tolerance=1e-8):
    """Compare broker snapshot quantity differences with confirmed splits in the date window.

    Requires a comparable snapshot, verified matching account IDs, same currency,
    and explicit ledger/broker as-of dates. Only non-stale, non-conflicting,
    CONFIRMED STOCK_SPLIT events are used as explanatory evidence.
    """
    if not isinstance(snapshot_result, dict):
        raise ValueError("Hasil snapshot reconciliation harus berupa dictionary.")
    try:
        tolerance = float(shares_tolerance)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("shares_tolerance harus finite dan non-negatif.") from None
    if isinstance(shares_tolerance, bool) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("shares_tolerance harus finite dan non-negatif.")
    details = snapshot_result.get("details")
    if not isinstance(details, pd.DataFrame) or not {"item_type", "ticker", "ledger_balance", "broker_balance", "status"}.issubset(details.columns):
        raise ValueError("Detail snapshot tidak lengkap.")
    if not snapshot_result.get("comparable") or not snapshot_result.get("account_verified"):
        return {
            "status": "BLOCKED — SNAPSHOT IDENTITY NOT VERIFIED",
            "details": pd.DataFrame(),
            "explained_count": 0,
            "review_count": 0,
            "read_only": True,
            "limitations": ["Bridge split hanya berjalan jika snapshot comparable dan account ID ledger/broker telah cocok dan diverifikasi."],
        }
    if corporate_events is None:
        corporate_events = []
    elif not isinstance(corporate_events, pd.DataFrame):
        corporate_events = list(corporate_events)
    if isinstance(corporate_events, pd.DataFrame) and corporate_events.empty:
        corporate_events = []
    if isinstance(corporate_events, list) and not corporate_events:
        return {
            "status": "NO CORPORATE ACTION EVIDENCE",
            "details": pd.DataFrame(),
            "explained_count": 0,
            "review_count": 0,
            "read_only": True,
            "limitations": ["Corporate action calendar kosong; tidak ada bukti split untuk menjelaskan perbedaan posisi."],
        }
    ledger_date = pd.Timestamp(snapshot_result.get("ledger_as_of_date"))
    broker_date = pd.Timestamp(snapshot_result.get("broker_as_of_date"))
    if pd.isna(ledger_date) or pd.isna(broker_date) or broker_date < ledger_date:
        raise ValueError("Rentang tanggal snapshot tidak valid.")
    if broker_date == ledger_date:
        return {
            "status": "NO INTERVENING CORPORATE ACTION WINDOW",
            "details": pd.DataFrame(),
            "explained_count": 0,
            "review_count": 0,
            "read_only": True,
            "limitations": ["Tanggal ledger dan broker sama; tidak ada rentang split setelah cut-off ledger."],
        }
    calendar = normalize_corporate_events(corporate_events, as_of=broker_date)
    events = calendar["events"]
    splits = events.loc[
        events["event_type"].eq("STOCK_SPLIT")
        & events["event_date"].gt(ledger_date)
        & events["event_date"].le(broker_date)
    ].copy()
    rows = []
    holdings = details.loc[
        details["item_type"].eq("HOLDING")
        & details["status"].isin(["QUANTITY_MISMATCH", "MISSING_IN_LEDGER", "MISSING_IN_BROKER"])
    ]
    for holding in holdings.to_dict("records"):
        ticker = str(holding["ticker"]).strip().upper()
        candidates = splits.loc[splits["ticker"].eq(ticker)]
        valid = candidates.loc[
            candidates["status"].eq("CONFIRMED")
            & ~candidates["conflicting_duplicate"]
            & ~candidates["stale"]
            & ~candidates["future_retrieval_timestamp"]
        ]
        ratio = float(valid["split_ratio"].prod()) if not valid.empty else None
        ledger_shares = float(holding["ledger_balance"])
        broker_shares = float(holding["broker_balance"])
        expected_after_split = ledger_shares * ratio if ratio is not None else None
        if ratio is not None:
            difference = broker_shares - expected_after_split
            status = "SPLIT_QUANTITY_EXPLAINS_DIFFERENCE" if abs(difference) <= tolerance else "SPLIT_PRESENT — RESIDUAL DIFFERENCE"
        elif not candidates.empty:
            difference = None
            status = "SPLIT_EVENT NOT VERIFIED"
        else:
            difference = None
            status = "NO_CONFIRMED_SPLIT_IN_DATE_WINDOW"
        rows.append({
            "ticker": ticker,
            "ledger_shares_before_split": ledger_shares,
            "broker_shares": broker_shares,
            "confirmed_split_events": int(len(valid)),
            "combined_split_ratio": ratio,
            "theoretical_shares_after_split": expected_after_split,
            "residual_shares_difference": difference,
            "status": status,
            "source_evidence": " | ".join(valid["source"].astype(str).tolist()) if not valid.empty else "",
        })
    result = pd.DataFrame(rows)
    explained = int(result["status"].eq("SPLIT_QUANTITY_EXPLAINS_DIFFERENCE").sum()) if not result.empty else 0
    return {
        "status": "SPLIT EVIDENCE REVIEW AVAILABLE" if not result.empty else "NO SPLIT-RELATED POSITION EXCEPTIONS",
        "details": result,
        "explained_count": explained,
        "review_count": int(len(result) - explained),
        "read_only": True,
        "limitations": [
            "Hanya STOCK_SPLIT CONFIRMED, tidak stale, dan tidak conflicting yang dipakai.",
            "Rasio split hanya menjelaskan kuantitas teoretis; fractional shares, cash-in-lieu, lot rules, settlement, transfer, dan koreksi broker tetap perlu bukti terpisah.",
            "Tidak ada posisi yang otomatis diubah dan tidak ada event SPLIT yang otomatis dibuat.",
            "Bridge mensyaratkan account ID terverifikasi dan snapshot yang comparable.",
        ],
    }
