/**
 * Batch 3 — Discord announcement outbox for X-verified lobbies.
 *
 * Security contract (issue #97):
 * - Only posts to explicitly allowlisted channel webhooks or bot endpoints.
 * - Never includes private join instructions, X user IDs, or secrets.
 * - Idempotent outbox with durable receipts; safe to retry.
 * - X paid mention polling remains disabled until explicit budget approval.
 * - Does not grant roles or touch Member paths.
 */
import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';

const EVENT_TYPES = Object.freeze([
  'lobby.created',
  'lobby.ready',
  'lobby.cancelled',
  'lobby.closed',
  'lobby.winners',
]);

function sha(s) {
  return crypto.createHash('sha256').update(String(s)).digest('hex');
}

/** Public-safe snapshot of a lobby for Discord. */
export function sanitizeLobbyForDiscord(game, publicOrigin) {
  if (!game || typeof game !== 'object') return null;
  const origin = String(publicOrigin || '').replace(/\/+$/, '');
  return {
    id: String(game.id || '').slice(0, 64),
    title: String(game.title || 'Game').slice(0, 80),
    game: String(game.game || '').slice(0, 40),
    platform: String(game.platform || '').slice(0, 24),
    mode: String(game.mode || '').slice(0, 16),
    seats: Number(game.seats) || 0,
    status: String(game.status || '').slice(0, 24),
    entryCount: Number(game.entryCount ?? game.entries?.length ?? 0),
    confirmedCount: Number(game.confirmedCount ?? 0),
    lobbyUrl: origin ? `${origin}/lobby?id=${encodeURIComponent(game.id)}` : null,
    // Never: X IDs, join secrets, private instructions, tokens
  };
}

export function buildDiscordEmbed(eventType, snapshot) {
  if (!snapshot) return null;
  const colors = {
    'lobby.created': 0xA78BFA,
    'lobby.ready': 0x22C55E,
    'lobby.cancelled': 0xEF4444,
    'lobby.closed': 0x6B7280,
    'lobby.winners': 0xF59E0B,
  };
  const titles = {
    'lobby.created': '🎮 New game lobby open',
    'lobby.ready': '✅ Seats confirmed',
    'lobby.cancelled': '🚫 Lobby cancelled',
    'lobby.closed': '⏹️ Signup closed',
    'lobby.winners': '🏆 Winners selected',
  };
  const embed = {
    title: titles[eventType] || 'XYZ.HUB Game Update',
    color: colors[eventType] ?? 0xA78BFA,
    fields: [
      { name: 'Title', value: snapshot.title || '—', inline: true },
      { name: 'Game', value: snapshot.game || '—', inline: true },
      { name: 'Mode', value: snapshot.mode || '—', inline: true },
      { name: 'Platform', value: snapshot.platform || '—', inline: true },
      { name: 'Status', value: snapshot.status || '—', inline: true },
      {
        name: 'Entries',
        value: `${snapshot.entryCount}${snapshot.seats ? ` / ${snapshot.seats}` : ''}`,
        inline: true,
      },
    ],
    footer: { text: 'XYZ.HUB · X-verified lobbies · no private codes in chat' },
  };
  if (snapshot.lobbyUrl) {
    embed.url = snapshot.lobbyUrl;
    embed.description = `[Open lobby](${snapshot.lobbyUrl})`;
  }
  return embed;
}

/**
 * Durable outbox. Events are written before Discord delivery and marked delivered
 * only after a successful webhook response (or explicit skip).
 */
