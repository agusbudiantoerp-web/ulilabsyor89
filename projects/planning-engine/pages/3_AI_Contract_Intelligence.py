from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from engine.contract_intelligence import analyse_contract, flatten_candidate_rows

st.set_page_config(page_title="AI Contract Intelligence v3.2", page_icon="⚖️", layout="wide")
st.title("⚖️ AI Contract Intelligence System — v3.2")
st.caption("VERSION 3.2 · Three-layer evidence-based contract review · Structured Obligations · Commercial Controls · Mapping Confidence · Deviation Indicators · Management Intelligence")
st.info("Modul baru ini bersifat tambahan. FIDIC Screening 8-book dan AI Contract Compliance v2 tetap dipertahankan.")

def extract_upload(upload: object) -> dict:
    suffix = Path(upload.name).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(upload.getvalue()))
        pages = [{"page": i + 1, "text": p.extract_text() or ""} for i, p in enumerate(reader.pages)]
        extracted = "\n".join(p["text"] for p in pages)
        if not extracted.strip():
            raise ValueError(f"{upload.name}: PDF tidak memiliki teks yang dapat diekstrak. Jalankan OCR terlebih dahulu untuk PDF hasil scan.")
        return {"name": upload.name, "pages": pages, "text": extracted, "source_type": "PDF"}
    if suffix == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(upload.getvalue()))
        blocks = []
        for i, paragraph in enumerate(doc.paragraphs, 1):
            if paragraph.text.strip():
                blocks.append({"source_location": f"Paragraph {i}", "text": paragraph.text})
        for table_index, table in enumerate(doc.tables, 1):
            for row_index, row in enumerate(table.rows, 1):
                value = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if value:
                    blocks.append({"source_location": f"Table {table_index}, row {row_index}", "text": value})
        return {"name": upload.name, "pages": blocks, "text": "\n".join(x["text"] for x in blocks), "source_type": "DOCX"}
    text = upload.getvalue().decode("utf-8", errors="replace")
    return {"name": upload.name, "text": text, "source_type": suffix.lstrip(".").upper()}

contracts = st.file_uploader(
    "1. Upload kontrak utama, addendum, Particular Conditions, dan lampiran",
    type=["pdf", "docx", "txt", "md"], accept_multiple_files=True, key="ci_contract_uploads")
references = st.file_uploader(
    "2. Upload referensi FIDIC atau standar pembanding yang Anda berhak gunakan",
    type=["pdf", "docx", "txt", "md"], accept_multiple_files=True, key="ci_reference_uploads")

with st.expander("Konfigurasi analisis", expanded=False):
    top_k = st.slider("Jumlah kandidat referensi per klausul", 3, 10, 5)
    min_score = st.slider("Ambang mapping untuk perbandingan (ranking aid)", 0.00, 0.60, 0.30, 0.01)
    st.caption("Skor ini hanya membantu mengurutkan hasil pencarian. Bukan persentase compliance, probabilitas risiko, atau penilaian hukum.")

if st.button("Jalankan Three-Layer Contract Intelligence", type="primary", disabled=not (contracts and references)):
    try:
        contract_docs = [extract_upload(f) for f in contracts]
        reference_docs = [extract_upload(f) for f in references]
        result = analyse_contract(contract_docs, reference_docs, top_k=top_k, min_candidate_score=min_score)
        st.session_state["contract_intelligence_v3"] = result
        st.success("Analisis selesai. Hasil tersimpan dalam sesi ini sebagai draf review yang wajib diverifikasi.")
    except Exception as exc:
        st.error(f"Analisis tidak dapat diselesaikan: {exc}")

