"""Read-only orchestration of portfolio reconciliation evidence across modules.

This module consolidates exception visibility only. It never adds monetary values,
converts currencies, mutates ledgers, or treats documentary links as settlement proof.
"""
from __future__ import annotations

import pandas as pd


_DETAIL_KEYS = (
    "details", "matches", "batches", "dividend_reconciliation",
    "rights_entitlements", "records", "pending_settlements",
    "unmatched_bank_rows", "running_balance_checks",
)
_MATCHED_STATUSES = {
    "MATCH", "MATCHED", "MATCHED_REFERENCE_AMOUNT_DATE",
    "REFERENCE_LINKED — NOT BROKER CONFIRMED",
    "SPLIT_QUANTITY_EXPLAINS_DIFFERENCE",
    "CASH RECEIPT RECORDED — AMOUNT NOT RECONCILED",
    "PAYMENT NOT YET DUE", "COMPARABLE",
}
_BLOCKER_TOKENS = (
    "NOT_COMPARABLE", "IDENTITY_UNVERIFIED", "IDENTITY_MISMATCH",
    "ACCOUNT_ID_UNVERIFIED", "CURRENCY_UNVERIFIED",
    "ACCOUNT_MISMATCH", "CURRENCY_MISMATCH", "BLOCKED",
)
_CRITICAL_TOKENS = ("AMBIGUOUS", "DUPLICATE")
_WARNING_TOKENS = (
    "MISMATCH", "MISSING", "UNMATCHED", "NOT_FOUND", "NOT FOUND",
    "NOT_RECORDED", "NOT RECORDED",
    "NOT VERIFIED", "NOT_VERIFIED", "RESIDUAL", "EXCEPTION",
)


def _priority(status: str) -> str:
    normalized = str(status or "").strip().upper()
    if normalized in _MATCHED_STATUSES:
        return "MATCHED"
    if any(token in normalized for token in _BLOCKER_TOKENS):
        return "BLOCKER"
    if any(token in normalized for token in _CRITICAL_TOKENS):
        return "CRITICAL"
    if any(token in normalized for token in _WARNING_TOKENS):
        return "WARNING"
    return "REVIEW"


def _frames(payload):
    if payload is None:
        return []
    if isinstance(payload, pd.DataFrame):
        return [("details", payload)]
    if not isinstance(payload, dict):
        return []
    found = []
    for key in _DETAIL_KEYS:
        value = payload.get(key)
        if isinstance(value, pd.DataFrame) and not value.empty:
            if key == "unmatched_bank_rows" and str(payload.get("status", "")) != "COMPARABLE":
                continue
            frame = value.copy()
            if key == "unmatched_bank_rows" and not {
                "status", "lifecycle_status", "settlement_status", "reconciliation_status"
            }.intersection(frame.columns):
                frame["status"] = "UNMATCHED_BANK_MOVEMENT"
            found.append((key, frame))
    gate_status = str(payload.get("status", "")).strip().upper()
    if gate_status in {
        "ACCOUNT_ID_UNVERIFIED", "ACCOUNT_MISMATCH",
        "CURRENCY_UNVERIFIED", "CURRENCY_MISMATCH", "NOT_COMPARABLE",
    } and not any(
        gate_status in set(frame.get("status", pd.Series(dtype=str)).astype(str).str.upper())
        for _, frame in found
    ):
        found.append(("source_identity_gate", pd.DataFrame([{"status": gate_status}])))
    closing_status = str(payload.get("closing_status", "")).strip().upper()
    if closing_status == "CLOSING_BALANCE_MISMATCH":
        found.append(("closing_balance_check", pd.DataFrame([{"status": closing_status}])))
    return found