export async function createAnnounceOutbox({
  dataDir = './runtime',
  webhookUrl = process.env.DISCORD_GAMES_WEBHOOK_URL || '',
  enabled = process.env.DISCORD_ANNOUNCE_ENABLED === 'true',
  publicOrigin = process.env.X_PUBLIC_ORIGIN || '',
  fetchImpl = fetch,
  now = Date.now,
} = {}) {
  const file = path.join(dataDir, 'discord-announce-outbox.json');
  let db = { events: {}, delivered: {} };
  try {
    db = JSON.parse(await fs.readFile(file, 'utf8'));
    db.events ||= {};
    db.delivered ||= {};
  } catch (e) {
    if (e.code !== 'ENOENT') throw e;
  }

  async function persist() {
    await fs.mkdir(path.dirname(file), { recursive: true });
    await fs.writeFile(file + '.tmp', JSON.stringify(db), { mode: 0o600 });
    await fs.rename(file + '.tmp', file);
  }

  function eventKey(type, lobbyId, extra = '') {
    return sha(`${type}:${lobbyId}:${extra}`);
  }

  /**
   * Queue a lifecycle event. Idempotent for the same type+lobbyId+phase.
   * Returns { queued, key, delivered? }.
   */
  async function enqueue(eventType, game, phase = '') {
    if (!EVENT_TYPES.includes(eventType)) {
      return { queued: false, reason: 'UNKNOWN_EVENT' };
    }
    const snapshot = sanitizeLobbyForDiscord(game, publicOrigin);
    if (!snapshot?.id) return { queued: false, reason: 'INVALID_LOBBY' };

    const key = eventKey(eventType, snapshot.id, phase);
    if (db.delivered[key] || db.events[key]) {
      return { queued: false, reason: 'ALREADY_QUEUED', key };
    }

    db.events[key] = {
      type: eventType,
      lobbyId: snapshot.id,
      snapshot,
      createdAt: now(),
      attempts: 0,
    };
    await persist();

    if (!enabled || !webhookUrl || !/^https:\/\/discord(?:app)?\.com\/api\/webhooks\//.test(webhookUrl)) {
      // Queue for later; do not call Discord.
      return { queued: true, key, delivered: false, reason: enabled ? 'WEBHOOK_NOT_CONFIGURED' : 'ANNOUNCE_DISABLED' };
    }

    return deliver(key);
  }

  async function deliver(key) {
    const ev = db.events[key];
    if (!ev) return { queued: false, reason: 'NOT_FOUND', key };
    if (db.delivered[key]) return { queued: false, reason: 'ALREADY_DELIVERED', key };

    const embed = buildDiscordEmbed(ev.type, ev.snapshot);
    if (!embed) return { queued: false, reason: 'NO_EMBED', key };

    ev.attempts = (ev.attempts || 0) + 1;
    try {
      const res = await fetchImpl(webhookUrl, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          content: null,
          embeds: [embed],
          allowed_mentions: { parse: [] },
        }),
        signal: AbortSignal.timeout(10_000),
      });
      if (!res.ok) {
        await persist();
        return { queued: true, key, delivered: false, status: res.status };
      }
      db.delivered[key] = { at: now(), attempts: ev.attempts };
      delete db.events[key];
      await persist();
      return { queued: true, key, delivered: true };
    } catch {
      await persist();
      return { queued: true, key, delivered: false, reason: 'NETWORK' };
    }
  }

  /** Flush pending events (for worker / startup). */
  async function flush(limit = 20) {
    const keys = Object.keys(db.events).slice(0, limit);
    const results = [];
    for (const key of keys) results.push(await deliver(key));
    return results;
  }

  return {
    enqueue,
    flush,
    enabled: Boolean(enabled && webhookUrl),
    EVENT_TYPES,
  };
}

/**
 * Rewards interface stub for Perplexity redemption engine.
 * No prizes are credited here. When the real engine is delivered,
 * replace `creditWinners` with the signed S2S call.
 */
export function createRewardsBridge({
  enabled = process.env.REWARDS_BRIDGE_ENABLED === 'true',
  endpoint = process.env.REWARDS_ENGINE_URL || '',
  secret = process.env.REWARDS_ENGINE_HMAC || '',
  fetchImpl = fetch,
  now = Date.now,
} = {}) {
  async function creditWinners({ lobbyId, winnerXIds, gameType }) {
    if (!enabled) {
      return { ok: false, reason: 'REWARDS_BRIDGE_DISABLED' };
    }
    if (!endpoint || !secret) {
      return { ok: false, reason: 'REWARDS_NOT_CONFIGURED' };
    }
    // Placeholder: real implementation will HMAC-sign the payload and call Perplexity.
    const payload = {
      lobby_id: String(lobbyId),
      winners: (winnerXIds || []).map(String).slice(0, 16),
      game: String(gameType || ''),
      ts: now(),
    };
    // Do not send until the engine contract is live.
    return { ok: false, reason: 'ENGINE_NOT_CONNECTED', payload_preview: { lobby_id: payload.lobby_id, winner_count: payload.winners.length } };
  }
  return { creditWinners, enabled };
}
