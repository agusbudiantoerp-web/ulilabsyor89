from pathlib import Path
import re
import unittest


MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "20261203_pevc_persistence.sql"
)


class PEVCMigrationContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = MIGRATION.read_text(encoding="utf-8")

    def test_all_pevc_tables_enable_and_force_row_level_security(self):
        tables = (
            "pevc_source_documents",
            "pevc_diligence_checks",
            "pevc_model_assumptions",
            "pevc_model_runs",
            "pevc_valuation_outputs",
            "pevc_investment_memo_versions",
            "pevc_audit_events",
        )
        # The migration intentionally applies RLS in a PL/pgSQL FOREACH loop.
        # Assert every target is enumerated and both dynamic ALTER statements
        # are present, rather than requiring seven duplicated literal statements.
        for table in tables:
            with self.subTest(table=table):
                self.assertIn(f"'{table}'", self.sql)
        self.assertIn(
            "EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t)",
            self.sql,
        )
        self.assertIn(
            "EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', t)",
            self.sql,
        )
        self.assertRegex(self.sql, r"FOREACH\s+t\s+IN\s+ARRAY")

    def test_owner_policy_checks_both_reads_and_writes(self):
        self.assertIn("FOR ALL TO ai_equity_preview_runtime", self.sql)
        self.assertIn(
            "USING (owner_id = NULLIF(current_setting(''app.current_owner_id'', true), ''''))",
            self.sql,
        )
        self.assertIn(
            "WITH CHECK (owner_id = NULLIF(current_setting(''app.current_owner_id'', true), ''''))",
            self.sql,
        )

    def test_runtime_role_has_no_update_or_delete_grants(self):
        grants = re.findall(r"GRANT\s+([^;]+?)\s+ON\s+public\.", self.sql, re.I)
        self.assertTrue(grants)
        for grant in grants:
            normalized = grant.upper()
            self.assertNotIn("UPDATE", normalized)
            self.assertNotIn("DELETE", normalized)

    def test_audit_event_operation_and_record_kind_are_constrained(self):
        self.assertIn("record_kind text NOT NULL CHECK", self.sql)
        self.assertIn("'source_document','diligence_check','model_assumption'", self.sql)
        self.assertIn("'model_run','valuation_output','investment_memo'", self.sql)
        self.assertIn("operation text NOT NULL", self.sql)
        self.assertIn("operation text NOT NULL CHECK (operation IN ('CREATE'))", self.sql)
        self.assertIn("outcome text NOT NULL CHECK (outcome IN ('SUCCESS'))", self.sql)
        self.assertIn("status text NOT NULL DEFAULT 'REVIEW_REQUIRED' CHECK", self.sql)
        self.assertIn("payload_sha256 text NOT NULL CHECK", self.sql)

    def test_migration_is_transactional_and_additive(self):
        self.assertTrue(self.sql.lstrip().startswith("--"))
        self.assertIn("BEGIN;", self.sql)
        self.assertIn("COMMIT;", self.sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS", self.sql)


if __name__ == "__main__":
    unittest.main()
