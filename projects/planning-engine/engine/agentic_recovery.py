"""Deterministic agentic orchestration; recommendations never write back to Primavera."""
from __future__ import annotations
import pandas as pd
from .cpm import compute_cpm, compare_schedules, recovery_options, driving_path
from .schedule_intelligence import compare_p6_updates

def run_schedule_recovery(baseline_tasks: pd.DataFrame, baseline_rels: pd.DataFrame,
                          update_tasks: pd.DataFrame, update_rels: pd.DataFrame,
                          recovery_days: int = 3, crash_limit_pct: float = .25,
                          baseline_dates: pd.DataFrame | None = None,
                          update_dates: pd.DataFrame | None = None) -> dict:
    """Run compare -> critical path -> delay trace summary -> recovery draft in one call."""
    base_cpm = compute_cpm(baseline_tasks, baseline_rels)
    upd_cpm = compute_cpm(update_tasks, update_rels)
    cpm_delta = compare_schedules(base_cpm, upd_cpm)
    date_delta = None
    date_error = None
    if baseline_dates is not None and update_dates is not None:
        try:
            date_delta = compare_p6_updates(baseline_dates, update_dates)
        except ValueError as exc:
            date_error = str(exc)
    delayed = cpm_delta[cpm_delta["slip_finish"] > 0].copy()
    candidates = delayed["task_id"].tolist()
    focus_id = candidates[0] if candidates else (driving_path(upd_cpm, update_rels) or [None])[-1]
    trace = None
    if focus_id is not None and focus_id in set(update_tasks["task_id"]):
        row = delayed[delayed["task_id"] == focus_id]
        delay = max(1, int(round(float(row["slip_finish"].iloc[0])))) if not row.empty else recovery_days
        from .cpm import trace_delay
        trace = trace_delay(update_tasks, update_rels, focus_id, delay)
    recovery = recovery_options(update_tasks, update_rels, recovery_days, crash_limit_pct)
    return {"baseline_cpm":base_cpm,"update_cpm":upd_cpm,"cpm_comparison":cpm_delta,
            "date_comparison":date_delta,"date_comparison_error":date_error,"delayed_tasks":delayed,"driving_path":driving_path(upd_cpm,update_rels),
            "delay_trace":trace,"recovery":recovery,
            "agent_steps":["Baseline & update parsed","CPM calculated for both schedules",
                           "Variance and critical-path activities identified","Delay impact traced",
                           "Recovery options drafted; approval required"]}
