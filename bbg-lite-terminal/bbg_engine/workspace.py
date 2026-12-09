"""Optional permanent PostgreSQL workspace. No local/ephemeral fallback is misrepresented as permanent."""
from __future__ import annotations
import hashlib, json, os
from datetime import datetime, timezone
from collections.abc import Mapping
import ast

def database_url():
    """Resolve a PostgreSQL URL from env or Streamlit secrets without stringifying a section."""
    url = os.environ.get("DATABASE_URL")
    if url:
        return str(url).strip()
    try:
        import streamlit as st
        for key in ("database", "DATABASE_URL"):
            value = st.secrets.get(key)
            if isinstance(value, Mapping):
                value = value.get("url")
            elif isinstance(value, str):
                candidate = value.strip()
                # Recover safely if a section was accidentally pasted as a Python-dict string.
                if candidate.startswith("{") and candidate.endswith("}"):
                    try:
                        parsed = ast.literal_eval(candidate)
                        if isinstance(parsed, Mapping):
                            value = parsed.get("url")
                    except (ValueError, SyntaxError):
                        pass
            if value:
                resolved = str(value).strip()
                if resolved.startswith(("postgresql://", "postgres://")):
                    return resolved
                # Return malformed values unchanged so the caller can display a useful config error.
                return resolved
    except Exception:
        pass
    return None

def connect():
    url = database_url()
    if not url: return None
    import psycopg
    return psycopg.connect(url, connect_timeout=8)

