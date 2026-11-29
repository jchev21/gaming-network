"""Private signed read-only X -> Discord Hub Member eligibility endpoint.

Only hosted on the EXISTING Railway private port (never a public domain).
Every request proves possession of the shared HMAC secret, and the bot
looks up the previously confirmed X-to-Discord binding on its own disk.
The browser cannot select a Discord ID or supply a claimed role.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import os
import re
import time
from collections import defaultdict

from member_grant_api import (
    DurableStoreError, TARGET_GUILD_ID, role_is_dangerous,
)

_PURPOSE = "member-status-v1"
_X_ID = re.compile(r"^[0-9]{1,24}$")
_SNOWFLAKE = re.compile(r"^[0-9]{15,24}$")


def sign_status(secret: str, timestamp: str, nonce: str,
                x_id: str, guild_id: str, role_id: str) -> str:
    payload = "\n".join([timestamp, nonce, _PURPOSE, x_id, guild_id, role_id])
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def check_member_eligibility(store, ctx, x_id: str, expected_role_id: str):
    """Return only a success flag/code, never expose the Discord account ID."""
    d_id = store._bindings.get(x_id)
    if not d_id:
        return False, "NO_CONFIRMED_BINDING"
    rules = ctx.rules_role()
    member_role = ctx.member_role()
    if not rules or not member_role or member_role.role_id != expected_role_id:
        return False, "ROLE_CONFIGURATION_MISMATCH"
    if role_is_dangerous(member_role):
        return False, "PRIVILEGED_ROLE_DENIED"
    return d_id, "CHECK_DISCORD"


async def live_member_status(store, ctx, x_id: str, role_id: str):
    result, code = check_member_eligibility(store, ctx, x_id, role_id)
    if code != "CHECK_DISCORD":
        return False, code
    member = await ctx.fetch_member(result)
    if member is None or member.bot or member.pending is not False:
        return False, "DISCORD_MEMBER_NOT_ELIGIBLE"
    role = ctx.member_role()
    rules = ctx.rules_role()
    if (role is None or rules is None or role.role_id != role_id or
            role_is_dangerous(role) or
            role.role_id not in member.role_ids or rules.role_id not in member.role_ids):
        return False, "DISCORD_ROLE_NOT_ACTIVE"
    return True, "HUB_MEMBER_ACTIVE"


def register_member_status_routes(app, *, store, guild_resolver, rate_limit_per_minute=45):
    from aiohttp import web
    hits = defaultdict(list)

    def rate_ok(peer):
        now = time.monotonic()
        hits[peer] = [t for t in hits[peer] if now - t < 60]
        if len(hits[peer]) >= rate_limit_per_minute:
            return False
        hits[peer].append(now)
        if len(hits) > 100:
            for key in list(hits):
                if hits[key][-1] < now - 60:
                    del hits[key]
        return True

    async def handler(req):
        if not rate_ok(req.remote or "unknown"):
            return web.json_response({"authorized": False, "code": "RATE_LIMITED"}, status=429)
        try:
            body = await req.json()
        except Exception:
            return web.json_response({"authorized": False, "code": "INVALID_JSON"}, status=400)
        if not isinstance(body, dict) or len(json.dumps(body)) > 2048:
            return web.json_response({"authorized": False, "code": "INVALID_JSON"}, status=400)
        x_id = body.get("x_user_id")
        guild_id = body.get("guild_id")
        role_id = body.get("role_id")
        timestamp = req.headers.get("X-GN-Timestamp", "")
        nonce = req.headers.get("X-GN-Nonce", "")
        signature = req.headers.get("X-GN-Signature", "")
        if (not isinstance(x_id, str) or not _X_ID.fullmatch(x_id) or
                not isinstance(guild_id, str) or not _SNOWFLAKE.fullmatch(guild_id) or
                not isinstance(role_id, str) or not _SNOWFLAKE.fullmatch(role_id) or
                guild_id != str(TARGET_GUILD_ID) or
                not timestamp.isdigit() or len(timestamp) not in (10, 13) or
                not 16 <= len(nonce) <= 128 or not 16 <= len(signature) <= 128 or
                not re.fullmatch(r"[A-Za-z0-9_-]+", nonce)):
            return web.json_response({"authorized": False, "code": "INVALID_REQUEST"}, status=400)
        sec = os.environ.get("GN_MEMBER_GRANT_HMAC_SECRET", "")
        if len(sec) < 32 or os.environ.get("GN_MEMBER_GRANT_ENABLED") != "true":
            return web.json_response({"authorized": False, "code": "SERVICE_DISABLED"}, status=503)
        try:
            ts = int(timestamp) / (1000 if len(timestamp) == 13 else 1)
        except ValueError:
            return web.json_response({"authorized": False, "code": "INVALID_REQUEST"}, status=400)
        if abs(time.time() - ts) > 60:
            return web.json_response({"authorized": False, "code": "EXPIRED_SIGNATURE"}, status=401)
        expected = sign_status(sec, timestamp, nonce, x_id, guild_id, role_id)
        if not hmac.compare_digest(expected, signature):
            return web.json_response({"authorized": False, "code": "INVALID_SIGNATURE"}, status=401)
        try:
            if not store.see_nonce(nonce):
                return web.json_response({"authorized": False, "code": "REPLAY_DENIED"}, status=401)
        except DurableStoreError:
            return web.json_response({"authorized": False, "code": "STORE_UNAVAILABLE"}, status=503)
        try:
            good, code = await live_member_status(store, guild_resolver(), x_id, role_id)
        except Exception:
            good, code = False, "DISCORD_UNAVAILABLE"
        return web.json_response({"authorized": good, "code": code},
                                 status=200 if good else 403)

    app.router.add_post("/internal/member-status", handler)
    return app
