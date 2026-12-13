"""Explainable dual-input career recommendation engine.

The engine combines (1) evidence found in a candidate CV and (2) the
candidate's explicit career priorities. Scores rank opportunities; they are
not hiring probabilities. No credential or experience is inferred as fact
unless supported by the CV text.
"""
import re

ROLE_CATALOG = {
    "Mining & Operations Leadership": [
        "Production Manager", "Mining Operations Manager", "Mine Superintendent",
        "Mining Manager", "Mining Superintendent", "Plant Manager", "Site Manager",
        "Operations Superintendent", "Production Superintendent", "Pit Manager",
    ],
    "Construction & Civil Project Management": [
        "Construction Manager", "Civil Project Manager", "Project Manager",
        "Site Manager", "Project Control Manager", "Infrastructure Manager",
        "Project Construction Manager", "Civil Superintendent",
    ],
    "Investment & Finance (career transition)": [
        "Investment Operations Analyst", "Junior Equity Research Analyst",
        "Financial Analyst", "Investment Analyst", "Corporate Finance Analyst",
        "Research Associate", "Investment Associate",
    ],
}

SKILL_TAXONOMY = {
    "mining": ["mining", "tambang", "coal", "batubara", "pit", "open pit", "mine"],
    "production": ["production", "produksi", "target produksi", "productivity", "produktivitas"],
    "operations": ["operations", "operasional", "operasi", "operational", "site operations"],
    "leadership": ["leadership", "memimpin", "leader", "supervisor", "manager", "manajer", "kepala"],
    "safety": ["safety", "k3", "hse", "ohs", "incident", "keselamatan"],
    "fleet_hauling": ["fleet", "hauling", "truck", "excavator", "alat berat", "heavy equipment"],
    "plant": ["plant", "processing", "crushing", "crusher"],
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
    "Mining Superintendent": {"mining", "production", "operations", "leadership", "safety", "fleet_hauling"},
    "Plant Manager": {"plant", "production", "operations", "leadership", "safety", "cost_control"},
    "Site Manager": {"operations", "leadership", "safety", "contract", "cost_control", "construction"},
    "Operations Superintendent": {"operations", "leadership", "production", "safety", "cost_control"},
    "Production Superintendent": {"mining", "production", "operations", "leadership", "safety"},
    "Pit Manager": {"mining", "production", "operations", "leadership", "safety", "fleet_hauling"},
    "Construction Manager": {"construction", "project_management", "leadership", "contract", "cost_control", "safety"},
    "Civil Project Manager": {"construction", "project_management", "engineering", "leadership", "contract", "cost_control"},
    "Project Manager": {"project_management", "leadership", "contract", "cost_control", "reporting"},
    "Project Control Manager": {"project_management", "reporting", "cost_control", "contract", "engineering"},
    "Infrastructure Manager": {"construction", "project_management", "leadership", "contract", "cost_control"},
    "Project Construction Manager": {"construction", "project_management", "leadership", "contract", "cost_control"},
    "Civil Superintendent": {"construction", "engineering", "leadership", "safety", "project_management"},
    "Investment Operations Analyst": {"finance", "investment", "reporting", "research"},
    "Junior Equity Research Analyst": {"finance", "investment", "research", "reporting"},
    "Financial Analyst": {"finance", "research", "reporting", "cost_control"},
    "Investment Analyst": {"finance", "investment", "research", "reporting"},
    "Corporate Finance Analyst": {"finance", "research", "reporting", "cost_control"},
    "Research Associate": {"finance", "investment", "research", "reporting"},
    "Investment Associate": {"finance", "investment", "research", "reporting"},
}

TRACK_KEYWORDS = {
    "Mining & Operations Leadership": {"mining", "production", "operations", "safety", "fleet_hauling", "plant"},
    "Construction & Civil Project Management": {"construction", "project_management", "engineering", "contract"},
    "Investment & Finance (career transition)": {"finance", "investment", "research", "reporting"},
}

