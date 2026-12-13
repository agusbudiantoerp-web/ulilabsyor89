"""Dual-input career recommendation engine for Job Hub.

Inputs:
1) CV evidence (skills, experience signals, and transferable capabilities).
2) Explicit candidate priorities (preferred track and adjustable track weights).

The score is an explainable shortlist priority, never a hiring probability.
Missing CV evidence is labelled as unverified, not as proof that a candidate
does not possess a skill.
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
        "Mining Finance Analyst", "Investment Operations Analyst",
        "Junior Equity Research Analyst", "Investment Analyst",
        "Corporate Finance Analyst", "Mining Commercial Analyst",
        "Cost Control Analyst", "Project Controls Analyst", "FP&A Analyst",
        "Financial Analyst", "Research Associate", "Investment Associate",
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
    "finance": ["finance", "financial", "keuangan", "accounting", "akuntansi", "fp&a"],
    "investment": ["investment", "investasi", "equity", "valuation", "portfolio", "saham"],
    "research": ["research", "analyst", "analysis", "analisis", "financial modeling", "dcf"],
    "reporting": ["reporting", "laporan", "dashboard", "kpi", "performance"],
    "commercial": ["commercial", "komersial", "procurement", "tender", "business case"],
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
    "Mining Finance Analyst": {"mining", "finance", "cost_control", "reporting"},
    "Mining Commercial Analyst": {"mining", "commercial", "cost_control", "contract", "reporting"},
    "Cost Control Analyst": {"cost_control", "reporting", "finance", "project_management"},
    "Project Controls Analyst": {"project_management", "reporting", "cost_control", "finance"},
    "FP&A Analyst": {"finance", "cost_control", "reporting", "research"},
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
    "Investment & Finance (career transition)": {"finance", "investment", "research", "reporting", "commercial"},
}

TRANSFERABLE_SKILLS = {
    "Investment & Finance (career transition)": {
        "cost_control": "cost analysis and budgeting",
        "reporting": "management reporting and KPI analysis",
        "commercial": "commercial and contract evaluation",
        "project_management": "project economics and control",
        "leadership": "stakeholder and team management",
    }
}

GENERIC_TITLE_WORDS = {"manager", "analyst", "associate", "superintendent", "project", "senior", "junior"}

def _norm(value):
    return re.sub(r"\s+", " ", str(value or "").lower()).strip()

def _tokens(value):
    return {word for word in re.findall(r"[a-z0-9]+", _norm(value)) if len(word) > 2}

def _track_for_text(value):
    text = _norm(value)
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

def _experience_years(text):
    patterns = [
        r"(\d{1,2})\s*\+?\s*(?:years? of experience|years? experience|tahun pengalaman)",
        r"(?:experience|pengalaman kerja|pengalaman)\D{0,35}(\d{1,2})\s*\+?\s*(?:years?|tahun)",
    ]
    values = []
    for pattern in patterns:
        values.extend(int(match) for match in re.findall(pattern, text))
    return max(values) if values else None

def extract_candidate_profile(cv_text, preferred_track=None, priority_weights=None, candidate_context=None):
    text = _norm(cv_text)
    detected, evidence = {}, {}
    for skill, terms in SKILL_TAXONOMY.items():
        hits = [term for term in terms if _norm(term) in text]
        if hits:
            detected[skill] = min(1.0, 0.35 + 0.15 * len(hits))
            evidence[skill] = hits[:6]

    years = _experience_years(text)
    context = dict(candidate_context or {})
    declared_years = context.get("declared_experience_years")
    if years is None and isinstance(declared_years, int) and 0 < declared_years <= 50:
        years = declared_years
    inferred_tracks = [
        track for track, required in TRACK_KEYWORDS.items()
        if len(required & set(detected)) >= 2
    ]
    context_tracks = [track for track in context.get("background_tracks", []) if track in ROLE_CATALOG]
    weights = dict(priority_weights or {})
    for track in ROLE_CATALOG:
        weights[track] = max(1, min(5, int(weights.get(track, 1))))
    if preferred_track in ROLE_CATALOG:
        weights[preferred_track] = max(weights.get(preferred_track, 1), 1)

    ordered_tracks = sorted(
        ROLE_CATALOG,
        key=lambda track: (weights.get(track, 1), track in inferred_tracks),
        reverse=True,
    )
    tracks = list(dict.fromkeys(
        ([preferred_track] if preferred_track in ROLE_CATALOG else []) + inferred_tracks + context_tracks + ordered_tracks
    ))
    roles = list(dict.fromkeys(role for track in tracks for role in ROLE_CATALOG[track]))

    transferable = {
        skill: label for skill, label in TRANSFERABLE_SKILLS.get(
            "Investment & Finance (career transition)", {}
        ).items() if skill in detected
    }
    finance_ready = len(set(detected) & {"finance", "investment", "research"}) >= 2
    if not finance_ready and transferable:
        transition_note = "Peluang jembatan: gunakan pengalaman cost, reporting, komersial, atau project control untuk masuk ke fungsi finance."
    elif finance_ready:
        transition_note = "CV menunjukkan sebagian bukti kompetensi finance/investment; validasi kedalaman analisis dan hasil kerja."
    else:
        transition_note = "Finance/investment adalah jalur transisi; bukti teknis finance masih perlu diperkuat."

    return {
        "skills": detected,
        "evidence": evidence,
        "years_detected": years,
        "tracks": tracks,
        "inferred_tracks": inferred_tracks,
        "context_tracks": context_tracks,
        "years_source": "CV" if _experience_years(text) is not None else ("profil kandidat" if years is not None else "belum terdeteksi"),
        "priority_weights": weights,
        "recommended_roles": roles[:24],
        "transferable_skills": transferable,
        "finance_readiness": "Evidence detected" if finance_ready else "Career transition",
        "transition_note": transition_note,
        "candidate_context": context,
        "profile_text": text[:16000],
    }

def build_search_queries(profile, preferred_track=None, max_queries=8, priority_weights=None):
    weights = dict(priority_weights or profile.get("priority_weights", {}))
    ranked_tracks = sorted(ROLE_CATALOG, key=lambda track: weights.get(track, 1), reverse=True)
    roles = []
    if preferred_track in ROLE_CATALOG:
        roles.extend(ROLE_CATALOG[preferred_track])
    for track in ranked_tracks:
        roles.extend(ROLE_CATALOG[track])
    return list(dict.fromkeys(roles))[:max_queries]

def _seniority_fit(title, years):
    tokens = _tokens(title)
    if any(word in tokens for word in {"director", "vp", "chief", "head"}):
        return 55 if years is None or years < 10 else 90
    if any(word in tokens for word in {"manager", "superintendent", "lead"}):
        return 85 if years is None else (100 if years >= 5 else 55)
    if any(word in tokens for word in {"senior", "principal"}):
        return 85 if years is None else (95 if years >= 5 else 60)
    if any(word in tokens for word in {"junior", "graduate", "intern", "entry"}):
        return 75 if years is None else (65 if years >= 5 else 95)
    # Analyst/associate roles can be valid transition points for experienced career changers.
    return 85 if years is not None else 70

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    title = _norm(job.get("Posisi", ""))
    tags = _norm(job.get("Tags", ""))
    description = _norm(job.get("Deskripsi", job.get("Description", "")))
    location = _norm(job.get("Lokasi", ""))
    company = _norm(job.get("Perusahaan", ""))
    job_text = " ".join([title, tags, description, company])
    cv_skills = set(profile.get("skills", {}))
    weights = dict(priority_weights or profile.get("priority_weights", {}))

    detected_track = _track_for_text(" ".join([title, tags]))
    title_tokens = _tokens(title)
    candidate_roles = ROLE_CATALOG.get(detected_track, []) if detected_track else profile.get("recommended_roles", [])
    title_role = max((
        len(title_tokens & (_tokens(role) - GENERIC_TITLE_WORDS)) /
        max(1, len(_tokens(role) - GENERIC_TITLE_WORDS))
        for role in candidate_roles
    ), default=0.0)
    if detected_track is None:
        detected_track = _track_for_text(job_text)

    role_matches = []
    for role in candidate_roles:
        role_tokens = _tokens(role) - GENERIC_TITLE_WORDS
        if _norm(role) in title or (role_tokens and len(role_tokens & title_tokens) / len(role_tokens) >= 0.5):
            role_matches.append(role)
    role_skills = set().union(*(ROLE_SKILLS.get(role, set()) for role in role_matches)) if role_matches else set()
    if not role_skills and detected_track:
        role_skills = set(TRACK_KEYWORDS[detected_track])
    if not role_skills:
        role_skills = set(cv_skills)

    matched = sorted(cv_skills & role_skills)
    skill_fit = len(matched) / max(1, len(role_skills))
    evidence_fit = sum(profile.get("skills", {}).get(skill, 0) for skill in matched) / max(1, len(role_skills))
    cv_fit = 0.70 * skill_fit + 0.30 * evidence_fit

    track = detected_track or preferred_track
    preference_weight = max(1, min(5, int(weights.get(track, 1)))) if track else 1
    preference_fit = (preference_weight - 1) / 4
    if preferred_track and track == preferred_track:
        preference_fit = min(1.0, preference_fit + 0.10)

    location_preference = _norm(preferred_location)
    if not location or location in {"tidak disebutkan", "not specified"}:
        location_fit = 0.55
    elif location_preference and (location_preference in location or location in location_preference):
        location_fit = 1.0
    elif any(term in location for term in {"indonesia", "remote", "jakarta"}):
        location_fit = 0.75
    else:
        location_fit = 0.30

    seniority_fit = _seniority_fit(title, profile.get("years_detected"))
    title_fit = min(1.0, title_role)
    score = round(100 * (
        0.35 * cv_fit + 0.25 * preference_fit + 0.20 * title_fit +
        0.10 * (seniority_fit / 100) + 0.10 * location_fit
    ))

    gaps = sorted(role_skills - cv_skills)
    matched_labels = [skill.replace("_", " ").title() for skill in matched]
    gap_labels = [skill.replace("_", " ").title() for skill in gaps]
    reasons = []
    if detected_track:
        reasons.append("kelompok jabatan: " + detected_track)
    if matched_labels:
        reasons.append("kompetensi CV terkait: " + ", ".join(matched_labels[:5]))
    if preferred_track and track == preferred_track:
        reasons.append("sesuai jalur pilihan utama")
    if preference_weight >= 4:
        reasons.append("jalur ini mendapat prioritas tinggi dari kandidat")
    if seniority_fit >= 85:
        reasons.append("level jabatan tampak sejalan dengan sinyal senioritas")
    if not reasons:
        reasons.append("kecocokan awal terbatas; tinjau persyaratan wajib")

    if track == "Investment & Finance (career transition)":
        finance_evidence = cv_skills & {"finance", "investment", "research"}
        if len(finance_evidence) < 2:
            reasons.append("jalur transisi; pertimbangkan peran jembatan cost control, commercial, project controls, atau finance operations")

    if not description.strip():
        reasons.append("deskripsi lowongan tidak tersedia; skor skill masih berbasis judul/tag")

    development = gap_labels[:5]
    return {
        "Skor Gabungan": score,
        "Skor CV": round(cv_fit * 100),
        "Skor Preferensi": round(preference_fit * 100),
        "Skor Jabatan": round(title_fit * 100),
        "Skor Senioritas": seniority_fit,
        "Skor Lokasi": round(location_fit * 100),
        "Jalur Rekomendasi": track or "Perlu ditinjau manual",
        "Alasan rekomendasi": "; ".join(reasons),
        "Skill terdeteksi": ", ".join(matched_labels) if matched_labels else "-",
        "Belum terbukti di CV": ", ".join(gap_labels) if gap_labels else "-",
        "Prioritas pengembangan": ", ".join(development) if development else "-",
        "Rekomendasi": "Prioritas tinggi" if score >= 68 else ("Tinjau" if score >= 45 else "Rendah"),
    }

def rank_jobs(jobs, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    ranked = []
    for item in jobs:
        row = dict(item)
        row.update(score_job(row, profile, preferred_track, preferred_location, priority_weights))
        ranked.append(row)
    return sorted(ranked, key=lambda item: item["Skor Gabungan"], reverse=True)


# --- Career strategy and evidence-quality layer (v2) -------------------------
CAREER_PATHWAYS = {
    "Investment & Finance (career transition)": [
        {"stage": "Bridge", "roles": ["Mining Finance Analyst", "Mining Commercial Analyst", "Cost Control Analyst", "Project Controls Analyst"], "purpose": "Memanfaatkan pemahaman operasi, biaya, kontrak, proyek, dan KPI sebagai pintu masuk ke fungsi keuangan."},
        {"stage": "Transition", "roles": ["FP&A Analyst", "Financial Analyst", "Investment Operations Analyst"], "purpose": "Memperkuat budgeting, forecasting, financial statements, reconciliation, reporting, dan analisis bisnis."},
        {"stage": "Target", "roles": ["Junior Equity Research Analyst", "Investment Analyst", "Research Associate"], "purpose": "Membangun kemampuan analisis emiten, laporan keuangan, valuasi, investment thesis, dan komunikasi riset."},
    ],
    "Mining & Operations Leadership": [
        {"stage": "Core", "roles": ["Production Manager", "Mine Superintendent", "Mining Operations Manager"], "purpose": "Mengoptimalkan pengalaman produksi, keselamatan, produktivitas, biaya, dan kepemimpinan."},
        {"stage": "Leadership", "roles": ["Mining Manager", "Operations Manager", "Site Manager"], "purpose": "Memperluas tanggung jawab ke strategi site, anggaran, kontrak, people, dan kinerja bisnis."},
    ],
    "Construction & Civil Project Management": [
        {"stage": "Core", "roles": ["Civil Project Manager", "Construction Manager", "Project Control Manager"], "purpose": "Menggunakan pengalaman sipil, pelaksanaan proyek, pengendalian biaya, mutu, waktu, dan kontrak."},
        {"stage": "Leadership", "roles": ["Project Director", "Infrastructure Manager", "Site Manager"], "purpose": "Mengembangkan kendali portofolio proyek, komersial, risiko, dan stakeholder."},
    ],
}

def build_career_strategy(profile, preferred_track=None, priority_weights=None):
    """Create a staged, explainable career path from candidate evidence and preferences."""
    weights = dict(priority_weights or profile.get("priority_weights", {}))
    ranked = sorted(ROLE_CATALOG, key=lambda t: weights.get(t, 1), reverse=True)
    primary = preferred_track if preferred_track in ROLE_CATALOG else ranked[0]
    pathways = CAREER_PATHWAYS.get(primary, CAREER_PATHWAYS["Mining & Operations Leadership"])
    skills = set(profile.get("skills", {}))
    if primary == "Investment & Finance (career transition)":
        bridge = ["cost_control", "reporting", "commercial", "project_management"]
        gaps = [x for x in ["finance", "research", "investment"] if x not in skills]
        bridge_evidence = [x for x in bridge if x in skills]
        focus = [
            "Memahami hubungan laba rugi, neraca, dan arus kas.",
            "Mempelajari analisis rasio, working capital, debt, dan kualitas laba.",
            "Membangun model Excel: historical financials, forecast, dan DCF.",
            "Menulis satu investment memo berbasis laporan keuangan emiten.",
        ]
        if bridge_evidence:
            rationale = "Bukti CV yang dapat dialihkan: " + ", ".join(x.replace("_", " ") for x in bridge_evidence) + "."
        else:
            rationale = "Belum ada bukti skill jembatan yang cukup terbaca; gunakan pengalaman kerja yang benar-benar dapat diverifikasi saat CV ditinjau."
        readiness = "Bridge-role first" if len(gaps) >= 2 else "Direct analyst roles can be explored"
    else:
        gaps = sorted(set().union(*(ROLE_SKILLS.get(role, set()) for role in pathways[0]["roles"])) - skills)
        focus = ["Kuantifikasi pencapaian dengan baseline dan hasil.", "Tampilkan ukuran tim, skala operasi/proyek, biaya, keselamatan, dan produktivitas bila dapat diverifikasi.", "Sesuaikan CV dengan persyaratan wajib tiap lowongan."]
        rationale = "Jalur ini memanfaatkan rekam jejak industri yang relevan; pastikan skala tanggung jawab dan pencapaian terukur tercantum."
        readiness = "Experience-led pathway"
    return {
        "primary_track": primary,
        "secondary_tracks": [t for t in ranked if t != primary],
        "pathway": pathways,
        "readiness": readiness,
        "rationale": rationale,
        "skill_gaps": gaps,
        "development_priorities": focus,
        "guardrail": "Ini peta strategi, bukan klaim kualifikasi. Semua pengalaman, angka, sertifikasi, dan kompetensi harus dapat dibuktikan.",
    }

# Preserve the original scoring implementation and add a quality/eligibility layer.
_score_job_base = score_job

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _score_job_base(job, profile, preferred_track, preferred_location, priority_weights)
    description = str(job.get("Deskripsi", job.get("Description", "")) or "")
    title = str(job.get("Posisi", "") or "")
    company = str(job.get("Perusahaan", "") or "")
    location = str(job.get("Lokasi", "") or "")
    source = str(job.get("Sumber", "") or "")
    text = _norm(" ".join([title, description]))
    quality_flags = []
    if not description.strip():
        quality_flags.append("Deskripsi tidak tersedia")
    if not company.strip():
        quality_flags.append("Perusahaan tidak tercantum")
    if not location.strip():
        quality_flags.append("Lokasi belum jelas")
    if not job.get("Link"):
        quality_flags.append("Tautan lowongan tidak tersedia")
    stale_terms = ["expired", "closed", "no longer accepting", "lowongan ditutup", "sudah ditutup"]
    possibly_closed = any(term in text for term in stale_terms)
    mandatory_terms = ["must have", "required", "minimum", "mandatory", "wajib", "minimal"]
    has_requirements = any(term in text for term in mandatory_terms)
    track = result.get("Jalur Rekomendasi", "")
    cv_skills = set(profile.get("skills", {}))
    if track == "Investment & Finance (career transition)":
        bridge = sorted(cv_skills & {"cost_control", "reporting", "commercial", "project_management"})
        if bridge:
            transition_fit = "Transferable evidence: " + ", ".join(bridge)
        else:
            transition_fit = "Transition role: verify relevant experience manually"
    else:
        transition_fit = "Direct industry alignment"
    result.update({
        "Kualitas Data Lowongan": "Perlu verifikasi" if quality_flags else "Informasi dasar tersedia",
        "Catatan Kualitas": "; ".join(quality_flags) if quality_flags else "Periksa status dan persyaratan pada situs perusahaan.",
        "Potensi Sudah Ditutup": "Periksa segera" if possibly_closed else "Tidak terdeteksi dari teks",
        "Persyaratan Wajib Terdeteksi": "Ada kata kunci persyaratan" if has_requirements else "Belum terbaca / tidak tersedia",
        "Konteks Transisi": transition_fit,
        "Tindakan Disarankan": (
            "Jangan prioritaskan sebelum status lowongan dikonfirmasi" if possibly_closed else
            "Verifikasi persyaratan wajib dan kompensasi" if quality_flags or not has_requirements else
            "Tinjau CV terhadap persyaratan wajib, lalu pertimbangkan melamar"
        ),
    })
    return result


def rank_candidate_roles(profile, preferred_track=None, priority_weights=None, top_n=20):
    """Rank target roles using candidate evidence, explicit track preference and transferable fit."""
    weights = dict(priority_weights or profile.get("priority_weights", {}))
    skills = set(profile.get("skills", {}))
    years = profile.get("years_detected")
    rows = []
    for track, roles in ROLE_CATALOG.items():
        track_weight = max(1, min(5, int(weights.get(track, 1))))
        preference = (track_weight - 1) / 4
        if track == preferred_track:
            preference = min(1.0, preference + 0.10)
        for role in roles:
            required = ROLE_SKILLS.get(role, set())
            matched = sorted(skills & required)
            missing = sorted(required - skills)
            coverage = len(matched) / max(1, len(required))
            # A bridge role can value operational/commercial evidence without pretending it is finance expertise.
            bridge_bonus = 0.12 if track == "Investment & Finance (career transition)" and role in {
                "Mining Finance Analyst", "Mining Commercial Analyst", "Cost Control Analyst",
                "Project Controls Analyst", "FP&A Analyst"
            } and skills & {"mining", "cost_control", "commercial", "project_management", "reporting"} else 0.0
            score = round(100 * (0.55 * coverage + 0.35 * preference + bridge_bonus))
            if years is not None and years >= 5 and any(x in role.lower() for x in ["manager", "superintendent"]):
                score = min(100, score + 5)
            if preferred_track == "Investment & Finance (career transition)" and track != preferred_track:
                # Keep the user's established experience tracks visible, but don't let them crowd out finance targets.
                score = max(0, score - 5)
            rows.append({
                "role": role, "track": track, "score": min(100, score),
                "matched_skills": matched, "unverified_skills": missing,
                "preference_weight": track_weight,
                "reason": "Bukti CV: " + (", ".join(matched) if matched else "belum cukup terbaca")
                    + f"; prioritas jalur {track_weight}/5"
                    + ("; peran jembatan memanfaatkan pengalaman lintas industri" if bridge_bonus else ""),
            })
    return sorted(rows, key=lambda x: (x["score"], x["track"] == preferred_track), reverse=True)[:max(1, top_n)]


# --- Evidence quality and job requirement intelligence (v3) ------------------
_BASE_EXTRACT_PROFILE = extract_candidate_profile

def _term_present(text, term):
    normalized = _norm(term)
    if not normalized:
        return False
    if " " in normalized or "-" in normalized or "/" in normalized:
        return re.search(r"(?<![a-z0-9])" + re.escape(normalized) + r"(?![a-z0-9])", text) is not None
    # Generic words create false positives in CVs (e.g. "analyst" in a job title).
    generic = {"analyst", "analysis", "manager", "leader", "technical", "senior", "junior"}
    if normalized in generic:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(normalized) + r"(?![a-z0-9])", text) is not None

def extract_candidate_profile(cv_text, preferred_track=None, priority_weights=None, candidate_context=None):
    """Conservative evidence extraction; generic job-title words do not prove a skill."""
    profile = _BASE_EXTRACT_PROFILE(cv_text, preferred_track, priority_weights, candidate_context)
    text = _norm(cv_text)
    detected, evidence = {}, {}
    for skill, terms in SKILL_TAXONOMY.items():
        hits = [term for term in terms if _term_present(text, term)]
        if hits:
            detected[skill] = min(1.0, 0.40 + 0.12 * len(hits))
            evidence[skill] = hits[:8]
    profile["skills"] = detected
    profile["evidence"] = evidence
    profile["evidence_strength"] = {
        skill: ("multiple signals" if len(hits) >= 2 else "single signal")
        for skill, hits in evidence.items()
    }
    profile["inferred_tracks"] = [
        track for track, required in TRACK_KEYWORDS.items()
        if len(required & set(detected)) >= 2
    ]
    context = dict(candidate_context or {})
    profile["context_tracks"] = [t for t in context.get("background_tracks", []) if t in ROLE_CATALOG]
    profile["years_by_track"] = context.get("experience_by_track", {})
    finance_ready = len(set(detected) & {"finance", "investment", "research"}) >= 2
    profile["finance_readiness"] = "Evidence detected" if finance_ready else "Career transition"
    profile["transferable_skills"] = {
        skill: label for skill, label in TRANSFERABLE_SKILLS.get(
            "Investment & Finance (career transition)", {}
        ).items() if skill in detected
    }
    if not finance_ready and profile["transferable_skills"]:
        profile["transition_note"] = "Peran jembatan dapat memanfaatkan bukti CV terkait biaya, pelaporan, komersial, atau pengendalian proyek; kompetensi investasi tetap perlu dibangun."
    elif finance_ready:
        profile["transition_note"] = "Ada sinyal istilah finance/investment di CV. Kedalaman kompetensi harus dikonfirmasi melalui contoh pekerjaan dan hasil yang dapat diverifikasi."
    else:
        profile["transition_note"] = "Finance/investment adalah jalur transisi. Jangan mengklaim pengalaman profesional investasi yang belum dimiliki; bangun bukti melalui proyek analisis dan peran jembatan."
    return profile

REQUIREMENT_SKILL_TERMS = {
    "finance": ["financial statements", "financial analysis", "finance", "accounting", "akuntansi", "laporan keuangan"],
    "investment": ["investment", "equity research", "valuation", "portfolio", "capital markets", "pasar modal"],
    "research": ["research", "financial modeling", "financial modelling", "dcf", "analisis"],
    "cost_control": ["cost control", "budgeting", "cost management", "cost analysis", "opex", "capex"],
    "reporting": ["reporting", "management report", "kpi", "dashboard", "monthly report"],
    "project_management": ["project management", "project controls", "project control", "manajemen proyek"],
    "leadership": ["team leadership", "people management", "memimpin tim", "lead a team"],
    "safety": ["safety", "hse", "k3", "occupational health"],
    "contract": ["contract management", "contract", "procurement", "tender"],
    "engineering": ["civil engineering", "engineering", "technical drawing"],
}

def analyze_job_requirements(job, profile):
    """Extract requirement signals and compare them conservatively with CV evidence."""
    description = str(job.get("Deskripsi", job.get("Description", "")) or "")
    title = str(job.get("Posisi", "") or "")
    text = _norm(title + " " + description)
    cv_skills = set(profile.get("skills", {}))
    mandatory_markers = ("must have", "must possess", "required", "requirement", "minimum qualification", "wajib", "persyaratan wajib", "minimal")
    preferred_markers = ("preferred", "nice to have", "advantage", "desirable", "diutamakan", "nilai tambah")
    mandatory_present = any(marker in text for marker in mandatory_markers)
    preferred_present = any(marker in text for marker in preferred_markers)
    required_signals = []
    preferred_signals = []
    for skill, terms in REQUIREMENT_SKILL_TERMS.items():
        if any(_term_present(text, term) for term in terms):
            # classify based on nearby requirement language; don't assume every mention is mandatory
            if mandatory_present:
                required_signals.append(skill)
            elif preferred_present:
                preferred_signals.append(skill)
            else:
                preferred_signals.append(skill)
    matched = sorted(set(required_signals) & cv_skills)
    unverified = sorted(set(required_signals) - cv_skills)
    preferred_matched = sorted(set(preferred_signals) & cv_skills)
    # No hard rejection: CV text can omit valid skills and requirements may be ambiguous.
    if not description.strip():
        assessment = "Deskripsi tidak tersedia"
    elif unverified:
        assessment = "Perlu tinjauan persyaratan"
    elif required_signals:
        assessment = "Sinyal persyaratan terdeteksi; verifikasi bukti"
    else:
        assessment = "Belum cukup informasi"
    return {
        "requirement_assessment": assessment,
        "mandatory_language_found": mandatory_present,
        "preferred_language_found": preferred_present,
        "required_skill_signals": required_signals,
        "preferred_skill_signals": preferred_signals,
        "matched_required_evidence": matched,
        "unverified_required_evidence": unverified,
        "matched_preferred_evidence": preferred_matched,
        "requirement_coverage": round(100 * len(matched) / max(1, len(required_signals))) if required_signals else None,
    }

_SCORE_JOB_V2 = score_job

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V2(job, profile, preferred_track, preferred_location, priority_weights)
    req = analyze_job_requirements(job, profile)
    result.update({
        "Status Persyaratan": req["requirement_assessment"],
        "Sinyal Skill Wajib": ", ".join(req["required_skill_signals"]) or "-",
        "Bukti CV untuk Syarat": ", ".join(req["matched_required_evidence"]) or "-",
        "Syarat Belum Terverifikasi": ", ".join(req["unverified_required_evidence"]) or "-",
        "Cakupan Bukti Syarat (%)": req["requirement_coverage"] if req["requirement_coverage"] is not None else "N/A",
        "Skill Preferensi Cocok": ", ".join(req["matched_preferred_evidence"]) or "-",
    })
    return result

def build_candidate_action_plan(profile, preferred_track=None, priority_weights=None):
    """Convert candidate preference and evidence gaps into a practical next-step plan."""
    strategy = build_career_strategy(profile, preferred_track, priority_weights)
    if strategy["primary_track"] == "Investment & Finance (career transition)":
        actions = [
            {"priority": "P1", "action": "Pelajari keterkaitan laba rugi, neraca, dan arus kas dengan satu perusahaan publik.", "proof": "Catatan rekonsiliasi tiga laporan keuangan."},
            {"priority": "P1", "action": "Latih analisis rasio, working capital, utang, dan kualitas laba.", "proof": "Workbook analisis historis 3–5 tahun."},
            {"priority": "P2", "action": "Bangun forecast dan DCF dengan asumsi yang dapat ditelusuri.", "proof": "Model valuasi dengan sensitivitas."},
            {"priority": "P2", "action": "Tulis investment thesis yang memuat katalis, risiko, valuasi, dan skenario.", "proof": "Investment memo 2–4 halaman."},
            {"priority": "P3", "action": "Prioritaskan lamaran bridge role sambil mengembangkan portofolio riset.", "proof": "CV terarah dan 1–2 sampel riset."},
        ]
    else:
        actions = [
            {"priority": "P1", "action": "Petakan pencapaian utama yang relevan dengan jabatan target.", "proof": "Daftar baseline, hasil, periode, dan ruang lingkup."},
            {"priority": "P2", "action": "Kuantifikasi ukuran tim, produksi/proyek, anggaran, keselamatan, dan produktivitas.", "proof": "Achievement bank yang dapat diverifikasi."},
            {"priority": "P3", "action": "Sesuaikan CV dan contoh STAR terhadap lowongan prioritas.", "proof": "CV per jalur dan cerita wawancara."},
        ]
    return {"strategy": strategy, "actions": actions}


# Refined local-context requirement classification (v3.1)
def analyze_job_requirements(job, profile):
    """Classify each skill mention by nearby wording; avoid global mandatory-keyword leakage."""
    description = str(job.get("Deskripsi", job.get("Description", "")) or "")
    title = str(job.get("Posisi", "") or "")
    text = _norm(title + " " + description)
    cv_skills = set(profile.get("skills", {}))
    required, preferred, contextual = set(), set(), set()
    required_markers = ("must have", "must possess", "required", "requirement", "minimum", "mandatory", "wajib", "persyaratan", "minimal")
    preferred_markers = ("preferred", "nice to have", "advantage", "desirable", "diutamakan", "nilai tambah", "plus")
    for skill, terms in REQUIREMENT_SKILL_TERMS.items():
        positions = []
        for term in terms:
            pattern = r"(?<![a-z0-9])" + re.escape(_norm(term)) + r"(?![a-z0-9])"
            positions.extend(match.start() for match in re.finditer(pattern, text))
        if not positions:
            continue
        local_types = set()
        for pos in positions:
            snippet = text[max(0, pos - 100):pos + 140]
            if any(marker in snippet for marker in required_markers):
                local_types.add("required")
            elif any(marker in snippet for marker in preferred_markers):
                local_types.add("preferred")
            else:
                local_types.add("context")
        if "required" in local_types:
            required.add(skill)
        elif "preferred" in local_types:
            preferred.add(skill)
        else:
            contextual.add(skill)
    matched = sorted(required & cv_skills)
    unverified = sorted(required - cv_skills)
    preferred_matched = sorted(preferred & cv_skills)
    mandatory_found = bool(required)
    if not description.strip():
        assessment = "Deskripsi tidak tersedia"
    elif unverified:
        assessment = "Syarat disebut wajib; bukti CV belum terdeteksi"
    elif required:
        assessment = "Sinyal syarat wajib cocok dengan bukti CV"
    elif preferred:
        assessment = "Hanya sinyal kualifikasi preferensi terdeteksi"
    else:
        assessment = "Belum cukup informasi untuk klasifikasi"
    degree_terms = ("bachelor", "bachelor's degree", "bsc", "b.eng", "sarjana", "s1", "master", "magister", "s2", "diploma")
    certification_terms = ("certified", "certification", "sertifikasi", "license", "licensed", "izin praktik", "pop", "pou", "k3")
    degree_signal = [term for term in degree_terms if _term_present(text, term)]
    certification_signal = [term for term in certification_terms if _term_present(text, term)]
    return {
        "requirement_assessment": assessment,
        "mandatory_language_found": mandatory_found,
        "preferred_language_found": bool(preferred),
        "required_skill_signals": sorted(required),
        "preferred_skill_signals": sorted(preferred),
        "contextual_skill_mentions": sorted(contextual),
        "matched_required_evidence": matched,
        "unverified_required_evidence": unverified,
        "matched_preferred_evidence": preferred_matched,
        "requirement_coverage": round(100 * len(matched) / max(1, len(required))) if required else None,
        "degree_or_education_signals": degree_signal,
        "certification_or_license_signals": certification_signal,
    }

# Keep the original score transparent, but surface additional qualification checks.
_SCORE_JOB_V31 = score_job
def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V31(job, profile, preferred_track, preferred_location, priority_weights)
    req = analyze_job_requirements(job, profile)
    result.update({
        "Status Persyaratan": req["requirement_assessment"],
        "Sinyal Skill Wajib": ", ".join(req["required_skill_signals"]) or "-",
        "Skill Preferensi": ", ".join(req["preferred_skill_signals"]) or "-",
        "Bukti CV untuk Syarat": ", ".join(req["matched_required_evidence"]) or "-",
        "Syarat Belum Terverifikasi": ", ".join(req["unverified_required_evidence"]) or "-",
        "Cakupan Bukti Syarat (%)": req["requirement_coverage"] if req["requirement_coverage"] is not None else "N/A",
        "Indikasi Pendidikan": ", ".join(req["degree_or_education_signals"]) or "Tidak terbaca",
        "Indikasi Sertifikasi": ", ".join(req["certification_or_license_signals"]) or "Tidak terbaca",
    })
    return result


# Final scoring entry point: one base calculation plus one requirement analysis.
def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _score_job_base(job, profile, preferred_track, preferred_location, priority_weights)
    req = analyze_job_requirements(job, profile)
    description = str(job.get("Deskripsi", job.get("Description", "")) or "")
    title = str(job.get("Posisi", "") or "")
    company = str(job.get("Perusahaan", "") or "")
    location = str(job.get("Lokasi", "") or "")
    quality_flags = []
    if not description.strip(): quality_flags.append("Deskripsi tidak tersedia")
    if not company.strip() or company == "Tidak disebutkan": quality_flags.append("Perusahaan tidak tercantum")
    if not location.strip() or location == "Tidak disebutkan": quality_flags.append("Lokasi belum jelas")
    if not job.get("Link"): quality_flags.append("Tautan lowongan tidak tersedia")
    posting_text = _norm(title + " " + description)
    closed_terms = ("expired", "closed", "no longer accepting", "lowongan ditutup", "sudah ditutup")
    possibly_closed = any(term in posting_text for term in closed_terms)
    result.update({
        "Kualitas Data Lowongan": "Perlu verifikasi" if quality_flags else "Informasi dasar tersedia",
        "Catatan Kualitas": "; ".join(quality_flags) if quality_flags else "Tetap verifikasi pada sumber asli.",
        "Potensi Sudah Ditutup": "Periksa segera" if possibly_closed else "Tidak terdeteksi dari teks",
        "Status Persyaratan": req["requirement_assessment"],
        "Sinyal Skill Wajib": ", ".join(req["required_skill_signals"]) or "-",
        "Skill Preferensi": ", ".join(req["preferred_skill_signals"]) or "-",
        "Bukti CV untuk Syarat": ", ".join(req["matched_required_evidence"]) or "-",
        "Syarat Belum Terverifikasi": ", ".join(req["unverified_required_evidence"]) or "-",
        "Cakupan Bukti Syarat (%)": req["requirement_coverage"] if req["requirement_coverage"] is not None else "N/A",
        "Indikasi Pendidikan": ", ".join(req["degree_or_education_signals"]) or "Tidak terbaca",
        "Indikasi Sertifikasi": ", ".join(req["certification_or_license_signals"]) or "Tidak terbaca",
        "Tindakan Disarankan": (
            "Konfirmasi status lowongan terlebih dahulu" if possibly_closed else
            "Periksa syarat wajib, pendidikan, sertifikasi, dan lokasi" if quality_flags or req["unverified_required_evidence"] else
            "Tinjau keseluruhan deskripsi dan pertimbangkan melamar"
        ),
    })
    return result


# --- Recommendation quality, freshness and decision layer (v4) --------------
from datetime import date, datetime
from urllib.parse import urlparse

def _parse_posting_date(value):
    """Parse common provider date formats without treating unknown dates as fresh."""
    if value is None or str(value).strip() == "":
        return None
    raw = str(value).strip()
    candidates = [raw[:10], raw]
    for candidate in candidates:
        try:
            return datetime.fromisoformat(candidate.replace("Z", "+00:00")).date()
        except (TypeError, ValueError):
            pass
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw[:10], fmt).date()
        except (TypeError, ValueError):
            continue
    return None


def job_identity(job):
    """Stable-ish duplicate key across providers; URL wins when available."""
    url = str(job.get("Link", "") or "").strip().lower()
    if url:
        parsed = urlparse(url)
        canonical = (parsed.netloc.replace("www.", "") + parsed.path.rstrip("/")).split("?")[0]
        if canonical:
            return canonical
    return "|".join(_norm(job.get(key, "")) for key in ("Posisi", "Perusahaan", "Lokasi"))


def assess_job_quality(job, today=None):
    """Return explainable listing freshness, completeness and source-confidence signals."""
    today = today or date.today()
    flags = []
    title = str(job.get("Posisi", "") or "").strip()
    company = str(job.get("Perusahaan", "") or "").strip()
    location = str(job.get("Lokasi", "") or "").strip()
    description = str(job.get("Deskripsi", job.get("Description", "")) or "").strip()
    link = str(job.get("Link", "") or "").strip()
    source = str(job.get("Sumber", "") or "").strip()
    if not title or title.lower() == "tidak disebutkan":
        flags.append("Judul tidak tersedia")
    if not company or company.lower() == "tidak disebutkan":
        flags.append("Perusahaan tidak tersedia")
    if not location or location.lower() == "tidak disebutkan":
        flags.append("Lokasi tidak tersedia")
    if not description:
        flags.append("Deskripsi tidak tersedia")
    if not link:
        flags.append("Tautan tidak tersedia")
    posted = _parse_posting_date(job.get("Tanggal", ""))
    age_days = (today - posted).days if posted else None
    if age_days is not None and age_days < -1:
        flags.append("Tanggal publikasi berada di masa depan; perlu verifikasi")
    elif age_days is not None and age_days > 60:
        flags.append("Lowongan berusia lebih dari 60 hari")
    elif age_days is None:
        flags.append("Tanggal publikasi tidak terbaca")
    if not source:
        flags.append("Sumber tidak diketahui")
    # Neutral source handling: no provider is assumed to be an employer-verified listing.
    confidence = 100
    confidence -= 12 if not company or company.lower() == "tidak disebutkan" else 0
    confidence -= 10 if not location or location.lower() == "tidak disebutkan" else 0
    confidence -= 18 if not description else 0
    confidence -= 15 if not link else 0
    confidence -= 10 if not source else 0
    confidence -= 8 if age_days is None else 0
    if age_days is not None and age_days > 60:
        confidence -= min(25, 10 + (age_days - 60) // 3)
    if age_days is not None and age_days < -1:
        confidence -= 20
    confidence = max(0, min(100, confidence))
    freshness = (
        "Tanggal tidak diketahui" if age_days is None else
        "Tanggal perlu diverifikasi" if age_days < -1 else
        "Baru (0–14 hari)" if age_days <= 14 else
        "Cukup baru (15–30 hari)" if age_days <= 30 else
        "Lama (31–60 hari)" if age_days <= 60 else "Sangat lama (>60 hari)"
    )
    return {
        "job_age_days": age_days,
        "freshness_label": freshness,
        "data_confidence": confidence,
        "quality_flags": flags,
        "identity_key": job_identity(job),
    }


def _decision_label(score, confidence, requirement_status, possibly_closed):
    if possibly_closed:
        return "Verifikasi status terlebih dahulu"
    if confidence < 45:
        return "Data terlalu lemah — verifikasi"
    if score >= 72 and requirement_status != "Syarat disebut wajib; bukti CV belum terdeteksi":
        return "Prioritas A — tinjau dan siapkan lamaran"
    if score >= 55:
        return "Prioritas B — telaah persyaratan"
    if score >= 38:
        return "Prioritas C — pertimbangkan"
    return "Prioritas rendah"


_SCORE_JOB_V4_BASE = score_job

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V4_BASE(job, profile, preferred_track, preferred_location, priority_weights)
    quality = assess_job_quality(job)
    base = int(result.get("Skor Gabungan", 0))
    # Relevance remains dominant. Data quality adjusts confidence, not candidate capability.
    age = quality["job_age_days"]
    freshness_penalty = 0
    if age is not None:
        if age > 60:
            freshness_penalty = min(12, 4 + (age - 60) // 15)
        elif age > 30:
            freshness_penalty = 3
        elif age < -1:
            freshness_penalty = 8
    # Missing metadata lowers the separate confidence indicator, not the candidate-fit score.
    final_score = max(0, min(100, base - freshness_penalty))
    quality_flags = quality["quality_flags"]
    title_desc = _norm(str(job.get("Posisi", "")) + " " + str(job.get("Deskripsi", job.get("Description", ""))))
    closed_terms = ("expired", "closed", "no longer accepting", "lowongan ditutup", "sudah ditutup", "position has been filled")
    possibly_closed = any(term in title_desc for term in closed_terms)
    req_status = result.get("Status Persyaratan", "")
    result.update({
        "Skor Relevansi": base,
        "Skor Prioritas Final": final_score,
        "Umur Lowongan (hari)": age if age is not None else "Tidak diketahui",
        "Kebaruan Lowongan": quality["freshness_label"],
        "Kepercayaan Data (%)": quality["data_confidence"],
        "Catatan Kualitas": "; ".join(quality_flags) if quality_flags else "Informasi listing relatif lengkap; tetap verifikasi sumber asli.",
        "Tindakan Disarankan": _decision_label(final_score, quality["data_confidence"], req_status, possibly_closed),
        "Potensi Sudah Ditutup": "Periksa segera" if possibly_closed else "Tidak terdeteksi dari teks",
        "_identity_key": quality["identity_key"],
    })
    # Preserve existing human-readable recommendation field for older UI consumers.
    result["Rekomendasi"] = (
        "Prioritas tinggi" if final_score >= 68 and quality["data_confidence"] >= 45 else
        "Tinjau" if final_score >= 42 else "Rendah"
    )
    return result


def rank_jobs(jobs, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    """Rank deduplicated jobs by fit, explicit preferences and listing reliability."""
    best_by_identity = {}
    for raw in jobs:
        item = dict(raw)
        key = job_identity(item)
        current = best_by_identity.get(key)
        if current is None:
            best_by_identity[key] = item
            continue
        # Prefer the record with the richer description and more complete metadata.
        def completeness(row):
            return sum(bool(str(row.get(field, "") or "").strip()) for field in
                       ("Deskripsi", "Description", "Perusahaan", "Lokasi", "Tanggal", "Link"))
        if completeness(item) > completeness(current):
            best_by_identity[key] = item
    ranked = []
    for item in best_by_identity.values():
        row = dict(item)
        row.update(score_job(row, profile, preferred_track, preferred_location, priority_weights))
        ranked.append(row)
    ranked.sort(key=lambda row: (
        row.get("Skor Prioritas Final", row.get("Skor Gabungan", 0)),
        row.get("Kepercayaan Data (%)", 0),
        row.get("Skor Gabungan", 0),
    ), reverse=True)
    for row in ranked:
        row.pop("_identity_key", None)
    return ranked


def _track_specific_years(profile, track):
    """Use experience from the relevant industry; never transfer mining years into finance."""
    years_map = profile.get("years_by_track") or profile.get("candidate_context", {}).get("experience_by_track", {})
    aliases = {
        "Mining & Operations Leadership": ("Mining & Operations", "Mining", "Operations"),
        "Construction & Civil Project Management": ("Construction & Civil", "Construction", "Civil"),
        "Investment & Finance (career transition)": ("Investment & Finance", "Finance", "Investment"),
    }
    for key in aliases.get(track, (track,)):
        value = years_map.get(key)
        if isinstance(value, (int, float)) and 0 < value <= 50:
            return value
    # Do not carry total mining/construction tenure into a finance transition.
    if track in aliases:
        return None
    return profile.get("years_detected")


_SCORE_JOB_V4_PRE_TRACK = score_job

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V4_PRE_TRACK(job, profile, preferred_track, preferred_location, priority_weights)
    track = result.get("Jalur Rekomendasi")
    relevant_years = _track_specific_years(profile, track)
    title = str(job.get("Posisi", "") or "")
    old_seniority = int(result.get("Skor Senioritas", 70))
    corrected_seniority = _seniority_fit(title, relevant_years)
    if corrected_seniority != old_seniority:
        old_base = int(result.get("Skor Gabungan", 0))
        corrected_base = round(old_base + 0.10 * (corrected_seniority - old_seniority))
        result["Skor Senioritas"] = corrected_seniority
        result["Skor Gabungan"] = corrected_base
    return result


# Rebind the quality-aware scorer to the track-specific seniority correction.
_SCORE_JOB_V4_QUALITY = score_job

def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V4_QUALITY(job, profile, preferred_track, preferred_location, priority_weights)
    # Recalculate freshness adjustment after the seniority correction.
    quality = assess_job_quality(job)
    age = quality["job_age_days"]
    penalty = min(12, 4 + (age - 60) // 15) if age is not None and age > 60 else (3 if age is not None and age > 30 else (8 if age is not None and age < -1 else 0))
    base = int(result.get("Skor Gabungan", 0))
    final_score = max(0, min(100, base - penalty))
    result["Skor Relevansi"] = base
    result["Skor Prioritas Final"] = final_score
    result["Rekomendasi"] = (
        "Prioritas tinggi" if final_score >= 68 and quality["data_confidence"] >= 45 else
        "Tinjau" if final_score >= 42 else "Rendah"
    )
    req_status = result.get("Status Persyaratan", "")
    closed = result.get("Potensi Sudah Ditutup") == "Periksa segera"
    result["Tindakan Disarankan"] = _decision_label(final_score, quality["data_confidence"], req_status, closed)
    return result


# --- Semantic matching and application strategy layer (v5) ------------------
# Deterministic concept mapping provides a transparent baseline when no LLM key
# is configured. It complements, but does not replace, human review or AI review.
SEMANTIC_CONCEPTS = {
    "finance": ("finance", "financial", "keuangan", "accounting", "akuntansi", "financial statement", "laporan keuangan", "budgeting", "forecasting", "fp&a"),
    "investment": ("investment", "investasi", "equity", "valuation", "valuasi", "portfolio", "saham", "capital markets", "pasar modal"),
    "research": ("research", "riset", "analysis", "analisis", "financial modeling", "modeling", "dcf", "company analysis", "industry analysis"),
    "cost_control": ("cost control", "cost analysis", "budget", "budgeting", "opex", "capex", "biaya", "cost reduction", "cost management"),
    "reporting": ("reporting", "laporan", "dashboard", "kpi", "performance report", "management report"),
    "commercial": ("commercial", "komersial", "procurement", "tender", "contract evaluation", "business case", "vendor"),
    "project_management": ("project management", "project control", "manajemen proyek", "schedule control", "progress control"),
    "operations": ("operations", "operasional", "operasi", "production", "produksi", "site operations"),
    "leadership": ("leadership", "memimpin", "team management", "people management", "kepala produksi", "supervisor"),
    "safety": ("safety", "k3", "hse", "ohs", "keselamatan"),
    "construction": ("construction", "konstruksi", "civil", "sipil", "infrastruktur"),
    "mining": ("mining", "tambang", "coal", "batubara", "open pit"),
}

FINANCE_BRIDGE_ROLES = {
    "Mining Finance Analyst", "Mining Commercial Analyst", "Cost Control Analyst",
    "Project Controls Analyst", "FP&A Analyst", "Financial Analyst",
    "Investment Operations Analyst", "Corporate Finance Analyst",
}
FINANCE_TARGET_ROLES = {
    "Junior Equity Research Analyst", "Investment Analyst", "Research Associate",
    "Investment Associate",
}

def _concept_hits(text, concept):
    normalized = _norm(text)
    return [term for term in SEMANTIC_CONCEPTS.get(concept, ()) if _term_present(normalized, term)]

def semantic_job_match(job, profile):
    """Explain concept-level overlap using CV text evidence and job context."""
    cv_text = str(profile.get("profile_text", "") or "")
    job_text = " ".join(str(job.get(key, "") or "") for key in
                        ("Posisi", "Tags", "Deskripsi", "Description"))
    cv_skills = set(profile.get("skills", {}))
    job_concepts = []
    for concept in SEMANTIC_CONCEPTS:
        if _concept_hits(job_text, concept):
            job_concepts.append(concept)
    # CV concepts require either extracted skill evidence or a phrase actually in CV text.
    cv_concepts = {
        concept for concept in SEMANTIC_CONCEPTS
        if concept in cv_skills or _concept_hits(cv_text, concept)
    }
    overlap = sorted(set(job_concepts) & cv_concepts)
    gaps = sorted(set(job_concepts) - cv_concepts)
    coverage = round(100 * len(overlap) / max(1, len(job_concepts))) if job_concepts else None
    track = _track_for_text(str(job.get("Posisi", "")) + " " + str(job.get("Tags", "")))
    role = str(job.get("Posisi", "") or "").strip()
    bridge = role in FINANCE_BRIDGE_ROLES
    target = role in FINANCE_TARGET_ROLES
    transferable = sorted(set(profile.get("transferable_skills", {})) & set(job_concepts))
    return {
        "semantic_job_concepts": job_concepts,
        "semantic_cv_concepts": sorted(cv_concepts),
        "semantic_overlap": overlap,
        "semantic_gaps": gaps,
        "semantic_coverage": coverage,
        "semantic_track": track,
        "is_finance_bridge_role": bridge,
        "is_finance_target_role": target,
        "transferable_overlap": transferable,
    }

def assess_application_strategy(job, profile, relevance_score=None):
    """Turn fit, transition distance, requirements and data quality into an action plan."""
    semantic = semantic_job_match(job, profile)
    score = int(relevance_score if relevance_score is not None else 0)
    confidence = int(assess_job_quality(job)["data_confidence"])
    req = analyze_job_requirements(job, profile)
    track = semantic["semantic_track"] or _track_for_text(str(job.get("Posisi", "")))
    finance_track = track == "Investment & Finance (career transition)"
    finance_evidence = set(profile.get("skills", {})) & {"finance", "investment", "research"}
    bridge = semantic["is_finance_bridge_role"]
    target = semantic["is_finance_target_role"]
    unverified = req["unverified_required_evidence"]
    if confidence < 45:
        label = "Verifikasi data sebelum melamar"
        action = "Cari halaman resmi perusahaan dan pastikan posisi masih dibuka."
        steps = "1) Validasi lowongan; 2) cek persyaratan; 3) baru sesuaikan CV."
    elif finance_track and target and len(finance_evidence) < 2:
        label = "Target jangka menengah"
        action = "Bangun bukti analisis laporan keuangan, valuasi, dan investment thesis; tetap boleh melamar secara selektif."
        steps = "1) Buat satu equity research sample; 2) lengkapi financial modelling; 3) cari referral atau peran jembatan."
    elif finance_track and (bridge or semantic["transferable_overlap"]):
        label = "Jalur transisi yang realistis"
        action = "Prioritaskan jika pengalaman cost, reporting, commercial, atau project control relevan dengan uraian kerja."
        steps = "1) Sorot pencapaian operasional/biaya; 2) hubungkan dengan dampak finansial; 3) siapkan contoh analisis."
    elif score >= 68 and confidence >= 60:
        label = "Layak diprioritaskan"
        action = "Sesuaikan CV pada bukti yang paling relevan dan tinjau persyaratan wajib."
        steps = "1) Sesuaikan ringkasan; 2) siapkan 2–3 bukti pencapaian; 3) kirim setelah verifikasi."
    elif score >= 45:
        label = "Pertimbangkan setelah telaah"
        action = "Periksa kecocokan tugas, senioritas, lokasi, dan syarat wajib sebelum menginvestasikan waktu."
        steps = "1) Baca deskripsi lengkap; 2) jawab gap yang bisa dibuktikan; 3) putuskan apply/skip."
    else:
        label = "Prioritas rendah saat ini"
        action = "Simpan hanya jika ada alasan strategis atau informasi tambahan yang meningkatkan kecocokan."
        steps = "1) Identifikasi gap utama; 2) cek kemungkinan transfer skill; 3) alihkan waktu ke peluang lebih kuat."
    if unverified:
        action += " Syarat yang belum terbukti di CV perlu diklarifikasi, bukan dianggap otomatis tidak dimiliki."
    return {
        "Strategi Melamar": label,
        "Tindakan Berikutnya": action,
        "Rencana Aksi": steps,
        "Konsep Relevan": ", ".join(x.replace("_", " ").title() for x in semantic["semantic_overlap"]) or "-",
        "Gap Konsep": ", ".join(x.replace("_", " ").title() for x in semantic["semantic_gaps"][:6]) or "-",
        "Cakupan Semantik (%)": semantic["semantic_coverage"] if semantic["semantic_coverage"] is not None else "N/A",
        "Peran Jembatan Finance": "Ya" if bridge else ("Target finance" if target else "Tidak"),
        "Bukti Transferable": ", ".join(x.replace("_", " ").title() for x in semantic["transferable_overlap"]) or "-",
    }

_SCORE_JOB_V5_BASE = score_job
def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V5_BASE(job, profile, preferred_track, preferred_location, priority_weights)
    semantic = semantic_job_match(job, profile)
    strategy = assess_application_strategy(job, profile, result.get("Skor Prioritas Final", result.get("Skor Gabungan", 0)))
    coverage = semantic["semantic_coverage"]
    # Blend a small, explainable concept-overlap signal into relevance; preserve the
    # original evidence/preference/title/seniority/location component columns.
    if coverage is not None:
        prior = int(result.get("Skor Relevansi", result.get("Skor Gabungan", 0)))
        blended = round(0.90 * prior + 0.10 * coverage)
        result["Skor Relevansi"] = blended
        age = result.get("Umur Lowongan (hari)")
        penalty = min(12, 4 + (int(age) - 60) // 15) if isinstance(age, (int, float)) and age > 60 else (3 if isinstance(age, (int, float)) and age > 30 else (8 if isinstance(age, (int, float)) and age < -1 else 0))
        result["Skor Prioritas Final"] = max(0, min(100, blended - penalty))
        result["Skor Gabungan"] = blended
    result.update(strategy)
    final_score = int(result.get("Skor Prioritas Final", result.get("Skor Gabungan", 0)))
    confidence = int(result.get("Kepercayaan Data (%)", 0))
    result["Rekomendasi"] = ("Prioritas tinggi" if final_score >= 68 and confidence >= 45 else "Tinjau" if final_score >= 42 else "Rendah")
    result["Tindakan Disarankan"] = _decision_label(final_score, confidence, result.get("Status Persyaratan", ""), result.get("Potensi Sudah Ditutup") == "Periksa segera")
    result["Strategi Melamar"] = assess_application_strategy(job, profile, final_score)["Strategi Melamar"]
    return result

_RANK_JOBS_V5_BASE = rank_jobs
def rank_jobs(jobs, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    # Preserve v4 cross-provider deduplication; its function resolves the latest
    # score_job at runtime, so each unique posting receives the v5 strategy layer.
    return _RANK_JOBS_V5_BASE(jobs, profile, preferred_track, preferred_location, priority_weights)


# --- Career positioning and CV optimization layer (v6) -----------------------
# Templates deliberately use placeholders for unverified metrics and outcomes.
# The engine never invents savings, production volumes, team sizes, budgets,
# certifications, or investment track records.
POSITIONING_TRACKS = {
    "Investment & Finance (career transition)": {
        "headline": "Mining & Construction Operations Professional | Transitioning to Finance & Investment Analysis",
        "summary": "Profesional dengan latar belakang operasional mining dan proyek konstruksi/sipil, yang sedang membangun kompetensi analisis keuangan dan investasi. Nilai transfer utama yang dapat ditonjolkan adalah pemahaman konteks operasi, biaya, proyek, kontrak, KPI, dan pengambilan keputusan lapangan—sepanjang masing-masing didukung bukti konkret dalam CV. Tidak mengklaim pengalaman sebagai investment analyst sebelum ada rekam kerja yang dapat diverifikasi.",
        "target_roles": ["Mining Finance Analyst", "Mining Commercial Analyst", "Cost Control Analyst", "Project Controls Analyst", "FP&A Analyst", "Investment Operations Analyst"],
        "proof_focus": ["Keterlibatan nyata dalam anggaran, biaya, atau cost control", "Pelaporan kinerja dan penggunaan KPI", "Analisis komersial, kontrak, atau vendor", "Keputusan operasional yang berdampak pada ekonomi proyek"],
        "development": [
            ("Bulan 1–2", "Kuasai hubungan laba rugi, neraca, dan arus kas; rekonsiliasi satu emiten.", "Workbook tiga laporan keuangan dengan catatan hubungan antar-akun."),
            ("Bulan 3–4", "Analisis historis 3–5 tahun: pertumbuhan, margin, working capital, utang, arus kas, dan kualitas laba.", "Laporan analisis historis dengan sumber data dan formula."),
            ("Bulan 5–6", "Bangun forecast terintegrasi dan DCF sederhana; uji sensitivitas asumsi.", "Model forecast/DCF yang dapat diaudit."),
            ("Bulan 7–9", "Tulis investment thesis dan analisis industri; bedakan fakta, asumsi, dan opini.", "Investment memo 2–4 halaman dan satu sampel riset."),
            ("Bulan 10–12", "Ajukan bridge roles secara terarah dan bangun portofolio riset; evaluasi respons pasar kerja.", "CV finance terarah, dua sampel analisis, dan log lamaran/interview.")
        ],
        "guardrail": "Posisikan sebagai career transition candidate dengan domain knowledge mining/konstruksi; jangan menulis 'investment professional' atau mengklaim track record investasi sebagai pengalaman kerja."
    },
    "Mining & Operations Leadership": {
        "headline": "Mining Operations & Production Leadership Professional",
        "summary": "Profesional dengan pengalaman sekitar tujuh tahun di industri mining/operasional dan tanggung jawab kepemimpinan produksi. Tonjolkan ruang lingkup operasi, keselamatan, produktivitas, koordinasi tim, kontraktor, dan pengendalian biaya hanya sejauh dapat dibuktikan melalui contoh dan angka aktual.",
        "target_roles": ["Production Manager", "Mine Superintendent", "Mining Operations Manager", "Operations Superintendent", "Site Manager"],
        "proof_focus": ["Pencapaian produksi dibanding target", "Produktivitas alat/fleet dan utilisasi", "Kinerja keselamatan dan tindakan korektif", "Ukuran tim, kontraktor, dan lingkup site", "Anggaran, biaya per unit, dan efisiensi"],
        "development": [
            ("Bulan 1–2", "Susun achievement bank: baseline, hasil, periode, ruang lingkup, dan sumber bukti.", "Matriks pencapaian yang dapat diverifikasi."),
            ("Bulan 3–4", "Perkuat analisis biaya, produktivitas, dan KPI operasi.", "Dashboard KPI operasi dengan definisi metrik."),
            ("Bulan 5–6", "Siapkan studi kasus kepemimpinan, keselamatan, dan perbaikan kinerja.", "Tiga cerita STAR dengan hasil terukur."),
            ("Bulan 7–9", "Perluas narasi ke perencanaan, kontrak, anggaran, dan stakeholder.", "CV leadership dan portofolio studi kasus."),
            ("Bulan 10–12", "Targetkan peran dengan lingkup kewenangan yang sesuai bukti.", "Daftar target perusahaan dan pipeline lamaran.")
        ],
        "guardrail": "Jangan mengklaim volume produksi, ukuran tim, anggaran, atau penurunan biaya tanpa angka dan periode yang dapat diverifikasi."
    },
    "Construction & Civil Project Management": {
        "headline": "Construction & Civil Project Management Professional",
        "summary": "Profesional dengan sekitar tujuh tahun latar belakang konstruksi/sipil. Tonjolkan pelaksanaan proyek, koordinasi lapangan, pengendalian waktu/biaya/mutu, kontrak, keselamatan, dan stakeholder hanya jika sesuai tanggung jawab aktual yang dapat dijelaskan.",
        "target_roles": ["Civil Project Manager", "Construction Manager", "Project Control Manager", "Project Manager", "Infrastructure Manager"],
        "proof_focus": ["Nilai dan jenis proyek yang benar-benar ditangani", "Progress, schedule, dan pengendalian biaya", "Koordinasi subkontraktor/vendor", "Mutu, keselamatan, dan penyelesaian isu lapangan", "Ukuran tim dan stakeholder"],
        "development": [
            ("Bulan 1–2", "Dokumentasikan proyek, lingkup, nilai (jika boleh diungkap), peran, dan hasil.", "Project sheet dan achievement bank."),
            ("Bulan 3–4", "Perkuat project controls: baseline schedule, progress, cost variance, dan risiko.", "Contoh laporan project controls."),
            ("Bulan 5–6", "Susun studi kasus perubahan lingkup, keterlambatan, mutu, atau kontrak.", "Tiga studi kasus berbasis bukti."),
            ("Bulan 7–9", "Perkuat komersial, procurement, dan stakeholder management.", "CV project leadership dan matriks kompetensi."),
            ("Bulan 10–12", "Targetkan posisi sesuai ukuran dan kompleksitas proyek yang pernah ditangani.", "Target list dan pipeline lamaran.")
        ],
        "guardrail": "Jangan menambahkan nilai proyek, sertifikasi, jabatan, atau tanggung jawab yang tidak pernah dimiliki."
    }
}

def build_career_positioning(profile, preferred_track=None, priority_weights=None):
    """Create three evidence-aware CV positioning variants and a 12-month roadmap."""
    weights = dict(priority_weights or profile.get("priority_weights", {}))
    selected = preferred_track if preferred_track in POSITIONING_TRACKS else max(
        POSITIONING_TRACKS, key=lambda track: weights.get(track, 1)
    )
    skills = set(profile.get("skills", {}))
    evidence = profile.get("evidence", {})
    years_map = profile.get("years_by_track") or profile.get("candidate_context", {}).get("experience_by_track", {})
    background = profile.get("candidate_context", {}).get("background_tracks", [])
    variants = {}
    for track, template in POSITIONING_TRACKS.items():
        supported = [skill for skill in template["proof_focus"] if any(
            token in _norm(skill) for token in ("biaya", "kpi", "kontrak", "operasi", "produksi", "proyek", "keselamatan")
        )]
        detected = sorted(skills & set(TRACK_KEYWORDS.get(track, set())))
        variants[track] = {
            "headline": template["headline"],
            "summary": template["summary"],
            "target_roles": template["target_roles"],
            "proof_focus": template["proof_focus"],
            "detected_skills": detected,
            "evidence_terms": {key: evidence.get(key, []) for key in detected},
            "experience_context": years_map,
            "development": template["development"],
            "guardrail": template["guardrail"],
            "evidence_status": "Ada sinyal CV" if detected else "Perlu bukti CV / klarifikasi",
        }
    # Achievement bullets are fill-in templates, not claims. Only use after candidate
    # supplies actual figures, dates, scope and source evidence.
    bullet_templates = [
        "Memimpin/berkontribusi pada [lingkup operasi/proyek] selama [periode], mencapai [hasil aktual] dibanding [baseline/target], berdasarkan [sumber bukti].",
        "Mengendalikan [jenis biaya/anggaran] sebesar [nilai dan periode], dengan [variasi/hasil aktual] yang dapat diverifikasi melalui [laporan].",
        "Mengoordinasikan [jumlah] personel/kontraktor pada [lingkup], menjaga [KPI keselamatan/mutu/waktu] pada [hasil aktual] selama [periode].",
        "Menganalisis [KPI/varians/kontrak] dan merekomendasikan [tindakan], yang menghasilkan [dampak terukur] berdasarkan [dokumen pendukung]."
    ]
    return {
        "selected_track": selected,
        "selected_positioning": variants[selected],
        "variants": variants,
        "achievement_bullet_templates": bullet_templates,
        "finance_roadmap": POSITIONING_TRACKS["Investment & Finance (career transition)"]["development"],
        "evidence_policy": "Semua angka, capaian, nilai proyek, ukuran tim, sertifikasi, dan dampak finansial wajib diisi dari bukti kandidat; placeholder tidak boleh dipublikasikan sebagai fakta.",
        "background_tracks": background,
    }


# --- Recruiter intelligence and application targeting layer (v7) ------------
# This layer ranks the opportunity represented by a real job listing; it does
# not invent employer reputation, hiring intent, salary, or recruiter contacts.
EMPLOYER_SECTOR_SIGNALS = {
    "investment_finance": ("investment", "asset management", "fund", "securities", "brokerage", "capital", "equity research", "portfolio", "bank", "financial"),
    "mining_resources": ("mining", "mine", "coal", "gold", "nickel", "mineral", "resources", "tambang", "batubara"),
    "construction_infrastructure": ("construction", "civil", "infrastructure", "engineering", "contractor", "konstruksi", "sipil"),
    "energy_industrials": ("energy", "power", "oil", "gas", "industrial", "manufacturing", "utilities"),
}

def assess_employer_opportunity(job, profile, preferred_track=None, priority_weights=None):
    """Assess sector relevance and listing evidence, not employer prestige."""
    company = str(job.get("Perusahaan", "") or "").strip()
    title = str(job.get("Posisi", "") or "").strip()
    description = str(job.get("Deskripsi", job.get("Description", "")) or "")
    text = _norm(" ".join((company, title, description, str(job.get("Tags", "") or ""))))
    detected_sectors = [sector for sector, terms in EMPLOYER_SECTOR_SIGNALS.items()
                        if any(_term_present(text, term) for term in terms)]
    track = _track_for_text(title + " " + description)
    selected_track = preferred_track or profile.get("preferred_track")
    weights = priority_weights or profile.get("priority_weights", {})
    preference = int(weights.get(track, 1)) if track else 1
    sector_fit = 85 if (
        (selected_track == "Investment & Finance (career transition)" and "investment_finance" in detected_sectors) or
        (selected_track == "Mining & Operations Leadership" and "mining_resources" in detected_sectors) or
        (selected_track == "Construction & Civil Project Management" and "construction_infrastructure" in detected_sectors)
    ) else (65 if detected_sectors else 35)
    quality = assess_job_quality(job)
    completeness = int(quality.get("data_confidence", 0))
    # Candidate preference contributes but cannot override weak listing evidence.
    score = round(0.65 * sector_fit + 0.20 * (preference / 5 * 100) + 0.15 * completeness)
    if not company or company.lower() in ("tidak disebutkan", "unknown", "n/a"):
        score = min(score, 45)
    return {
        "Employer Opportunity Score": max(0, min(100, score)),
        "Sektor Terdeteksi": ", ".join(x.replace("_", " ").title() for x in detected_sectors) or "Belum teridentifikasi",
        "Jalur Lowongan": track or "Belum terklasifikasi",
        "Kualitas Informasi Perusahaan": "Nama perusahaan tersedia" if company else "Nama perusahaan tidak tersedia",
        "Sinyal Prioritas Perusahaan": "Tinggi" if score >= 75 else ("Menengah" if score >= 55 else "Rendah / perlu verifikasi"),
        "Catatan Employer": "Skor menilai relevansi sektor, preferensi jalur, dan kelengkapan listing; bukan reputasi atau probabilitas dipanggil."
    }

def build_application_brief(job, profile, relevance_score=None, preferred_track=None):
    """Prepare a role-specific application brief using only detected CV evidence."""
    semantic = semantic_job_match(job, profile)
    requirements = analyze_job_requirements(job, profile)
    role = str(job.get("Posisi", "") or "Posisi target")
    company = str(job.get("Perusahaan", "") or "Perusahaan belum disebutkan")
    overlap = semantic["semantic_overlap"]
    gaps = semantic["semantic_gaps"]
    evidence = profile.get("evidence", {})
    matched_terms = []
    for skill in overlap:
        matched_terms.extend(evidence.get(skill, []))
    matched_terms = list(dict.fromkeys(matched_terms))
    role_track = semantic["semantic_track"] or preferred_track or "Jalur belum terklasifikasi"
    if role_track == "Investment & Finance (career transition)":
        summary = ("Kandidat berlatar belakang operasional mining dan konstruksi yang sedang bertransisi ke finance/investment. "
                   "Sorot hanya bukti CV yang relevan dengan biaya, pelaporan, analisis, komersial, atau pengendalian proyek; "
                   "lengkapi dengan sampel analisis keuangan yang dibuat secara independen.")
    elif role_track == "Mining & Operations Leadership":
        summary = "Kandidat dengan latar belakang mining/operasional; sesuaikan ringkasan dengan ruang lingkup produksi, keselamatan, produktivitas, dan kepemimpinan yang benar-benar tercantum di CV."
    elif role_track == "Construction & Civil Project Management":
        summary = "Kandidat dengan latar belakang konstruksi/sipil; sesuaikan ringkasan dengan proyek, pengendalian waktu/biaya/mutu, kontrak, dan koordinasi lapangan yang benar-benar tercantum di CV."
    else:
        summary = "Ringkasan perlu disusun setelah tugas utama dan bukti pengalaman pada CV dikonfirmasi."
    score = max(0, min(100, int(relevance_score or 0)))
    confidence = int(assess_job_quality(job).get("data_confidence", 0))
    coverage = requirements["requirement_coverage"]
    readiness = round(0.55 * score + 0.25 * (coverage if coverage is not None else 50) + 0.20 * confidence)
    if confidence < 45:
        priority = "Validasi listing dahulu"
        readiness_note = "Informasi lowongan belum cukup kuat; jangan mengirim lamaran sebelum verifikasi."
    elif requirements["unverified_required_evidence"]:
        priority = "Klarifikasi syarat wajib"
        readiness_note = "Ada syarat wajib yang belum terlihat di CV. Konfirmasi apakah Anda memiliki bukti lain sebelum memutuskan."
    elif readiness >= 72:
        priority = "Prioritas aplikasi tinggi"
        readiness_note = "Kecocokan awal dan informasi listing relatif mendukung; tetap periksa sumber resmi dan sesuaikan CV."
    elif readiness >= 52:
        priority = "Prioritas aplikasi menengah"
        readiness_note = "Peluang layak ditelaah; perkuat bukti kompetensi dan sesuaikan narasi sebelum apply."
    else:
        priority = "Prioritas aplikasi selektif"
        readiness_note = "Kecocokan awal terbatas; apply hanya bila ada bukti relevan tambahan atau alasan strategis."
    return {
        "target_role": role,
        "target_company": company,
        "target_track": role_track,
        "cv_summary_draft": summary,
        "keywords_supported_by_cv": matched_terms,
        "concepts_to_address": gaps[:8],
        "required_evidence_to_clarify": requirements["unverified_required_evidence"],
        "requirement_coverage": coverage,
        "application_readiness_score": readiness,
        "application_priority": priority,
        "readiness_note": readiness_note,
        "application_checklist": [
            "Validasi lowongan dan halaman karier perusahaan masih aktif.",
            "Sesuaikan headline dan ringkasan CV dengan tugas posisi.",
            "Pilih 2–3 pencapaian yang memiliki baseline, periode, hasil, dan bukti.",
            "Jawab setiap syarat wajib yang belum terlihat pada CV dengan bukti tambahan jika memang dimiliki.",
            "Lampirkan sampel kerja/analisis hanya jika relevan dan tidak melanggar kerahasiaan."
        ],
        "guardrail": "Draft ini bukan klaim final. Jangan memasukkan skill, pencapaian, angka, sertifikasi, atau pengalaman yang tidak dapat dibuktikan."
    }

def rank_employer_targets(jobs, profile, preferred_track=None, priority_weights=None, top_n=20):
    """Group only employers present in retrieved job listings; rank their opportunities."""
    grouped = {}
    for job in jobs:
        company = str(job.get("Perusahaan", "") or "").strip()
        if not company:
            continue
        assessment = assess_employer_opportunity(job, profile, preferred_track, priority_weights)
        key = _norm(company)
        item = grouped.setdefault(key, {
            "Perusahaan": company, "Skor Prioritas Perusahaan": 0,
            "Jumlah Lowongan Relevan": 0, "Jalur Terlihat": set(),
            "Contoh Posisi": [], "Kualitas Informasi": 0,
        })
        item["Jumlah Lowongan Relevan"] += 1
        item["Skor Prioritas Perusahaan"] = max(item["Skor Prioritas Perusahaan"], assessment["Employer Opportunity Score"])
        item["Jalur Terlihat"].add(assessment["Jalur Lowongan"])
        item["Kualitas Informasi"] = max(item["Kualitas Informasi"], assess_job_quality(job)["data_confidence"])
        if len(item["Contoh Posisi"]) < 4:
            item["Contoh Posisi"].append(str(job.get("Posisi", "") or "Posisi tidak disebutkan"))
    results = []
    for item in grouped.values():
        item["Jalur Terlihat"] = ", ".join(sorted(item["Jalur Terlihat"]))
        item["Contoh Posisi"] = " · ".join(item["Contoh Posisi"])
        results.append(item)
    return sorted(results, key=lambda x: (x["Skor Prioritas Perusahaan"], x["Jumlah Lowongan Relevan"], x["Kualitas Informasi"]), reverse=True)[:top_n]

_SCORE_JOB_V7_BASE = score_job
def score_job(job, profile, preferred_track=None, preferred_location="Indonesia", priority_weights=None):
    result = _SCORE_JOB_V7_BASE(job, profile, preferred_track, preferred_location, priority_weights)
    result.update(assess_employer_opportunity(job, profile, preferred_track, priority_weights))
    brief = build_application_brief(job, profile, result.get("Skor Prioritas Final"), preferred_track)
    result["CV Keywords Didukung"] = ", ".join(brief["keywords_supported_by_cv"]) or "-"
    result["Gap untuk Dijawab"] = ", ".join(brief["concepts_to_address"]) or "-"
    result["Persyaratan Wajib untuk Klarifikasi"] = ", ".join(brief["required_evidence_to_clarify"]) or "-"
    result["Skor Kesiapan Aplikasi"] = brief["application_readiness_score"]
    result["Prioritas Aplikasi"] = brief["application_priority"]
    result["Catatan Kesiapan"] = brief["readiness_note"]
    return result


# --- Career transition feasibility, outreach and development loop (v8) ------
# Scores are evidence/readiness indicators for planning, never hiring odds.
FINANCE_BRIDGE_ROLE_TERMS = (
    "mining finance analyst", "mining commercial analyst", "cost control analyst",
    "project controls analyst", "fp&a analyst", "financial analyst",
    "investment operations analyst", "commercial analyst"
)
FINANCE_TARGET_ROLE_TERMS = (
    "junior equity research analyst", "equity research analyst",
    "investment analyst", "research associate", "investment associate"
)

def _track_experience_years(profile, track):
    context = profile.get("candidate_context", {}) or {}
    years_map = profile.get("years_by_track") or context.get("experience_by_track", {}) or {}
    aliases = {
        "Mining & Operations Leadership": ("Mining & Operations", "Mining", "Mining & Operations Leadership"),
        "Construction & Civil Project Management": ("Construction & Civil", "Construction", "Construction & Civil Project Management"),
        "Investment & Finance (career transition)": ("Investment & Finance", "Finance", "Investment"),
    }
    for key in aliases.get(track, (track,)):
        value = years_map.get(key)
        if isinstance(value, (int, float)) and 0 <= value <= 50:
            return float(value)
    return None

def assess_career_transition_feasibility(job, profile, relevance_score=None,
                                         preferred_track=None, priority_weights=None):
    """Classify immediate/bridge/target fit using track-specific evidence and gaps."""
    title = str(job.get("Posisi", "") or "")
    text = _norm(" ".join((title, str(job.get("Tags", "") or ""),
                           str(job.get("Deskripsi", job.get("Description", "")) or ""))))
    semantic = semantic_job_match(job, profile)
    requirements = analyze_job_requirements(job, profile)
    track = semantic.get("semantic_track") or _track_for_text(title) or preferred_track
    years = _track_experience_years(profile, track) if track else None
    finance_bridge = any(term in text for term in FINANCE_BRIDGE_ROLE_TERMS)
    finance_target = any(term in text for term in FINANCE_TARGET_ROLE_TERMS)
    if track == "Investment & Finance (career transition)":
        if finance_bridge:
            stage, label = "Bridge", "Jalur jembatan finance"
        elif finance_target:
            stage, label = "Target", "Target finance/investment"
        else:
            stage, label = "Transition", "Transisi finance"
        track_years = _track_experience_years(profile, track)
        seniority_note = (
            "Pengalaman mining/konstruksi tidak dihitung sebagai masa kerja finance."
            if track_years is None or track_years == 0 else
            f"Pengalaman finance yang terdeteksi/tercatat: {track_years:g} tahun; validasi berdasarkan CV."
        )
    else:
        stage, label = "Core", "Kecocokan jalur pengalaman inti"
        seniority_note = (
            f"Sinyal pengalaman pada jalur ini: {years:g} tahun."
            if years is not None else
            "Lama pengalaman khusus jalur ini belum terverifikasi dari profil."
        )
    score = int(relevance_score if relevance_score is not None else 0)
    coverage = requirements.get("requirement_coverage")
    coverage_value = float(coverage) if isinstance(coverage, (int, float)) else 50.0
    overlap = len(semantic.get("semantic_overlap", []))
    gaps = len(semantic.get("semantic_gaps", []))
    evidence_factor = min(100, overlap * 18) if overlap else 20
    readiness = round(max(0, min(100, 0.45 * score + 0.30 * coverage_value + 0.25 * evidence_factor)))
    if stage == "Target" and readiness < 55:
        action = "Target jangka menengah; bangun bukti teknis sebelum menjadikannya lamaran utama."
    elif stage == "Bridge":
        action = "Prioritaskan bila persyaratan wajib dapat dibuktikan; peran ini menghubungkan pengalaman industri dengan finance."
    elif stage == "Core":
        action = "Jalur paling dekat dengan pengalaman industri; sesuaikan level dan lingkup tanggung jawab."
    else:
        action = "Periksa kedalaman skill dan senioritas; gunakan sebagai peluang transisi selektif."
    return {
        "transition_stage": stage, "transition_label": label,
        "transition_readiness_score": readiness,
        "semantic_evidence_count": overlap, "unverified_concept_count": gaps,
        "track_specific_experience_years": years,
        "mandatory_evidence_to_verify": requirements.get("unverified_required_evidence", []),
        "seniority_context": seniority_note, "recommended_action": action,
        "interpretation": "Skor kesiapan berbasis bukti dan kedekatan jalur; bukan probabilitas dipanggil atau diterima."
    }

def build_recruiter_outreach(job, profile, channel="LinkedIn", language="Bahasa Indonesia"):
    """Draft candidate-controlled outreach; never invent a recruiter identity/contact."""
    role = str(job.get("Posisi", "") or "posisi yang tersedia").strip()
    company = str(job.get("Perusahaan", "") or "perusahaan").strip()
    semantic = semantic_job_match(job, profile)
    supported = [x.replace("_", " ") for x in semantic.get("semantic_overlap", [])]
    if semantic.get("semantic_track") == "Investment & Finance (career transition)":
        value = "Saya memiliki latar belakang operasional mining dan konstruksi, dan sedang membangun kompetensi finance/investment secara terstruktur."
    elif semantic.get("semantic_track") == "Mining & Operations Leadership":
        value = "Saya memiliki pengalaman di lingkungan mining dan operasional; saya ingin memahami kebutuhan posisi ini dan kesesuaian ruang lingkupnya."
    else:
        value = "Saya memiliki pengalaman di lingkungan konstruksi/sipil dan pengelolaan pekerjaan lapangan; saya ingin memahami kebutuhan posisi ini."
    evidence_line = ("Kompetensi yang relevan dan dapat saya jelaskan lebih lanjut: " + ", ".join(supported[:4]) + ".") if supported else "Saya dapat menjelaskan pengalaman dan bukti kerja yang relevan apabila dibutuhkan."
    if language == "English":
        body = (f"Hello, I noticed the {role} opportunity at {company}. {value} "
                f"{evidence_line} Would you be open to sharing the key priorities and required qualifications for this role? "
                "I would be glad to provide my CV for your consideration. Thank you.")
        greeting = "Hello,"
    else:
        body = (f"Halo, saya melihat informasi lowongan {role} di {company}. {value} "
                f"{evidence_line} Apabila berkenan, saya ingin mengetahui prioritas utama dan persyaratan penting untuk posisi tersebut. "
                "Saya siap mengirimkan CV untuk dipertimbangkan. Terima kasih.")
        greeting = "Halo,"
    return {
        "channel": channel, "subject": f"Ketertarikan pada posisi {role} — {company}",
        "greeting": greeting, "message": body,
        "personalization_prompts": [
            "Ganti sapaan dengan nama hanya jika nama recruiter benar-benar diketahui.",
            "Sebutkan satu alasan spesifik tertarik pada perusahaan setelah memeriksa sumber resmi.",
            "Lampirkan CV hanya setelah meninjau dan memastikan semua klaim akurat."
        ],
        "privacy_note": "Tidak ada nama, email, atau akun recruiter yang dibuat atau dicari secara otomatis."
    }

def build_skill_development_plan(jobs, profile, preferred_track=None, horizon_days=90):
    """Convert recurring job-market gaps into a practical evidence-producing plan."""
    gap_counts, examples = {}, {}
    for job in jobs or []:
        semantic = semantic_job_match(job, profile)
        for gap in semantic.get("semantic_gaps", []):
            gap_counts[gap] = gap_counts.get(gap, 0) + 1
            examples.setdefault(gap, str(job.get("Posisi", "") or "Lowongan terkait"))
    ranked_gaps = sorted(gap_counts, key=lambda x: (-gap_counts[x], x))[:8]
    finance = preferred_track == "Investment & Finance (career transition)"
    if finance:
        milestones = [
            {"periode": "Hari 1–30", "fokus": "Hubungan tiga laporan keuangan: laba rugi, neraca, arus kas; rekonsiliasi perubahan kas dan modal kerja.", "artefak": "Satu workbook rekonsiliasi tiga laporan dari laporan publik emiten."},
            {"periode": "Hari 31–60", "fokus": "Analisis historis 3–5 tahun: pertumbuhan, margin, leverage, cash conversion, kualitas laba, dan risiko industri.", "artefak": "Laporan analisis perusahaan 3–5 halaman dengan sumber data."},
            {"periode": "Hari 61–90", "fokus": "Forecast terintegrasi, valuasi dasar, skenario, dan investment thesis.", "artefak": "Model forecast/valuasi sederhana dan memo tesis investasi dengan asumsi terbuka."}
        ]
    else:
        milestones = [
            {"periode": "Hari 1–30", "fokus": "Pilih dua gap paling sering muncul dan petakan terhadap pengalaman aktual.", "artefak": "Matriks kompetensi dan dua studi kasus berbasis bukti."},
            {"periode": "Hari 31–60", "fokus": "Perdalam metode, tools, standar, atau sertifikasi yang benar-benar diminta lowongan sasaran.", "artefak": "Satu contoh kerja terstruktur dan catatan pembelajaran."},
            {"periode": "Hari 61–90", "fokus": "Uji kesiapan melalui mock interview dan lamaran terarah.", "artefak": "Portofolio bukti, CV terarah, dan evaluasi respons lamaran."}
        ]
    return {
        "priority_gaps": [{"skill": x, "job_mentions": gap_counts[x], "example_role": examples[x]} for x in ranked_gaps],
        "milestones": milestones,
        "horizon_days": horizon_days,
        "principle": "Prioritas gap didasarkan pada lowongan yang benar-benar ditemukan; frekuensi bukan ukuran mutlak pentingnya skill. Jangan mengklaim kompetensi sebelum memiliki bukti."
    }



# --- Application portfolio and follow-up prioritization (v9) ----------------
from datetime import date, timedelta

def build_application_followup_queue(rows, today=None):
    """Prioritize a candidate's own tracker; never sends messages automatically."""
    today = today or date.today()
    terminal = {"offer", "rejected", "withdrawn"}
    output = []
    for row in rows or []:
        status = str(row.get("Status", "Target") or "Target").strip()
        if status.lower() in terminal:
            continue
        applied_raw = str(row.get("Tanggal Lamar", "") or "").strip()
        follow_raw = str(row.get("Tanggal Tindak Lanjut", "") or "").strip()
        due = None
        source = "Belum dijadwalkan"
        if follow_raw:
            try:
                due = date.fromisoformat(follow_raw[:10])
                source = "Tanggal tindak lanjut kandidat"
            except ValueError:
                due = None
        if due is None and applied_raw:
            try:
                due = date.fromisoformat(applied_raw[:10]) + timedelta(days=7)
                source = "Estimasi 7 hari setelah melamar"
            except ValueError:
                due = None
        if due is None and status.lower() in {"applied", "hr screening", "interview", "technical test"}:
            urgency = "Jadwalkan tindak lanjut"
            days = None
        elif due is None:
            urgency, days = "Lengkapi tanggal / rencana", None
        else:
            days = (due - today).days
            urgency = "Terlambat" if days < 0 else ("Hari ini" if days == 0 else ("Dalam 3 hari" if days <= 3 else "Terjadwal"))
        output.append({
            "Posisi": row.get("Posisi", ""), "Perusahaan": row.get("Perusahaan", ""),
            "Status": status, "Tanggal Tindak Lanjut": due.isoformat() if due else "",
            "Prioritas Follow-up": urgency, "Dasar Jadwal": source,
            "Link": row.get("Link", "")
        })
    order = {"Terlambat": 0, "Hari ini": 1, "Dalam 3 hari": 2, "Jadwalkan tindak lanjut": 3, "Lengkapi tanggal / rencana": 4, "Terjadwal": 5}
    return sorted(output, key=lambda x: (order.get(x["Prioritas Follow-up"], 9), x["Tanggal Tindak Lanjut"] or "9999-99-99"))


