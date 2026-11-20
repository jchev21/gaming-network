# Batch 5 — Prop Firms & Accounts

**Branch:** `grok/batch5-prop-firm-registry`  
**Issue:** #97

## Delivered

1. **Schema** (`docs/prop-firms/SCHEMA.md`)
   - `firm_catalog`, `trading_accounts` (50–500 scale), `firm_dispute_reports`
   - RLS: own accounts only; published disputes public; catalog public read

2. **Connector contract** (`docs/prop-firms/CONNECTORS.md` + `prop-connectors/`)
   - Read-only, consent-based, documented APIs only
   - MFP / Hypernova stubs (`planned`, not live)
   - No secrets in payloads; sample metrics excluded from live aggregates

3. **Dispute process** (`docs/prop-firms/DISPUTES.md`)
   - Moderated reports; explicit non-insurance language

## Explicit non-goals
- Live firm API credentials in this PR
- Scraping
- Reimbursement / insurance product
- Promising payouts

## Hub companion
Client firm registry types + discovery labels ship on `gaming-network-hub` / `grok/batch5-prop-firm-registry`.

## Enablement checklist (owner)
1. Apply SQL schema in Supabase
2. Confirm official API docs URLs before setting any connector to `live`
3. Store credentials only in private env / secret manager
4. Run consent A/B test with two real accounts
5. Keep demo UI labeled `source: sample` until then
