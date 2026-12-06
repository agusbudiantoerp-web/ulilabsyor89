from __future__ import annotations
"""Professional contract intelligence controls layered over the stable v3.2 engine."""
import re
from itertools import combinations
from typing import Any
from engine.contract_intelligence import analyse_contract as analyse_v32

PERCENT_RE = re.compile(r"(?i)(\d+(?:[.,]\d+)?)\s*(?:%|percent|persen)")
RETENTION_RE = re.compile(r"(?i)(?:retention|retensi)[^.;\n]{0,80}?(\d+(?:[.,]\d+)?)\s*(?:%|percent|persen)")
PAIR_RULES = [
({"TIME_AND_DELAY","PAYMENT_AND_CASHFLOW"},"TIME–PAYMENT INTERFACE","Keterlambatan, perpanjangan waktu, sertifikasi, dan jatuh tempo pembayaran dapat saling memengaruhi arus kas proyek."),
({"LD_AND_PERFORMANCE","TIME_AND_DELAY"},"DELAY–LD INTERFACE","Periksa konsistensi tanggal penyelesaian, extension of time, trigger LD, masa tenggang, dan batas maksimum."),
({"LIABILITY_AND_INDEMNITY","INSURANCE_AND_SECURITY"},"LIABILITY–INSURANCE INTERFACE","Bandingkan batas tanggung jawab, pengecualian, insured parties, limit polis, dan kewajiban pemulihan."),
({"QUALITY_AND_DEFECTS","LD_AND_PERFORMANCE"},"DEFECTS–PERFORMANCE INTERFACE","Periksa hubungan perbaikan cacat, performance test, dan LD."),
({"DISPUTES_AND_CLAIMS","TIME_AND_DELAY"},"NOTICE–TIME BAR INTERFACE","Periksa tenggat notice, detail pendukung, akibat keterlambatan notice, dan extension of time."),
({"VARIATIONS_AND_CHANGE","PAYMENT_AND_CASHFLOW"},"VARIATION–PAYMENT INTERFACE","Periksa otorisasi perubahan, penilaian harga, instruksi tertulis, dan pembayaran."),
({"TERMINATION_AND_SUSPENSION","PAYMENT_AND_CASHFLOW"},"TERMINATION–PAYMENT INTERFACE","Periksa pembayaran saat suspensi/pemutusan, demobilisasi, valuasi pekerjaan, dan biaya penutupan."),
({"TERMINATION_AND_SUSPENSION","INSURANCE_AND_SECURITY"},"TERMINATION–SECURITY INTERFACE","Periksa masa berlaku jaminan/asuransi, hak pencairan, dan pengembalian jaminan."),
]

def _number(value: Any) -> float | None:
    raw = str(value or "").strip().replace(" ", "")
    if not raw: return None
    raw = raw.replace(",", ".") if "," in raw and "." not in raw else raw.replace(",", "")
    try: return float(raw)
    except ValueError: return None

def _first_percent(parameters: dict, key: str) -> float | None:
    for item in parameters.get(key, []):
        match = PERCENT_RE.search(str(item))
        if match: return _number(match.group(1))
    return None

def _semantic_review(row: dict) -> dict:
    if not row.get("comparison_performed"):
        return {"status":"NOT_ASSESSED_NO_RELIABLE_MAPPING","material_indicators":[],"wording_or_structure_indicators":[],"conclusion":"Belum ada pembanding yang cukup andal; tidak dibuat kesimpulan deviasi."}
    signals = row.get("comparison_signals", {})
    material, wording = [], []
    if signals.get("time_or_money_values_differ"):
        material.append("Angka waktu/nilai/persentase terdeteksi berbeda; validasi trigger, unit, dan konteks.")
    if signals.get("conditions_or_exceptions_differ"):
        material.append("Pola syarat/negasi/pengecualian berbeda; periksa apakah hak atau remedy berubah.")
    left, right = signals.get("contract_obligation_signals", {}), signals.get("reference_obligation_signals", {})
    polarity = ("mandatory","permissive","prohibition")
    if any(left.get(k,0) != right.get(k,0) for k in polarity):
        material.append("Pola modal mandatory/permissive/prohibition berbeda; verifikasi subjek dan akibatnya.")
    if signals.get("party_reference_pattern_differs"):
        if set(signals.get("contract_parties_detected",[])) != set(signals.get("reference_parties_detected",[])):
            material.append("Pihak yang terdeteksi berbeda; verifikasi alokasi tanggung jawab.")
        else: wording.append("Frekuensi penyebutan pihak berbeda, tetapi himpunan pihak sama.")
    if signals.get("obligation_pattern_differs") and not any(left.get(k,0) != right.get(k,0) for k in polarity):
        wording.append("Jumlah sinyal kewajiban berbeda; belum membuktikan perubahan tingkat kewajiban.")
    status = "MATERIAL_DIFFERENCE_REVIEW" if material else "WORDING_OR_STRUCTURE_ONLY" if wording else "NO_DIFFERENCE_SIGNAL_DETECTED"
    conclusion = ("Ada indikator yang berpotensi mengubah hak/kewajiban dan wajib diperiksa pada teks lengkap." if material else "Tidak ditemukan indikator material dari sinyal yang tersedia; ini bukan bukti kesetaraan hukum." if not wording else "Perbedaan yang terdeteksi bersifat struktural/kuantitatif; jangan eskalasi sebagai deviasi material tanpa verifikasi.")
    return {"status":status,"material_indicators":material,"wording_or_structure_indicators":wording,"conclusion":conclusion}

