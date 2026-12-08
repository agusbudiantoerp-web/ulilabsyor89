"""Read-only broker evidence bridge for portfolio performance and tax-lot outputs.

Broker rows corroborate internal ledger rows; they are never added to P&L,
tax-lot quantities, dividends, fees, taxes, or cash a second time.
"""
from __future__ import annotations

import math

import pandas as pd


_REQUIRED_RECONCILIATION_COLUMNS = {
    "status", "internal_date", "event_type", "ticker", "internal_amount",
    "internal_quantity", "broker_date", "broker_amount", "broker_quantity",
}


def _frame(value, label: str) -> pd.DataFrame:
    if value is None:
        return pd.DataFrame()
    if isinstance(value, pd.DataFrame):
        return value.copy()
    raise ValueError(f"{label} harus berupa DataFrame.")


def _date_key(value):
    if value is None or pd.isna(value):
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    return None if pd.isna(parsed) else parsed.date().isoformat()


def _number_equal(left, right, tolerance: float = 1e-8) -> bool:
    try:
        a, b = float(left), float(right)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(a) and math.isfinite(b) and abs(a - b) <= tolerance


def build_broker_performance_evidence(
    tax_lot_result: dict,
    performance_result: dict,
    broker_reconciliation_details,
    broker_snapshot_review: dict | None = None,
) -> dict:
    """Link ledger-derived P&L to broker matching evidence without double counting.

    Realized SELL rows are linked only by exact internal date, ticker, quantity,
    and proceeds. If multiple candidate rows exist, the link is marked ambiguous.
    Open lots are not assigned to individual broker BUY rows because the current
    tax-lot engine does not retain originating event IDs.
    """
    if not isinstance(tax_lot_result, dict) or not isinstance(performance_result, dict):
        raise ValueError("Tax-lot result dan performance result harus berupa dictionary.")
    realized = tax_lot_result.get("realized_trades")
    if not isinstance(realized, pd.DataFrame):
        raise ValueError("Rincian realized trades harus berupa DataFrame.")
    details = _frame(broker_reconciliation_details, "Broker reconciliation details")
    if not details.empty:
        missing = _REQUIRED_RECONCILIATION_COLUMNS - set(details.columns)
        if missing:
            raise ValueError("Kolom rekonsiliasi broker tidak lengkap: " + ", ".join(sorted(missing)))
        details["status"] = details["status"].astype(str).str.upper().str.strip()
        details["event_type"] = details["event_type"].astype(str).str.upper().str.strip()
        details["ticker"] = details["ticker"].fillna("").astype(str).str.strip().str.upper()

    if details.empty:
        status = "BROKER EVIDENCE NOT AVAILABLE"
        event_coverage = pd.DataFrame(columns=[
            "event_type", "reconciliation_rows", "matched_rows", "exception_rows", "match_pct",
        ])
    else:
        grouped = []
        for event_type, group in details.groupby("event_type", dropna=False, sort=True):
            total = int(len(group))
            matched = int(group["status"].eq("MATCH").sum())
            grouped.append({
                "event_type": str(event_type),
                "reconciliation_rows": total,
                "matched_rows": matched,
                "exception_rows": total - matched,
                "match_pct": matched / total * 100.0 if total else None,
            })
        event_coverage = pd.DataFrame(grouped, columns=[
            "event_type", "reconciliation_rows", "matched_rows", "exception_rows", "match_pct",
        ])
        status = (
            "BROKER MATCHED — EVIDENCE ONLY"
            if len(details) > 0 and details["status"].eq("MATCH").all()
            else "REVIEW REQUIRED — BROKER EXCEPTIONS"
        )

    realized_rows = []
    for trade in realized.to_dict("records"):
        ticker = str(trade.get("ticker") or "").strip().upper()
        trade_date = _date_key(trade.get("date"))
        candidates = details.loc[
            details["event_type"].eq("SELL")
            & details["ticker"].eq(ticker)
            & details["internal_date"].map(_date_key).eq(trade_date)
        ] if not details.empty and trade_date else pd.DataFrame()
        if not candidates.empty:
            candidates = candidates.loc[
                candidates.apply(
                    lambda row: (
                        _number_equal(row.get("internal_quantity"), trade.get("quantity"))
                        and _number_equal(row.get("internal_amount"), trade.get("sale_proceeds"))
                    ),
                    axis=1,
                )
            ]
        if len(candidates) == 1:
            evidence = candidates.iloc[0]
            reconciliation_status = str(evidence["status"]).upper()
            if reconciliation_status == "MATCH":
                evidence_status = "BROKER MATCHED"
            elif reconciliation_status == "MISSING_IN_BROKER":
                evidence_status = "MISSING IN BROKER"
            else:
                evidence_status = "BROKER EXCEPTION"
            broker_date = _date_key(evidence.get("broker_date"))
            broker_proceeds = evidence.get("broker_amount")
        elif len(candidates) > 1:
            evidence_status, reconciliation_status, broker_date, broker_proceeds = "AMBIGUOUS BROKER LINK", None, None, None
        else:
            evidence_status, reconciliation_status, broker_date, broker_proceeds = "NO EXACT BROKER LINK", None, None, None
        realized_rows.append({
            "date": trade_date,
            "ticker": ticker,
            "quantity": trade.get("quantity"),
            "ledger_sale_proceeds": trade.get("sale_proceeds"),
            "ledger_cost_basis": trade.get("cost_basis"),
            "ledger_realized_pnl": trade.get("realized_pnl"),
            "broker_evidence_status": evidence_status,
            "broker_reconciliation_status": reconciliation_status,
            "broker_date": broker_date,
            "broker_sale_proceeds_evidence": broker_proceeds,
            "cost_basis_method": trade.get("method"),
        })
    realized_evidence = pd.DataFrame(realized_rows, columns=[
        "date", "ticker", "quantity", "ledger_sale_proceeds", "ledger_cost_basis",
        "ledger_realized_pnl", "broker_evidence_status", "broker_reconciliation_status",
        "broker_date", "broker_sale_proceeds_evidence", "cost_basis_method",
    ])

    snapshot = broker_snapshot_review if isinstance(broker_snapshot_review, dict) else {}
    snapshot_comparable = bool(snapshot.get("comparable", False))
    try:
        snapshot_exceptions = int(snapshot.get("exception_count", 0))
    except (TypeError, ValueError, OverflowError):
        snapshot_exceptions = -1
    if snapshot_comparable and snapshot_exceptions == 0:
        snapshot_status = "SNAPSHOT MATCHED — BALANCE EVIDENCE"
    elif snapshot:
        snapshot_status = str(snapshot.get("status", "SNAPSHOT REVIEW REQUIRED"))
    else:
        snapshot_status = "SNAPSHOT NOT AVAILABLE"

    realized_linked = int(realized_evidence["broker_evidence_status"].eq("BROKER MATCHED").sum()) if not realized_evidence.empty else 0
    realized_total = int(len(realized_evidence))
    return {
        "status": status,
        "event_coverage": event_coverage,
        "realized_trade_evidence": realized_evidence,
        "ledger_performance": {
            key: performance_result.get(key)
            for key in (
                "as_of_date", "market_value", "open_cost_basis", "unrealized_pnl",
                "realized_pnl", "realized_sale_proceeds", "dividend_income",
                "fees", "taxes", "total_profit_including_dividends",
                "total_return_on_recorded_cost_basis_pct",
            )
        },
        "realized_trade_count": realized_total,
        "realized_trades_with_broker_match": realized_linked,
        "realized_trade_broker_coverage_pct": (
            realized_linked / realized_total * 100.0 if realized_total else None
        ),
        "broker_snapshot_status": snapshot_status,
        "broker_snapshot_comparable": snapshot_comparable,
        "read_only": True,
        "double_counting_prevented": True,
        "limitations": [
            "Seluruh P&L, tax lots, dividen, fee, pajak, dan kas tetap dihitung dari internal ledger satu kali; broker statement hanya menjadi bukti pembanding.",
            "Realized SELL hanya ditautkan jika tanggal internal, ticker, quantity, dan proceeds cocok persis; link ambigu tidak dipaksakan.",
            "Open tax lots belum dapat ditautkan ke setiap BUY karena engine tax lot belum menyimpan originating event ID.",
            "Snapshot saldo adalah pemeriksaan terpisah; cocoknya saldo tidak membuktikan setiap transaksi, settlement, atau pajak.",
            "Tidak menghitung kewajiban pajak legal, FX, atau gross/net adjustment yang tidak tersedia pada bukti sumber.",
        ],
    }
