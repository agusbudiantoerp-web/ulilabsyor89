import unittest

from tenant_context import build_integrated_identity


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
