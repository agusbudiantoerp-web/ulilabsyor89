from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from engine.clause_compliance import compare_clauses

st.set_page_config(page_title="AI Contract Clause Compliance", page_icon="⚖️", layout="wide")
st.title("⚖️ AI Contract Clause Compliance & Deviation Analysis")
st.caption("Version 2.0 · Clause-level evidence comparison against user-supplied licensed references")
st.info("Halaman ini merupakan modul tambahan. FIDIC Screening 8-book yang lama tetap tersedia dan tidak diubah.")

def extract_upload(upload):
    suffix = Path(upload.name).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(upload.getvalue()))
        pages = [{"page": i + 1, "text": p.extract_text() or ""} for i, p in enumerate(reader.pages)]
        return {"name": upload.name, "priority": 0, "pages": pages,
                "text": "\n".join(p["text"] for p in pages)}
    if suffix == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(upload.getvalue()))
        text = "\n".join(p.text for p in doc.paragraphs)
    else:
        text = upload.getvalue().decode("utf-8", errors="replace")
    return {"name": upload.name, "priority": 0, "text": text}

contracts = st.file_uploader(
    "1. Upload kontrak, addendum, Particular Conditions, dan lampiran",
    type=["pdf", "docx", "txt", "md"], accept_multiple_files=True, key="v2_contract_uploads")
references = st.file_uploader(
    "2. Upload referensi FIDIC berlisensi yang akan menjadi pembanding",
    type=["pdf", "docx", "txt", "md"], accept_multiple_files=True, key="v2_reference_uploads")

with st.expander("Metode dan ambang kemiripan", expanded=False):
    st.write("Engine membagi dokumen menjadi bagian/klausul, lalu mencari pasangan referensi menggunakan TF-IDF. Skor adalah kemiripan tekstual, bukan probabilitas kepatuhan.")
    high = st.slider("Ambang close match", 0.10, 0.80, 0.30, 0.01)
    partial = st.slider("Ambang partial match", 0.01, high, 0.12, 0.01)
    st.caption("Ambang dapat disesuaikan. Perubahan ambang tidak mengubah teks sumber.")

if st.button("Jalankan Clause-by-Clause Analysis", type="primary",
             disabled=not (contracts and references)):
    try:
        contract_docs = [extract_upload(f) for f in contracts]
        reference_docs = [extract_upload(f) for f in references]
        result = compare_clauses(contract_docs, reference_docs,
                                 high_threshold=high, partial_threshold=partial)
        st.session_state["clause_compliance_v2"] = result
        st.success("Analisis selesai. Semua hasil berstatus draf untuk pemeriksaan manusia.")
    except Exception as exc:
        st.error(f"Analisis gagal: {exc}")

result = st.session_state.get("clause_compliance_v2")
if result:
    st.markdown("### Analysis summary")
    a, b, c, d = st.columns(4)
    a.metric("Contract segments", result["contract_clause_count"])
    b.metric("Reference segments", result["reference_clause_count"])
    c.metric("Close matches", result["status_counts"].get("CLOSE_MATCH_REVIEW", 0))
    d.metric("No close match", result["status_counts"].get("NO_CLOSE_MATCH_REVIEW", 0))
    frame = pd.DataFrame(result["rows"])
    st.markdown("### Clause comparison register")
    st.caption("Edit reviewer decision and notes directly. Similarity score is not a compliance score.")
    edited = st.data_editor(
        frame, use_container_width=True, hide_index=True,
        column_config={
            "similarity_score": st.column_config.ProgressColumn(
                "Text similarity", min_value=0.0, max_value=1.0, format="%.3f"),
            "reviewer_decision": st.column_config.SelectboxColumn(
                "Reviewer decision", options=["PENDING", "ACCEPTED", "DEVIATION", "ESCALATE", "NOT_APPLICABLE"]),
            "reviewer_notes": st.column_config.TextColumn("Reviewer notes", width="large"),
        },
        disabled=[c for c in frame.columns if c not in {"reviewer_decision", "reviewer_notes"}],
        key="clause_compliance_editor",
    )
    st.download_button(
        "Download clause review register (CSV)",
        edited.to_csv(index=False).encode("utf-8-sig"),
        file_name="ai_contract_clause_compliance_v2.csv", mime="text/csv")
    with st.expander("Method limitations and mandatory reviewer controls"):
        for item in result["limitations"]:
            st.write("• " + item)
    st.warning("Sebelum menyimpulkan deviasi, reviewer wajib membaca teks lengkap kedua dokumen, memastikan edisi FIDIC, Particular Conditions, urutan prioritas dokumen, hukum yang berlaku, dan dampak komersial. Jangan menganggap NO CLOSE MATCH sebagai klausul hilang.")
else:
    st.markdown("### Workflow")
    st.write("Upload kontrak terlebih dahulu, kemudian referensi pembanding. Jalankan analisis untuk mendapatkan pasangan klausul, lokasi sumber, tingkat kemiripan, prioritas risiko, dan register review.")
