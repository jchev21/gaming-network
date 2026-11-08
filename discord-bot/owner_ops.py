"""Batch 6 — owner operations snapshot.

Read model only. Authorization matches the existing owner API pattern:
Bearer CHANGE_BRIDGE_OWNER_API_TOKEN, timing-safe compare.
Does not expose clipboard seals, job payloads, or bot tokens.
"""
from __future__ import annotations

import hmac
import os
from pathlib import Path

from code_clipboard import CodeClipboard, clipboard_enabled
from feedback_store import FeedbackStore
from agent_jobs import AgentJobStore, orchestration_enabled


def _token() -> str:
    return os.environ.get("CHANGE_BRIDGE_OWNER_API_TOKEN") or ""


def owner_authorized(header: str) -> bool:
    expected = _token()
    if not expected or not header.startswith("Bearer "):
        return False
    given = header[7:].encode()
    want = expected.encode()
    return len(given) == len(want) and hmac.compare_digest(given, want)


def snapshot(data_dir: Path) -> dict:
    codes = CodeClipboard(data_dir / "code-clipboard.json")
    feedback = FeedbackStore(data_dir / "feedback.json")
    jobs = AgentJobStore(data_dir / "agent-jobs.json")
    return {
        "ok": True,
        "flags": {
            "code_clipboard": clipboard_enabled(),
            "agent_orchestration": orchestration_enabled(),
            "x_poll": (os.environ.get("X_POLL_ENABLED") or "false").lower() == "true",
            "rewards_bridge": (os.environ.get("REWARDS_BRIDGE_ENABLED") or "false").lower() == "true",
            "authorized_feeds": (os.environ.get("GN_AUTHORIZED_FEEDS_ENABLED") or "false").lower() == "true",
        },
        "clipboard": codes.depth(),
        "feedback": feedback.counts(),
        "jobs": jobs.counts(),
    }
