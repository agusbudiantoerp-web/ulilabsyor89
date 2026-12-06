from __future__ import annotations

"""Three-layer, evidence-led contract intelligence.

Layer 1: document extraction, clause segmentation and source locations.
Layer 2: multi-candidate clause retrieval plus transparent obligation/difference signals.
Layer 3: explainable risk prioritisation and management review prompts.

This module is decision support, not legal advice or FIDIC certification.
It does not infer that a clause is absent merely because retrieval is weak.
"""
import re
from collections import Counter
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

HEADING_PATTERNS = [
    re.compile(r"^\s*(?:sub[\s-]*clause|clause|klausul|pasal|article|section)\s+(\d+(?:\.\d+){0,5}[A-Za-z]?)\s*[:.)\-–]?\s*(.*?)\s*$", re.I),
    re.compile(r"^\s*(\d+(?:\.\d+){1,5}[A-Za-z]?)\s*[.)\-–:]?\s+(.{2,150})$"),
    re.compile(r"^\s*(\d{1,2})\s+([A-Z][A-Z0-9 ,/&()'’\-]{2,100})$"),
]
TOC_LINE = re.compile(r"\.{3,}\s*\d+\s*$")
PAGE_ONLY = re.compile(r"^\s*(?:page\s*)?\d{1,4}\s*$", re.I)
DUPLICATE_NUMBER = re.compile(r"^(\d+(?:\.\d+){1,5})\s*\1\b", re.I)

TOPICS = {
    "TIME_AND_DELAY": ["time for completion", "extension of time", "delay", "programme", "milestone", "critical path", "perpanjangan waktu", "keterlambatan", "jadwal"],
    "PAYMENT_AND_CASHFLOW": ["payment", "advance payment", "interim payment", "invoice", "retention", "payment certificate", "pembayaran", "uang muka", "retensi", "tagihan"],
    "LIABILITY_AND_INDEMNITY": ["liability", "limitation of liability", "indemnity", "consequential loss", "tanggung jawab", "ganti rugi", "pembatasan tanggung jawab"],
    "LD_AND_PERFORMANCE": ["liquidated damages", "delay damages", "performance damages", "performance guarantee", "denda keterlambatan", "jaminan pelaksanaan"],
    "VARIATIONS_AND_CHANGE": ["variation", "change order", "scope change", "instruction", "perubahan pekerjaan", "pekerjaan tambah"],
    "TERMINATION_AND_SUSPENSION": ["termination", "suspension", "terminate", "pemutusan", "penghentian sementara"],
    "QUALITY_AND_DEFECTS": ["quality", "defect", "defects notification", "warranty", "guarantee", "mutu", "cacat", "garansi"],
    "TESTING_AND_COMMISSIONING": ["testing", "commissioning", "taking over", "performance test", "uji kinerja", "komisioning"],
    "INSURANCE_AND_SECURITY": ["insurance", "security", "bond", "guarantee", "asuransi", "jaminan"],
    "DISPUTES_AND_CLAIMS": ["claim", "dispute", "adjudication", "arbitration", "sengketa", "klaim"],
    "HSE_AND_COMPLIANCE": ["health and safety", "environment", "anti-corruption", "compliance", "keselamatan", "lingkungan", "anti korupsi"],
    "DESIGN_AND_SCOPE": ["design", "engineering", "employer requirements", "scope of works", "desain", "rekayasa", "lingkup pekerjaan"],
}
HIGH_TOPICS = {"LIABILITY_AND_INDEMNITY", "PAYMENT_AND_CASHFLOW", "LD_AND_PERFORMANCE", "TERMINATION_AND_SUSPENSION", "TIME_AND_DELAY", "INSURANCE_AND_SECURITY"}
MEDIUM_TOPICS = {"VARIATIONS_AND_CHANGE", "QUALITY_AND_DEFECTS", "TESTING_AND_COMMISSIONING", "DISPUTES_AND_CLAIMS", "HSE_AND_COMPLIANCE", "DESIGN_AND_SCOPE"}

