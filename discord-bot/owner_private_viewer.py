"""Batch 4 — Owner-only private channel viewer.

Never an unrestricted bot-token-to-browser proxy.
Every request re-checks that the caller is the guild owner (or allowlisted)
and that the target channel is in the target guild.
Rate limited. No bulk export. Ephemeral responses only.
"""
from __future__ import annotations

import os
import time
from collections import defaultdict
from typing import Optional

TARGET_GUILD_ID = 1566290427366080612
RATE_PER_MINUTE = 20
MAX_MESSAGES = 25


def _owner_ids() -> set[int]:
    raw = os.environ.get("CHANGE_BRIDGE_OWNER_IDS", "") or ""
    return {int(x.strip()) for x in raw.split(",") if x.strip().isdigit()}


def is_owner(user_id: int, guild_owner_id: int) -> bool:
    if int(user_id) == int(guild_owner_id):
        return True
    return int(user_id) in _owner_ids()


class OwnerViewerRateLimit:
    def __init__(self, now=time.time):
        self.now = now
        self._hits: dict[str, list[float]] = defaultdict(list)

    def ok(self, user_id: str) -> bool:
        t = self.now()
        window = [x for x in self._hits[user_id] if t - x < 60]
        if len(window) >= RATE_PER_MINUTE:
            self._hits[user_id] = window
            return False
        window.append(t)
        self._hits[user_id] = window
        return True


async def fetch_private_messages(
    *,
    guild,
    channel,
    requester_id: int,
    rate: OwnerViewerRateLimit,
    limit: int = 15,
) -> tuple[bool, str, list[dict]]:
    """Return (ok, error_or_empty, messages). Messages are sanitized."""
    if guild is None or int(guild.id) != TARGET_GUILD_ID:
        return False, "WRONG_GUILD", []
    if not is_owner(requester_id, int(getattr(guild, "owner_id", 0))):
        return False, "OWNER_ONLY", []
    if not rate.ok(str(requester_id)):
        return False, "RATE_LIMITED", []
    if channel is None or int(getattr(channel, "guild", guild).id) != TARGET_GUILD_ID:
        return False, "CHANNEL_NOT_IN_GUILD", []

    limit = max(1, min(int(limit or 15), MAX_MESSAGES))
    messages = []
    try:
        async for msg in channel.history(limit=limit):
            body = (msg.content or "")[:500]
            # Redact obvious secrets
            for needle in ("Bearer ", "token=", "password", "api_key"):
                if needle.lower() in body.lower():
                    body = "[redacted]"
                    break
            messages.append({
                "id": str(msg.id),
                "author": str(getattr(msg.author, "display_name", "unknown"))[:40],
                "body": body,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            })
    except Exception as exc:
        return False, f"FETCH_FAILED:{type(exc).__name__}", []

    return True, "", messages
