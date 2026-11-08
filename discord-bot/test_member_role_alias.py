"""Offline regression for fail-closed Member/Hub Member lookup.

Run: cd discord-bot && python -m unittest test_member_role_alias.py
No live Discord calls, tokens, guild edits, or grants.
"""
import unittest
from types import SimpleNamespace

from member_grant_wire import build_discord_resolver

GUILD_ID = 1566290427366080612

class DummyPermissions:
    administrator = False
    manage_guild = False
    manage_roles = False
    manage_channels = False
    manage_webhooks = False
    manage_messages = False
    ban_members = False
    kick_members = False
    moderate_members = False

def role(name, rid, permissions=None):
    return SimpleNamespace(
        name=name, id=rid, position=2, permissions=permissions or DummyPermissions()
    )

def resolver(*roles):
    guild = SimpleNamespace(roles=list(roles))
    bot = SimpleNamespace(get_guild=lambda gid: guild if gid == GUILD_ID else None)
    return build_discord_resolver(bot)

class RoleAliasTests(unittest.TestCase):
    def test_original_member_role(self):
        r = resolver(role("Member", 111)).member_role()
        self.assertEqual((r.name, r.role_id), ("Member", "111"))

    def test_new_hub_member_role(self):
        r = resolver(role("Hub Member", 222)).member_role()
        self.assertEqual((r.name, r.role_id), ("Hub Member", "222"))

    def test_both_role_names_fail_closed(self):
        self.assertIsNone(resolver(role("Member", 111), role("Hub Member", 222)).member_role())

    def test_duplicate_hub_roles_fail_closed(self):
        self.assertIsNone(resolver(role("Hub Member", 111), role("Hub Member", 222)).member_role())

    def test_missing_role_fail_closed(self):
        self.assertIsNone(resolver(role("Rules Accepted", 333)).member_role())

    def test_privilege_is_exposed_for_existing_danger_check(self):
        p = DummyPermissions()
        p.administrator = True
        r = resolver(role("Hub Member", 222, p)).member_role()
        self.assertTrue(r.permissions_flags["administrator"])

if __name__ == "__main__":
    unittest.main()
