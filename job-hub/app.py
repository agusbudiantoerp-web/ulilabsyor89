"""Job Hub — Personal Career & Job Acquisition Platform.
Focus: high-fit roles in mining/operations and construction, plus a clearly
labelled finance/investment transition track. Uses official/public APIs and
search deep-links; it does not scrape sites that prohibit scraping.
"""
from urllib.parse import quote_plus

from io import BytesIO
import re

import pandas as pd
import requests
import streamlit as st

from recommendation_engine import extract_candidate_profile, build_search_queries, rank_jobs, build_career_strategy, rank_candidate_roles, build_candidate_action_plan, build_career_positioning, rank_employer_targets, build_application_brief, assess_career_transition_feasibility, build_recruiter_outreach, build_skill_development_plan, build_application_followup_queue, build_interview_competency_pack
from docx import Document

st.set_page_config(page_title="Job Hub | Agus Budianto", page_icon="💼", layout="wide")

TIMEOUT = 18
HEADERS = {"User-Agent": "JobHub-CareerAssistant/2.0"}
STATUSES = ["Target", "Applied", "HR Screening", "Interview", "Technical Test", "Offer", "Rejected", "Withdrawn"]
ROLE_PROFILES = {
    "Mining & Operations Leadership": {
        "query": "Mining Manager",
        "queries": ["Mining Manager", "Production Manager Mining", "Mine Superintendent", "Operations Manager Mining"],
        "keywords": ["mining", "mine", "production", "pit", "coal", "operations", "plant", "superintendent", "site manager", "fleet", "hauling"],
        "description": "Jalur dengan kecocokan pengalaman paling kuat: produksi, operasi tambang, dan kepemimpinan lapangan.",
    },
    "Construction & Civil Project Management": {
        "query": "Construction Project Manager",
        "queries": ["Construction Project Manager", "Civil Project Manager", "Construction Manager", "Site Manager"],
        "keywords": ["construction", "civil", "project manager", "site manager", "engineering", "contract", "project control", "infrastructure", "quantity surveyor"],
        "description": "Memanfaatkan pengalaman konstruksi/sipil dan koordinasi pelaksanaan proyek.",
    },
    "Investment & Finance (career transition)": {
        "query": "Investment Analyst",
        "queries": ["Mining Finance Analyst", "Cost Control Analyst", "Project Controls Analyst", "Investment Operations Analyst", "Junior Equity Research Analyst", "Financial Analyst"],
        "keywords": ["investment", "equity research", "financial analyst", "portfolio", "capital market", "valuation", "corporate finance", "research analyst"],
        "description": "Jalur transisi. Prioritaskan associate/junior analyst, investment operations, dan peran yang menerima kandidat lintas industri.",
    },
}

def secret(name: str) -> str:
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


def make_row(source, title, company, location, url, date="", salary="", tags=""):
    return {
        "Sumber": source, "Posisi": title or "Tidak disebutkan",
        "Perusahaan": company or "Tidak disebutkan", "Lokasi": location or "Tidak disebutkan",
        "Gaji/Budget": salary or "Tidak dicantumkan", "Tanggal": date or "",
        "Tags": tags or "", "Link": url or "",
    }


@st.cache_data(ttl=900, show_spinner=False)
def fetch_remotive(q):
    response = requests.get(
        "https://remotive.com/api/remote-jobs", params={"search": q},
        headers=HEADERS, timeout=TIMEOUT,
    )
    response.raise_for_status()
    jobs = response.json().get("jobs", [])
    return [make_row("Remotive", j.get("title"), j.get("company_name"),
        j.get("candidate_required_location", "Remote"), j.get("url"),
        (j.get("publication_date") or "")[:10], j.get("salary"),
        ", ".join(j.get("tags", [])[:6])) for j in jobs]


@st.cache_data(ttl=900, show_spinner=False)
def fetch_remoteok(q):
    response = requests.get("https://remoteok.com/api", headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    terms = [w for w in q.lower().split() if len(w) > 2]
    output = []
    for job in response.json()[1:]:
        blob = f"{job.get('position', '')} {' '.join(job.get('tags', []))} {job.get('company', '')}".lower()
        if not terms or any(term in blob for term in terms):
            low, high = job.get("salary_min"), job.get("salary_max")
            salary = f"${low:,}-${high:,}" if low and high else ""
            output.append(make_row("RemoteOK", job.get("position"), job.get("company"),
                job.get("location") or "Remote", job.get("url"),
                (job.get("date") or "")[:10], salary, ", ".join(job.get("tags", [])[:6])))
    return output


@st.cache_data(ttl=900, show_spinner=False)
def fetch_arbeitnow(q):
    response = requests.get("https://www.arbeitnow.com/api/job-board-api",
                            headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    terms = [w for w in q.lower().split() if len(w) > 2]
    output = []
    for job in response.json().get("data", []):
        blob = f"{job.get('title', '')} {' '.join(job.get('tags', []))} {job.get('company_name', '')}".lower()
        if not terms or any(term in blob for term in terms):
            output.append(make_row("Arbeitnow", job.get("title"), job.get("company_name"),
                job.get("location"), job.get("url"), "", "",
                ", ".join(job.get("tags", [])[:6])))
    return output


@st.cache_data(ttl=900, show_spinner=False)
def fetch_jooble(q, loc, key):
    response = requests.post(
        f"https://jooble.org/api/{key}",
        json={"keywords": q, "location": loc}, headers=HEADERS, timeout=TIMEOUT,
    )
    response.raise_for_status()
    return [make_row("Jooble", j.get("title"), j.get("company"), j.get("location"),
        j.get("link"), (j.get("updated") or "")[:10], j.get("salary"), j.get("type"))
        for j in response.json().get("jobs", [])]


@st.cache_data(ttl=900, show_spinner=False)
def fetch_freelancer(q, token):
    headers = dict(HEADERS)
    if token:
        headers["freelancer-oauth-v1"] = token
    response = requests.get(
        "https://www.freelancer.com/api/projects/0.1/projects/active/",
        params={"query": q, "limit": 30, "compact": "true", "job_details": "true"},
        headers=headers, timeout=TIMEOUT,
    )
    response.raise_for_status()
    output = []
    for project in response.json().get("result", {}).get("projects", []):
        budget = project.get("budget", {}) or {}
        currency = (project.get("currency") or {}).get("sign", "$")
        salary = f"{currency}{budget.get('minimum', '?')}-{currency}{budget.get('maximum', '?')}"
        output.append(make_row("Freelancer", project.get("title"), "Client", "Remote",
            f"https://www.freelancer.com/projects/{project.get('seo_url', '')}", "", salary,
            ", ".join(x.get("name", "") for x in project.get("jobs", [])[:6])))
    return output


def search_links(q, loc):
    keyword, place = quote_plus(q), quote_plus(loc)
    return {
        "LinkedIn": f"https://www.linkedin.com/jobs/search/?keywords={keyword}&location={place}",
        "JobStreet": f"https://id.jobstreet.com/id/jobs?keywords={keyword}&where={place}",
        "Indeed": f"https://id.indeed.com/jobs?q={keyword}&l={place}",
        "Glints": f"https://glints.com/id/opportunities/jobs/explore?keyword={keyword}",
        "Kalibrr": f"https://www.kalibrr.com/job-board/te/{keyword}",
        "Google Jobs": f"https://www.google.com/search?q={keyword}+lowongan+{place}&ibp=htl;jobs",
    }


def fit_score(record, keywords):
    title = str(record.get("Posisi", "")).lower()
    tags = str(record.get("Tags", "")).lower()
    company = str(record.get("Perusahaan", "")).lower()
    title_hits = [word for word in keywords if word in title]
    tag_hits = [word for word in keywords if word in tags]
    company_hits = [word for word in keywords if word in company]
    score = min(100, len(set(title_hits)) * 18 + len(set(tag_hits)) * 8 + len(set(company_hits)) * 3)
    return score


def extract_cv_text(upload):
    """Extract text from PDF, DOCX, or TXT without storing the original file."""
    name = upload.name.lower()
    raw = upload.getvalue()
    if name.endswith(".txt"):
        return raw.decode("utf-8", errors="replace")
    if name.endswith(".docx"):
        document = Document(BytesIO(raw))
        paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                paragraphs.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(paragraphs)
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(raw))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError:
            raise ValueError("Pembaca PDF belum terpasang. Tambahkan pypdf ke requirements.txt.")
    raise ValueError("Format file belum didukung. Gunakan PDF, DOCX, atau TXT.")


def call_ai(system_prompt, user_prompt, api_key, model="gpt-4o-mini"):
    """Optional OpenAI API integration; no key means AI generation is unavailable."""
    if not api_key:
        raise ValueError("OPENAI_API_KEY belum diatur di Streamlit Secrets.")
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model, "temperature": 0.3,
              "messages": [{"role": "system", "content": system_prompt},
                           {"role": "user", "content": user_prompt}]},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


