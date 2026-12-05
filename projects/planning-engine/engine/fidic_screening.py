from __future__ import annotations

"""Rule-based FIDIC-family contract screening.

This module is a preliminary issue-spotting aid, not an official FIDIC compliance
checker. It does not reproduce FIDIC copyrighted standard-form text. Screening
rules are transparent keyword/evidence indicators and must be validated against
the licensed edition and Particular Conditions applicable to the contract.
"""
import re
from collections import Counter

BOOKS = {
    "RED": {
        "name": "FIDIC Red Book",
        "focus": "Building and engineering works designed by the Employer; measurement/payment and Engineer administration are common review themes.",
        "signals": ["engineer", "bill of quantities", "remeasurement", "employer design", "employer's design", "pengawas", "kuantitas", "pengukuran ulang"],
        "domains": ["scope", "design_responsibility", "engineer_administration", "time_eot", "variation", "measurement_payment", "claims_disputes", "insurance", "taking_over_defects"]
    },
    "YELLOW": {
        "name": "FIDIC Yellow Book",
        "focus": "Plant and design-build; review contractor design obligations, Employer's Requirements, testing and performance.",
        "signals": ["design build", "design-build", "plant", "contractor design", "employer's requirements", "employer requirements", "fit for purpose", "uji kinerja"],
        "domains": ["scope", "design_responsibility", "employer_requirements", "time_eot", "variation", "testing_performance", "payment", "claims_disputes", "insurance", "taking_over_defects"]
    },
    "GREEN": {
        "name": "FIDIC Green Book",
        "focus": "Short-form/simple works; review concise scope, time, payment, changes and dispute mechanisms.",
        "signals": ["short form", "simple works", "minor works", "pekerjaan sederhana", "pekerjaan minor"],
        "domains": ["scope", "time_eot", "variation", "payment", "claims_disputes", "termination", "insurance", "defects"]
    },
    "SILVER": {
        "name": "FIDIC Silver Book",
        "focus": "EPC/Turnkey; review single-point responsibility, price/time certainty, site data and performance obligations.",
        "signals": ["epc", "turnkey", "turn-key", "single point responsibility", "lump sum", "fixed price", "fit for purpose", "siap pakai"],
        "domains": ["scope", "design_responsibility", "site_risk", "time_eot", "variation", "price_payment", "testing_performance", "claims_disputes", "insurance", "termination"]
    },
    "BLACK": {
        "name": "FIDIC Black Book (edition/reference verification required)",
        "focus": "Screening profile requested by user; exact publication, edition and intended form must be confirmed against the licensed reference supplied.",
        "signals": ["black book", "fidic black", "subcontract", "subcontractor", "subkontraktor"],
        "domains": ["scope", "design_responsibility", "time_eot", "variation", "payment", "claims_disputes", "insurance", "termination", "defects"]
    },
    "ORANGE": {
        "name": "FIDIC Orange Book",
        "focus": "Older design-build/turnkey reference family; confirm edition and applicability before relying on this comparison.",
        "signals": ["orange book", "design build", "design-build", "turnkey", "turn-key"],
        "domains": ["scope", "design_responsibility", "employer_requirements", "time_eot", "variation", "payment", "testing_performance", "claims_disputes", "insurance", "taking_over_defects"]
    },
    "GOLD": {
        "name": "FIDIC Gold Book",
        "focus": "Design, Build and Operate (DBO); review integrated design/construction obligations, operating service period, operational performance, handover and lifecycle responsibilities.",
        "signals": ["gold book", "design build operate", "design-build-operate", "dbo", "operate period", "operating period", "operation period", "operation and maintenance", "operations and maintenance", "operational performance", "masa operasi", "operasi dan pemeliharaan"],
        "domains": ["scope", "design_responsibility", "employer_requirements", "time_eot", "variation", "price_payment", "testing_performance", "payment", "claims_disputes", "insurance", "taking_over_defects", "operation_services", "termination"]
    },
    "WHITE": {
        "name": "FIDIC White Book",
        "focus": "Client/consultant services; review scope of services, standard of care, liability, payment, IP and termination.",
        "signals": ["white book", "client consultant", "client/consultant", "consultant services", "professional services", "jasa konsultansi"],
        "domains": ["scope_services", "standard_of_care", "consultant_liability", "payment", "intellectual_property", "time_services", "claims_disputes", "insurance", "termination"]
    },
}

