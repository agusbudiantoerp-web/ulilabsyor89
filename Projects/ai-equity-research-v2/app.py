import streamlit as st

from ui_theme import apply_workspace_theme

from portfolio_cashflow_page import render_portfolio_cashflow
from valuation_intelligence_page import render_valuation_intelligence
from cross_market_simulation_page import render_cross_market_simulation
from corporate_action_calendar_page import render_corporate_action_calendar
from investment_thesis_page import render_investment_thesis
from thesis_review_page import render_thesis_reviews
from institutional_fund_governance_page import render_institutional_fund_governance

from auth import audit_login_once, get_claim, logout, oidc_is_configured, oidc_provider_name, resolve_streamlit_identity
from equity_research_page import render_equity_research
from technical_intelligence import render_technical_intelligence
from equity_multi_analysis_page import render_equity_multi_analysis
from bank_valuation_page import render_bank_valuation
from financial_statement_page import render_financial_statement_analyzer
from security_controls import require_permission
from security_audit_page import render_security_audit
from macro_global_intelligence import render_macro_global_intelligence as render_macro_global_intelligence_page
from unified_dashboard_pages import (
    render_daily_signal,
    render_portfolio_risk,
    render_backtesting,
    render_performance_dashboard,
)

st.set_page_config(
    page_title="AI Equity Research Workspace",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_workspace_theme()

st.markdown("""<section class="aer-hero"><div class="aer-eyebrow">Advanced Equity Intelligence · IDX / US</div><div class="aer-title">AI Equity Research Workspace</div><div class="aer-subtitle">Institutional-style research, portfolio intelligence, valuation analytics and investment governance in one connected workspace.</div><span class="aer-chip">LIVE RESEARCH WORKSPACE &nbsp;·&nbsp; MULTI-MARKET &nbsp;·&nbsp; AUDIT-AWARE</span></section>""", unsafe_allow_html=True)
st.markdown("**Agus Budianto Ulil Absyor S.T.,M.M.,M.LSCM.,M.AIB**")
st.caption("Research decision-support platform · Data provenance and risk controls are integral to every workflow.")
st.warning("Platform riset dan pengambilan keputusan. Bukan nasihat investasi atau sistem eksekusi order.")

if not oidc_is_configured(st.secrets):
    st.error("Akses dashboard dikunci: autentikasi OIDC belum dikonfigurasi.")
    st.markdown(
        "Administrator harus mengatur Streamlit Secrets sesuai panduan "
        "[OIDC_SETUP.md](https://github.com/agusbudiantoerp-web/ulilabsyor89/blob/"
        "recovery/ai-equity-research-2026-11-28/Projects/ai-equity-research-v2/OIDC_SETUP.md)."
    )
    st.stop()

if not st.user.is_logged_in:
    st.info("Silakan masuk menggunakan akun organisasi yang telah didaftarkan.")
    if st.button("Login dengan OIDC", type="primary", key="equity_research_v2_login"):
        st.login(oidc_provider_name(st.secrets))
    st.stop()

try:
    identity = resolve_streamlit_identity(st.user, st.secrets)
except PermissionError as exc:
    st.error("Akses ditolak: " + str(exc))
    subject = str(get_claim(st.user, "sub", "") or "").strip()
    issuer = str(get_claim(st.user, "iss", "") or "").strip().rstrip("/")
    principal = f"{issuer}|{subject}" if issuer and subject else ""
    if principal:
        st.caption("Principal identifier (issuer|sub) untuk administrator:")
        st.code(principal)
        st.caption(
            "Administrator harus memasukkan principal identifier ini ke tabel [auth_roles] "
            "di Streamlit Secrets dengan role yang disetujui."
        )
    if st.button("Logout", key="equity_research_v2_access_denied_logout"):
        st.logout()
    st.stop()

# Clear prior user's widget and cached portfolio/research state when the
# authenticated OIDC principal changes within a reused Streamlit session.
previous_principal = st.session_state.get("_auth_subject_id")
if previous_principal != identity["subject_id"]:
    for state_key in list(st.session_state.keys()):
        del st.session_state[state_key]
    st.session_state["_auth_subject_id"] = identity["subject_id"]
st.session_state["_auth_role"] = identity["role"]

try:
    audit_login_once(st, identity)
except Exception:
    st.error("Akses ditolak: pencatatan audit login gagal. Hubungi administrator.")
    st.stop()

PAGES = {
    "1. Equity Research": (render_equity_research, "run_analysis"),
    "1b. Equity Micro & Multi-Analysis": (render_equity_multi_analysis, "run_analysis"),
    "2. Daily Stock Signal": (render_daily_signal, "run_analysis"),
    "3. Portfolio & Risk Management": (render_portfolio_risk, "manage_portfolio"),
    "3a. Advanced Technical Intelligence": (render_technical_intelligence, "run_analysis"),
    "3b. Cash Flow & Return Ledger": (render_portfolio_cashflow, "manage_portfolio"),
    "3c. Valuation Intelligence": (render_valuation_intelligence, "run_analysis"),
    "3ca. Bank Valuation Intelligence": (render_bank_valuation, "run_analysis"),
    "3d. Cross-Market & Monte Carlo": (render_cross_market_simulation, "manage_portfolio"),
    "3e. Corporate Actions Calendar": (render_corporate_action_calendar, "run_analysis"),
    "3f. Investment Thesis": (render_investment_thesis, "manage_thesis"),
    "3g. Thesis Review Inbox": (render_thesis_reviews, "approve_thesis"),
    "3h. UPLOAD PDF — Financial Statement Analyzer": (render_financial_statement_analyzer, "run_analysis"),
    "3j. Institutional Fund Governance": (render_institutional_fund_governance, "manage_portfolio"),
    "3i. Global Research Intelligence": (lambda: render_macro_global_intelligence_page("3i · Global Research Intelligence"), "view_dashboard"),
    "3k. Macro & Global Intelligence": (lambda: render_macro_global_intelligence_page("3k · Macro & Global Intelligence"), "view_dashboard"),
    "4. Backtesting": (render_backtesting, "run_analysis"),
    "5. Performance Dashboard": (render_performance_dashboard, "view_dashboard"),
    "6. Security & Audit (Admin)": (lambda: render_security_audit(identity, st.secrets), "view_audit"),
}

with st.sidebar:
    st.title("📊 AI Research")
    st.caption(f"Signed in: {identity['email'] or identity['subject_id']}")
    st.caption(f"Role: {identity['role']}")
    if st.button("Logout", use_container_width=True, key="equity_research_v2_sidebar_logout"):
        try:
            audit_ok = logout(st, identity)
            if not audit_ok:
                st.warning("Sesi logout telah dihentikan, tetapi event logout tidak berhasil dicatat ke audit log.")
        except Exception:
            st.error("Logout gagal diproses. Silakan hubungi administrator.")
            st.stop()
    st.divider()
    allowed_pages = []
    for label, (_, permission) in PAGES.items():
        try:
            require_permission(identity["role"], permission)
            allowed_pages.append(label)
        except PermissionError:
            continue
    if not allowed_pages:
        st.error("Role Anda belum memiliki izin untuk membuka halaman.")
        st.stop()
    selected = st.radio("Menu utama", allowed_pages, index=0, key="equity_research_v2_main_menu")
    st.divider()
    st.caption("Market data: Yahoo Finance")
    st.caption("AI lokal & Telegram: komputer pribadi")
    st.caption("Versi: AI Equity Research V2 · Advanced Intelligence")

render_function, required_permission = PAGES[selected]
require_permission(identity["role"], required_permission)
render_function()


st.markdown(
    """
    <div class="aer-footer">
      <div class="aer-footer-name">Agus Budianto Ulil Absyor S.T.,M.M.,M.LSCM.,M.AIB</div>
      <div class="aer-footer-copy">Copyright © 2026 · AI Equity Research V2</div>
    </div>
    <style>
      .aer-footer {
        margin-top: 3rem;
        padding: 1.25rem 0 .5rem;
        border-top: 1px solid rgba(91, 170, 220, .20);
        text-align: center;
      }
      .aer-footer-name {
        color: #c9e8ff;
        font-size: .88rem;
        font-weight: 700;
        letter-spacing: .025em;
      }
      .aer-footer-copy {
        color: #91a7c1;
        font-size: .75rem;
        margin-top: .35rem;
      }
    </style>
    """,
    unsafe_allow_html=True,
)
