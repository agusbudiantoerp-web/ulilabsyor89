from __future__ import annotations
import pandas as pd
DEFAULT_RULES=[
("mobilisasi","1.1","Persiapan"),("pembersihan","1.1","Persiapan"),("pengupasan","1.1","Persiapan"),
("saluran","1.3","Drainase"),("gorong","1.3","Drainase"),("drainase","1.3","Drainase"),
("bored pile","1.6","Struktur Jembatan"),("pilar","1.6","Struktur Jembatan"),("girder","1.6","Struktur Jembatan"),
("bearing","1.6","Struktur Jembatan"),("pembesian","1.5","Struktur Beton"),("tulangan","1.5","Struktur Beton"),
("bekisting","1.5","Struktur Beton"),("beton","1.5","Struktur Beton"),("galian","1.2","Pekerjaan Tanah"),
("timbunan","1.2","Pekerjaan Tanah"),("subgrade","1.2","Pekerjaan Tanah"),("agregat","1.4","Perkerasan"),
("hrs","1.4","Perkerasan"),("aspal","1.4","Perkerasan"),("prime coat","1.4","Perkerasan"),
("marka","1.7","Pelengkap Jalan"),("rambu","1.7","Pelengkap Jalan"),("guardrail","1.7","Pelengkap Jalan"),
("pengujian","1.8","K3 & Mutu"),("smk3","1.8","K3 & Mutu"),("keselamatan","1.8","K3 & Mutu"),
("hydroseeding","1.9","Lingkungan & Reklamasi")]

class BoqWbsMapper:
    def __init__(self,rules=None,ml_threshold=0.6):
        self.rules=list(rules or DEFAULT_RULES); self.ml_threshold=ml_threshold
    def rule_map(self,desc):
        d=str(desc).lower()
        for kw,code,name in self.rules:
            if kw.lower() in d: return code,name,kw
        return None
    def map_df(self,boq,desc_col="uraian",use_ml=True):
        if desc_col not in boq: raise ValueError(f"Kolom uraian tidak ditemukan: {desc_col}")
        out=boq.copy(); res=out[desc_col].apply(self.rule_map)
        out["wbs_code"]=res.apply(lambda x:x[0] if x else None)
        out["wbs_name"]=res.apply(lambda x:x[1] if x else None)
        out["kata_kunci"]=res.apply(lambda x:x[2] if x else None)
        out["metode"]=res.apply(lambda x:"RULE" if x else "NONE")
        out["confidence"]=res.apply(lambda x:1.0 if x else 0.0)
        out["status"]=res.apply(lambda x:"OK" if x else "UNMAPPED")
        if use_ml: self._ml_fallback(out,desc_col)
        return out
    def _ml_fallback(self,out,desc_col):
        train=out[out["metode"]=="RULE"]; todo=out[out["metode"]=="NONE"]
        if len(train)<10 or train["wbs_code"].nunique()<2 or todo.empty: return
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        model=make_pipeline(TfidfVectorizer(analyzer="char_wb",ngram_range=(2,4),lowercase=True),
          LogisticRegression(max_iter=1000,C=5))
        model.fit(train[desc_col].astype(str),train["wbs_code"])
        proba=model.predict_proba(todo[desc_col].astype(str)); names=dict(zip(train["wbs_code"],train["wbs_name"]))
        for i,idx in enumerate(todo.index):
            j=proba[i].argmax(); code,p=model.classes_[j],float(proba[i][j])
            out.at[idx,"confidence"]=round(p,3)
            if p>=self.ml_threshold:
                out.at[idx,"wbs_code"]=code; out.at[idx,"wbs_name"]=names[code]
                out.at[idx,"metode"]="ML"; out.at[idx,"status"]="REVIEW"
    @staticmethod
    def validate_boq(df):
        issues=[]
        for r in df.itertuples():
            if hasattr(r,"no") and (df["no"]==r.no).sum()>1: issues.append((r.no,"Nomor item duplikat"))
            if not str(getattr(r,"satuan","")).strip(): issues.append((getattr(r,"no",None),"Satuan kosong"))
            if getattr(r,"volume",0)<=0: issues.append((getattr(r,"no",None),"Volume <= 0"))
            if getattr(r,"status","OK")=="UNMAPPED": issues.append((getattr(r,"no",None),"Belum terpetakan ke WBS"))
            elif getattr(r,"status","OK")=="REVIEW": issues.append((getattr(r,"no",None),"Pemetaan ML - perlu review manusia"))
        return pd.DataFrame(issues,columns=["no","masalah"]).drop_duplicates()
    @staticmethod
    def export_wbs_table(df):
        d=df.copy(); d["jumlah"]=d["volume"]*d["harga_satuan"]
        d["wbs_code"]=d["wbs_code"].fillna("UNMAPPED"); d["wbs_name"]=d["wbs_name"].fillna("Belum terpetakan")
        g=d.groupby(["wbs_code","wbs_name"],as_index=False).agg(jumlah_item=("no","count"),nilai=("jumlah","sum"))
        total=g["nilai"].sum(); g["bobot"]=g["nilai"]/total if total else 0
        return g.sort_values("wbs_code").reset_index(drop=True)

def validate_boq(df): return BoqWbsMapper.validate_boq(df)
def export_wbs_table(df): return BoqWbsMapper.export_wbs_table(df)
