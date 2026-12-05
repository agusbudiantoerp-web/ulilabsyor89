from __future__ import annotations
import pandas as pd
PRED_MAP={"PR_FS":"FS","PR_SS":"SS","PR_FF":"FF","PR_SF":"SF"}

def decode_bytes(b):
    for enc in ("utf-8","cp1252","latin-1"):
        try: return b.decode(enc)
        except UnicodeDecodeError: continue
    return b.decode("latin-1",errors="replace")

def read_xer(text):
    tables={}; cur=None; fields=[]; rows=[]
    def flush():
        if cur is not None: tables[cur]=pd.DataFrame(rows,columns=fields)
    for line in text.splitlines():
        if line.startswith("%T"):
            flush(); cur=line.split("\t")[1].strip(); fields=[]; rows=[]
        elif line.startswith("%F"): fields=[f.strip() for f in line.split("\t")[1:]]
        elif line.startswith("%R"):
            vals=line.split("\t")[1:]; vals += [""]*(len(fields)-len(vals)); rows.append(vals[:len(fields)])
        elif line.startswith("%E"):
            flush(); cur=None; break
    else: flush()
    return tables

def xer_to_schedule(tables,hours_per_day=8.0,project_id=None):
    if hours_per_day<=0: raise ValueError("hours_per_day harus lebih besar dari nol.")
    if "TASK" not in tables: raise ValueError("Tabel TASK tidak ditemukan dalam XER.")
    t=tables["TASK"].copy()
    if project_id and "proj_id" in t: t=t[t["proj_id"]==project_id]
    if "task_type" in t: t=t[~t["task_type"].isin(["TT_LOE","TT_WBS"])]
    t["duration"]=pd.to_numeric(t["target_drtn_hr_cnt"],errors="coerce").fillna(0)/hours_per_day
    tasks=pd.DataFrame({"task_id":t["task_code"],"name":t["task_name"],"duration":t["duration"]})
    if "cstr_type" in t:
        cmap={"CS_MSO":"MSO","CS_MEO":"MFO","CS_MSOA":"SNET","CS_MEOB":"FNLT","CS_MSOB":"SNLT"}
        tasks["constraint"]=t["cstr_type"].map(cmap).fillna("").values
    id2code=dict(zip(t["task_id"],t["task_code"])) if "task_id" in t else {}
    p=tables.get("TASKPRED",pd.DataFrame(columns=["task_id","pred_task_id","pred_type","lag_hr_cnt"])).copy()
    p=p[p["task_id"].isin(id2code)&p["pred_task_id"].isin(id2code)]
    rels=pd.DataFrame({"pred":p["pred_task_id"].map(id2code),"succ":p["task_id"].map(id2code),
      "type":p["pred_type"].map(PRED_MAP).fillna("FS"),
      "lag":pd.to_numeric(p["lag_hr_cnt"],errors="coerce").fillna(0)/hours_per_day})
    return tasks.reset_index(drop=True),rels.reset_index(drop=True)

def schedule_to_xer(tasks,rels,hours_per_day=8.0):
    if hours_per_day<=0: raise ValueError("hours_per_day harus lebih besar dari nol.")
    inv={"FS":"PR_FS","SS":"PR_SS","FF":"PR_FF","SF":"PR_SF"}
    code2id={c:str(i+1) for i,c in enumerate(tasks["task_id"])}
    lines=["ERMHDR\t8.0\t2026-01-01\tProject\tadmin\t\t\t\tProject Management\tIDR","%T\tTASK",
      "%F\ttask_id\tproj_id\ttask_code\ttask_name\ttask_type\ttarget_drtn_hr_cnt"]
    for r in tasks.itertuples(index=False):
        tt="TT_Mile" if r.duration==0 else "TT_Task"
        lines.append(f"%R\t{code2id[r.task_id]}\t1\t{r.task_id}\t{r.name}\t{tt}\t{int(r.duration*hours_per_day)}")
    lines += ["%T\tTASKPRED","%F\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt"]
    for r in rels.itertuples(index=False):
        if r.type not in inv: raise ValueError(f"Tipe relasi tidak didukung: {r.type}")
        lines.append(f"%R\t{code2id[r.succ]}\t{code2id[r.pred]}\t{inv[r.type]}\t{int(r.lag*hours_per_day)}")
    lines.append("%E"); return "\n".join(lines)
