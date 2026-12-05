import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from engine.schedule_intelligence import calendar_lookahead, compare_p6_updates
from engine.agentic_recovery import run_schedule_recovery

def sample():
    tasks=pd.DataFrame([{"task_id":"A","name":"A","duration":3},{"task_id":"B","name":"B","duration":4}])
    rels=pd.DataFrame([{"pred":"A","succ":"B","type":"FS","lag":0}])
    return tasks,rels

def test_calendar_lookahead_returns_real_calendar_dates():
    tasks,rels=sample()
    out=calendar_lookahead(tasks,rels,"2026-12-07",14,calendar="working")
    assert str(out.loc[0,"lookahead_start"].date())=="2026-12-07"
    assert len(out)==2

def test_update_compare_uses_actual_dates_when_present():
    base=pd.DataFrame([{"task_code":"A","target_start_date":"2026-12-01","target_end_date":"2026-12-05"}])
    upd=pd.DataFrame([{"task_code":"A","act_start_date":"2026-12-03","act_end_date":"2026-12-08"}])
    out=compare_p6_updates(base,upd)
    assert int(out.loc[0,"start_variance_days"])==2
    assert int(out.loc[0,"finish_variance_days"])==3

def test_agentic_orchestration_produces_recovery_and_steps():
    tasks,rels=sample()
    result=run_schedule_recovery(tasks,rels,tasks.copy(),rels.copy(),recovery_days=1)
    assert result["recovery"]["status"]=="PERLU APPROVAL MANUSIA"
    assert len(result["agent_steps"])==5
