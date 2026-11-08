"""Owner-authorized, idempotent XYZ.HUB roles/channel panel bootstrap.

Never grants Member, Hub Member, Affiliate or Prop Firm to a user.
Never edits or deletes unrelated roles/channels. Operates only in the pinned guild,
and only when GN_ROLES_AUTODEPLOY=true. Existing channels must pass a privacy check.
"""
from __future__ import annotations

import asyncio
import os
import discord
from roles_applications import (
    TARGET_GUILD_ID, START_CATEGORY_HINTS, STAFF_CATEGORY_HINTS,
    GET_ROLES_CHANNEL, AFFILIATE_APP_CHANNEL, PROP_APP_CHANNEL,
    HUB_MEMBER_ROLE_NAME, AFFILIATE_ROLE_NAME, PROP_FIRM_ROLE_NAME,
    _find_category, _find_text, private_queue_safe, _panel_embed, MARKER,
    GetYourRolesView, roles_audit,
)
from onboarding_roles import (
    RULES_ROLE_NAME, roles_named, get_unique_role,
    dangerous_member_role, screening_enabled,
)


def _duplicates(guild, name):
    return len(roles_named(guild, name)) > 1


async def reconcile_roles_once(bot, store):
    """Reconcile only the requested XYZ.HUB membership panel and private queues."""
    if os.getenv("GN_ROLES_AUTODEPLOY", "false").lower() != "true":
        return {"status": "disabled", "changes": []}
    guild = bot.get_guild(TARGET_GUILD_ID)
    if guild is None:
        return {"status": "blocked", "reason": "pinned guild missing"}
    me = guild.me
    perms = getattr(me, "guild_permissions", None)
    if not (perms and perms.manage_roles and perms.manage_channels and perms.send_messages):
        return {"status": "blocked", "reason": "missing bot channel/role permissions"}
    if not screening_enabled(guild):
        return {"status": "blocked", "reason": "native Discord rules screening unavailable"}
    if not get_unique_role(guild, RULES_ROLE_NAME):
        return {"status": "blocked", "reason": "Rules Accepted role missing or ambiguous"}
    start = _find_category(guild, START_CATEGORY_HINTS)
    staff = _find_category(guild, STAFF_CATEGORY_HINTS)
    if not start or not staff:
        return {"status": "blocked", "reason": "Start Here or Staff & Operations category unavailable/ambiguous"}
    # Existing elevated or ambiguous roles are NEVER modified, deleted,
    # duplicated, or granted. They do not block unrelated safe channels.
    role_conflicts = []
    for name in (HUB_MEMBER_ROLE_NAME, AFFILIATE_ROLE_NAME, PROP_FIRM_ROLE_NAME):
        if _duplicates(guild, name):
            role_conflicts.append(name)
            continue
        role = get_unique_role(guild, name)
        if role and dangerous_member_role(role):
            role_conflicts.append(name)
    changes = []
    for name in (HUB_MEMBER_ROLE_NAME, AFFILIATE_ROLE_NAME, PROP_FIRM_ROLE_NAME):
        if name in role_conflicts:
            continue
        if not get_unique_role(guild, name):
            role = await guild.create_role(
                name=name, permissions=discord.Permissions.none(),
                color=discord.Color(0xA78BFA) if name == HUB_MEMBER_ROLE_NAME else discord.Color.default(),
                hoist=False, mentionable=False,
                reason="Owner-approved XYZ.HUB Get Your Roles bootstrap",
            )
            changes.append("created role " + name)
    panel = _find_text(guild, GET_ROLES_CHANNEL, start)
    same_panel = [c for c in guild.text_channels if c.name.casefold() == GET_ROLES_CHANNEL and c.category_id == start.id]
    if len(same_panel) > 1:
        return {"status": "blocked", "reason": "ambiguous Get Your Roles channel", "changes": changes}
    if panel is None:
        panel = await guild.create_text_channel(
            GET_ROLES_CHANNEL, category=start,
            overwrites={
                guild.default_role: discord.PermissionOverwrite(view_channel=True, send_messages=False, add_reactions=False),
                me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, read_message_history=True, manage_messages=True),
            },
            topic="XYZ.HUB membership steps and partner application center",
            reason="Owner-approved Get Your Roles bootstrap",
        )
        changes.append("created public roles panel channel")
    for name in (AFFILIATE_APP_CHANNEL, PROP_APP_CHANNEL):
        same = [c for c in guild.text_channels if c.name.casefold() == name and c.category_id == staff.id]
        if len(same) > 1:
            return {"status": "blocked", "reason": "ambiguous private review channel", "changes": changes}
        ch = _find_text(guild, name, staff)
        if ch is None:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True, read_message_history=True, manage_messages=True),
            }
            for role in guild.roles:
                if role.permissions.manage_roles and not role.is_default():
                    overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
            ch = await guild.create_text_channel(
                name, category=staff, overwrites=overwrites,
                topic="XYZ.HUB private staff applications. No public access.",
                reason="Owner-approved private partner application queue",
            )
            changes.append("created private " + name)
        if not private_queue_safe(guild, ch):
            return {"status": "blocked", "reason": "review channel not explicitly private", "changes": changes}
    # Reuse the marker-tagged bot post rather than reposting on every startup.
    existing = None
    async for msg in panel.history(limit=100):
        if msg.author.id == bot.user.id and any(
            getattr(getattr(e, "footer", None), "text", None) == MARKER for e in msg.embeds
        ):
            existing = msg
            break
    view = GetYourRolesView(store)
    if existing:
        await existing.edit(embed=_panel_embed(), view=view)
    else:
        await panel.send(embed=_panel_embed(), view=view, allowed_mentions=discord.AllowedMentions.none())
        changes.append("posted roles panel")
    return {"status": "complete_with_role_conflicts" if role_conflicts else "complete", "changes": changes, "existing_role_conflicts": role_conflicts, "member_grants_enabled": False}