result = st.session_state.get("contract_intelligence_v3")
if result:
    summary = result["summary"]
    st.markdown("## Layer 1 · Document Intelligence")
    a, b, c = st.columns(3)
    a.metric("Contract clauses / segments", summary["contract_clause_count"])
    b.metric("Reference clauses / segments", summary["reference_clause_count"])
    c.metric("Topics detected", len(summary["topic_counts"]))
    st.caption("Contract Intelligence v3.2 menambahkan ekstraksi kewajiban dan kontrol komersial berbasis bukti; tetap memisahkan mapping confidence, inherent risk, dan deviation indicators.")
    st.caption("PDF menggunakan nomor halaman; DOCX menggunakan nomor paragraf atau tabel; TXT/MD menggunakan lokasi halaman yang tidak tersedia.")
    st.markdown("## Layer 2 · Contract Intelligence")
    d, e, f = st.columns(3)
    d.metric("Reliable mappings", summary["reliable_mapping_count"])
    e.metric("No reliable mapping", summary["unmapped_count"])
    f.metric("Low mapping confidence", summary["low_confidence_count"])
    frame = pd.DataFrame([{
        "Contract document": r["contract_document"],
        "Clause": r["contract_clause"],
        "Heading": r["contract_heading"],
        "Source location": r["contract_location"],
        "Mapping status": r["mapping_status"],
        "Best retrieval score": r["best_retrieval_score"],
        "Mapping confidence": r["mapping_confidence"],
        "Mapping confidence score": r["mapping_confidence_score"],
        "Inherent risk": r["inherent_risk_score"],
        "Deviation indicators": r["deviation_indicator_score"],
        "Risk priority": r["risk_priority"],
        "Risk score (triage)": r["risk_score"],
        "Reviewer decision": r["reviewer_decision"],
        "Reviewer notes": r["reviewer_notes"],
    } for r in result["rows"]])
    edited = st.data_editor(
        frame, use_container_width=True, hide_index=True,
        column_config={
            "Reviewer decision": st.column_config.SelectboxColumn(
                options=["PENDING", "ACCEPTED", "DEVIATION", "ESCALATE", "NOT_APPLICABLE"]),
            "Reviewer notes": st.column_config.TextColumn(width="large"),
            "Best retrieval score": st.column_config.NumberColumn(format="%.4f"),
        },
        disabled=[c for c in frame.columns if c not in {"Reviewer decision", "Reviewer notes"}],
        key="contract_intelligence_editor")
    st.markdown("### Clause-by-clause evidence review")
    for index, row in enumerate(result["rows"], 1):
        title = f"{row['contract_document']} · {row['contract_clause']} {row['contract_heading']} · {row['risk_priority']} risk"
        with st.expander(title):
            st.markdown("**Contract evidence**")
            st.write(row["contract_evidence"])
            st.caption(f"Source: {row['contract_location']} · Extraction: {row['contract_extraction_quality']}")
            st.markdown("**Top reference candidates**")
            for rank, candidate in enumerate(row["top_reference_candidates"], 1):
                st.markdown(f"**{rank}. {candidate['reference_document']} · {candidate['reference_clause']} {candidate['reference_heading']}**")
                st.caption(
                    f"{candidate['reference_location']} · lexical={candidate['lexical_similarity']:.4f} · "
                    f"retrieval ranking={candidate['retrieval_rank_score']:.4f} · shared topics={', '.join(candidate['shared_topics']) or 'not detected'}"
                )
                st.write(candidate["reference_evidence"])
            st.markdown("**Structured obligation & commercial controls · v3.2**")
            controls = row.get("contract_controls", {})
            st.write("Parameter terdeteksi:", controls.get("parameters", {}) or "Tidak ada nilai yang terdeteksi dengan pola konservatif.")
            st.write("Pihak terdeteksi:", controls.get("parties_detected", []))
            st.write("Kalimat kewajiban/hak untuk diperiksa:")
            for evidence in controls.get("obligation_evidence", []):
                st.write("• " + evidence)
            if row.get("structured_control_differences"):
                st.warning("Ada perbedaan nilai atau nilai tidak terdeteksi pada salah satu sisi. Ini bukan kesimpulan deviasi hukum.")
                st.json(row["structured_control_differences"])
            st.caption("Review flags: " + (", ".join(row.get("review_flags", [])) or "None"))
            st.markdown("**Mapping confidence**")
            st.write(f"{row['mapping_confidence']} · {row['mapping_confidence_score']}/100 · {row['mapping_status']}")
            st.markdown("**Detected differences — heuristic signals, not legal conclusions**")
            if row["comparison_performed"]:
                st.json(row["comparison_signals"])
            else:
                st.warning("Perbandingan deviasi tidak dijalankan: mapping referensi belum cukup andal. Tidak ada kesimpulan deviasi dari kandidat lemah.")
            st.markdown("**Management Intelligence**")
            st.write(f"Risk triage: {row['risk_score']}/100 · {row['risk_priority']}")
            st.write(f"Inherent risk: {row['inherent_risk_score']} · Deviation indicator: {row['deviation_indicator_score']} · Basis: {row['risk_basis']}")
            for reason in row["risk_reasons"]:
                st.write("• " + reason)
            st.write("Potential impact areas:")
            for impact in row["potential_management_impacts"]:
                st.write("• " + impact)
            st.write("Suggested review actions:")
            for recommendation in row["management_recommendations"]:
                st.write("• " + recommendation)
    st.markdown("## Layer 3 · Management Intelligence")
    g, h, i = st.columns(3)
    g.metric("High risk triage", summary["high_risk_count"])
    h.metric("Clauses to escalate", sum(r["risk_priority"] == "HIGH" for r in result["rows"]))
    i.metric("Human review", "MANDATORY")
    st.caption("Risk score is an explainable triage indicator, not expected financial loss or risk probability. Cost, schedule and profitability impacts require project-specific data.")
    export_rows = []
    for index, row in enumerate(result["rows"]):
        export_rows.append({
            **{k: v for k, v in row.items() if k not in {"top_reference_candidates", "comparison_signals"}},
            "top_reference_candidates_json": json.dumps(row["top_reference_candidates"], ensure_ascii=False),
            "comparison_signals_json": json.dumps(row["comparison_signals"], ensure_ascii=False),
            "reviewer_decision": edited.iloc[index]["Reviewer decision"],
            "reviewer_notes": edited.iloc[index]["Reviewer notes"],
        })
    st.download_button(
        "Download Contract Intelligence Register (CSV)",
        pd.DataFrame(export_rows).to_csv(index=False).encode("utf-8-sig"),
        file_name="contract_intelligence_register_v3_2.csv", mime="text/csv")
    st.download_button(
        "Download Top Reference Candidates (CSV)",
        pd.DataFrame(flatten_candidate_rows(result)).to_csv(index=False).encode("utf-8-sig"),
        file_name="contract_reference_candidates_v3_2.csv", mime="text/csv")
    with st.expander("Analysis warnings and reviewer controls"):
        for warning in result["warnings"]:
            st.write("• " + warning)
else:
    st.markdown("### Workflow")
    st.write("Upload dokumen kontrak terlebih dahulu, kemudian upload referensi. Jalankan analisis untuk memperoleh struktur klausul, kandidat pembanding, mapping confidence, indikator deviasi hanya pada mapping andal, prioritas risiko, dan rekomendasi review.")
    st.markdown("### Output yang disiapkan")
    st.write("- Document register: nomor klausul, subklausul, halaman/lokasi dan kualitas ekstraksi.")
    st.write("- Clause mapping: beberapa kandidat referensi beserta bukti dan skor retrieval.")
    st.write("- Deviation register: indikator kewajiban, pihak, waktu, nilai, negasi dan pengecualian.")
    st.write("- Management review: prioritas risiko yang dapat dijelaskan, area dampak dan tindakan review.")