def keyword_match(text, keywords):
    lower = text.lower()
    return [word for word in keywords if word.lower() in lower]


def init_state():
    if "job_results" not in st.session_state:
        st.session_state.job_results = pd.DataFrame()
    if "cv_text" not in st.session_state:
        st.session_state.cv_text = ""
    if "application_tracker" not in st.session_state:
        st.session_state.application_tracker = pd.DataFrame(columns=[
            "Posisi", "Perusahaan", "Lokasi", "Sumber", "Status", "Tanggal Lamar",
            "Kontak/HR", "Tindak Lanjut", "Tanggal Tindak Lanjut", "Prioritas",
            "Catatan", "Link",
        ])
    else:
        tracker_columns = ["Tanggal Tindak Lanjut", "Prioritas", "Catatan"]
        for column in tracker_columns:
            if column not in st.session_state.application_tracker.columns:
                st.session_state.application_tracker[column] = ""


init_state()
st.title("💼 Job Hub")
st.caption("Personal Career & Job Acquisition Platform · Agus Budianto")
st.markdown("Temukan peluang yang relevan, prioritaskan lamaran, dan pantau proses rekrutmen dalam satu workspace.")

with st.sidebar:
    st.header("🎯 Target karier")
    track = st.selectbox("Jalur karier", list(ROLE_PROFILES), index=0)
    profile = ROLE_PROFILES[track]
    st.caption(profile["description"])
    query = st.text_input("Kata kunci lowongan", value=profile["query"])
    location = st.text_input("Lokasi", value="Indonesia")
    sources = st.multiselect(
        "Sumber API", ["Remotive", "RemoteOK", "Arbeitnow", "Jooble", "Freelancer"],
        default=["Jooble", "Remotive", "RemoteOK"],
        help="Jooble paling relevan untuk pencarian lokal jika API key sudah diisi.",
    )
    jooble_key = st.text_input("Jooble API key", value=secret("JOOBLE_API_KEY"), type="password")
    fl_token = st.text_input("Freelancer OAuth token (opsional)", value=secret("FREELANCER_OAUTH_TOKEN"), type="password")
    search_button = st.button("🔎 Cari lowongan", type="primary", use_container_width=True)
    st.caption("Data API di-cache 15 menit. Situs yang tidak menyediakan API dibuka melalui pencarian resmi.")

tab_search, tab_cv, tab_cv_jobs, tab_match, tab_letter, tab_interview, tab_tracker, tab_dashboard, tab_strategy = st.tabs(["🔎 Pencarian", "📄 AI CV Analyzer", "🧠 CV Job Finder", "🎯 AI Job Matching", "✉️ Cover Letter", "🎤 Interview Prep", "📌 Tracker", "📊 Pipeline Dashboard", "🧭 Strategi"])

