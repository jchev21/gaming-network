"""Offline security/regression tests for the authorized XYZ.HUB roles launch."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import discord
from roles_applications import (
    TARGET_GUILD_ID, ApplicationStore, ApplicationRecord,
    GetYourRolesView, StaffReviewView, _find_category, private_queue_safe,
)
from roles_bootstrap import reconcile_roles_once


class RolesSmokeTests(unittest.TestCase):
    def test_views_are_persistent_and_review_button_ids_unique(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ApplicationStore(Path(tmp) / "apps.json")
            member_view = GetYourRolesView(store)
            self.assertTrue(member_view.is_persistent())
            self.assertEqual(len(member_view.children), 5)
            view_a = StaffReviewView(app_id="affiliate-123456789-1", store=store)
            view_b = StaffReviewView(app_id="affiliate-123456789-2", store=store)
            self.assertTrue(view_a.is_persistent())
            self.assertNotEqual(view_a.approve.custom_id, view_b.approve.custom_id)
            self.assertLessEqual(len(view_a.approve.custom_id), 100)

    def test_store_corruption_never_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "apps.json"
            path.write_text("{ not valid json")
            with self.assertRaises(RuntimeError):
                ApplicationStore(path)
            self.assertIn("not valid json", path.read_text())

    def test_role_categories_match_exactly(self):
        target = SimpleNamespace(name="STAFF & OPERATIONS", id=3)
        decoy = SimpleNamespace(name="Fake STAFF archive", id=4)
        guild = SimpleNamespace(categories=[decoy, target])
        self.assertEqual(_find_category(guild, ("staff & operations", "staff and operations")), target)

    def test_staff_channel_requires_explicit_everyone_deny(self):
        guild = SimpleNamespace(default_role=object())
        ch = MagicMock()
        ch.overwrites_for.return_value.view_channel = False
        self.assertTrue(private_queue_safe(guild, ch))
        ch.overwrites_for.return_value.view_channel = None
        self.assertFalse(private_queue_safe(guild, ch))

    def test_application_store_updates_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "apps.json"
            store = ApplicationStore(path)
            now = 1000.0
            rec = ApplicationRecord(
                id="prop_firm-99999-1", type="prop_firm",
                applicant_id="1", applicant_tag="Tester", status="pending",
                answers={"company_or_handle":"Firm", "offering":"Question"},
                created_at=now, updated_at=now, message_id="123456789000000000",
            )
            store.create(rec)
            restored = ApplicationStore(path)
            active = restored.list_active()
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0].message_id, "123456789000000000")


class LaunchFlagTests(unittest.IsolatedAsyncioTestCase):
    async def test_default_off_does_not_query_or_mutate_guild(self):
        bot = MagicMock()
        with patch.dict(os.environ, {"GN_ROLES_AUTODEPLOY": "false"}):
            result = await reconcile_roles_once(bot, MagicMock())
        self.assertEqual(result["status"], "disabled")
        bot.get_guild.assert_not_called()

    async def test_wrong_guild_fails_closed(self):
        bot = MagicMock()
        bot.get_guild.return_value = None
        with patch.dict(os.environ, {"GN_ROLES_AUTODEPLOY": "true"}):
            result = await reconcile_roles_once(bot, MagicMock())
        self.assertEqual(result["status"], "blocked")
        bot.get_guild.assert_called_once_with(TARGET_GUILD_ID)


if __name__ == "__main__":
    unittest.main()
