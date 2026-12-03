import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class ExceptionUiSafetyTests(unittest.TestCase):
    def test_integrated_launcher_does_not_render_raw_engine_exceptions(self):
        source = (REPOSITORY_ROOT / "integrated-investment-terminal" / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("st.exception(", source)
        self.assertIn("type(exc).__name__", source)

    def test_equity_research_access_denial_does_not_render_exception_text(self):
        source = (REPOSITORY_ROOT / "Projects" / "ai-equity-research-v2" / "app.py").read_text(encoding="utf-8")
        self.assertNotIn('st.error("Akses ditolak: " + str(exc))', source)
        self.assertIn("akun ini belum memiliki role yang diizinkan", source)

    def test_idx_pages_do_not_render_raw_exceptions(self):
        source = (REPOSITORY_ROOT / "integrated-investment-terminal" / "idx_terminal" / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("st.exception(", source)
        self.assertNotIn("Halaman gagal dimuat: {e}", source)
        self.assertIn("IDX page failed", source)
        self.assertIn("type(exc).__name__", source)

    def test_pevc_persistence_does_not_render_raw_exceptions(self):
        source = (REPOSITORY_ROOT / "pevc-terminal" / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("st.exception(", source)
        self.assertIn("type(exc).__name__", source)
        self.assertNotIn("st.error(f'Gagal membaca workbook: {e}')", source)
        self.assertNotIn("st.error(f'Cap table error: {e}')", source)
        self.assertNotIn("st.error(dcf_error)", source)
        self.assertNotIn("st.error(debt_error)", source)
        self.assertIn("PE/VC DCF calculation failed", source)
        self.assertIn("PE/VC debt schedule calculation failed", source)

    def test_tsfa_does_not_render_raw_tracebacks(self):
        source = (REPOSITORY_ROOT / "time-series" / "TSFA_MASTER_APP.py").read_text(encoding="utf-8")
        self.assertNotIn("st.exception(", source)
        self.assertNotIn("traceback.format_exc", source)
        self.assertNotIn("import traceback", source)
        self.assertIn("type(exc).__name__", source)


if __name__ == "__main__":
    unittest.main()
