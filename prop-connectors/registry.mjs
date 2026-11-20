/**
 * Batch 5 — Firm connector registry.
 * All connectors start as planned/unavailable until docs + credentials exist.
 */
import { emptySnapshot, assertNoSecrets } from './types.mjs';

const catalog = [
  {
    id: 'mfp',
    display_name: 'MyFundedPerps',
    connector_status: 'planned',
    supports_read_only: false,
    api_docs_url: null,
    disclosure: 'Not affiliated. Connector not live. Sample metrics only until official API is connected.',
  },
  {
    id: 'hypernova',
    display_name: 'Hypernova',
    connector_status: 'planned',
    supports_read_only: false,
    api_docs_url: null,
    disclosure: 'Not affiliated. Connector not live. Sample metrics only until official API is connected.',
  },
  {
    id: 'sample-a',
    display_name: 'Sample Prop Firm A',
    connector_status: 'unavailable',
    supports_read_only: false,
    api_docs_url: null,
    disclosure: 'Illustrative sample only. Not a real broker or prop firm connection.',
  },
  {
    id: 'sample-b',
    display_name: 'Sample Prop Firm B',
    connector_status: 'unavailable',
    supports_read_only: false,
    api_docs_url: null,
    disclosure: 'Illustrative sample only. Not a real broker or prop firm connection.',
  },
];

export function listFirms() {
  return catalog.map((f) => ({ ...f }));
}

export function getFirm(id) {
  return catalog.find((f) => f.id === id) || null;
}

/** Stub connector: always returns empty / not configured. */
export function createStubConnector(firmId) {
  return {
    firmId,
    isConfigured() {
      return false;
    },
    async beginConsent() {
      return { status: 'not_configured', redirectUrl: undefined };
    },
    async listAccounts() {
      return [];
    },
  };
}

export function getConnector(firmId) {
  const firm = getFirm(firmId);
  if (!firm || firm.connector_status === 'unavailable') {
    return createStubConnector(firmId);
  }
  // Live implementations register here when credentials + docs are ready.
  return createStubConnector(firmId);
}

/** Aggregate only same-currency live/connector rows; never mix sample silently. */
export function aggregateEquity(snapshots) {
  const byCurrency = new Map();
  for (const s of snapshots || []) {
    assertNoSecrets(s);
    if (s.source === 'sample') continue;
    if (s.equity == null || !Number.isFinite(s.equity)) continue;
    const cur = s.currency || 'USD';
    const row = byCurrency.get(cur) || { currency: cur, equity: 0, count: 0, source: 'connector' };
    row.equity += s.equity;
    row.count += 1;
    byCurrency.set(cur, row);
  }
  return [...byCurrency.values()];
}
