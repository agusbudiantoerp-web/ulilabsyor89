import unittest

from tenant_context import (
    build_integrated_identity,
    build_integrated_identity_from_resolved_identity,
    configure_neon_storage_environment,
    configure_neon_database_environment,
)


class IntegratedTenantContextTests(unittest.TestCase):
    def test_builds_principal_from_verified_oidc_claims(self):
        identity = build_integrated_identity(
            issuer="https://accounts.google.com/",
            subject_id="oidc-subject-123",
            role="ADMIN",
        )
        self.assertEqual(identity["issuer"], "https://accounts.google.com")
        self.assertEqual(identity["subject_id"], "oidc-subject-123")
        self.assertEqual(identity["role"], "admin")
        self.assertEqual(
            identity["principal"],
            "https://accounts.google.com|oidc-subject-123",
        )


    def test_builds_canonical_principal_from_auth_resolver_identity(self):
        # The auth resolver's subject_id is already issuer|sub. The engine
        # context must instead use provider_subject to avoid issuer duplication.
        resolved = {
            "issuer": "https://accounts.google.com/",
            "subject_id": "https://accounts.google.com|oidc-subject-123",
            "provider_subject": "oidc-subject-123",
            "role": "ADMIN",
        }
        identity = build_integrated_identity_from_resolved_identity(resolved)
        self.assertEqual(identity["principal"], "https://accounts.google.com|oidc-subject-123")
        self.assertEqual(identity["subject_id"], "oidc-subject-123")
        self.assertNotIn("|https://accounts.google.com|", identity["principal"])

    def test_rejects_resolved_identity_without_provider_subject(self):
        with self.assertRaises(ValueError):
            build_integrated_identity_from_resolved_identity({
                "issuer": "https://accounts.google.com",
                "subject_id": "https://accounts.google.com|oidc-subject-123",
                "role": "admin",
            })

    def test_loads_complete_s3_settings_without_exposing_values(self):
        secrets = {
            "AWS_ACCESS_KEY_ID": "test-access",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_ENDPOINT_URL_S3": "https://storage.example.com",
            "AWS_REGION": "ap-southeast-1",
            "TSFA_OBJECT_STORAGE_BUCKET": "tsfa-datasets",
        }
        target = {}
        configured = configure_neon_storage_environment(secrets, target)
        self.assertTrue(configured)
        self.assertEqual(target, secrets)

    def test_incomplete_or_insecure_s3_settings_are_not_ready(self):
        target = {
            "AWS_ACCESS_KEY_ID": "stale-access",
            "AWS_SECRET_ACCESS_KEY": "stale-secret",
            "AWS_ENDPOINT_URL_S3": "https://stale.example.com",
            "AWS_REGION": "old-region",
            "TSFA_OBJECT_STORAGE_BUCKET": "old-bucket",
        }
        self.assertFalse(
            configure_neon_storage_environment(
                {
                    "AWS_ACCESS_KEY_ID": "test-access",
                    "AWS_SECRET_ACCESS_KEY": "test-secret",
                    "AWS_ENDPOINT_URL_S3": "http://storage.example.com",
                    "AWS_REGION": "ap-southeast-1",
                    "TSFA_OBJECT_STORAGE_BUCKET": "tsfa-datasets",
                },
                target,
            )
        )
        self.assertEqual(target, {})

    def test_bucket_is_required_for_cloud_storage_readiness(self):
        target = {}
        configured = configure_neon_storage_environment(
            {
                "AWS_ACCESS_KEY_ID": "test-access",
                "AWS_SECRET_ACCESS_KEY": "test-secret",
                "AWS_ENDPOINT_URL_S3": "https://storage.example.com",
                "AWS_REGION": "ap-southeast-1",
            },
            target,
        )
        self.assertFalse(configured)
        self.assertNotIn("TSFA_OBJECT_STORAGE_BUCKET", target)

    def test_database_bridge_accepts_only_restricted_runtime_role(self):
        target = {}
        self.assertTrue(configure_neon_database_environment(
            {"database": {"url": "postgresql://ai_equity_preview_runtime:dummy@db.example.com/neondb"}},
            target,
        ))
        self.assertIn("ai_equity_preview_runtime", target["DATABASE_URL"])
        self.assertFalse(configure_neon_database_environment(
            {"database": {"url": "postgresql://neondb_owner:dummy@db.example.com/neondb"}},
            target,
        ))
        self.assertNotIn("DATABASE_URL", target)

    def test_rejects_non_https_issuer(self):
        with self.assertRaises(ValueError):
            build_integrated_identity(
                issuer="http://accounts.example.com",
                subject_id="subject",
                role="admin",
            )

    def test_rejects_missing_subject_or_role(self):
        with self.assertRaises(ValueError):
            build_integrated_identity(
                issuer="https://accounts.example.com",
                subject_id="",
                role="admin",
            )
        with self.assertRaises(ValueError):
            build_integrated_identity(
                issuer="https://accounts.example.com",
                subject_id="subject",
                role="",
            )


if __name__ == "__main__":
    unittest.main()