def build_portfolio_reconciliation_intelligence(
    *,
    broker_statement=None,
    bank_cash=None,
    broker_bank_linkage=None,
    settlement_batches=None,
    settlement_cash=None,
    transaction_audit=None,
    corporate_actions=None,
    snapshot=None,
    split_position_bridge=None,
) -> dict:
    """Build a consolidated exception register without combining amounts.

    Each source remains a separate evidence stream. Currency, account and date
    attributes are retained as labels; no cross-source monetary arithmetic occurs.
    """
    inputs = {
        "BROKER_STATEMENT": broker_statement,
        "BANK_CASH": bank_cash,
        "BROKER_BANK_REFERENCE": broker_bank_linkage,
        "SETTLEMENT_BATCH": settlement_batches,
        "SETTLEMENT_CASH": settlement_cash,
        "TRANSACTION_AUDIT": transaction_audit,
        "CORPORATE_ACTION": corporate_actions,
        "BROKER_SNAPSHOT": snapshot,
        "SPLIT_POSITION_BRIDGE": split_position_bridge,
    }
    source_rows = []
    source_summaries = []
    limitations = [
        "Dashboard menggabungkan status dan baris bukti; tidak menjumlahkan nominal antar-sumber.",
        "IDR, USD, rekening, tanggal cut-off, dan basis gross/net tidak dikonversi atau disamakan.",
        "Satu transaksi dapat muncul pada beberapa lapisan bukti; jumlah baris bukan jumlah transaksi unik.",
        "Reference linkage bukan konfirmasi broker/bank atau bukti settlement final.",
        "Tidak ada auto-posting, perubahan saldo/posisi, penghapusan duplikat, atau koreksi ledger.",
    ]
    for source, payload in inputs.items():
        frames = _frames(payload)
        rows_for_source = 0
        counts = {}
        for frame_name, frame in frames:
            status_column = next((
                column for column in (
                    "status", "lifecycle_status", "settlement_status",
                    "reconciliation_status",
                ) if column in frame.columns
            ), None)
            if status_column is None:
                continue
            for record in frame.to_dict("records"):
                status = str(record.get(status_column) or "STATUS_NOT_PROVIDED")
                priority = _priority(status)
                counts[status] = counts.get(status, 0) + 1
                rows_for_source += 1
                item = {
                    "source": source,
                    "evidence_layer": frame_name,
                    "status": status,
                    "priority": priority,
                }
                for column in (
                    "ticker", "item_type", "event_type", "reference",
                    "settlement_reference", "bank_reference", "account_id",
                    "bank_account_id", "broker_account_id", "currency",
                    "bank_currency", "broker_currency", "settlement_date",
                    "date", "bank_date", "pay_date", "ledger_as_of_date",
                    "broker_as_of_date", "amount_basis", "source_evidence",
                    "event_id", "fingerprint",
                ):
                    if column in record and pd.notna(record[column]):
                        item[column] = record[column]
                source_rows.append(item)
        source_status = (
            "AVAILABLE" if rows_for_source else
            ("AVAILABLE — NO DETAIL ROWS" if payload is not None else "NOT PROVIDED")
        )
        source_summaries.append({
            "source": source,
            "status": source_status,
            "detail_row_count": int(rows_for_source),
            "status_counts": counts,
        })
        if isinstance(payload, dict):
            for note in payload.get("limitations", []) or []:
                if str(note).strip() and str(note) not in limitations:
                    limitations.append(str(note))
            for note in payload.get("warnings", []) or []:
                if str(note).strip() and str(note) not in limitations:
                    limitations.append(str(note))

    register = pd.DataFrame(source_rows)
    if register.empty:
        register = pd.DataFrame(columns=[
            "source", "evidence_layer", "status", "priority", "ticker",
            "item_type", "account_id", "currency", "settlement_date",
        ])
    else:
        order = {"BLOCKER": 0, "CRITICAL": 1, "WARNING": 2, "REVIEW": 3, "MATCHED": 4}
        register["_priority_order"] = register["priority"].map(order).fillna(3)
        register = register.sort_values(
            ["_priority_order", "source", "evidence_layer", "status"],
            kind="stable",
        ).drop(columns=["_priority_order"]).reset_index(drop=True)

    priority_counts = {
        priority: int(register["priority"].eq(priority).sum())
        for priority in ("BLOCKER", "CRITICAL", "WARNING", "REVIEW", "MATCHED")
    }
    available_sources = sum(item["status"] != "NOT PROVIDED" for item in source_summaries)
    exception_count = int(len(register) - priority_counts["MATCHED"])
    if not available_sources:
        status = "NO RECONCILIATION EVIDENCE PROVIDED"
    elif priority_counts["BLOCKER"]:
        status = "BLOCKED — IDENTITY OR COMPARABILITY REVIEW"
    elif exception_count:
        status = "REVIEW REQUIRED — CONSOLIDATED EXCEPTIONS"
    else:
        status = "EVIDENCE AVAILABLE — NO OPEN EXCEPTIONS IN PROVIDED ROWS"
    return {
        "status": status,
        "source_summary": pd.DataFrame(source_summaries),
        "exception_register": register,
        "source_count": int(available_sources),
        "evidence_row_count": int(len(register)),
        "exception_count": exception_count,
        "priority_counts": priority_counts,
        "read_only": True,
        "cross_currency_arithmetic": False,
        "automatic_ledger_mutation": False,
        "limitations": limitations,
    }
