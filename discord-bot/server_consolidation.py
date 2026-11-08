"""Owner-only final organization pass. Preserves IDs, messages and overwrites.

Duplicate channels are never renamed, merged or deleted: external references
must be audited before a destructive consolidation.
"""
import discord
from discord import app_commands

TRADING = ("trading-alerts", "trade-setups", "watchlist", "trading-journal", "prop-firm-feed")
AFFILIATE = ("affiliate-news", "affiliate-reports", "manager-controls", "affiliate-links")
AFFILIATE_CATEGORY = "AFFILIATES & PARTNERS"
PROTECTED = {"rules", "verify-x", "moderator-only", "bot-commands"}
DUPLICATES = ("dashboard", "promo-codes", "games-and-events")
LEGACY = ("Text Channels", "Voice Channels", "PERSONAL HUB", "TRADING",
          "AFFILIATES & MANAGERS", "EDUCATION", "BOT COMMANDS",
          "Gaming Network — Start Here")


def consolidation_plan(guild):
    cats = {c.name.casefold(): c for c in guild.categories}
    planned, notices = [], []
    for destination, names in (("ACADEMY & TRADING", TRADING),
                               (AFFILIATE_CATEGORY, AFFILIATE)):
        target = cats.get(destination.casefold())
        for name in names:
            matches = [c for c in guild.text_channels if c.name == name]
            if len(matches) != 1:
                notices.append(f"#{name}: {len(matches)} matches; skipped")
            elif not target or matches[0].category_id != target.id:
                planned.append((matches[0], destination))
    for name in DUPLICATES:
        matches = [c for c in guild.text_channels if c.name == name]
        if len(matches) > 1:
            notices.append("REVIEW duplicate #" + name + ": " +
                           ", ".join(str(c.id) for c in matches))
    for cat in guild.categories:
        if cat.name in LEGACY:
            notices.append(f"RETAIN {cat.name}: {len(cat.channels)} channels")
    return planned, notices


def preview(guild):
    planned, notices = consolidation_plan(guild)
    lines = ["XYZ.HUB final consolidation (non-destructive)",
             f"Category to create: {AFFILIATE_CATEGORY if not any(c.name == AFFILIATE_CATEGORY for c in guild.categories) else 'none'}",
             f"Channels to move: {len(planned)}",
             *[f"#{ch.name} ({ch.id}) -> {dest}" for ch, dest in planned],
             "Remaining review items:", *notices,
             "No deletion, renaming, role changes, permission syncing or message loss."]
    return "\n".join(lines)[:1900]


def register_server_consolidation(tree):
    @tree.command(name="server_consolidate", description="Owner-only final channel organization: preview or apply")
    @app_commands.describe(mode="Preview or apply safe trading/affiliate channel moves")
    @app_commands.choices(mode=[
        app_commands.Choice(name="preview", value="preview"),
        app_commands.Choice(name="apply", value="apply"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def server_consolidate(interaction: discord.Interaction, mode: app_commands.Choice[str]):
        guild = interaction.guild
        if guild is None or interaction.user.id != guild.owner_id:
            return await interaction.response.send_message("Only the server owner may run this.", ephemeral=True)
        if mode.value == "preview":
            return await interaction.response.send_message(preview(guild), ephemeral=True)
        if not guild.me or not guild.me.guild_permissions.manage_channels:
            return await interaction.response.send_message("Bot needs Manage Channels.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        errors, done = [], []
        category = discord.utils.get(guild.categories, name=AFFILIATE_CATEGORY)
        if category is None:
            try:
                # Start private: new category is inaccessible to @everyone until
                # the owner explicitly configures access after reviewing roles.
                category = await guild.create_category(
                    AFFILIATE_CATEGORY,
                    overwrites={guild.default_role: discord.PermissionOverwrite(view_channel=False)},
                    reason="Owner-approved XYZ.HUB affiliate category")
            except (discord.Forbidden, discord.HTTPException) as exc:
                errors.append(f"Affiliate category: {type(exc).__name__}")
        moves, notices = consolidation_plan(guild)
        for ch, destination in moves:
            target = (category if destination == AFFILIATE_CATEGORY else
                      discord.utils.get(guild.categories, name=destination))
            if not target or ch.name in PROTECTED or ch.name in DUPLICATES:
                continue
            try:
                # Preserve each channel's own overwrites; never sync permissions.
                await ch.edit(category=target, sync_permissions=False,
                              reason="Owner-approved XYZ.HUB consolidation")
                done.append(f"#{ch.name} -> {destination}")
            except (discord.Forbidden, discord.HTTPException) as exc:
                errors.append(f"#{ch.name}: {type(exc).__name__}")
        summary = (f"Consolidation: {len(done)} moved, {len(errors)} errors.\n"
                   + "\n".join(done + errors)
                   + f"\n{len(notices)} legacy/duplicate notices; nothing deleted. "
                     "Review affiliate visibility and role access before opening to members.")
        await interaction.followup.send(summary[:1900], ephemeral=True)