DEFINITION_RE = re.compile(r"(?i)\\b(?:means|shall mean|berarti|didefinisikan sebagai)\\b")
INTERPRETATION_RE = re.compile(r"(?i)\\b(?:interpretation|penafsiran|judul klausul|headings|singular|plural|kata tunggal|kata jamak)\\b")
GOVERNING_LAW_RE = re.compile(r"(?i)\\b(?:governing law|governed by the laws|hukum yang berlaku|hukum republik|diatur dan ditafsirkan berdasarkan)\\b")
OPERATIVE_EXPOSURE_RE = re.compile(r"(?i)\\b(?:liquidated damages|delay damages|denda keterlambatan|liability cap|limitation of liability|pembatasan tanggung jawab|indemnity|ganti rugi|payment period|payment certificate|jatuh tempo pembayaran|pembayaran|termination|pemutusan|performance security|jaminan pelaksanaan|insurance|asuransi|extension of time|perpanjangan waktu|keterlambatan|retention|retensi|advance payment|uang muka)\\b")

def _clause_class(row: dict) -> str:
    text = " ".join(str(row.get(k, "")) for k in ("contract_heading", "contract_evidence"))
    if row.get("segment_type") == "PREAMBLE": return "PREAMBLE"
    if DEFINITION_RE.search(text) and len(text) < 700: return "DEFINITION"
    if INTERPRETATION_RE.search(text): return "INTERPRETATION"
    if GOVERNING_LAW_RE.search(text): return "GOVERNING_LAW"
    return "OPERATIVE_OR_OTHER"

def _calibrated_risk(row: dict, semantic: dict) -> dict:
    topics=set(row.get("contract_topics",[]))
    clause_class=_clause_class(row)
    if clause_class in {"PREAMBLE","DEFINITION","INTERPRETATION","GOVERNING_LAW"}:
        inherent, reason = 5, f"Jenis klausul {clause_class.lower()} tidak otomatis diberi eksposur operasional tinggi."
    elif topics & {"LIABILITY_AND_INDEMNITY","PAYMENT_AND_CASHFLOW","LD_AND_PERFORMANCE","TERMINATION_AND_SUSPENSION","TIME_AND_DELAY","INSURANCE_AND_SECURITY"} and OPERATIVE_EXPOSURE_RE.search(str(row.get("contract_evidence",""))):
        inherent, reason = 40, "Teks operatif memuat kontrol komersial/pelaksanaan yang perlu ditriase."
    elif topics: inherent, reason = 22, "Topik terdeteksi, tetapi bukti eksposur operatif spesifik masih terbatas."
    else: inherent, reason = 5, "Tidak ada topik eksposur material yang terdeteksi dari teks."
    n=len(semantic["material_indicators"]); deviation=min(60,25*n); score=min(100,inherent+deviation)
    high=(clause_class=="OPERATIVE_OR_OTHER" and inherent>=40 and n>=1)
    priority="HIGH" if high else "MEDIUM" if inherent>=22 or (n and clause_class=="OPERATIVE_OR_OTHER") else "STANDARD"
    return {"inherent_risk_score":inherent,"deviation_indicator_score":deviation,"risk_score":score,"risk_priority":priority,"risk_reasons":[reason]+semantic["material_indicators"],"risk_basis":"V35_OPERATIONAL_EVIDENCE_GATED","clause_class":clause_class}

