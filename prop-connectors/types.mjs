/**
 * Batch 5 — Prop firm connector type contracts (JSDoc / runtime helpers).
 * No live credentials. No scraping.
 */

export const CONNECTOR_STATUSES = Object.freeze([
  'unavailable', 'planned', 'beta', 'live',
]);

export const PAYOUT_STATUSES = Object.freeze([
  'unknown', 'not_eligible', 'eligible', 'pending', 'paid', 'rejected',
]);

export const DISPUTE_CATEGORIES = Object.freeze([
  'nonpayment', 'payout_delay', 'terms_change', 'support', 'other',
]);

/** @typedef {{
 *   external_account_ref: string,
 *   currency: string,
 *   equity: number | null,
 *   balance: number | null,
 *   drawdown_pct: number | null,
 *   program_size_nominal: number | null,
 *   payout_eligible: boolean | null,
 *   payout_status: string | null,
 *   risk_flags: string[],
 *   as_of: string,
 *   source: 'connector' | 'manual' | 'sample',
 * }} ConnectorAccountSnapshot */

export function emptySnapshot(ref, currency = 'USD') {
  return {
    external_account_ref: String(ref || ''),
    currency,
    equity: null,
    balance: null,
    drawdown_pct: null,
    program_size_nominal: null,
    payout_eligible: null,
    payout_status: 'unknown',
    risk_flags: [],
    as_of: new Date().toISOString(),
    source: 'connector',
  };
}

export function assertNoSecrets(obj) {
  const bad = ['password', 'secret', 'api_key', 'apikey', 'token', 'cookie', 'session'];
  const json = JSON.stringify(obj || {}).toLowerCase();
  for (const b of bad) {
    if (json.includes(`"${b}"`)) {
      throw new Error(`Forbidden field pattern in connector payload: ${b}`);
    }
  }
}
