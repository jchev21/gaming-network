# Two-account host / player acceptance test plan

**Purpose:** Demonstrate a real authenticated host can create a game, a second account can join, entry rules work, secrets stay private, and X-triggered intake functions within approved API limits.

**Scope note:** This document is the offline plan. Do **not** mark any step PASS unless that step actually ran against the live or staging service with two real X accounts.

## Preconditions

- [ ] Railway `x-game-intake` deployed from reviewed commit with single replica
- [ ] `X_PUBLIC_ORIGIN` and OAuth callback match X Developer Console
- [ ] `X_POLL_ENABLED=false` for host/player UI tests (enable only for mention intake section)
- [ ] Two distinct X accounts: **Host** and **Player** (neither is the service account `@_xyzhub_` unless testing moderator)
- [ ] Operator holds `X_ADMIN_TOKEN` out-of-band

## A. OAuth and session

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| A1 | Host opens `/auth/x/start?next=/setup` | Redirect to X authorize | |
| A2 | Host approves `tweet.read` + `users.read` | Returns to `/setup` with session cookie | |
| A3 | Player opens same start URL | Independent session; no session bleed | |
| A4 | Host hits `/api/my-games` | 200, empty or prior own games only | |
| A5 | Unauthenticated `POST /api/lobbies` | 401 | |

## B. Mention intake (bounded, paid-read aware)

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| B1 | Confirm `X_HANDLE=_xyzhub_` and budget defaults (≤8 reads/hour, ≤8/day) | Health shows credentials + limits | |
| B2 | Host posts a public mention: `@_xyzhub_ start a game` (new post) | Visible on X | |
| B3 | Operator `POST /admin/poll` with Bearer admin (once) | Summary: scanned ≥0, added 0 or 1; no auto-reply | |
| B4 | `GET /admin/mentions` | Pending item `awaiting_review` with post_id | |
| B5 | Second identical poll without new mentions | No duplicate pending; cursor advanced safely | |
| B6 | `GET /health` daily_reads_used increased by actual pages only | Within cap | |

## C. Approve → host creates lobby

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| C1 | Operator `POST /admin/invites` `{"post_id":"<id>"}` | 201 + one-time `setupUrl` (not posted to X) | |
| C2 | Host opens setupUrl while signed in as the **mention author** | Form accepts game/platform/seats/mode | |
| C3 | Different X account opens same setupUrl | Rejected (invite not for this user) | |
| C4 | Host submits Fortnite / pc / seats=4 / mode=first | 201 + `lobbyUrl`; public status open | |
| C5 | Replay invite | 403 / already used | |

## D. Player participation

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| D1 | Player signs in, `POST /api/lobbies/:id/join` | Joined; entryCount increments | |
| D2 | Player joins again | 409 DUPLICATE | |
| D3 | Fill seats (FCFS) | status → ready; confirmedCount = seats | |
| D4 | Extra player waitlist | waitlistCount increments; public names only | |
| D5 | Host `POST .../join-details` with private code text | Stored encrypted | |
| D6 | Selected player `GET .../join-details` | Receives instructions | |
| D7 | Non-selected / anonymous GET join-details | 403 | |
| D8 | Public `GET /api/lobbies` and `GET /api/lobbies/:id` | No X IDs, no instructions, no codes | |

## E. Lottery path (separate lobby)

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| E1 | Create lottery lobby, 3+ entrants before close | status open until entryClosesAt | |
| E2 | After 5 minutes (or test clock) | status ready or closed; winners ≤ seats; cryptographic shuffle | |
| E3 | Withdraw before close | Allowed; not in winners | |

## F. Cancel / withdraw / restart

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| F1 | Host cancel open lobby | status cancelled; join-details revoked | |
| F2 | Redeploy service (same volume) | Lobbies and mention cursor restored | |
| F3 | Health after restart | last_checked / since_id preserved | |

## G. Abuse / privacy smoke

| # | Step | Expected | Pass? |
|---|------|----------|-------|
| G1 | Rapid joins from one X user | Rate limited | |
| G2 | Cross-origin mutating POST | 403 FORBIDDEN_ORIGIN | |
| G3 | Public feed under load | Aggregate ceiling; no secret leakage | |

## Sign-off

| Role | Name | Date | Result |
|------|------|------|--------|
| Operator | | | |
| Reviewer (ChatGPT deployment review) | | | |

Only mark the overall workstream **acceptance complete** when sections A–F have recorded real runs (not unit tests alone).
