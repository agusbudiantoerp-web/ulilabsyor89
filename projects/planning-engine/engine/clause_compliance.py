from __future__ import annotations

"""Evidence-led clause comparison against user-supplied licensed references.

Similarity scores are retrieval signals, not legal conclusions or proof of compliance.
The engine deliberately avoids reproducing reference text in exports.
"""
import re
from typing import Iterable

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

HEADING_RE = re.compile(
    r"^\s*((?:pasal|klausul|clause|section|article)\s+[\w.-]+|\d+(?:\.\d+){1,5})\s*[.):-]?\s*(.*)$",
    re.IGNORECASE,
)
RISK_TERMS = {
    "HIGH": ["liability", "indemnity", "termination", "liquidated damages", "delay damages",
             "extension of time", "eot", "payment", "performance guarantee", "jaminan", "denda",
             "pemutusan", "ganti rugi", "perpanjangan waktu", "pembayaran"],
    "MEDIUM": ["variation", "change order", "insurance", "defect", "warranty", "dispute",
               "arbitration", "variation", "perubahan", "asuransi", "cacat", "sengketa"],
}

def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()

def segment_clauses(documents: list[dict]) -> list[dict]:
    """Segment documents by numbered headings; preserve supplied page/location metadata."""
    output = []
    for doc in documents:
        name = doc.get("name", "document")
        priority = int(doc.get("priority", 0))
        pages = doc.get("pages")
        units = pages if pages else [{"page": None, "text": doc.get("text", "")}]
        for unit in units:
            page = unit.get("page")
            text = unit.get("text", "")
            current = None
            for line in text.splitlines():
                match = HEADING_RE.match(line)
                if match:
                    if current and len(current["text"]) >= 30:
                        output.append(current)
                    current = {
                        "document": name, "clause": match.group(1).strip(),
                        "heading": match.group(2).strip(), "text": match.group(2).strip(),
                        "page": page, "priority": priority,
                    }
                elif current and line.strip():
                    current["text"] += " " + line.strip()
            if current and len(current["text"]) >= 30:
                output.append(current)
            if not any(x["document"] == name and x.get("page") == page for x in output) and text.strip():
                # Do not fabricate clause numbers when a document has no detectable headings.
                clean = _normalise(text)
                width = 1400
                for index, start in enumerate(range(0, len(clean), width), 1):
                    output.append({
                        "document": name, "clause": f"Unnumbered section {index}",
                        "heading": "Automatic text segment", "text": clean[start:start + width],
                        "page": page, "priority": priority,
                    })
    return [x for x in output if len(_normalise(x["text"])) >= 30]

def _risk(text: str) -> str:
    low = text.lower()
    if any(term in low for term in RISK_TERMS["HIGH"]):
        return "HIGH"
    if any(term in low for term in RISK_TERMS["MEDIUM"]):
        return "MEDIUM"
    return "STANDARD"

def compare_clauses(contract_documents: list[dict], reference_documents: list[dict],
                    high_threshold: float = 0.30, partial_threshold: float = 0.12) -> dict:
    if not contract_documents:
        raise ValueError("Unggah minimal satu dokumen kontrak.")
    if not reference_documents:
        raise ValueError("Unggah minimal satu referensi berlisensi untuk perbandingan.")
    contract_clauses = segment_clauses(contract_documents)
    reference_clauses = segment_clauses(reference_documents)
    if not contract_clauses:
        raise ValueError("Teks kontrak tidak cukup untuk dibagi menjadi bagian analisis.")
    if not reference_clauses:
        raise ValueError("Teks referensi tidak cukup untuk dibagi menjadi bagian analisis.")

    corpus = [x["text"] for x in contract_clauses + reference_clauses]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                                 strip_accents="unicode", stop_words=None)
    matrix = vectorizer.fit_transform(corpus)
    n_contract = len(contract_clauses)
    similarities = cosine_similarity(matrix[:n_contract], matrix[n_contract:])
    rows = []
    for i, clause in enumerate(contract_clauses):
        order = similarities[i].argsort()[::-1]
        best_index = int(order[0])
        score = float(similarities[i, best_index])
        reference = reference_clauses[best_index]
        if score >= high_threshold:
            status = "CLOSE_MATCH_REVIEW"
            explanation = "Ditemukan referensi dengan kemiripan tekstual relatif tinggi; periksa perbedaan kewajiban dan efek hukumnya."
        elif score >= partial_threshold:
            status = "PARTIAL_MATCH_REVIEW"
            explanation = "Ada kemiripan terbatas; periksa apakah unsur kewajiban, syarat, batas waktu, dan remedy berbeda."
        else:
            status = "NO_CLOSE_MATCH_REVIEW"
            explanation = "Tidak ditemukan pasangan tekstual yang dekat; ini bukan bukti klausul hilang atau tidak patuh."
        location = f"page {clause['page']}" if clause.get("page") else "page not available"
        ref_location = f"page {reference['page']}" if reference.get("page") else "page not available"
        rows.append({
            "contract_document": clause["document"],
            "contract_clause": clause["clause"],
            "contract_heading": clause["heading"],
            "contract_location": location,
            "reference_document": reference["document"],
            "reference_clause": reference["clause"],
            "reference_location": ref_location,
            "similarity_score": round(score, 3),
            "review_status": status,
            "risk_priority": _risk(clause["text"]),
            "review_guidance": explanation,
            "reviewer_decision": "PENDING",
            "reviewer_notes": "",
            "contract_evidence": _normalise(clause["text"])[:900],
        })
    rows.sort(key=lambda x: ({"HIGH": 0, "MEDIUM": 1, "STANDARD": 2}[x["risk_priority"]],
                             x["similarity_score"]))
    counts = {}
    for row in rows:
        counts[row["review_status"]] = counts.get(row["review_status"], 0) + 1
    return {
        "rows": rows, "contract_clause_count": len(contract_clauses),
        "reference_clause_count": len(reference_clauses), "status_counts": counts,
        "needs_human_review": True,
        "limitations": [
            "Similarity is a lexical retrieval aid, not semantic or legal interpretation.",
            "NO_CLOSE_MATCH_REVIEW does not prove a clause is absent; wording, structure, translation and edition may differ.",
            "A close match does not establish equivalent legal effect. Compare parties, conditions, time bars, caps, exceptions, remedies and Particular Conditions.",
            "Only compare against reference material that the user is licensed and permitted to process.",
            "PDF page numbers are preserved where extractable; DOCX/TXT/MD locations may be unavailable.",
            "The tool does not certify FIDIC compliance and does not provide a legal opinion."
        ],
    }