with tab_search:
    st.subheader("Pencarian lintas sumber")
    st.write(f"**Target saat ini:** {track}")
    st.caption("Untuk mempercepat hasil, cari satu jabatan spesifik terlebih dahulu. Ulangi dengan kata kunci jabatan terkait.")
    link_cols = st.columns(3)
    for index, (name, url) in enumerate(search_links(query, location).items()):
        link_cols[index % 3].link_button(name, url, use_container_width=True)

    if search_button:
        collected, errors = [], []
        fetchers = {
            "Remotive": lambda: fetch_remotive(query),
            "RemoteOK": lambda: fetch_remoteok(query),
            "Arbeitnow": lambda: fetch_arbeitnow(query),
            "Jooble": lambda: fetch_jooble(query, location, jooble_key) if jooble_key else (_ for _ in ()).throw(ValueError("Tambahkan Jooble API key di Secrets atau sidebar.")),
            "Freelancer": lambda: fetch_freelancer(query, fl_token),
        }
        with st.spinner("Mengambil lowongan dari sumber yang dipilih..."):
            for source in sources:
                try:
                    collected.extend(fetchers[source]())
                except Exception as exc:
                    errors.append(f"{source}: {type(exc).__name__} — {exc}")
        if collected:
            results = pd.DataFrame(collected).drop_duplicates(subset=["Posisi", "Perusahaan", "Link"])
            results["Skor kecocokan"] = results.apply(lambda item: fit_score(item, profile["keywords"]), axis=1)
            results["Prioritas"] = results["Skor kecocokan"].apply(
                lambda score: "Tinggi" if score >= 35 else ("Perlu ditinjau" if score >= 15 else "Rendah"))
            st.session_state.job_results = results.sort_values(
                ["Skor kecocokan", "Tanggal"], ascending=[False, False]).reset_index(drop=True)
        else:
            st.session_state.job_results = pd.DataFrame()
        st.session_state.search_errors = errors

    for error in st.session_state.get("search_errors", []):
        st.warning(error)

    results = st.session_state.job_results
    if not results.empty:
        high = int((results["Prioritas"] == "Tinggi").sum())
        m1, m2, m3 = st.columns(3)
        m1.metric("Lowongan ditemukan", len(results))
        m2.metric("Prioritas tinggi", high)
        m3.metric("Sumber aktif", results["Sumber"].nunique())
        st.info("Skor adalah penyaringan kata kunci awal, bukan penilaian HRD atau jaminan lolos seleksi. Baca persyaratan asli sebelum melamar.")
        f1, f2 = st.columns([2, 1])
        phrase = f1.text_input("Filter posisi/perusahaan/tags", key="result_filter")
        priority = f2.multiselect("Prioritas", ["Tinggi", "Perlu ditinjau", "Rendah"],
                                  default=["Tinggi", "Perlu ditinjau"])
        filtered = results[results["Prioritas"].isin(priority)].copy()
        if phrase:
            mask = filtered[["Posisi", "Perusahaan", "Tags", "Lokasi"]].astype(str).apply(
                lambda column: column.str.contains(phrase, case=False, na=False)).any(axis=1)
            filtered = filtered[mask]
        st.caption(f"{len(filtered)} lowongan setelah filter")
        display = filtered.copy()
        display.insert(0, "Pilih", False)
        edited = st.data_editor(
            display, hide_index=True, use_container_width=True,
            disabled=[column for column in display.columns if column != "Pilih"],
            column_config={
                "Pilih": st.column_config.CheckboxColumn("Tambah ke tracker"),
                "Link": st.column_config.LinkColumn("Buka lowongan", display_text="Buka"),
                "Skor kecocokan": st.column_config.ProgressColumn("Skor kecocokan", min_value=0, max_value=100),
            },
            key="job_results_editor",
        )
        if st.button("➕ Tambahkan pilihan ke tracker", type="primary"):
            selected = edited[edited["Pilih"]]
            tracker = st.session_state.application_tracker.copy()
            added = 0
            for _, item in selected.iterrows():
                duplicate = ((tracker["Posisi"] == item["Posisi"]) &
                             (tracker["Perusahaan"] == item["Perusahaan"])).any() if not tracker.empty else False
                if not duplicate:
                    tracker.loc[len(tracker)] = {
                        "Posisi": item["Posisi"], "Perusahaan": item["Perusahaan"],
                        "Lokasi": item["Lokasi"], "Sumber": item["Sumber"],
                        "Status": "Target", "Tanggal Lamar": "", "Kontak/HR": "",
                        "Tindak Lanjut": "", "Tanggal Tindak Lanjut": "", "Prioritas": item.get("Prioritas Aplikasi", "Belum ditetapkan"),
                        "Catatan": "", "Link": item["Link"],
                    }
                    added += 1
            st.session_state.application_tracker = tracker
            st.success(f"{added} lowongan baru ditambahkan ke tracker.")
    else:
        st.info("Pilih jalur karier, sesuaikan kata kunci, lalu klik **Cari lowongan**. Untuk lowongan Indonesia, aktifkan Jooble dengan API key.")


with tab_cv:
    st.subheader("AI CV Analyzer")
    st.caption("Unggah CV, periksa hasil ekstraksi, lalu evaluasi relevansi dan kualitasnya.")
    cv_file = st.file_uploader("Unggah CV (PDF, DOCX, TXT)", type=["pdf", "docx", "txt"], key="cv_upload")
    if cv_file is not None:
        try:
            extracted = extract_cv_text(cv_file)
            if extracted.strip():
                st.session_state.cv_text = extracted[:30000]
                st.success(f"CV terbaca: {len(extracted):,} karakter.")
            else:
                st.warning("Teks tidak ditemukan. PDF hasil scan memerlukan OCR terlebih dahulu.")
        except Exception as exc:
            st.error(f"Gagal membaca CV: {exc}")
    cv_text = st.text_area("Teks CV (dapat diedit)", value=st.session_state.cv_text, height=230, key="cv_text_input")
    st.session_state.cv_text = cv_text
    cv_track = st.selectbox("Target evaluasi", list(ROLE_PROFILES), key="cv_target")
    if st.button("Analisis struktur dan kata kunci CV", type="primary", key="cv_analyze"):
        if not cv_text.strip():
            st.warning("Unggah CV atau tempel teks terlebih dahulu.")
        else:
            sections = {
                "Kontak": bool(re.search(r"@|\+?\d[\d\s-]{7,}", cv_text)),
                "Ringkasan profesional": any(x in cv_text.lower() for x in ["professional summary", "profil", "summary", "objective"]),
                "Pengalaman kerja": any(x in cv_text.lower() for x in ["experience", "pengalaman", "employment"]),
                "Pendidikan": any(x in cv_text.lower() for x in ["education", "pendidikan", "university", "universitas"]),
                "Keterampilan": any(x in cv_text.lower() for x in ["skills", "keahlian", "competencies", "kompetensi"]),
                "Pencapaian terukur": bool(re.search(r"\b\d+\s?%|\b\d+[,.]?\d*\s?(million|billion|juta|miliar|ton|km|proyek)", cv_text.lower())),
            }
            matched = keyword_match(cv_text, ROLE_PROFILES[cv_track]["keywords"])
            st.session_state.cv_analysis = {"sections": sections, "matched": matched, "track": cv_track}
    analysis_result = st.session_state.get("cv_analysis")
    if analysis_result:
        st.metric("Kata kunci relevan", f"{len(analysis_result['matched'])} / {len(ROLE_PROFILES[analysis_result['track']]['keywords'])}")
        for section, present in analysis_result["sections"].items():
            st.write(("✅ " if present else "⚠️ ") + section)
        st.write("**Kata kunci terdeteksi:** " + (", ".join(analysis_result["matched"]) or "Belum ditemukan"))
    if st.button("Minta evaluasi AI mendalam", key="cv_ai_review"):
        if not cv_text.strip():
            st.warning("Isi CV terlebih dahulu.")
        else:
            try:
                st.session_state.cv_ai_review = call_ai(
                    "Anda konsultan rekrutmen senior. Evaluasi CV secara spesifik dan konstruktif: positioning, kekuatan, kelemahan, keyword gap, dan lima perbaikan prioritas. Jangan mengarang fakta atau pencapaian.",
                    f"Target: {cv_track}. Konteks kandidat: sekitar 7 tahun mining termasuk kepala produksi dan sekitar 7 tahun konstruksi/sipil.\nCV:\n{cv_text[:25000]}",
                    secret("OPENAI_API_KEY"))
            except Exception as exc:
                st.error(f"Evaluasi AI belum tersedia: {exc}")
    if st.session_state.get("cv_ai_review"):
        st.markdown(st.session_state.cv_ai_review)
    st.info("Pemeriksaan lokal bersifat heuristik, bukan skor ATS perusahaan atau jaminan lolos seleksi.")


