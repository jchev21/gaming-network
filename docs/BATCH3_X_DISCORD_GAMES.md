# Batch 3 — X → Discord Games flow

**Branch:** `grok/batch3-x-discord-games`  
**Issue:** #97

## Existing foundation (already on `launch/public-lobby-feed-integration`)

| Step | Status |
|------|--------|
| X mention intake (read-only, poll OFF) | ✅ `listener.mjs` |
| Moderator invite → host setup URL | ✅ lobby-api |
| X PKCE host verification | ✅ `x-auth.mjs` |
| Create lobby (game/platform/mode/seats) | ✅ `game-core` + lobby-api |
| Join / FCFS / 5-min lottery | ✅ |
| Waitlist / cancel / withdraw | ✅ |
| Private join instructions (AES-GCM) | ✅ |
| Public feed (no secrets) | ✅ |

## Delivered in this batch

### Discord announcement outbox (`discord-announce.mjs`)
- Lifecycle events: `lobby.created`, `lobby.ready`, `lobby.cancelled`, `lobby.closed`, `lobby.winners`
- Sanitized payload only (title, game, mode, seats, status, public lobby URL)
- **Never** posts X IDs, join secrets, or private instructions
- Durable outbox + idempotent keys + retry-friendly
- Feature flag: `DISCORD_ANNOUNCE_ENABLED=true` + `DISCORD_GAMES_WEBHOOK_URL`

### Rewards bridge stub
- `createRewardsBridge()` — interface for Perplexity redemption engine
- Default OFF; no credits until engine is connected and legal gates pass

## Explicit non-goals
- Enabling `X_POLL_ENABLED` (paid reads) without budget approval
- Automatic X replies
- Public join secrets
- Real prize/redemption credits

## Integration points for lobby-api

After successful lobby mutations, call:

```js
await announce.enqueue('lobby.created', publicLobby(game));
// on finalize → ready / closed / winners
await announce.enqueue('lobby.ready', publicLobby(game));
```

Wire in a follow-up commit once the outbox is reviewed.

## Env (Railway x-game-intake service)

```
DISCORD_ANNOUNCE_ENABLED=false          # default off
DISCORD_GAMES_WEBHOOK_URL=              # https://discord.com/api/webhooks/...
X_PUBLIC_ORIGIN=https://...             # already required
X_POLL_ENABLED=false                    # keep false
REWARDS_BRIDGE_ENABLED=false
```

## Tests
```bash
cd x-integration && node discord-announce.test.mjs
```