def init_schema():
    conn = connect()
    if conn is None: return False
    statements = [
      """CREATE TABLE IF NOT EXISTS bbg_lite.watchlist (ticker TEXT PRIMARY KEY, note TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
      """CREATE TABLE IF NOT EXISTS bbg_lite.thesis (id BIGSERIAL PRIMARY KEY, ticker TEXT NOT NULL, title TEXT NOT NULL, thesis TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'DRAFT', created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
      """CREATE TABLE IF NOT EXISTS bbg_lite.analysis (id BIGSERIAL PRIMARY KEY, ticker TEXT NOT NULL, module TEXT NOT NULL, classification TEXT NOT NULL, payload JSONB NOT NULL, model_version TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
      """CREATE TABLE IF NOT EXISTS bbg_lite.documents (id BIGSERIAL PRIMARY KEY, ticker TEXT, filename TEXT NOT NULL, content_type TEXT NOT NULL, sha256 TEXT NOT NULL, content BYTEA NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
      """CREATE TABLE IF NOT EXISTS bbg_lite.audit (id BIGSERIAL PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL, entity TEXT NOT NULL, details JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
      """CREATE TABLE IF NOT EXISTS bbg_lite.model_versions (id BIGSERIAL PRIMARY KEY, model_name TEXT NOT NULL, version_hash TEXT NOT NULL, config JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(model_name, version_hash))"""
    ]
    with conn:
        with conn.cursor() as cur:
            for sql in statements: cur.execute(sql)
    conn.close()
    return True

def _audit(cur, action, entity, details):
    cur.execute("INSERT INTO bbg_lite.audit(actor, action, entity, details) VALUES (%s,%s,%s,%s::jsonb)",
                ("streamlit-user", action, entity, json.dumps(details, default=str)))

def add_watchlist(ticker, note=""):
    conn = connect()
    if conn is None: return False
    with conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO bbg_lite.watchlist(ticker,note) VALUES(%s,%s) ON CONFLICT(ticker) DO UPDATE SET note=EXCLUDED.note", (ticker.upper(), note))
            _audit(cur, "UPSERT", "watchlist", {"ticker": ticker.upper()})
    conn.close(); return True

def list_watchlist():
    conn = connect()
    if conn is None: return []
    with conn.cursor() as cur: cur.execute("SELECT ticker,note,created_at FROM bbg_lite.watchlist ORDER BY ticker"); rows=cur.fetchall()
    conn.close(); return rows

def add_thesis(ticker, title, thesis, status="DRAFT"):
    conn = connect()
    if conn is None: return False
    with conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO bbg_lite.thesis(ticker,title,thesis,status) VALUES(%s,%s,%s,%s)", (ticker.upper(),title,thesis,status))
            _audit(cur, "CREATE", "investment_thesis", {"ticker":ticker.upper(),"title":title,"status":status})
    conn.close(); return True

def list_thesis():
    conn=connect()
    if conn is None:return []
    with conn.cursor() as cur:cur.execute("SELECT id,ticker,title,status,created_at FROM bbg_lite.thesis ORDER BY created_at DESC"); rows=cur.fetchall()
    conn.close();return rows

def save_document(ticker, filename, content_type, content):
    conn=connect()
    if conn is None:return False
    digest=hashlib.sha256(content).hexdigest()
    with conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO bbg_lite.documents(ticker,filename,content_type,sha256,content) VALUES(%s,%s,%s,%s,%s)", (ticker.upper() if ticker else None,filename,content_type,digest,content))
            _audit(cur,"UPLOAD","document",{"ticker":ticker,"filename":filename,"sha256":digest,"bytes":len(content)})
    conn.close();return True

def save_analysis(ticker,module,classification,payload,model_version="v1"):
    conn=connect()
    if conn is None:return False
    with conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO bbg_lite.analysis(ticker,module,classification,payload,model_version) VALUES(%s,%s,%s,%s::jsonb,%s)",(ticker.upper(),module,classification,json.dumps(payload,default=str),model_version))
            _audit(cur,"SAVE","analysis",{"ticker":ticker.upper(),"module":module,"model_version":model_version})
    conn.close();return True

def register_model(model_name, config):
    conn=connect()
    if conn is None:return None
    canonical=json.dumps(config,sort_keys=True,default=str)
    digest=hashlib.sha256(canonical.encode()).hexdigest()[:16]
    with conn:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO bbg_lite.model_versions(model_name,version_hash,config) VALUES(%s,%s,%s::jsonb) ON CONFLICT(model_name,version_hash) DO NOTHING",(model_name,digest,canonical))
            _audit(cur,"REGISTER","model_version",{"model_name":model_name,"version_hash":digest})
    conn.close();return digest

def recent_audit(limit=100):
    conn=connect()
    if conn is None:return []
    with conn.cursor() as cur:cur.execute("SELECT actor,action,entity,details,created_at FROM bbg_lite.audit ORDER BY id DESC LIMIT %s",(int(limit),));rows=cur.fetchall()
    conn.close();return rows

def list_documents(limit=100):
    conn=connect()
    if conn is None:return []
    with conn.cursor() as cur:
        cur.execute("SELECT id,ticker,filename,content_type,sha256,octet_length(content),created_at FROM bbg_lite.documents ORDER BY id DESC LIMIT %s",(int(limit),))
        rows=cur.fetchall()
    conn.close();return rows

def list_analyses(limit=100):
    conn=connect()
    if conn is None:return []
    with conn.cursor() as cur:
        cur.execute("SELECT id,ticker,module,classification,model_version,created_at FROM bbg_lite.analysis ORDER BY id DESC LIMIT %s",(int(limit),))
        rows=cur.fetchall()
    conn.close();return rows

def list_model_versions(limit=100):
    conn=connect()
    if conn is None:return []
    with conn.cursor() as cur:
        cur.execute("SELECT model_name,version_hash,config,created_at FROM bbg_lite.model_versions ORDER BY id DESC LIMIT %s",(int(limit),))
        rows=cur.fetchall()
    conn.close();return rows

def get_document(document_id):
    conn=connect()
    if conn is None:return None
    with conn.cursor() as cur:
        cur.execute("SELECT filename,content_type,content FROM bbg_lite.documents WHERE id=%s",(int(document_id),))
        row=cur.fetchone()
    conn.close();return row
