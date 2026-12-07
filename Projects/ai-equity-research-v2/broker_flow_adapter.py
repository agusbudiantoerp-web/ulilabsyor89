"""Normalized, provenance-aware broker/foreign-flow CSV adapters."""
from __future__ import annotations
import hashlib, io, math
from datetime import datetime, timezone
import pandas as pd

ALIASES={
 "date":("date","trade date","tanggal","trading date"),
 "ticker":("ticker","symbol","kode saham","stock code"),
 "broker":("broker","broker code","broker id","kode broker"),
 "buy_value":("buy value","buy","gross buy","nilai beli"),
 "sell_value":("sell value","sell","gross sell","nilai jual"),
 "net_value":("net value","net buy","net","foreign net","nilai bersih"),
 "foreign_buy":("foreign buy","foreign buy value","asing beli"),
 "foreign_sell":("foreign sell","foreign sell value","asing jual"),
}
def normalize_flow_csv(source, *, source_name: str, source_url: str="", data_class: str="OFFICIAL_FILE", flow_type: str="BROKER", unit: str="unspecified") -> dict:
    if data_class not in {"LIVE_API","OFFICIAL_FILE","MANUAL_CSV","SIMULATED"}: raise ValueError("Unknown data_class.")
    if flow_type not in {"BROKER","FOREIGN"}: raise ValueError("flow_type must be BROKER or FOREIGN.")
    unit=str(unit or "").strip().upper()
    if not unit or len(unit)>24: raise ValueError("Flow unit must be specified (e.g. IDR, USD, LOTS, SHARES).")
    if hasattr(source,"getvalue"): raw=source.getvalue()
    elif isinstance(source,(bytes,bytearray)): raw=bytes(source)
    elif isinstance(source,str): raw=source.encode("utf-8-sig")
    else: raise ValueError("Source must be CSV bytes, text, or uploaded file.")
    if not raw: raise ValueError("Flow CSV is empty.")
    if source_url and not str(source_url).lower().startswith(("https://","http://")): raise ValueError("source_url must be an HTTP(S) URL when supplied.")
    try: frame=pd.read_csv(io.BytesIO(raw),dtype=object)
    except Exception as exc: raise ValueError(f"Cannot parse flow CSV: {type(exc).__name__}") from exc
    lookup={str(c).strip().lower():c for c in frame.columns}
    mapping={}
    for target,aliases in ALIASES.items():
        found=next((lookup[a] for a in aliases if a in lookup),None)
        if found is not None: mapping[target]=found
    if "date" not in mapping or "ticker" not in mapping: raise ValueError("Flow CSV must contain date and ticker columns.")
    if flow_type=="BROKER" and "broker" not in mapping: raise ValueError("Broker flow CSV must include broker code/name.")
    if flow_type=="FOREIGN" and not ({"foreign_buy","foreign_sell"}.issubset(mapping) or "net_value" in mapping): raise ValueError("Foreign flow CSV needs foreign buy/sell or net value.")
    result=pd.DataFrame()
    result["date"]=pd.to_datetime(frame[mapping["date"]],errors="coerce").dt.date.astype("string")
    result["ticker"]=frame[mapping["ticker"]].astype(str).str.strip().str.upper()
    if "broker" in mapping: result["broker"]=frame[mapping["broker"]].astype(str).str.strip().str.upper()
    for field in ("buy_value","sell_value","net_value","foreign_buy","foreign_sell"):
        if field in mapping:
            values=pd.to_numeric(frame[mapping[field]].astype(str).str.replace(",","",regex=False),errors="coerce")
            result[field]=values
    if "net_value" not in result and {"buy_value","sell_value"}.issubset(result.columns):
        result["net_value"]=result["buy_value"]-result["sell_value"]
    if flow_type=="FOREIGN" and "net_value" not in result:
        result["net_value"]=result["foreign_buy"]-result["foreign_sell"]
    if result.date.isna().any() or result.ticker.eq("").any() or result.net_value.isna().any() or not result.net_value.map(math.isfinite).all():
        raise ValueError("Flow CSV contains invalid date, ticker or numeric flow values.")
    if "buy_value" in result and (result.buy_value.dropna()<0).any(): raise ValueError("Buy value cannot be negative.")
    if "sell_value" in result and (result.sell_value.dropna()<0).any(): raise ValueError("Sell value cannot be negative.")
    result["flow_type"]=flow_type; result["data_class"]=data_class; result["net_value_unit"]=unit; result["source"]=source_name
    result["source_url"]=source_url; result["retrieved_at"]=datetime.now(timezone.utc).isoformat()
    result["source_sha256"]=hashlib.sha256(raw).hexdigest()
    return {"records":result.sort_values(["date","ticker"]).reset_index(drop=True),"data_class":data_class,"flow_type":flow_type,"unit":unit,"source":source_name,"source_url":source_url,"retrieved_at":result.retrieved_at.iloc[0],"sha256":hashlib.sha256(raw).hexdigest(),"research_eligible":data_class!="SIMULATED","live_eligible":data_class=="LIVE_API"}
