# Batch 4 — Native Discord Viewer, Mini-App, Event Calendar

**Branch:** `grok/batch4-native-viewer-calendar`  
**Issue:** #97

## Delivered (backend)

| Module | Purpose |
|--------|---------|
| `feed_auth.py` | Per-user permission checks, ephemeral feed tokens (TTL 120s), rate caps |
| `event_calendar.py` | Timezone-aware events (`America/Chicago` default, DST via zoneinfo) |
| `owner_private_viewer.py` | Owner-only private channel read; live permission checks; no token proxy |

## Security contract
- **No bot-token-to-browser proxy**
- Feed tokens are server-side, short-lived, bound to user + channel
- Private channels only after membership + view permission on *that user*
- Owner private viewer re-checks ownership on every request
- Rate limited; message bodies truncated + secret redaction

## Existing website surfaces (already on hub)
- `/activity` — Discord Embedded Activity (SDK handshake, sample feeds)
- `/command-center` — 1/2/4/8 panel layouts
- `/discord` — studio view

## Hub follow-up (same batch name on hub repo)
- Event calendar UI component + API route
- Dashboard preference persistence (local + optional account-bound)
- Wire feed tokens when `GN_AUTHORIZED_FEEDS_ENABLED=true`

## Env flags (default OFF)
```
GN_AUTHORIZED_FEEDS_ENABLED=false
GN_FEED_TOKEN_SECRET=           # ≥32 chars when enabling
CHANGE_BRIDGE_OWNER_IDS=        # snowflakes for private viewer
```

## Compatibility
- Preserves `/hubview`, `/dashboard`, `/launch`
- Sample-only feeds remain labeled until authorized feeds are enabled
