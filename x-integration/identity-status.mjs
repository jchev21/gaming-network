/** XYZ.HUB cross-service identity status, NO role grants.
 * Only Supabase Auth can attest providers. Never trust arbitrary user metadata,
 * usernames or X-intake cookies as a website-account identity claim.
 */
const WEB_ORIGIN = 'https://gaming-network-web-production.up.railway.app';
const AUTH_ORIGIN = 'https://ekxeuyjkquqyglkvdjqr.supabase.co';
const JWT = /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const SNOWFLAKE = /^[0-9]{15,24}$/;
const X_ID = /^[0-9]{1,24}$/;

export function authProviderIds(user) {
  if (!user || !UUID.test(String(user.id || '')) || !Array.isArray(user.identities)) {
    return { discord: false, x: false, google: false };
  }
  const kinds = { discord: new Set(), x: new Set(), google: new Set() };
  for (const identity of user.identities) {
    if (!identity || typeof identity !== 'object') continue;
    const provider = identity.provider;
    if (!Object.prototype.hasOwnProperty.call(kinds, provider)) continue;
    // Supabase Auth's verified identity_data.sub, NOT the identity table UUID,
    // mutable user_metadata or a user-supplied handle.
    const sub = identity.identity_data?.sub;
    if (typeof sub !== 'string') continue;
    if (provider === 'discord' && !SNOWFLAKE.test(sub)) continue;
    if (provider === 'x' && !X_ID.test(sub)) continue;
    if (provider === 'google' && (!sub || sub.length > 256)) continue;
    kinds[provider].add(sub);
  }
  return {
    discord: kinds.discord.size === 1,
    x: kinds.x.size === 1,
    google: kinds.google.size === 1,
  };
}

function reply(res, status, data, origin = '') {
  const headers = {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
    'pragma': 'no-cache',
    'x-content-type-options': 'nosniff',
    'x-frame-options': 'DENY',
    'referrer-policy': 'no-referrer',
    'vary': 'Origin',
    'content-security-policy': "default-src 'none'; frame-ancestors 'none'",
  };
  if (origin === WEB_ORIGIN) {
    headers['access-control-allow-origin'] = WEB_ORIGIN;
    headers['access-control-allow-methods'] = 'GET, OPTIONS';
    headers['access-control-allow-headers'] = 'Authorization';
    headers['access-control-max-age'] = '300';
  }
  res.writeHead(status, headers);
  res.end(JSON.stringify(data));
}

export function createIdentityStatusHttp({ env = process.env, fetchImpl = fetch, now = Date.now } = {}) {
  const enabled = env.GN_IDENTITY_STATUS_ENABLED === 'true'
    && env.SUPABASE_URL === AUTH_ORIGIN
    && typeof env.SUPABASE_PUBLISHABLE_KEY === 'string'
    && env.SUPABASE_PUBLISHABLE_KEY.startsWith('sb_publishable_');
  const requestTimes = new Map();
  function rateOk(req) {
    const ip = String(req.socket?.remoteAddress || 'unknown').slice(0, 128);
    const t = now();
    const recent = (requestTimes.get(ip) || []).filter(n => t - n < 60_000);
    if (recent.length >= 20) return false;
    recent.push(t);
    requestTimes.set(ip, recent);
    if (requestTimes.size > 2000) {
      for (const [k, v] of requestTimes) {
        if (v[v.length - 1] < t - 60_000) requestTimes.delete(k);
      }
    }
    return true;
  }
  return {
    enabled,
    async handle(req, res, url) {
      if (url.pathname !== '/api/identity/linked-status') return false;
      const origin = String(req.headers?.origin || '');
      if (!enabled) {
        reply(res, 503, { error: 'IDENTITY_STATUS_DISABLED' });
        return true;
      }
      if (origin && origin !== WEB_ORIGIN) {
        reply(res, 403, { error: 'ORIGIN_DENIED' });
        return true;
      }
      if (req.method === 'OPTIONS') {
        reply(res, origin === WEB_ORIGIN ? 200 : 403,
          origin === WEB_ORIGIN ? { ok: true } : { error: 'ORIGIN_REQUIRED' }, origin);
        return true;
      }
      if (req.method !== 'GET') {
        reply(res, 405, { error: 'METHOD_NOT_ALLOWED' }, origin);
        return true;
      }
      if (!rateOk(req)) {
        reply(res, 429, { error: 'RATE_LIMITED' }, origin);
        return true;
      }
      const authorization = String(req.headers?.authorization || '');
      const match = authorization.match(/^Bearer ([^\s]+)$/);
      if (!match || match[1].length > 5000 || !JWT.test(match[1])) {
        reply(res, 401, { error: 'UNAUTHENTICATED' }, origin);
        return true;
      }
      let upstream;
      try {
        upstream = await fetchImpl(AUTH_ORIGIN + '/auth/v1/user', {
          method: 'GET',
          headers: {
            apikey: env.SUPABASE_PUBLISHABLE_KEY,
            authorization: 'Bearer ' + match[1],
          },
          signal: AbortSignal.timeout(8000),
          redirect: 'error',
        });
      } catch {
        reply(res, 503, { error: 'AUTH_PROVIDER_UNAVAILABLE' }, origin);
        return true;
      }
      if (!upstream.ok) {
        reply(res, upstream.status === 401 || upstream.status === 403 ? 401 : 503,
          { error: upstream.status === 401 || upstream.status === 403
            ? 'UNAUTHENTICATED' : 'AUTH_PROVIDER_UNAVAILABLE' }, origin);
        return true;
      }
      let user;
      try { user = await upstream.json(); } catch {
        reply(res, 503, { error: 'INVALID_AUTH_RESPONSE' }, origin);
        return true;
      }
      if (!UUID.test(String(user?.id || ''))) {
        reply(res, 503, { error: 'INVALID_AUTH_RESPONSE' }, origin);
        return true;
      }
      const providers = authProviderIds(user);
      reply(res, 200, {
        ok: true,
        authenticated: true,
        providers,
        website_identity_verified: true,
        hub_member_eligible: false, // Never imply Discord Rules Accepted is checked here.
        discord_rules: 'not_checked',
        role_grant_performed: false,
        note: 'Provider link status only. Discord guild rules and role safety require separate verification.',
      }, origin);
      return true;
    },
  };
}
