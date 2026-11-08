import assert from 'node:assert/strict';
import { sanitizeLobbyForDiscord, buildDiscordEmbed, createAnnounceOutbox } from './discord-announce.mjs';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

function sampleGame() {
  return {
    id: 'abc-123',
    title: 'Friday Fortnite',
    game: 'fortnite',
    platform: 'pc',
    mode: 'first',
    seats: 5,
    status: 'open',
    entryCount: 2,
    confirmedCount: 0,
    entries: [{ xId: '111', name: '@host' }],
  };
}

assert.equal(sanitizeLobbyForDiscord(null), null);
const snap = sanitizeLobbyForDiscord(sampleGame(), 'https://example.com');
assert.equal(snap.id, 'abc-123');
assert.equal(snap.lobbyUrl, 'https://example.com/lobby?id=abc-123');
assert.ok(!('xId' in snap));
assert.ok(!JSON.stringify(snap).includes('111'));

const embed = buildDiscordEmbed('lobby.created', snap);
assert.equal(embed.title.includes('lobby'), true);
assert.equal(embed.color, 0xA78BFA);

const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'announce-'));
const outbox = await createAnnounceOutbox({
  dataDir: dir,
  enabled: false,
  publicOrigin: 'https://example.com',
});
const r1 = await outbox.enqueue('lobby.created', sampleGame());
assert.equal(r1.queued, true);
assert.equal(r1.delivered, false);

const r2 = await outbox.enqueue('lobby.created', sampleGame());
assert.equal(r2.reason, 'ALREADY_QUEUED');

console.log('discord-announce.test: ok');
