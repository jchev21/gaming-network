# Batch 2 — Discord Roles & Partner Applications

**Branch:** `grok/batch2-roles-applications`  
**Issue:** #97

## Delivered

### 1. Professional Get Your Roles panel
- Persistent embed + buttons in `#get-your-roles` (under Start Here)
- **Check my status** — shows Rules / Member / Hub Member / Affiliate / Prop Firm + application history
- **Apply · Affiliate** / **Apply · Prop Firm** — modal forms, Rules Accepted required

### 2. Roles
- `Hub Member`, `Affiliate`, `Prop Firm` created by owner `/roles-setup`
- Zero elevated permissions; dangerous permission check before any grant
- Existing `Rules Accepted` and `Member` preserved; native screening untouched

### 3. Applications
- Modal capture → durable `partner_applications.json` store
- Private queues: `#affiliate-applications`, `#prop-firm-applications` under STAFF & OPERATIONS
- Staff buttons: Approve / Reject / Request info
- Audit fields: status, reviewed_by, staff_note, timestamps
- On Approve: grants only Affiliate or Prop Firm (never Member / Hub Member)
- Applicant receives best-effort DM

### 4. Owner commands
| Command | Purpose |
|---------|---------|
| `/roles-audit` | Read-only readiness |
| `/roles-setup` | Create roles + channels (idempotent, fail-closed) |
| `/roles-publish` | Post / refresh the persistent panel |

## Explicit non-goals in this batch
- Automatic Hub Member grant from a public button (still requires signed S2S identity path from Batch 1)
- Changing native Rules Screening behavior
- Broad permission overwrites on existing channels

## Wire-up
See `discord-bot/BATCH2_WIRE.md`.

## Tests
```bash
cd discord-bot && python test_roles_applications.py
```
