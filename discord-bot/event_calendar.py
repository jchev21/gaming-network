"""Batch 4 — Real event calendar with timezone + DST handling.

Default timezone: America/Chicago.
Events are stored as UTC instants; display conversion uses zoneinfo.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

DEFAULT_TZ = "America/Chicago"
MAX_EVENTS = 500


def _tz(name: str = DEFAULT_TZ) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TZ)
    except Exception:
        return ZoneInfo(DEFAULT_TZ)


@dataclass
class CalendarEvent:
    id: str
    title: str
    starts_at: float          # UTC unix
    ends_at: float            # UTC unix
    timezone: str = DEFAULT_TZ
    location: str = ""
    description: str = ""
    category: str = "general"  # games | academy | trading | community | general
    created_by: str = ""
    created_at: float = field(default_factory=time.time)
    rsvp_count: int = 0

    def starts_local(self) -> str:
        dt = datetime.fromtimestamp(self.starts_at, tz=timezone.utc).astimezone(_tz(self.timezone))
        return dt.isoformat()

    def ends_local(self) -> str:
        dt = datetime.fromtimestamp(self.ends_at, tz=timezone.utc).astimezone(_tz(self.timezone))
        return dt.isoformat()

    def public_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title[:120],
            "starts_at": self.starts_at,
            "ends_at": self.ends_at,
            "starts_local": self.starts_local(),
            "ends_local": self.ends_local(),
            "timezone": self.timezone,
            "location": self.location[:80],
            "description": self.description[:500],
            "category": self.category,
            "rsvp_count": self.rsvp_count,
        }


class EventCalendar:
    def __init__(self, path: Path):
        self.path = path
        self._events: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._events = {str(k): v for k, v in raw.items() if isinstance(v, dict)}
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            self._events = {}

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._events, indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(
        self, *,
        title: str,
        starts_at: float,
        ends_at: float,
        timezone_name: str = DEFAULT_TZ,
        location: str = "",
        description: str = "",
        category: str = "general",
        created_by: str = "",
    ) -> CalendarEvent:
        if len(self._events) >= MAX_EVENTS:
            raise ValueError("Event calendar is full")
        if not title or len(title.strip()) < 3:
            raise ValueError("Title required")
        if ends_at <= starts_at:
            raise ValueError("ends_at must be after starts_at")
        # Validate timezone
        _tz(timezone_name)
        ev = CalendarEvent(
            id=str(uuid.uuid4()),
            title=title.strip()[:120],
            starts_at=float(starts_at),
            ends_at=float(ends_at),
            timezone=timezone_name or DEFAULT_TZ,
            location=(location or "")[:80],
            description=(description or "")[:500],
            category=(category or "general")[:32],
            created_by=str(created_by)[:32],
        )
        self._events[ev.id] = asdict(ev)
        self._persist()
        return ev

    def list_upcoming(self, *, after: Optional[float] = None, limit: int = 50) -> list[CalendarEvent]:
        t = after if after is not None else time.time()
        items = []
        for row in self._events.values():
            try:
                ev = CalendarEvent(**{k: row.get(k) for k in CalendarEvent.__dataclass_fields__})
            except TypeError:
                continue
            if ev.ends_at >= t:
                items.append(ev)
        items.sort(key=lambda e: e.starts_at)
        return items[:limit]

    def get(self, event_id: str) -> Optional[CalendarEvent]:
        row = self._events.get(event_id)
        if not row:
            return None
        try:
            return CalendarEvent(**{k: row.get(k) for k in CalendarEvent.__dataclass_fields__})
        except TypeError:
            return None

    def delete(self, event_id: str) -> bool:
        if event_id in self._events:
            del self._events[event_id]
            self._persist()
            return True
        return False