# --- Evidence-based interview competency pack (v10) -------------------------
def build_interview_competency_pack(job, profile):
    """Generate role-specific prompts and answer evidence checks, not fabricated answers."""
    semantic = semantic_job_match(job, profile)
    requirements = analyze_job_requirements(job, profile)
    track = semantic.get("semantic_track") or "General"
    gaps = semantic.get("semantic_gaps", [])
    overlap = semantic.get("semantic_overlap", [])
    prompts = [
        {"area": "Pengalaman dan konteks", "question": "Ceritakan satu pekerjaan paling relevan dengan tanggung jawab posisi ini. Apa konteks, tanggung jawab pribadi, tindakan, dan hasil yang dapat diverifikasi?", "evidence": "Siapkan contoh nyata, periode, lingkup tanggung jawab, dan hasil yang memang dapat dibuktikan."},
        {"area": "Problem solving", "question": "Ceritakan masalah operasional atau proyek yang paling menantang. Bagaimana Anda menganalisis penyebab dan memilih tindakan?", "evidence": "Siapkan kronologi, data sebelum/sesudah jika tersedia, peran pribadi, dan pembelajaran."},
        {"area": "Leadership", "question": "Bagaimana Anda menyelaraskan tim, target, keselamatan, biaya, dan kualitas ketika terjadi tekanan pekerjaan?", "evidence": "Bedakan keputusan pribadi dari hasil kerja tim; jangan mengarang ukuran tim atau angka."}
    ]
    if track == "Investment & Finance (career transition)":
        prompts.extend([
            {"area": "Financial statements", "question": "Bagaimana laba bersih terhubung ke arus kas operasi, dan mengapa kenaikan laba tidak selalu berarti kas meningkat?", "evidence": "Jelaskan depresiasi, piutang, persediaan, utang usaha, dan item nonkas dengan contoh sederhana."},
            {"area": "Industry-to-finance bridge", "question": "Bagaimana pengalaman operasional mining/konstruksi membantu Anda memahami biaya, produktivitas, modal kerja, dan risiko bisnis?", "evidence": "Gunakan contoh pengalaman aktual; jangan menyebutnya sebagai pengalaman equity research."},
            {"area": "Investment analysis", "question": "Jika diminta menganalisis emiten, bagaimana Anda memulai dari model bisnis, laporan keuangan, risiko, valuasi, hingga tesis investasi?", "evidence": "Jika belum pernah membuat riset profesional, jelaskan kerangka belajar dan contoh analisis mandiri secara jujur."}
        ])
    elif track == "Mining & Operations Leadership":
        prompts.extend([
            {"area": "Production control", "question": "Bagaimana Anda memonitor rencana produksi, produktivitas alat, hambatan operasi, dan deviasi target?", "evidence": "Siapkan KPI yang benar-benar pernah Anda gunakan dan contoh tindakan koreksi."},
            {"area": "Safety and risk", "question": "Ceritakan bagaimana Anda menangani risiko keselamatan atau kondisi operasi yang tidak sesuai standar.", "evidence": "Jelaskan proses eskalasi, kontrol, dan hasil yang dapat dibuktikan."}
        ])
    elif track == "Construction & Civil Project Management":
        prompts.extend([
            {"area": "Project controls", "question": "Bagaimana Anda mengendalikan progres, biaya, mutu, perubahan pekerjaan, dan risiko keterlambatan proyek?", "evidence": "Siapkan contoh baseline, pelaporan progres, isu lapangan, dan keputusan yang pernah Anda ambil."},
            {"area": "Commercial and contract", "question": "Bagaimana Anda menangani perubahan lingkup, koordinasi subkontraktor, atau isu komersial proyek?", "evidence": "Gunakan contoh kontrak/proyek yang boleh Anda ceritakan tanpa membuka informasi rahasia."}
        ])
    return {
        "target_role": job.get("Posisi", "Posisi target"),
        "track": track,
        "matched_concepts": overlap,
        "concept_gaps": gaps[:8],
        "unverified_requirements": requirements.get("unverified_required_evidence", []),
        "questions": prompts,
        "answer_framework": ["Situation: konteks dan tantangan", "Task: tanggung jawab pribadi", "Action: tindakan spesifik yang Anda lakukan", "Result: hasil yang dapat dibuktikan dan pembelajaran"],
        "guardrail": "Ini adalah pertanyaan latihan dan kerangka jawaban. Sistem tidak menulis pengalaman, angka pencapaian, sertifikasi, atau jawaban faktual atas nama kandidat."
    }
