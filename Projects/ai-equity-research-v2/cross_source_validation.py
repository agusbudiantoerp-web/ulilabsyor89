"""Cross-provider OHLCV comparison; does not assume either source is authoritative."""
from __future__ import annotations
import hashlib, io, math
from datetime import datetime, timezone
import pandas as pd

ALIASES={"date":("date","datetime","timestamp","tanggal"),"close":("close","adj close","adjusted close","harga penutupan"),"open":("open","harga pembukaan"),"high":("high","tertinggi"),"low":("low","terendah"),"volume":("volume","vol")}
def normalize_alternate_ohlcv(source) -> tuple[pd.DataFrame,dict]:
    raw=source.getvalue() if hasattr(source,"getvalue") else bytes(source) if isinstance(source,(bytes,bytearray)) else str(source).encode("utf-8-sig")
    if not raw: raise ValueError("Alternate source file is empty.")
    frame=pd.read_csv(io.BytesIO(raw))
    lookup={str(c).strip().lower():c for c in frame.columns}
    mapping={target:next((lookup[a] for a in names if a in lookup),None) for target,names in ALIASES.items()}
    if mapping["date"] is None or mapping["close"] is None: raise ValueError("Alternate CSV needs date and close columns.")
    out=pd.DataFrame(index=pd.to_datetime(frame[mapping["date"]],errors="coerce",utc=True).dt.normalize())
    for key,col in mapping.items():
        if key!="date" and col is not None: out[key]=pd.to_numeric(frame[col].astype(str).str.replace(",","",regex=False),errors="coerce")
    out=out[~out.index.isna()].sort_index()
    out=out[~out.index.duplicated(keep="last")]
    if out.empty or out.close.isna().all() or (out.close.dropna()<=0).any(): raise ValueError("Alternate close data is empty or invalid.")
    digest=hashlib.sha256(raw).hexdigest()
    return out,{"source":"user_uploaded_alternate","retrieved_at":datetime.now(timezone.utc).isoformat(),"sha256":digest,"row_count":len(out)}
def compare_close_series(primary:pd.Series, alternate:pd.Series, *, tolerance_pct:float=1.0) -> dict:
    tolerance=float(tolerance_pct)
    if not math.isfinite(tolerance) or tolerance<0: raise ValueError("tolerance_pct must be finite and non-negative.")
    left=pd.to_numeric(primary,errors="coerce").rename("primary_close")
    right=pd.to_numeric(alternate,errors="coerce").rename("alternate_close")
    left.index=pd.to_datetime(left.index,errors="coerce",utc=True).normalize()
    right.index=pd.to_datetime(right.index,errors="coerce",utc=True).normalize()
    merged=pd.concat([left,right],axis=1,join="inner").dropna()
    if merged.empty: return {"available":False,"reason":"No overlapping valid dates between sources.","matched_dates":0}
    merged=merged[(merged.primary_close>0)&(merged.alternate_close>0)]
    merged["difference_pct"]=(merged.alternate_close/merged.primary_close-1)*100
    merged["flagged"]=merged.difference_pct.abs()>(tolerance+1e-12)
    return {"available":not merged.empty,"matched_dates":len(merged),"flagged_dates":int(merged.flagged.sum()),"mean_abs_difference_pct":float(merged.difference_pct.abs().mean()) if not merged.empty else None,"max_abs_difference_pct":float(merged.difference_pct.abs().max()) if not merged.empty else None,"tolerance_pct":tolerance,"comparison":merged.reset_index(names="date")}
