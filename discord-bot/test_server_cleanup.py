import unittest
from types import SimpleNamespace
from server_cleanup import cleanup_plan


def cat(name, id):
    return SimpleNamespace(name=name, id=id, channels=[])


def channel(name, id, category=None):
    return SimpleNamespace(name=name, id=id, category=category,
                           category_id=category.id if category else None)


class CleanupTests(unittest.TestCase):
    def test_moves_only_unique_safe_channels(self):
        hub, community = cat("HUB COMMAND CENTER", 1), cat("COMMUNITY", 2)
        old = cat("Text Channels", 3)
        channels = [channel("dashboard-videos", 10, old),
                    channel("channels", 11, old),
                    channel("promo-codes", 12, old),
                    channel("promo-codes", 13, old)]
        old.channels = channels
        guild = SimpleNamespace(categories=[hub, community, old], text_channels=channels)
        moves, notices = cleanup_plan(guild)
        self.assertEqual([c.id for c, _ in moves], [10, 11])
        self.assertTrue(any("ID 12" in n and "ID 13" in n for n in notices))

    def test_protected_channels_not_moved(self):
        hub = cat("HUB COMMAND CENTER", 1)
        guild = SimpleNamespace(categories=[hub],
            text_channels=[channel("rules", 1), channel("verify-x", 2),
                           channel("moderator-only", 3)])
        moves, _ = cleanup_plan(guild)
        self.assertEqual(moves, [])


if __name__ == "__main__":
    unittest.main()
