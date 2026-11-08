"""Offline tests for XYZ.HUB launch publisher; no token or live Discord required."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

from launch_publisher import BUNDLE_MAP, GUILD_ID, SLOTS, check_owner, compose_embed, destination, media_ready

def ch(category, name, id=123):
    return N(category=N(name=category), name=name, id=id)

class LaunchPublisherTests(unittest.TestCase):
    def test_exact_category_binding_ignores_duplicate_names_elsewhere(self):
        guild = N(text_channels=[ch("TRADING", "coming-soon", 11),
                                 ch("HUB COMMAND CENTER", "coming-soon", 12),
                                 ch("GAMES & COMPETITIONS", "coming-soon", 13)])
        self.assertEqual(destination(guild, "hub").id, 12)
        self.assertEqual(destination(guild, "trading").id, 11)

    def test_missing_or_duplicate_binding_blocks(self):
        guild = N(text_channels=[])
        with self.assertRaises(ValueError):
            destination(guild, "start")
        guild.text_channels = [ch("START HERE", "whats-to-come", 1),
                               ch("START HERE", "whats-to-come", 2)]
        with self.assertRaises(ValueError):
            destination(guild, "start")

    def test_only_correct_guild_owner(self):
        i = N(guild=N(id=GUILD_ID, owner_id=123), user=N(id=123))
        self.assertTrue(check_owner(i))
        i.user.id = 124
        self.assertFalse(check_owner(i))
        i.user.id = 123
        i.guild.id = 1
        self.assertFalse(check_owner(i))

    def test_media_requires_full_and_short(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            self.assertFalse(media_ready(p, "hub"))
            (p / "hub_full.mp4").write_bytes(b"fake")
            self.assertFalse(media_ready(p, "hub"))
            (p / "hub_short.mp4").write_bytes(b"fake")
            self.assertTrue(media_ready(p, "hub"))

    def test_concept_label_and_unique_marker(self):
        e = compose_embed("games", {"title": "Games",
                     "description": "Concept preview with fictional players"})
        self.assertIn("XYZHUB-LAUNCH:games", e.footer.text)
        self.assertIn("simulated data", e.footer.text)
        self.assertEqual(len(SLOTS), 8)
        self.assertEqual(len(BUNDLE_MAP), 20)
        self.assertEqual(BUNDLE_MAP['videos/promos/02_join_as_player.mp4'], ('start', 'invite'))

if __name__ == "__main__":
    unittest.main()
