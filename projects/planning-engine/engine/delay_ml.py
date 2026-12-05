from __future__ import annotations
import numpy as np
import pandas as pd
from .cpm import compute_cpm,project_duration
FEATURES=["planned_duration","total_float","n_predecessors","pct_complete","is_rainy_season","resource_factor","is_critical"]
def synthetic_history(n=800,seed=7):
    rng=np.random.default_rng(seed)
    df=pd.DataFrame({"planned_duration":rng.integers(2,60,n),"total_float":rng.integers(0,40,n),
      "n_predecessors":rng.integers(0,5,n),"pct_complete":rng.uniform(0,1,n),
      "is_rainy_season":rng.integers(0,2,n),"resource_factor":rng.uniform(0.6,1.2,n),
      "is_critical":rng.integers(0,2,n)})
    y=(0.04+0.002*df["planned_duration"]+0.10*df["is_rainy_season"]+0.03*df["n_predecessors"]
      +0.15*(1.1-df["resource_factor"])-0.002*df["total_float"]+rng.normal(0,0.03,n))
    df["overrun_ratio"]=y.clip(-0.1,0.8); return df
class DelayModel:
    def __init__(self):
        from sklearn.ensemble import GradientBoostingRegressor
        self.model=GradientBoostingRegressor(n_estimators=200,max_depth=3,learning_rate=0.05,random_state=1); self.metrics={}
    def fit(self,hist):
        from sklearn.model_selection import cross_val_score
        X,y=hist[FEATURES],hist["overrun_ratio"]
        mae=-cross_val_score(self.model,X,y,cv=5,scoring="neg_mean_absolute_error").mean()
        r2=cross_val_score(self.model,X,y,cv=5,scoring="r2").mean()
        self.model.fit(X,y); self.metrics=dict(MAE_cv=round(float(mae),4),R2_cv=round(float(r2),3),n=len(hist)); return self
    def importance(self): return pd.Series(self.model.feature_importances_,index=FEATURES).sort_values(ascending=False)
    def features_from_cpm(self,res,rels,rainy=0,resource_factor=1.0,pct_complete=None):
        npred=rels.groupby("succ").size() if len(rels) else pd.Series(dtype=int)
        return pd.DataFrame({"task_id":res["task_id"],"planned_duration":res["duration"],"total_float":res["TF"],
          "n_predecessors":res["task_id"].map(npred).fillna(0).values,
          "pct_complete":0.0 if pct_complete is None else res["task_id"].map(pct_complete).fillna(0).values,
          "is_rainy_season":rainy,"resource_factor":resource_factor,"is_critical":res["critical"].astype(int).values})
    def rank_risk(self,tasks,rels,**kw):
        res=compute_cpm(tasks,rels); f=self.features_from_cpm(res,rels,**kw)
        f["overrun_pred"]=self.model.predict(f[FEATURES]).clip(min=0)
        f["delay_hari_prediksi"]=(f["planned_duration"]*f["overrun_pred"]).round(1)
        f["risiko"]=pd.cut(f["overrun_pred"],[-1,0.05,0.15,10],labels=["Rendah","Sedang","Tinggi"])
        f["name"]=res["name"].values
        return f.sort_values("delay_hari_prediksi",ascending=False).reset_index(drop=True)
    def monte_carlo(self,tasks,rels,n=200,sigma=0.35,seed=3,**kw):
        rng=np.random.default_rng(seed); res=compute_cpm(tasks,rels); f=self.features_from_cpm(res,rels,**kw)
        mu=self.model.predict(f[FEATURES]).clip(min=0); base=tasks.set_index("task_id")["duration"]; out=[]
        for _ in range(n):
            mult=1+mu*rng.lognormal(0,sigma,len(mu))/np.exp(sigma**2/2)
            t2=tasks.copy(); t2["duration"]=(base.loc[f["task_id"]].values*mult)[pd.Index(f["task_id"]).get_indexer(t2["task_id"])]
            out.append(project_duration(compute_cpm(t2,rels)))
        a=np.array(out)
        return dict(deterministik=project_duration(res),P50=float(np.percentile(a,50)),P80=float(np.percentile(a,80)),
          P90=float(np.percentile(a,90)),samples=a)
