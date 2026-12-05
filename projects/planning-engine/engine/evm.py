from __future__ import annotations
import numpy as np
import pandas as pd

def check_weights(weights,tol=1e-6):
    s=float(np.sum(weights))
    return dict(total=s,ok=abs(s-1.0)<=tol,pesan="Bobot = 100%" if abs(s-1.0)<=tol else f"Bobot total {s:.2%}, harus 100%")

def planned_cumulative(acts,n_weeks):
    pv=np.zeros(n_weeks)
    for a in acts.itertuples(index=False):
        if a.finish < a.start: raise ValueError("Minggu finish harus >= start.")
        for w in range(1,n_weeks+1):
            frac=min(max((w-a.start+1)/(a.finish-a.start+1),0),1)
            pv[w-1]+=a.weight*frac
    return pv

def earned_value(weights,progress): return np.asarray(weights) @ np.asarray(progress)

def evm_metrics(pv,ev,ac=None):
    pv,ev=np.asarray(pv,float),np.asarray(ev,float); n=len(ev)
    if len(pv)<n: raise ValueError("PV harus memiliki panjang minimal sama dengan EV.")
    df=pd.DataFrame({"minggu":range(1,n+1),"PV":pv[:n],"EV":ev})
    df["SV"]=df["EV"]-df["PV"]
    df["SPI"]=np.where(df["PV"]>0,df["EV"]/df["PV"].where(df["PV"]>0,1),np.nan)
    if ac is not None:
        ac=np.asarray(ac,float)
        if len(ac)<n: raise ValueError("AC harus memiliki panjang minimal sama dengan EV.")
        df["AC"]=ac[:n]; df["CV"]=df["EV"]-df["AC"]
        df["CPI"]=np.where(df["AC"]>0,df["EV"]/df["AC"].where(df["AC"]>0,1),np.nan)
    return df

def forecast(df,planned_weeks,bac=1.0):
    if df.empty: raise ValueError("Data EVM kosong.")
    last=df.iloc[-1]; spi=last["SPI"]
    out=dict(minggu_terakhir=int(last["minggu"]),SPI=spi,
             perkiraan_durasi_minggu=planned_weeks/spi if pd.notna(spi) and spi>0 else None)
    if "CPI" in df:
        cpi=last["CPI"]
        out.update(CPI=cpi,EAC=bac/cpi if pd.notna(cpi) and cpi>0 else None,
                   TCPI=(bac-last["EV"])/(bac-last["AC"]) if bac!=last["AC"] else None)
    return out
