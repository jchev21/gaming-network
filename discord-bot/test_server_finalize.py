import unittest
from types import SimpleNamespace
from server_finalize import planned_moves


def channel(name, id, category):
    return SimpleNamespace(name=name, id=id, category=category)


class FinalizeTests(unittest.TestCase):
    def test_archive_only_out_of_scope(self):
        academy = SimpleNamespace(name="ACADEMY & TRADING", channels=[])
        academy.channels = [channel("education", 1, academy),
                            channel("trading-alerts", 2, academy),
                            channel("watchlist", 3, academy)]
        moves, held = planned_moves(SimpleNamespace(categories=[academy]))
        self.assertEqual([c.id for c in moves], [2])
        self.assertEqual(held, [])

    def test_preserve_integrations_and_staff(self):
        affiliate = SimpleNamespace(name="AFFILIATE", channels=[])
        affiliate.channels = [channel("affiliate-news", 1, affiliate),
                              channel("promo-codes", 2, affiliate),
                              channel("bot-commands", 3, affiliate)]
        moves, held = planned_moves(SimpleNamespace(categories=[affiliate]))
        self.assertEqual(moves, [])
        self.assertEqual(len(held), 2)


if __name__ == "__main__":
    unittest.main()