with tab_cv_jobs:
    st.subheader("CV Job Finder — rekomendasi lowongan berbasis CV")
    st.caption("Engine menggabungkan bukti keterampilan dari CV, jalur karier pilihan Anda, dan kecocokan jabatan/lokasi. Skor bersifat heuristik dan dapat dijelaskan.")
    finder_cv = st.session_state.cv_text
    if not finder_cv.strip():
        st.warning("Mulai dengan mengunggah CV di tab AI CV Analyzer. Setelah CV terbaca, kembali ke menu ini.")
    else:
        preferred_track = st.selectbox(
            "Preferensi karier Anda",
            list(ROLE_PROFILES),
            index=list(ROLE_PROFILES).index("Investment & Finance (career transition)"),
            key="finder_preferred_track",
        )
        finder_location = st.text_input("Lokasi pekerjaan yang diinginkan", value=location, key="finder_location")
        finder_sources = st.multiselect(
            "Sumber lowongan yang dicari",
            ["Jooble", "Remotive", "RemoteOK", "Arbeitnow"],
            default=["Jooble", "Remotive", "RemoteOK"],
            key="finder_sources",
        )
        st.markdown("**Bobot preferensi karier Anda**")
        st.caption("Atur prioritas pribadi. Bobot 5 berarti sangat diprioritaskan; 1 berarti prioritas rendah. Engine tetap memeriksa bukti keterampilan pada CV.")
        w1, w2, w3 = st.columns(3)
        mining_weight = w1.slider("Mining / Operasional", 1, 5, 4, key="pref_mining")
        construction_weight = w2.slider("Konstruksi / Sipil", 1, 5, 3, key="pref_construction")
        finance_weight = w3.slider("Finance / Investment", 1, 5, 5, key="pref_finance")
        preference_weights = {
            "Mining & Operations Leadership": mining_weight,
            "Construction & Civil Project Management": construction_weight,
            "Investment & Finance (career transition)": finance_weight,
        }
        candidate_context = {
            "declared_experience_years": 14,
            "experience_by_track": {"Mining & Operations": 7, "Construction & Civil": 7},
            "background_tracks": [
                "Mining & Operations Leadership",
                "Construction & Civil Project Management",
            ],
            "career_goal": "Membangun karier sebagai investment professional; terbuka pada peran finance yang memanfaatkan pengalaman mining dan konstruksi.",
        }
        candidate_profile = extract_candidate_profile(
            finder_cv, preferred_track, preference_weights, candidate_context
        )
        st.markdown("**Profil kandidat yang terdeteksi**")
        p1, p2, p3 = st.columns(3)
        p1.metric("Skill/kompetensi terdeteksi", len(candidate_profile["skills"]))
        p2.metric("Estimasi senioritas", f"{candidate_profile['years_detected']} tahun" if candidate_profile["years_detected"] else "Belum terbaca")
        p3.metric("Status transisi finance", candidate_profile["finance_readiness"])
        st.caption("Dasar estimasi senioritas: " + candidate_profile["years_source"] + ". Konteks profil dipisahkan dari bukti keterampilan yang benar-benar terbaca di CV.")
        st.write("**Jalur yang didukung bukti CV:** " + (" · ".join(candidate_profile["inferred_tracks"]) if candidate_profile["inferred_tracks"] else "Belum cukup bukti spesifik; gunakan bobot preferensi dan latar belakang yang Anda nyatakan."))
        st.write("**Latar belakang yang Anda nyatakan:** sekitar 7 tahun mining/operasional dan 7 tahun konstruksi/sipil (sekitar 14 tahun gabungan). Angka ini konteks pengalaman, bukan bukti otomatis atas setiap skill.")
        st.info(candidate_profile["transition_note"])
        if candidate_profile["transferable_skills"]:
            st.write("**Kompetensi lintas industri yang dapat dijembatani ke finance:** " + ", ".join(candidate_profile["transferable_skills"].values()))
        st.write("**Prioritas pilihan Anda:** " + " · ".join(f"{name} ({weight}/5)" for name, weight in sorted(preference_weights.items(), key=lambda item: item[1], reverse=True)))
        st.write("**Jalur yang dianalisis:** " + " · ".join(candidate_profile["tracks"]))
        if candidate_profile["skills"]:
            st.write("**Kompetensi dari CV:** " + ", ".join(x.replace("_", " ").title() for x in candidate_profile["skills"]))
            evidence_rows = [
                {"Kompetensi": skill.replace("_", " ").title(), "Istilah yang ditemukan": ", ".join(terms),
                 "Kekuatan sinyal": candidate_profile.get("evidence_strength", {}).get(skill, "single signal")}
                for skill, terms in candidate_profile.get("evidence", {}).items()
            ]
            with st.expander("Lihat jejak bukti kompetensi dari CV"):
                st.dataframe(pd.DataFrame(evidence_rows), hide_index=True, use_container_width=True)
        ranked_roles = rank_candidate_roles(candidate_profile, preferred_track, preference_weights, top_n=24)
        candidate_profile["recommended_roles"] = [item["role"] for item in ranked_roles]
        st.write("**Jabatan target yang disarankan (peringkat engine):**")
        role_table = pd.DataFrame([{
            "Jabatan": item["role"], "Jalur": item["track"],
            "Skor prioritas": item["score"], "Bukti CV": ", ".join(item["matched_skills"]) or "Belum terbaca",
            "Skill belum terverifikasi": ", ".join(item["unverified_skills"]) or "-"
        } for item in ranked_roles[:12]])
        st.dataframe(role_table, hide_index=True, use_container_width=True)
        st.caption("Peringkat jabatan menggabungkan bukti CV, prioritas jalur pilihan, dan nilai transferabilitas untuk peran jembatan. Skor bukan peluang diterima.")
        action_plan = build_candidate_action_plan(candidate_profile, preferred_track, preference_weights)
        career_strategy = action_plan["strategy"]
        st.markdown("**Peta transisi dan pengembangan karier**")
        st.write("**Status jalur:** " + career_strategy["readiness"])
        st.write(career_strategy["rationale"])
        for stage in career_strategy["pathway"]:
            with st.expander(f'{stage["stage"]} — {", ".join(stage["roles"])}'):
                st.write(stage["purpose"])
        st.write("**Fokus pengembangan:**")
        for item in career_strategy["development_priorities"]:
            st.write("• " + item)
        if career_strategy["skill_gaps"]:
            st.caption("Area yang belum terdeteksi dari CV (bukan berarti tidak dimiliki): " + ", ".join(career_strategy["skill_gaps"]))
        st.caption(career_strategy["guardrail"])
        st.markdown("**Rencana aksi pengembangan kompetensi**")
        st.dataframe(pd.DataFrame(action_plan["actions"]), hide_index=True, use_container_width=True)
        st.caption("Rekomendasi menggabungkan preferensi Anda dengan bukti CV. Jalur finance tetap ditampilkan sebagai jalur transisi bila kompetensinya muncul di CV atau dipilih.")

        # v6: CV positioning variants are evidence-aware and use fill-in templates.
        positioning = build_career_positioning(candidate_profile, preferred_track, preference_weights)
        st.markdown("**Career Positioning & CV Optimization — 3 versi profil karier**")
        st.caption("Pilih narasi sesuai lowongan. Engine tidak mengarang angka, pencapaian, sertifikasi, nilai proyek, atau pengalaman investasi.")
        for track_name, variant in positioning["variants"].items():
            with st.expander(variant["headline"]):
                st.write(variant["summary"])
                st.write("**Target jabatan:** " + " · ".join(variant["target_roles"]))
                st.write("**Sinyal kompetensi dari CV:** " + (", ".join(x.replace("_", " ").title() for x in variant["detected_skills"]) or "Belum terdeteksi; perlu klarifikasi"))
                st.write("**Bukti yang perlu disiapkan:**")
                for proof in variant["proof_focus"]:
                    st.write("• " + proof)
                st.caption(variant["guardrail"])
        with st.expander("Template achievement bullets — lengkapi hanya dengan data aktual"):
            st.dataframe(pd.DataFrame({"Template": positioning["achievement_bullet_templates"]}), hide_index=True, use_container_width=True)
            st.info(positioning["evidence_policy"])
        with st.expander("Roadmap pengembangan 6–12 bulan untuk finance & investment"):
            st.caption("Roadmap ini mengikuti prioritas transisi finance; hasilnya berupa artefak portofolio, bukan klaim pengalaman kerja.")
            st.dataframe(pd.DataFrame(positioning["finance_roadmap"], columns=["Periode", "Fokus", "Bukti hasil"]), hide_index=True, use_container_width=True)

        with st.expander("Recruiter Intelligence — prioritas perusahaan berdasarkan lowongan yang ditemukan"):
            st.caption("Hanya perusahaan yang benar-benar muncul pada hasil pencarian. Skor mengukur relevansi sektor, preferensi jalur, dan kelengkapan informasi lowongan; bukan reputasi perusahaan atau peluang diterima.")
            employer_targets = rank_employer_targets(
                st.session_state.get("cv_finder_results", pd.DataFrame()).to_dict("records"),
                candidate_profile, preferred_track, preference_weights, top_n=20
            ) if not st.session_state.get("cv_finder_results", pd.DataFrame()).empty else []
            if employer_targets:
                st.dataframe(pd.DataFrame(employer_targets), hide_index=True, use_container_width=True)
            else:
                st.info("Daftar prioritas perusahaan akan muncul setelah pencarian lowongan menghasilkan nama perusahaan.")
        with st.expander("Application Brief Builder — persiapan lamaran per posisi"):
            brief_source = st.session_state.get("cv_finder_results", pd.DataFrame())
            if not brief_source.empty:
                brief_labels = [
                    f"{row.get('Posisi', 'Posisi')} | {row.get('Perusahaan', 'Perusahaan')}"
                    for _, row in brief_source.iterrows()
                ]
                selected_brief_label = st.selectbox("Pilih lowongan untuk menyiapkan brief", brief_labels, key="application_brief_job")
                selected_brief_index = brief_labels.index(selected_brief_label)
                selected_brief_job = brief_source.iloc[selected_brief_index].to_dict()
                application_brief = build_application_brief(
                    selected_brief_job, candidate_profile,
                    selected_brief_job.get("Skor Prioritas Final"), preferred_track
                )
                st.metric("Skor kesiapan aplikasi", f"{application_brief['application_readiness_score']}/100", help="Skor heuristik gabungan kecocokan, bukti persyaratan, dan kualitas listing; bukan peluang diterima.")
                st.write("**Prioritas aplikasi:** " + application_brief["application_priority"])
                st.caption(application_brief["readiness_note"])
                st.write("**Ringkasan CV awal**")
                st.write(application_brief["cv_summary_draft"])
                st.write("**Kata kunci yang didukung CV:** " + (", ".join(application_brief["keywords_supported_by_cv"]) or "Belum terdeteksi"))
                st.write("**Konsep pekerjaan yang perlu dijawab:** " + (", ".join(application_brief["concepts_to_address"]) or "Tidak ada gap konsep yang terdeteksi"))
                st.write("**Persyaratan wajib yang perlu klarifikasi:** " + (", ".join(application_brief["required_evidence_to_clarify"]) or "Tidak ada sinyal persyaratan wajib yang belum terverifikasi"))
                st.markdown("**Checklist sebelum mengirim lamaran**")
                for checklist_item in application_brief["application_checklist"]:
                    st.write("• " + checklist_item)
                st.caption(application_brief["guardrail"])

                transition = assess_career_transition_feasibility(
                    selected_brief_job, candidate_profile,
                    selected_brief_job.get("Skor Prioritas Final", selected_brief_job.get("Skor Gabungan", 0)),
                    preferred_track, preference_weights
                )
                st.markdown("**Career Transition Feasibility**")
                st.write(f"**Klasifikasi:** {transition['transition_label']} · **Kesiapan:** {transition['transition_readiness_score']}/100")
                st.caption(transition["seniority_context"] + " " + transition["interpretation"])
                st.write(transition["recommended_action"])
                if transition["mandatory_evidence_to_verify"]:
                    st.warning("Syarat wajib untuk diverifikasi: " + ", ".join(transition["mandatory_evidence_to_verify"]))

                outreach = build_recruiter_outreach(selected_brief_job, candidate_profile)
                st.markdown("**Recruiter Outreach Draft**")
                st.caption("Template dapat disalin dan disesuaikan; sistem tidak mengarang identitas atau kontak recruiter.")
                st.text_area("Pesan pendek untuk recruiter", value=outreach["message"], height=150, key="jobhub_outreach_message")
                st.caption("Sebelum dikirim: " + " ".join(outreach["personalization_prompts"]))

                learning_plan = build_skill_development_plan(
                    brief_source.to_dict("records"), candidate_profile, preferred_track, 90
                )
                st.markdown("**Career Development Feedback Loop — 30/60/90 hari**")
                if learning_plan["priority_gaps"]:
                    st.dataframe(pd.DataFrame(learning_plan["priority_gaps"]), hide_index=True, use_container_width=True)
                st.dataframe(pd.DataFrame(learning_plan["milestones"]), hide_index=True, use_container_width=True)
                st.caption(learning_plan["principle"])

                interview_pack = build_interview_competency_pack(selected_brief_job, candidate_profile)
                st.markdown("**Interview Intelligence — pertanyaan berbasis posisi**")
                for item in interview_pack["questions"]:
                    with st.expander(item["area"] + ": " + item["question"]):
                        st.write("**Bukti jawaban yang perlu disiapkan:** " + item["evidence"])
                st.write("**Kerangka STAR**")
                for step in interview_pack["answer_framework"]:
                    st.write("• " + step)
                st.caption(interview_pack["guardrail"])
            else:
                st.info("Application brief tersedia setelah lowongan ditemukan.")

        preferred_role_for_links = st.selectbox("Jabatan untuk pencarian di job board", candidate_profile["recommended_roles"], key="finder_manual_role")
        manual_links = search_links(preferred_role_for_links, finder_location)
        manual_cols = st.columns(3)
        for link_index, (board_name, board_url) in enumerate(manual_links.items()):
            manual_cols[link_index % 3].link_button(board_name, board_url, use_container_width=True)
        if st.button("🔎 Cari lowongan berdasarkan CV", type="primary", key="cv_finder_search"):
            queries = build_search_queries(candidate_profile, preferred_track, max_queries=8, priority_weights=preference_weights)
            fetchers = {
                "Jooble": lambda q: fetch_jooble(q, finder_location, jooble_key) if jooble_key else (_ for _ in ()).throw(ValueError("JOOBLE_API_KEY belum diatur.")),
                "Remotive": lambda q: fetch_remotive(q),
                "RemoteOK": lambda q: fetch_remoteok(q),
                "Arbeitnow": lambda q: fetch_arbeitnow(q),
            }
            collected, errors = [], []
            with st.spinner(f"Mencari lowongan dari {len(finder_sources)} sumber dan {len(queries)} variasi jabatan..."):
                for source in finder_sources:
                    if source == "Jooble" and not jooble_key:
                        errors.append("Jooble: lewati pencarian karena JOOBLE_API_KEY belum diatur.")
                        continue
                    for search_query in queries:
                        try:
                            collected.extend(fetchers[source](search_query))
                        except Exception as exc:
                            errors.append(f"{source} · {search_query}: {type(exc).__name__} — {exc}")
            if collected:
                unique = pd.DataFrame(collected).drop_duplicates(subset=["Posisi", "Perusahaan", "Link"])
                ranked = rank_jobs(unique.to_dict("records"), candidate_profile, preferred_track, finder_location, preference_weights)
                st.session_state.cv_finder_results = pd.DataFrame(ranked)
                st.session_state.cv_finder_errors = errors
            else:
                st.session_state.cv_finder_results = pd.DataFrame()
                st.session_state.cv_finder_errors = errors
            st.session_state.cv_finder_queries = queries

        for error in st.session_state.get("cv_finder_errors", [])[:8]:
            st.warning(error)
        finder_results = st.session_state.get("cv_finder_results", pd.DataFrame())
        if not finder_results.empty:
            a, b, c, d = st.columns(4)
            a.metric("Lowongan unik", len(finder_results))
            b.metric("Prioritas tinggi", int((finder_results["Rekomendasi"] == "Prioritas tinggi").sum()))
            c.metric("Sumber terjangkau", finder_results["Sumber"].nunique())
            d.metric("Data cukup kuat", int((finder_results["Kepercayaan Data (%)"] >= 65).sum()))
            st.info("Engine menggabungkan bukti CV (35%), prioritas pribadi Anda (25%), kecocokan jabatan (20%), senioritas (10%), dan lokasi (10%). Skor Prioritas Final juga memperhitungkan kebaruan listing; Kepercayaan Data menilai kelengkapan informasi lowongan. Skor bukan probabilitas diterima. Skill yang belum terbukti di CV bukan berarti Anda tidak memilikinya.")
            st.caption("Lapisan requirement intelligence memisahkan sinyal persyaratan dan preferensi, bukti CV yang cocok, serta syarat yang belum terverifikasi. Semantic matching membaca konsep pekerjaan; application strategy mengubah hasilnya menjadi langkah apply yang realistis. Tidak ada auto-rejection.")
            view = finder_results.copy()
            view.insert(0, "Pilih", False)
            chosen = st.data_editor(
                view, hide_index=True, use_container_width=True,
                disabled=[col for col in view.columns if col != "Pilih"],
                column_config={
                    "Pilih": st.column_config.CheckboxColumn("Pilih"),
                    "Link": st.column_config.LinkColumn("Halaman Apply", display_text="Buka / Apply"),
                    "Skor Prioritas Final": st.column_config.ProgressColumn("Skor Prioritas Final", min_value=0, max_value=100),
                    "Skor Relevansi": st.column_config.ProgressColumn("Skor Relevansi", min_value=0, max_value=100),
                    "Kepercayaan Data (%)": st.column_config.ProgressColumn("Kepercayaan Data", min_value=0, max_value=100),
                },
                key="cv_finder_editor",
            )
            if st.button("➕ Tambahkan lowongan terpilih ke tracker", key="cv_finder_add_tracker"):
                tracker = st.session_state.application_tracker.copy()
                added = 0
                for _, item in chosen[chosen["Pilih"]].iterrows():
                    duplicate = ((tracker["Posisi"] == item["Posisi"]) & (tracker["Perusahaan"] == item["Perusahaan"])).any() if not tracker.empty else False
                    if not duplicate:
                        tracker.loc[len(tracker)] = {
                            "Posisi": item["Posisi"], "Perusahaan": item["Perusahaan"],
                            "Lokasi": item["Lokasi"], "Sumber": item["Sumber"],
                            "Status": "Target", "Tanggal Lamar": "", "Kontak/HR": "",
                            "Tindak Lanjut": "Direkomendasikan oleh CV Job Finder; periksa halaman lowongan sebelum apply.",
                            "Link": item["Link"],
                        }
                        added += 1
                st.session_state.application_tracker = tracker
                st.success(f"{added} lowongan ditambahkan ke tracker.")
            with st.expander("Lihat strategi melamar dan penjelasan semantic matching"):
                strategy_cols = [c for c in ["Posisi", "Perusahaan", "Strategi Melamar", "Tindakan Berikutnya", "Rencana Aksi", "Konsep Relevan", "Gap Konsep", "Cakupan Semantik (%)", "Peran Jembatan Finance", "Bukti Transferable"] if c in finder_results.columns]
                st.dataframe(finder_results[strategy_cols], hide_index=True, use_container_width=True)
            st.download_button(
                "⬇️ Unduh hasil rekomendasi CSV",
                data=finder_results.to_csv(index=False).encode("utf-8-sig"),
                file_name="cv_job_recommendations.csv", mime="text/csv",
            )
        else:
            st.info("Belum ada hasil. Periksa API key Jooble dan sumber pencarian. Remote job APIs dapat memiliki cakupan geografis yang terbatas.")
        st.warning("Pengiriman lamaran otomatis lintas LinkedIn/JobStreet/Indeed belum diaktifkan: masing-masing platform memerlukan integrasi resmi dan izin tersendiri. Tombol Buka / Apply membawa Anda ke halaman sumber; pengguna tetap mengonfirmasi pengiriman.")