DOMAIN_RULES = {
    "scope": ("Scope and deliverables", ["scope of work", "scope", "lingkup pekerjaan", "ruang lingkup", "deliverable", "hasil pekerjaan"]),
    "design_responsibility": ("Design responsibility", ["design responsibility", "design obligation", "desain", "perencanaan", "fit for purpose", "tanggung jawab desain"]),
    "engineer_administration": ("Engineer / contract administration", ["the engineer", "engineer", "engineer's determination", "engineer instruction", "konsultan pengawas", "direksi pekerjaan"]),
    "employer_requirements": ("Employer's Requirements / technical requirements", ["employer's requirements", "employer requirements", "persyaratan pemberi kerja", "spesifikasi teknis", "technical requirements"]),
    "site_risk": ("Site data and site conditions", ["site data", "physical conditions", "ground conditions", "site conditions", "kondisi lapangan", "data geoteknik"]),
    "time_eot": ("Time for completion and extension of time", ["time for completion", "completion date", "extension of time", "eot", "perpanjangan waktu", "waktu penyelesaian", "serah terima"]),
    "variation": ("Variations / change control", ["variation", "change order", "instruction to vary", "perubahan pekerjaan", "pekerjaan tambah", "pekerjaan kurang", "adendum"]),
    "measurement_payment": ("Measurement / remeasurement", ["remeasurement", "measurement", "bill of quantities", "boq", "pengukuran", "kuantitas terukur"]),
    "payment": ("Payment and certification", ["payment", "interim payment", "payment certificate", "invoice", "pembayaran", "termin", "sertifikat pembayaran"]),
    "price_payment": ("Contract price and payment mechanism", ["contract price", "lump sum", "fixed price", "price adjustment", "penyesuaian harga", "harga kontrak"]),
    "testing_performance": ("Testing, commissioning and performance", ["tests on completion", "performance test", "commissioning", "uji laik", "uji kinerja", "jaminan kinerja"]),
    "claims_disputes": ("Claims and dispute resolution", ["claim", "claims", "dispute", "dispute avoidance", "adjudication", "arbitration", "klaim", "sengketa", "arbitrase", "dewan sengketa"]),
    "insurance": ("Insurance and indemnities", ["insurance", "indemnity", "asuransi", "ganti rugi"]),
    "taking_over_defects": ("Taking-over and defects", ["taking over", "taking-over", "defects notification", "defects liability", "defect", "serah terima", "cacat pekerjaan", "masa pemeliharaan"]),
    "operation_services": ("Operation period, services and lifecycle performance", ["operation period", "operating period", "operation services", "operation and maintenance", "operations and maintenance", "dbo", "masa operasi", "operasi dan pemeliharaan", "kinerja operasi", "operational performance"]),
    "termination": ("Suspension and termination", ["suspension", "termination", "terminate", "penghentian", "pemutusan kontrak"]),
    "scope_services": ("Consultant scope of services", ["scope of services", "services", "terms of reference", "kerangka acuan kerja", "lingkup jasa"]),
    "standard_of_care": ("Professional standard of care", ["reasonable skill", "due care", "standard of care", "professional skill", "standar profesi", "kehati-hatian profesional"]),
    "consultant_liability": ("Consultant liability and limitation", ["liability", "limitation of liability", "professional negligence", "tanggung jawab konsultan", "batas tanggung jawab"]),
    "intellectual_property": ("Intellectual property and use of documents", ["intellectual property", "copyright", "ownership of documents", "hak kekayaan intelektual", "hak cipta", "kepemilikan dokumen"]),
    "time_services": ("Service period and delay", ["commencement of services", "service period", "completion of services", "jangka waktu jasa", "jadwal layanan"]),
    "defects": ("Defects / correction obligations", ["defect", "rectification", "correction", "perbaikan cacat", "masa pemeliharaan"]),
}

