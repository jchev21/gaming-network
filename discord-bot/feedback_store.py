"""Batch 6 — connected feedback / bug intake.

Submissions are private to staff. No automatic public replies.
Identity fields are optional and only accepted when already verified upstream.
"""
from __future__ import annotations

import json
import os
import secrets
import time
from pathlib import Path

CATEGORIES = ("bug", "feedback", "abuse", "payout-question", "other")
STATUSES = ("open", "triaged", "fixed", "wontfix")
MAX_BODY = 2000


class FeedbackStore:
    def __init__(self, path: Path, now=time.time):
        self.path = path
        self.now = now
        self._rows: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._rows = raw
        except (OSError, json.JSONDecodeError, ValueError):
            self._rows = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._rows, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def submit(
        self, *,
        category: str,
        body: str,
        source: str,
        user_id: str = "",
        contact: str = "",
    ) -> dict:
        if category not in CATEGORIES:
            raise ValueError("bad category")
        text = (body or "").strip()
        if len(text) < 8 or len(text) > MAX_BODY:
            raise ValueError("bad body")
        row = {
            "id": secrets.token_hex(8),
            "category": category,
            "body": text,
            "source": (source or "unknown")[:24],
            "user_id": str(user_id)[:40],
            "contact": (contact or "")[:80],
            "status": "open",
            "staff_note": "",
            "created_at": self.now(),
            "updated_at": self.now(),
        }
        self._rows[row["id"]] = row
        self._save()
        return {k: row[k] for k in ("id", "category", "status", "created_at")}

    def set_status(self, item_id: str, status: str, note: str = "") -> dict:
        if status not in STATUSES:
            raise ValueError("bad status")
        row = self._rows.get(item_id)
        if not row:
            raise KeyError("not found")
        row["status"] = status
        if note:
            row["staff_note"] = note[:500]
        row["updated_at"] = self.now()
        self._save()
        return row

    def list_open(self, limit: int = 40) -> list[dict]:
        rows = [r for r in self._rows.values() if r.get("status") in ("open", "triaged")]
        rows.sort(key=lambda r: r.get("created_at") or 0)
        return rows[:limit]

    def counts(self) -> dict:
        out = {s: 0 for s in STATUSES}
        for row in self._rows.values():
            st = row.get("status")
            if st in out:
                out[st] += 1
        return out
