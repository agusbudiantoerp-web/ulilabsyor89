import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import numpy as np

from engine.cpm import compute_cpm, project_duration, driving_path, trace_delay
from engine.evm import check_weights, planned_cumulative, evm_metrics
from engine.p6_xer import read_xer, xer_to_schedule, schedule_to_xer
from engine.boq_wbs import BoqWbsMapper
from engine.contract_rag import ContractIndex
from engine.delay_ml import synthetic_history, DelayModel

def sample_schedule():
    tasks=pd.DataFrame([
        {"task_id":"A","name":"A","duration":3},
        {"task_id":"B","name":"B","duration":5},
        {"task_id":"C","name":"C","duration":2},
    ])
    rels=pd.DataFrame([
        {"pred":"A","succ":"B","type":"FS","lag":0},
        {"pred":"B","succ":"C","type":"FS","lag":0},
    ])
    return tasks,rels

def test_cpm_and_delay_trace():
    tasks,rels=sample_schedule()
    res=compute_cpm(tasks,rels)
    assert project_duration(res)==10
    assert driving_path(res,rels)==["A","B","C"]
    report=trace_delay(tasks,rels,"B",2)
    assert report["project_delay"]==2

def test_evm_helpers():
    weights=np.array([0.4,0.6])
    assert check_weights(weights)["ok"]
    acts=pd.DataFrame([{"weight":0.4,"start":1,"finish":2},{"weight":0.6,"start":2,"finish":3}])
    pv=planned_cumulative(acts,3)
    df=evm_metrics(pv,np.array([0.1,0.5,1.0]),np.array([0.1,0.4,0.9]))
    assert len(df)==3 and "CPI" in df

def test_xer_roundtrip():
    tasks,rels=sample_schedule()
    raw=schedule_to_xer(tasks,rels)
    parsed=read_xer(raw)
    tasks2,rels2=xer_to_schedule(parsed)
    assert len(tasks2)==3 and len(rels2)==2
    assert set(rels2["type"])=={"FS"}

def test_boq_rule_mapping():
    df=pd.DataFrame([{"no":1,"uraian":"Pekerjaan galian tanah","satuan":"m3","volume":10,"harga_satuan":100}])
    out=BoqWbsMapper().map_df(df,use_ml=False)
    assert out.loc[0,"wbs_code"]=="1.2"
    assert out.loc[0,"status"]=="OK"

def test_contract_rag_retrieval():
    idx=ContractIndex().add_document("Kontrak","Pasal 5: Penyelesaian pekerjaan selama 120 hari kalender.",priority=10)
    report=idx.milestone_report("durasi penyelesaian pekerjaan")
    assert report["hits"] and report["needs_human_review"]
    assert report["hits"][0]["durasi"]

def test_delay_model_synthetic_smoke():
    hist=synthetic_history(120,seed=11)
    model=DelayModel().fit(hist)
    tasks,rels=sample_schedule()
    risk=model.rank_risk(tasks,rels)
    assert len(risk)==3 and "delay_hari_prediksi" in risk
