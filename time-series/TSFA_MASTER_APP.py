
"""
TSFA MASTER APP
Unified navigation for TSFA V1.1 - V1.5.
Original version files are loaded in memory and are never modified.
"""

from __future__ import annotations

import ast
import logging
import os
import sys
from pathlib import Path

import streamlit as st

logger = logging.getLogger(__name__)


BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


VERSION_SOURCES = {
    "TSFA V1.1": "TSFA_Dual_Market_V1_1.py",
    "TSFA V1.2": "TSFA_Dual_Market_V1_2.py",
    "TSFA V1.3": "TSFA_Dual_Market_V1_3.py",
    "TSFA V1.4": "TSFA_Dual_Market_V1_4.py",
    "TSFA V1.5": "V1_5_TEMP_BACKUP/TSFA_Dual_Market_V1_5.py",
}


def check_sources():
    results = {}

    for version, relative_path in VERSION_SOURCES.items():
        path = BASE_DIR / relative_path
        results[version] = path

    missing = [
        f"{version}: {path}"
        for version, path in results.items()
        if not path.is_file()
    ]

    if missing:
        st.error("Ada source versi TSFA yang tidak ditemukan:")
        for item in missing:
            st.write(item)
        st.stop()

    return results


def remove_page_config(tree):
    """Remove standalone top-level st.set_page_config calls in memory."""
    class PageConfigRemover(ast.NodeTransformer):
        def visit_Module(self, node):
            kept = []

            for statement in node.body:
                target = (
                    isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Call)
                    and isinstance(statement.value.func, ast.Attribute)
                    and statement.value.func.attr == "set_page_config"
                    and isinstance(statement.value.func.value, ast.Name)
                    and statement.value.func.value.id == "st"
                )

                if not target:
                    kept.append(statement)

            node.body = kept
            return node

    tree = PageConfigRemover().visit(tree)
    ast.fix_missing_locations(tree)
    return tree


def run_version(version, source_path):
    try:
        source = source_path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source, filename=str(source_path))
        tree = remove_page_config(tree)

        compiled = compile(tree, str(source_path), "exec")

        # V1.5 lives in a subfolder, but its engine modules live in BASE_DIR.
        # Give it a virtual root-level __file__ so its BASE_DIR resolves correctly.
        virtual_file = BASE_DIR / source_path.name

        # Preserve the verified identity injected by the integrated launcher.
        # Standalone TSFA deployments remain supported without this context.
        inherited_identity = globals().get("INTEGRATED_IDENTITY")
        namespace = {
            "__name__": "__main__",
            "__file__": str(virtual_file),
            "__package__": None,
            "__builtins__": __builtins__,
            "INTEGRATED_IDENTITY": inherited_identity,
        }

        exec(compiled, namespace, namespace)

    except Exception as exc:
        logger.error("TSFA version %s failed (%s).", version, type(exc).__name__)
        st.error(f"{version} gagal dijalankan. Detail teknis tidak ditampilkan demi keamanan.")



