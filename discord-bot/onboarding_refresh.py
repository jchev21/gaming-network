"""One-time, owner-requested cleanup of legacy XYZ.HUB rules/onboarding posts.

Keeps native Discord Rules Screening untouched. Only the exact existing channel IDs
are ever used; no channels or roles are created. Sends new content BEFORE
removing unmistakable earlier owner/bot rules posts.
"""
from __future__ import annotations
import json
import os
from pathlib import Path

import discord

from onboarding_roles import AcceptRulesView, RULES_ROLE_NAME, screening_enabled
from community_onboarding import validate_oauth_entry

GUILD_ID = 1566290427366080612
CHANNELS = {
    "rules": 1568085615722111117,
    "start-here": 1568331098239537274,
    "verify-x": 1568423342283825253,
}
MARKER = "XYZ.HUB:ONBOARDING-2026-11-08:"
GUIDE_URL = "https://gaming-network-web-production.up.railway.app/onboarding"
ACCOUNT_URL = "https://gaming-network-web-production.up.railway.app/account"
X_START_URL = "https://x-game-intake-production.up.railway.app/auth/x/start?next=%2Fauth%2Fdiscord%2Fstart"

RULES = [
    "🤝 Respect everyone. No harassment, bullying, threats, hate speech or discriminatory conduct.",
    "🛡️ No scams, phishing, impersonation, unauthorized advertising, spam or unsolicited promotional DMs.",
    "🎮 Fair play only. No cheating, exploit abuse, stolen accounts, manipulated results or alternate-account entry abuse.",
    "🔐 Protect privacy: never share passwords, tokens, private game lobby codes, redemption codes or another member's personal information.",
    "🏆 Follow each event's official eligibility, age, regional, sponsor and platform rules. An entry never guarantees a prize.",
    "🎟️ Giveaways, points, raffles and promotions must be approved and handled only through official channels; no resale, duplication or sharing of single-use reward codes.",
    "💸 Cash rewards, funded challenges and tournaments are available only when explicitly approved and posted with complete terms; previews are not live offers.",
    "📉 Trading discussion and Academy content are educational, not financial advice. No promises of returns or pressure to share accounts.",
    "📣 Only authorized staff/bots may represent XYZ.HUB or partner firms, host official giveaways or claim a sponsorship.",
    "🚨 Report abuse privately to moderators, follow staff direction and comply with Discord, X and game-publisher terms.",
]
EVENT_MARKER = "ONBOARDING_REPLACE_V1"

def _is_old(message, name, *, owner_id, bot_id):
    if message.author.id not in {bot_id, owner_id}:
        return False
    if any((e.footer and e.footer.text or "").startswith(MARKER) for e in message.embeds):
        return False
    content = (message.content or "").casefold()
    titles = " ".join((e.title or "") for e in message.embeds).casefold()
    if name == "rules":
        return any(x in titles for x in ("community rules", "server rules", "xyz.hub rules", "gaming network rules")) or (
            ("rules" in content or "respectful" in content) and
            any(x in content for x in ("harassment", "spam", "giveaway", "screening", "phishing"))
        )
    if name == "verify-x":
        return any(x in titles for x in ("verify x", "x verification", "connect x")) or (
            "x" in content and any(x in content for x in ("x login", "x sign-in", "connect x", "x + discord", "link discord"))
        )
    if name == "start-here":
        return any(x in titles for x in ("member onboarding", "start here", "join xyz.hub")) or (
            "rules" in content and "verify-x" in content and "discord" in content
        )
    return False

def _our_marker(message, name, *, bot_id):
    return (
        message.author.id == bot_id and
        any((e.footer and e.footer.text) == MARKER + name for e in message.embeds)
    )

def _embed(name):
    if name == "rules":
        e = discord.Embed(
            title="📜 XYZ.HUB | Official Community Rules",
            description=(
                "Welcome to XYZ.HUB, where gaming, competitions, education and community come together.\n\n"
                + "\n\n".join(RULES)
                + "\n\n**Step 1:** Accept Discord's official Rules Screening when prompted.\n"
                  "**Step 2:** Select **I've accepted — Continue** below. The bot verifies your real Discord screening status.\n"
                  "**Step 3:** Continue through X + Discord OAuth verification. The bot can check Rules Accepted, but Member-role grants remain disabled until real-account acceptance tests.\n\n"
                  "✅ This message complements Discord's native Rules Screening. It does not replace it."
            ),
            color=discord.Color(0xA78BFA),
        )
    elif name == "verify-x":
        e = discord.Embed(
            title="𝕏 XYZ.HUB | Connect X",
            description=(
                "✅ **First accept the rules** in Discord and receive your Rules Accepted role.\n\n"
                "**Connect your X identity:** use the button below to open the official X sign-in. "
                "Only authorize the real X page—never send a password, one-time code or cookie to a bot.\n\n"
                "**Next:** the X → Discord verification flow can confirm identities and check Rules Accepted. Automatic Member access is still disabled. "
                "X sign-in by itself does not unlock protected roles or prize redemption.\n\n"
                "🌐 The website onboarding guide explains the current steps and reports X availability."
            ),
            color=discord.Color(0xA78BFA),
        )
    else:
        e = discord.Embed(
            title="✨ WELCOME TO XYZ.HUB | Start Here",
            description=(
                "🎮 **Gaming • Competitions • Giveaways • Academy • Trading • Affiliates • Prop Firms**\n\n"
                "**1. 📜 Accept the rules:** visit <#1568085615722111117>, complete Discord Rules Screening, "
                "then press the **I've accepted — Continue** button.\n"
                "**2. 𝕏 Connect X:** after your Rules Accepted role is confirmed, open <#1568423342283825253>.\n"
                "**3. 🌐 Explore the website:** visit the onboarding guide for verified steps. "
                "Website account registration is available for testing; email confirmation may be required.\n"
                "**4. 📡 Explore:** browse the Coming Soon videos, games, Academy and Hub Command Center.\n\n"
                "🔒 Never share personal sign-in codes. Demo rewards are not active prizes."
            ),
            color=discord.Color(0xA78BFA),
        )
    e.set_footer(text=MARKER + name)
    return e

