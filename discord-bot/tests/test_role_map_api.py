"""Signed role-map endpoint + affiliate status over HTTP handlers; no Discord, no secrets."""
import asyncio, os, time, unittest
from types import SimpleNamespace
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from member_grant_api import RoleSnapshot, MemberSnapshot, TARGET_GUILD_ID
from member_status_api import register_member_status_routes, sign_role_map, sign_status

SECRET = "s" * 40
G = str(TARGET_GUILD_ID)
ENV = {"GN_MEMBER_GRANT_HMAC_SECRET": SECRET, "GN_MEMBER_GRANT_ENABLED": "true"}


class Ctx:
    def __init__(self):
        self.rules = RoleSnapshot("1" * 18, "Rules Accepted", 1, {})
        self.member = RoleSnapshot("2" * 18, "Hub Member", 2, {})
        self.aff = RoleSnapshot("3" * 18, "Affiliate", 3, {})
        self.user = MemberSnapshot("4" * 18, False, ["1" * 18, "2" * 18])
    def rules_role(self): return self.rules
    def member_role(self): return self.member
    def affiliate_role(self): return self.aff
    async def fetch_member(self, d): return self.user if d == self.user.user_id else None


class Store:
    def __init__(self): self._bindings = {"55": "4" * 18}; self.seen = set()
    def see_nonce(self, n):
        if n in self.seen: return False
        self.seen.add(n); return True


async def run(test, ctx):
    app = web.Application()
    register_member_status_routes(app, store=Store(), guild_resolver=lambda: ctx, rate_limit_per_minute=1000)
    async with TestClient(TestServer(app)) as c:
        await test(c)


def hdr(sig, nonce):
    return {"X-GN-Timestamp": str(int(time.time())), "X-GN-Nonce": nonce, "X-GN-Signature": sig}


class RoleMapTests(unittest.TestCase):
    def post(self, ctx, body, sig_fn, nonce="n" * 24, path="/internal/role-map"):
        out = {}
        async def t(c):
            ts = str(int(time.time()))
            h = {"X-GN-Timestamp": ts, "X-GN-Nonce": nonce, "X-GN-Signature": sig_fn(ts, nonce)}
            r = await c.post(path, json=body, headers=h)
            out["s"], out["j"] = r.status, await r.json()
        with patch.dict(os.environ, ENV):
            asyncio.run(run(t, ctx))
        return out

    def good(self, ctx, **kw):
        return self.post(ctx, {"guild_id": G}, lambda ts, n: sign_role_map(SECRET, ts, n, G), **kw)

    def test_map_returns_ids_only(self):
        r = self.good(Ctx())
        self.assertEqual(r["s"], 200)
        self.assertEqual(r["j"], {"code": "ROLE_MAP", "member_role_id": "2" * 18, "affiliate_role_id": "3" * 18})

    def test_bad_signature_and_wrong_guild(self):
        r = self.post(Ctx(), {"guild_id": G}, lambda ts, n: "0" * 64)
        self.assertEqual(r["s"], 401)
        r = self.post(Ctx(), {"guild_id": "1" * 18}, lambda ts, n: sign_role_map(SECRET, ts, n, "1" * 18))
        self.assertEqual(r["s"], 400)

    def test_status_signature_cannot_be_replayed_as_map(self):
        r = self.post(Ctx(), {"guild_id": G}, lambda ts, n: sign_status(SECRET, ts, n, "55", G, "3" * 18))
        self.assertEqual(r["s"], 401)

    def test_missing_or_ambiguous_affiliate_refused(self):
        c = Ctx(); c.aff = None
        self.assertEqual(self.good(c)["s"], 409)
        c = Ctx(); c.aff = RoleSnapshot("3" * 18, "Affiliate", 3, {"administrator": True})
        self.assertEqual(self.good(c)["s"], 409)

    def test_disabled_without_secret_flag(self):
        out = {}
        async def t(c):
            r = await c.post("/internal/role-map", json={"guild_id": G},
                             headers=hdr(sign_role_map(SECRET, str(int(time.time())), "n" * 24, G), "n" * 24))
            out["s"] = r.status
        with patch.dict(os.environ, {"GN_MEMBER_GRANT_ENABLED": "false", "GN_MEMBER_GRANT_HMAC_SECRET": SECRET}):
            asyncio.run(run(t, Ctx()))
        self.assertEqual(out["s"], 503)

    def test_affiliate_status_over_http(self):
        body = {"x_user_id": "55", "guild_id": G, "role_id": "3" * 18}
        sig = lambda ts, n: sign_status(SECRET, ts, n, "55", G, "3" * 18)
        c = Ctx(); c.user.role_ids.append("3" * 18)
        r = self.post(c, body, sig, path="/internal/member-status")
        self.assertEqual((r["s"], r["j"]["authorized"]), (200, True))
        r = self.post(Ctx(), body, sig, path="/internal/member-status")
        self.assertEqual((r["s"], r["j"]["authorized"]), (403, False))


if __name__ == "__main__":
    unittest.main()
