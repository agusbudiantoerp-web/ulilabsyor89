"""Read-only bank/custodian cash statement validation and ledger matching."""
from __future__ import annotations

import io
import math
import re
import pandas as pd

from portfolio_cashflow import normalize_events

ALIASES = {
    "date": {"date", "transaction date", "posting date", "tanggal", "tanggal transaksi"},
    "description": {"description", "narrative", "details", "keterangan", "deskripsi"},
    "debit": {"debit", "withdrawal", "outflow", "keluar", "debet"},
    "credit": {"credit", "deposit", "inflow", "masuk", "kredit"},
    "balance": {"balance", "running balance", "saldo", "saldo akhir"},
    "reference": {"reference", "transaction id", "reference number", "no referensi", "id transaksi"},
    "account_id": {"account id", "account number", "rekening", "nomor rekening"},
    "currency": {"currency", "ccy", "mata uang", "valuta"},
}

def _num(value, locale):
    if pd.isna(value) or str(value).strip() == "":
        return 0.0
    raw = str(value).strip().replace(" ", "")
    raw = re.sub(r"[^0-9,.-]", "", raw)
    if raw in {"", "-", ".", ","}:
        raise ValueError("Nominal mutasi tidak valid.")
    if locale == "id":
        raw = raw.replace(".", "").replace(",", ".")
    elif locale == "en":
        raw = raw.replace(",", "")
    elif locale == "auto":
        if "," in raw and "." in raw:
            dec = "," if raw.rfind(",") > raw.rfind(".") else "."
            raw = raw.replace("." if dec == "," else ",", "").replace(dec, ".")
        elif "," in raw:
            tail = raw.rsplit(",", 1)[1]
            raw = raw.replace(",", "") if len(tail) == 3 else raw.replace(",", ".")
        elif "." in raw and len(raw.rsplit(".", 1)[1]) == 3:
            raw = raw.replace(".", "")
    else:
        raise ValueError("locale harus auto, id, atau en.")
    result = float(raw)
    if not math.isfinite(result) or result < 0:
        raise ValueError("Nominal mutasi harus finite dan tidak negatif.")
    return result

