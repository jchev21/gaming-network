# IDENTITY AND DISCORD CONNECTORS — Shared Contract (Batch 1)

**Owner:** Grok (issue #97)
**Status:** Draft for integration — not yet live
**Audience:** Perplexity (game/reward engines), Gemini (existing PR reconciliation), ChatGPT (deploy)

## 1. Canonical identity model

One XYZ.HUB user has exactly one Supabase `auth.users` row (`auth.uid()` / UUID).

Optional, verified, 1:1 links (never trust display names or handles):

| Provider | Identifier | Notes |
|----------|------------|-------|
| Supabase | `auth.uid()` (UUID) | Canonical primary key |
| Discord | snowflake (string, 15–24 digits) | From Discord OAuth `identify` |
| X (Twitter) | numeric user ID (string, 1–24 digits) | From X OAuth2 PKCE `users.read` |
| Google | `sub` (string) | Via Supabase Auth Google provider |

**Rules**
- A Discord snowflake may be linked to at most one `auth.uid()`.
- An X numeric ID may be linked to at most one `auth.uid()`.
- Linking requires an active, server-verified session for both sides of the link.
- Unlink / relink is audited and requires re-verification.
- No automatic merge of two existing accounts that both already have profiles or history.
- Usernames, handles, emails, and localStorage are never authorization sources.

## 2. Tables (Supabase)

See `docs/identity/SCHEMA.md` for full SQL.

- `public.identity_links` — current verified links
- `public.identity_link_audit` — immutable history of link / unlink / failed attempts
- Existing `public.player_profiles` remains the display layer; it does **not** store provider IDs.

## 3. Server-side verification endpoints (proposed)

All endpoints require a valid Supabase JWT (or internal service key for S2S).

### 3.1 `GET /api/identity/me`
Returns the current user’s links and eligibility flags.

```json
{
  "supabase_user_id": "uuid",
  "email": "optional",
  "links": {
    "discord": { "id": "snowflake", "linked_at": "ISO", "verified": true },
    "x": { "id": "123456789", "username": "display_only", "linked_at": "ISO", "verified": true },
    "google": { "sub": "...", "linked_at": "ISO" }
  },
  "eligibility": {
    "can_request_hub_member": false,
    "rules_accepted": null,
    "discord_in_guild": null
  }
}
```

### 3.2 Link flows

- **Google / Discord via Supabase Auth**  
  Use Supabase native providers. On successful callback the backend writes/updates `identity_links` after confirming the provider identity is not already bound to another user.

- **X via existing X intake service**  
  Website user signs in with X (PKCE on x-integration). After success the website posts a signed, short-lived claim to the identity service which records the link only if the X ID is free.

- **Discord role eligibility**  
  Reuses the existing HMAC-signed member-grant path (`member_grant_api.py`).  
  **Never** grants Member from a website button alone.  
  Requires: Discord Rules Accepted + verified website identity + verified X (when required by product) + server-side checks.

### 3.3 Unlink

`POST /api/identity/unlink` with `{ "provider": "discord" | "x" | "google" }`  
Requires active session + recent re-auth for high-value providers.  
Writes audit row; clears the link; does **not** delete the Supabase user or player profile.

## 4. Discord bot permission / role contract

Existing code already implements:

- `Rules Accepted` role remains native Discord screening.
- `Member` / `Hub Member` is granted only through the signed S2S path after all checks pass.
- Bot never trusts client-supplied role state.
- Dangerous permissions on the target role are rejected.

New identity service must call the same grant path; it must not invent a parallel grant mechanism.

## 5. Event envelopes (for other agents)

```json
{
  "type": "identity.linked" | "identity.unlinked" | "identity.link_failed",
  "supabase_user_id": "uuid",
  "provider": "discord" | "x" | "google",
  "provider_user_id": "string",
  "timestamp": "ISO-8601",
  "request_id": "uuid",
  "actor": "user" | "system" | "staff"
}
```

Signed webhooks (HMAC-SHA256, same secret family as member-grant) with timestamp + nonce + replay protection.

## 6. Release flags (all default OFF / fail-closed)

| Flag | Purpose |
|------|---------|
| `IDENTITY_SOCIAL_LOGIN_ENABLED` | Allow Google/Discord/X on `/account` |
| `IDENTITY_AUTO_LINK_ON_OAUTH` | Automatically write link after provider success |
| `GN_MEMBER_GRANT_ENABLED` | Existing; still required for any role grant |
| `X_POLL_ENABLED` | Remains false until explicit budget approval |

## 7. Security invariants (must hold in tests)

1. Two different Supabase users cannot end up linked to the same Discord or X ID.
2. A link written from an expired or mismatched session is rejected.
3. Client cannot self-assign `Hub Member` or any privileged role by button click alone.
4. Unlink of Discord does not leave a dangling Member role (staff / bot reconciliation required).
5. No secrets, tokens, or provider refresh tokens stored in browser localStorage beyond the existing short-lived session pattern.
6. Audit log is append-only and contains enough data to reconstruct who linked what and when.

## 8. What other agents may call

- Read-only identity lookup by `auth.uid()` or by verified provider ID (service role or signed internal token).
- Eligibility check: “does this Discord snowflake currently map to a verified website user who has Rules Accepted?”
- They must **not** write identity links or grant roles themselves.

## 9. Setup checklist (owner)

1. Supabase Dashboard → Authentication → Providers: enable Google, Discord (and optionally X if using Supabase’s X provider; otherwise keep X on the existing intake service).
2. Add exact redirect URLs for the production origin + `/auth/callback` (or Supabase default).
3. Create the tables and RLS policies from `docs/identity/SCHEMA.md`.
4. Set `IDENTITY_SOCIAL_LOGIN_ENABLED=true` only after the above and after the first successful A/B test accounts.
5. Confirm existing `GN_MEMBER_GRANT_*` secrets remain private and are never sent to the browser.

## 10. Status of this batch

- Contract and schema: **this commit**
- Website social login UI + link UI: next commits on hub repo
- Server-side link service + tests: next commits
- Live provider credentials: owner action required
