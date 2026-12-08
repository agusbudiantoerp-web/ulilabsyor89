"""
DS - Document Search & Analytics
Replika: Options | Export | Settings ; Search Criteria (keyword, "?" help) ; Securities/Lists ; Sort (Recommended) ; All Dates ;
Document Types (Annual Report...) ; Annotations ; Pages ; More Filters ; Alert ; Clear ; "Select document(s) to: ASKB Ask a Question | Download" ;
tab Documents | Trends ; Show Details ; daftar dokumen (Title, Document Type / Provider, Pgs, Date).

Pustaka dokumen LOKAL: unggah PDF (laporan tahunan dll) atau tarik dari URL / SEC EDGAR. Pencarian = BM25 per halaman.
ASKB: retrieval BM25 + (opsional) LLM Claude bila ANTHROPIC_API_KEY ada; tanpa itu -> jawaban ekstraktif (kutipan halaman).
"""
from __future__ import annotations
import datetime as dt, io, json, math, os, re, uuid
from collections import Counter
import numpy as np, pandas as pd, requests
from .core import DATA_DIR, UA, load_json, save_json, warn

LIB = os.path.join(DATA_DIR, "documents"); os.makedirs(LIB, exist_ok=True)
DOC_TYPES = ["Annual Report", "Sustainability Report", "Financial Statement", "Prospectus", "Presentation", "Press Release",
             "Research Report", "Regulatory Filing", "Other"]
SORTS = ["Recommended", "Newest", "Oldest", "Most Pages", "Title"]
STOP = set("the of and to in a for on is as by at with from that this be are or an it its was were has have had which not".split())

# ----------------------------------------------------------------------------- pustaka
def _meta() -> list[dict]: return load_json("documents.json", [])
def _save(m): save_json("documents.json", m)

def extract_pages(data: bytes) -> list[str]:
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data)); return [(p.extract_text() or "") for p in r.pages]
    except Exception as e:
        warn(f"PDF extract: {e}"); return []

def add_document(data: bytes, title: str, doc_type="Annual Report", provider="User upload", date: dt.date | None = None,
                 security="", tags: list[str] | None = None, filename=None) -> dict:
    did = uuid.uuid4().hex[:10]; pages = extract_pages(data)
    path = os.path.join(LIB, f"{did}.pdf"); open(path, "wb").write(data)
    json.dump(pages, open(os.path.join(LIB, f"{did}.pages.json"), "w"), ensure_ascii=False)
    m = dict(id=did, title=title, type=doc_type, provider=provider, date=str(date or dt.date.today()), pages=len(pages), path=path,
             security=security.upper(), tags=tags or [], filename=filename or title)
    all_ = _meta(); all_.append(m); _save(all_); return m

def add_from_url(url, title, **kw) -> dict | None:
    try:
        r = requests.get(url, headers=UA, timeout=60); r.raise_for_status(); return add_document(r.content, title, **kw)
    except Exception as e:
        warn(f"download {url}: {e}"); return None

def delete_document(did):
    _save([m for m in _meta() if m["id"] != did])
    for ext in (".pdf", ".pages.json"):
        try: os.remove(os.path.join(LIB, did + ext))
        except Exception: pass

def pages_of(did) -> list[str]:
    try: return json.load(open(os.path.join(LIB, f"{did}.pages.json")))
    except Exception: return []

def list_documents(security: str | None = None, types: list[str] | None = None, date_from=None, date_to=None, min_pages=None,
                   max_pages=None, tags: list[str] | None = None, only_annotated=False, sort="Recommended") -> pd.DataFrame:
    df = pd.DataFrame(_meta())
    if df.empty: return pd.DataFrame(columns=["id", "title", "type", "provider", "pages", "date", "security", "tags"])
    df["date"] = pd.to_datetime(df["date"])
    if security:
        code = re.split(r"[ .]", security.upper().strip())[0]
        df = df[df["security"].str.contains(code, na=False) | (df["security"] == "")]
    if types: df = df[df["type"].isin(types)]
    if date_from: df = df[df["date"] >= pd.Timestamp(date_from)]
    if date_to: df = df[df["date"] <= pd.Timestamp(date_to)]
    if min_pages: df = df[df["pages"] >= min_pages]
    if max_pages: df = df[df["pages"] <= max_pages]
    if tags: df = df[df["tags"].apply(lambda t: any(x in t for x in tags))]
    if only_annotated:
        ids = {a["doc_id"] for a in list_annotations()}; df = df[df["id"].isin(ids)]
    if sort in ("Recommended", "Newest"): df = df.sort_values("date", ascending=False)
    elif sort == "Oldest": df = df.sort_values("date")
    elif sort == "Most Pages": df = df.sort_values("pages", ascending=False)
    else: df = df.sort_values("title")
    return df.reset_index(drop=True)