def normalize_bank_statement(source, *, locale="auto"):
    if locale not in {"auto", "id", "en"}:
        raise ValueError("locale harus auto, id, atau en.")
    if isinstance(source, pd.DataFrame):
        frame = source.copy()
    else:
        payload = source.getvalue() if hasattr(source, "getvalue") else source
        if isinstance(payload, str):
            payload = payload.encode("utf-8-sig")
        if not isinstance(payload, (bytes, bytearray)):
            raise ValueError("Sumber harus CSV, bytes, file upload, atau DataFrame.")
        sample = bytes(payload[:8192]).decode("utf-8-sig", errors="replace")
        header = next((line for line in sample.splitlines() if line.strip()), "")
        delimiter = max((",", ";", "\\t", "|"), key=header.count)
        if header.count(delimiter) == 0:
            delimiter = ","
        frame = pd.read_csv(io.BytesIO(payload), sep=delimiter, dtype=object, encoding="utf-8-sig")
    if frame.empty:
        raise ValueError("Statement bank kosong.")
    headers = {re.sub(r"[^a-z0-9]+", " ", str(c).lower()).strip(): c for c in frame.columns}
    mapping = {}
    for key, aliases in ALIASES.items():
        found = [original for normalized, original in headers.items()
                 if normalized in {re.sub(r"[^a-z0-9]+", " ", a).strip() for a in aliases}]
        if len(found) > 1:
            raise ValueError(f"Kolom {key} ambigu: {found}.")
        if found:
            mapping[key] = found[0]
    missing = [k for k in ("date", "debit", "credit") if k not in mapping]
    if missing:
        raise ValueError("Kolom wajib tidak terdeteksi: " + ", ".join(missing))
    rows = []
    for i, row in frame.iterrows():
        raw_date = str(row[mapping["date"]]).strip()
        parsed = (pd.to_datetime(raw_date, format="%Y-%m-%d", errors="coerce")
                  if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date)
                  else pd.to_datetime(raw_date, errors="coerce", dayfirst=True))
        if pd.isna(parsed):
            raise ValueError(f"Tanggal baris {i+2} tidak valid.")
        debit = _num(row[mapping["debit"]], locale)
        credit = _num(row[mapping["credit"]], locale)
        if debit > 0 and credit > 0:
            raise ValueError(f"Baris {i+2}: debit dan credit tidak boleh sama-sama terisi.")
        item = {"date": parsed.date().isoformat(), "debit": debit, "credit": credit,
                "net_amount": credit-debit}
        for key in ("description", "reference", "account_id", "currency"):
            if key in mapping and pd.notna(row[mapping[key]]):
                value = str(row[mapping[key]]).strip()
                if value and value.lower() not in {"nan", "none"}:
                    item[key] = value.upper() if key == "currency" else value
        if "balance" in mapping and pd.notna(row[mapping["balance"]]) and str(row[mapping["balance"]]).strip():
            item["reported_balance"] = _num(row[mapping["balance"]], locale)
        rows.append(item)
    result = pd.DataFrame(rows)
    if result.get("reference", pd.Series(dtype=str)).duplicated().any():
        refs = result.get("reference", pd.Series(dtype=str))
        refs = refs[refs.duplicated(keep=False) & refs.notna()]
        if refs.astype(str).str.strip().ne("").any():
            raise ValueError("Reference mutasi duplikat; periksa statement sebelum rekonsiliasi.")
    currencies = set(result.get("currency", pd.Series(dtype=str)).dropna().astype(str).str.upper())
    accounts = set(result.get("account_id", pd.Series(dtype=str)).dropna().astype(str))
    if len(currencies) > 1 or len(accounts) > 1:
        raise ValueError("Satu file statement harus berasal dari satu rekening dan satu mata uang.")
    return {"rows": result, "row_count": len(result),
            "account_id": next(iter(accounts), None), "currency": next(iter(currencies), None),
            "warnings": ["Statement hanya dinormalisasi; tidak ada transaksi ledger yang dibuat atau diubah.",
                         "Pastikan periode statement lengkap dan saldo awal berasal dari dokumen bank/kustodian.",
                         "Reference transaksi tidak otomatis dianggap sebagai bukti settlement broker."]}