with tab_match:
    st.subheader("AI Job Matching")
    st.caption("Bandingkan CV dengan persyaratan lowongan dan identifikasi gap yang perlu ditangani.")
    jd = st.text_area("Job description / requirements", height=220, key="match_jd")
    match_cv = st.text_area("CV / ringkasan pengalaman", value=st.session_state.cv_text, height=170, key="match_cv_text")
    if st.button("Jalankan AI Job Matching", type="primary", key="match_run"):
        if not jd.strip() or not match_cv.strip():
            st.warning("Isi job description dan CV terlebih dahulu.")
        else:
            try:
                st.session_state.match_ai_result = call_ai(
                    "Anda analis talent acquisition. Bandingkan CV dan lowongan. Pisahkan syarat wajib/preferensi, bukti pengalaman yang relevan, gap nyata, pertanyaan klarifikasi, serta rekomendasi APPLY / CONSIDER / LOW PRIORITY. Jangan menyamakan kata kunci dengan kompetensi dan jangan mengarang pengalaman.",
                    f"JOB DESCRIPTION:\n{jd[:16000]}\n\nCV:\n{match_cv[:16000]}",
                    secret("OPENAI_API_KEY"))
            except Exception as exc:
                st.error(f"AI matching belum tersedia: {exc}")
    if st.session_state.get("match_ai_result"):
        st.markdown(st.session_state.match_ai_result)

