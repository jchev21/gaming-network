"""Batch 6 — optional manual code clipboard.

Codes never appear in public Discord channels or logs.
Storage keeps only a keyed seal (HMAC + nonce prefix), not reversible plaintext
unless CODE_CLIPBOARD_KEY is present on this process.
Claim is one-time, bound to a verified user id, and audited.
Feature flag CODE_CLIPBOARD_ENABLED defaults off.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

MAX_CODE_LEN = 128
MAX_QUEUE = 2000
TTL_SECONDS = 7 * 24 * 3600


def clipboard_enabled() -> bool:
    return (os.environ.get("CODE_CLIPBOARD_ENABLED") or "false").lower() == "true"


def _key() -> bytes:
    raw = (os.environ.get("CODE_CLIPBOARD_KEY") or "").strip()
    if len(raw) < 32:
        return b""
    return hashlib.sha256(raw.encode()).digest()


def seal_code(plaintext: str) -> str:
    key = _key()
    if not key:
        raise RuntimeError("CODE_CLIPBOARD_KEY missing")
    nonce = secrets.token_bytes(16)
    body = plaintext.encode()
    mac = hmac.new(key, nonce + body, hashlib.sha256).digest()
    # XOR stream from HMAC chain so the file is not plaintext.
    stream = b""
    counter = 0
    while len(stream) < len(body):
        stream += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(body, stream))
    return (nonce + mac + cipher).hex()


def open_code(sealed: str) -> str:
    key = _key()
    if not key:
        raise RuntimeError("CODE_CLIPBOARD_KEY missing")
    raw = bytes.fromhex(sealed)
    nonce, mac, cipher = raw[:16], raw[16:48], raw[48:]
    stream = b""
    counter = 0
    while len(stream) < len(cipher):
        stream += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    body = bytes(a ^ b for a, b in zip(cipher, stream))
    expect = hmac.new(key, nonce + body, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, expect):
        raise ValueError("seal mismatch")
    return body.decode()


@dataclass
class ClipboardItem:
    id: str
    label: str
    sealed: str
    audience: str  # user id or "any-verified"
    status: str  # queued | claimed | revoked | expired
    created_at: float
    expires_at: float
    created_by: str
    claimed_by: str = ""
    claimed_at: float = 0


class CodeClipboard:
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
                self._rows = {str(k): v for k, v in raw.items() if isinstance(v, dict)}
        except (OSError, json.JSONDecodeError, ValueError):
            self._rows = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._rows, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def enqueue(self, *, label: str, code: str, audience: str, created_by: str) -> ClipboardItem:
        if not clipboard_enabled():
            raise RuntimeError("clipboard disabled")
        code = (code or "").strip()
        if not code or len(code) > MAX_CODE_LEN or "\n" in code:
            raise ValueError("invalid code")
        if len(self._rows) >= MAX_QUEUE:
            raise RuntimeError("queue full")
        item = ClipboardItem(
            id=secrets.token_hex(8),
            label=(label or "code")[:80],
            sealed=seal_code(code),
            audience=str(audience or "any-verified")[:40],
            status="queued",
            created_at=self.now(),
            expires_at=self.now() + TTL_SECONDS,
            created_by=str(created_by)[:32],
        )
        self._rows[item.id] = asdict(item)
        self._save()
        return item

    def public_row(self, row: dict) -> dict:
        return {
            "id": row.get("id"),
            "label": row.get("label"),
            "audience": row.get("audience"),
            "status": row.get("status"),
            "created_at": row.get("created_at"),
            "expires_at": row.get("expires_at"),
            # sealed and plaintext are never returned here
        }

    def list_public(self, limit: int = 50) -> list[dict]:
        rows = list(self._rows.values())
        rows.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
        return [self.public_row(r) for r in rows[:limit]]

    def claim(self, item_id: str, user_id: str) -> str:
        if not clipboard_enabled():
            raise RuntimeError("clipboard disabled")
        row = self._rows.get(item_id)
        if not row:
            raise KeyError("not found")
        now = self.now()
        if row.get("status") != "queued":
            raise ValueError("not claimable")
        if float(row.get("expires_at") or 0) < now:
            row["status"] = "expired"
            self._save()
            raise ValueError("expired")
        audience = str(row.get("audience") or "")
        if audience not in ("any-verified", str(user_id)):
            raise PermissionError("wrong audience")
        code = open_code(row["sealed"])
        row["status"] = "claimed"
        row["claimed_by"] = str(user_id)
        row["claimed_at"] = now
        row["sealed"] = ""  # burn after one successful open
        self._save()
        return code

    def revoke(self, item_id: str, actor: str) -> bool:
        row = self._rows.get(item_id)
        if not row or row.get("status") != "queued":
            return False
        row["status"] = "revoked"
        row["sealed"] = ""
        row["claimed_by"] = str(actor)
        self._save()
        return True

    def depth(self) -> dict:
        counts = {"queued": 0, "claimed": 0, "revoked": 0, "expired": 0}
        for row in self._rows.values():
            st = row.get("status")
            if st in counts:
                counts[st] += 1
        return counts
