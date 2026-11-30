"""Private Member status regression: no network, credentials or real Discord calls."""
import asyncio
import unittest
from types import SimpleNamespace

from member_status_api import (sign_status, live_member_status, pick_affiliate_role,
                               sign_role_map, check_member_eligibility)
from member_grant_api import MemberSnapshot, RoleSnapshot

class FakeCtx:
    def __init__(self):
        self.rules = RoleSnapshot("111111111111111111", "Rules Accepted", 1, {})
        self.role = RoleSnapshot("222222222222222222", "Hub Member", 2, {})
        self.member = MemberSnapshot("333333333333333333", False,
                                     [self.rules.role_id, self.role.role_id])
        self.aff = RoleSnapshot("666666666666666666", "Affiliate", 3, {})
    def affiliate_role(self): return self.aff
    def rules_role(self): return self.rules
    def member_role(self): return self.role
    async def fetch_member(self, discord_id):
        return self.member if discord_id == self.member.user_id else None

class StatusTests(unittest.TestCase):
    def setUp(self):
        self.x = "444444444444444444"
        self.ctx = FakeCtx()
        self.store = SimpleNamespace(_bindings={self.x:self.ctx.member.user_id})
        self.role = self.ctx.role.role_id

    def check(self):
        return asyncio.run(live_member_status(self.store,self.ctx,self.x,self.role))

    def test_active_verified_member(self):
        self.assertEqual(self.check(),(True,"HUB_MEMBER_ACTIVE"))

    def test_no_x_binding(self):
        self.store._bindings.clear()
        self.assertEqual(self.check()[0],False)

    def test_wrong_role_id(self):
        self.assertEqual(asyncio.run(live_member_status(
            self.store,self.ctx,self.x,"555555555555555555"))[0],False)

    def test_revoked_role(self):
        self.ctx.member.role_ids.remove(self.role)
        self.assertEqual(self.check(),(False,"DISCORD_ROLE_NOT_ACTIVE"))

    def test_pending_rules(self):
        self.ctx.member.pending = True
        self.assertEqual(self.check()[0],False)

    def test_rules_role_revoked(self):
        self.ctx.member.role_ids.remove(self.ctx.rules.role_id)
        self.assertEqual(self.check()[0],False)

    def test_privileged_role_fails(self):
        self.ctx.role.permissions_flags["administrator"] = True
        self.assertEqual(self.check(),(False,"PRIVILEGED_ROLE_DENIED"))

    def test_bad_discord_identity(self):
        self.ctx.member.user_id = "999999999999999999"
        self.assertEqual(self.check()[0],False)

    def test_domain_separated_signature(self):
        signature = sign_status("s"*32,"1760000000","n"*24,self.x,
                                "1566290427366080612",self.role)
        self.assertEqual(len(signature),64)
        self.assertNotEqual(signature,sign_status("s"*32,"1760000000",
                             "n"*24,self.x,"1566290427366080612",
                             "555555555555555555"))

class AffiliateTests(StatusTests):
    def setUp(self):
        super().setUp()
        self.aff = self.ctx.aff.role_id
        self.ctx.member.role_ids.append(self.aff)

    def check_aff(self):
        return asyncio.run(live_member_status(self.store, self.ctx, self.x, self.aff))

    def test_active_affiliate(self):
        self.assertEqual(self.check_aff(), (True, "HUB_MEMBER_ACTIVE"))

    def test_member_check_unchanged_by_affiliate(self):
        self.assertEqual(self.check(), (True, "HUB_MEMBER_ACTIVE"))

    def test_affiliate_missing_role(self):
        self.ctx.member.role_ids.remove(self.aff)
        self.assertEqual(self.check_aff(), (False, "DISCORD_ROLE_NOT_ACTIVE"))

    def test_affiliate_unlinked(self):
        self.store._bindings.clear()
        self.assertEqual(self.check_aff(), (False, "NO_CONFIRMED_BINDING"))

    def test_affiliate_unresolved_or_unknown_role_refused(self):
        self.ctx.aff = None
        self.assertEqual(self.check_aff(), (False, "ROLE_CONFIGURATION_MISMATCH"))
        self.assertEqual(asyncio.run(live_member_status(
            self.store, self.ctx, self.x, "777777777777777777"))[0], False)

    def test_affiliate_privileged_refused(self):
        self.ctx.aff.permissions_flags["manage_roles"] = True
        self.assertEqual(self.check_aff(), (False, "PRIVILEGED_ROLE_DENIED"))

    def test_pending_member_not_affiliate(self):
        self.ctx.member.pending = True
        self.assertEqual(self.check_aff()[0], False)


class ResolverTests(unittest.TestCase):
    R = lambda self, i, n: RoleSnapshot(i, n, 1, {})

    def test_exact_unique_name(self):
        roles = [self.R("1" * 18, "Hub Member"), self.R("2" * 18, "Affiliate")]
        self.assertEqual(pick_affiliate_role(roles).role_id, "2" * 18)

    def test_never_inferred_from_other_roles(self):
        for name in ("affiliate", "Affiliates", "Prop Firm", "Hub Member", "Affiliate Manager"):
            self.assertIsNone(pick_affiliate_role([self.R("2" * 18, name)]))
        self.assertIsNone(pick_affiliate_role([]))

    def test_duplicate_name_refused(self):
        self.assertIsNone(pick_affiliate_role([self.R("2" * 18, "Affiliate"), self.R("3" * 18, "Affiliate")]))

    def test_configured_id_wins_and_must_exist(self):
        roles = [self.R("2" * 18, "Affiliate"), self.R("3" * 18, "Partners")]
        self.assertEqual(pick_affiliate_role(roles, ["3" * 18]).role_id, "3" * 18)
        self.assertEqual(pick_affiliate_role(roles, ["3" * 18, "3" * 18, ""]).role_id, "3" * 18)
        self.assertIsNone(pick_affiliate_role(roles, ["9" * 18]))
        self.assertIsNone(pick_affiliate_role(roles, ["2" * 18, "3" * 18]))

    def test_role_map_signature_separated(self):
        a = sign_role_map("s" * 32, "1760000000", "n" * 24, "1566290427366080612")
        self.assertEqual(len(a), 64)
        self.assertNotEqual(a, sign_status("s" * 32, "1760000000", "n" * 24, "4", "1566290427366080612", "5"))


if __name__ == "__main__":
    unittest.main()
