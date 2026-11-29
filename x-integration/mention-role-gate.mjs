/** Creation-time role gate for games that originate from an X mention.
 * The mention author's X user ID must be linked to a verified Discord user in
 * the configured guild who currently holds BOTH Discord Member and Affiliate.
 * Fails closed: unconfigured, unavailable, ambiguous or unlinked all reject.
 * The Affiliate role ID is only ever taken from trusted config
 * (AFFILIATE_ROLE_ID / DISCORD_AFFILIATE_ROLE_ID), never inferred from other roles.
 */
const SNOWFLAKE = /^[0-9]{15,24}$/;
const deny = (code, status) => Object.assign(new Error(code), { code, status });

export function resolveAffiliateRoleId(env = process.env) {
  const ids = [env.AFFILIATE_ROLE_ID, env.DISCORD_AFFILIATE_ROLE_ID]
    .map(v => String(v || '').trim()).filter(Boolean);
  if (ids.length === 0 || new Set(ids).size !== 1 || !SNOWFLAKE.test(ids[0])) return null;
  return ids[0];
}

export function createMentionRoleGate({ statusClient, env = process.env } = {}) {
  const configuredAffiliate = resolveAffiliateRoleId(env);
  const conflicting = [env.AFFILIATE_ROLE_ID, env.DISCORD_AFFILIATE_ROLE_ID].some(v => String(v || '').trim()) &&
    !configuredAffiliate;
  const memberRoleId = String(statusClient?.memberRoleId || '');
  const enabled = !!(statusClient?.enabled && !conflicting && SNOWFLAKE.test(memberRoleId) &&
    configuredAffiliate !== memberRoleId);
  let resolved = null; // cached only after a successful, unambiguous resolution
  async function affiliateRoleId() {
    if (resolved) return resolved;
    // Without a local ID, ask the bot (trusted bot config or exact unique "Affiliate" role).
    const map = await statusClient.fetchRoleMap?.();
    if (!map || map.memberRoleId !== memberRoleId || !SNOWFLAKE.test(map.affiliateRoleId) ||
        map.affiliateRoleId === memberRoleId) return null;
    if (configuredAffiliate && configuredAffiliate !== map.affiliateRoleId) return null; // disagreement = ambiguous
    resolved = map.affiliateRoleId;
    return resolved;
  }
  async function authorize(xUserId) {
    if (!enabled) throw deny('MENTION_ROLE_GATE_UNAVAILABLE', 503);
    if (!/^\d{1,24}$/.test(String(xUserId || ''))) throw deny('MENTION_AUTHOR_INVALID', 403);
    const affiliate = configuredAffiliate && !statusClient.fetchRoleMap ? configuredAffiliate : await affiliateRoleId();
    if (!affiliate) throw deny('MENTION_ROLE_CHECK_UNAVAILABLE', 503);
    for (const [roleId, code] of [[memberRoleId, 'HUB_MEMBER_ROLE_REQUIRED'],
                                  [affiliate, 'AFFILIATE_ROLE_REQUIRED']]) {
      let result;
      try { result = await statusClient.checkRole(String(xUserId), roleId); }
      catch (e) {
        // Only a definitive role denial is reported as such; everything else is unavailable.
        if (e?.code === 'HUB_MEMBER_ROLE_REQUIRED') throw deny(code, 403);
        throw deny('MENTION_ROLE_CHECK_UNAVAILABLE', 503);
      }
      if (!result || result.member !== true) throw deny('MENTION_ROLE_CHECK_UNAVAILABLE', 503);
    }
    return { xUserId: String(xUserId), member: true, affiliate: true };
  }
  return { enabled, authorize };
}
