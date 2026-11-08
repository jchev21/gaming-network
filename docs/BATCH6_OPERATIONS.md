# Batch 6 — Advanced operations

**Branch:** `grok/batch6-ops-orchestration`  
**Issue:** #97

## Delivered

| Module | Role |
|--------|------|
| `discord-bot/code_clipboard.py` | Optional one-time code queue. Sealed at rest. Burned on claim. Never listed in public payloads. |
| `discord-bot/feedback_store.py` | Bug / feedback intake for Discord and the website. Staff status only. |
| `discord-bot/agent_jobs.py` | Durable job contract: scopes, idempotency, leases, retries. Not an agent runtime. |
| `discord-bot/owner_ops.py` | Owner snapshot of flags, queue depth, feedback, jobs. |
| `discord-bot/test_batch6.py` | Local checks for seal, claim, feedback, idempotent jobs, owner auth. |

## Discord wiring (not auto-registered)

Staff-only, inside STAFF & OPERATIONS:

- `/code queue` — modal: label, audience user id or `any-verified`, code. Requires clipboard flag + key.
- `/code list` — public rows only (no seals).
- `/code revoke <id>`
- `/feedback` — any verified member. Posts a staff-channel notice with the id, not the full body if the channel is not private.
- `/ops` — owner only. Prints the snapshot counts.

Do not bind these in `bot.py` until the private staff channel id is confirmed.

## Flags (default off)

```
CODE_CLIPBOARD_ENABLED=false
CODE_CLIPBOARD_KEY=            # >= 32 chars when enabling
AGENT_ORCH_ENABLED=false
CHANGE_BRIDGE_OWNER_API_TOKEN= # already used by owner API
```

`X_POLL_ENABLED` and `REWARDS_BRIDGE_ENABLED` stay off. Jobs cannot release funds or grant roles.

## Event contract

Workers that later post results sign:

```
HMAC-SHA256(secret, canonical_json({
  event, job_id, scope, status, ts
}))
```

Allowed scopes: `docs.draft`, `discord.copy`, `games.review`, `feedback.triage`, `ops.summary`.

## Scale note

The store is a single JSON file with leases. That is enough to coordinate a small worker set and to lock the contract Perplexity / Gemini can call. Move the same rows to Postgres before hundreds of concurrent agents.

## Test

```
python discord-bot/test_batch6.py
```
