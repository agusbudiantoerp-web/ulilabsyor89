"""CV-driven job recommendation engine for Job Hub.

Combines evidence extracted from the candidate CV with explicit career-track
preferences. Scores are explainable heuristics, not hiring probabilities.
"""
import re
from collections import Counter

ROLE_CATALOG = {
    "Mining & Operations Leadership": [
        "Production Manager", "Mining Operations Manager", "Mine Superintendent",
        "Mining Manager", "Plant Manager", "Site Manager", "Operations Superintendent",
    ],
    "Construction & Civil Project Management": [
        "Construction Manager", "Civil Project Manager", "Project Manager",
        "Site Manager", "Project Control Manager", "Infrastructure Manager",
    ],
    "Investment & Finance (career transition)": [
        "Investment Operations Analyst", "Junior Equity Research Analyst",
        "Financial Analyst", "Investment Analyst", "Corporate Finance Analyst",
    ],
}

SKILL_TAXONOMY = {
    "mining": ["mining", "tambang", "coal", "batubara", "pit", "open pit", "mine"],
    "production": ["production", "produksi", "target produksi", "productivity", "produktivitas"],
    "operations": ["operations", "operasional", "operasi", "operational", "site operations"],
    "leadership": ["leadership", "memimpin", "leader", "supervisor", "manager", "manajer", "kepala"],
    "safety": ["safety", "k3", "hse", "ohs", "incident", "keselamatan"],
    "fleet_hauling": ["fleet", "hauling", "truck", "excavator", "alat berat", "heavy equipment"],
    "plant": ["plant", "processing", "processing plant", "crushing", "crusher"],
    "cost_control": ["cost control", "budget", "cost", "biaya", "opex", "capex"],
    "contract": ["contract", "kontrak", "vendor", "contractor", "subcontractor"],
    "construction": ["construction", "konstruksi", "civil", "sipil", "infrastruktur"],
    "project_management": ["project management", "project manager", "manajemen proyek", "project control"],
    "engineering": ["engineering", "technical", "teknis", "drawing", "design"],
    "finance": ["finance", "financial", "keuangan", "accounting", "akuntansi"],
    "investment": ["investment", "investasi", "equity", "valuation", "portfolio", "saham"],
    "research": ["research", "analyst", "analysis", "analisis", "financial modeling", "dcf"],
    "reporting": ["reporting", "laporan", "dashboard", "kpi", "performance"],
}

ROLE_SKILLS = {
    "Production Manager": {"mining", "production", "operations", "leadership", "safety", "cost_control"},
    "Mining Operations Manager": {"mining", "production", "operations", "leadership", "safety", "fleet_hauling", "cost_control"},
    "Mine Superintendent": {"mining", "production", "operations", "leadership", "safety", "fleet_hauling"},
    "Mining Manager": {"mining", "production", "operations", "leadership", "safety", "cost_control", "contract"},
    "Plant Manager": {"plant", "production", "operations", "leadership", "safety", "cost_control"},
    "Site Manager": {"operations", "leadership", "safety", "contract", "cost_control", "construction"},
    "Operations Superintendent": {"operations", "leadership", "production", "safety", "cost_control"},
    "Construction Manager": {"construction", "project_management", "leadership", "contract", "cost_control", "safety"},
    "Civil Project Manager": {"construction", "project_management", "engineering", "leadership", "contract", "cost_control"},
    "Project Manager": {"project_management", "leadership", "contract", "cost_control", "reporting"},
    "Project Control Manager": {"project_management", "reporting", "cost_control", "contract", "engineering"},
    "Infrastructure Manager": {"construction", "project_management", "leadership", "contract", "cost_control"},
    "Investment Operations Analyst": {"finance", "investment", "reporting", "research"},
    "Junior Equity Research Analyst": {"finance", "investment", "research", "reporting"},
    "Financial Analyst": {"finance", "research", "reporting", "cost_control"},
    "Investment Analyst": {"finance", "investment", "research", "reporting"},
    "Corporate Finance Analyst": {"finance", "research", "reporting", "cost_control"},
}

def _norm(value):
    return re.sub(r"\\s+", " ", str(value or "").lower()).strip()

