"""Batch 4 — Permission-safe Discord channel feed authorization.

Contract (issue #97):
- Never proxy a bot token to the browser.
- Every feed request is checked against the *requesting user's* Discord
  permissions for that channel (not the bot's global view).
- Ephemeral server-side tokens only; short TTL; rate capped.
- Private channels require explicit consent + membership.
- Owner-only private viewer is a separate module with live permission checks.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from dataclasses import dataclass
from typing import Optional

TARGET_GUILD_ID = 1566290427366080612
TOKEN_TTL_SECONDS = 120
MAX_TOKENS_PER_USER = 8
RATE_PER_MINUTE = 30


def _secret() -> str:
    return (os.environ.get("GN_FEED_TOKEN_SECRET") or "").strip()


def feed_enabled() -> bool:
    return (os.environ.get("GN_AUTHORIZED_FEEDS_ENABLED") or "false").lower() == "true"


@dataclass
class FeedToken:
    token: str
    user_id: str
    channel_id: str
    guild_id: str
    expires_at: float
    layout: int  # 1 | 2 | 4 | 8


class FeedTokenStore:
    """In-memory ephemeral tokens (restart-safe: tokens die with process)."""

    def __init__(self, now=time.time):
        self.now = now
        self._tokens: dict[str, FeedToken] = {}
        self._hits: dict[str, list[float]] = {}

    def _purge(self) -> None:
        t = self.now()
        self._tokens = {k: v for k, v in self._tokens.items() if v.expires_at > t}

    def rate_ok(self, user_id: str) -> bool:
        t = self.now()
        window = [x for x in self._hits.get(user_id, []) if t - x < 60]
        if len(window) >= RATE_PER_MINUTE:
            self._hits[user_id] = window
            return False
        window.append(t)
        self._hits[user_id] = window
        return True

    def issue(
        self, *,
        user_id: str,
        channel_id: str,
        guild_id: str,
        layout: int = 1,
    ) -> Optional[FeedToken]:
        if not feed_enabled():
            return None
        if not _secret() or len(_secret()) < 32:
            return None
        if not self.rate_ok(user_id):
            return None
        if layout not in (1, 2, 4, 8):
            layout = 1
        if str(guild_id) != str(TARGET_GUILD_ID):
            return None

        self._purge()
        # Cap concurrent tokens per user
        owned = [k for k, v in self._tokens.items() if v.user_id == user_id]
        while len(owned) >= MAX_TOKENS_PER_USER:
            self._tokens.pop(owned.pop(0), None)

        raw = secrets.token_urlsafe(32)
        key = hashlib.sha256(raw.encode()).hexdigest()
        tok = FeedToken(
            token=raw,
            user_id=str(user_id),
            channel_id=str(channel_id),
            guild_id=str(guild_id),
            expires_at=self.now() + TOKEN_TTL_SECONDS,
            layout=layout,
        )
        self._tokens[key] = tok
        return tok

    def validate(self, raw_token: str, *, user_id: str, channel_id: str) -> Optional[FeedToken]:
        self._purge()
        if not raw_token or len(raw_token) < 20:
            return None
        key = hashlib.sha256(raw_token.encode()).hexdigest()
        tok = self._tokens.get(key)
        if not tok:
            return None
        if tok.expires_at <= self.now():
            self._tokens.pop(key, None)
            return None
        if tok.user_id != str(user_id) or tok.channel_id != str(channel_id):
            return None
        return tok

    def revoke(self, raw_token: str) -> None:
        key = hashlib.sha256(raw_token.encode()).hexdigest()
        self._tokens.pop(key, None)


def sign_feed_request(secret: str, user_id: str, channel_id: str, timestamp: str, nonce: str) -> str:
    msg = "\n".join([timestamp, nonce, user_id, channel_id])
    return hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()


def verify_feed_signature(
    secret: str, signature: str, user_id: str, channel_id: str, timestamp: str, nonce: str,
) -> bool:
    if not secret or not signature or len(signature) != 64:
        return False
    expected = sign_feed_request(secret, user_id, channel_id, timestamp, nonce)
    return hmac.compare_digest(expected, signature)


async def user_can_read_channel(guild, member, channel) -> bool:
    """Authoritative check: does *this member* have view + read history on the channel?"""
    if guild is None or member is None or channel is None:
        return False
    if int(guild.id) != TARGET_GUILD_ID:
        return False
    if getattr(member, "bot", False):
        return False
    try:
        perms = channel.permissions_for(member)
    except Exception:
        return False
    return bool(
        getattr(perms, "view_channel", False)
        and getattr(perms, "read_message_history", False)
    )
