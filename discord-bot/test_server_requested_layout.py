import unittest
from types import SimpleNamespace
from server_requested_layout import plan, AFF_NAMES, MAN_NAMES


class LayoutTests(unittest.TestCase):
    def test_separate_workspaces(self):
        self.assertIn("affiliate-controls", AFF_NAMES)
        self.assertIn("manager-controls", MAN_NAMES)
        self.assertNotIn("manager-controls", AFF_NAMES)

    def test_plan_mentions_security_and_roles(self):
        guild = SimpleNamespace(categories=[], roles=[], text_channels=[])
        result = plan(guild)
        for phrase in ("CREATE CATEGORY AFFILIATE", "CREATE CATEGORY MANAGER",
                       "CREATE ROLE Affiliate", "CREATE ROLE Manager",
                       "LOCK staff", "PRESERVE all duplicate"):
            self.assertIn(phrase, result)


if __name__ == "__main__":
    unittest.main()
