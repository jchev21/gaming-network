"""Offline safety coverage: legacy rule deletion targets only owner/bot-authored rule posts."""
import unittest
from types import SimpleNamespace as N

from onboarding_refresh import MARKER, _is_old, _embed, CHANNELS, _view

def message(author_id, content="", title="", footer=None):
    return N(
        author=N(id=author_id), content=content,
        embeds=[N(title=title, footer=N(text=footer))] if title or footer else [],
    )

class OnboardingRefreshTests(unittest.TestCase):
    def test_owner_or_bot_old_rules_are_targeted(self):
        self.assertTrue(_is_old(
            message(1, title="XYZ.HUB · Community Rules"), "rules", owner_id=2, bot_id=1))
        self.assertTrue(_is_old(
            message(2, content="Please read the rules: no harassment or phishing"), "rules",
            owner_id=2, bot_id=1))
    def test_other_members_and_unrelated_discussion_preserved(self):
        self.assertFalse(_is_old(
            message(3, title="XYZ.HUB · Community Rules"), "rules", owner_id=2, bot_id=1))
        self.assertFalse(_is_old(
            message(2, content="Tomorrow's game begins at 7"), "rules", owner_id=2, bot_id=1))
    def test_current_rules_never_deleted(self):
        self.assertFalse(_is_old(message(1, title="XYZ.HUB · Community Rules",
                             footer=MARKER + "rules"), "rules", owner_id=2, bot_id=1))
    def test_markers_and_channel_ids(self):
        self.assertEqual(len(set(CHANNELS.values())), 3)
        self.assertEqual(_embed("rules").footer.text, MARKER + "rules")
        self.assertEqual(_embed("verify-x").footer.text, MARKER + "verify-x")
        self.assertIn("Automatic Member access is still disabled", _embed("verify-x").description)
        self.assertIn("Coming Soon", _embed("start-here").description)
    def test_rules_button_is_persistent(self):
        v = _view("rules")
        self.assertIsNone(v.timeout)
        self.assertEqual(len(v.children), 1)

if __name__ == "__main__":
    unittest.main()
