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
from engine.contract_intelligence import flatten_candidate_rows
from engine.contract_intelligence_v33 import analyse_contract_v33, build_executive_report

st.set_page_config(page_title="AI Contract Intelligence v3.5", page_icon="⚖️", layout="wide")
st.title("⚖️ AI Contract Intelligence System — v3.5")
st.caption("VERSION 3.5 · Semantic Deviation Review · False Positive Calibration · Commercial Exposure · Cross-Clause Analysis · Executive Risk Report")
st.info("Peningkatan v3.5 bersifat additive. FIDIC Screening 8-book, AI Contract Compliance v2, dan engine v3.2 tetap dipertahankan.")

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

contracts = st.file_uploader("1. Upload kontrak utama, addendum, Particular Conditions, dan lampiran", type=["pdf","docx","txt","md"], accept_multiple_files=True, key="ci_contract_uploads")
references = st.file_uploader("2. Upload referensi FIDIC atau standar pembanding yang Anda berhak gunakan", type=["pdf","docx","txt","md"], accept_multiple_files=True, key="ci_reference_uploads")
st.markdown("### Project & commercial assumptions")
pcol, vcol, ccol = st.columns([2,2,1])
project_name = pcol.text_input("Nama proyek / kontrak", value="EPC Contract Review")
contract_value = vcol.number_input("Nilai kontrak (angka)", min_value=0.0, value=0.0, step=100000000.0, format="%.2f")
currency = ccol.selectbox("Mata uang", ["IDR","USD","EUR","AUD","SAR"])
with st.expander("Konfigurasi analisis", expanded=False):
    top_k = st.slider("Jumlah kandidat referensi per klausul",3,10,5)
    min_score = st.slider("Ambang mapping untuk perbandingan (ranking aid)",0.00,0.60,0.30,0.01)
    st.caption("Skor retrieval bukan persentase compliance, probabilitas risiko, atau penilaian hukum.")

if st.button("Jalankan AI Contract Intelligence v3.5", type="primary", disabled=not (contracts and references)):
    try:
        result = analyse_contract_v33(
            [extract_upload(f) for f in contracts],
            [extract_upload(f) for f in references],
            contract_value=contract_value if contract_value > 0 else None,
            currency=currency, top_k=top_k, min_candidate_score=min_score)
        result["project_name"] = project_name
        st.session_state["contract_intelligence_v35"] = result
        st.success("Analisis v3.5 selesai. Hasil adalah draf review yang wajib diverifikasi.")
    except Exception as exc:
        st.error(f"Analisis tidak dapat diselesaikan: {exc}")