with tab_letter:
    st.subheader("AI Cover Letter Generator")
    with st.form("cover_letter_form"):
        role = st.text_input("Posisi", placeholder="Production Manager")
        company = st.text_input("Perusahaan")
        language = st.selectbox("Bahasa", ["Bahasa Indonesia", "English"])
        tone = st.selectbox("Gaya", ["Profesional dan ringkas", "Senior dan berorientasi hasil", "Formal"])
        letter_cv = st.text_area("CV / pencapaian relevan", value=st.session_state.cv_text, height=150)
        letter_jd = st.text_area("Deskripsi lowongan", height=130)
        letter_submit = st.form_submit_button("Buat cover letter", type="primary")
    if letter_submit:
        if not role.strip() or not company.strip() or not letter_cv.strip():
            st.warning("Posisi, perusahaan, dan CV wajib diisi.")
        else:
            try:
                st.session_state.generated_letter = call_ai(
                    "Tulis surat lamaran yang spesifik, ringkas, faktual, dan siap diedit. Jangan mengarang angka, sertifikasi, pencapaian, atau kontak. Gunakan placeholder bila data tidak tersedia.",
                    f"Bahasa: {language}. Gaya: {tone}. Posisi: {role}. Perusahaan: {company}.\nCV:\n{letter_cv[:14000]}\nLowongan:\n{letter_jd[:10000]}\nMaksimal 300 kata.",
                    secret("OPENAI_API_KEY"))
            except Exception as exc:
                st.error(f"Cover letter belum tersedia: {exc}")
    if st.session_state.get("generated_letter"):
        st.text_area("Draf cover letter", value=st.session_state.generated_letter, height=300)
        st.download_button("Unduh draf TXT", st.session_state.generated_letter.encode("utf-8"), "cover_letter.txt", "text/plain")

