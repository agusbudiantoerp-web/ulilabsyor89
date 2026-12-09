from pathlib import Path
import unittest


class TSFAMigrationContractTests(unittest.TestCase):
    def test_dataset_events_require_an_existing_manifest_version(self):
        migration = (
            Path(__file__).resolve().parents[1]
            / "migrations"
            / "20261202_tsfa_object_manifests.sql"
        ).read_text(encoding="utf-8")
        events_ddl = migration.split(
            "CREATE TABLE IF NOT EXISTS public.tsfa_dataset_events", 1
        )[1].split(");", 1)[0]
        self.assertIn(
            "FOREIGN KEY (owner_id, market, ticker, version_id)", events_ddl
        )
        self.assertIn(
            "REFERENCES public.tsfa_dataset_manifests(owner_id, market, ticker, version_id)",
            events_ddl,
        )


if __name__ == "__main__":
    unittest.main()
