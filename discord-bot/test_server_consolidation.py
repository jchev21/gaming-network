import unittest
from types import SimpleNamespace
from server_consolidation import consolidation_plan, TRADING, AFFILIATE


def cat(name, id, channels=()):
    return SimpleNamespace(name=name, id=id, channels=list(channels))


def channel(name, id, category=None):
    return SimpleNamespace(name=name, id=id, category=category,
                           category_id=category.id if category else None)


class ConsolidationTests(unittest.TestCase):
    def test_moves_nine_unique_and_retains_duplicates(self):
        old_trade = cat("TRADING", 1)
        old_aff = cat("AFFILIATES & MANAGERS", 2)
        target = cat("ACADEMY & TRADING", 3)
        channels = ([channel(name, i + 10, old_trade) for i, name in enumerate(TRADING)]
                    + [channel(name, i + 20, old_aff) for i, name in enumerate(AFFILIATE)]
                    + [channel("dashboard", 40), channel("dashboard", 41)])
        guild = SimpleNamespace(categories=[old_trade, old_aff, target],
                                text_channels=channels)
        moves, notices = consolidation_plan(guild)
        self.assertEqual(len(moves), 9)
        self.assertTrue(any("40" in x and "41" in x for x in notices))
        self.assertFalse(any(ch.name == "dashboard" for ch, _ in moves))

    def test_idempotent_when_already_moved(self):
        target = cat("ACADEMY & TRADING", 3)
        affiliate = cat("AFFILIATES & PARTNERS", 4)
        channels = ([channel(n, i, target) for i, n in enumerate(TRADING)]
                    + [channel(n, i + 10, affiliate) for i, n in enumerate(AFFILIATE)])
        moves, _ = consolidation_plan(SimpleNamespace(
            categories=[target, affiliate], text_channels=channels))
        self.assertEqual(moves, [])


if __name__ == "__main__":
    unittest.main()