OBLIGATION_TERMS = {
    "mandatory": ["shall", "must", "is required to", "wajib", "harus", "berkewajiban"],
    "permissive": ["may", "can", "berhak", "dapat"],
    "prohibition": ["shall not", "must not", "may not", "tidak boleh", "dilarang"],
    "condition": ["if", "unless", "subject to", "provided that", "apabila", "kecuali", "dengan syarat"],
    "exception": ["except", "excluding", "notwithstanding", "save for", "kecuali", "dikecualikan"],
}
PARTIES = {
    "EMPLOYER": ["employer", "owner", "client", "pemberi kerja", "pemilik"],
    "CONTRACTOR": ["contractor", "kontraktor", "epc contractor"],
    "ENGINEER": ["engineer", "consultant", "konsultan"],
    "SUBCONTRACTOR": ["subcontractor", "subkontraktor"],
}
MONEY_RE = re.compile(r"(?:USD|US\$|IDR|Rp\.?|EUR|AUD|SAR)\s?[\d,.]+|[\d,.]+\s?(?:%|percent|persen)", re.I)
DURATION_RE = re.compile(r"\b\d+\s*(?:calendar\s+days?|working\s+days?|days?|weeks?|months?|years?|hari kalender|hari kerja|minggu|bulan|tahun)\b", re.I)
NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|percent|persen)?\b", re.I)
NEGATION_TERMS = ["not", "no", "never", "without", "unless", "tidak", "bukan", "tanpa", "kecuali"]
EXCEPTION_TERMS = ["except", "excluding", "notwithstanding", "save for", "unless", "kecuali", "dikecualikan"]
RISK_WEIGHTS = {"topic": 25, "obligation_delta": 20, "condition_delta": 15, "time_money_delta": 15, "party_delta": 10, "low_extraction": 10, "weak_mapping": 5}


def _clean(text: str) -> str:
    text = (text or "").replace("\x00", " ")
    return re.sub(r"[ \t]+", " ", text).strip()


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", _clean(text)).strip()


def _topic_profile(text: str) -> list[str]:
    low = _normalise(text).lower()
    return [topic for topic, terms in TOPICS.items() if any(term in low for term in terms)]


def _signals(text: str) -> dict[str, Any]:
    low = _normalise(text).lower()
    return {
        "obligations": {name: sum(low.count(term) for term in terms) for name, terms in OBLIGATION_TERMS.items()},
        "parties": {name: sum(low.count(term) for term in terms) for name, terms in PARTIES.items()},
        "durations": DURATION_RE.findall(text or ""),
        "money_and_percent": MONEY_RE.findall(text or ""),
        "numbers": NUMBER_RE.findall(text or ""),
        "negation_count": sum(low.count(term) for term in NEGATION_TERMS),
        "exception_count": sum(low.count(term) for term in EXCEPTION_TERMS),
    }


def _heading(line: str) -> tuple[str, str] | None:
    candidate = _clean(line)
    if not candidate or len(candidate) > 190 or TOC_LINE.search(candidate) or PAGE_ONLY.match(candidate):
        return None
    if DUPLICATE_NUMBER.match(candidate):
        return None
    for pattern in HEADING_PATTERNS:
        match = pattern.match(candidate)
        if match:
            number, title = match.group(1).strip(), match.group(2).strip(" .:-–")
            if len(number) > 24 or (not title and len(number.split(".")) < 2):
                continue
            if len(title) > 150:
                continue
            return number, title
    return None


def segment_document(document: dict) -> list[dict]:
    """Split one extracted document while retaining page/paragraph source locations."""
    name = document.get("name", "document")
    pages = document.get("pages")
    units = pages if pages else [{"page": None, "text": document.get("text", "")}]
    clauses: list[dict] = []
    current: dict | None = None
    unnumbered_index = 0

    def flush() -> None:
        nonlocal current
        if current:
            body = _normalise(current["text"])
            if len(body) >= 35:
                current["text"] = body
                current["end_page"] = current.get("last_page")
                current.pop("last_page", None)
                current["topics"] = _topic_profile(body)
                current["signals"] = _signals(body)
                clauses.append(current)
        current = None

    for unit in units:
        page = unit.get("page")
        source_label = unit.get("source_location")
        text = unit.get("text", "")
        for raw_line in text.splitlines():
            line = _clean(raw_line)
            if not line:
                continue
            found = _heading(line)
            if found:
                flush()
                number, title = found
                current = {
                    "document": name, "clause": number, "heading": title or "Heading not stated",
                    "text": title, "page": page, "last_page": page,
                    "source_location": source_label or (f"PDF page {page}" if page else "Page not available"),
                    "extraction_quality": "HEADING_DETECTED",
                }
            elif current:
                current["text"] += " " + line
                if page:
                    current["last_page"] = page
            elif len(line) >= 35:
                # Preserve introductory material rather than silently discarding it.
                unnumbered_index += 1
                current = {
                    "document": name, "clause": f"UNNUMBERED-{unnumbered_index}",
                    "heading": "Introductory / unnumbered content", "text": line,
                    "page": page, "last_page": page,
                    "source_location": source_label or (f"PDF page {page}" if page else "Page not available"),
                    "extraction_quality": "FALLBACK_SEGMENT",
                }
    flush()
    return clauses