BOOK_DOMAIN_KEYS = {
    "RED": ["scope","design_responsibility","engineer_administration","time_eot","variation","measurement_payment","payment","claims_disputes","insurance","taking_over_defects","termination"],
    "YELLOW": ["scope","design_responsibility","employer_requirements","time_eot","variation","price_payment","testing_performance","payment","claims_disputes","insurance","taking_over_defects","termination"],
    "GREEN": ["scope","time_eot","variation","payment","claims_disputes","insurance","defects","termination"],
    "SILVER": ["scope","design_responsibility","employer_requirements","site_risk","time_eot","variation","price_payment","testing_performance","payment","claims_disputes","insurance","termination"],
    "BLACK": ["scope","design_responsibility","time_eot","variation","payment","claims_disputes","insurance","defects","termination"],
    "ORANGE": ["scope","design_responsibility","employer_requirements","time_eot","variation","payment","testing_performance","claims_disputes","insurance","taking_over_defects","termination"],
    "WHITE": ["scope_services","standard_of_care","consultant_liability","payment","intellectual_property","time_services","claims_disputes","insurance","termination"],
    "GOLD": ["scope","design_responsibility","employer_requirements","time_eot","variation","price_payment","testing_performance","payment","claims_disputes","insurance","taking_over_defects","operation_services","termination"],
}

def infer_reference_book(filename: str) -> str | None:
    name = filename.lower().replace('-', ' ').replace('_', ' ')
    for code in ('RED', 'YELLOW', 'GREEN', 'SILVER', 'GOLD', 'BLACK', 'ORANGE', 'WHITE'):
        if code.lower() in name:
            return code
    return None


def _matched_terms(text: str, terms: list[str]) -> list[str]:
    low = text.lower()
    return [term for term in terms if term in low]

def detect_contract_family(text: str) -> dict:
    low = text.lower()
    scores = {}
    for code, profile in BOOKS.items():
        scores[code] = sum(1 for term in profile["signals"] if term in low)
    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    best_code, best_score = ranked[0]
    total = sum(scores.values())
    confidence = round(best_score / max(1, total), 2)
    if best_score == 0:
        return {"code": "UNDETERMINED", "name": "FIDIC family not determined", "confidence": 0.0, "scores": scores}
    return {"code": best_code, "name": BOOKS[best_code]["name"], "confidence": confidence, "scores": scores}

