"""Owner-only XYZ.HUB requested layout and role permissions.

Discord has categories and channels, not nested subcategories. The 'coming-soon'
channels are public; working areas are role-gated. Existing channel IDs remain.
"""
import discord
from discord import app_commands

AFFILIATE = "AFFILIATE"
MANAGER = "MANAGER"
STAFF = "STAFF & OPERATIONS"
ACADEMY = "ACADEMY & TRADING"
GAMES = "GAMES & COMPETITIONS"
COMMUNITY = "COMMUNITY"
STAFF_NAMES = ("Owner", "Administrator", "Admin", "Moderator", "Support Team", "Event Staff")
AFF_NAMES = ("affiliate-controls", "affiliate-announcements", "affiliate-metrics",
             "affiliate-community", "affiliate-games", "affiliate-news")
MAN_NAMES = ("manager-controls", "manager-affiliates", "manager-community",
             "manager-games", "manager-news")
ACADEMY_NAMES = ("coming-soon", "education", "watchlist", "algo-lab")


def plan(guild):
    cats = {c.name: c for c in guild.categories}
    changes = []
    for name in (AFFILIATE, MANAGER):
        if name not in cats:
            changes.append(f"CREATE CATEGORY {name} (public teaser, private workspaces)")
    for name in ("Affiliate", "Manager"):
        if not discord.utils.get(guild.roles, name=name):
            changes.append(f"CREATE ROLE {name} (no administrative permissions)")
    for channel, target in (("gaming-videos", GAMES), ("suggestions", COMMUNITY)):
        matches = [c for c in guild.text_channels if c.name == channel]
        if len(matches) == 1:
            changes.append(f"UPDATE #{channel} -> {target}" if channel == "gaming-videos" else
                           "RENAME #suggestions -> #suggestions-and-bug-reports")
    changes.extend(["LOCK staff category and staff channels to staff roles",
                    "MOVE staff category immediately after START HERE",
                    "CREATE/REUSE public coming-soon in ACADEMY, AFFILIATE and MANAGER",
                    "CREATE/REUSE private affiliate and manager workspaces",
                    "MOVE existing affiliate-news, manager-controls by unique name",
                    "PRESERVE all duplicate channels and legacy categories"])
    return "\n".join(changes)


async def category(guild, name, *, private=False):
    found = discord.utils.get(guild.categories, name=name)
    if found:
        return found
    if name == AFFILIATE:
        existing = discord.utils.get(guild.categories, name="AFFILIATES & PARTNERS")
        if existing is not None:
            await existing.edit(name=AFFILIATE,
                                reason="Reuse existing affiliate category and ID")
            return existing
    overwrites = ({guild.default_role: discord.PermissionOverwrite(view_channel=False)}
                  if private else {})
    return await guild.create_category(name, overwrites=overwrites,
                                       reason="XYZ.HUB owner-approved category layout")


def role_overwrites(guild, role, *, public=False):
    ow = {guild.default_role: discord.PermissionOverwrite(view_channel=public)}
    if role is not None:
        ow[role] = discord.PermissionOverwrite(view_channel=True, read_message_history=True)
    return ow


async def ensure_channel(guild, name, cat, overwrites, result):
    matches = [c for c in guild.text_channels if c.name == name]
    if len(matches) > 1:
        result.append(f"SKIP ambiguous #{name} ({len(matches)} channels)")
        return
    if matches:
        ch = matches[0]
        # Existing channels may have webhook integrations: preserve ID and every
        # existing overwrite except the access boundary we're explicitly setting.
        combined = dict(ch.overwrites)
        # Existing role-specific allows override @everyone denies.
        if overwrites[guild.default_role].view_channel is False:
            authorized = {r for r, o in overwrites.items()
                          if r != guild.default_role and o.view_channel is True}
            for old_role in guild.roles:
                if old_role not in authorized:
                    old = combined.get(old_role, discord.PermissionOverwrite())
                    old.view_channel = False
                    combined[old_role] = old
        combined.update(overwrites)
        await ch.edit(category=cat, overwrites=combined, sync_permissions=False,
                      reason="XYZ.HUB owner-approved access boundary")
    else:
        await guild.create_text_channel(name, category=cat, overwrites=overwrites,
                                        reason="XYZ.HUB owner-approved workspace")
    result.append(f"OK #{name} in {cat.name}")


def staff_overwrites(guild, channel):
    ow = dict(channel.overwrites)
    staff = {r for r in guild.roles if r.name.casefold() in
             {n.casefold() for n in STAFF_NAMES}}
    # Explicitly deny access to every non-staff role, including legacy
    # member roles that may have channel-level view allows.
    for role in guild.roles:
        if role not in staff and not role.managed:
            original = ow.get(role, discord.PermissionOverwrite())
            original.view_channel = False
            ow[role] = original
    for role in staff:
        original = ow.get(role, discord.PermissionOverwrite())
        original.view_channel = True
        ow[role] = original
    return ow