def segment_documents(documents: list[dict]) -> list[dict]:
    result: list[dict] = []
    for doc in documents:
        result.extend(segment_document(doc))
    return result


def _candidate_score(contract: dict, reference: dict, lexical: float) -> tuple[float, list[str]]:
    shared = sorted(set(contract.get("topics", [])) & set(reference.get("topics", [])))
    topic_score = 1.0 if shared else 0.0
    # The composite is a retrieval ranking aid only, not a semantic/legal score.
    composite = 0.75 * lexical + 0.25 * topic_score
    return composite, shared


def _compare_signals(contract: dict, reference: dict) -> dict:
    left, right = contract.get("signals", {}), reference.get("signals", {})
    obligation_delta = any(left.get(k, {}) != right.get(k, {}) for k in ("obligations",))
    condition_delta = (
        left.get("negation_count", 0) != right.get("negation_count", 0)
        or left.get("exception_count", 0) != right.get("exception_count", 0)
        or left.get("obligations", {}).get("condition", 0) != right.get("obligations", {}).get("condition", 0)
    )
    time_money_delta = (
        left.get("durations", []) != right.get("durations", [])
        or left.get("money_and_percent", []) != right.get("money_and_percent", [])
    )
    party_delta = left.get("parties", {}) != right.get("parties", {})
    return {
        "obligation_pattern_differs": obligation_delta,
        "conditions_or_exceptions_differ": condition_delta,
        "time_or_money_values_differ": time_money_delta,
        "party_reference_pattern_differs": party_delta,
        "contract_obligation_signals": left.get("obligations", {}),
        "reference_obligation_signals": right.get("obligations", {}),
        "contract_parties_detected": [k for k, v in left.get("parties", {}).items() if v],
        "reference_parties_detected": [k for k, v in right.get("parties", {}).items() if v],
        "contract_time_values": left.get("durations", []),
        "reference_time_values": right.get("durations", []),
        "contract_money_values": left.get("money_and_percent", []),
        "reference_money_values": right.get("money_and_percent", []),
    }


def _risk_assessment(clause: dict, comparison: dict | None, mapping_score: float) -> dict:
    topics = set(clause.get("topics", []))
    reasons: list[str] = []
    score = 0
    if topics & HIGH_TOPICS:
        score += RISK_WEIGHTS["topic"]
        reasons.append("Topik termasuk area kontraktual berdampak tinggi.")
    elif topics & MEDIUM_TOPICS:
        score += 15
        reasons.append("Topik dapat memengaruhi pelaksanaan atau administrasi proyek.")
    if comparison:
        if comparison["obligation_pattern_differs"]:
            score += RISK_WEIGHTS["obligation_delta"]; reasons.append("Pola kewajiban/modal verb terdeteksi berbeda.")
        if comparison["conditions_or_exceptions_differ"]:
            score += RISK_WEIGHTS["condition_delta"]; reasons.append("Indikator syarat, negasi, atau pengecualian berbeda.")
        if comparison["time_or_money_values_differ"]:
            score += RISK_WEIGHTS["time_money_delta"]; reasons.append("Angka durasi, persentase, atau nilai uang berbeda.")
        if comparison["party_reference_pattern_differs"]:
            score += RISK_WEIGHTS["party_delta"]; reasons.append("Pihak yang disebut dalam teks terdeteksi berbeda.")
    if clause.get("extraction_quality") != "HEADING_DETECTED":
        score += RISK_WEIGHTS["low_extraction"]
        reasons.append("Struktur klausul belum terdeteksi dengan yakin; validasi ekstraksi.")
    if mapping_score < 0.08:
        score += RISK_WEIGHTS["weak_mapping"]
        reasons.append("Kandidat referensi lemah; perlu pencarian dan pemeriksaan manual.")
    score = min(100, score)
    priority = "HIGH" if score >= 60 else "MEDIUM" if score >= 30 else "STANDARD"
    return {"risk_score": score, "risk_priority": priority, "risk_reasons": reasons}


