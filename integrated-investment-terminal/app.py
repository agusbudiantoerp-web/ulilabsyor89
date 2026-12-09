from __future__ import annotations

import ast
import logging
import os
import sys
from pathlib import Path

import streamlit as st

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = Path(__file__).resolve().parent
EQUITY_APP_DIR = ROOT / "Projects" / "ai-equity-research-v2"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
if str(EQUITY_APP_DIR) not in sys.path:
    sys.path.insert(0, str(EQUITY_APP_DIR))

from auth import (  # noqa: E402
    audit_login_once,
    get_claim,
    logout,
    oidc_is_configured,
    oidc_provider_name,
    resolve_streamlit_identity,
)
from access_policy import engines_for_role  # noqa: E402
from tenant_context import (  # noqa: E402
    build_integrated_identity_from_resolved_identity,
    configure_neon_storage_environment,
    configure_neon_database_environment,
)
from macro_global_intelligence import render_macro_global_intelligence  # noqa: E402

st.set_page_config(
    page_title="Integrated Investment Intelligence Terminal",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

SOURCES = {
    "IDX Terminal": APP_DIR / "idx_terminal" / "app.py",
    "PE/VC Investment Engine": ROOT / "pevc-terminal" / "app.py",
    "TSFA Dual Market": ROOT / "time-series" / "TSFA_MASTER_APP.py",
    "AI Equity Research V2": ROOT / "Projects" / "ai-equity-research-v2" / "app.py",
}
SOURCE_DIRS = [
    APP_DIR / "idx_terminal",
    ROOT / "pevc-terminal",
    ROOT / "time-series",
    ROOT / "Projects" / "ai-equity-research-v2",
]

IDX_MENU = [
    "Hari Ini", "Heatmap", "Grafik", "Screener", "Makro",
    "Keterbukaan Informasi", "Kepemilikan", "Rotasi IDX",
    "Futures", "Aliran", "HSC", "Kuantamental", "Investasi Dividen",
    "Tema", "Grup usaha", "Daftar", "Laporan", "Portofolio", "Watchlist",
]

st.markdown("""
<style>
.block-container{padding-top:1.2rem;max-width:1600px}
[data-testid="stSidebar"]{min-width:260px}
.hero{padding:1.2rem 1.4rem;border:1px solid rgba(130,150,180,.25);border-radius:14px;
background:linear-gradient(120deg,rgba(30,55,85,.35),rgba(15,20,30,.18));margin-bottom:1rem}
.eyebrow{font-size:.75rem;letter-spacing:.16em;color:#7da7d9;font-weight:700}
</style>
""", unsafe_allow_html=True)

# Protect every engine behind the same verified OIDC identity boundary.
if not oidc_is_configured(st.secrets):
    st.error("Akses workspace dikunci: konfigurasi OIDC belum lengkap.")
    st.info("Administrator harus mengatur [auth] dan [auth_roles] pada Streamlit Secrets. Jangan menyimpan credential di GitHub.")
    st.stop()

if not st.user.is_logged_in:
    st.info("Silakan login menggunakan akun organisasi yang sudah diberi role.")
    if st.button("Login dengan OIDC", type="primary", key="integrated_terminal_login"):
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
    if st.button("Logout", key="integrated_terminal_access_denied_logout"):
        st.logout()
    st.stop()

previous_identity = (
    st.session_state.get("_integrated_auth_subject"),
    st.session_state.get("_integrated_auth_role"),
)
current_identity = (identity["subject_id"], identity["role"])
if previous_identity != current_identity:
    for state_key in list(st.session_state.keys()):
        del st.session_state[state_key]
    st.session_state["_integrated_auth_subject"] = identity["subject_id"]
    st.session_state["_integrated_auth_role"] = identity["role"]

# Legacy engines read this trusted role key for their own permission checks.
# Never derive it from user input; use only the OIDC-verified identity.
st.session_state["_auth_role"] = identity["role"]

# Load S3 credentials only from server-side Streamlit Secrets. boto3
# consumes the standard AWS_* environment variables; no values are logged.
neon_storage_configured = configure_neon_storage_environment(st.secrets)
neon_database_configured = configure_neon_database_environment(st.secrets)

try:
    audit_login_once(st, identity)
except Exception:
    st.error("Akses ditolak: audit login gagal dicatat.")
    st.stop()

def _remove_page_config(tree):
    class PageConfigRemover(ast.NodeTransformer):
        def visit_Module(self, node):
            kept = []
            for statement in node.body:
                call = statement.value if isinstance(statement, ast.Expr) else None
                target = (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "set_page_config"
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "st"
                )
                if not target:
                    kept.append(statement)
            node.body = kept
            return node
    tree = PageConfigRemover().visit(tree)
    return ast.fix_missing_locations(tree)

def _clear_project_modules():
    roots = [str(p.resolve()) for p in SOURCE_DIRS]
    for name, module in list(sys.modules.items()):
        module_file = getattr(module, "__file__", None)
        if not module_file:
            continue
        try:
            resolved = str(Path(module_file).resolve())
        except Exception:
            continue
        if any(resolved.startswith(root + os.sep) or resolved == root for root in roots):
            sys.modules.pop(name, None)

def run_engine(label: str, idx_page: str | None = None):
    path = SOURCES[label]
    if not path.is_file():
        st.error(f"Source engine tidak ditemukan: {path}")
        return

    _clear_project_modules()
    source_dir = path.parent
    sys.path.insert(0, str(source_dir))
    previous_cwd = Path.cwd()
    previous_acq_page = os.environ.get("ACQ_PAGE")
    try:
        os.chdir(source_dir)
        if label == "IDX Terminal":
            os.environ["ACQ_PAGE"] = idx_page or "Hari Ini"
        else:
            os.environ.pop("ACQ_PAGE", None)
        source = path.read_text(encoding="utf-8-sig")
        tree = _remove_page_config(ast.parse(source, filename=str(path)))
        code = compile(tree, str(path), "exec")
        # Pass a server-verified identity context to the isolated engine.
        # Downstream tenant-aware repositories must use issuer|sub, never
        # an owner identifier supplied by a widget, URL, or uploaded file.
        verified_engine_identity = build_integrated_identity_from_resolved_identity(identity)
        namespace = {
            "__name__": "__main__",
            "__file__": str(path),
            "__package__": None,
            "__builtins__": __builtins__,
            "INTEGRATED_IDENTITY": verified_engine_identity,
        }
        exec(code, namespace, namespace)
    except Exception as exc:
        logger.error("Engine %s failed (%s).", label, type(exc).__name__)
        st.error(f"{label} gagal dijalankan. Detail teknis tidak ditampilkan demi keamanan.")
    finally:
        os.chdir(previous_cwd)
        if previous_acq_page is None:
            os.environ.pop("ACQ_PAGE", None)
        else:
            os.environ["ACQ_PAGE"] = previous_acq_page
        try:
            sys.path.remove(str(source_dir))
        except ValueError:
            pass

st.markdown("""
<div class="hero">
  <div class="eyebrow">MULTI-ENGINE INVESTMENT WORKSPACE · IDX / US · PE / VC · TIME SERIES</div>
  <h1 style="margin:.35rem 0">Integrated Investment Intelligence Terminal</h1>
  <p style="margin:0">Satu workspace untuk market intelligence, equity research, portfolio analytics,
  time-series analysis, private equity, venture capital, valuation dan investment governance.</p>
</div>
""", unsafe_allow_html=True)

available_engines = engines_for_role(identity["role"])
engine = st.sidebar.radio(
    "WORKSPACE",
    available_engines,
    index=0,
    key="integrated_workspace",
)
idx_page = None
if engine == "IDX Terminal":
    st.sidebar.divider()
    idx_page = st.sidebar.selectbox("MENU IDX TERMINAL", IDX_MENU, index=0, key="integrated_idx_menu")

st.sidebar.divider()
st.sidebar.caption(f"Signed in: {identity['email'] or identity['subject_id']}")
st.sidebar.caption(f"Role: {identity['role']}")
st.sidebar.caption(
    "TSFA Neon object storage: configured"
    if neon_storage_configured
    else "TSFA Neon object storage: not configured"
)
st.sidebar.caption(
    "Neon database: configured"
    if neon_database_configured
    else "Neon database: not configured"
)
if identity["role"] != "admin":
    st.sidebar.caption("IDX / PE/VC / TSFA dibatasi untuk admin sampai RBAC per-engine tersedia.")
if st.sidebar.button("Logout", use_container_width=True):
    logout(st, identity)
st.sidebar.caption("Independent integration layer. Original source applications are kept in their existing folders and are not edited.")
st.sidebar.caption("Market data and model outputs must be independently verified before investment decisions.")

if engine == "Overview":
    st.subheader("Investment Intelligence Workspace")
    st.write("Pilih engine pada panel kiri. Menu internal engine akan muncul setelah workspace dipilih.")
    cards = st.columns(2)
    cards[0].metric("Integrated engines", "4")
    cards[1].metric("Macro intelligence modules", "8")
    st.markdown("### Engine map")
    st.markdown("""
    - **IDX Terminal / Acquilla Capital** — 19 menu: market dashboard, heatmap, charting, screener, macro, disclosure, ownership, sector rotation, futures, flow, fundamental, dividend, themes, groups, reports, portfolio and watchlist.
    - **PE/VC Investment Engine** — 8 tabs: Overview, Data Quality & Audit, DCF & Sensitivity, LBO Debt Schedule, VC Cap Table & Waterfall, Monte Carlo, Due Diligence and Investment Memo.
    - **TSFA Dual Market** — 5 versions: V1.1, V1.2, V1.3, V1.4 and V1.5, with portfolio, risk, benchmark, lifecycle, stress, rebalancing and reporting modules.
    - **AI Equity Research V2** — research, portfolio, valuation, governance and analytics, including the new **3k · Macro & Global Intelligence** menu with 8 ordered modules: Macro Dashboard, Commodities, Global Indices, FX Monitor, News & Impact, Economic Calendar, AI Reports & Alerts and Quant Sensitivity.
    """)
    st.info("Untuk PE/VC, unggah workbook finansial yang sudah diverifikasi jika workbook contoh tidak tersedia. AI Equity Research V2 memerlukan konfigurasi Secrets/OIDC/Neon yang sesuai pada deployment baru; jangan menaruh nilai rahasia di GitHub.")
    st.caption("Data contoh, proxy, dan keluaran model tidak otomatis menjadi data terverifikasi. Periksa provenance, tanggal data, asumsi, serta status validasi masing-masing engine.")
elif engine == "Macro & Global Intelligence":
    st.divider()
    try:
        render_macro_global_intelligence()
    except Exception as exc:
        st.error("Macro & Global Intelligence gagal dijalankan.")
        st.exception(exc)
else:
    st.divider()
    st.subheader(engine)
    run_engine(engine, idx_page=idx_page)