TRACK_ALIASES = {
    "mining": "Mining & Operations Leadership",
    "tambang": "Mining & Operations Leadership",
    "construction": "Construction & Civil Project Management",
    "civil": "Construction & Civil Project Management",
    "finance": "Investment & Finance (career transition)",
    "investment": "Investment & Finance (career transition)",
}

def _norm(value):
    return re.sub(r"\s+", " ", str(value or "").lower()).strip()

def _track_for_text(value):
    text = _norm(value)
    # Explicit role-title evidence is stronger than broad keyword counts.
    for track, roles in ROLE_CATALOG.items():
        for role in roles:
            if _norm(role) in text:
                return track
    hits = []
    for track, keywords in TRACK_KEYWORDS.items():
        score = sum(1 for skill in keywords for term in SKILL_TAXONOMY[skill] if _norm(term) in text)
        if score:
            hits.append((score, track))
    return max(hits, default=(0, None))[1]

def extract_candidate_profile(cv_text, preferred_track=None, priority_weights=None):
    text = _norm(cv_text)
    detected, evidence = {}, {}
    for skill, terms in SKILL_TAXONOMY.items():
        hits = [term for term in terms if _norm(term) in text]
        if hits:
            detected[skill] = min(1.0, 0.35 + 0.15 * len(hits))
            evidence[skill] = hits[:6]

    year_matches = [int(m.group(1)) for m in re.finditer(r"(\d{1,2})\s*\+?\s*(?:years?|tahun)", text)]
    seniority_years = max(year_matches) if year_matches else None

    inferred_tracks = []
    for track, required in TRACK_KEYWORDS.items():
        if len(required & set(detected)) >= (2 if "Investment" in track else 2):
            inferred_tracks.append(track)

    weights = dict(priority_weights or {})
    if preferred_track in ROLE_CATALOG and preferred_track not in weights:
        weights[preferred_track] = 5
    for track in ROLE_CATALOG:
        weights.setdefault(track, 1)
    ordered_tracks = sorted(ROLE_CATALOG, key=lambda t: (weights.get(t, 1), t in inferred_tracks), reverse=True)
    tracks = list(dict.fromkeys(([preferred_track] if preferred_track in ROLE_CATALOG else []) + inferred_tracks + ordered_tracks))
    roles = []
    for track in tracks:
        roles.extend(ROLE_CATALOG[track])
    roles = list(dict.fromkeys(roles))

    return {
        "skills": detected, "evidence": evidence, "years_detected": seniority_years,
        "tracks": tracks, "inferred_tracks": inferred_tracks,
        "priority_weights": weights, "recommended_roles": roles[:20],
        "profile_text": text[:16000],
    }

