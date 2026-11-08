"""Batch 6 — durable multi-AI job foundation.

This is a queue and contract, not an agent runtime.
Jobs cannot grant roles, move money, or call external tools by themselves.
A worker may claim a job only with a matching scope and a fresh lease.
Idempotency keys collapse duplicate submits.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

SCOPES = (
    "docs.draft",
    "discord.copy",
    "games.review",
    "feedback.triage",
    "ops.summary",
)
STATUSES = ("queued", "leased", "done", "failed", "cancelled")
LEASE_SECONDS = 120
MAX_ATTEMPTS = 5


def orchestration_enabled() -> bool:
    return (os.environ.get("AGENT_ORCH_ENABLED") or "false").lower() == "true"


def sign_event(secret: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class AgentJobStore:
    def __init__(self, path: Path, now=time.time):
        self.path = path
        self.now = now
        self._rows: dict[str, dict] = {}
        self._by_key: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            return
        if isinstance(raw, dict):
            self._rows = raw.get("jobs") or {}
            self._by_key = raw.get("keys") or {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"jobs": self._rows, "keys": self._by_key}, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(tmp, self.path)

    def submit(self, *, scope: str, agent: str, payload: dict, idempotency_key: str) -> dict:
        if not orchestration_enabled():
            raise RuntimeError("orchestration disabled")
        if scope not in SCOPES:
            raise ValueError("scope not allowed")
        key = (idempotency_key or "").strip()
        if len(key) < 8 or len(key) > 80:
            raise ValueError("bad idempotency key")
        existing = self._by_key.get(key)
        if existing and existing in self._rows:
            return self._rows[existing]
        job_id = secrets.token_hex(8)
        digest = hashlib.sha256(
            json.dumps(payload or {}, sort_keys=True).encode()
        ).hexdigest()
        row = {
            "id": job_id,
            "scope": scope,
            "agent": (agent or "unassigned")[:40],
            "input_sha256": digest,
            "status": "queued",
            "attempts": 0,
            "lease_until": 0,
            "lease_token": "",
            "result_summary": "",
            "created_at": self.now(),
            "updated_at": self.now(),
        }
        self._rows[job_id] = row
        self._by_key[key] = job_id
        self._save()
        return row

    def claim(self, *, worker: str, scopes: list[str]) -> dict | None:
        now = self.now()
        allowed = set(scopes) & set(SCOPES)
        for row in self._rows.values():
            if row["scope"] not in allowed:
                continue
            if row["status"] == "leased" and row["lease_until"] > now:
                continue
            if row["status"] not in ("queued", "leased", "failed"):
                continue
            if row["attempts"] >= MAX_ATTEMPTS:
                row["status"] = "failed"
                row["result_summary"] = "max attempts"
                continue
            row["status"] = "leased"
            row["attempts"] += 1
            row["lease_until"] = now + LEASE_SECONDS
            row["lease_token"] = secrets.token_hex(8)
            row["agent"] = worker[:40]
            row["updated_at"] = now
            self._save()
            return {
                "id": row["id"],
                "scope": row["scope"],
                "input_sha256": row["input_sha256"],
                "lease_token": row["lease_token"],
                "attempts": row["attempts"],
            }
        self._save()
        return None

    def finish(self, job_id: str, lease_token: str, *, ok: bool, summary: str) -> dict:
        row = self._rows.get(job_id)
        if not row:
            raise KeyError("not found")
        if not hmac.compare_digest(str(row.get("lease_token") or ""), lease_token):
            raise PermissionError("bad lease")
        if self.now() > float(row.get("lease_until") or 0):
            raise PermissionError("lease expired")
        row["status"] = "done" if ok else "failed"
        row["result_summary"] = (summary or "")[:240]
        row["lease_token"] = ""
        row["updated_at"] = self.now()
        self._save()
        return row

    def counts(self) -> dict:
        out = {s: 0 for s in STATUSES}
        for row in self._rows.values():
            st = row.get("status")
            if st in out:
                out[st] += 1
        return out
