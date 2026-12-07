"""Exchange-universe ingestion with source metadata and explicit security filters."""
from __future__ import annotations
import hashlib, io, re
from datetime import datetime, timezone
import pandas as pd

IDX_SOURCE_URL="https://www.idx.co.id/id/data-pasar/data-saham/daftar-saham"
NASDAQ_DEFINITIONS_URL="https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs"
NASDAQ_LISTED_URL="https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
NASDAQ_OTHER_URL="https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"

def _metadata(raw: bytes, source: str, url: str, market: str) -> dict:
    return {"source":source,"source_url":url,"market":market,"retrieved_at":datetime.now(timezone.utc).isoformat(),"sha256":hashlib.sha256(raw).hexdigest(),"record_count":0}

def parse_idx_listed_equities(source, *, source_url: str = IDX_SOURCE_URL) -> tuple[pd.DataFrame,dict]:
    """Parse an official IDX downloaded CSV/XLSX; caller supplies the file."""
    if hasattr(source,"getvalue"): raw=source.getvalue()
    elif isinstance(source,(bytes,bytearray)): raw=bytes(source)
    else: raise ValueError("IDX source must be an uploaded CSV/XLSX file or bytes.")
    if not raw: raise ValueError("IDX listing file is empty.")
    try:
        if raw[:4] in (b"PK\x03\x04", b"\xd0\xcf\x11\xe0"):
            frame=pd.read_excel(io.BytesIO(raw),dtype=str)
        else:
            try: frame=pd.read_csv(io.BytesIO(raw),dtype=str)
            except Exception: frame=pd.read_csv(io.BytesIO(raw),sep=";",dtype=str)
    except Exception as exc:
        raise ValueError(f"Cannot parse IDX listing file: {type(exc).__name__}") from exc
    frame.columns=[re.sub(r"\s+"," ",str(c).strip().lower()) for c in frame.columns]
    aliases={"symbol":("kode","kode saham","code","symbol"),"name":("nama perusahaan","nama","company name","issuer"),"listing_date":("tanggal pencatatan","listing date"),"board":("papan pencatatan","board")}
    mapping={}
    for target,names in aliases.items():
        found=next((col for col in frame.columns if col in names),None)
        if found: mapping[target]=found
    if "symbol" not in mapping: raise ValueError("IDX file must include a 'Kode'/'Kode Saham' column.")
    result=pd.DataFrame()
    result["symbol"]=frame[mapping["symbol"]].astype(str).str.strip().str.upper()
    for target in ("name","listing_date","board"):
        result[target]=frame[mapping[target]].astype(str).str.strip() if target in mapping else ""
    result=result[result.symbol.str.fullmatch(r"[A-Z0-9]{3,6}",na=False)]
    result=result.drop_duplicates("symbol").sort_values("symbol").reset_index(drop=True)
    if result.empty: raise ValueError("No valid IDX listed-equity symbols were found.")
    result["market"]="IDX"; result["exchange"]="IDX"; result["security_type"]="listed_equity"; result["instrument_type"]="listed_share"; result["research_eligible"]=True; result["status"]="listed_in_source"
    meta=_metadata(raw,"IDX official listing file",source_url,"IDX"); meta["record_count"]=len(result)
    return result,meta

def parse_nasdaq_directory(nasdaq_listed, other_listed) -> tuple[pd.DataFrame,dict]:
    """Parse Nasdaq Trader's official symbol directory files supplied by the user."""
    def read(source):
        if hasattr(source,"getvalue"): raw=source.getvalue()
        elif isinstance(source,(bytes,bytearray)): raw=bytes(source)
        else: raise ValueError("Nasdaq sources must be uploaded files or bytes.")
        return raw,pd.read_csv(io.BytesIO(raw),sep="|",dtype=str)
    raw_a,a=read(nasdaq_listed); raw_b,b=read(other_listed)
    if "Symbol" not in a or "Test Issue" not in a: raise ValueError("nasdaqlisted.txt schema is not recognized.")
    sym_col=next((c for c in ("NASDAQ Symbol","ACT Symbol","Symbol") if c in b),None)
    if not sym_col or "Test Issue" not in b or "ETF" not in b: raise ValueError("otherlisted.txt schema is not recognized.")
    a=a[a["Test Issue"].fillna("Y").str.upper().eq("N")]
    b=b[(b["Test Issue"].fillna("Y").str.upper()=="N") & (b["ETF"].fillna("Y").str.upper()=="N")]
    if "ETF" in a: a=a[a["ETF"].fillna("Y").str.upper()=="N"]
    left=pd.DataFrame({"symbol":a["Symbol"],"name":a.get("Security Name",""),"exchange":"NASDAQ"})
    right=pd.DataFrame({"symbol":b[sym_col],"name":b.get("Security Name",""),"exchange":b.get("Exchange","OTHER")})
    result=pd.concat([left,right],ignore_index=True)
    result["symbol"]=result.symbol.astype(str).str.strip().str.upper()
    result=result[result.symbol.str.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,13}",na=False)]
    result=result[~result.symbol.str.contains(r"\$|\^",regex=True)]
    result=result.drop_duplicates("symbol").sort_values("symbol").reset_index(drop=True)
    if result.empty: raise ValueError("No valid US symbols found after excluding test issues and ETFs.")
    result["market"]="US"; result["security_type"]="exchange_listed_security"; result["status"]="listed_in_source"
    def classify(name):
        upper=str(name).upper()
        if "WARRANT" in upper: return "WARRANT",False
        if "RIGHT" in upper: return "RIGHT",False
        if "UNIT" in upper: return "UNIT",False
        if "PREFERRED" in upper or "PREF " in upper: return "PREFERRED",True
        if "DEPOSITARY" in upper or " ADR" in upper: return "ADR",True
        return "COMMON_OR_OTHER",True
    classifications=[classify(name) for name in result["name"]]
    result["instrument_type"]=[item[0] for item in classifications]
    result["research_eligible"]=[item[1] for item in classifications]
    raw=raw_a+b"\n"+raw_b
    meta=_metadata(raw,"Nasdaq Trader symbol directory",NASDAQ_DEFINITIONS_URL,"US"); meta["record_count"]=len(result)
    meta["source_files"]=[NASDAQ_LISTED_URL,NASDAQ_OTHER_URL]
    meta["filters"]="Test issues and ETFs excluded; review preferreds, warrants, units and other non-common share classes before research use."
    return result,meta

def combine_universes(*frames: pd.DataFrame) -> pd.DataFrame:
    valid=[frame for frame in frames if isinstance(frame,pd.DataFrame) and not frame.empty]
    if not valid: return pd.DataFrame(columns=["symbol","name","market","exchange","security_type","status"])
    combined=pd.concat(valid,ignore_index=True,sort=False)
    required={"symbol","market","exchange"}
    if not required.issubset(combined.columns): raise ValueError("Universe frame missing required columns.")
    combined["symbol"]=combined.symbol.astype(str).str.strip().str.upper()
    combined=combined.drop_duplicates(["market","symbol"],keep="last")
    return combined.sort_values(["market","symbol"]).reset_index(drop=True)