def build_search_queries(profile, preferred_track=None, max_queries=8, priority_weights=None):
    weights = dict(priority_weights or profile.get("priority_weights", {}))
    tracks = sorted(ROLE_CATALOG, key=lambda t: weights.get(t, 1), reverse=True)
    roles = []
    if preferred_track in ROLE_CATALOG:
        roles.extend(ROLE_CATALOG[preferred_track][:3])
    for track in tracks:
        roles.extend(ROLE_CATALOG[track][:3])
    roles.extend(profile.get("recommended_roles", []))
    return list(dict.fromkeys(roles))[:max_queries]

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia",
              priority_weights=None):
    title = _norm(job.get("Posisi", ""))
    tags = _norm(job.get("Tags", ""))
    description = _norm(job.get("Deskripsi", job.get("Description", "")))
    location = _norm(job.get("Lokasi", ""))
    company = _norm(job.get("Perusahaan", ""))
    job_text = " ".join([title, tags, description, company])
    cv_skills = set(profile.get("skills", {}))
    weights = dict(priority_weights or profile.get("priority_weights", {}))

    detected_track = _track_for_text(job_text)
    title_role = max(
        (len(set(_norm(role).split()) & set(title.split())) / max(1, len(set(_norm(role).split())))
         for role in ROLE_CATALOG.get(detected_track, [])), default=0.0
    ) if detected_track else 0.0
    title_role = max(title_role, max(
        (len(set(_norm(role).split()) & set(title.split())) / max(1, len(set(_norm(role).split())))
         for role in profile.get("recommended_roles", [])), default=0.0
    ))

    role_skills = set()
    candidate_roles = ROLE_CATALOG.get(detected_track, []) if detected_track else profile.get("recommended_roles", [])
    generic = {"manager", "analyst", "associate", "superintendent", "project"}
    role_matches = []
    for role in candidate_roles:
        tokens = {token for token in _norm(role).split() if len(token) > 3 and token not in generic}
        if _norm(role) in title or (tokens and len(tokens & set(title.split())) / len(tokens) >= 0.5):
            role_matches.append(role)
    for role in role_matches:
        role_skills.update(ROLE_SKILLS.get(role, set()))
    if not role_skills and detected_track:
        role_skills = set(TRACK_KEYWORDS[detected_track])
    if not role_skills:
        role_skills = set(cv_skills)

    matched = sorted(cv_skills & role_skills)
    skill_fit = len(matched) / max(1, len(role_skills))
    evidence_fit = sum(profile.get("skills", {}).get(skill, 0) for skill in matched) / max(1, len(role_skills))
    cv_fit = 0.70 * skill_fit + 0.30 * evidence_fit

    track = detected_track or preferred_track
    priority = max(1, min(5, int(weights.get(track, 1)))) if track else 1
    preference_fit = (priority - 1) / 4
    if preferred_track and track == preferred_track:
        preference_fit = min(1.0, preference_fit + 0.15)

    loc = _norm(preferred_location)
    location_fit = 1.0 if loc and (loc in location or location in loc) else (
        0.75 if any(x in location for x in ["indonesia", "remote", "jakarta"]) else 0.35
    )
    title_fit = min(1.0, title_role)
    score = round(100 * (0.40 * cv_fit + 0.30 * preference_fit + 0.20 * title_fit + 0.10 * location_fit))

    gaps = sorted(role_skills - cv_skills)
    matched_labels = [s.replace("_", " ").title() for s in matched]
    reasons = []
    if detected_track:
        reasons.append("kelompok jabatan: " + detected_track)
    if matched_labels:
        reasons.append("bukti CV cocok: " + ", ".join(matched_labels[:5]))
    if preferred_track and track == preferred_track:
        reasons.append("sesuai jalur pilihan utama Anda")
    if location_fit >= 0.75:
        reasons.append("lokasi sesuai/berpotensi sesuai")
    if not reasons:
        reasons.append("kecocokan awal terbatas; baca syarat wajib")
    if "Investment & Finance" in (track or "") and len(cv_skills & {"finance", "investment", "research"}) < 2:
        reasons.append("jalur transisi: validasi persyaratan entry-level dan bukti kemampuan finance")

    return {
        "Skor Gabungan": score,
        "Skor CV": round(cv_fit * 100),
        "Skor Preferensi": round(preference_fit * 100),
        "Skor Jabatan": round(title_fit * 100),
        "Skor Lokasi": round(location_fit * 100),
        "Jalur Rekomendasi": track or "Perlu ditinjau manual",
        "Alasan rekomendasi": "; ".join(reasons),
        "Skill terdeteksi": ", ".join(matched_labels) if matched_labels else "-",
        "Potensi gap": ", ".join(s.replace("_", " ") for s in gaps[:8]) if gaps else "-",
        "Rekomendasi": "Prioritas tinggi" if score >= 68 else ("Tinjau" if score >= 45 else "Rendah"),
    }

def rank_jobs(jobs, profile, preferred_track=None, preferred_location="Indonesia",
              priority_weights=None):
    ranked = []
    for item in jobs:
        row = dict(item)
        row.update(score_job(row, profile, preferred_track, preferred_location, priority_weights))
        ranked.append(row)
    return sorted(ranked, key=lambda x: x["Skor Gabungan"], reverse=True)