with tab_interview:
    st.subheader("Interview Preparation")
    prep_role = st.text_input("Posisi wawancara", value="Production Manager / Mining Operations Manager")
    prep_company = st.text_input("Perusahaan (opsional)", key="interview_company")
    prep_jd = st.text_area("Fokus / deskripsi lowongan", height=130, key="interview_jd")
    prep_lang = st.selectbox("Bahasa latihan", ["Bahasa Indonesia", "English"], key="interview_language")
    if st.button("Buat paket latihan wawancara", type="primary"):
        try:
            st.session_state.interview_pack = call_ai(
                "Anda hiring manager dan interview coach di mining, konstruksi, dan finance. Buat 10 pertanyaan realistis, alasan pertanyaan, kerangka jawaban STAR, serta pertanyaan balik kandidat. Jangan mengarang jawaban faktual kandidat.",
                f"Bahasa: {prep_lang}. Posisi: {prep_role}. Perusahaan: {prep_company}.\nLowongan:\n{prep_jd[:10000]}\nKandidat memiliki sekitar 7 tahun pengalaman mining termasuk kepala produksi dan sekitar 7 tahun konstruksi/sipil.",
                secret("OPENAI_API_KEY"))
        except Exception as exc:
            st.error(f"Paket AI belum tersedia: {exc}")
    if st.session_state.get("interview_pack"):
        st.markdown(st.session_state.interview_pack)
    with st.expander("Pertanyaan latihan dasar"):
        st.markdown("1. Ceritakan pengalaman memimpin tim lapangan.\n2. Bagaimana menjaga keselamatan dan target produksi?\n3. Ceritakan target yang tidak tercapai dan tindakan koreksi.\n4. Bagaimana mengendalikan biaya, produktivitas, dan kualitas?\n5. Ceritakan keputusan sulit yang pernah Anda ambil.")


