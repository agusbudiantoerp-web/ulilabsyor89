from __future__ import annotations
from collections import defaultdict, deque
import pandas as pd

REL_TYPES = ("FS", "SS", "FF", "SF")

def _prep_rels(rels):
    if rels is None or len(rels) == 0:
        return pd.DataFrame(columns=["pred", "succ", "type", "lag"])
    r = rels.copy()
    if "type" not in r: r["type"] = "FS"
    if "lag" not in r: r["lag"] = 0
    r["type"] = r["type"].fillna("FS").str.upper()
    r["lag"] = r["lag"].fillna(0).astype(float)
    bad = set(r["type"]) - set(REL_TYPES)
    if bad: raise ValueError(f"Tipe relasi tidak dikenal: {bad}")
    return r[["pred", "succ", "type", "lag"]].reset_index(drop=True)

def topo_order(ids, rels):
    indeg = {t: 0 for t in ids}; adj = defaultdict(list)
    for p, s in zip(rels["pred"], rels["succ"]):
        if p not in indeg or s not in indeg: raise ValueError("Relasi merujuk task yang tidak ada.")
        adj[p].append(s); indeg[s] += 1
    q = deque([t for t in ids if indeg[t] == 0]); order = []
    while q:
        u = q.popleft(); order.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0: q.append(v)
    if len(order) != len(ids): raise ValueError("Logika jadwal mengandung loop (siklus relasi).")
    return order

def rel_slack(ty, lag, es_p, ef_p, es_s, ef_s):
    if ty == "FS": return es_s - ef_p - lag
    if ty == "SS": return es_s - es_p - lag
    if ty == "FF": return ef_s - ef_p - lag
    return ef_s - es_p - lag

def compute_cpm(tasks: pd.DataFrame, rels: pd.DataFrame) -> pd.DataFrame:
    required = {"task_id", "duration"}
    if not required.issubset(tasks.columns): raise ValueError(f"Kolom tasks wajib: {sorted(required)}")
    if tasks["task_id"].duplicated().any(): raise ValueError("task_id harus unik.")
    if (pd.to_numeric(tasks["duration"], errors="coerce").isna()).any(): raise ValueError("Durasi harus numerik.")
    if (tasks["duration"] < 0).any(): raise ValueError("Durasi tidak boleh negatif.")
    rels = _prep_rels(rels)
    dur = tasks.set_index("task_id")["duration"].astype(float).to_dict()
    names = tasks.set_index("task_id")["name"].to_dict() if "name" in tasks else {}
    order = topo_order(list(dur), rels)
    preds, succs = defaultdict(list), defaultdict(list)
    for r in rels.itertuples(index=False):
        preds[r.succ].append(r); succs[r.pred].append(r)
    ES, EF = {}, {}
    for n in order:
        es = 0.0
        for r in preds[n]:
            if r.type == "FS": c = EF[r.pred] + r.lag
            elif r.type == "SS": c = ES[r.pred] + r.lag
            elif r.type == "FF": c = EF[r.pred] + r.lag - dur[n]
            else: c = ES[r.pred] + r.lag - dur[n]
            es = max(es, c)
        ES[n], EF[n] = es, es + dur[n]
    finish = max(EF.values()) if EF else 0.0
    LS, LF = {}, {}
    for n in reversed(order):
        lf = finish
        for r in succs[n]:
            if r.type == "FS": c = LS[r.succ] - r.lag
            elif r.type == "SS": c = LS[r.succ] - r.lag + dur[n]
            elif r.type == "FF": c = LF[r.succ] - r.lag
            else: c = LF[r.succ] - r.lag + dur[n]
            lf = min(lf, c)
        LF[n], LS[n] = lf, lf - dur[n]
    rows = []
    for n in order:
        ff = finish - EF[n]
        for r in succs[n]:
            ff = min(ff, rel_slack(r.type, r.lag, ES[n], EF[n], ES[r.succ], EF[r.succ]))
        rows.append(dict(task_id=n, name=names.get(n,n), duration=dur[n], ES=ES[n], EF=EF[n],
                         LS=LS[n], LF=LF[n], TF=LS[n]-ES[n], FF=ff, critical=(LS[n]-ES[n]) <= 1e-9))
    return pd.DataFrame(rows)

def project_duration(res): return float(res["EF"].max()) if len(res) else 0.0

def driving_path(res, rels):
    rels = _prep_rels(rels); r = res.set_index("task_id")
    crit = r[r["critical"]].sort_values("EF")
    if crit.empty: return []
    cur, path = crit.index[-1], []
    while True:
        path.append(cur); nxt = None
        for x in rels[rels["succ"] == cur].itertuples(index=False):
            if x.pred in r.index and r.at[x.pred,"critical"]:
                s = rel_slack(x.type,x.lag,r.at[x.pred,"ES"],r.at[x.pred,"EF"],r.at[cur,"ES"],r.at[cur,"EF"])
                if abs(s) < 1e-9: nxt=x.pred; break
        if nxt is None: break
        cur=nxt
    return path[::-1]

def trace_delay(tasks, rels, task_id, delay_days):
    base=compute_cpm(tasks,rels); t2=tasks.copy()
    t2.loc[t2["task_id"]==task_id,"duration"] += delay_days
    new=compute_cpm(t2,rels); b,n=base.set_index("task_id"),new.set_index("task_id")
    return dict(finish_before=project_duration(base),finish_after=project_duration(new),
                project_delay=project_duration(new)-project_duration(base),
                tasks_shifted=n[(n["EF"]-b["EF"]).abs()>1e-9].index.tolist(),
                newly_critical=n[n["critical"] & ~b["critical"]].index.tolist())

def compare_schedules(base_res, upd_res):
    m=base_res[["task_id","name","ES","EF","TF"]].merge(
        upd_res[["task_id","ES","EF","TF","critical"]],on="task_id",suffixes=("_base","_upd"))
    m["slip_finish"]=m["EF_upd"]-m["EF_base"]; m["float_erosion"]=m["TF_upd"]-m["TF_base"]
    return m.sort_values("slip_finish",ascending=False).reset_index(drop=True)

def recovery_options(tasks, rels, days_to_recover, crash_limit_pct=0.25):
    t=tasks.copy()
    if "crash_cost_per_day" not in t: t["crash_cost_per_day"]=1.0
    t["min_dur"]=(t["duration"]*(1-crash_limit_pct)).apply(lambda x: float(int(x+0.999)))
    start=project_duration(compute_cpm(t,rels)); plan={}; cost=0.0
    for _ in range(max(int(days_to_recover)*5,0)):
        res=compute_cpm(t,rels)
        if start-project_duration(res)>=days_to_recover-1e-9: break
        crit=set(res.loc[res["critical"],"task_id"])
        cand=t[t["task_id"].isin(crit)&(t["duration"]>t["min_dur"])].sort_values("crash_cost_per_day")
        if cand.empty: break
        i=cand.index[0]; t.at[i,"duration"]-=1; tid=t.at[i,"task_id"]
        plan[tid]=plan.get(tid,0)+1; cost+=t.at[i,"crash_cost_per_day"]
    end=project_duration(compute_cpm(t,rels))
    return dict(plan=pd.DataFrame([{"task_id":k,"hari_dipercepat":v} for k,v in plan.items()]),
                recovered=start-end,finish_before=start,finish_after=end,extra_cost=cost,status="PERLU APPROVAL MANUSIA")
