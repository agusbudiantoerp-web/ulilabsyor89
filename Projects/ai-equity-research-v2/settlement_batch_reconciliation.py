"""Conservative bank-to-broker settlement batch reconciliation."""
from __future__ import annotations

import math
import pandas as pd

from portfolio_cashflow import normalize_events

CASH_SIGNS = {
    "BUY": -1.0, "SELL": 1.0, "FEE": -1.0, "TAX": -1.0,
    "DIVIDEND": 1.0, "DEPOSIT": 1.0, "WITHDRAWAL": -1.0,
}


def reconcile_settlement_batches(bank_rows, broker_events, *, amount_tolerance=0.01,
                                 date_tolerance_days=1):
    """Aggregate broker cash events by explicit settlement identity and match exact bank refs.

    BUY/SELL rows must explicitly declare amount_basis=GROSS or NET. When fees/taxes
    are separately recorded, GROSS adds them once; NET excludes them from the
    aggregate to avoid double counting. Unknown/mixed bases are never guessed.
    """
    try:
        tolerance = float(amount_tolerance)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("amount_tolerance harus finite dan tidak negatif.") from exc
    if isinstance(amount_tolerance, bool) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("amount_tolerance harus finite dan tidak negatif.")
    if isinstance(date_tolerance_days, bool) or not isinstance(date_tolerance_days, int) or not 0 <= date_tolerance_days <= 30:
        raise ValueError("date_tolerance_days harus integer 0–30.")

    bank = bank_rows.copy() if isinstance(bank_rows, pd.DataFrame) else pd.DataFrame(bank_rows)
    broker_raw = broker_events.copy() if isinstance(broker_events, pd.DataFrame) else pd.DataFrame(broker_events)
    if bank.empty or broker_raw.empty:
        return {"status": "INSUFFICIENT_DATA", "batches": pd.DataFrame(),
                "matched_count": 0, "ambiguous_count": 0, "unmatched_batch_count": 0,
                "unmatched_bank_count": int(len(bank)), "read_only": True,
                "limitations": ["Diperlukan statement bank dan broker statement yang sama-sama berisi baris."]}
    required_bank = {"date", "net_amount", "reference", "account_id", "currency"}
    required_broker = {"date", "event_type", "amount", "settlement_reference",
                       "account_id", "currency", "settlement_date", "amount_basis"}
    if not required_bank.issubset(bank.columns):
        raise ValueError("Bank rows harus memiliki date, net_amount, reference, account_id, currency.")
    if not required_broker.issubset(broker_raw.columns):
        raise ValueError("Broker rows harus memiliki date, event_type, amount, settlement_reference, account_id, currency, settlement_date, amount_basis.")

    bank["date"] = pd.to_datetime(bank["date"], errors="coerce")
    bank["net_amount"] = pd.to_numeric(bank["net_amount"], errors="coerce")
    if bank["date"].isna().any() or bank["net_amount"].isna().any() or not bank["net_amount"].map(lambda x: math.isfinite(float(x))).all():
        raise ValueError("Tanggal atau nominal bank tidak valid.")
    bank = bank.reset_index(drop=True)
    broker = normalize_events(broker_raw)
    for col in ("settlement_reference", "account_id", "currency", "settlement_date", "amount_basis"):
        broker[col] = broker[col].fillna("").astype(str).str.strip()
    broker["currency"] = broker["currency"].str.upper()
    broker["amount_basis"] = broker["amount_basis"].str.upper()
    def _iso_calendar_date(value):
        if value is None or pd.isna(value) or not str(value).strip():
            return ""
        parsed = pd.to_datetime(value, errors="coerce")
        return "" if pd.isna(parsed) else parsed.strftime("%Y-%m-%d")

    broker["settlement_date"] = broker["settlement_date"].map(_iso_calendar_date)
    broker["settlement_date_parsed"] = pd.to_datetime(
        broker["settlement_date"], format="%Y-%m-%d", errors="coerce"
    )
    batches = []
    identity_fields = ["settlement_reference", "account_id", "currency", "settlement_date"]
    for key, group in broker.groupby(identity_fields, dropna=False, sort=True):
        reference, account, currency, settlement_date = [str(value).strip() for value in key]
        complete = all((reference, account, currency, settlement_date)) and not pd.isna(group["settlement_date_parsed"]).any()
        event_types = group["event_type"].tolist()
        trade_rows = group[group["event_type"].isin(["BUY", "SELL"])]
        fee_tax_rows = group[group["event_type"].isin(["FEE", "TAX"])]
        bases = set(trade_rows["amount_basis"].tolist()) - {""}
        basis = next(iter(bases)) if len(bases) == 1 else ("MIXED" if len(bases) > 1 else "UNKNOWN")
        if not complete:
            status = "BATCH_IDENTITY_INCOMPLETE"
            expected = None
        elif not set(event_types).issubset(CASH_SIGNS):
            status = "NON_CASH_EVENT_IN_BATCH"
            expected = None
        elif not trade_rows.empty and (basis not in {"GROSS", "NET"}):
            status = "AMOUNT_BASIS_UNVERIFIED"
            expected = None
        else:
            expected = 0.0
            for _, event in group.iterrows():
                kind = event["event_type"]
                if kind in {"FEE", "TAX"} and not trade_rows.empty and basis == "NET":
                    continue
                expected += float(event["amount"]) * CASH_SIGNS[kind]
            status = "READY_TO_MATCH"

        candidates = []
        if expected is not None:
            for bank_index, row in bank.iterrows():
                if str(row["reference"]).strip().casefold() != reference.casefold():
                    continue
                if str(row["account_id"]).strip().casefold() != account.casefold():
                    continue
                if str(row["currency"]).strip().upper() != currency:
                    continue
                bank_date = row["date"]
                gap = abs((bank_date - pd.Timestamp(settlement_date)).days)
                if gap <= date_tolerance_days:
                    candidates.append((bank_index, gap, abs(float(row["net_amount"]) - expected)))
        if status == "READY_TO_MATCH":
            if len(candidates) > 1:
                status = "AMBIGUOUS_BANK_REFERENCE"
                bank_index = None
                gap = amount_gap = None
            elif len(candidates) == 0:
                status = "NO_EXACT_BANK_REFERENCE_MATCH"
                bank_index = None
                gap = amount_gap = None
            else:
                bank_index, gap, amount_gap = candidates[0]
                if amount_gap > tolerance:
                    status = "SETTLEMENT_AMOUNT_MISMATCH"
                else:
                    status = "MATCHED_REFERENCE_AMOUNT_DATE"
        else:
            bank_index = None
            gap = amount_gap = None
        batches.append({
            "settlement_reference": reference, "account_id": account, "currency": currency,
            "settlement_date": settlement_date, "event_count": int(len(group)),
            "event_types": ", ".join(sorted(set(event_types))),
            "trade_count": int(len(trade_rows)), "fee_tax_count": int(len(fee_tax_rows)),
            "amount_basis": basis, "expected_net_cash": expected,
            "bank_row_index": bank_index,
            "bank_reference": str(bank.loc[bank_index, "reference"]) if bank_index is not None else "",
            "bank_net_amount": float(bank.loc[bank_index, "net_amount"]) if bank_index is not None else None,
            "date_gap_days": gap, "amount_difference": amount_gap, "status": status,
        })
    result = pd.DataFrame(batches)
    # A single bank movement must never be consumed by multiple settlement batches.
    if not result.empty:
        provisional = result.loc[
            result["status"].eq("MATCHED_REFERENCE_AMOUNT_DATE")
            & result["bank_row_index"].notna()
        ]
        shared_bank_rows = set(
            provisional.loc[
                provisional.duplicated("bank_row_index", keep=False), "bank_row_index"
            ].astype(int)
        )
        if shared_bank_rows:
            ambiguous_mask = (
                result["status"].eq("MATCHED_REFERENCE_AMOUNT_DATE")
                & result["bank_row_index"].isin(shared_bank_rows)
            )
            result.loc[ambiguous_mask, "status"] = "AMBIGUOUS_BATCH"
            result.loc[ambiguous_mask, ["bank_row_index", "bank_reference", "bank_net_amount", "date_gap_days", "amount_difference"]] = [None, "", None, None, None]
    matched_bank_indices = set(result.loc[result["status"].eq("MATCHED_REFERENCE_AMOUNT_DATE"), "bank_row_index"].dropna().astype(int))
    unmatched_bank = bank.loc[~bank.index.isin(matched_bank_indices)].copy()
    return {
        "status": "REVIEW REQUIRED — SETTLEMENT BATCH RECONCILIATION",
        "batches": result,
        "matched_count": int(result["status"].eq("MATCHED_REFERENCE_AMOUNT_DATE").sum()),
        "ambiguous_count": int(result["status"].isin(["AMBIGUOUS_BANK_REFERENCE", "AMBIGUOUS_BATCH"]).sum()),
        "unmatched_batch_count": int((~result["status"].eq("MATCHED_REFERENCE_AMOUNT_DATE")).sum()),
        "unmatched_bank_count": int(len(unmatched_bank)),
        "unmatched_bank_rows": unmatched_bank,
        "read_only": True,
        "limitations": [
            "Batch dibentuk hanya dari settlement reference, account ID, currency, dan settlement date yang eksplisit.",
            "BUY/SELL memerlukan amount_basis GROSS atau NET; sistem tidak menebak basis nominal.",
            "Untuk GROSS, fee/tax eksplisit ditambahkan satu kali; untuk NET, fee/tax terpisah tidak ditambahkan lagi.",
            "Pencocokan memerlukan reference, rekening, mata uang, nominal, dan tanggal yang sesuai.",
            "Hasil bukan konfirmasi settlement dari broker/bank dan tidak mengubah portfolio ledger.",
        ],
    }
