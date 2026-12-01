from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

import streamlit as st

st.set_page_config(
    page_title="Integrated Investment Intelligence Terminal",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = Path(__file__).resolve().parent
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
        namespace = {
            "__name__": "__main__",
            "__file__": str(path),
            "__package__": None,
            "__builtins__": __builtins__,
        }
        exec(code, namespace, namespace)
    except Exception as exc:
        st.error(f"{label} gagal dijalankan.")
        st.exception(exc)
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

engine = st.sidebar.radio(
    "WORKSPACE",
    ["Overview", "IDX Terminal", "PE/VC Investment Engine", "TSFA Dual Market", "AI Equity Research V2"],
    index=0,
    key="integrated_workspace",
)
idx_page = None
if engine == "IDX Terminal":
    st.sidebar.divider()
    idx_page = st.sidebar.selectbox("MENU IDX TERMINAL", IDX_MENU, index=0, key="integrated_idx_menu")

st.sidebar.divider()
st.sidebar.caption("Independent integration layer. Original source applications are kept in their existing folders and are not edited.")
st.sidebar.caption("Market data and model outputs must be independently verified before investment decisions.")

if engine == "Overview":
    st.subheader("Investment Intelligence Workspace")
    st.write("Pilih engine pada panel kiri. Menu internal engine akan muncul setelah workspace dipilih.")
    cards = st.columns(2)
    cards[0].metric("Integrated engines", "4")
    cards[1].metric("Source applications modified", "0")
    st.markdown("### Engine map")
    st.markdown("""
    - **IDX Terminal / Acquilla Capital** — 19 menu: market dashboard, heatmap, charting, screener, macro, disclosure, ownership, sector rotation, futures, flow, fundamental, dividend, themes, groups, reports, portfolio and watchlist.
    - **PE/VC Investment Engine** — 8 tabs: Overview, Data Quality & Audit, DCF & Sensitivity, LBO Debt Schedule, VC Cap Table & Waterfall, Monte Carlo, Due Diligence and Investment Memo.
    - **TSFA Dual Market** — 5 versions: V1.1, V1.2, V1.3, V1.4 and V1.5, with portfolio, risk, benchmark, lifecycle, stress, rebalancing and reporting modules.
    - **AI Equity Research V2** — 17 role-controlled menus, including Equity Research, Daily Stock Signal, Portfolio & Risk, Advanced Technical Intelligence, Cash Flow Ledger, Valuation Intelligence, Bank Valuation, Cross-Market, Corporate Actions, Thesis, Backtesting, Performance and Security & Audit.
    """)
    st.info("Untuk PE/VC, unggah workbook finansial yang sudah diverifikasi jika workbook contoh tidak tersedia. AI Equity Research V2 memerlukan konfigurasi Secrets/OIDC/Neon yang sesuai pada deployment baru; jangan menaruh nilai rahasia di GitHub.")
    st.caption("Data contoh, proxy, dan keluaran model tidak otomatis menjadi data terverifikasi. Periksa provenance, tanggal data, asumsi, serta status validasi masing-masing engine.")
else:
    st.divider()
    st.subheader(engine)
    run_engine(engine, idx_page=idx_page)
