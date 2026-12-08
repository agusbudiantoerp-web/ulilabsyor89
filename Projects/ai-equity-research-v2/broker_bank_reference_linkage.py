"""Read-only linkage of bank statement references to broker evidence."""
from __future__ import annotations

import pandas as pd


def _value(value):
    if value is None or pd.isna(value):
        return ""
    value = str(value).strip()
    return "" if value.lower() in {"", "nan", "none", "null"} else value


def link_bank_references_to_broker(bank_rows, broker_details):
    """Link exact bank references to broker order/settlement references.

    A link is documentary cross-reference only. It is not proof of settlement,
    broker confirmation, or a match of gross/net cash amounts.
    """
    bank = bank_rows.copy() if isinstance(bank_rows, pd.DataFrame) else pd.DataFrame(bank_rows)
    broker = broker_details.copy() if isinstance(broker_details, pd.DataFrame) else pd.DataFrame(broker_details)
    if bank.empty:
        return {"details": pd.DataFrame(), "linked_count": 0, "ambiguous_count": 0,
                "unlinked_count": 0, "status": "NO_BANK_ROWS"}
    broker_reference_columns = ("broker_settlement_reference", "broker_broker_order_id")
    for column in broker_reference_columns:
        if column not in broker.columns:
            broker[column] = ""
    broker_index = {}
    for index, row in broker.iterrows():
        tokens = {_value(row.get(column)).casefold() for column in broker_reference_columns}
        tokens.discard("")
        for token in tokens:
            broker_index.setdefault(token, set()).add(index)

    output = []
    for bank_index, row in bank.iterrows():
        reference = _value(row.get("reference"))
        candidate_ids = broker_index.get(reference.casefold(), set()) if reference else set()
        status = "BANK_REFERENCE_MISSING" if not reference else "NO_SHARED_REFERENCE"
        selected = None
        if len(candidate_ids) > 1:
            status = "AMBIGUOUS_REFERENCE"
        elif len(candidate_ids) == 1:
            selected = broker.loc[next(iter(candidate_ids))]
            bank_account = _value(row.get("account_id"))
            broker_account = _value(selected.get("broker_account_id"))
            bank_currency = _value(row.get("currency")).upper()
            broker_currency = _value(selected.get("broker_currency")).upper()
            if bool(bank_account) != bool(broker_account) or bool(bank_currency) != bool(broker_currency):
                status = "IDENTITY_UNVERIFIED"
            elif bank_account and bank_account.casefold() != broker_account.casefold():
                status = "IDENTITY_MISMATCH"
            elif bank_currency and bank_currency != broker_currency:
                status = "IDENTITY_MISMATCH"
            else:
                status = "REFERENCE_LINKED — NOT BROKER CONFIRMED"
        output.append({
            "bank_row_index": bank_index,
            "bank_date": _value(row.get("date")),
            "bank_description": _value(row.get("description")),
            "bank_net_amount": row.get("net_amount"),
            "bank_reference": reference,
            "bank_account_id": _value(row.get("account_id")),
            "bank_currency": _value(row.get("currency")),
            "broker_event_type": _value(selected.get("event_type")) if selected is not None else "",
            "broker_ticker": _value(selected.get("ticker")) if selected is not None else "",
            "broker_order_id": _value(selected.get("broker_broker_order_id")) if selected is not None else "",
            "broker_settlement_reference": _value(selected.get("broker_settlement_reference")) if selected is not None else "",
            "broker_account_id": _value(selected.get("broker_account_id")) if selected is not None else "",
            "broker_currency": _value(selected.get("broker_currency")) if selected is not None else "",
            "status": status,
        })
    details = pd.DataFrame(output)
    counts = details["status"].value_counts().to_dict()
    return {
        "details": details,
        "linked_count": int(counts.get("REFERENCE_LINKED — NOT BROKER CONFIRMED", 0)),
        "ambiguous_count": int(counts.get("AMBIGUOUS_REFERENCE", 0)),
        "unlinked_count": int(sum(value for key, value in counts.items()
                                  if key not in {"REFERENCE_LINKED — NOT BROKER CONFIRMED", "AMBIGUOUS_REFERENCE"})),
        "status_counts": counts,
        "status": "REVIEW REQUIRED — DOCUMENTARY LINKS ONLY",
        "limitations": [
            "Pencocokan menggunakan reference yang sama persis, bukan kemiripan nominal/tanggal.",
            "Reference yang sama hanya menghubungkan dokumen; tidak membuktikan settlement atau konfirmasi broker.",
            "Account ID dan currency harus tersedia di kedua sisi agar identitas dapat diverifikasi.",
            "Tidak ada auto-posting, koreksi saldo, FX, atau perubahan ledger.",
        ],
    }
