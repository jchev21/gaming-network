/** Private signed read-only Hub Member check; X cookie is the ONLY actor source.
 * No extra Discord OAuth, no bot token, no role modifications.
 */
import crypto from 'node:crypto';

const TARGET_GUILD_ID = '1566290427366080612';
const SNOWFLAKE = /^[0-9]{15,24}$/;
const X_ID = /^[0-9]{1,24}$/;

function deny(code, status = 403) {
  return Object.assign(new Error(code), { code, status });
}

export function statusSignature(secret, timestamp, nonce, xId, guildId, roleId) {
  const payload = [timestamp, nonce, 'member-status-v1', xId, guildId, roleId].join('\n');
  return crypto.createHmac('sha256', secret).update(payload).digest('hex');
}

export function createMemberStatusClient({ auth, env = process.env, fetchImpl = fetch,
  now = Date.now } = {}) {
  if (env.GN_DISCORD_MEMBER_GATE_ENABLED !== 'true')
    return { enabled: false, reason: 'off', requireMember: async () => { throw deny('GATE_DISABLED', 503); },
      checkRole: async () => { throw deny('GATE_DISABLED', 503); } };
  const secret = String(env.GN_MEMBER_GRANT_HMAC_SECRET || '');
  const roleId = String(env.DISCORD_MEMBER_ROLE_ID || '');
  const grantUrl = String(env.GN_MEMBER_GRANT_URL || '');
  const url = new URL(grantUrl);
  if (secret.length < 32 || !SNOWFLAKE.test(roleId) ||
      url.protocol !== 'http:' || url.port !== '8787' ||
      !url.hostname.endsWith('.railway.internal') ||
      url.pathname !== '/internal/member-grant' || url.search || url.hash ||
      !auth || typeof auth.authenticated !== 'function') {
    throw Error('Hub Member gate configured incorrectly; denying game access');
  }
  url.pathname = '/internal/member-status';

  async function requireMember(req) {
    const actor = auth.authenticated(req);
    const xId = String(actor?.id || '');
    if (!X_ID.test(xId)) throw deny('X_SIGN_IN_REQUIRED', 401);
    return checkRole(xId, roleId);
  }
  // Signed live lookup of one role for one X user. 403 = definitive denial;
  // anything else (network, 5xx, malformed) = unavailable. Never returns Discord IDs.
  async function checkRole(xId, checkedRoleId) {
    xId = String(xId || '');
    checkedRoleId = String(checkedRoleId || '');
    if (!X_ID.test(xId) || !SNOWFLAKE.test(checkedRoleId)) throw deny('MEMBER_CHECK_UNAVAILABLE', 503);
    const timestamp = String(Math.floor(now() / 1000));
    const nonce = crypto.randomBytes(24).toString('base64url');
    const signature = statusSignature(secret, timestamp, nonce, xId, TARGET_GUILD_ID, checkedRoleId);
    let response;
    try {
      response = await fetchImpl(url.toString(), {
        method: 'POST', redirect: 'error',
        headers: {
          'content-type': 'application/json',
          'X-GN-Timestamp': timestamp, 'X-GN-Nonce': nonce, 'X-GN-Signature': signature,
        },
        body: JSON.stringify({ x_user_id: xId, guild_id: TARGET_GUILD_ID, role_id: checkedRoleId }),
        signal: AbortSignal.timeout(8000),
      });
    } catch {
      throw deny('MEMBER_CHECK_UNAVAILABLE', 503);
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.authorized !== true) {
      if (response.status === 403)
        throw deny('HUB_MEMBER_ROLE_REQUIRED', 403);
      throw deny('MEMBER_CHECK_UNAVAILABLE', 503);
    }
    return { xUserId: xId, member: true };
  }
  return { enabled: true, reason: 'live_role_check', requireMember, checkRole, memberRoleId: roleId };
}