with tab_tracker:
    st.subheader("Pantau setiap lamaran")
    st.caption("Tracker ini tersimpan selama sesi aplikasi. Unduh CSV secara berkala sebagai backup, lalu unggah kembali saat sesi baru.")
    tracker = st.session_state.application_tracker.copy()
    if tracker.empty:
        st.info("Belum ada lowongan. Tambahkan dari tab Pencarian peluang atau masukkan lamaran secara manual.")
    else:
        edited_tracker = st.data_editor(
            tracker, hide_index=True, use_container_width=True, num_rows="dynamic",
            column_config={
                "Status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True),
                "Link": st.column_config.LinkColumn("Link", display_text="Buka"),
                "Tanggal Lamar": st.column_config.TextColumn("Tanggal Lamar", help="Format YYYY-MM-DD"),
                "Tanggal Tindak Lanjut": st.column_config.TextColumn("Tanggal Tindak Lanjut", help="Format YYYY-MM-DD"),
                "Prioritas": st.column_config.SelectboxColumn("Prioritas", options=["Belum ditetapkan", "Tinggi", "Menengah", "Selektif"]),

            },
            key="tracker_editor",
        )
        st.session_state.application_tracker = edited_tracker
        counts = edited_tracker["Status"].value_counts()
        cols = st.columns(4)
        cols[0].metric("Target", int(counts.get("Target", 0)))
        cols[1].metric("Sudah melamar", int(counts.get("Applied", 0)))
        cols[2].metric("Interview", int(counts.get("Interview", 0)))
        cols[3].metric("Offer", int(counts.get("Offer", 0)))
    st.download_button(
        "⬇️ Backup tracker CSV",
        data=st.session_state.application_tracker.to_csv(index=False).encode("utf-8-sig"),
        file_name="job_hub_application_tracker.csv", mime="text/csv",
        use_container_width=True,
    )
    upload = st.file_uploader("Pulihkan tracker dari CSV", type=["csv"], key="tracker_upload")
    if upload is not None and st.button("Pulihkan data tracker"):
        try:
            restored = pd.read_csv(upload).fillna("")
            required = ["Posisi", "Perusahaan", "Lokasi", "Sumber", "Status", "Tanggal Lamar", "Kontak/HR", "Tindak Lanjut", "Tanggal Tindak Lanjut", "Prioritas", "Catatan", "Link"]
            legacy_required = required[:8] + required[-1:]
            if not set(legacy_required).issubset(restored.columns):
                st.error("Format CSV tidak sesuai dengan backup Job Hub.")
            else:
                for column in required:
                    if column not in restored.columns:
                        restored[column] = ""
                st.session_state.application_tracker = restored[required]
                st.success("Tracker berhasil dipulihkan. Buka ulang tab ini untuk melihat data.")
        except Exception as exc:
            st.error(f"File tidak dapat dibaca: {exc}")
    with st.expander("Tambah lamaran secara manual"):
        with st.form("manual_application"):
            manual_title = st.text_input("Nama posisi")
            manual_company = st.text_input("Perusahaan")
            manual_location = st.text_input("Lokasi")
            manual_url = st.text_input("URL lowongan")
            manual_status = st.selectbox("Status awal", STATUSES)
            submitted = st.form_submit_button("Simpan lamaran")
            if submitted:
                if not manual_title.strip() or not manual_company.strip():
                    st.error("Nama posisi dan perusahaan wajib diisi.")
                else:
                    current = st.session_state.application_tracker.copy()
                    current.loc[len(current)] = {
                        "Posisi": manual_title, "Perusahaan": manual_company,
                        "Lokasi": manual_location, "Sumber": "Manual",
                        "Status": manual_status, "Tanggal Lamar": "",
                        "Kontak/HR": "", "Tindak Lanjut": "", "Tanggal Tindak Lanjut": "",
                        "Prioritas": "Belum ditetapkan", "Catatan": "", "Link": manual_url,
                    }
                    st.session_state.application_tracker = current
                    st.success("Lamaran tersimpan di tracker.")


with tab_dashboard:
    st.subheader("Recruitment Pipeline Dashboard")
    pipeline = st.session_state.application_tracker.copy()
    if pipeline.empty:
        st.info("Tambahkan lowongan ke tracker untuk melihat pipeline.")
    else:
        counts = pipeline["Status"].value_counts()
        total = len(pipeline)
        applied = int(pipeline["Status"].isin(["Applied", "HR Screening", "Interview", "Technical Test", "Offer", "Rejected", "Withdrawn"]).sum())
        interviews = int(pipeline["Status"].isin(["Interview", "Technical Test", "Offer"]).sum())
        offers = int((pipeline["Status"] == "Offer").sum())
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total peluang", total)
        k2.metric("Lamaran terkirim", applied)
        k3.metric("Interview / tes", interviews)
        k4.metric("Offer", offers)
        funnel = pd.DataFrame({"Tahap": STATUSES, "Jumlah": [int(counts.get(s, 0)) for s in STATUSES]})
        st.bar_chart(funnel.set_index("Tahap"))
        if applied:
            st.metric("Rasio interview terhadap lamaran", f"{interviews / applied * 100:.1f}%")
        st.dataframe(pipeline, hide_index=True, use_container_width=True,
                     column_config={"Link": st.column_config.LinkColumn("Lowongan", display_text="Buka")})
    followups = build_application_followup_queue(pipeline.to_dict("records"))
    st.markdown("**Follow-up Queue**")
    if followups:
        st.dataframe(pd.DataFrame(followups), hide_index=True, use_container_width=True,
                     column_config={"Link": st.column_config.LinkColumn("Lowongan", display_text="Buka")})
    else:
        st.info("Belum ada tindak lanjut aktif. Tambahkan tanggal lamaran atau tanggal follow-up pada tracker.")
    st.caption("Dashboard menghitung data tracker aktif. Data tetap berada di session state; unduh CSV untuk backup lintas sesi.")


with tab_strategy:
    st.subheader("Rencana pencarian yang terarah")
    st.markdown("""
**Dua jalur pencarian yang realistis**

- **Jalur utama — mining/operasional dan konstruksi:** manfaatkan rekam jejak kepemimpinan produksi, operasi lapangan, dan pengalaman proyek. Ini jalur dengan bukti pengalaman paling kuat.
- **Jalur transisi — finance/investment:** targetkan posisi yang relevan dengan kemampuan yang sedang dibangun, seperti investment operations, junior research analyst, atau financial analyst. Jangan mengklaim pengalaman investasi profesional yang belum dimiliki.

**Rutinitas harian yang disarankan**
1. Cari 2–3 variasi jabatan, bukan hanya satu kata kunci.
2. Tinjau persyaratan wajib, lokasi, senioritas, dan kompensasi sebelum melamar.
3. Prioritaskan 3–5 lamaran berkualitas; sesuaikan CV untuk setiap kelompok jabatan.
4. Catat setiap lamaran, nama HR/recruiter, tanggal, dan tindak lanjut.
5. Evaluasi respons setiap akhir minggu: lamaran, screening, interview, dan penawaran.
""")
    st.markdown("**Kata kunci alternatif**")
    st.write("Mining: Production Manager · Mine Superintendent · Mining Operations Manager · Plant Manager · Site Manager")
    st.write("Construction: Construction Manager · Civil Project Manager · Project Manager · Project Control Manager")
    st.write("Finance: Junior Equity Research Analyst · Investment Operations Analyst · Financial Analyst · Investment Associate")
    st.warning("Aplikasi ini membantu pencarian dan pengelolaan lamaran. Ketersediaan lowongan bergantung pada API/situs sumber; tidak ada jaminan perekrutan atau pengiriman lamaran otomatis.")
