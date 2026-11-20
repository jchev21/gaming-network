# Read-only prop firm connector interfaces — Batch 5

## Principles
1. **Consent first** — user must explicitly authorize each firm connection.
2. **Documented API only** — if official docs do not support a field, leave it null.
3. **No credentials in browser** — API keys / OAuth tokens stay server-side.
4. **Labeled sources** — every metric carries `source` + `as_of` timestamp.
5. **Fail closed** — connector errors never invent balances.

## Connector status matrix (initial)

| Firm ID | Display | Official API | Status | Notes |
|---------|---------|--------------|--------|-------|
| `mfp` | MyFundedPerps | Document only when confirmed | `planned` | Interface stub only |
| `hypernova` | Hypernova | Document only when confirmed | `planned` | Interface stub only |
| `sample-a` | Sample Prop Firm A | n/a | `unavailable` | Demo fixtures only |
| `sample-b` | Sample Prop Firm B | n/a | `unavailable` | Demo fixtures only |

**Do not mark a connector `live` until:**
- Official API docs URL is recorded
- Owner has provisioned credentials in a private secret store
- Read-only scopes verified
- A real-user consent A/B test has passed

## TypeScript / service interface

```ts
export type ConnectorAccountSnapshot = {
  external_account_ref: string;
  currency: string;
  equity: number | null;
  balance: number | null;
  drawdown_pct: number | null;
  program_size_nominal: number | null;
  payout_eligible: boolean | null;
  payout_status: 'unknown' | 'not_eligible' | 'eligible' | 'pending' | 'paid' | 'rejected' | null;
  risk_flags: string[];
  as_of: string;          // ISO timestamp from provider or sync time
  source: 'connector';
};

export interface PropFirmConnector {
  firmId: string;
  /** Whether this build has real credentials + docs. */
  isConfigured(): boolean;
  /** Exchange user consent code / API key setup for this user. */
  beginConsent(userId: string): Promise<{ redirectUrl?: string; status: string }>;
  /** Fetch latest read-only snapshots for accounts the user authorized. */
  listAccounts(userId: string): Promise<ConnectorAccountSnapshot[]>;
}
```

## Server module layout (proposed)
```
prop-connectors/
  types.ts
  registry.ts          # firm_id → connector instance
  mfp.ts               # stub until docs + credentials
  hypernova.ts         # stub until docs + credentials
  manual.ts            # user-entered labels only (no balances claimed as live)
```

## Explicitly forbidden
- Storing firm passwords or session cookies from browser logins
- Headless browser scraping of firm dashboards
- Claiming "verified payout" without a provider field that means that
- Mixing sample metrics into live aggregates without `source: sample` labels