def render_integrated_cloud_vault():
    """Preview-only tenant-scoped cloud dataset vault; legacy local engine remains intact."""
    identity = globals().get("INTEGRATED_IDENTITY")
    if not isinstance(identity, dict) or not identity.get("principal"):
        return
    if not os.environ.get("TSFA_OBJECT_STORAGE_BUCKET") or not os.environ.get("DATABASE_URL"):
        st.info(
            "TSFA Cloud Dataset Vault belum aktif. Administrator perlu mengatur "
            "Neon S3 bucket credentials dan restricted Neon DATABASE_URL pada "
            "Streamlit Secrets. Kredensial tidak boleh dimasukkan melalui UI."
        )
        return

    from tsfa_cloud_service import TSFACloudDatasetService

    with st.expander("TSFA Cloud Dataset Vault · Tenant-isolated Preview", expanded=False):
        st.caption(
            "Dataset CSV disimpan sebagai object immutable di Neon Object Storage; "
            "manifest, versi aktif, dan rollback pointer disimpan di Neon Postgres dengan RLS. "
            "Upload baru berstatus REVIEW_REQUIRED sampai provenance ditinjau."
        )
        market = st.selectbox("Cloud dataset market", ["indonesia", "us"], key="tsfa_cloud_market")
        ticker = st.text_input("Cloud dataset ticker", value="BBCA", key="tsfa_cloud_ticker").strip().upper()
        uploaded = st.file_uploader("Upload dataset CSV", type=["csv"], key="tsfa_cloud_upload")
        service = TSFACloudDatasetService(identity["principal"])

        if st.button("Audit konsistensi objek dan manifest", key="tsfa_cloud_reconcile", disabled=not ticker):
            try:
                report = service.reconcile(market, ticker)
                if report["status"] == "RECONCILED":
                    st.success("Rekonsiliasi selesai: manifest dan objek konsisten.")
                else:
                    st.warning("Rekonsiliasi menemukan perbedaan. Tinjau laporan sebelum tindakan pemulihan.")
                st.json(report)
            except Exception as exc:
                st.error("Audit konsistensi TSFA gagal dijalankan.")
                logger.error("TSFA reconciliation failed (%s).", type(exc).__name__)

        if st.button("Simpan versi ke Neon", key="tsfa_cloud_save", disabled=not uploaded or not ticker):
            try:
                result = service.save_csv(
                    market=market, ticker=ticker, content=uploaded.getvalue(),
                    filename=uploaded.name,
                )
                st.success(f"Dataset tersimpan sebagai {result['version_id']}. Status: {result['validation_status']}.")
                if result.get("validation_warnings"):
                    st.warning("Peringatan validasi: " + "; ".join(result["validation_warnings"]))
            except Exception as exc:
                st.error("Penyimpanan dataset TSFA ke Neon gagal.")
                logger.error("TSFA cloud operation failed (%s).", type(exc).__name__)

        try:
            versions = service.list_versions(market, ticker) if ticker else []
            if versions:
                labels = [
                    f"{row['version_id']} · {row['created_at']} "
                    f"{'· ACTIVE' if row.get('is_active') else ''}"
                    for row in versions
                ]
                selected_index = st.selectbox(
                    "Versi untuk rollback", range(len(versions)),
                    format_func=lambda index: labels[index],
                    key="tsfa_cloud_rollback_version",
                )
                if st.button("Aktifkan versi terpilih", key="tsfa_cloud_rollback"):
                    row, content = service.rollback(market, ticker, versions[selected_index]["version_id"])
                    st.session_state["tsfa_cloud_download"] = content
                    st.success(f"Pointer aktif dipulihkan ke {row['version_id']}.")
                active = service.load_active(market, ticker)
                if active:
                    row, content = active
                    st.download_button(
                        "Unduh dataset versi aktif",
                        data=content,
                        file_name=f"{market}_{ticker}_{row['version_id']}.csv",
                        mime="text/csv",
                        key="tsfa_cloud_download_active",
                    )
            else:
                st.caption("Belum ada versi cloud untuk ticker ini pada tenant ini.")
        except Exception as exc:
            st.error("Pembacaan manifest TSFA cloud gagal.")
            logger.error("Application operation failed (%s).", type(exc).__name__)


st.set_page_config(
    page_title="TSFA Dual Market",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("TSFA Dual Market")
st.caption("Unified application — V1.1 sampai V1.5")

sources = check_sources()

with st.sidebar:
    st.header("TSFA Version")
    selected_version = st.radio(
        "Pilih versi aplikasi",
        list(VERSION_SOURCES.keys()),
        index=4,
    )

    st.divider()
    st.caption("Source versi asli tidak dimodifikasi.")
    st.caption("V1.4 dan V1.5 tetap berjalan secara lokal.")

render_integrated_cloud_vault()

st.subheader(selected_version)

selected_path = sources[selected_version]
run_version(selected_version, selected_path)