# ----------------------------------------------------------------------------- query parser + BM25
def tokenize(t: str) -> list[str]: return [w for w in re.findall(r"[a-z0-9\u00c0-\u024f]+", t.lower()) if w not in STOP and len(w) > 1]

def parse_query(q: str):
    """Mendukung "frasa persis", OR, -kata (NOT). Return (must_terms, phrases, any_terms, not_terms)."""
    phrases = re.findall(r'"([^"]+)"', q); rest = re.sub(r'"[^"]+"', " ", q)
    toks = rest.split(); nots = [t[1:].lower() for t in toks if t.startswith("-") and len(t) > 1]
    toks = [t for t in toks if not t.startswith("-")]; anyt, must = [], []
    for i, t in enumerate(toks):
        if t.upper() == "OR": continue
        if (i + 1 < len(toks) and toks[i + 1].upper() == "OR") or (i > 0 and toks[i - 1].upper() == "OR"): anyt += tokenize(t)
        else: must += tokenize(t)
    return must, [p.lower() for p in phrases], anyt, nots

def _snippet(text, terms, width=220):
    low = text.lower(); pos = min([low.find(t) for t in terms if low.find(t) >= 0] or [0])
    s = text[max(0, pos - width // 2): pos + width].replace("\n", " ")
    for t in sorted(set(terms), key=len, reverse=True): s = re.sub(f"(?i)({re.escape(t)})", r"**\1**", s)
    return s.strip()

def search(query: str, docs: pd.DataFrame, top=50, k1=1.5, b=0.75, match_any=False) -> pd.DataFrame:
    must, phrases, anyt, nots = parse_query(query)
    if match_any: anyt, must = anyt + must, []
    terms = must + anyt + [w for p in phrases for w in tokenize(p)]
    if not terms or docs is None or docs.empty: return pd.DataFrame()
    corpus = []
    for _, d in docs.iterrows():
        for i, txt in enumerate(pages_of(d["id"])): corpus.append((d, i + 1, txt))
    if not corpus: return pd.DataFrame()
    toks = [Counter(tokenize(c[2])) for c in corpus]; lens = np.array([sum(c.values()) for c in toks], float); avg = lens.mean() or 1
    df_ = Counter(); [df_.update(set(c)) for c in toks]; N = len(corpus); rows = []
    for (d, pg, txt), tf, ln in zip(corpus, toks, lens):
        low = txt.lower()
        if any(re.search(rf"\b{re.escape(n)}\b", low) for n in nots): continue
        if any(p not in low for p in phrases): continue
        if must and not all(tf.get(t, 0) for t in must): continue
        if anyt and not any(tf.get(t, 0) for t in anyt): continue
        sc = sum(math.log(1 + (N - df_[t] + .5) / (df_[t] + .5)) * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * ln / avg)) for t in terms if tf.get(t))
        if sc > 0: rows.append(dict(doc_id=d["id"], title=d["title"], type=d["type"], date=d["date"], page=pg, score=round(sc, 3), snippet=_snippet(txt, terms)))
    return pd.DataFrame(rows).sort_values("score", ascending=False).head(top).reset_index(drop=True) if rows else pd.DataFrame()

# ----------------------------------------------------------------------------- Trends
def trends(terms: list[str], docs: pd.DataFrame) -> pd.DataFrame:
    """Frekuensi kata per 10.000 kata, per dokumen (diurutkan menurut tanggal)."""
    rows = []
    for _, d in docs.sort_values("date").iterrows():
        text = " ".join(pages_of(d["id"])).lower(); n = max(len(text.split()), 1)
        r = {"date": d["date"], "title": d["title"]}
        for t in terms: r[t] = text.count(t.lower()) / n * 10000
        rows.append(r)
    return pd.DataFrame(rows)

# ----------------------------------------------------------------------------- anotasi, alert
def list_annotations(): return load_json("ds_annotations.json", [])
def add_annotation(doc_id, page, text, note=""):
    a = list_annotations(); a.append(dict(doc_id=doc_id, page=page, text=text, note=note, ts=str(dt.datetime.now()))); save_json("ds_annotations.json", a)