def register_requested_layout(tree):
    @tree.command(name="server_layout", description="Owner-only XYZ.HUB role-gated layout")
    @app_commands.describe(mode="preview (read-only) or apply owner-requested layout")
    @app_commands.choices(mode=[app_commands.Choice(name="preview", value="preview"),
                                app_commands.Choice(name="apply", value="apply")])
    @app_commands.default_permissions(administrator=True)
    async def server_layout(interaction: discord.Interaction, mode: app_commands.Choice[str]):
        guild = interaction.guild
        if guild is None or interaction.user.id != guild.owner_id:
            return await interaction.response.send_message("Server owner only.", ephemeral=True)
        if mode.value == "preview":
            return await interaction.response.send_message(plan(guild)[:1900], ephemeral=True)
        me = guild.me
        if not me or not (me.guild_permissions.manage_channels and me.guild_permissions.manage_roles):
            return await interaction.response.send_message(
                "Bot requires Manage Channels and Manage Roles.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        results = []
        async def attempt(label, action):
            try:
                return await action()
            except (discord.Forbidden, discord.HTTPException) as exc:
                results.append(f"ERROR {label}: {type(exc).__name__}")
                return None
        aff_role = discord.utils.get(guild.roles, name="Affiliate")
        manager_role = discord.utils.get(guild.roles, name="Manager")
        if aff_role is None:
            aff_role = await attempt("Affiliate role", lambda: guild.create_role(
                name="Affiliate", permissions=discord.Permissions.none(), hoist=True,
                mentionable=False, reason="XYZ.HUB owner-approved affiliate access"))
        if manager_role is None:
            manager_role = await attempt("Manager role", lambda: guild.create_role(
                name="Manager", permissions=discord.Permissions.none(), hoist=True,
                mentionable=False, reason="XYZ.HUB owner-approved manager access"))
        aff = await attempt("AFFILIATE category", lambda: category(guild, AFFILIATE, private=True))
        mgr = await attempt("MANAGER category", lambda: category(guild, MANAGER, private=True))
        academy = discord.utils.get(guild.categories, name=ACADEMY)
        games = discord.utils.get(guild.categories, name=GAMES)
        community = discord.utils.get(guild.categories, name=COMMUNITY)
        staff = discord.utils.get(guild.categories, name=STAFF)
        for cat, role, names in ((aff, aff_role, AFF_NAMES), (mgr, manager_role, MAN_NAMES)):
            if cat is None:
                continue
            # Public teaser visible to everyone, but no posting.
            teaser_ow = {guild.default_role: discord.PermissionOverwrite(
                view_channel=True, read_message_history=True, send_messages=False)}
            await attempt(f"{cat.name} teaser", lambda cat=cat, ow=teaser_ow:
                          ensure_channel(guild, f"{cat.name.lower()}-coming-soon", cat, ow, results))
            # Fail closed if role creation failed: do not expose private areas.
            if role is None:
                results.append(f"SKIP {cat.name} workspaces: access role unavailable")
                continue
            for name in names:
                ow = role_overwrites(guild, role)
                # Manager may also see affiliate workspace, but affiliates cannot
                # see manager controls.
                if cat is aff and manager_role:
                    ow[manager_role] = discord.PermissionOverwrite(
                        view_channel=True, read_message_history=True)
                await attempt(name, lambda name=name, cat=cat, ow=ow:
                              ensure_channel(guild, name, cat, ow, results))
        if academy:
            await attempt("academy coming-soon", lambda: ensure_channel(
                guild, "academy-coming-soon", academy,
                {guild.default_role: discord.PermissionOverwrite(
                    view_channel=True, send_messages=False)}, results))
        if games:
            matches = [c for c in guild.text_channels if c.name == "gaming-videos"]
            if len(matches) == 1:
                await attempt("gaming-videos", lambda: matches[0].edit(
                    category=games, sync_permissions=False,
                    reason="XYZ.HUB owner-approved games video move"))
                results.append("Moved #gaming-videos to GAMES & COMPETITIONS")
        suggestions = [c for c in guild.text_channels if c.name == "suggestions"]
        if len(suggestions) == 1:
            await attempt("suggestions rename", lambda: suggestions[0].edit(
                name="suggestions-and-bug-reports",
                reason="XYZ.HUB owner-approved feedback channel rename"))
            results.append("Renamed #suggestions-and-bug-reports")
        if staff:
            # Category AND individual channel boundaries. Keep existing staff
            # grants; deny all non-staff roles at channel level.
            await attempt("staff category", lambda: staff.edit(
                overwrites=staff_overwrites(guild, staff),
                reason="XYZ.HUB staff-only access"))
            for ch in list(staff.channels):
                await attempt(f"staff #{ch.name}", lambda ch=ch: ch.edit(
                    overwrites=staff_overwrites(guild, ch), sync_permissions=False,
                    reason="XYZ.HUB staff-only access"))
            start = discord.utils.get(guild.categories, name="START HERE")
            if start:
                await attempt("staff position", lambda: staff.edit(position=start.position + 1))
            results.append("Staff category locked and positioned after START HERE")
        results.append("Existing duplicate channels/legacy categories retained; no deletions.")
        await interaction.followup.send("\n".join(results)[-1900:], ephemeral=True)
