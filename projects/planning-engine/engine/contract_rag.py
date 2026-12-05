from __future__ import annotations
import re
BULAN={"januari":1,"februari":2,"maret":3,"april":4,"mei":5,"juni":6,"juli":7,"agustus":8,
"september":9,"oktober":10,"november":11,"desember":12,"january":1,"february":2,"march":3,
"may":5,"june":6,"july":7,"august":8,"october":10,"december":12}
CLAUSE_RE=re.compile(r"^\s*((?:Pasal|Klausul|Clause)\s+\d+[\w\.]*|\d+(?:\.\d+)+)\s*[:\-–]?\s*(.*)$",re.I)
DATE_RE=re.compile(r"\b(\d{1,2})\s+("+ "|".join(BULAN) + r")\s+(\d{4})\b",re.I)
DUR_RE=re.compile(r"\b(\d+)\s*(?:\([^)]*\)\s*)?(hari|days?)\s*(kalender|kerja|calendar|working)?",re.I)
def extract_dates(text):
    return [f"{int(y):04d}-{BULAN[m.lower()]:02d}-{int(d):02d}" for d,m,y in DATE_RE.findall(text)]
def extract_durations(text): return [f"{n} {u} {k}".strip() for n,u,k in DUR_RE.findall(text)]
class ContractIndex:
    def __init__(self): self.chunks=[]; self._vec=None; self._mat=None
    def add_document(self,name,text,priority=0):
        before=len(self.chunks)
        cur=None
        for line in text.splitlines():
            m=CLAUSE_RE.match(line)
            if m:
                if cur: self.chunks.append(cur)
                cur=dict(doc=name,clause=m.group(1).strip(),text=m.group(2).strip(),priority=priority)
            elif cur and line.strip(): cur["text"]+=" "+line.strip()
        if cur: self.chunks.append(cur)
        # Contracts without explicit numbered headings are still indexable.
        # Use clearly labelled automatic sections rather than inventing clause numbers.
        if len(self.chunks)==before and text.strip():
            clean=re.sub(r"\\s+"," ",text).strip()
            width=1800
            parts=[clean[i:i+width] for i in range(0,len(clean),width)]
            for i,part in enumerate(parts,1):
                self.chunks.append(dict(doc=name,clause=f"Section {i} (auto chunk; no clause heading)",text=part,priority=priority))
        self._vec=None; return self
    def build(self):
        if not self.chunks: raise ValueError("Tidak ditemukan struktur klausul. Gunakan heading Pasal/Klausul/Clause.")
        from sklearn.feature_extraction.text import TfidfVectorizer
        self._vec=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,lowercase=True)
        self._mat=self._vec.fit_transform([c["clause"]+" "+c["text"] for c in self.chunks]); return self
    def search(self,query,k=5):
        if self._vec is None: self.build()
        from sklearn.metrics.pairwise import cosine_similarity
        s=cosine_similarity(self._vec.transform([query]),self._mat).ravel()
        idx=s.argsort()[::-1][:k]
        return [dict(self.chunks[i],score=round(float(s[i]),3),tanggal=extract_dates(self.chunks[i]["text"]),
          durasi=extract_durations(self.chunks[i]["text"])) for i in idx if s[i]>0]
    def milestone_report(self,query,k=5):
        hits=self.search(query,k); by_clause={}
        for h in hits: by_clause.setdefault(h["clause"],[]).append(h)
        warnings=[]
        for cl,hs in by_clause.items():
            if len({h["doc"] for h in hs})>1:
                top=max(hs,key=lambda h:h["priority"])
                warnings.append(f"Klausul {cl} muncul di beberapa dokumen; yang mengikat: {top['doc']} (prioritas tertinggi).")
        binding=[max(hs,key=lambda h:h["priority"]) for hs in by_clause.values()]
        return dict(query=query,hits=hits,binding=binding,warnings=warnings,needs_human_review=True,
          sitasi=[f"{h['doc']} - Klausul {h['clause']}" for h in binding])
    @staticmethod
    def build_llm_prompt(report):
        ctx="\n".join(f"[{h['doc']} | Klausul {h['clause']}] {h['text']}" for h in report["binding"])
        return ("Jawab HANYA dari kutipan di bawah. Cantumkan dokumen dan nomor klausul untuk setiap klaim. "
          "Bila ada addendum, dahulukan addendum. Jika tidak ada dasarnya, katakan tidak ditemukan.\n\n"
          f"KUTIPAN:\n{ctx}\n\nPERTANYAAN: {report['query']}")