def extract_candidate_profile(cv_text, preferred_track=None):
    text = _norm(cv_text)
    detected = {}
    evidence = {}
    for skill, terms in SKILL_TAXONOMY.items():
        hits = [term for term in terms if _norm(term) in text]
        if hits:
            detected[skill] = min(1.0, 0.35 + 0.2 * len(hits))
            evidence[skill] = hits[:5]

    years = []
    for match in re.finditer(r"(\\d{1,2})\\s*\\+?\\s*(?:years?|tahun)", text):
        years.append(int(match.group(1)))
    seniority_years = max(years) if years else None

    inferred_tracks = []
    if len({"mining", "production", "operations"} & set(detected)) >= 2:
        inferred_tracks.append("Mining & Operations Leadership")
    if len({"construction", "project_management", "engineering"} & set(detected)) >= 2:
        inferred_tracks.append("Construction & Civil Project Management")
    if len({"finance", "investment", "research"} & set(detected)) >= 2:
        inferred_tracks.append("Investment & Finance (career transition)")

    tracks = list(dict.fromkeys(([preferred_track] if preferred_track in ROLE_CATALOG else []) + inferred_tracks))
    if not tracks:
        tracks = [preferred_track] if preferred_track in ROLE_CATALOG else ["Mining & Operations Leadership"]

    roles = []
    for track in tracks:
        for role in ROLE_CATALOG[track]:
            roles.append(role)
    roles = list(dict.fromkeys(roles))

    return {
        "skills": detected,
        "evidence": evidence,
        "years_detected": seniority_years,
        "tracks": tracks,
        "recommended_roles": roles[:12],
        "profile_text": text[:12000],
    }


def build_search_queries(profile, preferred_track=None, max_queries=8):
    roles = list(profile.get("recommended_roles", []))
    if preferred_track in ROLE_CATALOG:
        preferred_roles = ROLE_CATALOG[preferred_track]
        roles = list(dict.fromkeys(preferred_roles[:4] + roles))
    return roles[:max_queries]


def score_job(job, profile, preferred_track=None, preferred_location="Indonesia"):
    title = _norm(job.get("Posisi", ""))
    tags = _norm(job.get("Tags", ""))
    location = _norm(job.get("Lokasi", ""))
    company = _norm(job.get("Perusahaan", ""))
    skills = set(profile.get("skills", {}))
    text = " ".join([title, tags, company])

    role_scores = []
    for role in profile.get("recommended_roles", []):
        role_terms = set(_norm(role).split())
        title_terms = set(title.split())
        overlap = len(role_terms & title_terms) / max(1, len(role_terms))
        if overlap:
            role_scores.append(overlap)
    role_fit = max(role_scores, default=0.0)

    role_skill_sets = [ROLE_SKILLS.get(role, set()) for role in profile.get("recommended_roles", [])]
    relevant_skills = set().union(*role_skill_sets) if role_skill_sets else set()
    matched_skills = [skill for skill in skills & relevant_skills if any(_norm(term) in text for term in SKILL_TAXONOMY[skill])]
    skill_fit = len(matched_skills) / max(1, len(relevant_skills))
    evidence_fit = min(1.0, len(matched_skills) / 5)

    location_fit = 1.0 if preferred_location and _norm(preferred_location) in location else (
        0.65 if any(x in location for x in ["indonesia", "remote", "jakarta"]) else 0.25
    )

    # Explicit preference contributes, but CV evidence remains the largest signal.
    preference_fit = 1.0 if preferred_track and any(
        role.lower() in title for role in ROLE_CATALOG.get(preferred_track, [])
    ) else 0.35

    score = round(100 * (
        0.30 * role_fit + 0.30 * skill_fit + 0.20 * evidence_fit
        + 0.10 * location_fit + 0.10 * preference_fit
    ))
    matched = [skill.replace("_", " ").title() for skill in matched_skills]
    reasons = []
    if role_fit >= 0.35:
        reasons.append("jabatan searah dengan target kandidat")
    if matched:
        reasons.append("kata kunci CV cocok: " + ", ".join(matched[:5]))
    if location_fit >= 0.65:
        reasons.append("lokasi relatif sesuai")
    if not reasons:
        reasons.append("kecocokan awal rendah; periksa persyaratan lengkap")
    gaps = sorted(relevant_skills - skills)
    return {
        "Skor CV": score,
        "Alasan rekomendasi": "; ".join(reasons),
        "Skill terdeteksi": ", ".join(matched) if matched else "-",
        "Potensi gap": ", ".join(x.replace("_", " ") for x in gaps[:6]) if gaps else "-",
        "Rekomendasi": "Prioritas tinggi" if score >= 65 else ("Tinjau" if score >= 40 else "Rendah"),
    }


def rank_jobs(jobs, profile, preferred_track=None, preferred_location="Indonesia"):
    ranked = []
    for item in jobs:
        row = dict(item)
        row.update(score_job(row, profile, preferred_track, preferred_location))
        ranked.append(row)
    return sorted(ranked, key=lambda x: x["Skor CV"], reverse=True)
