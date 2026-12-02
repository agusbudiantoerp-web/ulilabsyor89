import unittest

from access_policy import ALL_ENGINES, engines_for_role


class IntegratedAccessPolicyTests(unittest.TestCase):
    def test_admin_can_access_all_integrated_engines(self):
        self.assertEqual(engines_for_role("admin"), ALL_ENGINES)

    def test_non_admin_roles_are_limited_to_ai_equity_workspace(self):
        for role in ("viewer", "analyst", "portfolio_manager"):
            with self.subTest(role=role):
                self.assertEqual(
                    engines_for_role(role),
                    ("Overview", "AI Equity Research V2"),
                )

    def test_unknown_or_missing_role_fails_closed(self):
        self.assertEqual(engines_for_role(None), ("Overview",))
        self.assertEqual(engines_for_role("unknown"), ("Overview",))


if __name__ == "__main__":
    unittest.main()
