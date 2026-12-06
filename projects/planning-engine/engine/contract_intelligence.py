from __future__ import annotations

"""Three-layer, evidence-led contract intelligence with calibrated risk triage.

Retrieval confidence, deviation indicators and inherent clause exposure are
reported separately. This is decision support, not legal advice.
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

# Functional groups are deliberately narrower. Generic words such as
# "guarantee" are not used alone because they create cross-topic matches.
TOPICS = {
    "TIME_AND_DELAY": ["time for completion", "extension of time", "delay", "programme", "milestone", "critical path", "perpanjangan waktu", "keterlambatan", "jadwal", "tanggal penyelesaian"],
    "PAYMENT_AND_CASHFLOW": ["payment", "advance payment", "interim payment", "invoice", "retention", "payment certificate", "pembayaran", "uang muka", "retensi", "tagihan", "termin pembayaran"],
    "LIABILITY_AND_INDEMNITY": ["limitation of liability", "liability cap", "indemnity", "consequential loss", "liable for", "tanggung jawab", "ganti rugi", "pembatasan tanggung jawab"],
    "LD_AND_PERFORMANCE": ["liquidated damages", "delay damages", "performance damages", "delay penalty", "denda keterlambatan", "jaminan pelaksanaan"],
    "VARIATIONS_AND_CHANGE": ["variation", "change order", "scope change", "instruction", "perubahan pekerjaan", "pekerjaan tambah"],
    "TERMINATION_AND_SUSPENSION": ["termination", "suspension", "terminate", "pemutusan", "penghentian sementara"],
    "QUALITY_AND_DEFECTS": ["defect", "defects notification", "warranty", "non-conforming work", "mutu", "cacat", "garansi", "pekerjaan tidak sesuai"],
    "TESTING_AND_COMMISSIONING": ["testing", "commissioning", "taking over", "performance test", "uji kinerja", "komisioning"],
    "INSURANCE_AND_SECURITY": ["insurance", "insurance policy", "performance security", "advance payment security", "bond", "asuransi", "jaminan pelaksanaan"],
    "DISPUTES_AND_CLAIMS": ["claim", "dispute", "adjudication", "arbitration", "sengketa", "klaim"],
    "HSE_AND_COMPLIANCE": ["health and safety", "environment", "anti-corruption", "compliance", "keselamatan", "lingkungan", "anti korupsi"],
    "DESIGN_AND_SCOPE": ["employer's requirements", "employer requirements", "scope of works", "design responsibility", "design", "engineering", "desain", "rekayasa", "lingkup pekerjaan"],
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
NEGATION_TERMS = ["not", "no", "never", "without", "unless", "tidak", "bukan", "tanpa", "kecuali"]
EXCEPTION_TERMS = ["except", "excluding", "notwithstanding", "save for", "unless", "kecuali", "dikecualikan"]

def _clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", (text or "").replace("\x00", " ")).strip()

def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", _clean(text)).strip()

def _topic_profile(text: str) -> list[str]:
    low = _normalise(text).lower()
    hits = []
    for topic, terms in TOPICS.items():
        if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", low) for term in terms):
            hits.append(topic)
    return hits

def _signals(text: str) -> dict[str, Any]:
    low = _normalise(text).lower()
    return {
        "obligations": {name: sum(low.count(term) for term in terms) for name, terms in OBLIGATION_TERMS.items()},
        "parties": {name: sum(low.count(term) for term in terms) for name, terms in PARTIES.items()},
        "durations": DURATION_RE.findall(text or ""),
        "money_and_percent": MONEY_RE.findall(text or ""),
        "negation_count": sum(low.count(term) for term in NEGATION_TERMS),
        "exception_count": sum(low.count(term) for term in EXCEPTION_TERMS),
    }

def _heading(line: str) -> tuple[str, str] | None:
    candidate = _clean(line)
    if not candidate or len(candidate) > 190 or TOC_LINE.search(candidate) or PAGE_ONLY.match(candidate) or DUPLICATE_NUMBER.match(candidate):
        return None
    for pattern in HEADING_PATTERNS:
        match = pattern.match(candidate)
        if match:
            number, title = match.group(1).strip(), match.group(2).strip(" .:-–")
            if len(number) > 24 or (not title and len(number.split(".")) < 2) or len(title) > 150:
                continue
            return number, title
    return None

def segment_document(document: dict) -> list[dict]:
    name = document.get("name", "document")
    units = document.get("pages") or [{"page": None, "text": document.get("text", "")}]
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
        page, source_label = unit.get("page"), unit.get("source_location")
        for raw_line in unit.get("text", "").splitlines():
            line = _clean(raw_line)
            if not line:
                continue
            found = _heading(line)
            if found:
                flush()
                number, title = found
                current = {"document": name, "clause": number, "heading": title or "Heading not stated",
                           "text": title, "page": page, "last_page": page,
                           "source_location": source_label or (f"PDF page {page}" if page else "Page not available"),
                           "extraction_quality": "HEADING_DETECTED", "segment_type": "CLAUSE"}
            elif current:
                current["text"] += " " + line
                if page:
                    current["last_page"] = page
            elif len(line) >= 35:
                unnumbered_index += 1
                current = {"document": name, "clause": f"UNNUMBERED-{unnumbered_index}",
                           "heading": "Introductory / unnumbered content", "text": line,
                           "page": page, "last_page": page,
                           "source_location": source_label or (f"PDF page {page}" if page else "Page not available"),
                           "extraction_quality": "FALLBACK_SEGMENT", "segment_type": "PREAMBLE"}
    flush()
    return clauses

def segment_documents(documents: list[dict]) -> list[dict]:
    return [clause for doc in documents for clause in segment_document(doc)]

def _candidate_score(contract: dict, reference: dict, lexical: float) -> tuple[float, list[str]]:
    shared = sorted(set(contract.get("topics", [])) & set(reference.get("topics", [])))
    # Topic overlap is a filter/feature, never proof of semantic equivalence.
    composite = 0.75 * lexical + (0.25 if shared else 0.0)
    return composite, shared

def _compare_signals(contract: dict, reference: dict) -> dict:
    left, right = contract.get("signals", {}), reference.get("signals", {})
    obligation_delta = left.get("obligations", {}) != right.get("obligations", {})
    condition_delta = (left.get("negation_count", 0) != right.get("negation_count", 0)
                       or left.get("exception_count", 0) != right.get("exception_count", 0)
                       or left.get("obligations", {}).get("condition", 0) != right.get("obligations", {}).get("condition", 0))
    time_money_delta = left.get("durations", []) != right.get("durations", []) or left.get("money_and_percent", []) != right.get("money_and_percent", [])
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
        "contract_time_values": left.get("durations", []), "reference_time_values": right.get("durations", []),
        "contract_money_values": left.get("money_and_percent", []), "reference_money_values": right.get("money_and_percent", []),
    }

def _risk_assessment(clause: dict, comparison: dict | None, mapping_confidence: str) -> dict:
    topics = set(clause.get("topics", []))
    kind = clause.get("segment_type", "CLAUSE")
    inherent = 0
    reasons: list[str] = []
    if kind == "PREAMBLE":
        inherent = 0
        reasons.append("Segmen pengantar tidak dinilai sebagai klausul operatif secara default.")
    elif topics & HIGH_TOPICS:
        inherent = 35
        reasons.append("Pokok klausul berada pada area komersial/eksekusi yang berpotensi material.")
    elif topics & MEDIUM_TOPICS:
        inherent = 20
        reasons.append("Pokok klausul dapat memengaruhi administrasi atau pelaksanaan proyek.")
    else:
        inherent = 5 if not topics else 10
        reasons.append("Belum terdeteksi kategori eksposur tinggi dari teks yang tersedia.")
    deviation = 0
    deviation_reasons: list[str] = []
    if comparison:
        checks = [
            ("obligation_pattern_differs", 15, "Pola kewajiban/modal verb terdeteksi berbeda."),
            ("conditions_or_exceptions_differ", 15, "Indikator syarat, negasi, atau pengecualian berbeda."),
            ("time_or_money_values_differ", 20, "Angka durasi, persentase, atau nilai uang berbeda."),
            ("party_reference_pattern_differs", 10, "Pihak yang disebut terdeteksi berbeda."),
        ]
        for key, points, message in checks:
            if comparison.get(key):
                deviation += points
                deviation_reasons.append(message)
    score = min(100, inherent + deviation)
    priority = "HIGH" if score >= 65 else "MEDIUM" if score >= 35 else "STANDARD"
    return {"inherent_risk_score": inherent, "deviation_indicator_score": deviation,
            "risk_score": score, "risk_priority": priority,
            "risk_reasons": reasons + deviation_reasons,
            "risk_basis": "INHERENT_AND_MAPPED_DIFFERENCES" if comparison else "INHERENT_TOPIC_ONLY"}



# v3.2: conservative structured extraction. These are evidence snippets, not
# a legal parser; uncertain or absent fields remain explicitly unclassified.
CONTROL_PATTERNS = {
    "PAYMENT_PERIOD": re.compile(r"(?i)(?:payment|pay|invoice|certificate|pembayaran|tagihan)[^.;\n]{0,100}?\b(\d{1,3})\s*(calendar\s+days?|working\s+days?|days?|hari kalender|hari kerja|hari)\b"),
    "NOTICE_PERIOD": re.compile(r"(?i)(?:notice|notify|notification|claim|notifikasi|pemberitahuan|klaim)[^.;\n]{0,120}?\b(\d{1,3})\s*(calendar\s+days?|working\s+days?|days?|hari kalender|hari kerja|hari)\b"),
    "LD_RATE": re.compile(r"(?i)(?:liquidated damages|delay damages|delay penalty|denda keterlambatan)[^.;\n]{0,120}?\b(\d+(?:[.,]\d+)?)\s*(%|percent|persen)(?:\s*(?:per|/)\s*(day|hari|week|minggu))?"),
    "LD_CAP": re.compile(r"(?i)(?:cap|maximum|maximal|maksimum|limited to|not exceed|tidak melebihi)[^.;\n]{0,100}?\b(\d+(?:[.,]\d+)?)\s*(%|percent|persen)\b"),
    "LIABILITY_CAP": re.compile(r"(?i)(?:liability|liable|tanggung jawab)[^.;\n]{0,120}?\b(?:cap|limit|limited to|shall not exceed|maksimum|dibatasi)[^.;\n]{0,60}?\b(\d+(?:[.,]\d+)?)\s*(%|percent|persen)\b"),
    "DEFECTS_PERIOD": re.compile(r"(?i)(?:defects notification period|defects period|warranty period|masa pemeliharaan|masa garansi)[^.;\n]{0,80}?\b(\d{1,3})\s*(days?|months?|years?|hari|bulan|tahun)\b"),
    "INSURANCE_AMOUNT": re.compile(r"(?i)(?:insurance|insured|asuransi)[^.;\n]{0,100}?\b(USD|US\$|IDR|Rp\.?|EUR|AUD|SAR)\s?([\d,.]+)"),
    "ADVANCE_PAYMENT": re.compile(r"(?i)(?:advance payment|uang muka)[^.;\n]{0,100}?\b(\d+(?:[.,]\d+)?)\s*(%|percent|persen)\b"),
}

MODAL_PATTERN = re.compile(
    r"(?i)\b(?:shall\s+not|must\s+not|may\s+not|shall|must|may|is\s+required\s+to|wajib|harus|berkewajiban|berhak|dapat|tidak\s+boleh|dilarang)\b"
)
SENTENCE_SPLIT = re.compile(r"(?<=[.;!?])\s+|\n+")

def _extract_contract_controls(text: str) -> dict[str, Any]:
    """Return traceable clause-level control values and modal sentence evidence."""
    source = _normalise(text)
    parameters: dict[str, list[str]] = {}
    for name, pattern in CONTROL_PATTERNS.items():
        found = []
        for match in pattern.finditer(source):
            value = " ".join(part for part in match.groups() if part)
            if value and value not in found:
                found.append(value)
        if found:
            parameters[name] = found
    obligations = []
    for sentence in SENTENCE_SPLIT.split(source):
        sentence = sentence.strip()
        if sentence and MODAL_PATTERN.search(sentence):
            obligations.append(sentence[:360])
        if len(obligations) >= 12:
            break
    parties = sorted(name for name, terms in PARTIES.items()
                    if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", source, re.I) for term in terms))
    return {
        "parameters": parameters,
        "obligation_evidence": obligations,
        "parties_detected": parties,
        "parameter_extraction_status": "VALUES_DETECTED" if parameters else "NO_CONFIDENT_VALUE_DETECTED",
        "obligation_extraction_status": "EVIDENCE_DETECTED" if obligations else "NO_MODAL_SENTENCE_DETECTED",
    }

def _parameter_differences(contract_controls: dict, reference_controls: dict) -> list[dict]:
    left, right = contract_controls.get("parameters", {}), reference_controls.get("parameters", {})
    differences = []
    for field in sorted(set(left) | set(right)):
        if left.get(field, []) != right.get(field, []):
            differences.append({
                "control": field,
                "contract_values": left.get(field, []),
                "reference_values": right.get(field, []),
                "status": "VALUE_DIFFERENCE_OR_NOT_DETECTED_ON_ONE_SIDE",
                "requires_manual_validation": True,
            })
    return differences


def analyse_contract(contract_documents: list[dict], reference_documents: list[dict],
                     top_k: int = 5, min_candidate_score: float = 0.30) -> dict:
    if not contract_documents:
        raise ValueError("Unggah minimal satu dokumen kontrak.")
    if not reference_documents:
        raise ValueError("Unggah minimal satu dokumen referensi yang berlisensi.")
    contracts, references = segment_documents(contract_documents), segment_documents(reference_documents)
    if not contracts:
        raise ValueError("Tidak ada teks kontrak yang cukup terbaca. Periksa PDF hasil scan/OCR atau format dokumen.")
    if not references:
        raise ValueError("Tidak ada teks referensi yang cukup terbaca. Pastikan PDF memiliki selectable text atau OCR.")
    texts = [x["text"] for x in contracts + references]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, strip_accents="unicode",
                                     stop_words=None, token_pattern=r"(?u)\b\w+\b")
        matrix = vectorizer.fit_transform(texts)
        lexical_matrix = cosine_similarity(matrix[:len(contracts)], matrix[len(contracts):])
    except ValueError as exc:
        raise ValueError("Dokumen tidak memiliki kosakata yang cukup untuk dibandingkan.") from exc

    rows = []
    for i, clause in enumerate(contracts):
        ranked = []
        for j, ref in enumerate(references):
            lexical = float(lexical_matrix[i, j])
            composite, shared = _candidate_score(clause, ref, lexical)
            ranked.append((composite, lexical, j, shared))
        ranked.sort(key=lambda x: (bool(x[3]), x[0], x[1]), reverse=True)
        candidates = []
        for composite, lexical, j, shared in ranked[:max(1, min(10, int(top_k)))]:
            ref = references[j]
            candidates.append({
                "reference_document": ref["document"], "reference_clause": ref["clause"],
                "reference_heading": ref["heading"], "reference_location": ref["source_location"],
                "reference_start_page": ref.get("page"), "reference_end_page": ref.get("end_page"),
                "lexical_similarity": round(lexical, 4), "retrieval_rank_score": round(composite, 4),
                "shared_topics": shared, "reference_evidence": ref["text"][:420],
            })
        best = candidates[0] if candidates else None
        mapping_score = best["retrieval_rank_score"] if best else 0.0
        lexical = best["lexical_similarity"] if best else 0.0
        shared = best["shared_topics"] if best else []
        extraction_ok = clause.get("extraction_quality") == "HEADING_DETECTED"
        # Reliable comparison requires functional-topic overlap plus meaningful
        # lexical evidence. Weak candidates remain visible but cannot trigger deltas.
        reliable_mapping = bool(shared) and lexical >= 0.08 and mapping_score >= min_candidate_score and extraction_ok and clause.get("segment_type") != "PREAMBLE"
        if reliable_mapping:
            mapping_status = "CANDIDATE_RELIABLE_REVIEW"
            comparison = _compare_signals(clause, references[ranked[0][2]])
        else:
            comparison = None
            mapping_status = "NO_RELIABLE_REFERENCE_MAPPING"
        confidence_score = min(100, round((0.65 * min(1.0, lexical / 0.35) + 0.25 * bool(shared) + 0.10 * extraction_ok) * 100))
        confidence = "HIGH" if confidence_score >= 75 else "MEDIUM" if confidence_score >= 45 else "LOW"
        risk = _risk_assessment(clause, comparison, confidence)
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
        if not reliable_mapping:
            recommendations.append("Lakukan pemetaan manual berdasarkan fungsi klausul; jangan simpulkan deviasi dari kandidat yang belum andal.")
        if comparison and comparison["time_or_money_values_differ"]:
            recommendations.append("Validasi nilai, satuan, titik awal perhitungan, batas waktu, dan konsekuensi komersial.")
        if comparison and comparison["obligation_pattern_differs"]:
            recommendations.append("Periksa pihak yang bertanggung jawab, tingkat kewajiban, dan hak diskresioner.")
        if comparison and comparison["conditions_or_exceptions_differ"]:
            recommendations.append("Tinjau kondisi pendahuluan, pengecualian, notifikasi, dan time bar.")
        if not recommendations:
            recommendations.append("Baca teks lengkap dan pastikan kesetaraan efek kontraktual sebelum menerima.")
        contract_controls = _extract_contract_controls(clause["text"])
        reference_controls = _extract_contract_controls(references[ranked[0][2]]["text"]) if reliable_mapping else {}
        structured_differences = _parameter_differences(contract_controls, reference_controls) if reliable_mapping else []
        review_flags = []
        if clause.get("segment_type") == "PREAMBLE":
            review_flags.append("PREAMBLE_NOT_OPERATIVE_CLAUSE")
        if not reliable_mapping:
            review_flags.append("MANUAL_REFERENCE_MAPPING_REQUIRED")
        if structured_differences:
            review_flags.append("STRUCTURED_CONTROL_VALUE_REVIEW")
        if not contract_controls["parameters"]:
            review_flags.append("NO_CONTROL_VALUE_DETECTED")
        rows.append({
            "contract_document": clause["document"], "contract_clause": clause["clause"],
            "contract_heading": clause["heading"], "contract_location": clause["source_location"],
            "contract_start_page": clause.get("page"), "contract_end_page": clause.get("end_page"),
            "contract_extraction_quality": clause["extraction_quality"], "segment_type": clause.get("segment_type", "CLAUSE"),
            "contract_topics": topics, "contract_evidence": clause["text"][:650],
            "contract_controls": contract_controls,
            "reference_controls": reference_controls,
            "structured_control_differences": structured_differences,
            "review_flags": review_flags,
            "mapping_status": mapping_status, "best_retrieval_score": round(mapping_score, 4),
            "best_lexical_similarity": round(lexical, 4), "mapping_confidence_score": confidence_score,
            "mapping_confidence": confidence, "top_reference_candidates": candidates,
            "comparison_signals": comparison or {}, "comparison_performed": bool(comparison),
            "inherent_risk_score": risk["inherent_risk_score"],
            "deviation_indicator_score": risk["deviation_indicator_score"],
            "risk_basis": risk["risk_basis"], "risk_score": risk["risk_score"],
            "risk_priority": risk["risk_priority"], "risk_reasons": risk["risk_reasons"],
            "potential_management_impacts": impacts, "management_recommendations": recommendations,
            "reviewer_decision": "PENDING", "reviewer_notes": "",
        })
    topic_counts = Counter(topic for row in rows for topic in row["contract_topics"])
    summary = {
        "contract_clause_count": len(contracts), "reference_clause_count": len(references),
        "reliable_mapping_count": sum(r["mapping_status"] == "CANDIDATE_RELIABLE_REVIEW" for r in rows),
        "unmapped_count": sum(r["mapping_status"] == "NO_RELIABLE_REFERENCE_MAPPING" for r in rows),
        "high_risk_count": sum(r["risk_priority"] == "HIGH" for r in rows),
        "low_confidence_count": sum(r["mapping_confidence"] == "LOW" for r in rows),
        "topic_counts": dict(topic_counts),
    }
    warnings = [
        "v3.2 mengekstrak parameter dan kalimat modal secara konservatif. Hasil yang tidak terdeteksi bukan bukti bahwa ketentuan tidak ada.",
        "Perbedaan parameter terstruktur hanya ditampilkan pada mapping yang lolos gerbang reliabilitas; setiap nilai wajib diverifikasi pada dokumen lengkap.",
        "Mapping confidence, deviation indicators, dan inherent risk adalah ukuran yang berbeda; jangan saling ditafsirkan sebagai compliance percentage.",
        "NO_RELIABLE_REFERENCE_MAPPING berarti sistem belum memiliki pembanding yang cukup andal, bukan bukti klausul hilang atau patuh.",
        "Perbandingan indikator hanya dijalankan bila ada kesesuaian topik fungsional, bukti leksikal minimum, dan ekstraksi heading yang memadai.",
        "Definisi dan segmen pengantar tidak otomatis diberi prioritas risiko tinggi. Reviewer tetap harus memeriksa konteks operatif.",
        "Sinyal kewajiban, pihak, angka, negasi, dan pengecualian bersifat heuristik dan perlu diverifikasi pada teks lengkap.",
        "Dampak biaya, jadwal, dan profitabilitas merupakan area pemeriksaan, bukan nilai kerugian yang telah dihitung.",
        "Gunakan hanya referensi yang Anda miliki hak/lisensi untuk unggah dan proses. Sistem tidak mensertifikasi kepatuhan FIDIC atau memberi opini hukum final.",
    ]
    return {"rows": rows, "summary": summary, "warnings": warnings, "needs_human_review": True}

def flatten_candidate_rows(result: dict) -> list[dict]:
    flat = []
    for row in result.get("rows", []):
        for candidate in row.get("top_reference_candidates", []):
            flat.append({"contract_document": row["contract_document"], "contract_clause": row["contract_clause"],
                         "contract_heading": row["contract_heading"], "mapping_status": row["mapping_status"], **candidate})
    return flat
