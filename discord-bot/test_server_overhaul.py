"""Pure planning tests; no Discord network calls."""
import unittest
from types import SimpleNamespace
from server_overhaul import plan, render_preview


def category(name, ident):
    return SimpleNamespace(name=name, id=ident)


def channel(name, category_id, ident):
    return SimpleNamespace(name=name, category_id=category_id, id=ident)


class OverhaulPlanningTests(unittest.TestCase):
    def test_ambiguous_duplicates_not_moved(self):
        guild = SimpleNamespace(
            name="Hub.XYZ waitlist",
            categories=[category("START HERE", 1), category("COMMUNITY", 2)],
            text_channels=[
                channel("rules", 1, 10),
                channel("suggestions", None, 11),
                channel("dashboard", None, 12),
                channel("dashboard", None, 13),
            ],
        )
        moves, warnings = plan(guild)
        self.assertEqual([(name, ch.name) for name, ch in moves],
                         [("COMMUNITY", "suggestions")])
        self.assertTrue(any("Duplicate #dashboard" in w for w in warnings))
        self.assertIn("XYZ.HUB", render_preview(guild))

    def test_no_unlisted_channels_moved(self):
        guild = SimpleNamespace(name="XYZ.HUB", categories=[], text_channels=[
            channel("private-data", None, 5), channel("rules", None, 6)])
        moves, _ = plan(guild)
        self.assertEqual([(name, ch.name) for name, ch in moves],
                         [("START HERE", "rules")])


if __name__ == "__main__":
    unittest.main()
