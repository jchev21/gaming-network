"""Private Member status regression: no network, credentials or real Discord calls."""
import asyncio
import unittest
from types import SimpleNamespace

from member_status_api import sign_status, live_member_status
from member_grant_api import MemberSnapshot, RoleSnapshot

class FakeCtx:
    def __init__(self):
        self.rules = RoleSnapshot("111111111111111111", "Rules Accepted", 1, {})
        self.role = RoleSnapshot("222222222222222222", "Hub Member", 2, {})
        self.member = MemberSnapshot("333333333333333333", False,
                                     [self.rules.role_id, self.role.role_id])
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

if __name__ == "__main__":
    unittest.main()