def _commercial_exposure(rows: list[dict], contract_value: float | None, currency: str) -> dict:
    if not contract_value or contract_value<=0:
        return {"status":"CONTRACT_VALUE_REQUIRED","currency":currency,"contract_value":contract_value,"items":[],"note":"Masukkan nilai kontrak positif. Nilai ekstraksi tetap harus diverifikasi."}
    items=[]
    for row in rows:
        params=dict(row.get("contract_controls",{}).get("parameters",{}))
        if "RETENTION" not in params:
            retention_match=RETENTION_RE.search(row.get("contract_evidence",""))
            if retention_match: params["RETENTION"]=[retention_match.group(1)+" percent"]
        for key,label in (("LD_RATE","Indicative LD rate"),("LD_CAP","Indicative LD cap"),("LIABILITY_CAP","Indicative liability cap"),("ADVANCE_PAYMENT","Indicative advance payment"),("RETENTION","Indicative retention")):
            pct=_first_percent(params,key)
            if pct is not None:
                items.append({"clause":row.get("contract_clause"),"document":row.get("contract_document"),"control":key,"label":label,"percentage":pct,"indicative_amount":round(contract_value*pct/100,2),"currency":currency,"evidence":row.get("contract_evidence","")[:280],"qualification":"Indicative arithmetic only; validate base, trigger, period, cap, exclusions and wording."})
    return {"status":"ESTIMATES_AVAILABLE" if items else "NO_EXPLICIT_PERCENTAGE_DETECTED","currency":currency,"contract_value":contract_value,"items":items,"note":"Persentase eksplisit × nilai kontrak; bukan expected loss, cash-flow forecast, atau legal interpretation."}

ROLE_EVIDENCE = {
    "TIME_AND_DELAY": re.compile(r"(?i)\\b(?:extension of time|time for completion|delay|delayed|programme|milestone|perpanjangan waktu|keterlambatan|jadwal pelaksanaan)\\b"),
    "PAYMENT_AND_CASHFLOW": re.compile(r"(?i)\\b(?:payment|invoice|payment certificate|payment period|amount due|pembayaran|tagihan|sertifikat pembayaran|jatuh tempo)\\b"),
    "LD_AND_PERFORMANCE": re.compile(r"(?i)\\b(?:liquidated damages|delay damages|performance damages|denda keterlambatan)\\b"),
    "LIABILITY_AND_INDEMNITY": re.compile(r"(?i)\\b(?:limitation of liability|liability cap|indemnity|consequential loss|pembatasan tanggung jawab|ganti rugi)\\b"),
    "INSURANCE_AND_SECURITY": re.compile(r"(?i)\\b(?:insurance policy|insurance cover|performance security|advance payment security|asuransi|jaminan pelaksanaan)\\b"),
    "QUALITY_AND_DEFECTS": re.compile(r"(?i)\\b(?:defect|defects notification|non-conforming work|warranty|cacat|pekerjaan tidak sesuai)\\b"),
    "VARIATIONS_AND_CHANGE": re.compile(r"(?i)\\b(?:variation|change order|scope change|instruksi perubahan|perubahan pekerjaan)\\b"),
    "DISPUTES_AND_CLAIMS": re.compile(r"(?i)\\b(?:claim|notice of claim|dispute|klaim|pemberitahuan klaim|sengketa)\\b"),
    "TERMINATION_AND_SUSPENSION": re.compile(r"(?i)\\b(?:termination|suspension|terminate|pemutusan|penghentian sementara)\\b"),
}
def _cross_clause_analysis(rows: list[dict]) -> list[dict]:
    issues=[]
    for left,right in combinations(rows,2):
        if _clause_class(left)!="OPERATIVE_OR_OTHER" or _clause_class(right)!="OPERATIVE_OR_OTHER":
            continue
        left_text=str(left.get("contract_evidence",""))
        right_text=str(right.get("contract_evidence",""))
        lt,rt=set(left.get("contract_topics",[])),set(right.get("contract_topics",[]))
        for required,title,explanation in PAIR_RULES:
            roles=list(required)
            # A topic label alone is insufficient: each clause must contain
            # direct, role-specific textual evidence for a different interface side.
            left_roles=[role for role in roles if role in lt and ROLE_EVIDENCE.get(role) and ROLE_EVIDENCE[role].search(left_text)]
            right_roles=[role for role in roles if role in rt and ROLE_EVIDENCE.get(role) and ROLE_EVIDENCE[role].search(right_text)]
            if len(left_roles)==1 and len(right_roles)==1 and left_roles[0]!=right_roles[0] and {left_roles[0],right_roles[0]}==required:
                issues.append({"issue":title,"clauses":[f"{left.get('contract_clause')} — {left.get('contract_heading')}",f"{right.get('contract_clause')} — {right.get('contract_heading')}"],"explanation":explanation,"status":"INTERFACE_REVIEW_REQUIRED","not_a_conflict_finding":True,"evidence_roles":{str(left.get("contract_clause")):left_roles[0],str(right.get("contract_clause")):right_roles[0]}})
                break
    return issues

