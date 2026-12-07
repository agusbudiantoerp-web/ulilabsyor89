"""Optional Zapi/Pluang broker intelligence adapter.

Requires the user's own ZAPI_KEY in Streamlit Secrets or environment. No secret is
stored, logged, committed, or returned. Refresh is user-triggered; this is not a
guaranteed exchange-direct feed or a background streaming service.
"""
from __future__ import annotations
import hashlib,json,math,os,urllib.parse,urllib.request
from datetime import datetime,timezone
from typing import Any

BASE="https://api.zapi.ink"
def _key(explicit_key=None):
    key=str(explicit_key or os.getenv("ZAPI_KEY","")).strip()
    if not key:
        try:
            import streamlit as st
            key=str(st.secrets.get("ZAPI_KEY") or st.secrets.get("zapi",{}).get("api_key") or "").strip()
        except Exception:
            key=""
    if not key: raise RuntimeError("ZAPI_KEY is not configured. Add your own active Zapi key to Streamlit Secrets; never commit it to GitHub.")
    return key

def _get(endpoint: str, params: dict, *, api_key: str, timeout: int=20) -> tuple[Any,bytes]:
    query=urllib.parse.urlencode({k:v for k,v in params.items() if v not in (None,"")})
    url=f"{BASE}/v1/{endpoint}"+(f"?{query}" if query else "")
    req=urllib.request.Request(url,headers={"x-api-key":api_key,"Accept":"application/json","User-Agent":"AIEquityResearchV2/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=timeout) as response: raw=response.read()
    except Exception as exc:
        code=getattr(exc,"code",None)
        if code==401: raise RuntimeError("Zapi rejected the API key (401). Check provider credentials.") from exc
        if code==429: raise RuntimeError("Zapi rate limit/quota reached (429). Check the provider plan and usage.") from exc
        raise RuntimeError(f"Zapi request failed ({type(exc).__name__}).") from exc
    try: payload=json.loads(raw)
    except ValueError as exc: raise RuntimeError("Zapi returned invalid JSON.") from exc
    data=payload.get("data") if isinstance(payload,dict) and "project" in payload and "data" in payload else payload
    return data,raw

def fetch_broker_intelligence(ticker: str, *, api_key: str|None=None) -> dict:
    symbol=str(ticker or "").strip().upper()
    if not symbol or not symbol.isalnum(): raise ValueError("Ticker must contain only letters and numbers.")
    key=_key(api_key)
    broker,raw_b=_get("finance:pluang/broker-summary",{"code":symbol,"net":"true"},api_key=key)
    book,raw_o=_get("finance:pluang/orderbook",{"code":symbol},api_key=key)
    trades,raw_t=_get("finance:pluang/running-trades",{"code":symbol},api_key=key)
    retrieved=datetime.now(timezone.utc).isoformat()
    broker=broker if isinstance(broker,dict) else {}
    rows=[]
    for side,sign in (("buyers",1),("sellers",-1)):
        for item in broker.get(side) or []:
            if not isinstance(item,dict): continue
            code=str(item.get("broker") or "").strip().upper()
            try: lots=float(item.get("lots") or 0)
            except (TypeError,ValueError): continue
            if code and math.isfinite(lots) and lots>=0:
                rows.append({"ticker":symbol,"broker":code,"side":"NET_BUYER" if sign>0 else "NET_SELLER","net_lots":lots*sign,"provider_lots":lots})
    book=book if isinstance(book,dict) else {}
    def levels(name):
        output=[]
        for row in book.get(name) or []:
            try:
                price=float(row.get("price")); lots=float(row.get("lots"))
                if math.isfinite(price) and math.isfinite(lots) and price>0 and lots>0: output.append({"price":price,"lots":lots})
            except (TypeError,ValueError,AttributeError): continue
        return output
    bids,asks=levels("bids"),levels("asks")
    bid_lots=sum(x["lots"] for x in bids); ask_lots=sum(x["lots"] for x in asks)
    imbalance=(bid_lots-ask_lots)/(bid_lots+ask_lots) if bid_lots+ask_lots else None
    trades=trades if isinstance(trades,dict) else {}
    tape=[]
    for item in trades.get("items") or []:
        if not isinstance(item,dict): continue
        try:
            price=float(item.get("price")); lots=float(item.get("lots"))
            if not math.isfinite(price) or not math.isfinite(lots) or price<=0 or lots<=0: continue
            tape.append({"provider_time":str(item.get("time") or ""),"price":price,"lots":lots,"action":str(item.get("action") or "UNKNOWN").upper(),"sequence":str(item.get("sequence") or "")})
        except (TypeError,ValueError): continue
    digest=hashlib.sha256(raw_b+raw_o+raw_t).hexdigest()
    return {
        "ticker":symbol,"provider":"Zapi / Pluang","data_class":"LIVE_API",
        "retrieved_at":retrieved,"source_hash":digest,
        "broker_summary":rows,"orderbook":{"bids":bids,"asks":asks,"bid_lots":bid_lots,"ask_lots":ask_lots,"imbalance":imbalance},
        "running_trades":tape,"broker_summary_count":len(rows),"trade_count":len(tape),
        "limitations":["Provider feed is Zapi/Pluang, not represented as direct BEI exchange data.","Broker summary reports net buyer/seller lots, not full broker turnover or investor identity.","Order book is anonymous; displayed size does not prove institutional identity and orders may be cancelled.","Refresh is on demand; no continuous background streaming or automatic polling is enabled."],
    }
