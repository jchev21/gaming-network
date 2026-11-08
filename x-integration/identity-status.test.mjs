import assert from 'node:assert/strict';
import { authProviderIds, createIdentityStatusHttp } from './identity-status.mjs';

const origin = 'https://gaming-network-web-production.up.railway.app';
const cfg = {
  GN_IDENTITY_STATUS_ENABLED: 'true',
  SUPABASE_URL: 'https://ekxeuyjkquqyglkvdjqr.supabase.co',
  SUPABASE_PUBLISHABLE_KEY: 'sb_publishable_test_only',
};
const VALID_USER_ID = 'a15f2e92-9597-4cfe-985d-a6be9a456193';
const AUTH = 'Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhIn0.signature';
const goodUser = { id: VALID_USER_ID, identities: [
  { provider: 'discord', identity_data: { sub: '1566290427366080612' } },
  { provider: 'x', identity_data: { sub: '1234567890' } },
  { provider: 'google', identity_data: { sub: 'google-user-123' } },
] };
function res() {
  return { status: 0, headers: {}, body: null,
    writeHead(status, headers) { this.status = status; this.headers = headers; },
    end(text) { this.body = JSON.parse(text); } };
}
async function call(bridge, { path = '/api/identity/linked-status', method = 'GET',
  authorization = AUTH, sentOrigin = origin, ip = '127.0.0.1' } = {}) {
  const req = { method, socket: { remoteAddress: ip }, headers: { authorization, origin: sentOrigin } };
  const response = res();
  const handled = await bridge.handle(req, response, new URL('https://x-game-intake-production.up.railway.app' + path));
  return { handled, ...response };
}
const tests = [];
function test(name, task) { tests.push({ name, task }); }

test('default off reveals nothing and cannot run verifier', async () => {
  let calls = 0;
  const bridge = createIdentityStatusHttp({ env: {}, fetchImpl: async () => { calls++; throw Error('called'); } });
  const out = await call(bridge);
  assert.equal(bridge.enabled, false);
  assert.equal(out.status, 503);
  assert.equal(out.headers['access-control-allow-origin'], undefined);
  assert.equal(calls, 0);
});
test('verified provider IDs only; no arbitrary names or metadata', async () => {
  assert.deepEqual(authProviderIds(goodUser), { discord: true, x: true, google: true });
  assert.deepEqual(authProviderIds({ id: VALID_USER_ID, identities: [
    { provider: 'discord', identity_data: { sub: 'not-a-discord-id' } },
    { provider: 'x', identity_data: { sub: '@xyzhub' } },
    { provider: 'google', identity_data: {} },
  ], user_metadata: { discord_id: '1566290427366080612', x_id: '2222' } }),
  { discord: false, x: false, google: false });
});
test('valid JWT and verified Auth result emit only booleans, never IDs', async () => {
  let fetches = [];
  const bridge = createIdentityStatusHttp({ env: cfg, fetchImpl: async (url, init) => {
    fetches.push({ url, init });
    return { ok: true, json: async () => goodUser };
  }});
  const out = await call(bridge);
  assert.equal(out.handled, true);
  assert.equal(out.status, 200);
  assert.deepEqual(out.body.providers, { discord: true, x: true, google: true });
  assert.equal(out.body.hub_member_eligible, false);
  assert.equal(out.body.role_grant_performed, false);
  assert.equal(out.body.discord_rules, 'not_checked');
  assert.equal(JSON.stringify(out.body).includes(VALID_USER_ID), false);
  assert.equal(JSON.stringify(out.body).includes('1234567890'), false);
  assert.equal(fetches[0].url, cfg.SUPABASE_URL + '/auth/v1/user');
  assert.equal(fetches[0].init.headers.apikey, cfg.SUPABASE_PUBLISHABLE_KEY);
});
test('malformed JWT rejects before fetch', async () => {
  let calls = 0;
  const bridge = createIdentityStatusHttp({ env: cfg, fetchImpl: async () => { calls++; } });
  const out = await call(bridge, { authorization: 'Bearer not-a-jwt' });
  assert.equal(out.status, 401);
  assert.equal(calls, 0);
});
test('untrusted origin blocked with no permissive CORS', async () => {
  const bridge = createIdentityStatusHttp({ env: cfg, fetchImpl: async () => { throw Error('unexpected'); } });
  const out = await call(bridge, { sentOrigin: 'https://evil.example' });
  assert.equal(out.status, 403);
  assert.equal(out.headers['access-control-allow-origin'], undefined);
});
test('CORS preflight supports only the exact website origin', async () => {
  const bridge = createIdentityStatusHttp({ env: cfg });
  assert.equal((await call(bridge, { method: 'OPTIONS' })).status, 200);
  const blocked = await call(bridge, { method: 'OPTIONS', sentOrigin: '' });
  assert.equal(blocked.status, 403);
});
test('upstream denied and outage fail closed without details', async () => {
  const blocked = createIdentityStatusHttp({ env: cfg, fetchImpl: async () => ({ ok: false, status: 401 }) });
  const a = await call(blocked);
  assert.equal(a.status, 401);
  const outage = createIdentityStatusHttp({ env: cfg, fetchImpl: async () => { throw Error('secret-internal-upstream'); } });
  const b = await call(outage);
  assert.equal(b.status, 503);
  assert.equal(JSON.stringify(b.body).includes('secret-internal-upstream'), false);
});
test('invalid Auth response and ambiguous duplicate identities fail closed', async () => {
  const bad = createIdentityStatusHttp({ env: cfg, fetchImpl: async () => ({ ok: true, json: async () => ({ id: 'not-a-uuid' }) }) });
  assert.equal((await call(bad)).status, 503);
  const ambiguous = createIdentityStatusHttp({ env: cfg, fetchImpl: async () => ({ ok: true, json: async () => ({
    id: VALID_USER_ID, identities: [
      { provider: 'discord', identity_data: { sub: '1566290427366080612' } },
      { provider: 'discord', identity_data: { sub: '1566290427366080613' } },
    ],
  }) }) });
  const c = await call(ambiguous);
  assert.equal(c.body.providers.discord, false);
});
test('rate limited and unrelated routes bypassed', async () => {
  let clock = 1700000000000;
  const bridge = createIdentityStatusHttp({ env: cfg, now: () => clock, fetchImpl: async () => ({ ok: true, json: async () => goodUser }) });
  for (let i = 0; i < 20; i++) assert.equal((await call(bridge)).status, 200);
  assert.equal((await call(bridge)).status, 429);
  clock += 60001;
  assert.equal((await call(bridge)).status, 200);
  assert.equal((await call(bridge, { path: '/api/game' })).handled, false);
});

for (const {name,task} of tests) {
  try { await task(); console.log('ok - ' + name); }
  catch(e) { console.error('FAIL - ' + name); throw e; }
}
console.log('Identity status security tests: ' + tests.length + ' passed');