def list_alerts(): return load_json("ds_alerts.json", [])
def add_alert(query, security=""): a = list_alerts(); a.append(dict(query=query, security=security, last_count=0, created=str(dt.date.today()))); save_json("ds_alerts.json", a)
def delete_alert(i): a = list_alerts(); a.pop(i); save_json("ds_alerts.json", a)
def check_alerts() -> list[dict]:
    a = list_alerts(); out = []
    for x in a:
        n = len(search(x["query"], list_documents(security=x["security"] or None)))
        if n > x["last_count"]: out.append(dict(query=x["query"], new_hits=n - x["last_count"]))
        x["last_count"] = n
    save_json("ds_alerts.json", a); return out

# ----------------------------------------------------------------------------- ASKB
def ask(question: str, docs: pd.DataFrame, k=5, use_llm=True) -> dict:
    hits = search(" ".join(tokenize(question)), docs, top=k, match_any=True) if question.strip() else pd.DataFrame()
    if hits.empty: return dict(answer="Tidak ada bagian dokumen yang relevan ditemukan.", passages=hits)
    ctx = []
    for _, h in hits.iterrows():
        ctx.append(f"[{h['title']} p.{h['page']}]\n{pages_of(h['doc_id'])[h['page'] - 1][:2500]}")
    key = os.environ.get("ANTHROPIC_API_KEY")
    if use_llm and key:
        try:
            import anthropic
            msg = anthropic.Anthropic(api_key=key).messages.create(
                model=os.environ.get("ASKB_MODEL", "claude-sonnet-4-6"), max_tokens=900,
                messages=[{"role": "user", "content": "Jawab pertanyaan HANYA dari kutipan dokumen berikut; sebutkan [judul p.halaman]. "
                           "Jika tidak ada jawabannya, katakan tidak ditemukan.\n\n" + "\n\n".join(ctx) + f"\n\nPertanyaan: {question}"}])
            return dict(answer=msg.content[0].text, passages=hits)
        except Exception as e: warn(f"ASKB LLM: {e}")
    return dict(answer="(Mode ekstraktif - set ANTHROPIC_API_KEY untuk jawaban LLM)\n\n" + "\n\n".join(f"• {h['snippet']}  — *{h['title']} p.{h['page']}*" for _, h in hits.iterrows()), passages=hits)

# ----------------------------------------------------------------------------- sumber eksternal
def edgar_search(query: str, forms="10-K", ticker_or_cik="", email="research@example.com", size=20) -> pd.DataFrame:
    """SEC EDGAR full-text search (saham AS). Ganti email dengan milik Anda sesuai kebijakan SEC."""
    try:
        r = requests.get("https://efts.sec.gov/LATEST/search-index", params=dict(q=query, forms=forms, ciks=ticker_or_cik), timeout=30,
                         headers={"User-Agent": f"BBG-Lite {email}"}); r.raise_for_status()
        hits = r.json()["hits"]["hits"]
        return pd.DataFrame([dict(title=h["_source"].get("display_names", [""])[0], form=h["_source"].get("form"), filed=h["_source"].get("file_date"),
                                  url="https://www.sec.gov/Archives/edgar/data/%s/%s" % (h["_source"]["ciks"][0].lstrip("0"), h["_id"].replace(":", "/")))
                             for h in hits[:size]])
    except Exception as e:
        warn(f"EDGAR: {e}"); return pd.DataFrame()

IR_LINKS = {
 "BBCA": ("Bank Central Asia", "https://www.bca.co.id/en/tentang-bca/hubungan-investor/laporan-tahunan"),
 "BBRI": ("Bank Rakyat Indonesia", "https://bri.co.id/laporan-tahunan"), "BMRI": ("Bank Mandiri", "https://bankmandiri.co.id/en/annual-report"),
 "BBNI": ("Bank Negara Indonesia", "https://www.bni.co.id/en-us/investor-relations/annual-report"),
}
def idx_report_links(ticker: str) -> list[tuple[str, str]]:
    code = ticker.split(".")[0].upper()
    out = [("IDX - Company profile & laporan keuangan", f"https://www.idx.co.id/en/listed-companies/company-profiles/{code}"),
           ("IDX - Financial statements", "https://www.idx.co.id/en/listed-companies/financial-statements-annual-report"),
           ("OJK - Publikasi laporan bank", "https://www.ojk.go.id/id/kanal/perbankan/data-dan-statistik/laporan-keuangan-perbankan/Default.aspx")]
    if code in IR_LINKS: out.insert(0, (f"Investor Relations {IR_LINKS[code][0]}", IR_LINKS[code][1]))
    return out