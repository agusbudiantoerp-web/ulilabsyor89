"""Calendar-aware schedule intelligence helpers for P6 updates and 14-day lookahead."""
from __future__ import annotations
from datetime import date, datetime
import pandas as pd
from .cpm import compute_cpm

DATE_COLUMNS = ("act_start_date", "act_end_date", "target_start_date", "target_end_date",
                "start_date", "end_date", "early_start_date", "early_end_date")

def normalize_p6_task_dates(task_table: pd.DataFrame) -> pd.DataFrame:
    """Normalize date/status fields from Primavera TASK table without changing source values."""
    t = task_table.copy()
    for col in DATE_COLUMNS:
        if col in t:
            t[col] = pd.to_datetime(t[col], errors="coerce")
    if "phys_complete_pct" in t:
        t["phys_complete_pct"] = pd.to_numeric(t["phys_complete_pct"], errors="coerce")
    if "remain_drtn_hr_cnt" in t:
        t["remain_drtn_hr_cnt"] = pd.to_numeric(t["remain_drtn_hr_cnt"], errors="coerce")
    keep = [c for c in ("task_code", "task_name", *DATE_COLUMNS, "status_code",
                         "phys_complete_pct", "remain_drtn_hr_cnt") if c in t.columns]
    return t[keep].copy()

def _date_add(start: pd.Timestamp, days: float, calendar: str, holidays=()) -> pd.Timestamp:
    if pd.isna(start):
        return pd.NaT
    n = max(0, int(round(float(days))))
    if calendar == "working":
        offset = pd.offsets.CustomBusinessDay(n=n, holidays=list(holidays))
        return pd.Timestamp(start).normalize() + offset
    return pd.Timestamp(start).normalize() + pd.Timedelta(days=n)

def calendar_lookahead(tasks: pd.DataFrame, rels: pd.DataFrame, project_start,
                       horizon_days: int = 14, calendar: str = "working",
                       holidays=(), p6_dates: pd.DataFrame | None = None) -> pd.DataFrame:
    """Build a dated lookahead from CPM early dates, anchored to a real project start date.

    CPM durations/lag are converted using the selected weekday/calendar approximation.
    It does not reproduce Primavera's resource-loaded or custom P6 calendars.
    """
    if horizon_days < 1 or horizon_days > 90:
        raise ValueError("Horizon harus 1 sampai 90 hari.")
    start = pd.Timestamp(project_start).normalize()
    if pd.isna(start):
        raise ValueError("Tanggal mulai proyek tidak valid.")
    result = compute_cpm(tasks, rels)
    out = tasks.merge(result[["task_id", "ES", "EF", "TF", "critical"]], on="task_id", how="left")
    out["lookahead_start"] = out["ES"].map(lambda x: _date_add(start, x, calendar, holidays))
    out["lookahead_finish"] = out["EF"].map(lambda x: _date_add(start, max(0, x-1), calendar, holidays))
    cutoff = start + pd.Timedelta(days=horizon_days)
    out = out[(out["lookahead_start"] <= cutoff) & (out["lookahead_finish"] >= start)].copy()
    if p6_dates is not None and not p6_dates.empty:
        dates = p6_dates.copy()
        if "task_code" in dates and "task_id" not in dates:
            dates = dates.rename(columns={"task_code":"task_id"})
        cols = [c for c in ("task_id","act_start_date","act_end_date","target_start_date",
                            "target_end_date","status_code","phys_complete_pct","remain_drtn_hr_cnt") if c in dates]
        out = out.merge(dates[cols], on="task_id", how="left")
        if "act_start_date" in out:
            out["lookahead_start"] = out["act_start_date"].fillna(out["lookahead_start"])
        if "act_end_date" in out:
            out["lookahead_finish"] = out["act_end_date"].fillna(out["lookahead_finish"])
    return out.sort_values(["lookahead_start","lookahead_finish","task_id"]).reset_index(drop=True)

def compare_p6_updates(baseline: pd.DataFrame, update: pd.DataFrame) -> pd.DataFrame:
    """Compare baseline target dates against update actual/forecast dates, retaining date evidence."""
    b, u = baseline.copy(), update.copy()
    for frame in (b,u):
        if "task_code" in frame and "task_id" not in frame:
            frame.rename(columns={"task_code":"task_id"}, inplace=True)
        for col in DATE_COLUMNS:
            if col in frame:
                frame[col] = pd.to_datetime(frame[col], errors="coerce")
    if "task_id" not in b or "task_id" not in u:
        raise ValueError("Kedua XER harus memiliki kolom task_id/task_code.")
    b_start = next((c for c in ("target_start_date","start_date","early_start_date") if c in b), None)
    b_finish = next((c for c in ("target_end_date","end_date","early_end_date") if c in b), None)
    u_start_cols = [c for c in ("act_start_date","target_start_date","start_date","early_start_date") if c in u]
    u_finish_cols = [c for c in ("act_end_date","target_end_date","end_date","early_end_date") if c in u]
    u_start = u_start_cols[0] if u_start_cols else None
    u_finish = u_finish_cols[0] if u_finish_cols else None
    if not b_start or not b_finish or not u_start or not u_finish:
        raise ValueError("Kolom tanggal baseline/update tidak ditemukan. Pastikan XER memiliki target/actual dates.")
    left = b[["task_id", b_start, b_finish]].rename(columns={b_start:"baseline_start",b_finish:"baseline_finish"})
    right_cols = ["task_id",u_start,u_finish] + [c for c in ("status_code","phys_complete_pct","remain_drtn_hr_cnt") if c in u]
    right = u[right_cols].rename(columns={u_start:"update_start",u_finish:"update_finish"})
    if "act_start_date" in u and "target_start_date" in u and u_start == "act_start_date":
        right["update_start"] = right["update_start"].fillna(pd.to_datetime(u["target_start_date"], errors="coerce").values)
    if "act_end_date" in u and "target_end_date" in u and u_finish == "act_end_date":
        right["update_finish"] = right["update_finish"].fillna(pd.to_datetime(u["target_end_date"], errors="coerce").values)
    m = left.merge(right,on="task_id",how="inner")
    m["start_variance_days"] = (m["update_start"]-m["baseline_start"]).dt.days
    m["finish_variance_days"] = (m["update_finish"]-m["baseline_finish"]).dt.days
    m["start_slipped"] = m["start_variance_days"] > 0
    m["finish_slipped"] = m["finish_variance_days"] > 0
    return m.sort_values("finish_variance_days",ascending=False,na_position="last").reset_index(drop=True)

def recovery_action_log(plan: pd.DataFrame, approver: str, decision: str, notes: str = "") -> pd.DataFrame:
    if decision not in {"APPROVED","REJECTED","REVISE"}:
        raise ValueError("Keputusan harus APPROVED, REJECTED, atau REVISE.")
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    rows = plan.to_dict("records") if not plan.empty else [{}]
    return pd.DataFrame([{**r,"approval_decision":decision,"approver":approver,
                          "approval_notes":notes,"approval_timestamp":now} for r in rows])