class FidicScreeningEngine:
    """Run transparent evidence-presence checks against all requested book profiles."""
    def screen(self, documents: list[dict], reference_documents: list[dict] | None = None) -> dict:
        if not documents:
            raise ValueError("Tidak ada dokumen kontrak untuk diperiksa.")
        combined = "\n\n".join(d.get("text", "") for d in documents if d.get("text"))
        if not combined.strip():
            raise ValueError("Teks tidak berhasil diekstrak dari dokumen. Periksa apakah PDF berupa hasil scan/OCR.")
        detected = detect_contract_family(combined)
        reference_documents = reference_documents or []
        reference_by_code = {}
        for reference in reference_documents:
            code = reference.get('book_code')
            if code in BOOKS and reference.get('text'):
                reference_by_code.setdefault(code, []).append(reference)
        findings = []
        book_results = []
        for code, profile in BOOKS.items():
            checks = []
            for key in BOOK_DOMAIN_KEYS[code]:
                label, terms = DOMAIN_RULES[key]
                matched = _matched_terms(combined, terms)
                status = "EVIDENCE_FOUND" if matched else "NOT_FOUND_REVIEW"
                reference_text = chr(10).join(r.get('text', '') for r in reference_by_code.get(code, []))
                reference_terms = _matched_terms(reference_text, terms) if reference_text else []
                reference_status = 'REFERENCE_LOADED_INDICATOR_FOUND' if reference_terms else ('REFERENCE_LOADED_INDICATOR_NOT_FOUND' if reference_text else 'REFERENCE_NOT_LOADED')
                checks.append({"domain": key, "label": label, "status": status, "matched_terms": matched[:8], "reference_status": reference_status, "reference_matched_terms": reference_terms[:8]})
                if not matched:
                    findings.append({
                        "book": code, "book_name": profile["name"], "domain": label,
                        "status": status, "severity": "HIGH" if key in {"scope","time_eot","payment","claims_disputes","design_responsibility"} else "MEDIUM",
                        "finding": "Indikator kata kunci tidak ditemukan dalam kontrak; ini bukan bukti klausul tidak ada. Periksa dokumen lengkap dan edisi referensi.",
                        "documents": [d.get("name","") for d in documents]
                    })
                if reference_text and reference_terms and not matched:
                    findings.append({"book": code, "book_name": profile["name"], "domain": label, "status": "CONTRACT_REFERENCE_GAP_CANDIDATE", "severity": "HIGH" if key in {"scope","time_eot","payment","claims_disputes","design_responsibility"} else "MEDIUM", "finding": "Istilah terkait ditemukan dalam referensi yang diunggah tetapi tidak terdeteksi dalam kontrak. Ini kandidat gap untuk verifikasi reviewer, bukan kesimpulan ketidakpatuhan.", "documents": [d.get("name","") for d in documents], "reference_documents": [r.get("name","") for r in reference_by_code.get(code, [])]})
            found = sum(c["status"] == "EVIDENCE_FOUND" for c in checks)
            book_results.append({
                "code": code, "name": profile["name"], "focus": profile["focus"],
                "coverage": round(found / max(1,len(checks)) * 100, 1),
                "evidence_found": found, "review_flags": len(checks)-found, "checks": checks,
                "reference_loaded": bool(reference_by_code.get(code)),
                "reference_sources": [r.get("name","") for r in reference_by_code.get(code, [])]
            })
        return {
            "detected_family": detected,
            "documents": [{"name":d.get("name",""),"priority":d.get("priority",0),"characters":len(d.get("text",""))} for d in documents],
            "reference_documents": [{"name":r.get("name",""),"book_code":r.get("book_code"),"characters":len(r.get("text",""))} for r in reference_documents],
            "book_results": book_results,
            "findings": findings,
            "cross_book_note": "Semua delapan profil dimunculkan sebagai pembanding awal. Profil yang tidak sesuai jenis pengadaan dapat menghasilkan flag yang tidak relevan; reviewer harus memilih edisi/form yang benar.",
            "limitations": [
                "Pemeriksaan ini adalah screening indikator berbasis kata kunci, bukan validasi klausul atau sertifikasi kepatuhan resmi FIDIC.",
                "NOT_FOUND_REVIEW berarti indikator tidak terdeteksi, bukan otomatis klausul tidak ada.",
                "Nomor klausul, Particular Conditions, urutan prioritas dokumen, hukum yang berlaku dan edisi FIDIC harus diverifikasi manual.",
                "Black Book dan Orange Book memerlukan konfirmasi judul, edisi dan ruang lingkup referensi yang dimaksud.",
                "Gold Book screening menambahkan indikator DBO dan masa operasi; verifikasi edisi, kewajiban operasi, KPI, performance regime, handback dan pembagian risiko lifecycle pada dokumen berlisensi.",
                "Untuk penilaian berbasis teks standar, unggah salinan referensi FIDIC berlisensi yang boleh digunakan. Nama file harus mencantumkan nama buku agar dapat dipetakan."
            ],
            "needs_human_review": True
        }