result = st.session_state.get("contract_intelligence_v35")
if result:
    s=result["summary"]
    st.markdown("## Layer 1 · Document Intelligence")
    a,b,c=st.columns(3)
    a.metric("Contract segments",s["contract_clause_count"])
    b.metric("Reference segments",s["reference_clause_count"])
    c.metric("Topics detected",len(s["topic_counts"]))
    st.markdown("## Layer 2 · Semantic Contract Intelligence")
    d,e,f,g=st.columns(4)
    d.metric("Reliable mappings",s["reliable_mapping_count"])
    e.metric("No reliable mapping",s["unmapped_count"])
    f.metric("Material indicators",s["material_deviation_review_count"])
    g.metric("Wording-only signals",sum(r["semantic_deviation_review"]["status"]=="WORDING_OR_STRUCTURE_ONLY" for r in result["rows"]))
    frame=pd.DataFrame([{
        "Document":r["contract_document"],"Clause":r["contract_clause"],"Heading":r["contract_heading"],
        "Location":r["contract_location"],"Mapping":r["mapping_status"],"Confidence":r["mapping_confidence"],
        "Inherent risk":r["inherent_risk_score"],"Material deviation":r["deviation_indicator_score"],
        "Semantic status":r["semantic_deviation_review"]["status"],"Risk priority":r["risk_priority"],
        "Risk score":r["risk_score"],"Reviewer decision":r["reviewer_decision"],"Reviewer notes":r["reviewer_notes"]
    } for r in result["rows"]])
    edited=st.data_editor(frame,use_container_width=True,hide_index=True,column_config={
        "Reviewer decision":st.column_config.SelectboxColumn(options=["PENDING","ACCEPTED","DEVIATION","ESCALATE","NOT_APPLICABLE"]),
        "Reviewer notes":st.column_config.TextColumn(width="large")},
        disabled=[x for x in frame.columns if x not in {"Reviewer decision","Reviewer notes"}],key="contract_intelligence_v35_editor")
    st.markdown("### Clause-by-clause evidence review")
    for row in result["rows"]:
        with st.expander(f"{row['contract_clause']} · {row['contract_heading']} · {row['risk_priority']}"):
            st.markdown("**Contract evidence**")
            st.write(row["contract_evidence"])
            st.caption(f"Source: {row['contract_document']} · {row['contract_location']}")
            st.markdown("**Best reference candidates**")
            for n,cand in enumerate(row["top_reference_candidates"],1):
                st.markdown(f"{n}. **{cand['reference_clause']} {cand['reference_heading']}** — {cand['reference_document']}")
                st.caption(f"{cand['reference_location']} · lexical {cand['lexical_similarity']:.4f} · rank {cand['retrieval_rank_score']:.4f}")
                st.write(cand["reference_evidence"])
            sem=row["semantic_deviation_review"]
            st.markdown("**Semantic Deviation Review**")
            st.write(f"Status: {sem['status']}")
            st.write(sem["conclusion"])
            for x in sem["material_indicators"]: st.warning(x)
            for x in sem["wording_or_structure_indicators"]: st.info(x)
            st.markdown("**Commercial controls extracted**")
            st.json(row.get("contract_controls",{}).get("parameters",{}))
            st.markdown("**Calibrated risk**")
            st.write(f"Inherent {row['inherent_risk_score']} · Material deviation {row['deviation_indicator_score']} · Triage {row['risk_score']}/100 · {row['risk_priority']}")
            st.markdown("**Management recommendations**")
            for x in row["management_recommendations"]: st.write("• "+x)
    st.markdown("## Commercial Exposure Engine")
    exposure=result["commercial_exposure"]
    st.caption(exposure["note"])
    if exposure["items"]:
        st.dataframe(pd.DataFrame(exposure["items"]),use_container_width=True,hide_index=True)
    else:
        st.info("Belum ada nominal indikatif. Masukkan nilai kontrak dan pastikan persentase komersial terbaca eksplisit.")
    st.markdown("## Cross-Clause Risk Analysis")
    if result["cross_clause_issues"]:
        for issue in result["cross_clause_issues"]:
            with st.expander(issue["issue"]+" · "+ " / ".join(issue["clauses"])):
                st.write(issue["explanation"])
                st.caption("Interface review required — bukan kesimpulan bahwa kontrak mengandung konflik.")
    else:
        st.info("Belum ada pasangan antarklausul yang terdeteksi oleh rule set saat ini.")
    st.markdown("## Layer 3 · Executive Management Intelligence")
    hcol,mcol,xcol=st.columns(3)
    hcol.metric("High priority",s["high_risk_count"])
    mcol.metric("Medium priority",s["medium_risk_count"])
    xcol.metric("Cross-clause interfaces",s["cross_clause_issue_count"])
    report=build_executive_report(result, result.get("project_name","Contract Review"))
    st.download_button("Download Executive Contract Risk Report (Markdown)",report.encode("utf-8"),file_name="executive_contract_risk_report_v3_3.md",mime="text/markdown")
    rows=[]
    for i,row in enumerate(result["rows"]):
        rows.append({**{k:v for k,v in row.items() if k not in {"top_reference_candidates","comparison_signals"}},
            "semantic_review_json":json.dumps(row["semantic_deviation_review"],ensure_ascii=False),
            "top_reference_candidates_json":json.dumps(row["top_reference_candidates"],ensure_ascii=False),
            "comparison_signals_json":json.dumps(row["comparison_signals"],ensure_ascii=False),
            "reviewer_decision":edited.iloc[i]["Reviewer decision"],"reviewer_notes":edited.iloc[i]["Reviewer notes"]})
    st.download_button("Download Contract Intelligence Register (CSV)",pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),file_name="contract_intelligence_register_v3_3.csv",mime="text/csv")
    st.download_button("Download Reference Candidates (CSV)",pd.DataFrame(flatten_candidate_rows(result)).to_csv(index=False).encode("utf-8-sig"),file_name="contract_reference_candidates_v3_3.csv",mime="text/csv")
    with st.expander("Analysis warnings & reviewer controls"):
        for warning in result["warnings"]: st.write("• "+warning)
    st.caption("Semua hasil bersifat decision support. Nilai nominal adalah aritmetika indikatif, bukan expected loss. Validasi Contract Manager, Commercial/Finance, Project, dan Legal tetap wajib.")
else:
    st.markdown("### Workflow")
    st.write("Upload kontrak dan referensi berlisensi, masukkan nilai kontrak bila ingin estimasi nominal, lalu jalankan analisis.")
    st.write("- Semantic review memisahkan indikator material dari perbedaan wording/jumlah sinyal.")
    st.write("- False-positive calibration menghindari eskalasi hanya karena frekuensi kata atau mapping lemah.")
    st.write("- Commercial exposure mengalikan persentase eksplisit dengan nilai kontrak.")
    st.write("- Cross-clause analysis menandai antarmuka klausul untuk ditinjau.")
    st.write("- Executive report merangkum bukti, prioritas, eksposur indikatif, dan tindakan manajemen.")