def analyse_contract(contract_documents: list[dict], reference_documents: list[dict],
                     top_k: int = 5, min_candidate_score: float = 0.10) -> dict:
    """Run the three layers and return evidence-linked review registers."""
    if not contract_documents:
        raise ValueError("Unggah minimal satu dokumen kontrak.")
    if not reference_documents:
        raise ValueError("Unggah minimal satu dokumen referensi yang berlisensi.")
    contracts = segment_documents(contract_documents)
    references = segment_documents(reference_documents)
    if not contracts:
        raise ValueError("Tidak ada teks kontrak yang cukup terbaca. Periksa PDF hasil scan/OCR atau format dokumen.")
    if not references:
        raise ValueError("Tidak ada teks referensi yang cukup terbaca. Pastikan PDF memiliki selectable text atau OCR.")

    texts = [x["text"] for x in contracts + references]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                                     strip_accents="unicode", stop_words=None,
                                     token_pattern=r"(?u)\b\w+\b")
        matrix = vectorizer.fit_transform(texts)
        lexical_matrix = cosine_similarity(matrix[:len(contracts)], matrix[len(contracts):])
    except ValueError as exc:
        raise ValueError("Dokumen tidak memiliki kosakata yang cukup untuk dibandingkan.") from exc

    rows = []
    for i, clause in enumerate(contracts):
        ranked = []
        for j, ref in enumerate(references):
            lexical = float(lexical_matrix[i, j])
            composite, shared_topics = _candidate_score(clause, ref, lexical)
            ranked.append((composite, lexical, j, shared_topics))
        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        candidates = []
        for composite, lexical, j, shared_topics in ranked[:max(1, min(10, int(top_k)))]:
            ref = references[j]
            candidates.append({
                "reference_document": ref["document"],
                "reference_clause": ref["clause"],
                "reference_heading": ref["heading"],
                "reference_location": ref["source_location"],
                "reference_start_page": ref.get("page"),
                "reference_end_page": ref.get("end_page"),
                "lexical_similarity": round(lexical, 4),
                "retrieval_rank_score": round(composite, 4),
                "shared_topics": shared_topics,
                "reference_evidence": ref["text"][:420],
            })
        best = candidates[0] if candidates else None
        mapping_score = best["retrieval_rank_score"] if best else 0.0
        comparison = _compare_signals(clause, references[ranked[0][2]]) if ranked else None
        if mapping_score >= 0.30:
            mapping_status = "CANDIDATE_STRONG_REVIEW"
        elif mapping_score >= min_candidate_score:
            mapping_status = "CANDIDATE_PARTIAL_REVIEW"
        else:
            mapping_status = "NO_STRONG_CANDIDATE_REVIEW"
        risk = _risk_assessment(clause, comparison, mapping_score)
        topics = clause.get("topics", [])
        impacts = []
        if set(topics) & {"PAYMENT_AND_CASHFLOW", "LIABILITY_AND_INDEMNITY", "LD_AND_PERFORMANCE"}:
            impacts.append("Biaya, cash flow, margin, atau eksposur finansial")
        if set(topics) & {"TIME_AND_DELAY", "TESTING_AND_COMMISSIONING"}:
            impacts.append("Jadwal, milestone, keterlambatan, atau serah terima")
        if set(topics) & {"TERMINATION_AND_SUSPENSION", "DISPUTES_AND_CLAIMS"}:
            impacts.append("Kontinuitas proyek, klaim, dan eksposur sengketa")
        if not impacts:
            impacts.append("Dampak proyek perlu ditentukan reviewer berdasarkan konteks")
        recommendations = []
        if mapping_status == "NO_STRONG_CANDIDATE_REVIEW":
            recommendations.append("Periksa kandidat alternatif dan cari klausul berdasarkan fungsi, bukan hanya nomor atau kemiripan kata.")
        if comparison and comparison["time_or_money_values_differ"]:
            recommendations.append("Validasi nilai, satuan, titik awal perhitungan, batas waktu, dan konsekuensi komersial.")
        if comparison and comparison["obligation_pattern_differs"]:
            recommendations.append("Periksa apakah pihak yang bertanggung jawab, tingkat kewajiban, dan hak diskresioner seimbang.")
        if comparison and comparison["conditions_or_exceptions_differ"]:
            recommendations.append("Tinjau kondisi pendahuluan, pengecualian, notifikasi, dan time bar.")
        if not recommendations:
            recommendations.append("Baca teks lengkap kedua klausul dan pastikan kesetaraan efek kontraktual sebelum menerima.")
        rows.append({
            "contract_document": clause["document"],
            "contract_clause": clause["clause"],
            "contract_heading": clause["heading"],
            "contract_location": clause["source_location"],
            "contract_start_page": clause.get("page"),
            "contract_end_page": clause.get("end_page"),
            "contract_extraction_quality": clause["extraction_quality"],
            "contract_topics": topics,
            "contract_evidence": clause["text"][:650],
            "mapping_status": mapping_status,
            "best_retrieval_score": round(mapping_score, 4),
            "best_lexical_similarity": best["lexical_similarity"] if best else 0.0,
            "top_reference_candidates": candidates,
            "comparison_signals": comparison or {},
            "risk_score": risk["risk_score"],
            "risk_priority": risk["risk_priority"],
            "risk_reasons": risk["risk_reasons"],
            "potential_management_impacts": impacts,
            "management_recommendations": recommendations,
            "reviewer_decision": "PENDING",
            "reviewer_notes": "",
        })

    topic_counts = Counter(topic for row in rows for topic in row["contract_topics"])
    summary = {
        "contract_clause_count": len(contracts),
        "reference_clause_count": len(references),
        "strong_candidate_count": sum(r["mapping_status"] == "CANDIDATE_STRONG_REVIEW" for r in rows),
        "partial_candidate_count": sum(r["mapping_status"] == "CANDIDATE_PARTIAL_REVIEW" for r in rows),
        "no_strong_candidate_count": sum(r["mapping_status"] == "NO_STRONG_CANDIDATE_REVIEW" for r in rows),
        "high_risk_count": sum(r["risk_priority"] == "HIGH" for r in rows),
        "topic_counts": dict(topic_counts),
    }
    warnings = [
        "Skor retrieval dan indikator perbedaan bukan persentase kepatuhan atau kesimpulan hukum.",
        "NO_STRONG_CANDIDATE_REVIEW bukan bukti klausul hilang; perbedaan istilah, struktur, terjemahan, edisi, dan Particular Conditions dapat memengaruhi pencarian.",
        "Sinyal kewajiban, pihak, angka, negasi, dan pengecualian bersifat heuristik; harus diverifikasi pada teks lengkap.",
        "Prioritas risiko adalah triase awal yang dapat dijelaskan, bukan pengukuran probabilitas kerugian atau pengganti risk workshop.",
        "Dampak biaya, jadwal, dan profitabilitas merupakan area pemeriksaan, bukan nilai kerugian yang telah dihitung.",
        "Gunakan hanya referensi yang Anda miliki hak/lisensi untuk unggah dan proses. Sistem tidak mensertifikasi kepatuhan FIDIC atau memberi opini hukum final.",
    ]
    return {"rows": rows, "summary": summary, "warnings": warnings, "needs_human_review": True}


def flatten_candidate_rows(result: dict) -> list[dict]:
    """Flatten top reference candidates into an exportable candidate register."""
    flat = []
    for row in result.get("rows", []):
        for candidate in row.get("top_reference_candidates", []):
            flat.append({
                "contract_document": row["contract_document"],
                "contract_clause": row["contract_clause"],
                "contract_heading": row["contract_heading"],
                "mapping_status": row["mapping_status"],
                **candidate,
            })
    return flat
