import pandas as pd
from .cpm import _prep_rels

def dcma_check(tasks, rels, res, target_finish=None, hard_constraints=("MSO","MFO","SNLT","FNLT")):
    rels=_prep_rels(rels); n,nr=len(tasks),max(len(rels),1)
    if n == 0: raise ValueError("Tidak ada aktivitas untuk diperiksa.")
    ids=list(tasks["task_id"])
    no_pred=[t for t in ids if t not in set(rels["succ"])]
    no_succ=[t for t in ids if t not in set(rels["pred"])]
    missing=sorted(set(no_pred[1:])|set(no_succ[1:]))
    hi_dur=res[res["duration"]>44]; hi_float=res[res["TF"]>44]; neg_float=res[res["TF"]<0]
    leads=rels[rels["lag"]<0]; lags=rels[rels["lag"]>0]
    fs_pct=(rels["type"]=="FS").sum()/nr
    hard=tasks[tasks["constraint"].isin(hard_constraints)] if "constraint" in tasks else tasks.iloc[0:0]
    cpl=float(res["EF"].max()); cpli=1.0 if target_finish is None or cpl == 0 else (cpl+(target_finish-cpl))/cpl
    rows=[
      ("1. Logika hilang",len(missing)/n,0.05,"<=",missing),
      ("2. Leads (lag negatif)",len(leads)/nr,0.0,"<=",[]),
      ("3. Lags (lag positif)",len(lags)/nr,0.05,"<=",[]),
      ("4. Relasi FS",fs_pct,0.90,">=",[]),
      ("5. Hard constraints",len(hard)/n,0.05,"<=",list(hard["task_id"])),
      ("6. High float (>44 hari)",len(hi_float)/n,0.05,"<=",list(hi_float["task_id"])),
      ("7. Negative float",len(neg_float)/n,0.0,"<=",[]),
      ("8. High duration (>44 hari)",len(hi_dur)/n,0.05,"<=",list(hi_dur["task_id"])),
      ("14. CPLI",cpli,0.95,">=",[])]
    return pd.DataFrame([dict(metrik=name,nilai=round(val,4),ambang=f"{op} {thr}",
      status="LULUS" if (val<=thr+1e-12 if op=="<=" else val>=thr-1e-12) else "GAGAL",
      task_bermasalah=", ".join(map(str,det))) for name,val,thr,op,det in rows])