def reconcile_bank_cash_statement(events, bank_rows, *, opening_balance, reported_closing_balance=None,
                                  cash_tolerance=0.01, date_tolerance_days=1,
                                  ledger_account_id=None, bank_account_id=None,
                                  ledger_currency=None, bank_currency=None):
    """Check statement arithmetic and match signed cash flows; no writes or FX."""
    def finite_nonnegative(value, name):
        if isinstance(value, bool):
            raise ValueError(f"{name} harus finite dan tidak negatif.")
        try: value=float(value)
        except (TypeError, ValueError, OverflowError) as exc: raise ValueError(f"{name} tidak valid.") from exc
        if not math.isfinite(value) or value < 0: raise ValueError(f"{name} harus finite dan tidak negatif.")
        return value
    opening=finite_nonnegative(opening_balance,"Opening balance")
    tolerance=finite_nonnegative(cash_tolerance,"Cash tolerance")
    if isinstance(date_tolerance_days,bool) or not isinstance(date_tolerance_days,int) or not 0<=date_tolerance_days<=30:
        raise ValueError("date_tolerance_days harus integer 0–30.")
    rows=bank_rows.copy() if isinstance(bank_rows,pd.DataFrame) else pd.DataFrame(bank_rows)
    required={"date","debit","credit","net_amount"}
    if not required.issubset(rows.columns) or rows.empty:
        raise ValueError("Mutasi bank kosong atau kolom wajib tidak lengkap.")
    rows["date"]=pd.to_datetime(rows["date"],errors="coerce")
    if rows["date"].isna().any(): raise ValueError("Tanggal mutasi bank tidak valid.")
    for col in ("debit","credit","net_amount"):
        rows[col]=pd.to_numeric(rows[col],errors="coerce")
        if rows[col].isna().any() or not rows[col].map(lambda x: math.isfinite(float(x)) and x>=0 if col!="net_amount" else math.isfinite(float(x))).all():
            raise ValueError(f"Kolom {col} berisi nominal tidak valid.")
    if ((rows["debit"]>0)&(rows["credit"]>0)).any(): raise ValueError("Debit dan credit tidak boleh sama-sama positif.")
    rows=rows.sort_values("date",kind="stable").reset_index(drop=True)
    if not (rows["net_amount"].round(8)==(rows["credit"]-rows["debit"]).round(8)).all():
        raise ValueError("Net amount tidak konsisten dengan credit dikurangi debit.")
    calculated=opening+float(rows["net_amount"].sum())
    balance_checks=[]
    running=opening
    for _,row in rows.iterrows():
        running+=float(row["net_amount"])
        if "reported_balance" in rows and pd.notna(row.get("reported_balance")):
            reported=float(row["reported_balance"])
            balance_checks.append({"date":row["date"].date().isoformat(),"calculated_balance":running,
                                   "reported_balance":reported,"difference":reported-running,
                                   "status":"MATCH" if abs(reported-running)<=tolerance else "RUNNING_BALANCE_MISMATCH"})
    closing=finite_nonnegative(reported_closing_balance,"Reported closing balance") if reported_closing_balance is not None else None
    closing_diff=closing-calculated if closing is not None else None
    account_left=str(ledger_account_id or "").strip()
    account_right=str(bank_account_id or "").strip()
    account_verified=bool(account_left and account_right and account_left.casefold()==account_right.casefold())
    account_ok=account_verified
    ccy_left=str(ledger_currency or "").strip().upper()
    ccy_right=str(bank_currency or "").strip().upper()
    currency_verified=bool(ccy_left and ccy_right and ccy_left==ccy_right)
    currency_ok=currency_verified
    if isinstance(events,pd.DataFrame):
        ledger_source=events
    else:
        ledger_source=list(events) if events is not None else []
    if isinstance(ledger_source,pd.DataFrame) and ledger_source.empty:
        ledger=normalize_events(pd.DataFrame(columns=["date","event_type","amount","ticker","quantity","price"]))
    elif not isinstance(ledger_source,pd.DataFrame) and len(ledger_source)==0:
        ledger=normalize_events(pd.DataFrame(columns=["date","event_type","amount","ticker","quantity","price"]))
    else:
        ledger=normalize_events(ledger_source)
    signed={"DEPOSIT":1,"WITHDRAWAL":-1,"DIVIDEND":1,"BUY":-1,"SELL":1,"FEE":-1,"TAX":-1}
    expected=[]
    for _,event in ledger.iterrows():
        if event["event_type"] in signed:
            expected.append({"date":pd.Timestamp(event["date"]),"signed_amount":float(event["amount"])*signed[event["event_type"]],
                             "event_type":event["event_type"],"ticker":event.get("ticker","")})
    bank=rows.copy()
    bank["matched"]=False
    matches=[]
    ambiguous_ledger=set()
    ambiguous_bank=set()
    if account_ok and currency_ok:
        candidate_map={}
        reverse_map={}
        for event_index,item in enumerate(expected):
            choices=[]
            for bank_index,row in bank.iterrows():
                gap=abs((row["date"]-item["date"]).days)
                amount_gap=abs(float(row["net_amount"])-item["signed_amount"])
                if gap<=date_tolerance_days and amount_gap<=tolerance:
                    choices.append((bank_index,gap,amount_gap))
                    reverse_map.setdefault(bank_index,[]).append(event_index)
            candidate_map[event_index]=choices
        # Ambiguous candidates are never selected automatically.
        for event_index,choices in candidate_map.items():
            if len(choices)>1:
                ambiguous_ledger.add(event_index)
                ambiguous_bank.update(choice[0] for choice in choices)
        for bank_index,event_indices in reverse_map.items():
            if len(event_indices)>1:
                ambiguous_bank.add(bank_index)
                ambiguous_ledger.update(event_indices)
        for event_index,item in enumerate(expected):
            choices=candidate_map[event_index]
            if event_index in ambiguous_ledger:
                status="AMBIGUOUS_MATCH"
                bank_date=bank_amount=gap_days=None
            elif len(choices)==1:
                bank_index,gap,_=choices[0]
                if bank_index in ambiguous_bank:
                    status="AMBIGUOUS_MATCH"
                    bank_date=bank_amount=gap_days=None
                else:
                    bank.loc[bank_index,"matched"]=True
                    status="MATCHED"
                    bank_date=bank.loc[bank_index,"date"].date().isoformat()
                    bank_amount=float(bank.loc[bank_index,"net_amount"])
                    gap_days=gap
            else:
                status="NOT_FOUND_IN_BANK"
                bank_date=bank_amount=gap_days=None
            matches.append({"ledger_date":item["date"].date().isoformat(),"event_type":item["event_type"],
                            "ticker":item["ticker"],"expected_cash_flow":item["signed_amount"],
                            "bank_date":bank_date,"bank_net_amount":bank_amount,
                            "date_gap_days":gap_days,"status":status})
    else:
        matches=[{"ledger_date":x["date"].date().isoformat(),"event_type":x["event_type"],"ticker":x["ticker"],
                  "expected_cash_flow":x["signed_amount"],"bank_date":None,"bank_net_amount":None,
                  "date_gap_days":None,"status":"NOT_COMPARABLE"} for x in expected]
    unmatched=bank.loc[~bank["matched"]].copy()
    if not account_ok:
        reason = "ACCOUNT_MISMATCH" if account_left and account_right else "ACCOUNT_ID_UNVERIFIED"
    elif not currency_ok:
        reason = "CURRENCY_MISMATCH" if ccy_left and ccy_right else "CURRENCY_UNVERIFIED"
    else:
        reason = "COMPARABLE"
    balance_frame=pd.DataFrame(balance_checks)
    return {"status":reason,"account_verified":account_verified,"currency_comparable":currency_ok,
            "currency_verified":currency_verified,
            "opening_balance":opening,"calculated_closing_balance":calculated,
            "reported_closing_balance":closing,"closing_difference":closing_diff,
            "closing_status":("MATCH" if abs(closing_diff)<=tolerance else "CLOSING_BALANCE_MISMATCH") if closing_diff is not None else "NOT_SUPPLIED",
            "running_balance_checks":balance_frame,
            "running_balance_exception_count":int((balance_frame.get("status",pd.Series(dtype=str))!="MATCH").sum()),
            "matches":pd.DataFrame(matches),"unmatched_bank_rows":unmatched,
            "matched_count":sum(x["status"]=="MATCHED" for x in matches),
            "unmatched_ledger_count":sum(x["status"]=="NOT_FOUND_IN_BANK" for x in matches),
            "ambiguous_match_count":sum(x["status"]=="AMBIGUOUS_MATCH" for x in matches),
            "unmatched_bank_count":int(len(unmatched)) if reason=="COMPARABLE" else 0,
            "read_only":True,
            "warnings":["Perbandingan nominal dan tanggal bukan bukti bahwa transaksi berasal dari order tertentu.",
                        "Biaya/pajak dicocokkan hanya jika sudah dicatat eksplisit pada ledger.",
                        "Jika statement parsial, saldo akhir terhitung tidak dapat dianggap saldo rekening penuh.",
                        "Pencocokan ambigu tidak dipilih otomatis; periksa reference dan bukti broker secara manual.",
                        "Identitas mata uang tidak dianggap terverifikasi bila kedua sisi tidak diisi.",
                        "Tidak ada auto-posting, koreksi saldo, FX, atau penghapusan transaksi."]}
