import unittest

from tenant_context import (
    build_integrated_identity,
    configure_neon_storage_environment,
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


    def test_loads_complete_s3_settings_without_exposing_values(self):
        secrets = {
            "AWS_ACCESS_KEY_ID": "test-access",
            "AWS_SECRET_ACCESS_KEY": "test-secret",
            "AWS_ENDPOINT_URL_S3": "https://storage.example.com",
            "AWS_REGION": "ap-southeast-1",
        }
        target = {}
        configured = configure_neon_storage_environment(secrets, target)
        self.assertTrue(configured)
        self.assertEqual(target, secrets)

    def test_incomplete_or_insecure_s3_settings_are_not_ready(self):
        target = {}
        self.assertFalse(
            configure_neon_storage_environment(
                {"AWS_ENDPOINT_URL_S3": "http://storage.example.com"},
                target,
            )
        )
        self.assertEqual(
            target["AWS_ENDPOINT_URL_S3"],
            "http://storage.example.com",
        )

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