def analyse_contract_v33(contract_documents: list[dict], reference_documents: list[dict], contract_value: float | None=None, currency: str="IDR", top_k: int=5, min_candidate_score: float=0.30) -> dict:
    result=analyse_v32(contract_documents,reference_documents,top_k,min_candidate_score)
    for row in result["rows"]:
        semantic=_semantic_review(row); row["semantic_deviation_review"]=semantic; row.update(_calibrated_risk(row,semantic))
        row["management_recommendations"]=list(row.get("management_recommendations",[]))
        if semantic["material_indicators"]: row["management_recommendations"].append("Eskalasi indikator material kepada Contract Manager; verifikasi teks lengkap, definisi, pengecualian, dan cross-reference.")
        elif semantic["status"]=="WORDING_OR_STRUCTURE_ONLY": row["management_recommendations"].append("Jangan klasifikasikan sebagai deviasi material sebelum pemeriksaan konteks dan efek kontraktual.")
    result["commercial_exposure"]=_commercial_exposure(result["rows"],contract_value,currency)
    result["cross_clause_issues"]=_cross_clause_analysis(result["rows"])
    result["summary"].update({"high_risk_count":sum(r["risk_priority"]=="HIGH" for r in result["rows"]),"medium_risk_count":sum(r["risk_priority"]=="MEDIUM" for r in result["rows"]),"cross_clause_issue_count":len(result["cross_clause_issues"]),"material_deviation_review_count":sum(r["semantic_deviation_review"]["status"]=="MATERIAL_DIFFERENCE_REVIEW" for r in result["rows"])})
    result["version"]="3.5"
    result["warnings"].extend(["v3.5 membedakan indikator material dari perbedaan jumlah sinyal/struktur; klasifikasi tetap heuristik dan perlu review manusia.","Estimasi komersial hanya menghitung persentase eksplisit × nilai kontrak; bukan expected loss atau proyeksi arus kas.","Cross-clause analysis menunjukkan antarmuka yang perlu ditinjau, bukan konflik yang telah terbukti."])
    return result

def build_executive_report(result: dict, project_name: str="Contract Review") -> str:
    s=result.get("summary",{})
    lines=[f"# Executive Contract Risk Review — {project_name}","","**Engine:** AI Contract Intelligence v3.5","**Status:** Draft for management review — human validation mandatory","","## Executive summary",f"- Contract segments: {s.get('contract_clause_count',0)}",f"- Reliable reference mappings: {s.get('reliable_mapping_count',0)}",f"- High-priority triage: {s.get('high_risk_count',0)}",f"- Material deviation indicators: {s.get('material_deviation_review_count',0)}",f"- Cross-clause interfaces: {s.get('cross_clause_issue_count',0)}","","## Priority clauses"]
    ordered=sorted(result.get("rows",[]),key=lambda x:({"HIGH":0,"MEDIUM":1,"STANDARD":2}.get(x.get("risk_priority"),3),-x.get("risk_score",0)))
    for row in ordered:
        if row.get("risk_priority")=="STANDARD": continue
        sem=row.get("semantic_deviation_review",{})
        lines += [f"### {row.get('contract_clause')} — {row.get('contract_heading')} ({row.get('risk_priority')})",f"- Source: {row.get('contract_document')} · {row.get('contract_location')}",f"- Mapping: {row.get('mapping_confidence')} / {row.get('mapping_status')}",f"- Triage: {row.get('risk_score')}/100; inherent {row.get('inherent_risk_score')}; deviation {row.get('deviation_indicator_score')}",f"- Semantic review: {sem.get('status')}",f"- Evidence: {row.get('contract_evidence','')[:500]}"]
        lines += [f"- Indicator: {x}" for x in sem.get("material_indicators",[])]; lines.append("")
    lines += ["## Cross-clause interfaces"]
    if not result.get("cross_clause_issues"): lines.append("- No interface pair detected; this does not prove absence of interaction.")
    for issue in result.get("cross_clause_issues",[]): lines.append(f"- **{issue['issue']}** — {'; '.join(issue['clauses'])}: {issue['explanation']}")
    exposure=result.get("commercial_exposure",{})
    lines += ["","## Commercial exposure (indicative)",f"- Status: {exposure.get('status')}",f"- Currency: {exposure.get('currency')}; contract value: {exposure.get('contract_value')}"]
    for item in exposure.get("items",[]): lines.append(f"- {item['clause']} {item['control']}: {item['percentage']}% ≈ {item['currency']} {item['indicative_amount']:,.2f}")
    lines += ["","## Management actions","1. Contract Manager validates each material indicator against the complete clause, definitions and cross-references.","2. Commercial/Finance validates monetary base, units, triggers, caps, exclusions and assumptions.","3. Planning/Project validates schedule interfaces using the approved baseline and project data.","4. Legal counsel reviews legal effect and negotiation position before formal decisions.","","> Decision-support draft only; not legal advice, FIDIC certification, probability of loss, or expected-loss valuation."]
    return chr(10).join(lines)