def _view(name):
    if name == "rules":
        return AcceptRulesView()
    v = discord.ui.View(timeout=None)
    if name == "verify-x":
        v.add_item(discord.ui.Button(label="Connect X + Discord · official sign-in", url=X_START_URL))
    v.add_item(discord.ui.Button(label="Create XYZ.HUB account", url=ACCOUNT_URL))
    v.add_item(discord.ui.Button(label="Website onboarding guide", url=GUIDE_URL))
    return v

async def refresh_existing(guild, data_dir, *, force=False):
    """Perform safe one-time cleanup. Returns operator summary; no global guild changes."""
    if not guild or guild.id != GUILD_ID:
        return {"status": "blocked", "reason": "wrong guild"}
    if not screening_enabled(guild):
        return {"status": "blocked", "reason": "native Rules Screening disabled"}
    if not validate_oauth_entry():
        return {"status": "blocked", "reason": "X OAuth URL not verified"}
    categories = [c for c in guild.categories if c.name.casefold() == "start here"]
    if len(categories) != 1:
        return {"status": "blocked", "reason": "ambiguous Start Here category"}

    paths = Path(data_dir)
    state = paths / "onboarding_replaced_v3.json"
    if state.is_file() and not force:
        return {"status": "already_applied"}
    if guild.me is None:
        return {"status": "blocked", "reason": "bot guild member unavailable"}
    if not any(r.name == RULES_ROLE_NAME for r in guild.roles):
        return {"status": "blocked", "reason": "Rules Accepted role missing"}
    channels = {}
    for name, cid in CHANNELS.items():
        ch = guild.get_channel(cid)
        if not isinstance(ch, discord.TextChannel) or ch.category_id != categories[0].id or ch.name != name:
            return {"status": "blocked", "reason": f"{name} missing, renamed or moved"}
        p = ch.permissions_for(guild.me)
        if not (p.view_channel and p.send_messages and p.embed_links and p.read_message_history):
            return {"status": "blocked", "reason": f"bot cannot publish in {name}"}
        channels[name] = ch

    results = {"status": "complete", "new_messages": {}, "deleted_legacy": {}, "preserved": {}, "errors": []}
    bot_id, owner_id = guild.me.id, guild.owner_id
    for name, ch in channels.items():
        recent = [m async for m in ch.history(limit=150)]
        current = [m for m in recent if _our_marker(m, name, bot_id=bot_id)]
        if current:
            primary = current[0]
            # Always refresh content, never wipe unrelated history.
            await primary.edit(embed=_embed(name), view=_view(name), allowed_mentions=discord.AllowedMentions.none())
        else:
            primary = await ch.send(embed=_embed(name), view=_view(name),
                                    allowed_mentions=discord.AllowedMentions.none())
        results["new_messages"][name] = primary.id
        # Clean unmistakable old owner/bot rules or onboarding posts only, after the new one is confirmed.
        removed, preserved = [], []
        for old in recent:
            if old.id == primary.id:
                continue
            if _is_old(old, name, owner_id=owner_id, bot_id=bot_id) or _our_marker(old, name, bot_id=bot_id):
                try:
                    await old.delete()  # discord.Message.delete does not accept an audit-log reason
                    removed.append(old.id)
                except (discord.Forbidden, discord.HTTPException):
                    results["errors"].append(f"Could not remove legacy {name} message {old.id}")
            else:
                preserved.append(old.id)
        results["deleted_legacy"][name] = removed
        results["preserved"][name] = len(preserved)

    state.parent.mkdir(parents=True, exist_ok=True)
    temp = state.with_suffix(".json.tmp")
    temp.write_text(json.dumps(results, indent=2), encoding="utf-8")
    os.replace(temp, state)
    return results

async def run_once(bot, data_dir):
    await bot.wait_until_ready()
    try:
        guild = bot.get_guild(GUILD_ID)
        result = await refresh_existing(guild, data_dir)
        print("XYZ_ONBOARDING_MIGRATION", json.dumps(result))
    except Exception as e:
        print("XYZ_ONBOARDING_MIGRATION_FAILED", type(e).__name__, str(e)[:180])
